"""Validate the starter library with the application schemas and public projections."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from curious_relay.api_catalog import AuthorInput, validate_payload
from curious_relay.api_family import validate_item
from curious_relay.building import BuildingProjectPayload
from curious_relay.coaches.reading import public_passage, public_question
from curious_relay.coaches.schemas import Passage, Question
from curious_relay.reading_curriculum import GRADE_CODES
from curious_relay.social.schemas import SocialStoryPayload, SupportCardPayload

STARTER = Path(__file__).resolve().parents[1] / "content" / "starter"
IMAGES = STARTER.parents[1] / "apps" / "web" / "public"
PHASE_ONE_KINDS = {"passage", "reading_strategy", "drill", "video", "external_resource"}
PRIVATE_FIELDS = {"acceptable_answers", "rubric", "evidence_locations", "hints", "questions"}
SOCCER_STARTER_SKILLS = {"close_control", "turning", "passing", "receiving", "shooting", "spatial_awareness"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def content_hash(resource):
    record = {name: value for name, value in resource.items() if name != "content_hash"}
    document = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(document.encode()).hexdigest()


def check_provenance(resource):
    kind = resource["kind"]
    source = resource.get("source_url")
    expected_usage = {"video": "provider_embed", "external_resource": "external_link"}.get(kind, "original")
    check(resource["usage_basis"] == expected_usage, "unexpected usage basis")
    if source is not None:
        parsed = urlsplit(source)
        check(parsed.scheme == "https" and parsed.hostname and parsed.username is None, "invalid source URL")
    if kind in {"external_resource", "video"}:
        check(source and source == resource["payload"]["url"], "source URL must match the exact provider URL")
    if kind == "reading_strategy":
        check(
            source == resource["payload"].get("source_url"), "strategy source metadata differs from manifest"
        )


def check_passage(identifier, payload, resources, question_ids):
    raw_questions = payload["questions"]
    passage = Passage.model_validate({key: value for key, value in payload.items() if key != "questions"})
    check(
        passage.id == identifier and passage.version_id == f"{identifier}-v{passage.version}",
        "bad passage ID",
    )
    check(
        passage.review_status == "pending_review" and passage.origin == "original_starter", "invalid origin"
    )
    check(passage.grade_min == passage.grade_max and passage.grade_min is not None, "expected one grade")
    check(bool(passage.text.strip()), "empty passage text")
    check(len(raw_questions) == 4, "expected four questions per passage")

    questions = [Question.model_validate(raw) for raw in raw_questions]
    skills = {question.skill for question in questions}
    check(passage.question_ids == [question.id for question in questions], "question order does not match")
    check(bool(passage.strategy_version_ids), "missing reading strategy")
    for strategy_id in passage.strategy_version_ids:
        strategy = resources.get(strategy_id)
        check(
            strategy is not None and strategy["kind"] == "reading_strategy", "unresolved strategy association"
        )
        check(not skills.isdisjoint(strategy["payload"]["skills"]), "strategy must share a skill")
    check(PRIVATE_FIELDS.isdisjoint(public_passage(passage)), "private fields in child passage")
    for question in questions:
        check(
            question.passage_id == passage.id and question.passage_version_id == passage.version_id,
            "question does not bind to the exact passage version",
        )
        check(question.id not in question_ids, f"duplicate question ID {question.id}")
        question_ids.add(question.id)
        check(question.version_id == f"{question.id}-v{question.version}", "missing exact question version")
        check(
            question.review_status == "pending_review" and question.origin == passage.origin, "invalid origin"
        )
        check(
            bool(question.evidence_locations)
            and all(
                0 <= start < end <= len(passage.text) and passage.text[start:end].strip()
                for start, end in question.evidence_locations
            ),
            "question requires nonempty evidence in the exact passage",
        )
        check(PRIVATE_FIELDS.isdisjoint(public_question(question)), "private fields in child question")


def check_resource(resource, resources, question_ids):
    identifier, kind, payload = (resource[key] for key in ("id", "kind", "payload"))
    check(kind in PHASE_ONE_KINDS, f"unsupported kind {kind}")
    check(resource["review_status"] == "pending_review", "starter resources require caregiver review")
    check(resource["content_hash"] == content_hash(resource), "invalid content hash")
    check_provenance(resource)
    if kind == "passage":
        check_passage(identifier, payload, resources, question_ids)
    if kind == "video":
        check(
            not any(payload.get(key) for key in ("segments", "activity_ids", "activity_version_ids")),
            "unresolved media association on a visual-review candidate",
        )
        check(
            payload.get("provider") == "youtube"
            and payload.get("creator") == "ZTH Training"
            and payload.get("metadata_status") == "checked"
            and payload.get("availability") == "unchecked"
            and payload.get("instructions"),
            "candidate needs checked channel metadata and original fallback instructions",
        )
    author = AuthorInput.model_validate({"kind": kind, "title": resource["title"], "payload": payload})
    validated = validate_payload(author.kind, author.payload, identifier, f"{identifier}-v1", author.title)
    if kind == "video":
        check(validated["url"] == payload["url"], "video URL must use its canonical watch form")
    if kind == "external_resource":
        check(validated["review_status"] == "reviewed", "check IXL destination before including it")


def unique_ids(entries, label):
    seen = set()
    for entry in entries:
        identifier = entry["id"]
        check(
            isinstance(identifier, str) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", identifier),
            f"bad {label} ID",
        )
        check(identifier not in seen, f"duplicate {label} ID {identifier}")
        seen.add(identifier)
    return seen


def check_collections(section, resources):
    unique_ids(section["collections"], "collection")
    for collection in section["collections"]:
        ids = collection["resource_ids"]
        check(len(ids) == len(set(ids)) and set(ids) <= resources, "unknown or repeated collection entry")


def validate_phase_one(section):
    unique_ids(section["resources"], "resource")
    resources = {resource["id"]: resource for resource in section["resources"]}
    question_ids = set()
    for identifier, resource in resources.items():
        try:
            check_resource(resource, resources, question_ids)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"{identifier}: {error}") from error

    counts = Counter(resource["kind"] for resource in resources.values())
    check(len(question_ids) == 112 and counts["passage"] == 28, "expected 28 reading packs and 112 questions")
    passage_texts = set()
    for grade in GRADE_CODES:
        for genre in ("narrative", "informational"):
            identifier = f"reading-{grade.lower()}-{genre}"
            resource = resources.get(identifier)
            check(resource is not None and resource["kind"] == "passage", f"missing {grade} {genre} passage")
            passage = resource["payload"]
            check(passage["grade_min"] == grade, f"{identifier}: misplaced grade")
            check(passage["text"] not in passage_texts, f"{identifier}: duplicate passage")
            passage_texts.add(passage["text"])
        grade_link = resources.get(f"ixl-{grade.lower()}-ela")
        check(
            grade_link is not None
            and grade_link["kind"] == "external_resource"
            and grade_link["payload"]["grade_min"] == grade == grade_link["payload"]["grade_max"],
            f"missing IXL grade link for {grade}",
        )
    organizers = {
        resource["payload"].get("organizer_type")
        for resource in resources.values()
        if resource["kind"] == "reading_strategy"
    } - {None}
    check(
        counts["reading_strategy"] == 8 and len(organizers) == 6,
        "expected eight strategies and six organizers",
    )
    for kind in ("video", "drill"):
        rows = [resource["payload"] for resource in resources.values() if resource["kind"] == kind]
        check(
            len(rows) == 6 and {skill for row in rows for skill in row["skills"]} == SOCCER_STARTER_SKILLS,
            f"expected six {kind} entries covering starter soccer skills",
        )
    videos = [
        resource["payload"]["provider_id"] for resource in resources.values() if resource["kind"] == "video"
    ]
    check(len(set(videos)) == 6, "duplicate YouTube videos")
    check(counts["external_resource"] >= len(GRADE_CODES) + 3, "expected a selected IXL skill set")

    routines = section["routines"]
    check(
        unique_ids(routines, "routine") == {"routine-morning", "routine-after-school", "routine-evening"},
        "expected morning, after school, and evening routines",
    )
    tasks = []
    for routine in routines:
        records = routine["payload"]["tasks"]
        check(records and routine["title"].strip(), "routine needs a title and at least one task")
        tasks.extend(records)
        for task in records:
            check(task["title"].strip(), "routine task needs a title")
            validate_item("routine", {key: task[key] for key in ("points", "weekdays", "reminder_time")})
    unique_ids(tasks, "routine task")
    check_collections(section, resources.keys())
    print("Phase 1: 28 reading packs, 112 questions, eight strategies, six organizers,")
    print(
        f"six drills, six video candidates, {counts['external_resource']} IXL links, three routine templates."
    )


def validate_phase_two(section):
    ids = unique_ids(section["resources"], "resource")
    check_collections(section, ids)
    counts = Counter(resource["kind"] for resource in section["resources"])
    expected = {"social_story": 4, "support_card": 6, "building_project": 8}
    check(not counts.keys() - expected.keys(), "unsupported kind in phase 2")
    check(counts == expected, "phase 2 collection counts are incomplete")
    categories = set()
    for resource in section["resources"]:
        identifier, kind, payload = (resource[key] for key in ("id", "kind", "payload"))
        check(resource["review_status"] == "pending_review", f"{identifier}: caregiver review required")
        check(resource["content_hash"] == content_hash(resource), f"{identifier}: invalid content hash")
        check_provenance(resource)
        if kind == "support_card":
            card = SupportCardPayload.model_validate(payload)
            check(card.label == resource["title"], f"{identifier}: support labels differ")
            continue
        if kind == "social_story":
            story = SocialStoryPayload.model_validate(payload)
            check(story.title == resource["title"], f"{identifier}: story titles differ")
            check(story.starter_illustration, f"{identifier}: specify a starter illustration")
            illustration = f"social/{story.starter_illustration}.png"
        else:
            project = BuildingProjectPayload.model_validate(payload)
            categories.add(project.category)
            check(project.illustration, f"{identifier}: specify a starter illustration")
            illustration = project.illustration.removeprefix("/")
        digest = hashlib.sha256((IMAGES / illustration).read_bytes()).hexdigest()
        check(digest == resource["illustration_sha256"], f"{identifier}: illustration checksum changed")
    check(categories == {"space", "robots", "landmarks", "sports", "open_build"}, "missing building category")
    print("Phase 2: four social stories, six support cards, eight building projects.")


def validate(directory):
    index = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    entries = index["sections"]
    check("phase1" in unique_ids(entries, "section"), "missing phase 1")
    validators = {1: validate_phase_one, 2: validate_phase_two}
    for entry in entries:
        phase = entry["phase"]
        check(phase in validators and entry["id"] == f"phase{phase}", f"unsupported section {entry['id']}")
        check(entry["path"] == f"phase{phase}.json", "section index must reference its bundled file")
        check(type(entry["version"]) is int and entry["version"] >= 1, "invalid section version")
        section = json.loads((directory / entry["path"]).read_text(encoding="utf-8"))
        check(
            all(section[key] == entry[key] for key in ("id", "phase", "version")),
            "section does not match its indexed version",
        )
        validators[phase](section)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=STARTER)
    args = parser.parse_args()
    try:
        validate(args.directory)
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(1, f"Invalid starter content: {error}\n")


if __name__ == "__main__":
    main()

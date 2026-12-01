"""Minimal local graph references. No learner text, names, answers, scores or journals."""

from urllib.parse import urlparse

from sqlalchemy import select

from curious_relay.models.application import Item, Outbox, Practice, ReadingSession
from curious_relay.models.identity import ChildProfile


def enqueue_learning_projection(db, principal, resource_type, resource_id):
    if resource_type not in {"child", "profile", "practice", "reading", "observation"}:
        raise ValueError("Unsupported learning projection event.")
    child_id = principal.child_id
    if resource_type in {"child", "profile"}:
        child_id = resource_id
    elif resource_type == "practice":
        row = db.get(Practice, resource_id)
        child_id = row.child_id if row and row.household_id == principal.household_id else None
    elif resource_type == "reading":
        row = db.get(ReadingSession, resource_id)
        child_id = row.child_id if row and row.household_id == principal.household_id else None
    elif resource_type == "observation":
        row = db.get(Item, resource_id)
        child_id = row.child_id if row and row.household_id == principal.household_id else None
    if not child_id:
        return
    db.add(
        Outbox(
            household_id=principal.household_id,
            kind="learning_projection",
            resource_id=child_id,
            payload={
                "household_id": principal.household_id,
                "resource_type": resource_type,
                "resource_id": resource_id,
            },
        )
    )


def learner_projection(db, household_id, child_id):
    from curious_relay.lifecycle import is_erased

    child = db.get(ChildProfile, child_id)
    if (
        not child
        or child.household_id != household_id
        or not child.active
        or is_erased(db, household_id, child_id=child_id)
    ):
        raise ValueError("Learner projection is no longer authorized.")
    prefix = f"learner:{child.id}"
    nodes = [dict(kind="Learner", canonical_id=prefix, version_id=prefix, child_id=child.id)]
    edges = []
    for domain in ["soccer", "reading"]:
        profile = f"{prefix}:{domain}"
        nodes.append(
            dict(
                kind="SoccerProfile" if domain == "soccer" else "ReadingProfile",
                canonical_id=profile,
                version_id=profile,
                domain=domain,
                child_id=child.id,
            )
        )
        edges.append((prefix, "HAS_PROFILE", profile))
    allowed_topics = {"soccer", "building", "construction toys", "space", "animals", "friendship", "science"}
    for topic in child.interests:
        if topic in allowed_topics:
            topic_id = "topic-" + topic
            nodes.append(dict(kind="Topic", canonical_id=topic_id, version_id=topic_id))
            edges.append((prefix, "INTERESTED_IN", topic_id))
    skill_sets = {
        "soccer": {
            "close_control",
            "turning",
            "passing",
            "receiving",
            "shooting",
            "shielding",
            "defending",
            "spatial_awareness",
        },
        "reading": {"recall", "sequencing", "main_idea", "inference", "cause_effect", "summarizing"},
    }
    for domain, skills in skill_sets.items():
        preferences = child.preferences.get("coaches", {}).get(domain, {})
        targets = preferences.get("target_skills", []) or [
            preferences.get("target_skill", preferences.get("skill"))
        ]
        for skill in targets:
            if skill in skills:
                skill_id = f"{domain}-skill-{skill}"
                nodes.append(
                    dict(
                        kind="SoccerSkill" if domain == "soccer" else "ReadingSkill",
                        canonical_id=skill_id,
                        version_id=skill_id,
                        domain=domain,
                    )
                )
                edges.append((f"{prefix}:{domain}", "TARGETS", skill_id))
    for row in db.scalars(
        select(Practice).where(Practice.household_id == household_id, Practice.child_id == child_id)
    ):
        if row.status not in {"confirmed", "completed"}:
            continue
        identifier = "practice:" + row.id
        nodes.extend(
            [
                dict(
                    kind="SoccerPractice",
                    canonical_id=identifier,
                    version_id=identifier,
                    domain="soccer",
                    child_id=child.id,
                ),
                dict(kind="Drill", canonical_id=row.drill_id, version_id=row.drill_version, domain="soccer"),
            ]
        )
        edges.extend([(prefix, "PERFORMED", identifier), (identifier, "USED", row.drill_version)])
    for row in db.scalars(
        select(ReadingSession).where(
            ReadingSession.household_id == household_id, ReadingSession.child_id == child_id
        )
    ):
        identifier = "reading:" + row.id
        nodes.append(
            dict(
                kind="ReadingAttempt",
                canonical_id=identifier,
                version_id=identifier,
                domain="reading",
                child_id=child.id,
            )
        )
        edges.append((prefix, "MADE", identifier))
        # Question references only. Raw response and assistance details remain canonical.
        for question in row.snapshot.get("questions", []):
            if question["id"] not in row.responses:
                continue
            nodes.append(
                dict(
                    kind="Question",
                    canonical_id=question["id"],
                    version_id=question["version_id"],
                    domain="reading",
                    passage_version_id=row.passage_version,
                )
            )
            edges.append((identifier, "ANSWERS", question["version_id"]))
    for row in db.scalars(
        select(Item).where(
            Item.household_id == household_id,
            Item.child_id == child_id,
            Item.kind.in_(["skill_observation", "practice_observation"]),
            Item.status == "approved",
        )
    ):
        candidates = [row.payload["skill"]] if row.payload.get("skill") else []
        for skill in candidates:
            if skill not in skill_sets["soccer"]:
                continue
            identifier = "observation:" + row.id
            skill_id = "soccer-skill-" + skill
            nodes.extend(
                [
                    dict(
                        kind="SkillObservation",
                        canonical_id=identifier,
                        version_id=identifier,
                        child_id=child.id,
                        domain="soccer",
                    ),
                    dict(kind="SoccerSkill", canonical_id=skill_id, version_id=skill_id, domain="soccer"),
                ]
            )
            edges.append((identifier, "EVALUATES", skill_id))
            if row.payload.get("practice_id"):
                edges.append(("practice:" + row.payload["practice_id"], "HAS_OBSERVATION", identifier))
    return nodes, edges


def require_local_graph(config):
    from .types import ProviderUnavailable

    host = urlparse(config.neo4j_uri).hostname
    if not config.learner_graph_enabled or host not in {"localhost", "127.0.0.1", "::1"}:
        raise ProviderUnavailable(
            "Minimal learner projection is available only on an explicitly enabled local graph."
        )

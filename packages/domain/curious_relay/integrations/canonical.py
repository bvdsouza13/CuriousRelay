"""Canonical PostgreSQL projection and publication grants for original catalog text only."""

from sqlalchemy import or_, select

from curious_relay.api_common import payload_hash
from curious_relay.coaches.schemas import Drill, Passage, Question
from curious_relay.models.application import ContentVersion, Item
from curious_relay.models.identity import Caregiver, Membership

from .types import CanonicalEvidence


def allowed_rows(db, principal, domain: str):
    kind = "drill" if domain == "soccer" else "passage"
    statement = select(ContentVersion).where(
        ContentVersion.household_id == principal.household_id, ContentVersion.kind == kind
    )
    if principal.role == "child":
        statement = statement.where(
            or_(ContentVersion.child_id.is_(None), ContentVersion.child_id == principal.child_id)
        )
    statuses = ["approved", "pending_review"] if principal.demo else ["approved"]
    rows = list(
        db.scalars(
            statement.where(ContentVersion.status.in_(statuses)).order_by(ContentVersion.created_at.desc())
        )
    )
    seen, current = set(), []
    for row in rows:
        if row.status == "pending_review" and row.payload.get("origin") != "original_demo":
            continue
        if row.canonical_id not in seen:
            seen.add(row.canonical_id)
            current.append(row)
    return current


def projection(row):
    """Never serialize question keys, rubrics, hints, learner responses or household metadata to a store."""
    if row.kind not in {"drill", "passage"}:
        evidence, nodes, edges = project_all(row)
        return evidence[0], nodes, edges
    if row.child_id:
        raise ValueError("Child-scoped records cannot enter the external catalog.")
    if row.kind not in {"drill", "passage"}:
        raise ValueError("only original instructional drills/passages are enabled for this external route")
    if row.payload.get("origin") not in {"original_demo", "caregiver_authored"}:
        raise ValueError("household uploads require a separately enabled indexing route")
    if row.payload_hash != payload_hash(row.payload):
        raise ValueError("canonical content hash does not match its payload")
    domain = "soccer" if row.kind == "drill" else "reading"
    if domain == "soccer":
        activity = Drill.model_validate(row.payload)
        text = activity.description + " " + activity.setup + " " + " ".join(activity.steps)
    else:
        activity = Passage.model_validate({k: v for k, v in row.payload.items() if k != "questions"})
        text = activity.text
    if activity.id != row.canonical_id or activity.version_id != row.version:
        raise ValueError("canonical activity version does not match the payload")
    source_id, chunk_id = f"source-{row.canonical_id}", f"chunk-{row.canonical_id}"
    suffix = f"{row.version}:{row.payload_hash[:16]}"
    source_version, chunk_version = f"{source_id}:{suffix}", f"{chunk_id}:{suffix}"
    evidence = CanonicalEvidence(
        activity_id=row.canonical_id,
        activity_version_id=row.version,
        chunk_id=chunk_id,
        version_id=chunk_version,
        source_id=source_id,
        source_version_id=source_version,
        domain=domain,
        title=row.title,
        text=text,
        approved=row.status == "approved",
        current=True,
        deleted=row.status in {"retired", "deleted", "rejected"},
        ready=row.indexing_status == "ready",
        visibility="shared",
        synthetic=bool(activity.synthetic),
        url=f"/api/sources/{row.id}",
        child_ids=[row.child_id] if row.child_id else [],
    )
    nodes = [
        dict(
            kind="Drill" if domain == "soccer" else "Passage",
            canonical_id=row.canonical_id,
            version_id=row.version,
            domain=domain,
        ),
        dict(
            kind="SourceDocument",
            canonical_id=source_id,
            version_id=source_version,
            domain=domain,
            activity_id=row.canonical_id,
        ),
        dict(
            kind="Chunk",
            canonical_id=chunk_id,
            version_id=chunk_version,
            domain=domain,
            activity_id=row.canonical_id,
        ),
    ]
    edges = [(chunk_version, "PART_OF", source_version)]
    if domain == "soccer":
        edges.append((row.version, "SUPPORTED_BY", chunk_version))
        for skill in activity.skills:
            skill_id = f"soccer-skill-{skill}"
            nodes.append(dict(kind="SoccerSkill", canonical_id=skill_id, version_id=skill_id, domain=domain))
            edges.append((row.version, "DEVELOPS", skill_id))
        for equipment in activity.required_equipment or []:
            equipment_id = f"equipment-{equipment}"
            nodes.append(dict(kind="Equipment", canonical_id=equipment_id, version_id=equipment_id))
            edges.append((row.version, "REQUIRES", equipment_id))
    else:
        if row.status == "approved" and activity.grade_min is not None:
            nodes[0].update(grade_min=activity.grade_min, grade_max=activity.grade_max)
        edges.append((row.version, "HAS_SOURCE", source_version))
        for topic in activity.interests:
            topic_id = "topic-" + topic
            nodes.append(dict(kind="Topic", canonical_id=topic_id, version_id=topic_id))
            edges.append((row.version, "ABOUT", topic_id))
        for raw_question in row.payload.get("questions", []):
            question = Question.model_validate(raw_question)
            if question.passage_version_id != row.version or question.passage_id != row.canonical_id:
                raise ValueError("question evidence points to a different passage version")
            skill_id = f"reading-skill-{question.skill}"
            nodes.extend(
                [
                    dict(kind="ReadingSkill", canonical_id=skill_id, version_id=skill_id, domain=domain),
                    dict(
                        kind="Question",
                        canonical_id=question.id,
                        version_id=question.version_id,
                        domain=domain,
                        passage_version_id=row.version,
                    ),
                ]
            )
            edges.extend(
                [
                    (row.version, "HAS_QUESTION", question.version_id),
                    (question.version_id, "ASSESSES", skill_id),
                    (question.version_id, "ANSWER_SUPPORTED_BY", row.version),
                ]
            )
    return evidence, nodes, edges


def has_indexing_grant(db, row) -> bool:
    from curious_relay.lifecycle import is_erased

    if is_erased(db, row.household_id, child_id=row.child_id, content_id=row.id):
        return False
    if row.payload.get("transcript_version_id"):
        from curious_relay.models.application import Lesson

        transcript = db.get(ContentVersion, row.payload["transcript_version_id"])
        lesson = db.get(Lesson, transcript.canonical_id) if transcript else None
        if (
            not transcript
            or transcript.status != "approved"
            or not lesson
            or lesson.transcript_version_id != transcript.id
        ):
            return False
    if (
        row.kind not in {"drill", "passage", "source", "discovery", "video"}
        or row.status != "approved"
        or row.child_id
    ):
        return False
    latest = db.scalar(
        select(ContentVersion.id)
        .where(
            ContentVersion.household_id == row.household_id,
            ContentVersion.canonical_id == row.canonical_id,
            ContentVersion.status == "approved",
        )
        .order_by(ContentVersion.created_at.desc())
        .limit(1)
    )
    if latest != row.id:
        return False
    grants = db.scalars(
        select(Item).where(
            Item.household_id == row.household_id,
            Item.kind == "catalog_indexing_grant",
            Item.status == "approved",
        )
    )
    for grant in grants:
        if (
            grant.payload.get("content_version_id") != row.id
            or grant.payload.get("payload_hash") != row.payload_hash
            or grant.payload.get("external_enabled") is not True
            or grant.payload.get("visibility") != row.payload.get("visibility", "shared")
        ):
            continue
        actor = db.get(Caregiver, grant.payload.get("authorized_by"))
        member = db.scalar(
            select(Membership).where(
                Membership.household_id == row.household_id,
                Membership.caregiver_id == grant.payload.get("authorized_by"),
                Membership.active.is_(True),
            )
        )
        required = (
            "catalog:publish_shared" if grant.payload.get("visibility") == "shared" else "content:approve"
        )
        if (
            actor
            and actor.is_active
            and member
            and (
                actor.is_superuser
                if required == "catalog:publish_shared"
                else {"*", required} & set(member.permissions)
            )
        ):
            return True
    return False


def canonical_loader(db, principal):
    def load(candidate, scope):
        db.expire_all()
        activities = allowed_rows(db, principal, scope.domain)
        current_versions = {(r.canonical_id, r.version) for r in activities}
        rows = activities + instructional_rows(db, principal, scope.domain)
        for row in rows:
            if not has_indexing_grant(db, row):
                continue
            try:
                for item in project_all(row)[0]:
                    if (
                        item.version_id == candidate.version_id
                        and item.visibility == scope.visibility
                        and (item.activity_id, item.activity_version_id) in current_versions
                    ):
                        return item
            except ValueError:
                continue
        return None

    return load


def instructional_rows(db, principal, domain=None):
    """Current approved household instructional resources; learner data has no route here."""
    rows = list(
        db.scalars(
            select(ContentVersion)
            .where(
                ContentVersion.household_id == principal.household_id,
                ContentVersion.kind.in_(["source", "discovery", "video", "visual"]),
                ContentVersion.status == "approved",
            )
            .order_by(ContentVersion.created_at.desc())
        )
    )
    seen, result = set(), []
    for row in rows:
        if row.canonical_id in seen:
            continue
        seen.add(row.canonical_id)
        if row.child_id is None and (not domain or row.payload.get("domain") == domain):
            result.append(row)
    return result


def project_all(row):
    """Immutable source/cue chunks. No answers, learner names, recordings, or assessment details."""
    from .ingestion import chunk_text

    if row.kind in {"drill", "passage"}:
        evidence, nodes, edges = projection(row)
        return [evidence], nodes, edges
    if row.kind not in {"source", "discovery", "video", "visual"} or row.child_id:
        raise ValueError("Only nonpersonal instructional sources have an external projection.")
    if row.payload_hash != payload_hash(row.payload) or row.payload.get("contains_child_data", True):
        raise ValueError("Instructional-only review and a matching canonical content hash are required.")
    value = row.payload
    domain = value["domain"]
    visibility = value.get("visibility", "household")
    if row.kind == "visual":
        raise ValueError(
            "Visual source content is projected with its reviewed activity, never as answer text."
        )
    if row.kind == "video":
        pieces = [
            (s["description"], s.get("cue_ids", []), s["start_ms"], s["end_ms"])
            for s in value.get("segments", [])
            if s.get("reviewed")
        ]
    elif value.get("cues"):
        pieces = [
            (cue["text"], [cue["id"]], cue["start_ms"], cue["end_ms"])
            for cue in value["cues"]
            if not cue.get("uncertain", False)
        ]
    else:
        pieces = [(text, [], None, None) for text in chunk_text(value["text"])]
    if not pieces:
        raise ValueError("There is no reviewed instructional text to index.")
    source_id = f"source-{row.canonical_id}"
    source_version = f"{source_id}:{row.version}:{row.payload_hash[:16]}"
    activities = list(
        zip(value.get("activity_ids", []), value.get("activity_version_ids", []), strict=True)
    ) or [(row.canonical_id, row.version)]
    nodes = []
    edges = []
    evidence = []
    for activity_id, activity_version in activities:
        source_ref = source_version + ":" + activity_id
        nodes.append(
            dict(
                kind="SourceDocument",
                canonical_id=source_id,
                version_id=source_ref,
                domain=domain,
                activity_id=activity_id,
                activity_version_id=activity_version,
            )
        )
        for skill in value.get("skills", []) or [
            s for segment in value.get("segments", []) for s in segment.get("skills", [])
        ]:
            skill_id = f"{domain}-skill-{skill}"
            nodes.append(
                dict(
                    kind="SoccerSkill" if domain == "soccer" else "ReadingSkill",
                    canonical_id=skill_id,
                    version_id=skill_id,
                    domain=domain,
                )
            )
            edges.append((source_ref, "ABOUT", skill_id))
        for index, (text, cues, start, end) in enumerate(pieces):
            chunk_id = f"chunk-{row.canonical_id}-{index}-{activity_id}"
            chunk_version = f"{chunk_id}:{row.version}:{row.payload_hash[:16]}"
            evidence.append(
                CanonicalEvidence(
                    activity_id=activity_id,
                    activity_version_id=activity_version,
                    chunk_id=chunk_id,
                    version_id=chunk_version,
                    source_id=source_id,
                    source_version_id=source_ref,
                    domain=domain,
                    title=row.title,
                    text=text,
                    approved=row.status == "approved",
                    current=True,
                    deleted=row.status in {"retired", "deleted", "rejected"},
                    ready=row.indexing_status == "ready",
                    visibility=visibility,
                    household_id=row.household_id if visibility == "household" else None,
                    synthetic=False,
                    url=f"/api/sources/{row.id}",
                    cue_ids=cues,
                    start_ms=start,
                    end_ms=end,
                )
            )
            nodes.append(
                dict(
                    kind="Chunk",
                    canonical_id=chunk_id,
                    version_id=chunk_version,
                    domain=domain,
                    activity_id=activity_id,
                )
            )
            edges.append((chunk_version, "PART_OF", source_ref))
        if row.kind == "video":
            nodes.append(
                dict(kind="Video", canonical_id=row.canonical_id, version_id=row.version, domain=domain)
            )
            for index, segment in enumerate(value.get("segments", [])):
                if not segment.get("reviewed"):
                    continue
                segment_version = row.version + ":segment:" + segment["id"]
                nodes.append(
                    dict(
                        kind="VideoSegment",
                        canonical_id=segment["id"],
                        version_id=segment_version,
                        domain=domain,
                        match_type=segment["match_type"],
                        evidence_basis=segment["evidence_basis"],
                        review_status="approved",
                        start_ms=segment["start_ms"],
                        end_ms=segment["end_ms"],
                    )
                )
                edges.append((row.version, "HAS_SEGMENT", segment_version))
                if activity_id in segment.get("activity_ids", []) and segment["match_type"] == "exact":
                    nodes.append(
                        dict(
                            kind="Drill" if domain == "soccer" else "Passage",
                            canonical_id=activity_id,
                            version_id=activity_version,
                            domain=domain,
                        )
                    )
                    edges.append((segment_version, "DEMONSTRATES", activity_version))
                for skill in segment.get("skills", []):
                    edges.append((segment_version, "TEACHES", f"{domain}-skill-{skill}"))
                if index < len(evidence):
                    edges.append((segment_version, "SUPPORTED_BY", evidence[index].version_id))
    return evidence, nodes, edges


def supplemental_projection(db, row):
    """Project explicit reviewed visual explanations and granted exact source ancestry."""
    nodes, edges = [], []
    owners = {row.id: row}
    domain = "soccer" if row.kind == "drill" else "reading"
    for visual in db.scalars(
        select(ContentVersion).where(
            ContentVersion.household_id == row.household_id,
            ContentVersion.kind == "visual",
            ContentVersion.status == "approved",
        )
    ):
        if (
            visual.payload.get("activity_version_id") != row.version
            or visual.payload.get("activity_id") != row.canonical_id
        ):
            continue
        if visual.payload_hash != payload_hash(visual.payload):
            continue
        from curious_relay.coaches.schemas import VisualAsset

        asset = VisualAsset.model_validate(visual.payload)
        owners[visual.id] = visual
        nodes.append(
            dict(
                kind="VisualAsset",
                canonical_id=visual.canonical_id,
                version_id=visual.version,
                domain=asset.domain,
                review_status="approved",
            )
        )
        edges.append((visual.version, "ILLUSTRATES", row.version))
        # Empty by default: a reviewed diagram does not imply every activity skill is explained.
        for skill in asset.explained_skills:
            skill_id = f"{asset.domain}-skill-{skill}"
            nodes.append(
                dict(
                    kind="SoccerSkill" if asset.domain == "soccer" else "ReadingSkill",
                    canonical_id=skill_id,
                    version_id=skill_id,
                    domain=asset.domain,
                )
            )
            edges.append((visual.version, "EXPLAINS", skill_id))
    for link in db.scalars(
        select(Item).where(
            Item.household_id == row.household_id,
            Item.kind == "catalog_relationship",
            Item.status == "approved",
        )
    ):
        owner = owners.get(link.payload.get("content_version_id"))
        if owner is None or link.payload.get("payload_hash") != owner.payload_hash:
            continue
        target = db.get(ContentVersion, link.payload.get("target_version_id"))
        if (
            not target
            or target.payload_hash != link.payload.get("target_hash")
            or not has_indexing_grant(db, target)
        ):
            continue
        if row.payload.get("visibility", "shared") != target.payload.get("visibility", "shared"):
            continue
        target_domain = "soccer" if target.kind == "drill" else target.payload.get("domain", "reading")
        if target_domain != domain:
            continue
        evidence, target_nodes, target_edges = project_all(target)
        relation = link.payload["relation"]
        if relation == "ADAPTED_FROM" and owner.kind == "drill" and target.kind == "drill":
            nodes.append(
                dict(
                    kind="Drill", canonical_id=target.canonical_id, version_id=target.version, domain="soccer"
                )
            )
            edges.append((owner.version, "ADAPTED_FROM", target.version))
        elif (relation == "BASED_ON" and owner.kind == "visual") or (
            relation == "DERIVED_FROM" and owner.kind == "passage"
        ):
            nodes.extend(node for node in target_nodes if node["kind"] in {"Chunk", "SourceDocument"})
            edges.extend(edge for edge in target_edges if edge[1] == "PART_OF")
            edges.extend((owner.version, relation, item.version_id) for item in evidence)
    return nodes, edges

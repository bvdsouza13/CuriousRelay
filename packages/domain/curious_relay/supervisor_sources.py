"""Safe parent inspection of the exact instructional source in a preview."""

from fastapi import HTTPException

from .agents.specialist_services import activity_candidates, draft_candidates
from .api_common import visible_versions
from .models.application import ContentVersion, Item, ReadingSession, now


def source_details(db, child, candidate):
    domain = candidate["domain"]
    identifier = candidate["source_id"]
    if domain in {"social", "discoveries"}:
        matches = draft_candidates(db, child, domain, source_ids={identifier})
    else:
        matches = activity_candidates(db, child, now(), source_ids={identifier})
    source = next((c for c, _ in matches if c.source_hash == candidate["source_hash"]), None)
    if not source:
        raise HTTPException(404, "Source unavailable.")
    kind = source.source_kind
    if kind == "reading_session":
        session = db.get(ReadingSession, identifier)
        row = next(
            (
                p
                for p in visible_versions(db, child, "passage")
                if p.canonical_id == session.passage_id and p.version == session.passage_version
            ),
            None,
        )
        kind = "passage"
    else:
        row = db.get(Item if kind == "routine" else ContentVersion, identifier)
    if row is None:
        raise HTTPException(404, "Source unavailable.")
    payload = row.payload
    if kind == "routine":
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        schedule = ", ".join(days[d] for d in payload.get("weekdays", []) if type(d) is int and 0 <= d < 7)
        lines = [schedule, f"{payload.get('points', 0)} points"]
    elif kind == "social_story":
        lines = [payload.get("situation"), payload.get("example")]
    elif kind == "drill":
        lines = payload.get("steps", [])
    elif kind == "source":
        lines = [payload.get("publisher"), payload.get("domain"), payload.get("text")]
    else:
        lines = [payload.get("text")]
    return dict(
        title=row.title,
        kind=kind,
        version=getattr(row, "version", None),
        details=[line[:3000] for line in lines[:30] if isinstance(line, str) and line],
    )

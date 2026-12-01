"""Private date-bounded journal views and explicitly chosen highlights."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from .api_common import capability, child, owned
from .api_journal import DB, PROMPTS, JournalPrincipal, draft_view, entry_view
from .models.application import Draft, Item, JournalEntry, now
from .models.identity import Household

router = APIRouter()


def journal_week_view(db, p, week_start=None):
    profile = child(db, p)
    if p.role == "caregiver":
        capability(p, "view_journals")
    zone = ZoneInfo(db.get(Household, p.household_id).timezone)
    day = week_start or now().astimezone(zone).date()
    try:
        start = day - timedelta(days=day.weekday())
        previous = start - timedelta(days=7)
        end = start + timedelta(days=7)
    except OverflowError:
        raise HTTPException(422, "Choose a week with valid current and previous dates.") from None
    entries = list(
        db.scalars(
            select(JournalEntry)
            .where(
                JournalEntry.household_id == p.household_id,
                JournalEntry.child_id == profile.id,
                JournalEntry.created_at >= datetime.combine(previous, time.min, zone),
                JournalEntry.created_at < datetime.combine(end, time.min, zone),
            )
            .order_by(JournalEntry.created_at, JournalEntry.id)
        )
    )
    by_day = {}
    for entry in entries:
        by_day.setdefault(entry.created_at.astimezone(zone).date(), []).append(entry)
    days = [
        {
            "date": (start + timedelta(days=i)).isoformat(),
            "entry_count": len(by_day.get(start + timedelta(days=i), [])),
            "entry_ids": [e.id for e in by_day.get(start + timedelta(days=i), [])],
        }
        for i in range(7)
    ]
    current = {e.id: e for d, values in by_day.items() if d >= start for e in values}
    highlights = []
    for item in db.scalars(
        select(Item)
        .where(
            Item.household_id == p.household_id,
            Item.child_id == profile.id,
            Item.kind == "journal_highlight",
            Item.status == "active",
        )
        .order_by(Item.created_at)
    ):
        entry = current.get(item.payload.get("entry_id"))
        if entry:
            highlights.append({"id": item.id, "entry": entry_view(entry)})
    return {
        "week_start": start.isoformat(),
        "timezone": zone.key,
        "days": days,
        "count": sum(bool(d["entry_count"]) for d in days),
        "days_with_entries": [d["date"] for d in days if d["entry_count"]],
        "previous_week_count": sum(previous <= d < start for d in by_day),
        "highlights": highlights,
    }


@router.get("/journal/week")
def journal_week(db: DB, p: JournalPrincipal, week_start: date | None = None):
    return journal_week_view(db, p, week_start)


class HighlightInput(BaseModel):
    entry_id: str


@router.post("/journal/highlights")
def add_highlight(data: HighlightInput, db: DB, p: JournalPrincipal):
    profile = child(db, p)
    if p.role == "caregiver":
        capability(p, "view_journals")
    db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    entry = owned(db, JournalEntry, data.entry_id, p, lock=True)
    if entry.child_id != profile.id:
        raise HTTPException(404, "Entry not found.")
    records = db.scalars(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.child_id == profile.id,
            Item.kind == "journal_highlight",
            Item.status == "active",
        )
    )
    item = next((r for r in records if r.payload.get("entry_id") == entry.id), None)
    if item is None:
        item = Item(
            household_id=p.household_id,
            child_id=profile.id,
            kind="journal_highlight",
            title="Selected journal highlight",
            payload={"entry_id": entry.id},
            status="active",
        )
        db.add(item)
    db.commit()
    return {"id": item.id, "entry": entry_view(entry)}


@router.delete("/journal/highlights/{id}")
def remove_highlight(id: str, db: DB, p: JournalPrincipal):
    profile = child(db, p)
    if p.role == "caregiver":
        capability(p, "view_journals")
    item = owned(db, Item, id, p, lock=True)
    if item.kind != "journal_highlight" or item.child_id != profile.id:
        raise HTTPException(404, "Highlight not found.")
    db.delete(item)
    db.commit()
    return {"status": "removed"}


@router.post("/journal/day/start")
def start_day(db: DB, p: JournalPrincipal):
    profile = child(db, p)
    if p.role == "caregiver":
        capability(p, "view_journals")
    household = db.scalar(select(Household).where(Household.id == p.household_id).with_for_update())
    today = now().astimezone(ZoneInfo(household.timezone)).date().isoformat()
    groups = db.scalars(
        select(Item).where(
            Item.household_id == p.household_id,
            Item.child_id == profile.id,
            Item.kind == "journal_day",
            Item.status == "active",
        )
    )
    group = next((g for g in groups if g.payload.get("local_date") == today), None)
    if group is None:
        sections = []
        for prompt in profile.preferences.get("journal_prompts", PROMPTS):
            draft = Draft(
                household_id=p.household_id,
                child_id=profile.id,
                prompt_id=prompt["id"],
                text="",
                status="editing",
            )
            db.add(draft)
            db.flush()
            sections.append({"prompt_id": prompt["id"], "prompt_text": prompt["text"], "draft_id": draft.id})
        group = Item(
            household_id=p.household_id,
            child_id=profile.id,
            kind="journal_day",
            title="Guided journal day",
            status="active",
            payload={"local_date": today, "sections": sections},
        )
        db.add(group)
        db.flush()
    sections = []
    for section in group.payload["sections"]:
        draft = owned(db, Draft, section["draft_id"], p)
        entry = db.scalar(select(JournalEntry).where(JournalEntry.draft_id == draft.id))
        sections.append(
            {
                "prompt_id": section["prompt_id"],
                "prompt_text": section["prompt_text"],
                "draft": draft_view(draft, db),
                "entry": entry_view(entry) if entry else None,
            }
        )
    db.commit()
    return {"id": group.id, "local_date": today, "sections": sections}

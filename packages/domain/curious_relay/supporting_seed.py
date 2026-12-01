"""Original, fictional money learning samples; no real account or investment advice."""

from datetime import date

from sqlalchemy import select

from .models.application import Item

LESSONS = [
    (
        "Saving for a plan",
        "saving",
        (
            "In this fictional example, Sam keeps three pretend tokens for a later craft "
            "project. Saving means keeping some resources for later. Sam can choose a "
            "goal, check progress, and change the plan."
        ),
        ["Draw something you might save for.", "Use pretend tokens to show a small step toward it."],
    ),
    (
        "Choosing how to spend",
        "spending",
        (
            "In this fictional shop, a notebook costs two pretend tokens and stickers "
            "cost one. Spending uses resources now. Sam checks the pretend budget and "
            "chooses what matters today."
        ),
        ["Make a pretend shop using paper prices.", "Choose one thing and explain what you might wait for."],
    ),
    (
        "What ownership means",
        "ownership",
        (
            "Owning something means it belongs to someone. A company share is a small "
            "ownership interest in a business. Its value can rise or fall, and there is "
            "no promise of a profit. This is a learning example, not a suggestion to buy "
            "anything."
        ),
        [
            "Name something you own and something you borrow.",
            "Explain how caring for borrowed things differs.",
        ],
    ),
    (
        "Different baskets",
        "diversification",
        (
            "Imagine that pretend crops grow in three gardens. If one garden has a "
            "problem, the others may still grow. Diversification means spreading "
            "investments across different holdings. It can reduce some risks but cannot "
            "remove all risk or promise a gain."
        ),
        [
            "Draw three pretend gardens with different crops.",
            "What might happen if weather affects every garden?",
        ],
    ),
    (
        "Risk and uncertainty",
        "risk",
        (
            "A plan can have an uncertain result. In this fictional game, planting a "
            "mystery seed might grow a flower or nothing at all. Investments can lose "
            "value. People compare possible outcomes, time, and needs before making "
            "choices."
        ),
        [
            "List two possible endings for the mystery seed story.",
            "Choose a question you would ask before making the pretend choice.",
        ],
    ),
]


def seed_supporting(db, household):
    """Idempotent pending-review samples; visible in clearly labeled demo installations only."""
    for title, topic, explanation, steps in LESSONS:
        exists = db.scalar(
            select(Item.id).where(
                Item.household_id == household.id, Item.kind == "money_lesson", Item.title == title
            )
        )
        if not exists:
            db.add(
                Item(
                    household_id=household.id,
                    kind="money_lesson",
                    title=title,
                    status="pending_review",
                    payload={
                        "description": explanation,
                        "steps": steps,
                        "topic": topic,
                        "provenance": (
                            "Original educational sample using fictional examples; caregiver suitability "
                            "review required."
                        ),
                        "source_date": date(2026, 11, 29).isoformat(),
                        "content_type": "fictional_learning_example",
                        "requires_real_account": False,
                    },
                )
            )
    db.flush()

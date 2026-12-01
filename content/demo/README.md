# Original demonstration catalog

These are synthetic, original samples authored for Curious Relay. They have **not** received caregiver,
educator, clinical or professional coaching review. The samples remain `pending_review`; use them only in
the isolated, labeled demonstration until an authorized caregiver approves the exact version for a real child.
Reading accessibility, audience suitability and challenge estimates are independent fields and are unvalidated.

The catalog contains 12 soccer drills, 12 starter passages (100–107 words), three passages with
upper-elementary interests, three with middle-school interests, 54 questions, four soccer layouts and
four reading sequence organizers. It demonstrates all eight initial soccer skills and all six reading skills.
It does not establish curriculum coverage or learning effectiveness.

`catalog.json` is **server-only**: questions contain private keys, rubrics and future hints. Never copy it into
the frontend public directory or return complete question models to a child. Use the explicit public serializers.
Reading organizers reveal event order and must be withheld during independent checks until assistance is recorded.
Soccer diagrams describe layout, counts and travel directions; they are not evidence of exact body mechanics.

Six video slots are intentionally unavailable and have no invented URL, segment, review or transcript.
The separate `media/` demonstration is managed by the media pipeline. Original passages have no fabricated
external ancestry. `manifests.json` records local references, not a claim that indexing has completed.

Run `uv run python content/demo/build_catalog.py` to reproduce the catalog. Run
`uv run pytest tests/test_coaches.py tests/test_content.py` to validate constraints and content links.
Changing content requires a new immutable version and renewed approval; do not overwrite versions in a live database.

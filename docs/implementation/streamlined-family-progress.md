# Streamlined family implementation — 30 November 2026

User authorized all proposed changes and thorough testing.
Plan: docs/superpowers/plans/2026-11-30-streamlined-family-experience.md
Spec: docs/superpowers/specs/2026-11-30-streamlined-family-experience-design.md

## Decisions
- Work in existing build/curious-relay workspace. Initial files untracked; no reset, unrelated commits, legacy-data migration or deployment.
- Implement recommended Sky & Mint direction using prior app/source as visual reference.
- Independent parallel ownership: account/tenant backend, UI/navigation, agent/inbox backend. Root: auth UI, API client, launcher, regression/review.
- Physical iPad/real participants and hosted credentials are external verification gates, not simulated evidence.

## Interfaces
- Setup returns scoped Session and participates in client binding/cross-tab invalidation. Multi-family login returns selection before session.
- Read-only overview uses canonical review endpoints for effects.
- Agent proposal applies only after parent review through existing services.

## Progress
Software implementation and local verification complete. Remaining participant/device/hosted acceptance gates are explicit in the verification report.

## Integration evidence so far
- Client session binding: 7/7 passed after observed setup-binding regression RED→GREEN.
- Full captured-mail account browser journey passed Chromium and WebKit: independent registration/verification, child setup refresh, existing-account invitation and multi-family selection, recovery revoking child session, cross-family rejection.
- Initial complete backend run: 261 passed, two local Neo4j connectivity failures because local graph service was stopped. Restarting installed graph and rerunning checks; no feature failure inferred from unavailable service.
- Initial Chromium feature regression: 20 passed, two navigation-helper/draft issues found; UI agent fixes and targeted reruns in progress.
- Independent security review: dispatcher role too broad and SMTP queue starvation; backend owner addressing both with tests.
- Local synthetic first-run enabled explicitly for the original requested synthetic dev installation; empty initializer and visible demo flag preserved. No legacy data imported.


## Final verification
- 269 backend tests passed with real local speech/graph enabled, no skips (64.26 seconds).
- Complete feature browser suite: 50/50 Chromium/WebKit passed (1.5 minutes).
- Hosted captured-mail and local first-run end-to-end: four browser journeys passed across the two engines.
- API client: 10/10 passed. Typecheck, lint, Ruff, production build and migration drift check passed.
- Existing local account, household and media preserved; private backup before migration. Launcher start/status/stop/restart verified; app returned to running state.
- All independent review findings were fixed and tested. No deferred software defect remains from that review.
- Physical device/participant studies, live GGUF inference, actual mail/storage/hosting and original educational/provider acceptance gates remain unexecuted.

Execution deviation: no git commit/push was made because this checkout began with the whole baseline untracked. Implementation and evidence are saved locally; this avoided combining the baseline and unrelated workspace files into a new commit.

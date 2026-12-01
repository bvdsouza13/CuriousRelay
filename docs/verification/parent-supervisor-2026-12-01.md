# Parent supervisor verification — 1 December 2026

Implemented and validated locally on 1 December 2026. The supervisor is enabled on this Mac with evaluated local inference. API health and the parent page returned HTTP 200; the live feature flag is enabled and local parent signup remains available. Verified code: `2470970`, including the reviewed API contract at `55c9989`.

## Delivered behavior

Parent → Family plan → Routines & goals → Plan with Relay combines one selected child's reading, soccer, routines, discoveries and social-story requests. A bounded LangGraph supervisor delegates read-only searches, receives typed observations, asks for clarification and assembles an exact review. Parents can revise, reject or apply the displayed bundle. Only approved daily plans reach Today; attributed story and discovery copies remain private drafts requiring separate publication.

The supervisor adds one coordinator above the four existing specialist roles. Story selection is a restricted tool. PostgreSQL stores the private conversation, revisions and receipts; checkpoints and queue arguments use identifiers. There is no child supervisor endpoint, external model fallback, automatic publication or points award.

## Automated evidence

| Check | Result |
|---|---|
| Full Python suite with real local speech, Neo4j and supervisor inference enabled | 462 passed, no skips, 129.42 seconds on the final code |
| Real local-model graph journey | Reading + soccer delegation, reordered preview, atomic apply/retry and child dashboard passed |
| Adversarial API and privacy checks | 21 cases passed: cross-family/sibling references, child access, current permissions/recent authentication, stale source/profile/date, cancellation, unknown durations, atomic rollback |
| Actual queue process loss | A worker exited after committing a specialist receipt; recovered job reused the receipt without duplicate effects. Recovery whitelist regression fixed and covered |
| Database integration | Migration up/down/schema checks and non-owner tenant/checkpoint roles passed |
| Frontend | Client tests (10), API generation including revision-bound source inspection, type generation, typecheck, lint and production build passed on integrated code |
| Main browser regression suite | 84 passed in Chromium and WebKit, 4.9 minutes; supervisor sources use a separate synthetic family so catalog fixtures cannot alter older coach journeys |
| Account verification/recovery/invitations | 2 passed, Chromium and WebKit |
| First-run setup | 2 passed, Chromium and WebKit |
| Local signup/starter review | 4 passed, Chromium and WebKit |
| Phone/tablet layouts | Supervisor journeys and existing visual-layout tests passed at 390px, 810px and 1080px; native Safari select overflow fixed |

The 16 supervisor browser checks include mixed-specialist planning, clarification, reload, exact custom routine title/days/zero points, parent source inspection bound to revision/hash, edit/apply/child Today, private draft publication, routine-only edits with discarded Today estimates, retained input after failures, cancellation, source and revision conflicts across tabs, slow polling, current server state replacing cached mutation results, and keyboard removal/restoration/focus. Thirteen source API checks cover current authorization, sibling/family boundaries, pinned passage versions, redaction, withdrawn/changed sources, disabled planning and stale preview fingerprints.

The full backend command uses `RELAY_RUN_LOCAL_GRAPH=1`, `RELAY_RUN_LOCAL_SPEECH=1`, `RELAY_RUN_LOCAL_SUPERVISOR=1` and the three `RELAY_TEST_SUPERVISOR_*` artifact/interpreter/digest variables with `uv run pytest -q -rs`. Test-only model settings affect the actual-model tests rather than all deterministic tests. Browser fixtures run against isolated PostgreSQL with password authentication and a real supervisor worker; their reasoning provider is controlled separately from the actual-model test.

## Local inference evaluation

Apple M4, arm64, 16 GiB RAM. The selected Apache-2.0 Qwen3-4B-Instruct-2507 Q4_K_M artifact has SHA-256 `8cdb57cbb880d313736a9bc4e3d3d2485f145b5e19cf33783746e753e82641fc`. It runs through llama-cpp-python 0.3.38 with Metal in an isolated local environment. Model binaries and runtime files are ignored by Git. See [installation and reproducible evaluation](../supervisor-model.md).

The 55-case synthetic routing/decomposition benchmark scored 53/55 (96.36%); the guided rules baseline scored 48/55 (87.27%). Four adversarial provider cases accepted zero scope/action violations. The actual model delegated reading and soccer, inspected observations and finished. Cold latency was 15.71 seconds, warm p95 0.647 seconds, and peak process RSS 3.35 GiB. The earlier 1.5B candidate scored 74.5% and was rejected. These development fixtures were used during prompt tuning; they are not a held-out generalization score. Both model misses are retained in the [measured result](../../evals/results/supervisor-20261201-qwen3-4b.json).

A separate [paired actual-graph comparison](../../evals/results/supervisor-20261201-paired-plans.md) used five reading-and-soccer prompts with identical approved sources and constraints. The model produced valid first previews in 5/5 cases; guided supervisor rules produced 4/5. One standardized follow-up brought rules to 5/5. The model needed zero scripted corrections. A valid preview required both requested domains and no unresolved constraints. Later initial-request median latency was 2.724 seconds for the model and 0.072 seconds for rules. This small fixed comparison measures scripted outcomes, not human correction rates or learning outcomes, and its baseline is the supervisor's guided rules mode rather than a redesigned legacy workflow.

The model proposes only allowed decisions and candidate aliases. Deterministic code owns eligibility, duration/space validation, exact source checks and reviewed writes. Limits are six parent turns, four decisions and six specialist calls per revision; 16 candidates per call; six effects; 120 seconds per revision; 32 graph recursion steps; 24-hour expiry; and the shared 30/hour family agent quota. Each model call allows 6,000 input tokens, 64 output tokens and 30 seconds including loading/lock wait. The 64-token output cap is deliberately stricter than the design's 1,000-token ceiling.

## Release and rollback

The code defaults `RELAY_SUPERVISOR_ENABLED=false`. Enable only after review and functional/model gates pass. Set the three documented model/runtime/digest settings for local model mode; absent or rejected configuration uses visibly labeled guided rules. No cloud key is required. Turning the feature off prevents new planning/edit/apply and fences queued work while preserving authorized inspection/reject/cancel and already approved results.

## Implementation decisions

- Work ran in an isolated worktree, with the existing local model/tool stores referenced rather than copied. This preserved unrelated work; an incorrect isolation choice would require a reversible merge or dependency reinstall.
- The user's execution and earlier Git instructions covered implementation, local integration and committing/pushing this feature. Existing unrelated documentation was kept outside its commits. The original draft planning documents were backed up before integration; an integration error can be reversed through Git and those backups.
- Independent specialist, provider, UI and test work ran concurrently with file ownership boundaries. Builds and browser servers were serialized. The tradeoff was extra integration coordination, addressed by scoped reviews and the full regression checks.
- Local-model rollout required an actual artifact, real graph execution and the 50-case-plus evaluation gate. The selected 4B artifact costs local disk, memory and startup latency; a smaller model was rejected on measured routing performance.
- Main advanced with unrelated demo/documentation commits during implementation. Those commits were merged into the feature branch before integrated validation, preserving both histories. An incompatible integration would require a reversible merge correction and retesting.
- Uncertain time and equipment statements preserve prior constraints and require clarification. An explicit equipment-free request limits use even when gear is available. This favors an additional parent clarification over silently expanding a constraint; bounded English parsing remains a documented limitation.

## Limits retained

Desktop Chromium and WebKit tablet viewports do not substitute for physical iPad microphone, interruption, accessibility or continuous-media acceptance. Existing hosted HTTPS, real external video/provider, storage/backup and human educational-content acceptance gates remain as documented in [status](../status.md). The local inference benchmark does not establish accuracy on arbitrary parent language; explicit structured constraints and parent review remain part of the experience.

## Review closure

Independent specialist, core, provider, UI and whole-branch reviews were completed. Findings were corrected and covered by regressions: saved duration fidelity, later constraint updates, post-commit checkpoint recovery, exact approval details, effect-scoped estimates, slow polling, stale-tab recovery, current source inspection, provider startup races and uncertain language. The final scoped review found an equipment-free-request regression; the coordinator accepted the finding, verified the minimal restoration in `2470970`, and reran the entire backend suite. The regression tests reject the restricted drill before accepting a later explicit parent confirmation. No review finding is parked as an unresolved release blocker.

The full browser suite and the three account/setup suites passed 92 checks. Sixteen supervisor browser checks were also rerun after the constraint-guard work. The final equipment-free restoration changed one backend condition and is included in the 462-test run. Type generation, typecheck, lint, client tests, manifest validation and the production build passed. Phone and tablet screenshots were inspected.

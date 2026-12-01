# Parent supervisor — proposed design

Status: **approved for execution by the user on 1 December 2026; implementation in progress**. Prepared 1 December 2026 in response to “Could we have built a supervisor agent? and show me a plan how.” The user selected **parents first; children receive approved plans**. Local processing and disabled external processing of private child data are existing preferences. Other choices below are engineering recommendations, not new user approvals.

## Intent

Let a parent make one request that crosses the app's domains, inspect one combined result, and refine it before applying it. Example: “Prepare about 25 minutes of reading and soccer for this afternoon, using a ball and no cones.” The supervisor requests suitable passages and drills from the specialists, checks the combined constraints, and returns a proposed daily plan. A request for a social scenario can additionally produce an attributed draft for later parent editing and publication.

The supervisor should remember the current request across clarification turns and decide what to ask a specialist next after inspecting its results. Merely selecting a screen or choosing a workflow once is not the target behavior.

## Current foundations and gaps

- Four specialist configurations share `agents/runner.py`: planner, reading, soccer and curator. The first three propose a routine; the curator copies an eligible source into a discovery draft.
- Daily-plan and social-story features share `agents/experience_workflows.py`, with durable parent review. Ordinary coach retrieval and content publication have separate infrastructure graphs.
- Current model protocol is `choose(goal, candidates) -> reference`. The GGUF worker emits at most four tokens. This cannot express request decomposition, clarifications or a multi-step plan.
- Proposal/application code in `api_agents.py`, `api_family.py` and `api_experience_workflows.py` includes database writes and internal commits. It cannot safely be wrapped wholesale as an autonomous tool.
- `next_activities()` returns a display shortlist; a supervisor needs a separately bounded eligible candidate pool before display truncation. Many durations are unknown.
- The new layer can reuse permissions, exact content versions, SQL storage, worker/outbox delivery, checkpoint infrastructure and child Today. Existing entry points remain usable.

## Approaches considered

| Approach | Benefit | Tradeoff |
|---|---|---|
| Fixed router over existing workflows | Small change, predictable, works without an LLM | Cannot dynamically decompose a mixed request and decide a follow-up delegation based on results |
| **Custom LangGraph supervisor with restricted specialist tools — recommended** | One parent conversation, explicit request decomposition, iterative delegation, one reviewed result; fits existing state and publication controls | Requires a richer local model interface, evaluation and careful transaction boundaries |
| Broad autonomous agent framework / peer handoffs | Useful for open-ended independent tasks and complex conversation handoffs | More context, permissions, replay and coordination behavior to manage than this parent planning feature needs |

Recommend the second approach. Use installed LangGraph primitives and typed local provider calls; a separate supervisor convenience package is not a requirement. LangChain describes supervisors as central agents that invoke subagents as tools, retain conversation context and combine results. Its custom-workflow pattern supports embedding model decisions inside deterministic control flow. [Subagents](https://docs.langchain.com/oss/python/langchain/multi-agent/subagents), [custom workflows](https://docs.langchain.com/oss/python/langchain/multi-agent/custom-workflow).

## Proposed roles and workflow

Add **one coordinating supervisor** above the four existing specialist roles. Approved-story selection and daily-plan assembly are workflow tools. Validators, permission checks, workers and publication state machines are ordinary application infrastructure; they are not additional AI agents. Specialists may remain deterministic while the supervisor provides model-driven decomposition and synthesis.

```mermaid
flowchart TD
    P[Parent request and selected child] --> A[Authorize and load minimal context]
    A --> S[Supervisor: decide next step]
    S --> R[Reading specialist]
    S --> F[Soccer specialist]
    S --> T[Routine planner]
    S --> C[Curator]
    S --> W[Approved story template tool]
    R --> O[Typed results and exact source references]
    F --> O
    T --> O
    C --> O
    W --> O
    O --> S
    S --> Q[Clarification when needed]
    Q --> P
    S --> V[Deterministic validation and assembly]
    V --> H[Parent review interrupt]
    H --> E[Edit or reject]
    E --> V
    H --> K[Recheck and atomic apply]
    K --> D[Child Today or unpublished library drafts]
```

Execute specialist calls sequentially in the first release, each with an explicitly scoped database session. A later optimization may run independent read-only calls concurrently with separate sessions. Never share a SQLAlchemy session across concurrent tasks. The supervisor can return to its decision node after a tool result, but all loops have server-enforced budgets.

## Product behavior

- Add **Plan with Relay** in Parent → Family plan → Routines & goals, using the existing selected-child context. Parent requests can include a goal, domains, time budget and equipment/space restrictions. **The first release plans for today in the household timezone only**; the server supplies/validates that date. A future-date scheduler is a separate extension. After local midnight, applying a pending proposal requires a fresh preview for the new day; inspection/rejection remain available.
- Show progress such as “Finding reading options” and “Checking soccer requirements.” Show concise source-linked explanations and the execution path, not hidden model reasoning or raw prompts.
- Ask a specific clarification when required facts are missing. A follow-up such as “Use a shorter reading activity” creates a new proposal revision and invalidates prior approval hashes.
- Display proposed activity order, known/unknown durations, unmet requests, sources and proposed effects. Parents can remove or reorder activities and edit permitted fields before approving a new exact preview.
- A plan containing unknown durations must not claim to satisfy a strict total time limit. Ask for a parent time allocation or present the limitation explicitly; do not fabricate estimates. Parent allocations are labeled estimates, not measured completion time.
- Applying saves only the reviewed effects. Children receive approved daily plans through Today. Story/discovery creation produces private pending drafts, which require the existing separate publication review.
- Parent chat is the only new request interface. A direct child supervisor endpoint is out of scope for this release.

## Contracts and control boundaries

Proposed typed contracts:

- `SupervisorRequest`: `child_id`, `goal` (1–1,000 characters), `local_date` (household today; future/past dates rejected), optional `minutes` (1–180), optional allowed `domains` (`reading|soccer|routines|discoveries|social`), validated equipment/space constraints and `request_key`. Requested domains can narrow enabled capabilities but cannot grant new ones.
- `SupervisorDecision`: closed union of `delegate`, `clarify`, `finish`. A delegation decision proposes a batch of one to three registered specialist/tool calls with typed constraints; the server assigns stable task IDs and enforces the total six-call revision budget. Calls in the batch run sequentially initially. It cannot supply household scope, arbitrary Python/SQL, URLs to fetch, new tools or write operations.
- `SpecialistResult`: `task_id`, `ready|empty|failed`, exact candidate references/version/hash, estimated minutes or `unknown`, constraint metadata and reason codes. No answer keys, rubrics, unrevealed hints, raw diaries or private caregiver-only notes.
- `SupervisorPlan`: ordered activities, a closed set of proposed effects (`save_daily_plan`, `add_routine`, `create_story_draft`, `create_discovery_draft`), unresolved constraints, source/settings fingerprints, revision and exact preview hash. Drafts can only derive from authorized sources; freeform model-authored lessons/stories are excluded.
- `SupervisorState`: opaque run/revision/step identifiers, counters, hashes, routing labels and status only. Private prompts, goal text and full specialist results live in scoped SQL records, loaded only inside authorized nodes.

New read-only adapters wrap eligibility and proposal construction, not FastAPI handlers. Extract transaction-controlled write services that flush and return created IDs without committing. Existing endpoints and the supervisor's final apply layer own their commits. The deterministic validator checks scope, enabled modules, age/grade/challenge, equipment, source readiness, duplicate activities, duration claims and action allowlists independently of model output.

For the initial combined feature, require a current parent session with both `settings:manage` and `content:approve` (including the existing aliases/wildcard) and recent authentication, matching the current caregiver workflows. Current child ownership and enabled modules are checked on each read/transition. Restricted parents retain their existing permitted specialist screens. Model decisions cannot change these requirements.

## State, persistence and execution

- Use `Item(kind="supervisor_workflow")` for canonical runs and `Item(kind="supervisor_step")` for bounded tool results. Require household/child scope and run/revision identifiers. Add unique request/step indexes in an additive migration, rather than relying only on UI request keys.
- Run payloads hold bounded parent turns, structured constraints, source snapshots, result receipts and current revision. Step identity is stable for `(run_id, revision, task_id)` so replay reuses completed work.
- Use the existing PostgreSQL LangGraph checkpointer; commit its canonical run owner before initialization. Extend the explicit checkpoint ownership RLS policy for the new run kind, including the database-role provisioning script and migration.
- Dispatch asynchronous planning through the existing outbox/Procrastinate queue using opaque IDs only. A run/revision lease and current status fence duplicated deliveries, cancellation and late responses.
- Parent review uses `interrupt()` and resumes with `Command`. Authorization comes from the current request, not a stored model message. LangGraph replay can repeat node code, so effects must remain idempotent and outside the reasoning/delegation path. [Interrupt semantics](https://docs.langchain.com/oss/python/langgraph/interrupts), [persistence](https://docs.langchain.com/oss/python/langgraph/persistence).
- Apply locks the run and exact source records, rechecks current scope/settings/local date, validates the reviewed bundle, writes all selected effects and a result receipt in one SQL transaction. One failure rolls back the bundle. A crash after commit returns the stored result on retry. A failed apply remains rejectable.
- Each run expires 24 hours after creation. Export includes user-visible proposals/results while excluding internal prompts, auth-session identifiers and checkpoints. Erasure removes/fences runs, steps, queued work and checkpoints and follows existing source lineage rules for derived drafts.
- PostgreSQL remains canonical. Vector search and Neo4j remain optional authorized retrieval projections; neither is required for supervision or conversation state. No inferred long-term child memory is introduced.

## Reasoning model and execution budgets

Add a separate `SupervisorReasoningProvider.decide(context) -> SupervisorDecision`; preserve the old `choose()` protocol for existing specialists. Use a local model that passes structured-output and routing evaluation on this Mac, with a pinned artifact digest. Existing GGUF selector configuration is not evidence of readiness for this richer task. Select the concrete artifact after measuring hardware suitability, license, schema compliance and latency with synthetic requests; no particular model is represented as already evaluated.

Recommended initial bounds, enforced outside the model:

- At most six parent prompts/clarification turns per run, four model decisions and six specialist calls per planning revision; at most 16 candidates per specialist call. Structured preview-only edits do not consume inference and still require an expected revision.
- At most 6,000 input tokens and 1,000 output tokens per model call, with aggregate per-revision accounting. Tokenization uses the selected model's tokenizer.
- A 30-second per-model-call timeout and 120-second planning-revision deadline, plus a graph recursion cap of 32. Replays do not reset consumed budgets.
- At most six proposed effects. Reserve usage against the existing household agent request limit of 30 per rolling hour; supervisor requests cannot bypass it by using a separate API.
- One local inference worker initially. Independent deterministic retrieval may be parallelized only after measurement and isolated-session tests.

When a local model is absent or unhealthy, retain an explicitly labeled rules-based guided planner with domain selection fields. It must not pretend that autonomous model reasoning occurred. There is no cloud fallback. External processing of private child data stays disabled. The completed model-driven release requires a real local-model run and recorded evaluation, not just a fake provider test.

## Success and rollout

The first acceptance journey is a parent request that actually delegates to both reading and soccer, assembles a valid time-aware proposal, survives reload, accepts a revision, and shows its approved plan on the child's Today screen. Secondary journeys create reviewable story/discovery drafts, handle empty libraries and honestly report a failed specialist.

Test deterministic fixtures, an adversarial fake model, and the actual chosen local model separately. Proposed model release gate: at least 50 synthetic single/multi-domain cases, at least 90% correct expected routing/clarification decisions, and zero accepted scope/action/constraint violations. Record hardware, model digest, token use, cold/warm latency and failures. Treat a 30-second p95 as an initial usability target to measure, not a promised device result; the 120-second hard deadline must always be enforced.

Release behind `RELAY_SUPERVISOR_ENABLED=false` by default until validation passes. Turning it off blocks new planning/apply and stops queued revisions while preserving approved plans, saved drafts and existing specialist screens. Scoped inspection and cancellation/rejection remain available. No automatic migration of existing proposals, autonomous points awards, purchases, external messaging, video analysis, browsing, or content publication is included.

## Open implementation choices

The builder may select the specific local inference runtime/artifact and UI layout within this design after measuring them. Changes to cloud processing, direct child requests, automatic publication or write permissions require a revised scope. The proposed implementation plan is linked separately; the user authorized execution of this design and plan on 1 December 2026.

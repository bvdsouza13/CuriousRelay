# Evaluation and optional retrieval integrations

The shipped evaluation command runs **explicit local fixtures**. It exercises deterministic eligibility,
local relationship traversal, retrieval boundaries and evidence identifiers. It does not contact Neo4j,
Pinecone or an AI provider and does not measure live semantic retrieval, model quality or learning effectiveness.
The implementation includes concrete live adapters; their presence is not evidence of a successful live call.

An actual local-fixture run is saved as
[`20261129T154522Z-f42c3643.json`](../evals/results/20261129T154522Z-f42c3643.json) and
[`20261129T154522Z-f42c3643.csv`](../evals/results/20261129T154522Z-f42c3643.csv).
It contains 42 executed rows across the 14 fixed cases and three baselines. Its identifiers refer to the
synthetic catalog and explicit media-policy fixtures; its safety checks validate scoped eligibility and
expected evidence/rejection behavior. The report records `live_quality_verified: false` and establishes
no live Neo4j, Pinecone, provider-quality or educational-effectiveness result.

## Reproduce an evaluation

From the repository root:

```sh
uv run python -m evals.run --mode local_fixture --output evals/results
uv run python -m scripts.graph_counts --mode demo
uv run pytest tests/test_retrieval.py
```

The first command writes matching `<run_id>.json` and `<run_id>.csv` files containing actual executed results.
Do not replace them with anticipated scores. Each report records its execution timestamp, corpus version,
corpus SHA-256, case SHA-256, embedding/generation fixture identities, budgets, per-case latency, graph paths,
failures and whether checks were automated, model-judged or human-reviewed. No case is human-reviewed or
model-judged merely because its automated check passed. The execution mode is `explicit_local_fixture` and
`live_quality_verified` remains false.

The fixed case file is `evals/cases.json`. Its ten coach cases cover definition lookup, solo/partner practice,
equipment, time, target soccer skill, reading skill and reading-accessibility pack with audience suitability,
topic preference, completed-material exclusion, missing evidence, and no eligible activity. Four additional
cases cover exact versus related demonstration, unavailable transcript, unreviewed media, and answer-revealing
visuals during independent checks. Expected evidence IDs and outcomes are declared before execution.

The multimedia cases use explicitly synthetic policy records associated with catalog slot or visual IDs.
Their fixture `approved` value is a test condition, not an approval of any real video. They exercise media-policy
branches without retrieving or viewing a video. The missing-evidence case supplies an empty canonical eligible
set; it verifies that retrieval does not broaden the search, rather than testing a model's ability to recognize
an unsupported factual question.

## Baseline comparison and budgets

Every run executes the same 14 cases under three baselines, producing 42 rows:

| Baseline | Candidate handling | Canonical checks |
|---|---|---|
| `vector_only` | Search the selected coach domain, then filter returned candidates | Always applied before evidence is returned |
| `filtered_vector` | Restrict to chunks belonging to eligible activities before search | Always applied |
| `graph_vector` | Traverse actual skill/activity/question/evidence relationships, then restrict search to resulting chunks | Always applied |

All use the same corpus, the same 256-dimensional deterministic hashed word-count vectors, the same normalized
dot-product ranking, an eight-candidate search budget, and up to three evidence chunks. The generation fixture
is canonical excerpt selection, not a language model. Short passages and complete drill instructions remain
intact, so equal chunk budgets do not guarantee equal text length; the report does not claim equal token budgets.

The graph baseline adds bounded relationship traversal with a maximum of four times the candidate budget in
paths. The filtered baseline obtains eligible chunk identifiers without the assessed-skill traversal; its live
adapter uses a separate graph lookup for that mapping. This additional lookup must be disclosed if live timing
comparisons are later run. Empty eligible sets and multimedia policy cases can return before any embedding or
search call. Each row labels the operation actually performed. A local latency difference cannot establish a
live-system speed advantage or a causal benefit from graph traversal.

The CLI exposes `local_fixture`. A separate permission-protected Developer tools view can queue a live three-way evaluation through `/api/caregiver/evaluation/run` with mode `live`, explicit external-call acknowledgement and a unique request key. The durable worker reserves 42 request units and requires an approved/versioned corpus, compatible indexed embeddings and configured providers. No live provider evaluation ran here. The local export must never be relabeled as that run.

## Meaning of the reported checks

| Field | What the implemented check establishes |
|---|---|
| `constraint_satisfaction` | Returned activity IDs remain within the deterministic eligible set; for media cases, the expected rejection reason occurred |
| `precision`, `recall` | Retrieved ID overlap with the fixed acceptable evidence set; null when the denominator does not apply |
| `citation_validity` | Returned IDs exist in the fixture corpus; an empty result is vacuously valid |
| `evidence_support_extract_match` | A present canonical excerpt with a valid ID receives 1; no result receives null |
| `expected_outcome_correct` | Evidence presence/absence agrees with the declared expected outcome |
| `latency_ms` | Observed wall-clock time for the local case operation |
| `failures` | Exceptions encountered during that execution, identified by type without private payloads |

The support field is a narrow canonical-ID/extraction check. It is not a semantic entailment judge, a factual
quality score for generated explanations, or an independent human rubric. Live generated output has a separate
validator that accepts only supported exact excerpts and valid citation IDs; this first implementation does not
permit unrestricted generated paraphrases. Factual educational content still requires human review.

## Actual graph-count snapshot

The demo count command was executed on November 29, 2026 for `original-demo-1`. It counted 174 local nodes:
166 content nodes, eight media/visual nodes and zero learner projections. It counted 286 local relationships:
278 content relationships, eight media relationships and zero learner-projection relationships.

| Node type | Count |
|---|---:|
| Drill | 12 |
| Passage | 18 |
| Question | 54 |
| SoccerSkill | 8 |
| ReadingSkill | 6 |
| Equipment | 2 |
| Topic | 6 |
| SourceDocument | 30 |
| Chunk | 30 |
| VisualAsset | 8 |

The six unavailable video slots are not invented `Video` nodes. These are actual counts of the local seeded
relationships, not measurements from a running Neo4j server. Re-run the command after catalog changes. To count
a configured Neo4j database explicitly, use `uv run python -m scripts.graph_counts --mode live`; that read-only
command prints actual stored counts or fails without reporting guessed totals. Schema/setup notes are in
[`infra/neo4j/README.md`](../infra/neo4j/README.md).

## Live configuration and privacy boundary

`IntegrationSettings` reads the following server-side environment variables:

| Variable | Purpose/default |
|---|---|
| `RELAY_CATALOG_EXTERNAL_ENABLED` | Explicit external processing of eligible public instructional catalog text; false by default |
| `RELAY_NEO4J_URI`, `RELAY_NEO4J_USER`, `RELAY_NEO4J_PASSWORD` | Graph connection; user defaults to `neo4j` |
| `RELAY_NEO4J_DATABASE` | Graph database name, default `neo4j` |
| `RELAY_PINECONE_API_KEY`, `RELAY_PINECONE_HOST` | Existing vector-index connection |
| `RELAY_OPENAI_API_KEY` | Independent server-side provider credential |
| `RELAY_EMBEDDING_MODEL` | Explicit embedding model, initially `text-embedding-3-small` |
| `RELAY_EMBEDDING_DIMENSIONS` | Configured embedding dimension, initially 1536 |
| `RELAY_GENERATION_MODEL` | Explicit generation model; no default is selected |

The existing `RELAY_EXTERNAL_PROCESSING_ENABLED` child-data setting remains false. Catalog enablement does not
enable processing of child responses, journals, diary speech, personal conversations, private profiles or financial
records. `PayloadPolicy` rejects every external data-class set other than exactly `public_catalog`, even when its
enable flag is true. Policy objects, `Scope`, namespaces and evidence queries must be constructed by the backend;
they are not proof of authorization when received from a client. The live evidence route constructs a query from
reviewed catalog titles and skill identifiers, and does not accept arbitrary child prompt text.

Live indexing additionally requires exact-version content approval and an explicit shared-catalog processing
grant by an authorized owner. The initial external route accepts original drills/passages only. Household
uploads, private speech and instructional transcript indexing are not enabled through this route. Transcription,
caption import and approved transcript display work separately; their implementation does not imply that a
transcript is already externally indexed.

The OpenAI embedding adapter uses documented text embeddings and validates response indexes, dimensions and
model identity. The generation adapter uses the Responses endpoint with an explicit model, bounded output,
`store:false`, and no tools. `store:false` is an API request setting, not proof of contractual Zero Data Retention
or a basis for sending child data. See the official [embedding API](https://developers.openai.com/api/reference/resources/embeddings/methods/create)
and [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create).

Query and document embeddings share an explicit space identity including model, dimensions, metric, preprocessing
and chunking version. A changed space requires a new destination, re-indexing, verification and deliberate cutover;
equal dimensions alone are insufficient. Pinecone namespace and exact-chunk metadata filters narrow candidates,
while PostgreSQL revalidates current permissions, approval, versions, deletion and readiness afterward. The
implemented adapter uses application-generated vectors. See [Pinecone's metadata filtering documentation](https://docs.pinecone.io/guides/search/filter-by-metadata)
and its linked vector-index API guidance.

## Authorized ingestion command

The API's exact-version enablement action records a grant and an indexing event; it does not claim indexing
has already succeeded. The durable worker is the normal processing path. An operator can deliberately run one
canonical version through the same runtime using:

```sh
uv run python -m scripts.ingest --content-version <canonical-row-uuid> --allow-external
```

This command can make external requests and incur provider charges. It requires the explicit command flag,
configured server enablement, and the existing approved grant. Omitting `--allow-external` fails before a database
lookup or provider request. The command does not grant itself approval, fabricate readiness or activate missing
credentials. Do not execute it as an ordinary automated test.

The matching `POST /api/caregiver/integrations/catalog/{id}/disable` action requires current publication
permission, recent reauthentication, and the exact payload hash. It immediately revokes the canonical grant
and cancels in-flight indexing generations. External cleanup is queued separately and remains visibly
`deletion_pending` until a configured worker verifies completion. Revocation does not claim remote deletion
has already occurred. Queue recovery stops after bounded failed deliveries; queue success alone never makes
canonical content ready.

Readiness requires actual graph paths, matching vector metadata and query visibility after indexing. Write
acknowledgments alone do not qualify. An incomplete check remains `pending_verification`; later retries or
reconciliation must preserve exact versions and must not restore retired/deleted records. Approved deterministic
practice remains usable while external indexing is disabled or incomplete.

## Workflow state and remaining verification

The bounded LangGraph coach workflow stores canonical request/evidence/response references in checkpoints;
the live publication route interrupts for the submitted exact-hash review and rechecks account activity,
session, current permissions, version and hash before publication. The PostgreSQL checkpointer uses a separate
`relay_workflows` schema. The scheduler applies canonical deadlines: seven days for coach requests and thirty
days for publication workflow state, with the publication audit stored separately. An actual PostgreSQL API
test verifies checkpoint creation, stale-hash rejection, and expiry deletion. A separate resume regression
rejects account deactivation between preparation and publication. These checks establish local implementation
behavior, not production scheduler availability. A checkpointer does not itself create exactly-once side
effects or automatically expire state. See [LangGraph's persistence documentation](https://docs.langchain.com/oss/python/langgraph/persistence).

Provider unit tests use isolated HTTP/service doubles and test gates, payloads and normalization without paid
calls. Authenticated API tests exercise PostgreSQL and the local workflow; local fixture tests exercise actual
local relationship traversal. These tests do not verify live credentials, remote schemas/index readiness,
provider availability, actual live provider output, child-speech accuracy, or educational effectiveness.
Report those capabilities separately as implemented/unverified, disabled, pending review or unavailable until
their own authorized checks have run. Developer evaluation routes require explicit evaluation permission and
recent reauthentication; they are separate from ordinary child and caregiver experiences.

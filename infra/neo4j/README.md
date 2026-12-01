# Neo4j projection

Apply `schema.cypher` with an authorized schema-management account before live ingestion. The schema file
has not been verified against a running Neo4j service in this implementation session. It uses a composite
unique key of `scope_key` and immutable `version_id`, plus indexes for the bounded traversal templates.
Credentials stay in server configuration. The application executes parameterized queries with fixed labels
and relationship allowlists. See the [official Python driver query guide](https://neo4j.com/docs/python-manual/current/query-simple/).

Every node also has the `RelayEntity` label and a `kind` property. Supported node classes are:

- Content: `Topic`, `SourceDocument`, `Chunk`, `SoccerSkill`, `Drill`, `Equipment`, `ReadingSkill`, `Passage`, `Question`.
- Media: `Video`, `VideoSegment`, `VisualAsset`.
- Minimal learner projections: `Learner`, `SoccerProfile`, `ReadingProfile`, `SoccerPractice`, `SkillObservation`, `ReadingAttempt`.

The local fixture seeds explicit content relationships and visual associations. It does not create fictitious
video identities for unavailable video slots or claim private learner history exists. Live ingestion projects
only the fields needed by query templates; raw reading responses, journals, diary speech, answer keys, rubrics
and future hints are excluded. The broader set of supported labels is not a claim that every projection is populated.

Soccer traversal follows skill → drill → supporting chunk → source. Reading traversal follows assessed skill
→ question → exact passage → source → chunk. `HAS_SOURCE` links an original passage to its own canonical source
record without inventing external authorship. `ANSWER_SUPPORTED_BY` and `passage_version_id` bind a question to
the precise passage version. Graph results are candidates: PostgreSQL rechecks current approval, version,
ownership, deletion and indexing readiness before text is returned or sent to a generator.

For counts, choose the mode explicitly:

```sh
uv run python -m scripts.graph_counts --mode demo
uv run python -m scripts.graph_counts --mode live
```

The demo command counts the actual in-memory nodes and edges; it does not contact Neo4j. Live mode counts actual
`RelayEntity` nodes and relationships in the configured database. Both separate content, media and learner
projection totals. Relationships touching learner nodes are classified as learner projections first, then
media, then content, so category totals do not double-count an edge. Counts show stored records, including stale
projections awaiting cleanup; they do not establish authorization, educational coverage or retrieval freshness.

Live configuration uses `RELAY_NEO4J_URI`, `RELAY_NEO4J_USER`, `RELAY_NEO4J_PASSWORD`, and
`RELAY_NEO4J_DATABASE`. The count command needs no AI or Pinecone key. Use the approved ingestion route described
in [evaluation and integration documentation](../../docs/evaluation.md) to populate live content; never seed
unreviewed demonstration samples into a real child's approved catalog.

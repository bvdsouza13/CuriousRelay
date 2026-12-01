// Apply with an authorized Neo4j schema-management account.
// PostgreSQL remains authoritative; these nodes and relationships are rebuildable projections.

CREATE CONSTRAINT relay_entity_scope_version IF NOT EXISTS
FOR (n:RelayEntity) REQUIRE (n.scope_key, n.version_id) IS UNIQUE;

CREATE INDEX relay_entity_scope_canonical IF NOT EXISTS
FOR (n:RelayEntity) ON (n.scope_key, n.canonical_id);

CREATE INDEX relay_drill_scope_canonical IF NOT EXISTS
FOR (n:Drill) ON (n.scope_key, n.canonical_id);

CREATE INDEX relay_passage_scope_canonical IF NOT EXISTS
FOR (n:Passage) ON (n.scope_key, n.canonical_id);

CREATE INDEX relay_question_scope_passage IF NOT EXISTS
FOR (n:Question) ON (n.scope_key, n.passage_version_id);

CREATE INDEX relay_soccer_skill_scope_canonical IF NOT EXISTS
FOR (n:SoccerSkill) ON (n.scope_key, n.canonical_id);

CREATE INDEX relay_reading_skill_scope_canonical IF NOT EXISTS
FOR (n:ReadingSkill) ON (n.scope_key, n.canonical_id);

CREATE INDEX relay_source_scope_activity IF NOT EXISTS
FOR (n:SourceDocument) ON (n.scope_key, n.activity_id);

CREATE INDEX relay_chunk_scope_canonical IF NOT EXISTS
FOR (n:Chunk) ON (n.scope_key, n.canonical_id);

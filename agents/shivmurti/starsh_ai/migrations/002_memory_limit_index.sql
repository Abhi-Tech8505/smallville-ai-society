CREATE INDEX IF NOT EXISTS memories_agent_recent_idx ON memories(agent_id, created_at DESC, id DESC);
INSERT INTO schema_migrations(version) VALUES (2) ON CONFLICT DO NOTHING;

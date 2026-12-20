CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id text PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS world_state (
    run_id text PRIMARY KEY REFERENCES simulation_runs,
    last_log_id bigint NOT NULL CHECK (last_log_id >= 0),
    saved_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS world_logs (
    run_id text REFERENCES simulation_runs,
    log_id bigint NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    tick bigint NOT NULL,
    day integer NOT NULL,
    world_time time NOT NULL,
    paused boolean NOT NULL,
    weather text NOT NULL,
    last_event bigint NOT NULL,
    PRIMARY KEY (run_id, log_id)
);
CREATE TABLE IF NOT EXISTS world_events (
    run_id text REFERENCES simulation_runs,
    event_id bigint NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    tick bigint NOT NULL,
    day integer NOT NULL,
    world_time time NOT NULL,
    action text NOT NULL,
    actor text NOT NULL,
    detail text NOT NULL,
    PRIMARY KEY (run_id,event_id)
);

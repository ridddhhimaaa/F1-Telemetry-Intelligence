-- ==============================================================================
-- F1 Telemetry Intelligence: Streaming Schema & Persistent Storage Tables
-- Phase 8.4: Relational Persistence, Audit Logging, and Aggregations
-- ==============================================================================

-- 1. Create Dedicated Streaming Schema
CREATE SCHEMA IF NOT EXISTS streaming;

-- 2. Validated & Deduplicated Telemetry Events
CREATE TABLE IF NOT EXISTS streaming.telemetry_events (
    event_id VARCHAR(64) PRIMARY KEY,
    race_id VARCHAR(64) NOT NULL,
    event_timestamp TIMESTAMPTZ NOT NULL,
    driver_id VARCHAR(10) NOT NULL,
    lap_number INTEGER NOT NULL,
    time_seconds DOUBLE PRECISION,
    distance_m DOUBLE PRECISION,
    speed_kmh DOUBLE PRECISION NOT NULL,
    throttle_pct DOUBLE PRECISION NOT NULL,
    is_braking INTEGER,
    rpm INTEGER,
    gear INTEGER,
    drs INTEGER,
    lap_classification VARCHAR(32),
    x_m DOUBLE PRECISION,
    y_m DOUBLE PRECISION,
    accel_longitudinal_mps2 DOUBLE PRECISION,
    g_longitudinal DOUBLE PRECISION,
    g_lateral DOUBLE PRECISION,
    g_combined DOUBLE PRECISION,
    kafka_topic VARCHAR(64),
    kafka_partition INTEGER,
    kafka_offset BIGINT,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_streaming_events_driver ON streaming.telemetry_events (driver_id);
CREATE INDEX IF NOT EXISTS idx_streaming_events_ts ON streaming.telemetry_events (event_timestamp);
CREATE INDEX IF NOT EXISTS idx_streaming_events_race ON streaming.telemetry_events (race_id);
CREATE INDEX IF NOT EXISTS idx_streaming_events_driver_lap ON streaming.telemetry_events (driver_id, lap_number);

-- 3. Driver Summary Metrics (Cumulative / Session-Level)
CREATE TABLE IF NOT EXISTS streaming.driver_telemetry_metrics (
    race_id VARCHAR(64) NOT NULL,
    driver_id VARCHAR(10) NOT NULL,
    sample_count BIGINT NOT NULL,
    avg_speed_kmh DOUBLE PRECISION NOT NULL,
    max_speed_kmh DOUBLE PRECISION NOT NULL,
    avg_throttle_pct DOUBLE PRECISION NOT NULL,
    brake_sample_count BIGINT NOT NULL,
    last_event_timestamp TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (race_id, driver_id)
);

-- 4. Lap Telemetry Metrics (Per-Lap Aggregations)
CREATE TABLE IF NOT EXISTS streaming.lap_telemetry_metrics (
    race_id VARCHAR(64) NOT NULL,
    driver_id VARCHAR(10) NOT NULL,
    lap_number INTEGER NOT NULL,
    sample_count BIGINT NOT NULL,
    top_speed_kmh DOUBLE PRECISION NOT NULL,
    avg_lap_speed_kmh DOUBLE PRECISION NOT NULL,
    max_lap_distance_m DOUBLE PRECISION NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (race_id, driver_id, lap_number)
);

-- 5. Streaming Batch Audit Log (Safe Retries & Recovery Tracking)
CREATE TABLE IF NOT EXISTS streaming.streaming_batch_audit (
    audit_id BIGSERIAL PRIMARY KEY,
    query_name VARCHAR(128) NOT NULL,
    batch_id BIGINT NOT NULL,
    batch_started_at TIMESTAMPTZ NOT NULL,
    batch_completed_at TIMESTAMPTZ,
    records_received BIGINT NOT NULL DEFAULT 0,
    records_inserted BIGINT NOT NULL DEFAULT 0,
    records_updated BIGINT NOT NULL DEFAULT 0,
    records_rejected BIGINT NOT NULL DEFAULT 0,
    records_duplicate BIGINT NOT NULL DEFAULT 0,
    processing_status VARCHAR(32) NOT NULL,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_query_batch UNIQUE (query_name, batch_id)
);

CREATE INDEX IF NOT EXISTS idx_batch_audit_query ON streaming.streaming_batch_audit (query_name, batch_id);

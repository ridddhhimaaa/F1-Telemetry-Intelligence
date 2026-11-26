-- ==============================================================================
-- PHASE 9: DIMENSIONAL DATA MARTS - SCHEMA & DDL DEFINITIONS
-- Schema: analytics
-- Architecture: Star Schema with Conformed Dimensions and Granular Fact Tables
-- Target: PostgreSQL 16.8
-- ==============================================================================

-- 1. Create dedicated analytics schema
CREATE SCHEMA IF NOT EXISTS analytics;

-- ------------------------------------------------------------------------------
-- 2. DIMENSION TABLES
-- ------------------------------------------------------------------------------

-- Dim Race: Session and Circuit metadata
CREATE TABLE IF NOT EXISTS analytics.dim_race (
    race_key INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    race_id VARCHAR(50) UNIQUE NOT NULL,
    event_name VARCHAR(100) NOT NULL,
    circuit_name VARCHAR(100) NOT NULL,
    year INT NOT NULL,
    round_number INT,
    circuit_length_m DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Dim Driver: Driver biographical and team assignment metadata
CREATE TABLE IF NOT EXISTS analytics.dim_driver (
    driver_key INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    driver_id VARCHAR(10) UNIQUE NOT NULL,
    driver_name VARCHAR(100) NOT NULL,
    team VARCHAR(100) NOT NULL,
    driver_number INT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Dim Lap: Lap attributes, regime classification, and cohort flags
CREATE TABLE IF NOT EXISTS analytics.dim_lap (
    lap_key INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    driver_id VARCHAR(10) NOT NULL,
    lap_number INT NOT NULL,
    lap_classification VARCHAR(50) NOT NULL,
    is_valid_flying_lap BOOLEAN NOT NULL,
    is_vsc_lap BOOLEAN NOT NULL,
    is_start_lap BOOLEAN NOT NULL,
    is_dnf BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_dim_lap_driver_lap UNIQUE (driver_id, lap_number)
);

-- Dim Sector: Circuit sector definitions and characteristics
CREATE TABLE IF NOT EXISTS analytics.dim_sector (
    sector_key INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sector_number INT UNIQUE NOT NULL,
    sector_name VARCHAR(50) NOT NULL,
    characteristics VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Dim Corner: Curvature-derived circuit corners and geometries
CREATE TABLE IF NOT EXISTS analytics.dim_corner (
    corner_key INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    corner_id INT UNIQUE NOT NULL,
    turn_direction VARCHAR(10) NOT NULL,
    is_hairpin BOOLEAN DEFAULT FALSE,
    is_chicane BOOLEAN DEFAULT FALSE,
    min_radius_m DOUBLE PRECISION,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- ------------------------------------------------------------------------------
-- 3. FACT TABLES
-- ------------------------------------------------------------------------------

-- Fact Driver Lap Performance: Lap-level summary performance metrics
-- Grain: 1 row per driver per lap (96 rows in canonical baseline)
CREATE TABLE IF NOT EXISTS analytics.fact_driver_lap_performance (
    lap_fact_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    race_key INT NOT NULL REFERENCES analytics.dim_race(race_key),
    driver_key INT NOT NULL REFERENCES analytics.dim_driver(driver_key),
    lap_key INT NOT NULL REFERENCES analytics.dim_lap(lap_key),
    
    -- Lap timing and distance measures
    lap_time_s DOUBLE PRECISION,
    telemetry_duration_s DOUBLE PRECISION,
    lap_distance_m DOUBLE PRECISION,
    
    -- Velocity profile measures
    speed_mean_kmh DOUBLE PRECISION,
    speed_max_kmh DOUBLE PRECISION,
    speed_min_kmh DOUBLE PRECISION,
    speed_std_kmh DOUBLE PRECISION,
    speed_median_kmh DOUBLE PRECISION,
    
    -- Throttle application measures
    full_throttle_pct DOUBLE PRECISION,
    throttle_mean_pct DOUBLE PRECISION,
    throttle_transitions INT,
    
    -- Braking & dynamics measures
    braking_duration_s DOUBLE PRECISION,
    braking_pct DOUBLE PRECISION,
    braking_events_count INT,
    peak_decel_g DOUBLE PRECISION,
    peak_accel_g DOUBLE PRECISION,
    mean_accel_mps2 DOUBLE PRECISION,
    
    -- Transmission measures
    gear_changes_count INT,
    upshifts_count INT,
    downshifts_count INT,
    most_used_gear INT,
    
    -- Cornering & sector durations
    corners_count INT,
    mean_apex_speed_kmh DOUBLE PRECISION,
    min_apex_speed_kmh DOUBLE PRECISION,
    sector1_duration_s DOUBLE PRECISION,
    sector2_duration_s DOUBLE PRECISION,
    sector3_duration_s DOUBLE PRECISION,
    
    -- Sampling measures
    sample_count INT,
    sampling_frequency_hz DOUBLE PRECISION,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fact_driver_lap UNIQUE (race_key, driver_key, lap_key)
);

-- Fact Driver Sector Performance: Detailed sector progression
-- Grain: 1 row per driver per lap per sector (288 rows in canonical baseline)
CREATE TABLE IF NOT EXISTS analytics.fact_driver_sector_performance (
    sector_fact_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    race_key INT NOT NULL REFERENCES analytics.dim_race(race_key),
    driver_key INT NOT NULL REFERENCES analytics.dim_driver(driver_key),
    lap_key INT NOT NULL REFERENCES analytics.dim_lap(lap_key),
    sector_key INT NOT NULL REFERENCES analytics.dim_sector(sector_key),
    
    -- Sector measures
    sector_duration_s DOUBLE PRECISION,
    speed_mean_kmh DOUBLE PRECISION,
    speed_max_kmh DOUBLE PRECISION,
    speed_min_kmh DOUBLE PRECISION,
    full_throttle_pct DOUBLE PRECISION,
    throttle_mean_pct DOUBLE PRECISION,
    braking_duration_s DOUBLE PRECISION,
    peak_decel_g DOUBLE PRECISION,
    most_used_gear INT,
    gear_shifts_count INT,
    corners_count INT,
    samples_count INT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fact_driver_sector UNIQUE (race_key, driver_key, lap_key, sector_key)
);

-- Fact Driver Corner Performance: Curvature and apex traversal telemetry
-- Grain: 1 row per driver per lap per corner traversal (1,469 rows in canonical baseline)
CREATE TABLE IF NOT EXISTS analytics.fact_driver_corner_performance (
    corner_fact_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    race_key INT NOT NULL REFERENCES analytics.dim_race(race_key),
    driver_key INT NOT NULL REFERENCES analytics.dim_driver(driver_key),
    lap_key INT NOT NULL REFERENCES analytics.dim_lap(lap_key),
    corner_key INT NOT NULL REFERENCES analytics.dim_corner(corner_key),
    
    -- Spatial and traversal measures
    start_distance_m DOUBLE PRECISION,
    apex_distance_m DOUBLE PRECISION,
    end_distance_m DOUBLE PRECISION,
    corner_length_m DOUBLE PRECISION,
    
    -- Velocity and acceleration measures
    entry_speed_kmh DOUBLE PRECISION,
    apex_speed_kmh DOUBLE PRECISION,
    exit_speed_kmh DOUBLE PRECISION,
    speed_loss_kmh DOUBLE PRECISION,
    exit_accel_kmh DOUBLE PRECISION,
    corner_duration_s DOUBLE PRECISION,
    min_radius_m DOUBLE PRECISION,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fact_driver_corner UNIQUE (race_key, driver_key, lap_key, corner_key)
);

-- Fact Telemetry Summary: High-level vehicle behaviour aggregate per lap
-- Grain: 1 row per driver per lap (96 rows)
CREATE TABLE IF NOT EXISTS analytics.fact_telemetry_summary (
    telemetry_summary_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    race_key INT NOT NULL REFERENCES analytics.dim_race(race_key),
    driver_key INT NOT NULL REFERENCES analytics.dim_driver(driver_key),
    lap_key INT NOT NULL REFERENCES analytics.dim_lap(lap_key),
    
    -- Sample distributions
    total_samples INT NOT NULL,
    avg_speed_kmh DOUBLE PRECISION NOT NULL,
    max_speed_kmh DOUBLE PRECISION NOT NULL,
    avg_throttle_pct DOUBLE PRECISION NOT NULL,
    full_throttle_samples INT NOT NULL,
    full_throttle_pct DOUBLE PRECISION NOT NULL,
    braking_samples INT NOT NULL,
    braking_pct DOUBLE PRECISION NOT NULL,
    coasting_samples INT NOT NULL,
    coasting_pct DOUBLE PRECISION NOT NULL,
    drs_active_samples INT NOT NULL,
    drs_active_pct DOUBLE PRECISION NOT NULL,
    avg_rpm DOUBLE PRECISION,
    max_rpm INT,
    avg_g_combined DOUBLE PRECISION,
    max_g_combined DOUBLE PRECISION,
    max_g_lateral DOUBLE PRECISION,
    max_g_longitudinal DOUBLE PRECISION,
    total_gear_shifts INT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fact_telemetry_summary UNIQUE (race_key, driver_key, lap_key)
);

-- Fact Streaming Operations: Operational health and micro-batch throughput
-- Grain: 1 row per streaming micro-batch (40 rows)
CREATE TABLE IF NOT EXISTS analytics.fact_streaming_operations (
    streaming_op_key BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    audit_id BIGINT UNIQUE NOT NULL,
    query_name VARCHAR(100) NOT NULL,
    batch_id BIGINT NOT NULL,
    batch_started_at TIMESTAMPTZ NOT NULL,
    batch_completed_at TIMESTAMPTZ,
    batch_duration_ms DOUBLE PRECISION,
    records_received BIGINT NOT NULL,
    records_inserted BIGINT NOT NULL,
    records_updated BIGINT NOT NULL,
    records_rejected BIGINT NOT NULL,
    records_duplicate BIGINT NOT NULL,
    duplicate_rate_pct DOUBLE PRECISION NOT NULL,
    throughput_records_per_sec DOUBLE PRECISION NOT NULL,
    processing_status VARCHAR(50) NOT NULL,
    has_error BOOLEAN NOT NULL,
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fact_streaming_query_batch UNIQUE (query_name, batch_id)
);

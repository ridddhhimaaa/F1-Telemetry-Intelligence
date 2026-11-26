-- ==============================================================================
-- PHASE 9: DATA MART INDEX OPTIMIZATION
-- Schema: analytics
-- Target: High-throughput dimensional joins, filtering on clean cohorts,
--         ranking, and aggregation queries.
-- ==============================================================================

-- 1. Dimension indexes
CREATE INDEX IF NOT EXISTS idx_dim_lap_classification 
    ON analytics.dim_lap USING btree (lap_classification);

CREATE INDEX IF NOT EXISTS idx_dim_lap_clean_flying 
    ON analytics.dim_lap USING btree (is_valid_flying_lap) 
    WHERE (is_valid_flying_lap = TRUE);

CREATE INDEX IF NOT EXISTS idx_dim_driver_team 
    ON analytics.dim_driver USING btree (team, driver_id);

CREATE INDEX IF NOT EXISTS idx_dim_corner_lookup 
    ON analytics.dim_corner USING btree (corner_id, turn_direction);

-- 2. Fact Driver Lap Performance indexes
CREATE INDEX IF NOT EXISTS idx_fact_lap_driver_lookup 
    ON analytics.fact_driver_lap_performance USING btree (driver_key, lap_key);

CREATE INDEX IF NOT EXISTS idx_fact_lap_timing 
    ON analytics.fact_driver_lap_performance USING btree (lap_time_s ASC NULLS LAST);

CREATE INDEX IF NOT EXISTS idx_fact_lap_speed_max 
    ON analytics.fact_driver_lap_performance USING btree (speed_max_kmh DESC);

-- 3. Fact Driver Sector Performance indexes
CREATE INDEX IF NOT EXISTS idx_fact_sector_lookup 
    ON analytics.fact_driver_sector_performance USING btree (sector_key, driver_key);

CREATE INDEX IF NOT EXISTS idx_fact_sector_duration 
    ON analytics.fact_driver_sector_performance USING btree (sector_key, sector_duration_s ASC NULLS LAST);

-- 4. Fact Driver Corner Performance indexes
CREATE INDEX IF NOT EXISTS idx_fact_corner_lookup 
    ON analytics.fact_driver_corner_performance USING btree (corner_key, apex_speed_kmh);

CREATE INDEX IF NOT EXISTS idx_fact_corner_driver 
    ON analytics.fact_driver_corner_performance USING btree (driver_key, corner_key);

-- 5. Fact Telemetry Summary indexes
CREATE INDEX IF NOT EXISTS idx_fact_telemetry_driver 
    ON analytics.fact_telemetry_summary USING btree (driver_key, lap_key);

CREATE INDEX IF NOT EXISTS idx_fact_telemetry_speed_throttle 
    ON analytics.fact_telemetry_summary USING btree (avg_speed_kmh, avg_throttle_pct);

-- 6. Fact Streaming Operations indexes
CREATE INDEX IF NOT EXISTS idx_fact_streaming_status 
    ON analytics.fact_streaming_operations USING btree (processing_status, has_error);

CREATE INDEX IF NOT EXISTS idx_fact_streaming_batch 
    ON analytics.fact_streaming_operations USING btree (query_name, batch_id);

-- ==============================================================================
-- PHASE 9: RACE INTELLIGENCE MART
-- Schema: analytics
-- Domain: Session and Circuit Overview, Fastest Laps, Sector Benchmarks
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. ANALYTICAL VIEWS
-- ------------------------------------------------------------------------------

-- View: Overall Race & Session Telemetry Summary
CREATE OR REPLACE VIEW analytics.v_race_summary AS
SELECT 
    r.race_id,
    r.event_name,
    r.circuit_name,
    r.year,
    r.circuit_length_m,
    COUNT(DISTINCT d.driver_id) AS total_participating_drivers,
    COUNT(f.lap_fact_id) AS total_laps_analyzed,
    SUM(CASE WHEN l.is_valid_flying_lap THEN 1 ELSE 0 END) AS total_clean_flying_laps,
    SUM(CASE WHEN l.is_vsc_lap THEN 1 ELSE 0 END) AS total_vsc_laps,
    SUM(CASE WHEN l.is_start_lap THEN 1 ELSE 0 END) AS total_start_laps,
    SUM(CASE WHEN l.is_dnf THEN 1 ELSE 0 END) AS total_dnf_laps,
    ROUND(SUM(COALESCE(f.lap_distance_m, r.circuit_length_m))::numeric / 1000.0, 2) AS total_distance_km,
    SUM(f.sample_count) AS total_telemetry_samples,
    ROUND(AVG(CASE WHEN l.is_valid_flying_lap THEN f.speed_mean_kmh END)::numeric, 3) AS avg_clean_flying_speed_kmh,
    ROUND(MAX(f.speed_max_kmh)::numeric, 3) AS max_race_speed_kmh,
    ROUND(AVG(CASE WHEN l.is_valid_flying_lap THEN f.lap_time_s END)::numeric, 3) AS avg_clean_lap_time_s,
    ROUND(MIN(CASE WHEN l.is_valid_flying_lap THEN f.lap_time_s END)::numeric, 3) AS fastest_valid_lap_s
FROM analytics.fact_driver_lap_performance f
JOIN analytics.dim_race r ON r.race_key = f.race_key
JOIN analytics.dim_driver d ON d.driver_key = f.driver_key
JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
GROUP BY r.race_id, r.event_name, r.circuit_name, r.year, r.circuit_length_m;

-- View: Fastest Valid Flying Laps Ranking (Clean Cohort)
CREATE OR REPLACE VIEW analytics.v_race_fastest_laps AS
WITH clean_laps AS (
    SELECT 
        d.driver_id,
        d.driver_name,
        d.team,
        l.lap_number,
        f.lap_time_s,
        f.speed_mean_kmh,
        f.speed_max_kmh,
        f.sector1_duration_s,
        f.sector2_duration_s,
        f.sector3_duration_s
    FROM analytics.fact_driver_lap_performance f
    JOIN analytics.dim_driver d ON d.driver_key = f.driver_key
    JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
    WHERE l.is_valid_flying_lap = TRUE
      AND f.lap_time_s IS NOT NULL
)
SELECT 
    RANK() OVER (ORDER BY lap_time_s ASC) AS session_rank,
    driver_id,
    driver_name,
    team,
    lap_number,
    ROUND(lap_time_s::numeric, 3) AS lap_time_s,
    ROUND((lap_time_s - FIRST_VALUE(lap_time_s) OVER (ORDER BY lap_time_s ASC))::numeric, 3) AS gap_to_p1_s,
    ROUND(speed_mean_kmh::numeric, 3) AS avg_speed_kmh,
    ROUND(speed_max_kmh::numeric, 3) AS max_speed_kmh,
    ROUND(sector1_duration_s::numeric, 3) AS sector1_s,
    ROUND(sector2_duration_s::numeric, 3) AS sector2_s,
    ROUND(sector3_duration_s::numeric, 3) AS sector3_s
FROM clean_laps;

-- View: Sector Benchmarks & Theoretical Best Lap
CREATE OR REPLACE VIEW analytics.v_race_sector_benchmarks AS
WITH clean_sectors AS (
    SELECT 
        s_dim.sector_number,
        s_dim.sector_name,
        s_dim.characteristics,
        d.driver_id,
        d.driver_name,
        d.team,
        l.lap_number,
        f.sector_duration_s,
        f.speed_mean_kmh,
        f.speed_max_kmh
    FROM analytics.fact_driver_sector_performance f
    JOIN analytics.dim_sector s_dim ON s_dim.sector_key = f.sector_key
    JOIN analytics.dim_driver d ON d.driver_key = f.driver_key
    JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
    WHERE l.is_valid_flying_lap = TRUE
      AND f.sector_duration_s IS NOT NULL
),
best_per_sector AS (
    SELECT 
        sector_number,
        sector_name,
        characteristics,
        MIN(sector_duration_s) AS best_duration_s,
        ROUND(AVG(sector_duration_s)::numeric, 3) AS avg_duration_s,
        ROUND(AVG(speed_mean_kmh)::numeric, 3) AS avg_speed_kmh,
        ROUND(MAX(speed_max_kmh)::numeric, 3) AS max_speed_kmh
    FROM clean_sectors
    GROUP BY sector_number, sector_name, characteristics
),
fastest_driver_per_sector AS (
    SELECT DISTINCT ON (cs.sector_number)
        cs.sector_number,
        cs.driver_id AS best_driver,
        cs.driver_name AS best_driver_name,
        cs.team AS best_team,
        cs.lap_number AS best_lap,
        cs.sector_duration_s
    FROM clean_sectors cs
    ORDER BY cs.sector_number, cs.sector_duration_s ASC, cs.driver_id ASC
)
SELECT 
    b.sector_number,
    b.sector_name,
    f.best_driver,
    f.best_team,
    f.best_lap,
    ROUND(b.best_duration_s::numeric, 3) AS best_sector_time_s,
    b.avg_duration_s AS avg_sector_time_s,
    b.avg_speed_kmh,
    b.max_speed_kmh,
    b.characteristics
FROM best_per_sector b
JOIN fastest_driver_per_sector f ON f.sector_number = b.sector_number
ORDER BY b.sector_number;

-- ------------------------------------------------------------------------------
-- 2. REUSABLE ANALYTICAL QUERIES
-- ------------------------------------------------------------------------------

-- Query 1: Session Overview and Telemetry Coverage
SELECT * FROM analytics.v_race_summary;

-- Query 2: Top 10 Clean Flying Laps
SELECT * FROM analytics.v_race_fastest_laps LIMIT 10;

-- Query 3: Theoretical Optimal Lap vs Actual Fastest Lap
WITH sector_bests AS (
    SELECT SUM(best_sector_time_s) AS theoretical_best_lap_s
    FROM analytics.v_race_sector_benchmarks
),
actual_best AS (
    SELECT driver_id, driver_name, team, lap_number, lap_time_s AS actual_fastest_lap_s
    FROM analytics.v_race_fastest_laps
    WHERE session_rank = 1
)
SELECT 
    a.driver_id,
    a.driver_name,
    a.team,
    a.lap_number,
    a.actual_fastest_lap_s,
    s.theoretical_best_lap_s,
    ROUND((a.actual_fastest_lap_s - s.theoretical_best_lap_s)::numeric, 3) AS delta_to_theoretical_s,
    CASE 
        WHEN (a.actual_fastest_lap_s - s.theoretical_best_lap_s) <= 0.001 
        THEN 'Flawless Optimal Execution'
        ELSE 'Theoretical Sector Improvement Available'
    END AS execution_assessment
FROM actual_best a
CROSS JOIN sector_bests s;

-- Query 4: Sector Speed and Duration Breakdown
SELECT * FROM analytics.v_race_sector_benchmarks;

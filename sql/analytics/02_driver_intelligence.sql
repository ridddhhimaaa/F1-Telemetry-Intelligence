-- ==============================================================================
-- PHASE 9: DRIVER INTELLIGENCE MART
-- Schema: analytics
-- Domain: Driver Performance, Consistency, Throttle/Braking Dynamics, Head-to-Head
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. ANALYTICAL VIEWS
-- ------------------------------------------------------------------------------

-- View: Driver Performance Summary (Comparative Clean Flying Lap Cohort)
CREATE OR REPLACE VIEW analytics.v_driver_performance_summary AS
WITH driver_clean_laps AS (
    SELECT 
        d.driver_id,
        d.driver_name,
        d.team,
        d.driver_number,
        COUNT(f.lap_fact_id) AS total_laps,
        SUM(CASE WHEN l.is_valid_flying_lap THEN 1 ELSE 0 END) AS clean_flying_laps,
        MIN(CASE WHEN l.is_valid_flying_lap THEN f.lap_time_s END) AS best_lap_time_s,
        AVG(CASE WHEN l.is_valid_flying_lap THEN f.lap_time_s END) AS avg_lap_time_s,
        STDDEV_POP(CASE WHEN l.is_valid_flying_lap THEN f.lap_time_s END) AS stddev_lap_time_s,
        AVG(CASE WHEN l.is_valid_flying_lap THEN f.speed_mean_kmh END) AS avg_clean_speed_kmh,
        MAX(CASE WHEN l.is_valid_flying_lap THEN f.speed_max_kmh END) AS max_clean_speed_kmh,
        STDDEV_POP(CASE WHEN l.is_valid_flying_lap THEN f.speed_mean_kmh END) AS stddev_speed_kmh,
        AVG(CASE WHEN l.is_valid_flying_lap THEN f.throttle_mean_pct END) AS avg_throttle_pct,
        AVG(CASE WHEN l.is_valid_flying_lap THEN f.full_throttle_pct END) AS avg_full_throttle_pct,
        SUM(CASE WHEN l.is_valid_flying_lap THEN f.braking_duration_s END) AS total_clean_braking_s,
        AVG(CASE WHEN l.is_valid_flying_lap THEN f.braking_pct END) AS avg_braking_pct,
        MIN(CASE WHEN l.is_valid_flying_lap THEN f.peak_decel_g END) AS peak_decel_g,
        AVG(CASE WHEN l.is_valid_flying_lap THEN f.mean_apex_speed_kmh END) AS avg_apex_speed_kmh
    FROM analytics.fact_driver_lap_performance f
    JOIN analytics.dim_driver d ON d.driver_key = f.driver_key
    JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
    GROUP BY d.driver_id, d.driver_name, d.team, d.driver_number
),
telemetry_summary_drs AS (
    SELECT 
        d.driver_id,
        AVG(CASE WHEN l.is_valid_flying_lap THEN t.drs_active_pct END) AS avg_drs_active_pct
    FROM analytics.fact_telemetry_summary t
    JOIN analytics.dim_driver d ON d.driver_key = t.driver_key
    JOIN analytics.dim_lap l ON l.lap_key = t.lap_key
    GROUP BY d.driver_id
)
SELECT 
    dcl.driver_id,
    dcl.driver_name,
    dcl.team,
    dcl.driver_number,
    dcl.total_laps,
    dcl.clean_flying_laps,
    ROUND(dcl.best_lap_time_s::numeric, 3) AS best_lap_time_s,
    DENSE_RANK() OVER (ORDER BY dcl.best_lap_time_s ASC NULLS LAST) AS pace_rank,
    ROUND(dcl.avg_lap_time_s::numeric, 3) AS avg_lap_time_s,
    ROUND(COALESCE(dcl.stddev_lap_time_s, 0.0)::numeric, 3) AS lap_time_stddev_s,
    ROUND(dcl.avg_clean_speed_kmh::numeric, 3) AS avg_clean_speed_kmh,
    ROUND(dcl.max_clean_speed_kmh::numeric, 3) AS max_clean_speed_kmh,
    ROUND(COALESCE(dcl.stddev_speed_kmh, 0.0)::numeric, 3) AS speed_stddev_kmh,
    ROUND(dcl.avg_throttle_pct::numeric, 2) AS avg_throttle_pct,
    ROUND(dcl.avg_full_throttle_pct::numeric, 2) AS full_throttle_pct,
    ROUND(dcl.total_clean_braking_s::numeric, 2) AS total_clean_braking_s,
    ROUND(dcl.avg_braking_pct::numeric, 2) AS braking_pct,
    ROUND(dcl.peak_decel_g::numeric, 2) AS peak_decel_g,
    ROUND(COALESCE(td.avg_drs_active_pct, 0.0)::numeric, 2) AS drs_active_pct,
    ROUND(dcl.avg_apex_speed_kmh::numeric, 2) AS avg_apex_speed_kmh
FROM driver_clean_laps dcl
LEFT JOIN telemetry_summary_drs td ON td.driver_id = dcl.driver_id
ORDER BY pace_rank ASC, dcl.avg_clean_speed_kmh DESC;

-- View: Teammate Intra-Team Pace Comparison
CREATE OR REPLACE VIEW analytics.v_teammate_comparison AS
WITH team_pairs AS (
    SELECT 
        team,
        driver_id,
        driver_name,
        best_lap_time_s,
        avg_clean_speed_kmh,
        full_throttle_pct,
        braking_pct,
        ROW_NUMBER() OVER (PARTITION BY team ORDER BY best_lap_time_s ASC NULLS LAST) AS team_rank
    FROM analytics.v_driver_performance_summary
    WHERE clean_flying_laps > 0
),
team_leaders AS (
    SELECT * FROM team_pairs WHERE team_rank = 1
),
team_followers AS (
    SELECT * FROM team_pairs WHERE team_rank = 2
)
SELECT 
    l.team,
    l.driver_id AS leader_driver,
    l.best_lap_time_s AS leader_best_lap_s,
    f.driver_id AS follower_driver,
    f.best_lap_time_s AS follower_best_lap_s,
    ROUND((f.best_lap_time_s - l.best_lap_time_s)::numeric, 3) AS team_delta_s,
    ROUND((l.avg_clean_speed_kmh - f.avg_clean_speed_kmh)::numeric, 2) AS speed_delta_kmh,
    ROUND((l.full_throttle_pct - f.full_throttle_pct)::numeric, 2) AS throttle_pct_delta
FROM team_leaders l
JOIN team_followers f ON f.team = l.team
ORDER BY team_delta_s DESC;

-- ------------------------------------------------------------------------------
-- 2. REUSABLE ANALYTICAL QUERIES
-- ------------------------------------------------------------------------------

-- Query 1: Driver Standings Ranked by Fastest Valid Flying Lap
SELECT 
    pace_rank,
    driver_id,
    driver_name,
    team,
    best_lap_time_s,
    avg_clean_speed_kmh,
    max_clean_speed_kmh,
    lap_time_stddev_s AS consistency_metric_s
FROM analytics.v_driver_performance_summary
WHERE clean_flying_laps > 0
ORDER BY pace_rank ASC;

-- Query 2: Throttle, Braking, and DRS Behavioral Profiling
SELECT 
    driver_id,
    team,
    avg_throttle_pct,
    full_throttle_pct,
    braking_pct,
    peak_decel_g,
    drs_active_pct,
    avg_apex_speed_kmh
FROM analytics.v_driver_performance_summary
WHERE clean_flying_laps > 0
ORDER BY full_throttle_pct DESC;

-- Query 3: Head-to-Head Driver Comparison (Max Verstappen vs Lewis Hamilton)
SELECT 
    metric,
    ver_value,
    ham_value,
    ROUND((ver_value - ham_value)::numeric, 3) AS ver_minus_ham_delta
FROM (
    SELECT 
        'Best Lap Time (s)' AS metric,
        MAX(CASE WHEN driver_id = 'VER' THEN best_lap_time_s END) AS ver_value,
        MAX(CASE WHEN driver_id = 'HAM' THEN best_lap_time_s END) AS ham_value
    FROM analytics.v_driver_performance_summary
    UNION ALL
    SELECT 
        'Average Clean Speed (km/h)',
        MAX(CASE WHEN driver_id = 'VER' THEN avg_clean_speed_kmh END),
        MAX(CASE WHEN driver_id = 'HAM' THEN avg_clean_speed_kmh END)
    FROM analytics.v_driver_performance_summary
    UNION ALL
    SELECT 
        'Maximum Clean Speed (km/h)',
        MAX(CASE WHEN driver_id = 'VER' THEN max_clean_speed_kmh END),
        MAX(CASE WHEN driver_id = 'HAM' THEN max_clean_speed_kmh END)
    FROM analytics.v_driver_performance_summary
    UNION ALL
    SELECT 
        'Full Throttle %',
        MAX(CASE WHEN driver_id = 'VER' THEN full_throttle_pct END),
        MAX(CASE WHEN driver_id = 'HAM' THEN full_throttle_pct END)
    FROM analytics.v_driver_performance_summary
    UNION ALL
    SELECT 
        'Braking %',
        MAX(CASE WHEN driver_id = 'VER' THEN braking_pct END),
        MAX(CASE WHEN driver_id = 'HAM' THEN braking_pct END)
    FROM analytics.v_driver_performance_summary
    UNION ALL
    SELECT 
        'DRS Active %',
        MAX(CASE WHEN driver_id = 'VER' THEN drs_active_pct END),
        MAX(CASE WHEN driver_id = 'HAM' THEN drs_active_pct END)
    FROM analytics.v_driver_performance_summary
    UNION ALL
    SELECT 
        'Mean Apex Speed (km/h)',
        MAX(CASE WHEN driver_id = 'VER' THEN avg_apex_speed_kmh END),
        MAX(CASE WHEN driver_id = 'HAM' THEN avg_apex_speed_kmh END)
    FROM analytics.v_driver_performance_summary
) h2h;

-- Query 4: Intra-Team Pace Gap Analysis
SELECT * FROM analytics.v_teammate_comparison;

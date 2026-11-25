-- ==============================================================================
-- 08_window_functions.sql
-- F1 Telemetry Intelligence - Category E: Analytical Window Functions
-- ==============================================================================
-- Demonstrates:
--   - ROW_NUMBER, RANK, DENSE_RANK
--   - LAG, LEAD (instantaneous deltas, look-ahead and look-behind)
--   - NTILE (quartile and decile segmentation)
--   - Running totals (progressive cumulative distance, energy, duration)
--   - Moving averages (rolling centered smoothing window)
--   - Partitioned rankings (by team, driver, and classification)
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- Query 1: Lap Ranking: Partitioned Rankings with ROW_NUMBER, RANK, DENSE_RANK
-- Demonstrates: RANK() overall session, DENSE_RANK() by team, ROW_NUMBER() per driver
-- ------------------------------------------------------------------------------
SELECT 
    l.driver_id,
    d.team,
    l.lap_number,
    l.lap_time_s,
    l.lap_classification,
    -- Session overall rank among clean flying laps
    RANK() OVER (
        ORDER BY l.lap_time_s ASC
    ) AS session_lap_rank,
    -- Dense rank by team
    DENSE_RANK() OVER (
        PARTITION BY d.team 
        ORDER BY l.lap_time_s ASC
    ) AS team_lap_rank,
    -- Row number within driver laps (personal best ordering)
    ROW_NUMBER() OVER (
        PARTITION BY l.driver_id 
        ORDER BY l.lap_time_s ASC
    ) AS driver_personal_best_order
FROM laps l
JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY session_lap_rank ASC;

-- ------------------------------------------------------------------------------
-- Query 2: Telemetry Dynamics Tracking with LAG and LEAD
-- Demonstrates: LAG (previous sample), LEAD (next sample), delta calculation
-- ------------------------------------------------------------------------------
SELECT 
    t.driver_id,
    t.lap_number,
    t.telemetry_id,
    t.distance_m,
    t.speed_kmh,
    -- Previous sample speed
    LAG(t.speed_kmh, 1) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.telemetry_id
    ) AS prev_speed_kmh,
    -- Next sample speed
    LEAD(t.speed_kmh, 1) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.telemetry_id
    ) AS next_speed_kmh,
    -- Speed delta from previous sample
    ROUND(
        (t.speed_kmh - LAG(t.speed_kmh, 1) OVER (
            PARTITION BY t.driver_id, t.lap_number 
            ORDER BY t.telemetry_id
        ))::numeric, 2
    ) AS delta_v_kmh,
    t.accel_longitudinal_mps2,
    t.throttle_pct,
    t.is_braking
FROM telemetry_features t
WHERE t.driver_id = 'VER' AND t.lap_number = 4
ORDER BY t.telemetry_id
LIMIT 30;

-- ------------------------------------------------------------------------------
-- Query 3: Rolling Smoothed Speed & Acceleration via Centered Moving Average
-- Demonstrates: 5-sample centered moving average (ROWS BETWEEN 2 PRECEDING AND 2 FOLLOWING)
-- ------------------------------------------------------------------------------
SELECT 
    t.driver_id,
    t.lap_number,
    t.telemetry_id,
    t.distance_m,
    t.speed_kmh AS raw_speed_kmh,
    ROUND(AVG(t.speed_kmh) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.telemetry_id 
        ROWS BETWEEN 2 PRECEDING AND 2 FOLLOWING
    )::numeric, 2) AS moving_avg_speed_kmh,
    t.accel_longitudinal_mps2 AS raw_accel_long,
    ROUND(AVG(t.accel_longitudinal_mps2) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.telemetry_id 
        ROWS BETWEEN 2 PRECEDING AND 2 FOLLOWING
    )::numeric, 3) AS moving_avg_accel_long
FROM telemetry_features t
WHERE t.driver_id = 'VER' AND t.lap_number = 4
ORDER BY t.telemetry_id
LIMIT 30;

-- ------------------------------------------------------------------------------
-- Query 4: Progressive Cumulative Running Totals and Extremes
-- Demonstrates: Running total and running max/min (ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
-- ------------------------------------------------------------------------------
SELECT 
    t.driver_id,
    t.lap_number,
    t.distance_m,
    t.speed_kmh,
    -- Running maximum speed attained so far on this lap
    MAX(t.speed_kmh) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.distance_m 
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS running_max_speed_kmh,
    -- Running minimum speed experienced so far on this lap
    MIN(t.speed_kmh) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.distance_m 
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS running_min_speed_kmh,
    -- Running cumulative full-throttle time
    ROUND(SUM(CASE WHEN t.is_full_throttle = 1 THEN 0.05 ELSE 0.0 END) OVER (
        PARTITION BY t.driver_id, t.lap_number 
        ORDER BY t.distance_m 
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )::numeric, 2) AS running_wot_time_s,
    t.drs
FROM telemetry_features t
WHERE t.driver_id = 'HAM' AND t.lap_number = 4
ORDER BY t.distance_m
LIMIT 30;

-- ------------------------------------------------------------------------------
-- Query 5: Percentile Segmentation via NTILE and CUME_DIST
-- Demonstrates: NTILE(4) quartile segmentation and CUME_DIST() cumulative probability
-- ------------------------------------------------------------------------------
SELECT 
    c.corner_id,
    c.driver_id,
    c.apex_speed_kmh,
    NTILE(4) OVER (
        PARTITION BY c.corner_id 
        ORDER BY c.apex_speed_kmh DESC
    ) AS apex_speed_quartile,
    ROUND(CUME_DIST() OVER (
        PARTITION BY c.corner_id 
        ORDER BY c.apex_speed_kmh ASC
    )::numeric, 3) AS apex_speed_percentile
FROM corners c
JOIN laps l ON c.driver_id = l.driver_id AND c.lap_number = l.lap_number
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY c.corner_id ASC, apex_speed_percentile DESC
LIMIT 35;

-- ------------------------------------------------------------------------------
-- Query 6: Sector-Level Performance Rankings within Driver and Session
-- Demonstrates: DENSE_RANK() by sector and ROW_NUMBER() by driver-sector
-- ------------------------------------------------------------------------------
SELECT
    s.sector,
    s.driver_id,
    s.lap_number,
    s.sector_duration_s,
    s.speed_mean_kmh,
    -- Overall rank for this sector across all clean laps in session
    RANK() OVER (
        PARTITION BY s.sector 
        ORDER BY s.sector_duration_s ASC
    ) AS sector_session_rank,
    -- Personal rank for this sector across driver's own laps
    ROW_NUMBER() OVER (
        PARTITION BY s.sector, s.driver_id 
        ORDER BY s.sector_duration_s ASC
    ) AS driver_sector_rank
FROM sectors s
JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY s.sector ASC, sector_session_rank ASC
LIMIT 30;

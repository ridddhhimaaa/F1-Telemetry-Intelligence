-- ==============================================================================
-- 09_advanced_telemetry_analysis.sql
-- F1 Telemetry Intelligence - Category 6 & 7: Driver, Sector & Corner Analytics
-- ==============================================================================
-- Demonstrates:
--   - Speed trap extraction and max speed points
--   - Corner apex delta benchmarking
--   - Regime-isolated sector pace deficits
--   - Head-to-head distance-sliced telemetry comparisons (VER vs HAM)
--   - Braking signature & heavy deceleration points (Turn 6 hairpin approach)
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- Query 1: Maximum Speed Point & Speed Trap Analysis (Clean Flying Laps Only)
-- Demonstrates: Extracting exact track distance, gear, DRS, and throttle at peak speed
-- ------------------------------------------------------------------------------
WITH RankedSpeeds AS (
    SELECT 
        t.driver_id,
        d.team,
        t.lap_number,
        t.distance_m,
        t.speed_kmh,
        t.gear,
        t.drs,
        t.throttle_pct,
        ROW_NUMBER() OVER (
            PARTITION BY t.driver_id 
            ORDER BY t.speed_kmh DESC
        ) AS speed_rank
    FROM telemetry_features t
    JOIN drivers d ON t.driver_id = d.driver_id
    JOIN laps l ON t.driver_id = l.driver_id AND t.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
)
SELECT 
    driver_id,
    team,
    lap_number,
    ROUND(distance_m::numeric, 1) AS trap_distance_m,
    speed_kmh AS max_speed_kmh,
    gear,
    drs,
    throttle_pct
FROM RankedSpeeds
WHERE speed_rank = 1
ORDER BY max_speed_kmh DESC;

-- ------------------------------------------------------------------------------
-- Query 2: Corner Apex Delta Benchmark: Each Driver vs Session Apex Benchmark
-- Demonstrates: Evaluating minimum apex speed deficit against track benchmark
-- ------------------------------------------------------------------------------
WITH CornerBenchmarks AS (
    SELECT 
        c.corner_id,
        MAX(c.apex_speed_kmh) AS benchmark_apex_speed_kmh,
        ROUND(AVG(c.apex_speed_kmh)::numeric, 2) AS field_avg_apex_speed_kmh
    FROM corners c
    JOIN laps l ON c.driver_id = l.driver_id AND c.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY c.corner_id
),
DriverBestCorners AS (
    SELECT 
        c.corner_id,
        c.driver_id,
        MAX(c.apex_speed_kmh) AS driver_apex_speed_kmh,
        MIN(c.speed_loss_kmh) AS driver_min_speed_loss
    FROM corners c
    JOIN laps l ON c.driver_id = l.driver_id AND c.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY c.corner_id, c.driver_id
)
SELECT 
    dbc.corner_id,
    dbc.driver_id,
    dbc.driver_apex_speed_kmh,
    cb.benchmark_apex_speed_kmh AS benchmark_apex_speed_kmh,
    ROUND((dbc.driver_apex_speed_kmh - cb.benchmark_apex_speed_kmh)::numeric, 2) AS apex_delta_to_benchmark,
    ROUND((dbc.driver_apex_speed_kmh - cb.field_avg_apex_speed_kmh)::numeric, 2) AS apex_delta_to_average,
    dbc.driver_min_speed_loss
FROM DriverBestCorners dbc
JOIN CornerBenchmarks cb ON dbc.corner_id = cb.corner_id
WHERE dbc.driver_id IN ('VER', 'HAM', 'LEC', 'NOR', 'ALO')
ORDER BY dbc.corner_id ASC, dbc.driver_apex_speed_kmh DESC;

-- ------------------------------------------------------------------------------
-- Query 3: Sector-Level Deficits Without Regime Mixing
-- Demonstrates: Clean flying sector deltas against benchmark without safety car pollution
-- ------------------------------------------------------------------------------
WITH CleanSectorBenchmarks AS (
    SELECT 
        s.sector,
        MIN(s.sector_duration_s) AS best_sector_time_seconds,
        ROUND(AVG(s.sector_duration_s)::numeric, 3) AS avg_sector_time_seconds
    FROM sectors s
    JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY s.sector
),
DriverPersonalBestSectors AS (
    SELECT 
        s.sector,
        s.driver_id,
        d.team,
        MIN(s.sector_duration_s) AS personal_best_sector_time,
        ROUND(AVG(s.speed_mean_kmh)::numeric, 2) AS avg_speed_kmh,
        MAX(s.speed_max_kmh) AS max_speed_kmh,
        ROUND(AVG(s.full_throttle_pct)::numeric, 2) AS avg_wot_pct
    FROM sectors s
    JOIN drivers d ON s.driver_id = d.driver_id
    JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY s.sector, s.driver_id, d.team
)
SELECT 
    dpb.sector,
    dpb.driver_id,
    dpb.team,
    dpb.personal_best_sector_time,
    csb.best_sector_time_seconds AS benchmark_sector_time,
    ROUND((dpb.personal_best_sector_time - csb.best_sector_time_seconds)::numeric, 3) AS deficit_seconds,
    dpb.avg_speed_kmh,
    dpb.max_speed_kmh,
    dpb.avg_wot_pct
FROM DriverPersonalBestSectors dpb
JOIN CleanSectorBenchmarks csb ON dpb.sector = csb.sector
ORDER BY dpb.sector ASC, deficit_seconds ASC;

-- ------------------------------------------------------------------------------
-- Query 4: Head-to-Head Telemetry Comparison: VER vs HAM on Best Clean Flying Lap
-- Demonstrates: Distance-binned (100m slices) spatial telemetry comparison
-- ------------------------------------------------------------------------------
WITH SlicedTelemetry AS (
    SELECT 
        t.driver_id,
        FLOOR(t.distance_m / 100.0) * 100 AS distance_slice_m,
        AVG(t.speed_kmh) AS mean_speed_kmh,
        AVG(t.throttle_pct) AS mean_throttle_pct,
        AVG(t.is_braking) AS mean_brake_flag,
        AVG(t.accel_longitudinal_mps2) AS mean_accel_long
    FROM telemetry_features t
    JOIN laps l ON t.driver_id = l.driver_id AND t.lap_number = l.lap_number
    WHERE t.driver_id IN ('VER', 'HAM')
      AND l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY t.driver_id, FLOOR(t.distance_m / 100.0) * 100
)
SELECT 
    v.distance_slice_m,
    ROUND(v.mean_speed_kmh::numeric, 2) AS ver_speed_kmh,
    ROUND(h.mean_speed_kmh::numeric, 2) AS ham_speed_kmh,
    ROUND((v.mean_speed_kmh - h.mean_speed_kmh)::numeric, 2) AS delta_speed_kmh,
    ROUND(v.mean_throttle_pct::numeric, 1) AS ver_throttle_pct,
    ROUND(h.mean_throttle_pct::numeric, 1) AS ham_throttle_pct,
    ROUND(v.mean_accel_long::numeric, 2) AS ver_accel_long,
    ROUND(h.mean_accel_long::numeric, 2) AS ham_accel_long
FROM SlicedTelemetry v
JOIN SlicedTelemetry h ON v.distance_slice_m = h.distance_slice_m AND h.driver_id = 'HAM'
WHERE v.driver_id = 'VER'
ORDER BY v.distance_slice_m ASC
LIMIT 40;

-- ------------------------------------------------------------------------------
-- Query 5: Heavy Braking Zone Kinematics (Turn 6 Hairpin Approach)
-- Demonstrates: Spatial windowing on heavy braking zone (distance 1900m to 2150m)
-- ------------------------------------------------------------------------------
SELECT
    t.driver_id,
    ROUND(MIN(t.distance_m)::numeric, 1) AS initial_braking_distance_m,
    ROUND(MAX(t.speed_kmh)::numeric, 1) AS entry_speed_kmh,
    ROUND(MIN(t.speed_kmh)::numeric, 1) AS apex_minimum_speed_kmh,
    ROUND((MAX(t.speed_kmh) - MIN(t.speed_kmh))::numeric, 1) AS speed_scrubbed_kmh,
    ROUND(MIN(t.g_longitudinal)::numeric, 2) AS peak_deceleration_g,
    ROUND(AVG(t.g_combined)::numeric, 2) AS mean_combined_g
FROM telemetry_features t
JOIN laps l ON t.driver_id = l.driver_id AND t.lap_number = l.lap_number
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
  AND t.distance_m BETWEEN 1900.0 AND 2150.0
  AND t.driver_id IN ('VER', 'NOR', 'LEC', 'HAM', 'PIA', 'SAI')
GROUP BY t.driver_id
ORDER BY peak_deceleration_g ASC;

-- ============================================================================
-- 05_basic_analysis.sql
-- F1 Telemetry Intelligence - Category A: Basic SQL Analytics
-- ============================================================================
-- Demonstrates:
--   SELECT, WHERE, ORDER BY, DISTINCT, LIMIT, OFFSET, CASE WHEN,
--   NULL handling (COALESCE, NULLIF, IS NULL), and Aggregate Functions.
-- ============================================================================

-- Query 1: DISTINCT drivers and lap classifications present in the session
-- Demonstrates: SELECT DISTINCT, GROUP BY, ORDER BY, Aggregate COUNT
SELECT DISTINCT
    driver_id,
    lap_classification,
    COUNT(*) AS completed_laps
FROM laps
GROUP BY driver_id, lap_classification
ORDER BY lap_classification, driver_id;

-- Query 2: Clean Flying Laps ranking by lap time with LIMIT
-- Demonstrates: SELECT, WHERE, ORDER BY ASC, LIMIT
SELECT
    driver_id,
    lap_number,
    lap_time_s,
    speed_mean_kmh,
    speed_max_kmh,
    full_throttle_pct
FROM laps
WHERE lap_classification = 'COMPLETE_FLYING_LAP'
    AND lap_time_s IS NOT NULL
ORDER BY lap_time_s ASC
LIMIT 10;

-- Query 3: Driver average flying lap pace with HAVING filter
-- Demonstrates: GROUP BY, HAVING, Aggregate Functions (AVG, MAX, COUNT), ROUND
SELECT
    driver_id,
    COUNT(*) AS flying_laps_count,
    ROUND(AVG(lap_time_s)::numeric, 3) AS avg_lap_time_s,
    ROUND(MIN(lap_time_s)::numeric, 3) AS best_lap_time_s,
    ROUND(AVG(speed_mean_kmh)::numeric, 2) AS avg_speed_kmh,
    ROUND(MAX(speed_max_kmh)::numeric, 2) AS top_speed_kmh
FROM laps
WHERE lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY driver_id
HAVING COUNT(*) >= 2
ORDER BY avg_lap_time_s ASC;

-- Query 4: Categorizing cornering speeds using CASE WHEN
-- Demonstrates: CASE WHEN ... THEN ... ELSE ... END, GROUP BY, Aggregate AVG, MIN
SELECT
    corner_id,
    turn_direction,
    COUNT(*) AS traversals_count,
    ROUND(AVG(apex_speed_kmh)::numeric, 2) AS avg_apex_speed_kmh,
    ROUND(MIN(min_radius_m)::numeric, 1) AS min_radius_m,
    CASE
        WHEN AVG(apex_speed_kmh) < 100.0 THEN 'SLOW_HAIRPIN_CHICANE'
        WHEN AVG(apex_speed_kmh) BETWEEN 100.0 AND 180.0 THEN 'MEDIUM_SPEED_CORNER'
        ELSE 'HIGH_SPEED_SWEEPER'
    END AS corner_severity_class
FROM corners
GROUP BY corner_id, turn_direction
ORDER BY corner_id;

-- Query 5: Telemetry dynamic regime distribution with NULL-safe handling
-- Demonstrates: COALESCE, Window Aggregate SUM() OVER(), Percentage calculation
SELECT
    COALESCE(dynamics_regime, 'UNKNOWN') AS dynamics_regime,
    COUNT(*) AS sample_count,
    ROUND((COUNT(*) * 100.0 / SUM(COUNT(*)) OVER())::numeric, 2) AS share_percentage,
    ROUND(AVG(speed_kmh)::numeric, 2) AS avg_speed_kmh,
    ROUND(AVG(accel_longitudinal_mps2)::numeric, 2) AS avg_accel_mps2
FROM telemetry_features
WHERE lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY dynamics_regime
ORDER BY sample_count DESC;

-- Query 6: Nullability & Boundary Value Handling
-- Demonstrates: IS NULL, IS NOT NULL, COALESCE, NULLIF
SELECT
    driver_id,
    lap_number,
    lap_classification,
    COALESCE(lap_time_s, 0.0) AS safe_lap_time,
    NULLIF(speed_min_kmh, 0.0) AS nonzero_min_speed,
    CASE 
        WHEN lap_time_s IS NULL THEN 'INCOMPLETE_OR_DNF'
        ELSE 'TIMED_LAP'
    END AS timing_status
FROM laps
WHERE lap_time_s IS NULL OR speed_min_kmh = 0.0 OR lap_number = 1
ORDER BY lap_number, driver_id
LIMIT 15;

-- Query 7: Paginated Driver Speed Trap Rankings
-- Demonstrates: ORDER BY, LIMIT, OFFSET
SELECT
    driver_id,
    lap_number,
    speed_max_kmh,
    speed_mean_kmh,
    full_throttle_pct
FROM laps
WHERE lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY speed_max_kmh DESC
LIMIT 5 OFFSET 5;

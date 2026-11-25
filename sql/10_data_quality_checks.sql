-- ==============================================================================
-- 10_data_quality_checks.sql
-- F1 Telemetry Intelligence - Comprehensive Data Quality & Schema Integrity Audits
-- ==============================================================================
-- Demonstrates:
--   1. Critical column null counts across all signals.
--   2. Physical bounds validation (negative speed, extreme acceleration, throttle).
--   3. Gear range validation (0..8).
--   4. Row count audits across all 6 relational tables.
--   5. Foreign key integrity and orphan record detection.
--   6. Clean flying lap classification integrity.
--   7. Primary key uniqueness validation across tables.
--   8. Race identifier standardization & canonical verification ('2024_abu_dhabi').
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- Query 1: Critical Column Null Checks in telemetry_features
-- Validates that essential identifiers and core physical signals contain zero nulls
-- ------------------------------------------------------------------------------
SELECT 
    COUNT(*) AS total_telemetry_rows,
    COUNT(*) - COUNT(driver_id) AS null_driver_id,
    COUNT(*) - COUNT(lap_number) AS null_lap_number,
    COUNT(*) - COUNT(distance_m) AS null_distance,
    COUNT(*) - COUNT(speed_kmh) AS null_speed_kmh,
    COUNT(*) - COUNT(throttle_pct) AS null_throttle_pct,
    COUNT(*) - COUNT(is_braking) AS null_is_braking,
    COUNT(*) - COUNT(gear) AS null_gear,
    COUNT(*) - COUNT(accel_longitudinal_mps2) AS null_accel_long,
    COUNT(*) - COUNT(curvature_m_inv) AS null_curvature
FROM telemetry_features;

-- ------------------------------------------------------------------------------
-- Query 2: Physical Bounds Validation: Negative Speeds and Extreme Accel
-- F1 cars cannot move backwards or exceed physical grip thresholds on dry asphalt
-- ------------------------------------------------------------------------------
SELECT 
    COUNT(*) AS total_samples_checked,
    SUM(CASE WHEN speed_kmh < 0 THEN 1 ELSE 0 END) AS negative_speed_count,
    SUM(CASE WHEN speed_kmh > 400 THEN 1 ELSE 0 END) AS excessive_speed_count,
    SUM(CASE WHEN throttle_pct < 0 OR throttle_pct > 105 THEN 1 ELSE 0 END) AS invalid_throttle_count,
    SUM(CASE WHEN is_braking NOT IN (0, 1) THEN 1 ELSE 0 END) AS invalid_brake_count,
    SUM(CASE WHEN g_combined > 8.0 THEN 1 ELSE 0 END) AS extreme_g_count
FROM telemetry_features;

-- ------------------------------------------------------------------------------
-- Query 3: Gear Range Validation (1..8)
-- Forward gears in 2024 F1 hybrid power units are strictly 1 to 8 (neutral/clutch 0)
-- ------------------------------------------------------------------------------
SELECT 
    gear,
    COUNT(*) AS occurrence_count,
    ROUND((COUNT(*) * 100.0 / (SELECT COUNT(*) FROM telemetry_features))::numeric, 2) AS pct_of_total
FROM telemetry_features
GROUP BY gear
ORDER BY gear ASC;

-- ------------------------------------------------------------------------------
-- Query 4: Row Count Audit: Expected vs Actual across Relational Tables
-- Validates all tables against canonical specifications
-- ------------------------------------------------------------------------------
SELECT 'races' AS table_name, COUNT(*) AS row_count, 1 AS expected_count FROM races
UNION ALL
SELECT 'drivers' AS table_name, COUNT(*) AS row_count, 21 AS expected_count FROM drivers
UNION ALL
SELECT 'laps' AS table_name, COUNT(*) AS row_count, 96 AS expected_count FROM laps
UNION ALL
SELECT 'sectors' AS table_name, COUNT(*) AS row_count, 288 AS expected_count FROM sectors
UNION ALL
SELECT 'corners' AS table_name, COUNT(*) AS row_count, 1469 AS expected_count FROM corners
UNION ALL
SELECT 'telemetry_features' AS table_name, COUNT(*) AS row_count, 72476 AS expected_count FROM telemetry_features;

-- ------------------------------------------------------------------------------
-- Query 5: Foreign Key Integrity & Orphan Records Check
-- Verifies that all child rows link to an existing valid parent record
-- ------------------------------------------------------------------------------
SELECT 'laps -> drivers' AS relationship, COUNT(*) AS orphan_count
FROM laps l 
LEFT JOIN drivers d ON l.driver_id = d.driver_id 
WHERE d.driver_id IS NULL
UNION ALL
SELECT 'sectors -> laps' AS relationship, COUNT(*) AS orphan_count
FROM sectors s 
LEFT JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number 
WHERE l.driver_id IS NULL
UNION ALL
SELECT 'corners -> laps' AS relationship, COUNT(*) AS orphan_count
FROM corners c 
LEFT JOIN laps l ON c.driver_id = l.driver_id AND c.lap_number = l.lap_number 
WHERE l.driver_id IS NULL
UNION ALL
SELECT 'telemetry -> laps' AS relationship, COUNT(*) AS orphan_count
FROM telemetry_features t 
LEFT JOIN laps l ON t.driver_id = l.driver_id AND t.lap_number = l.lap_number 
WHERE l.driver_id IS NULL;

-- ------------------------------------------------------------------------------
-- Query 6: Lap Classification Distribution
-- Ensures clean flying laps, VSC laps, start laps, and DNFs are strictly accounted for
-- ------------------------------------------------------------------------------
SELECT 
    lap_classification,
    COUNT(*) AS lap_count,
    COUNT(DISTINCT driver_id) AS unique_drivers,
    ROUND(MIN(lap_time_s)::numeric, 3) AS min_lap_time,
    ROUND(AVG(lap_time_s)::numeric, 3) AS avg_lap_time,
    ROUND(MAX(lap_time_s)::numeric, 3) AS max_lap_time
FROM laps
GROUP BY lap_classification
ORDER BY lap_count DESC;

-- ------------------------------------------------------------------------------
-- Query 7: Primary Key Uniqueness Verification
-- Ensures zero duplicate primary keys across all relational entities
-- ------------------------------------------------------------------------------
SELECT 'drivers' AS table_name, COUNT(*) - COUNT(DISTINCT driver_id) AS duplicate_pk_count FROM drivers
UNION ALL
SELECT 'laps' AS table_name, COUNT(*) - COUNT(DISTINCT (driver_id, lap_number)) AS duplicate_pk_count FROM laps
UNION ALL
SELECT 'sectors' AS table_name, COUNT(*) - COUNT(DISTINCT (driver_id, lap_number, sector)) AS duplicate_pk_count FROM sectors
UNION ALL
SELECT 'corners' AS table_name, COUNT(*) - COUNT(DISTINCT corner_record_id) AS duplicate_pk_count FROM corners
UNION ALL
SELECT 'telemetry_features' AS table_name, COUNT(*) - COUNT(DISTINCT telemetry_id) AS duplicate_pk_count FROM telemetry_features;

-- ------------------------------------------------------------------------------
-- Query 8: Canonical Race Identifier Verification
-- Ensures race_id is strictly '2024_abu_dhabi' without legacy duplicates
-- ------------------------------------------------------------------------------
SELECT 
    race_id,
    event_name,
    circuit_name,
    year,
    round_number,
    circuit_length_m,
    CASE WHEN race_id = '2024_abu_dhabi' THEN 'CANONICAL_STANDARDIZED' ELSE 'NON_CANONICAL' END AS status
FROM races;

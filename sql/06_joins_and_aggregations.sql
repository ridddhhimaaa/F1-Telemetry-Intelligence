-- ============================================================================
-- 06_joins_and_aggregations.sql
-- F1 Telemetry Intelligence - Category B: Joins & Category C: Aggregations
-- ============================================================================
-- Demonstrates:
--   B. JOINS:
--      - INNER JOIN
--      - LEFT JOIN (identifying active drivers vs inactive roster members like OCO)
--      - FULL OUTER JOIN (cohort comparison across lap selections)
--      - Self Joins (lap-to-lap pace progression)
--      - Multi-table Joins (across drivers, laps, sectors, corners, telemetry)
--   C. AGGREGATIONS:
--      - Driver average speed
--      - Maximum speed
--      - Lap duration
--      - Sector performance
--      - Corner performance
--      - Braking statistics
--      - Throttle statistics
--      - DRS usage
--      - Driver-level comparisons
--      (All driver comparisons strictly respect the clean flying-lap cohort)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- PART 1: RELATIONAL JOINS
-- ----------------------------------------------------------------------------

-- Query 1: Multi-Table INNER JOIN: Driver Details, Lap Performance & Team Pace
-- Demonstrates: INNER JOIN across drivers and laps
SELECT
    d.driver_id,
    d.driver_name,
    d.team,
    l.lap_number,
    l.lap_time_s,
    l.speed_mean_kmh,
    l.speed_max_kmh,
    l.full_throttle_pct,
    l.braking_duration_s
FROM laps l
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY l.lap_time_s ASC
LIMIT 15;

-- Query 2: LEFT JOIN: Driver Roster vs Active Session Participation
-- Demonstrates: LEFT JOIN revealing roster members with zero active laps (Esteban Ocon OCO)
SELECT
    d.driver_id,
    d.driver_name,
    d.team,
    d.driver_number,
    COUNT(l.lap_number) AS total_laps_recorded,
    COUNT(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN 1 END) AS clean_flying_laps,
    ROUND(MIN(l.lap_time_s)::numeric, 3) AS fastest_lap_s,
    CASE 
        WHEN COUNT(l.lap_number) = 0 THEN 'INACTIVE_OR_RESERVE'
        WHEN COUNT(CASE WHEN l.lap_classification = 'COMPLETE_FLYING_LAP' THEN 1 END) = 0 THEN 'NO_CLEAN_FLYING_LAPS'
        ELSE 'ACTIVE_PARTICIPANT'
    END AS participation_status
FROM drivers d
LEFT JOIN laps l ON d.driver_id = l.driver_id
GROUP BY d.driver_id, d.driver_name, d.team, d.driver_number
ORDER BY total_laps_recorded DESC, d.driver_id ASC;

-- Query 3: FULL OUTER JOIN: Driver Lap 4 vs Lap 5 Clean Flying Lap Comparison
-- Demonstrates: FULL OUTER JOIN comparing participation and lap times between Lap 4 and Lap 5
SELECT
    COALESCE(l4.driver_id, l5.driver_id) AS driver_id,
    l4.lap_time_s AS lap4_time_s,
    l5.lap_time_s AS lap5_time_s,
    ROUND((l5.lap_time_s - l4.lap_time_s)::numeric, 3) AS lap5_minus_lap4_delta_s,
    CASE
        WHEN l4.lap_time_s IS NOT NULL AND l5.lap_time_s IS NOT NULL THEN 'BOTH_LAPS_AVAILABLE'
        WHEN l4.lap_time_s IS NOT NULL THEN 'LAP4_ONLY'
        ELSE 'LAP5_ONLY'
    END AS cohort_presence
FROM (
    SELECT driver_id, lap_time_s 
    FROM laps 
    WHERE lap_number = 4 AND lap_classification = 'COMPLETE_FLYING_LAP'
) l4
FULL OUTER JOIN (
    SELECT driver_id, lap_time_s 
    FROM laps 
    WHERE lap_number = 5 AND lap_classification = 'COMPLETE_FLYING_LAP'
) l5 ON l4.driver_id = l5.driver_id
ORDER BY driver_id;

-- Query 4: Self Join: Consecutive Lap Evolution and Pace Delta
-- Demonstrates: Self Join on laps table (laps curr JOIN laps prev)
SELECT
    curr.driver_id,
    prev.lap_number AS prev_lap,
    prev.lap_time_s AS prev_lap_time_s,
    curr.lap_number AS curr_lap,
    curr.lap_time_s AS curr_lap_time_s,
    ROUND((curr.lap_time_s - prev.lap_time_s)::numeric, 3) AS pace_delta_s,
    ROUND((curr.speed_mean_kmh - prev.speed_mean_kmh)::numeric, 2) AS avg_speed_delta_kmh
FROM laps curr
INNER JOIN laps prev 
    ON curr.driver_id = prev.driver_id 
    AND curr.lap_number = prev.lap_number + 1
WHERE curr.lap_classification = 'COMPLETE_FLYING_LAP'
  AND prev.lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY curr.driver_id, curr.lap_number;

-- Query 5: Complex Multi-Table Join across Relational Hierarchy
-- Demonstrates: 4-table join (drivers -> laps -> sectors -> corners)
SELECT
    d.team,
    d.driver_id,
    l.lap_number,
    s.sector,
    ROUND(s.sector_duration_s::numeric, 3) AS sector_duration_s,
    c.corner_id,
    c.apex_speed_kmh,
    c.min_radius_m
FROM drivers d
INNER JOIN laps l ON d.driver_id = l.driver_id
INNER JOIN sectors s ON l.driver_id = s.driver_id AND l.lap_number = s.lap_number
INNER JOIN corners c ON l.driver_id = c.driver_id AND l.lap_number = c.lap_number
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
  AND c.corner_id IN (5, 9)
  AND s.sector = 2
ORDER BY d.team, d.driver_id, c.corner_id
LIMIT 20;

-- ----------------------------------------------------------------------------
-- PART 2: AGGREGATIONS (CLEAN FLYING LAP COHORT)
-- ----------------------------------------------------------------------------

-- Query 6: Driver Average Speed, Maximum Speed, and Lap Duration
-- Demonstrates: Core driver pace aggregations (clean flying-lap cohort)
SELECT
    l.driver_id,
    d.team,
    COUNT(*) AS clean_flying_laps_count,
    ROUND(MIN(l.lap_time_s)::numeric, 3) AS min_lap_duration_s,
    ROUND(AVG(l.lap_time_s)::numeric, 3) AS avg_lap_duration_s,
    ROUND(MAX(l.lap_time_s)::numeric, 3) AS max_lap_duration_s,
    ROUND(AVG(l.speed_mean_kmh)::numeric, 2) AS avg_speed_kmh,
    ROUND(MAX(l.speed_max_kmh)::numeric, 2) AS peak_speed_kmh
FROM laps l
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY l.driver_id, d.team
ORDER BY min_lap_duration_s ASC;

-- Query 7: Sector Performance Aggregation by Driver and Team
-- Demonstrates: Sector-level aggregation of duration and speed
SELECT
    s.sector,
    d.team,
    d.driver_id,
    COUNT(*) AS clean_sector_samples,
    ROUND(MIN(s.sector_duration_s)::numeric, 3) AS best_sector_time_s,
    ROUND(AVG(s.sector_duration_s)::numeric, 3) AS avg_sector_time_s,
    ROUND(AVG(s.speed_mean_kmh)::numeric, 2) AS avg_sector_speed_kmh,
    ROUND(MAX(s.speed_max_kmh)::numeric, 2) AS max_sector_speed_kmh
FROM sectors s
INNER JOIN drivers d ON s.driver_id = d.driver_id
INNER JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY s.sector, d.team, d.driver_id
ORDER BY s.sector ASC, best_sector_time_s ASC;

-- Query 8: Corner Performance Aggregation across the Circuit
-- Demonstrates: Corner kinematics aggregation across all clean flying laps
SELECT
    c.corner_id,
    c.turn_direction,
    COUNT(*) AS total_corner_traversals,
    ROUND(AVG(c.entry_speed_kmh)::numeric, 2) AS avg_entry_speed_kmh,
    ROUND(AVG(c.apex_speed_kmh)::numeric, 2) AS avg_apex_speed_kmh,
    ROUND(MAX(c.apex_speed_kmh)::numeric, 2) AS max_apex_speed_kmh,
    ROUND(AVG(c.exit_speed_kmh)::numeric, 2) AS avg_exit_speed_kmh,
    ROUND(AVG(c.speed_loss_kmh)::numeric, 2) AS avg_speed_loss_kmh,
    ROUND(MIN(c.min_radius_m)::numeric, 1) AS min_turn_radius_m
FROM corners c
INNER JOIN laps l ON c.driver_id = l.driver_id AND c.lap_number = l.lap_number
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY c.corner_id, c.turn_direction
ORDER BY c.corner_id ASC;

-- Query 9: Braking Statistics Aggregation by Driver
-- Demonstrates: Braking duration, braking percentage, events count, and peak deceleration G
SELECT
    l.driver_id,
    d.team,
    ROUND(AVG(l.braking_duration_s)::numeric, 2) AS avg_braking_duration_s,
    ROUND(AVG(l.braking_pct)::numeric, 2) AS avg_braking_pct,
    ROUND(AVG(l.braking_events_count)::numeric, 1) AS avg_braking_events_per_lap,
    ROUND(AVG(l.peak_decel_g)::numeric, 2) AS mean_peak_decel_g,
    ROUND(MAX(l.peak_decel_g)::numeric, 2) AS max_peak_decel_g
FROM laps l
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY l.driver_id, d.team
ORDER BY mean_peak_decel_g DESC;

-- Query 10: Throttle Statistics Aggregation by Driver
-- Demonstrates: Full throttle % (WOT), mean throttle %, and throttle transition frequency
SELECT
    l.driver_id,
    d.team,
    ROUND(AVG(l.full_throttle_pct)::numeric, 2) AS avg_full_throttle_pct,
    ROUND(AVG(l.throttle_mean_pct)::numeric, 2) AS avg_mean_throttle_pct,
    ROUND(AVG(l.throttle_transitions)::numeric, 1) AS avg_throttle_transitions_per_lap,
    ROUND(AVG(l.peak_accel_g)::numeric, 2) AS mean_peak_accel_g
FROM laps l
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY l.driver_id, d.team
ORDER BY avg_full_throttle_pct DESC;

-- Query 11: DRS Usage & Speed Impact Aggregation
-- Demonstrates: High-frequency telemetry aggregation of DRS status on clean laps
SELECT
    t.driver_id,
    SUM(CASE WHEN t.drs IN (10, 12, 14) THEN 1 ELSE 0 END) AS drs_active_samples,
    COUNT(*) AS total_clean_samples,
    ROUND((SUM(CASE WHEN t.drs IN (10, 12, 14) THEN 1 ELSE 0 END) * 100.0 / COUNT(*))::numeric, 2) AS drs_active_share_pct,
    ROUND(AVG(CASE WHEN t.drs IN (10, 12, 14) THEN t.speed_kmh END)::numeric, 2) AS avg_speed_drs_on_kmh,
    ROUND(AVG(CASE WHEN t.drs NOT IN (10, 12, 14) THEN t.speed_kmh END)::numeric, 2) AS avg_speed_drs_off_kmh,
    ROUND((AVG(CASE WHEN t.drs IN (10, 12, 14) THEN t.speed_kmh END) - 
           AVG(CASE WHEN t.drs NOT IN (10, 12, 14) THEN t.speed_kmh END))::numeric, 2) AS drs_speed_premium_kmh
FROM telemetry_features t
WHERE t.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY t.driver_id
ORDER BY drs_speed_premium_kmh DESC;

-- Query 12: Driver-Level Comparisons (Head-to-Head Benchmark Group)
-- Demonstrates: Multi-metric cross comparison of top contenders on clean flying laps
SELECT
    l.driver_id,
    d.team,
    ROUND(MIN(l.lap_time_s)::numeric, 3) AS best_lap_s,
    ROUND(AVG(l.speed_mean_kmh)::numeric, 2) AS avg_speed_kmh,
    ROUND(MAX(l.speed_max_kmh)::numeric, 2) AS top_speed_kmh,
    ROUND(AVG(l.full_throttle_pct)::numeric, 1) AS wot_pct,
    ROUND(AVG(l.braking_duration_s)::numeric, 2) AS braking_time_s,
    ROUND(AVG(l.mean_apex_speed_kmh)::numeric, 2) AS avg_apex_speed_kmh,
    ROUND(AVG(l.gear_changes_count)::numeric, 1) AS gear_shifts_per_lap
FROM laps l
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
  AND l.driver_id IN ('VER', 'NOR', 'LEC', 'HAM', 'PIA', 'SAI', 'RUS')
GROUP BY l.driver_id, d.team
ORDER BY best_lap_s ASC;

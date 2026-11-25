-- ==============================================================================
-- 11_performance_optimization.sql
-- F1 Telemetry Intelligence - Category F: Query Performance Optimization & EXPLAIN ANALYZE
-- ==============================================================================
-- Demonstrates:
--   - EXPLAIN (ANALYZE, BUFFERS, COSTS, VERBOSE) execution plan evaluation.
--   - Sequential scan vs. Index scan trade-offs.
--   - Join strategies: Hash Join vs. Nested Loop vs. Merge Join.
--   - Sort algorithms: In-memory Quicksort vs. Top-N Heapsort vs. External Sort.
--   - Targeted partial and composite indexing justification.
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- Optimization 1: Spatial Telemetry Distance Range Lookup
-- Target: High-frequency telemetry trajectory slice (driver, lap, distance window)
-- Index Evaluated: idx_telemetry_driver_lap_dist (driver_id, lap_number, distance_m)
-- ------------------------------------------------------------------------------
EXPLAIN (ANALYZE, BUFFERS, COSTS)
SELECT 
    driver_id,
    lap_number,
    distance_m,
    speed_kmh,
    throttle_pct,
    accel_longitudinal_mps2
FROM telemetry_features
WHERE driver_id = 'VER' 
  AND lap_number = 4 
  AND distance_m BETWEEN 1800.0 AND 2200.0
ORDER BY distance_m ASC;

-- ------------------------------------------------------------------------------
-- Optimization 2: Filtered Clean Flying Lap Telemetry Extraction
-- Target: Subsetting the 72,476 row telemetry dataset to clean flying laps only
-- Index Evaluated: idx_telemetry_classification (partial index WHERE lap_classification = 'COMPLETE_FLYING_LAP')
-- ------------------------------------------------------------------------------
EXPLAIN (ANALYZE, BUFFERS, COSTS)
SELECT 
    driver_id,
    COUNT(*) AS clean_sample_count,
    ROUND(AVG(speed_kmh)::numeric, 2) AS avg_speed_kmh,
    ROUND(MAX(speed_kmh)::numeric, 2) AS max_speed_kmh
FROM telemetry_features
WHERE lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY driver_id
ORDER BY max_speed_kmh DESC;

-- ------------------------------------------------------------------------------
-- Optimization 3: Corner Apex Speed Filtering & Grouping
-- Target: Extracting apex minimum speed for Turn 5 hairpin across all drivers
-- Index Evaluated: idx_telemetry_corner_apex (partial composite index on corner_id, is_corner_apex)
-- ------------------------------------------------------------------------------
EXPLAIN (ANALYZE, BUFFERS, COSTS)
SELECT 
    driver_id,
    lap_number,
    corner_id,
    speed_kmh AS apex_speed_kmh,
    gear,
    g_lateral
FROM telemetry_features
WHERE corner_id = 5 
  AND is_corner_apex = 1
  AND lap_classification = 'COMPLETE_FLYING_LAP'
ORDER BY speed_kmh ASC;

-- ------------------------------------------------------------------------------
-- Optimization 4: Multi-Table Join Strategy: Drivers -> Laps -> Sectors
-- Target: Team and sector level pace aggregation
-- Join Strategy Evaluated: Hash Join with Hash Cond, B-Tree index scan on primary keys
-- ------------------------------------------------------------------------------
EXPLAIN (ANALYZE, BUFFERS, COSTS)
SELECT 
    d.team,
    s.sector,
    ROUND(MIN(s.sector_duration_s)::numeric, 3) AS best_sector_time_s,
    ROUND(AVG(s.sector_duration_s)::numeric, 3) AS avg_sector_time_s
FROM sectors s
INNER JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY d.team, s.sector
ORDER BY s.sector ASC, best_sector_time_s ASC;

-- ------------------------------------------------------------------------------
-- Optimization 5: Window Function Lap Ranking Plan & Sorting Method
-- Target: Evaluating WindowAgg operation, Sort Method (quicksort vs top-N heapsort)
-- ------------------------------------------------------------------------------
EXPLAIN (ANALYZE, BUFFERS, COSTS)
SELECT 
    l.driver_id,
    l.lap_number,
    l.lap_time_s,
    RANK() OVER (ORDER BY l.lap_time_s ASC) AS session_rank,
    DENSE_RANK() OVER (PARTITION BY d.team ORDER BY l.lap_time_s ASC) AS team_rank
FROM laps l
INNER JOIN drivers d ON l.driver_id = d.driver_id
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP';

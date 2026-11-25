-- ============================================================================
-- 07_cte_analysis.sql
-- F1 Telemetry Intelligence - Category D: Subqueries & Common Table Expressions
-- ============================================================================
-- Demonstrates:
--   - Scalar subqueries (session-wide metrics calculated inline)
--   - Correlated subqueries (per-driver fastest lap lookup without window functions)
--   - Nested queries (derived tables in FROM clause)
--   - Common Table Expressions (single CTE)
--   - Multiple CTEs (chained CTEs and cross-CTE joins for pace benchmarking)
-- ============================================================================

-- Query 1: Scalar Subqueries in SELECT and WHERE Clauses
-- Demonstrates: Scalar subquery comparing each driver's best lap to the session minimum and mean
SELECT
    l.driver_id,
    MIN(l.lap_time_s) AS personal_best_lap_s,
    (SELECT ROUND(MIN(l_sub.lap_time_s)::numeric, 3) 
     FROM laps l_sub 
     WHERE l_sub.lap_classification = 'COMPLETE_FLYING_LAP') AS session_record_s,
    ROUND((MIN(l.lap_time_s) - (
        SELECT MIN(l_sub.lap_time_s) 
        FROM laps l_sub 
        WHERE l_sub.lap_classification = 'COMPLETE_FLYING_LAP'
    ))::numeric, 3) AS gap_to_session_record_s,
    (SELECT ROUND(AVG(l_sub.lap_time_s)::numeric, 3) 
     FROM laps l_sub 
     WHERE l_sub.lap_classification = 'COMPLETE_FLYING_LAP') AS session_mean_lap_s
FROM laps l
WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
GROUP BY l.driver_id
HAVING MIN(l.lap_time_s) < (
    SELECT AVG(l_sub.lap_time_s) 
    FROM laps l_sub 
    WHERE l_sub.lap_classification = 'COMPLETE_FLYING_LAP'
)
ORDER BY personal_best_lap_s ASC;

-- Query 2: Correlated Subquery: Extracting Each Driver's Fastest Flying Lap
-- Demonstrates: Correlated subquery linking outer query l1 with inner query l2 on driver_id
SELECT
    l1.driver_id,
    l1.lap_number,
    l1.lap_time_s,
    l1.speed_mean_kmh,
    l1.speed_max_kmh,
    l1.full_throttle_pct
FROM laps l1
WHERE l1.lap_classification = 'COMPLETE_FLYING_LAP'
  AND l1.lap_time_s = (
      SELECT MIN(l2.lap_time_s)
      FROM laps l2
      WHERE l2.driver_id = l1.driver_id
        AND l2.lap_classification = 'COMPLETE_FLYING_LAP'
  )
ORDER BY l1.lap_time_s ASC;

-- Query 3: Nested Query (Derived Table in FROM Clause)
-- Demonstrates: Nested query aggregating driver sector performance before joining team metadata
SELECT
    d.team,
    sub.sector,
    COUNT(sub.driver_id) AS driver_count,
    ROUND(AVG(sub.best_driver_sector_s)::numeric, 3) AS team_avg_best_sector_s,
    ROUND(MIN(sub.best_driver_sector_s)::numeric, 3) AS team_absolute_best_sector_s
FROM (
    SELECT
        s.driver_id,
        s.sector,
        MIN(s.sector_duration_s) AS best_driver_sector_s
    FROM sectors s
    INNER JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY s.driver_id, s.sector
) sub
INNER JOIN drivers d ON sub.driver_id = d.driver_id
GROUP BY d.team, sub.sector
ORDER BY sub.sector ASC, team_absolute_best_sector_s ASC;

-- Query 4: Single CTE: Driver Baseline Consistency Analysis
-- Demonstrates: Single Common Table Expression (WITH clause)
WITH driver_lap_variance AS (
    SELECT
        driver_id,
        COUNT(*) AS clean_laps,
        MIN(lap_time_s) AS min_time,
        MAX(lap_time_s) AS max_time,
        AVG(lap_time_s) AS avg_time,
        STDDEV(lap_time_s) AS stddev_time
    FROM laps
    WHERE lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY driver_id
    HAVING COUNT(*) >= 2
)
SELECT
    driver_id,
    clean_laps,
    ROUND(min_time::numeric, 3) AS min_time_s,
    ROUND(max_time::numeric, 3) AS max_time_s,
    ROUND((max_time - min_time)::numeric, 3) AS pace_spread_s,
    ROUND(stddev_time::numeric, 3) AS pace_stddev_s
FROM driver_lap_variance
ORDER BY pace_stddev_s ASC;

-- Query 5: Chained Multiple CTEs: Session Benchmark Delta & Deficit %
-- Demonstrates: Multiple chained CTEs (session_benchmark -> driver_best_laps -> final join)
WITH session_benchmark AS (
    SELECT
        driver_id,
        lap_number,
        lap_time_s AS benchmark_lap_time_s
    FROM laps
    WHERE lap_classification = 'COMPLETE_FLYING_LAP'
    ORDER BY lap_time_s ASC
    LIMIT 1
),
driver_best_laps AS (
    SELECT
        l.driver_id,
        d.team,
        MIN(l.lap_time_s) AS best_lap_time_s,
        MAX(l.speed_max_kmh) AS top_speed_kmh,
        AVG(l.full_throttle_pct) AS avg_wot_pct
    FROM laps l
    INNER JOIN drivers d ON l.driver_id = d.driver_id
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY l.driver_id, d.team
)
SELECT
    b.driver_id,
    b.team,
    b.best_lap_time_s,
    ROUND((b.best_lap_time_s - s.benchmark_lap_time_s)::numeric, 3) AS delta_to_benchmark_s,
    ROUND((((b.best_lap_time_s - s.benchmark_lap_time_s) / s.benchmark_lap_time_s) * 100.0)::numeric, 2) AS deficit_pct,
    b.top_speed_kmh,
    ROUND(b.avg_wot_pct::numeric, 1) AS avg_wot_pct
FROM driver_best_laps b
CROSS JOIN session_benchmark s
ORDER BY b.best_lap_time_s ASC;

-- Query 6: Multi-CTE Sector-by-Sector Theoretical Best Lap Analysis
-- Demonstrates: Multi-CTE joining driver sector bests with theoretical circuit optimum
WITH sector_bests AS (
    SELECT
        sector,
        MIN(sector_duration_s) AS best_sector_time_s
    FROM sectors s
    INNER JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY sector
),
sector_driver_ranks AS (
    SELECT
        s.sector,
        s.driver_id,
        s.lap_number,
        s.sector_duration_s,
        sb.best_sector_time_s,
        ROUND((s.sector_duration_s - sb.best_sector_time_s)::numeric, 3) AS gap_to_best_s
    FROM sectors s
    INNER JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number
    INNER JOIN sector_bests sb ON s.sector = sb.sector
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
)
SELECT
    sector,
    driver_id,
    lap_number,
    sector_duration_s,
    best_sector_time_s,
    gap_to_best_s
FROM sector_driver_ranks
WHERE gap_to_best_s = 0.000
ORDER BY sector;

-- Query 7: Multi-CTE Deceleration Energy Audit vs Fleet Benchmark
-- Demonstrates: CTE aggregating driver-level deceleration work joined with fleet mean CTE
WITH braking_stats AS (
    SELECT
        l.driver_id,
        d.team,
        COUNT(*) AS total_clean_laps,
        ROUND(AVG(l.braking_duration_s)::numeric, 2) AS avg_braking_time_s,
        ROUND(AVG(l.peak_decel_g)::numeric, 2) AS avg_peak_decel_g,
        ROUND(MAX(l.peak_decel_g)::numeric, 2) AS max_decel_g
    FROM laps l
    INNER JOIN drivers d ON l.driver_id = d.driver_id
    WHERE l.lap_classification = 'COMPLETE_FLYING_LAP'
    GROUP BY l.driver_id, d.team
),
fleet_average AS (
    SELECT
        AVG(avg_peak_decel_g) AS fleet_avg_decel_g,
        AVG(avg_braking_time_s) AS fleet_avg_braking_time_s
    FROM braking_stats
)
SELECT
    b.driver_id,
    b.team,
    b.avg_braking_time_s,
    b.avg_peak_decel_g,
    b.max_decel_g,
    ROUND((b.avg_peak_decel_g - f.fleet_avg_decel_g)::numeric, 2) AS decel_g_vs_fleet
FROM braking_stats b
CROSS JOIN fleet_average f
ORDER BY b.avg_peak_decel_g DESC;

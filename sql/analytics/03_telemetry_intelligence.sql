-- ==============================================================================
-- PHASE 9: TELEMETRY INTELLIGENCE MART
-- Schema: analytics
-- Domain: Corner Apex Dynamics, Speed Traps, Braking Intensity, Vehicle Kinematics
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. ANALYTICAL VIEWS
-- ------------------------------------------------------------------------------

-- View: Corner Apex and Traversal Performance
CREATE OR REPLACE VIEW analytics.v_corner_performance_analysis AS
WITH corner_stats AS (
    SELECT 
        c_dim.corner_id,
        c_dim.turn_direction,
        c_dim.is_hairpin,
        c_dim.is_chicane,
        c_dim.min_radius_m,
        COUNT(f.corner_fact_id) AS total_traversals,
        ROUND(AVG(f.entry_speed_kmh)::numeric, 2) AS avg_entry_speed_kmh,
        ROUND(AVG(f.apex_speed_kmh)::numeric, 2) AS avg_apex_speed_kmh,
        ROUND(MIN(f.apex_speed_kmh)::numeric, 2) AS min_apex_speed_kmh,
        ROUND(MAX(f.apex_speed_kmh)::numeric, 2) AS max_apex_speed_kmh,
        ROUND(AVG(f.exit_speed_kmh)::numeric, 2) AS avg_exit_speed_kmh,
        ROUND(AVG(f.speed_loss_kmh)::numeric, 2) AS avg_speed_loss_kmh,
        ROUND(AVG(f.exit_accel_kmh)::numeric, 2) AS avg_exit_accel_kmh,
        ROUND(AVG(f.corner_duration_s)::numeric, 3) AS avg_corner_duration_s
    FROM analytics.fact_driver_corner_performance f
    JOIN analytics.dim_corner c_dim ON c_dim.corner_key = f.corner_key
    JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
    WHERE l.is_valid_flying_lap = TRUE
    GROUP BY c_dim.corner_id, c_dim.turn_direction, c_dim.is_hairpin, c_dim.is_chicane, c_dim.min_radius_m
),
fastest_apex_drivers AS (
    SELECT DISTINCT ON (c_dim.corner_id)
        c_dim.corner_id,
        d.driver_id AS fastest_driver,
        d.team AS fastest_team,
        ROUND(f.apex_speed_kmh::numeric, 2) AS top_apex_speed_kmh
    FROM analytics.fact_driver_corner_performance f
    JOIN analytics.dim_corner c_dim ON c_dim.corner_key = f.corner_key
    JOIN analytics.dim_driver d ON d.driver_key = f.driver_key
    JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
    WHERE l.is_valid_flying_lap = TRUE
    ORDER BY c_dim.corner_id, f.apex_speed_kmh DESC, d.driver_id ASC
)
SELECT 
    cs.corner_id,
    cs.turn_direction,
    CASE 
        WHEN cs.is_hairpin THEN 'Hairpin (Heavy Braking)'
        WHEN cs.is_chicane THEN 'Chicane (Direction Transition)'
        WHEN cs.avg_apex_speed_kmh >= 200.0 THEN 'High-Speed Sweeper'
        WHEN cs.avg_apex_speed_kmh <= 100.0 THEN 'Low-Speed Technical'
        ELSE 'Medium-Speed Corner'
    END AS corner_classification,
    cs.min_radius_m,
    cs.total_traversals,
    cs.avg_entry_speed_kmh,
    cs.avg_apex_speed_kmh,
    cs.min_apex_speed_kmh,
    cs.max_apex_speed_kmh,
    fad.fastest_driver,
    fad.fastest_team,
    cs.avg_exit_speed_kmh,
    cs.avg_speed_loss_kmh,
    cs.avg_exit_accel_kmh,
    cs.avg_corner_duration_s
FROM corner_stats cs
JOIN fastest_apex_drivers fad ON fad.corner_id = cs.corner_id
ORDER BY cs.corner_id ASC;

-- View: Speed Trap Standings (Maximum Velocity Extraction)
CREATE OR REPLACE VIEW analytics.v_speed_trap_standings AS
WITH max_driver_speeds AS (
    SELECT 
        d.driver_id,
        d.driver_name,
        d.team,
        l.lap_number,
        ROUND(f.speed_max_kmh::numeric, 2) AS speed_trap_kmh,
        f.most_used_gear,
        ROW_NUMBER() OVER (
            PARTITION BY d.driver_id 
            ORDER BY f.speed_max_kmh DESC, l.lap_number ASC
        ) AS speed_rank
    FROM analytics.fact_driver_lap_performance f
    JOIN analytics.dim_driver d ON d.driver_key = f.driver_key
    JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
    WHERE l.is_valid_flying_lap = TRUE
)
SELECT 
    DENSE_RANK() OVER (ORDER BY speed_trap_kmh DESC) AS speed_rank,
    driver_id,
    driver_name,
    team,
    lap_number AS peak_lap,
    speed_trap_kmh
FROM max_driver_speeds
WHERE speed_rank = 1
ORDER BY speed_rank ASC, driver_id ASC;

-- View: Heavy Braking Zones Performance
CREATE OR REPLACE VIEW analytics.v_braking_zones_analysis AS
SELECT 
    c_dim.corner_id,
    c_dim.turn_direction,
    ROUND(AVG(f.entry_speed_kmh)::numeric, 2) AS avg_entry_speed_kmh,
    ROUND(AVG(f.apex_speed_kmh)::numeric, 2) AS avg_apex_speed_kmh,
    ROUND(AVG(f.speed_loss_kmh)::numeric, 2) AS avg_speed_loss_kmh,
    ROUND(MAX(f.speed_loss_kmh)::numeric, 2) AS max_speed_loss_kmh,
    DENSE_RANK() OVER (ORDER BY AVG(f.speed_loss_kmh) DESC) AS braking_severity_rank
FROM analytics.fact_driver_corner_performance f
JOIN analytics.dim_corner c_dim ON c_dim.corner_key = f.corner_key
JOIN analytics.dim_lap l ON l.lap_key = f.lap_key
WHERE l.is_valid_flying_lap = TRUE
GROUP BY c_dim.corner_id, c_dim.turn_direction
ORDER BY braking_severity_rank ASC;

-- ------------------------------------------------------------------------------
-- 2. REUSABLE ANALYTICAL QUERIES
-- ------------------------------------------------------------------------------

-- Query 1: Top 5 Highest-Speed vs Top 5 Lowest-Speed Corners
(SELECT 'Highest Apex Speed' AS category, corner_id, turn_direction, corner_classification, avg_apex_speed_kmh, fastest_driver
 FROM analytics.v_corner_performance_analysis 
 ORDER BY avg_apex_speed_kmh DESC LIMIT 5)
UNION ALL
(SELECT 'Lowest Apex Speed' AS category, corner_id, turn_direction, corner_classification, avg_apex_speed_kmh, fastest_driver
 FROM analytics.v_corner_performance_analysis 
 ORDER BY avg_apex_speed_kmh ASC LIMIT 5);

-- Query 2: Speed Trap Velocity Standings Across Participating Drivers
SELECT * FROM analytics.v_speed_trap_standings;

-- Query 3: Top 5 Most Severe Braking Zones by Deceleration Speed Loss
SELECT * FROM analytics.v_braking_zones_analysis LIMIT 5;

-- Query 4: Telemetry G-Force and Dynamics Extremes
SELECT 
    d.driver_id,
    d.team,
    ROUND(AVG(t.avg_g_combined)::numeric, 3) AS mean_combined_g,
    ROUND(MAX(t.max_g_combined)::numeric, 2) AS peak_combined_g,
    ROUND(MAX(t.max_g_lateral)::numeric, 2) AS peak_lateral_g,
    ROUND(MAX(t.max_g_longitudinal)::numeric, 2) AS peak_longitudinal_g,
    ROUND(AVG(t.avg_rpm)::numeric, 0) AS mean_engine_rpm,
    MAX(t.max_rpm) AS peak_engine_rpm
FROM analytics.fact_telemetry_summary t
JOIN analytics.dim_driver d ON d.driver_key = t.driver_key
JOIN analytics.dim_lap l ON l.lap_key = t.lap_key
WHERE l.is_valid_flying_lap = TRUE
GROUP BY d.driver_id, d.team
ORDER BY peak_combined_g DESC;

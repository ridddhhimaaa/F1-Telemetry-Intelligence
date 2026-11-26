-- ==============================================================================
-- PHASE 9: POPULATE DIMENSION TABLES (IDEMPOTENT ETL)
-- Schema: analytics
-- ==============================================================================

-- 1. Populate dim_race
INSERT INTO analytics.dim_race (race_id, event_name, circuit_name, year, round_number, circuit_length_m)
SELECT 
    race_id,
    event_name,
    circuit_name,
    year,
    round_number,
    circuit_length_m
FROM public.races
ON CONFLICT (race_id) DO UPDATE SET
    event_name = EXCLUDED.event_name,
    circuit_name = EXCLUDED.circuit_name,
    year = EXCLUDED.year,
    round_number = EXCLUDED.round_number,
    circuit_length_m = EXCLUDED.circuit_length_m;

-- 2. Populate dim_driver
INSERT INTO analytics.dim_driver (driver_id, driver_name, team, driver_number)
SELECT 
    driver_id,
    driver_name,
    team,
    driver_number
FROM public.drivers
ON CONFLICT (driver_id) DO UPDATE SET
    driver_name = EXCLUDED.driver_name,
    team = EXCLUDED.team,
    driver_number = EXCLUDED.driver_number;

-- 3. Populate dim_lap
INSERT INTO analytics.dim_lap (
    driver_id,
    lap_number,
    lap_classification,
    is_valid_flying_lap,
    is_vsc_lap,
    is_start_lap,
    is_dnf
)
SELECT 
    driver_id,
    lap_number,
    lap_classification,
    (lap_classification = 'COMPLETE_FLYING_LAP') AS is_valid_flying_lap,
    (lap_classification = 'VSC_AFFECTED_LAP') AS is_vsc_lap,
    (lap_classification = 'START_LAP') AS is_start_lap,
    (lap_classification = 'DNF_OR_RETIRED') AS is_dnf
FROM public.laps
ON CONFLICT (driver_id, lap_number) DO UPDATE SET
    lap_classification = EXCLUDED.lap_classification,
    is_valid_flying_lap = EXCLUDED.is_valid_flying_lap,
    is_vsc_lap = EXCLUDED.is_vsc_lap,
    is_start_lap = EXCLUDED.is_start_lap,
    is_dnf = EXCLUDED.is_dnf;

-- 4. Populate dim_sector
INSERT INTO analytics.dim_sector (sector_number, sector_name, characteristics)
VALUES 
    (1, 'Sector 1', 'High-speed entry sweepers (Turns 1-4) leading into Turn 5 Hairpin braking zone'),
    (2, 'Sector 2', 'Twin high-speed back straights separated by Turn 6-7 Chicane with heavy deceleration'),
    (3, 'Sector 3', 'Technical winding stadium and hotel section (Turns 12-16) demanding high downforce')
ON CONFLICT (sector_number) DO UPDATE SET
    sector_name = EXCLUDED.sector_name,
    characteristics = EXCLUDED.characteristics;

-- 5. Populate dim_corner
-- Curvature-derived geometry from canonical corners table
INSERT INTO analytics.dim_corner (
    corner_id,
    turn_direction,
    is_hairpin,
    is_chicane,
    min_radius_m
)
SELECT 
    c.corner_id,
    MODE() WITHIN GROUP (ORDER BY c.turn_direction) AS turn_direction,
    (c.corner_id = 5) AS is_hairpin,
    (c.corner_id IN (6, 7, 10, 11)) AS is_chicane,
    MIN(c.min_radius_m) AS min_radius_m
FROM public.corners c
GROUP BY c.corner_id
ON CONFLICT (corner_id) DO UPDATE SET
    turn_direction = EXCLUDED.turn_direction,
    is_hairpin = EXCLUDED.is_hairpin,
    is_chicane = EXCLUDED.is_chicane,
    min_radius_m = EXCLUDED.min_radius_m;

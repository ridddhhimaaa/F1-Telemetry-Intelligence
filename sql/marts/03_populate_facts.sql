-- ==============================================================================
-- PHASE 9: POPULATE FACT TABLES (IDEMPOTENT ETL)
-- Schema: analytics
-- ==============================================================================

-- 1. Populate fact_driver_lap_performance
INSERT INTO analytics.fact_driver_lap_performance (
    race_key,
    driver_key,
    lap_key,
    lap_time_s,
    telemetry_duration_s,
    lap_distance_m,
    speed_mean_kmh,
    speed_max_kmh,
    speed_min_kmh,
    speed_std_kmh,
    speed_median_kmh,
    full_throttle_pct,
    throttle_mean_pct,
    throttle_transitions,
    braking_duration_s,
    braking_pct,
    braking_events_count,
    peak_decel_g,
    peak_accel_g,
    mean_accel_mps2,
    gear_changes_count,
    upshifts_count,
    downshifts_count,
    most_used_gear,
    corners_count,
    mean_apex_speed_kmh,
    min_apex_speed_kmh,
    sector1_duration_s,
    sector2_duration_s,
    sector3_duration_s,
    sample_count,
    sampling_frequency_hz
)
SELECT 
    r.race_key,
    d.driver_key,
    l_dim.lap_key,
    l.lap_time_s,
    l.telemetry_duration_s,
    l.lap_distance_m,
    l.speed_mean_kmh,
    l.speed_max_kmh,
    l.speed_min_kmh,
    l.speed_std_kmh,
    l.speed_median_kmh,
    l.full_throttle_pct,
    l.throttle_mean_pct,
    l.throttle_transitions,
    l.braking_duration_s,
    l.braking_pct,
    l.braking_events_count,
    l.peak_decel_g,
    l.peak_accel_g,
    l.mean_accel_mps2,
    l.gear_changes_count,
    l.upshifts_count,
    l.downshifts_count,
    l.most_used_gear,
    l.corners_count,
    l.mean_apex_speed_kmh,
    l.min_apex_speed_kmh,
    l.sector1_duration_s,
    l.sector2_duration_s,
    l.sector3_duration_s,
    l.sample_count,
    l.sampling_frequency_hz
FROM public.laps l
CROSS JOIN (SELECT race_key FROM analytics.dim_race LIMIT 1) r
JOIN analytics.dim_driver d ON d.driver_id = l.driver_id
JOIN analytics.dim_lap l_dim ON l_dim.driver_id = l.driver_id AND l_dim.lap_number = l.lap_number
ON CONFLICT (race_key, driver_key, lap_key) DO UPDATE SET
    lap_time_s = EXCLUDED.lap_time_s,
    telemetry_duration_s = EXCLUDED.telemetry_duration_s,
    lap_distance_m = EXCLUDED.lap_distance_m,
    speed_mean_kmh = EXCLUDED.speed_mean_kmh,
    speed_max_kmh = EXCLUDED.speed_max_kmh,
    speed_min_kmh = EXCLUDED.speed_min_kmh,
    speed_std_kmh = EXCLUDED.speed_std_kmh,
    speed_median_kmh = EXCLUDED.speed_median_kmh,
    full_throttle_pct = EXCLUDED.full_throttle_pct,
    throttle_mean_pct = EXCLUDED.throttle_mean_pct,
    throttle_transitions = EXCLUDED.throttle_transitions,
    braking_duration_s = EXCLUDED.braking_duration_s,
    braking_pct = EXCLUDED.braking_pct,
    braking_events_count = EXCLUDED.braking_events_count,
    peak_decel_g = EXCLUDED.peak_decel_g,
    peak_accel_g = EXCLUDED.peak_accel_g,
    mean_accel_mps2 = EXCLUDED.mean_accel_mps2,
    gear_changes_count = EXCLUDED.gear_changes_count,
    upshifts_count = EXCLUDED.upshifts_count,
    downshifts_count = EXCLUDED.downshifts_count,
    most_used_gear = EXCLUDED.most_used_gear,
    corners_count = EXCLUDED.corners_count,
    mean_apex_speed_kmh = EXCLUDED.mean_apex_speed_kmh,
    min_apex_speed_kmh = EXCLUDED.min_apex_speed_kmh,
    sector1_duration_s = EXCLUDED.sector1_duration_s,
    sector2_duration_s = EXCLUDED.sector2_duration_s,
    sector3_duration_s = EXCLUDED.sector3_duration_s,
    sample_count = EXCLUDED.sample_count,
    sampling_frequency_hz = EXCLUDED.sampling_frequency_hz;

-- 2. Populate fact_driver_sector_performance
INSERT INTO analytics.fact_driver_sector_performance (
    race_key,
    driver_key,
    lap_key,
    sector_key,
    sector_duration_s,
    speed_mean_kmh,
    speed_max_kmh,
    speed_min_kmh,
    full_throttle_pct,
    throttle_mean_pct,
    braking_duration_s,
    peak_decel_g,
    most_used_gear,
    gear_shifts_count,
    corners_count,
    samples_count
)
SELECT 
    r.race_key,
    d.driver_key,
    l_dim.lap_key,
    s_dim.sector_key,
    s.sector_duration_s,
    s.speed_mean_kmh,
    s.speed_max_kmh,
    s.speed_min_kmh,
    s.full_throttle_pct,
    s.throttle_mean_pct,
    s.braking_duration_s,
    s.peak_decel_g,
    s.most_used_gear,
    s.gear_shifts_count,
    s.corners_count,
    s.samples_count
FROM public.sectors s
CROSS JOIN (SELECT race_key FROM analytics.dim_race LIMIT 1) r
JOIN analytics.dim_driver d ON d.driver_id = s.driver_id
JOIN analytics.dim_lap l_dim ON l_dim.driver_id = s.driver_id AND l_dim.lap_number = s.lap_number
JOIN analytics.dim_sector s_dim ON s_dim.sector_number = s.sector
ON CONFLICT (race_key, driver_key, lap_key, sector_key) DO UPDATE SET
    sector_duration_s = EXCLUDED.sector_duration_s,
    speed_mean_kmh = EXCLUDED.speed_mean_kmh,
    speed_max_kmh = EXCLUDED.speed_max_kmh,
    speed_min_kmh = EXCLUDED.speed_min_kmh,
    full_throttle_pct = EXCLUDED.full_throttle_pct,
    throttle_mean_pct = EXCLUDED.throttle_mean_pct,
    braking_duration_s = EXCLUDED.braking_duration_s,
    peak_decel_g = EXCLUDED.peak_decel_g,
    most_used_gear = EXCLUDED.most_used_gear,
    gear_shifts_count = EXCLUDED.gear_shifts_count,
    corners_count = EXCLUDED.corners_count,
    samples_count = EXCLUDED.samples_count;

-- 3. Populate fact_driver_corner_performance
INSERT INTO analytics.fact_driver_corner_performance (
    race_key,
    driver_key,
    lap_key,
    corner_key,
    start_distance_m,
    apex_distance_m,
    end_distance_m,
    corner_length_m,
    entry_speed_kmh,
    apex_speed_kmh,
    exit_speed_kmh,
    speed_loss_kmh,
    exit_accel_kmh,
    corner_duration_s,
    min_radius_m
)
SELECT 
    r.race_key,
    d.driver_key,
    l_dim.lap_key,
    c_dim.corner_key,
    c.start_distance_m,
    c.apex_distance_m,
    c.end_distance_m,
    c.corner_length_m,
    c.entry_speed_kmh,
    c.apex_speed_kmh,
    c.exit_speed_kmh,
    c.speed_loss_kmh,
    c.exit_accel_kmh,
    c.corner_duration_s,
    c.min_radius_m
FROM public.corners c
CROSS JOIN (SELECT race_key FROM analytics.dim_race LIMIT 1) r
JOIN analytics.dim_driver d ON d.driver_id = c.driver_id
JOIN analytics.dim_lap l_dim ON l_dim.driver_id = c.driver_id AND l_dim.lap_number = c.lap_number
JOIN analytics.dim_corner c_dim ON c_dim.corner_id = c.corner_id
ON CONFLICT (race_key, driver_key, lap_key, corner_key) DO UPDATE SET
    start_distance_m = EXCLUDED.start_distance_m,
    apex_distance_m = EXCLUDED.apex_distance_m,
    end_distance_m = EXCLUDED.end_distance_m,
    corner_length_m = EXCLUDED.corner_length_m,
    entry_speed_kmh = EXCLUDED.entry_speed_kmh,
    apex_speed_kmh = EXCLUDED.apex_speed_kmh,
    exit_speed_kmh = EXCLUDED.exit_speed_kmh,
    speed_loss_kmh = EXCLUDED.speed_loss_kmh,
    exit_accel_kmh = EXCLUDED.exit_accel_kmh,
    corner_duration_s = EXCLUDED.corner_duration_s,
    min_radius_m = EXCLUDED.min_radius_m;

-- 4. Populate fact_telemetry_summary
INSERT INTO analytics.fact_telemetry_summary (
    race_key,
    driver_key,
    lap_key,
    total_samples,
    avg_speed_kmh,
    max_speed_kmh,
    avg_throttle_pct,
    full_throttle_samples,
    full_throttle_pct,
    braking_samples,
    braking_pct,
    coasting_samples,
    coasting_pct,
    drs_active_samples,
    drs_active_pct,
    avg_rpm,
    max_rpm,
    avg_g_combined,
    max_g_combined,
    max_g_lateral,
    max_g_longitudinal,
    total_gear_shifts
)
SELECT 
    r.race_key,
    d.driver_key,
    l_dim.lap_key,
    COUNT(*) AS total_samples,
    ROUND(AVG(t.speed_kmh)::numeric, 3) AS avg_speed_kmh,
    ROUND(MAX(t.speed_kmh)::numeric, 3) AS max_speed_kmh,
    ROUND(AVG(t.throttle_pct)::numeric, 3) AS avg_throttle_pct,
    SUM(CASE WHEN t.throttle_pct >= 95.0 THEN 1 ELSE 0 END) AS full_throttle_samples,
    ROUND((SUM(CASE WHEN t.throttle_pct >= 95.0 THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100.0), 3) AS full_throttle_pct,
    SUM(CASE WHEN t.is_braking = 1 THEN 1 ELSE 0 END) AS braking_samples,
    ROUND((SUM(CASE WHEN t.is_braking = 1 THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100.0), 3) AS braking_pct,
    SUM(CASE WHEN t.is_coasting = 1 THEN 1 ELSE 0 END) AS coasting_samples,
    ROUND((SUM(CASE WHEN t.is_coasting = 1 THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100.0), 3) AS coasting_pct,
    SUM(CASE WHEN t.drs IN (10, 12, 14) THEN 1 ELSE 0 END) AS drs_active_samples,
    ROUND((SUM(CASE WHEN t.drs IN (10, 12, 14) THEN 1 ELSE 0 END)::numeric / COUNT(*) * 100.0), 3) AS drs_active_pct,
    ROUND(AVG(t.rpm)::numeric, 1) AS avg_rpm,
    MAX(t.rpm) AS max_rpm,
    ROUND(AVG(t.g_combined)::numeric, 3) AS avg_g_combined,
    ROUND(MAX(t.g_combined)::numeric, 3) AS max_g_combined,
    ROUND(MAX(ABS(t.g_lateral))::numeric, 3) AS max_g_lateral,
    ROUND(MAX(t.g_longitudinal)::numeric, 3) AS max_g_longitudinal,
    MAX(t.gear_change_count) AS total_gear_shifts
FROM public.telemetry_features t
CROSS JOIN (SELECT race_key FROM analytics.dim_race LIMIT 1) r
JOIN analytics.dim_driver d ON d.driver_id = t.driver_id
JOIN analytics.dim_lap l_dim ON l_dim.driver_id = t.driver_id AND l_dim.lap_number = t.lap_number
GROUP BY r.race_key, d.driver_key, l_dim.lap_key
ON CONFLICT (race_key, driver_key, lap_key) DO UPDATE SET
    total_samples = EXCLUDED.total_samples,
    avg_speed_kmh = EXCLUDED.avg_speed_kmh,
    max_speed_kmh = EXCLUDED.max_speed_kmh,
    avg_throttle_pct = EXCLUDED.avg_throttle_pct,
    full_throttle_samples = EXCLUDED.full_throttle_samples,
    full_throttle_pct = EXCLUDED.full_throttle_pct,
    braking_samples = EXCLUDED.braking_samples,
    braking_pct = EXCLUDED.braking_pct,
    coasting_samples = EXCLUDED.coasting_samples,
    coasting_pct = EXCLUDED.coasting_pct,
    drs_active_samples = EXCLUDED.drs_active_samples,
    drs_active_pct = EXCLUDED.drs_active_pct,
    avg_rpm = EXCLUDED.avg_rpm,
    max_rpm = EXCLUDED.max_rpm,
    avg_g_combined = EXCLUDED.avg_g_combined,
    max_g_combined = EXCLUDED.max_g_combined,
    max_g_lateral = EXCLUDED.max_g_lateral,
    max_g_longitudinal = EXCLUDED.max_g_longitudinal,
    total_gear_shifts = EXCLUDED.total_gear_shifts;

-- 5. Populate fact_streaming_operations
INSERT INTO analytics.fact_streaming_operations (
    audit_id,
    query_name,
    batch_id,
    batch_started_at,
    batch_completed_at,
    batch_duration_ms,
    records_received,
    records_inserted,
    records_updated,
    records_rejected,
    records_duplicate,
    duplicate_rate_pct,
    throughput_records_per_sec,
    processing_status,
    has_error,
    error_message
)
SELECT 
    sba.audit_id,
    sba.query_name,
    sba.batch_id,
    sba.batch_started_at,
    sba.batch_completed_at,
    ROUND((EXTRACT(EPOCH FROM (COALESCE(sba.batch_completed_at, sba.batch_started_at) - sba.batch_started_at)) * 1000.0)::numeric, 2) AS batch_duration_ms,
    sba.records_received,
    sba.records_inserted,
    sba.records_updated,
    sba.records_rejected,
    sba.records_duplicate,
    CASE 
        WHEN sba.records_received > 0 
        THEN ROUND((sba.records_duplicate::numeric / sba.records_received::numeric * 100.0), 4)
        ELSE 0.0000 
    END AS duplicate_rate_pct,
    CASE 
        WHEN sba.batch_completed_at > sba.batch_started_at 
        THEN ROUND((sba.records_received::numeric / NULLIF(EXTRACT(EPOCH FROM (sba.batch_completed_at - sba.batch_started_at)), 0))::numeric, 2)
        ELSE 0.00 
    END AS throughput_records_per_sec,
    sba.processing_status,
    (sba.processing_status = 'FAILED' OR sba.error_message IS NOT NULL) AS has_error,
    sba.error_message
FROM streaming.streaming_batch_audit sba
ON CONFLICT (query_name, batch_id) DO UPDATE SET
    batch_started_at = EXCLUDED.batch_started_at,
    batch_completed_at = EXCLUDED.batch_completed_at,
    batch_duration_ms = EXCLUDED.batch_duration_ms,
    records_received = EXCLUDED.records_received,
    records_inserted = EXCLUDED.records_inserted,
    records_updated = EXCLUDED.records_updated,
    records_rejected = EXCLUDED.records_rejected,
    records_duplicate = EXCLUDED.records_duplicate,
    duplicate_rate_pct = EXCLUDED.duplicate_rate_pct,
    throughput_records_per_sec = EXCLUDED.throughput_records_per_sec,
    processing_status = EXCLUDED.processing_status,
    has_error = EXCLUDED.has_error,
    error_message = EXCLUDED.error_message;

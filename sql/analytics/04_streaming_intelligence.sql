-- ==============================================================================
-- PHASE 9: STREAMING INTELLIGENCE MART
-- Schema: analytics
-- Domain: Kafka & Spark Structured Streaming Operations, Ingestion Health, Deduplication
-- ==============================================================================

-- ------------------------------------------------------------------------------
-- 1. ANALYTICAL VIEWS
-- ------------------------------------------------------------------------------

-- View: Streaming Pipeline Operational Health
CREATE OR REPLACE VIEW analytics.v_streaming_pipeline_health AS
SELECT 
    query_name,
    COUNT(*) AS total_batches_processed,
    SUM(CASE WHEN processing_status IN ('SUCCESS', 'COMPLETED') THEN 1 ELSE 0 END) AS successful_batches,
    SUM(CASE WHEN has_error THEN 1 ELSE 0 END) AS failed_batches,
    SUM(records_received) AS total_records_received,
    SUM(records_inserted) AS total_records_inserted,
    SUM(records_updated) AS total_records_updated,
    SUM(records_duplicate) AS total_duplicate_records_filtered,
    SUM(records_rejected) AS total_records_rejected,
    CASE 
        WHEN SUM(records_received) > 0 
        THEN ROUND((SUM(records_duplicate)::numeric / SUM(records_received)::numeric * 100.0), 4)
        ELSE 0.0000 
    END AS global_duplicate_rate_pct,
    ROUND(AVG(batch_duration_ms)::numeric, 2) AS avg_batch_duration_ms,
    ROUND(MAX(batch_duration_ms)::numeric, 2) AS max_batch_duration_ms,
    ROUND(AVG(throughput_records_per_sec)::numeric, 2) AS avg_throughput_records_per_sec,
    ROUND(MAX(throughput_records_per_sec)::numeric, 2) AS peak_throughput_records_per_sec,
    MIN(batch_started_at) AS first_batch_started_at,
    MAX(batch_completed_at) AS last_batch_completed_at
FROM analytics.fact_streaming_operations
GROUP BY query_name;

-- View: Driver-Level Streaming Event Coverage & Ingestion Distribution
CREATE OR REPLACE VIEW analytics.v_streaming_driver_event_distribution AS
WITH canonical_counts AS (
    SELECT 
        driver_id,
        COUNT(*) AS canonical_record_count
    FROM public.telemetry_features
    GROUP BY driver_id
),
streaming_counts AS (
    SELECT 
        driver_id,
        COUNT(*) AS streaming_record_count,
        ROUND(AVG(speed_kmh)::numeric, 3) AS avg_speed_kmh,
        ROUND(MAX(speed_kmh)::numeric, 3) AS max_speed_kmh,
        ROUND(AVG(throttle_pct)::numeric, 3) AS avg_throttle_pct,
        SUM(CASE WHEN is_braking = 1 THEN 1 ELSE 0 END) AS brake_samples_count,
        MIN(event_timestamp) AS earliest_event_ts,
        MAX(event_timestamp) AS latest_event_ts
    FROM streaming.telemetry_events
    GROUP BY driver_id
)
SELECT 
    d.driver_id,
    d.driver_name,
    d.team,
    c.canonical_record_count,
    s.streaming_record_count,
    (s.streaming_record_count - c.canonical_record_count) AS coverage_delta,
    CASE 
        WHEN c.canonical_record_count IS NOT NULL AND c.canonical_record_count > 0
        THEN ROUND((s.streaming_record_count::numeric / c.canonical_record_count::numeric * 100.0), 3)
        ELSE 100.000 
    END AS ingestion_coverage_pct,
    s.avg_speed_kmh,
    s.max_speed_kmh,
    s.avg_throttle_pct,
    s.brake_samples_count
FROM analytics.dim_driver d
JOIN streaming_counts s ON s.driver_id = d.driver_id
LEFT JOIN canonical_counts c ON c.driver_id = d.driver_id
ORDER BY s.streaming_record_count DESC;

-- ------------------------------------------------------------------------------
-- 2. REUSABLE ANALYTICAL QUERIES
-- ------------------------------------------------------------------------------

-- Query 1: Overall Streaming Infrastructure Performance Summary
SELECT * FROM analytics.v_streaming_pipeline_health;

-- Query 2: Micro-Batch Execution Latency and Deduplication Efficiency
SELECT 
    batch_id,
    query_name,
    records_received,
    records_inserted,
    records_duplicate,
    duplicate_rate_pct,
    batch_duration_ms,
    throughput_records_per_sec,
    processing_status
FROM analytics.fact_streaming_operations
ORDER BY batch_id ASC
LIMIT 15;

-- Query 3: Driver Ingestion Coverage and Cross-System Parity
SELECT 
    driver_id,
    driver_name,
    team,
    canonical_record_count,
    streaming_record_count,
    coverage_delta,
    ingestion_coverage_pct,
    avg_speed_kmh,
    max_speed_kmh
FROM analytics.v_streaming_driver_event_distribution
ORDER BY canonical_record_count DESC;

-- Query 4: Streaming Health Audit Check
SELECT 
    COUNT(*) AS total_audited_batches,
    SUM(CASE WHEN has_error = TRUE THEN 1 ELSE 0 END) AS total_failed_batches,
    CASE 
        WHEN SUM(CASE WHEN has_error = TRUE THEN 1 ELSE 0 END) = 0 
        THEN 'STREAMING PIPELINE FULLY HEALTHY'
        ELSE 'STREAMING PIPELINE ANOMALIES DETECTED'
    END AS operational_health_verdict
FROM analytics.fact_streaming_operations;

export interface HealthStatus {
  status: string;
  database_connected: boolean;
  kafka_connected: boolean;
  version: string;
  timestamp: string;
}

export interface RaceSummary {
  race_id: string;
  event_name: string;
  circuit_name: string;
  year: number;
  circuit_length_m: number;
  total_participating_drivers: number;
  total_laps_analyzed: number;
  total_clean_flying_laps: number;
  total_vsc_laps: number;
  total_start_laps: number;
  total_dnf_laps: number;
  total_distance_km: number;
  total_telemetry_samples: number;
  avg_clean_flying_speed_kmh: number | null;
  max_race_speed_kmh: number | null;
  avg_clean_lap_time_s: number | null;
  fastest_valid_lap_s: number | null;
}

export interface FastestLap {
  session_rank: number;
  driver_id: string;
  driver_name: string;
  team: string;
  lap_number: number;
  lap_time_s: number;
  gap_to_p1_s: number;
  avg_speed_kmh: number;
  max_speed_kmh: number;
  sector1_s: number | null;
  sector2_s: number | null;
  sector3_s: number | null;
}

export interface SectorBenchmark {
  sector_number: number;
  sector_name: string;
  best_driver: string;
  best_team: string;
  best_lap: number;
  best_sector_time_s: number;
  avg_sector_time_s: number;
  avg_speed_kmh: number;
  max_speed_kmh: number;
  characteristics: string;
}

export interface LapDistribution {
  classification: string;
  count: number;
  percentage: number;
}

export interface DriverListItem {
  driver_id: string;
  driver_name: string;
  team: string;
  driver_number: number | null;
}

export interface DriverPerformanceSummary {
  driver_id: string;
  driver_name: string;
  team: string;
  driver_number: number | null;
  total_laps: number;
  clean_flying_laps: number;
  best_lap_time_s: number | null;
  pace_rank: number | null;
  avg_lap_time_s: number | null;
  lap_time_stddev_s: number | null;
  avg_clean_speed_kmh: number | null;
  max_clean_speed_kmh: number | null;
  speed_stddev_kmh: number | null;
  avg_throttle_pct: number | null;
  full_throttle_pct: number | null;
  total_clean_braking_s: number | null;
  braking_pct: number | null;
  peak_decel_g: number | null;
  drs_active_pct: number | null;
  avg_apex_speed_kmh: number | null;
}

export interface TeammateComparison {
  team: string;
  leader_driver: string;
  leader_best_lap_s: number;
  follower_driver: string;
  follower_best_lap_s: number;
  team_delta_s: number;
  speed_delta_kmh: number;
  throttle_pct_delta: number;
}

export interface HeadToHeadData {
  driver_a: DriverPerformanceSummary;
  driver_b: DriverPerformanceSummary;
  comparison_metrics: Array<{
    metric: string;
    driver_a: number | null;
    driver_b: number | null;
  }>;
}

export interface TelemetryPoint {
  distance_m: number;
  speed_kmh: number;
  throttle_pct: number;
  is_braking: number;
  rpm: number | null;
  gear: number | null;
  drs: number | null;
  corner_id: number | null;
  sector: number | null;
}

export interface TelemetrySlice {
  driver_id: string;
  lap_number: number;
  lap_classification: string;
  sample_count: number;
  downsampled: boolean;
  points: TelemetryPoint[];
}

export interface CornerPerformance {
  corner_id: number;
  turn_direction: string;
  corner_classification: string;
  min_radius_m: number | null;
  total_traversals: number;
  avg_entry_speed_kmh: number;
  avg_apex_speed_kmh: number;
  min_apex_speed_kmh: number;
  max_apex_speed_kmh: number;
  fastest_driver: string;
  fastest_team: string;
  avg_exit_speed_kmh: number;
  avg_speed_loss_kmh: number;
  avg_exit_accel_kmh: number;
  avg_corner_duration_s: number;
}

export interface SpeedTrap {
  speed_rank: number;
  driver_id: string;
  driver_name: string;
  team: string;
  peak_lap: number;
  speed_trap_kmh: number;
}

export interface BrakingZone {
  corner_id: number;
  turn_direction: string;
  avg_entry_speed_kmh: number;
  avg_apex_speed_kmh: number;
  avg_speed_loss_kmh: number;
  max_speed_loss_kmh: number;
  braking_severity_rank: number;
}

export interface ViewMeta {
  view_name: string;
  title: string;
  domain: string;
  description: string;
}

export interface ViewDataResponse {
  view_name: string;
  metadata: ViewMeta;
  total_rows: number;
  limit: number;
  offset: number;
  columns: string[];
  rows: Record<string, any>[];
}

export interface BenchmarkItem {
  query_id: string;
  query_name: string;
  planning_time_ms: number;
  execution_time_ms: number;
  median_latency_ms: number;
  plan_snippet: string;
}

export interface SparkSummary {
  engine: string;
  version: string;
  dataset_name: string;
  canonical_record_count: number;
  total_features_count: number;
  features_list: string[];
  domains_evaluated: number;
  exact_parity_percentage: number;
  reconciliation_status: string;
  batch_vs_streaming_notes: string;
}

export interface StreamingOverview {
  kafka_broker: {
    bootstrap_servers: string;
    status: string;
    cluster_mode: string;
    topic: string;
    topic_metadata: any;
  };
  spark_structured_streaming: {
    checkpoint_directory: string;
    watermark_delay: string;
    trigger_mode: string;
    idempotent_recovery: string;
  };
  pipeline_health: Array<{
    query_name: string;
    total_batches_processed: number;
    successful_batches: number;
    failed_batches: number;
    total_records_received: number;
    total_records_inserted: number;
    total_duplicate_records_filtered: number;
    global_duplicate_rate_pct: number;
    avg_batch_duration_ms: number;
    avg_throughput_records_per_sec: number;
  }>;
  streaming_nature: string;
}

export interface StreamingDriverDistribution {
  driver_id: string;
  driver_name: string;
  team: string;
  canonical_record_count: number | null;
  streaming_record_count: number;
  coverage_delta: number | null;
  ingestion_coverage_pct: number;
  avg_speed_kmh: number;
  max_speed_kmh: number;
  avg_throttle_pct: number;
  brake_sample_count: number;
}

export interface MLReadiness {
  platform_status: string;
  features_ready_count: number;
  target_candidates: Array<{
    name: string;
    type: string;
    target_variable: string;
    description: string;
    evaluation_metric: string;
  }>;
  feature_sets: Array<{
    category: string;
    feature_count: number;
    features: string[];
    completeness_pct: number;
  }>;
  data_quality_score: number;
  planned_phase_11_models: string[];
  model_readiness_notes: string;
}


export interface MLModelStatus {
  status: string;
  models: Record<string, {
    available: boolean;
    path: string;
    model_size_bytes: number;
    has_metadata: boolean;
  }>;
  governance: {
    phase: string;
    simulated_predictions: boolean;
    dataset_scope: string;
  };
}

export interface MLAnomalyItem {
  driver: string;
  lap_number: number;
  distance_m: number;
  relative_distance: number;
  session_time: string;
  anomaly_score: number;
  speed_kmh: number;
  throttle_pct: number;
  brake_pct: number;
  top_contributing_factors: Array<{
    feature: string;
    value: number;
    deviation_z: number;
  }>;
  suspected_cause: string;
}

export interface MLAnomalyResponse {
  status: string;
  algorithm: string;
  contamination_rate: number;
  total_flagged: number;
  filtered_count: number;
  score_distribution: {
    total_observations: number;
    contamination_rate: number;
    score_threshold: number;
    score_min: number;
    score_max: number;
    score_median: number;
    score_p01: number;
    score_p05: number;
    score_p95: number;
  };
  anomalies: MLAnomalyItem[];
}

export interface MLClusterPoint {
  driver: string;
  pca_x: number;
  pca_y: number;
  cluster_id: number;
  speed_mean_kmh: number;
  apex_speed_mean_kmh: number;
  full_throttle_pct: number;
  braking_pct: number;
}

export interface MLClusterProfile {
  cluster_id: number;
  archetype_label: string;
  member_count: number;
  drivers: string[];
  feature_means: Record<string, number>;
}

export interface MLClusterResponse {
  status: string;
  algorithm: string;
  n_clusters: number;
  silhouette_score: number;
  davies_bouldin_index: number;
  calinski_harabasz_index: number;
  pca_explained_variance_ratio: number[];
  cluster_profiles: MLClusterProfile[];
  driver_points: MLClusterPoint[];
  exploratory_caveats: string[];
}

export interface MLSamplePrediction {
  index: number;
  driver: string;
  actual_lap_time_s: number;
  predicted_lap_time_s: number;
  residual_s: number;
  abs_error_s: number;
}

export interface MLPredictionResponse {
  status: string;
  task: string;
  sample_size: number;
  validation_strategy: string;
  best_model: string;
  model_comparison: Record<string, {
    mae_s: number;
    rmse_s: number;
    r2: number;
    fold_maes: number[];
  }>;
  feature_importance: Array<{
    feature: string;
    importance: number;
  }>;
  sample_predictions: MLSamplePrediction[];
  feasibility_assessment: {
    status: string;
    sample_size_caveat: string;
    generalization_limitation: string;
  };
}

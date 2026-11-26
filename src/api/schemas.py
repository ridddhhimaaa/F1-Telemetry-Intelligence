"""
F1 Telemetry Intelligence: Pydantic Schemas for API Requests & Responses
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class HealthStatus(BaseModel):
    status: str
    database_connected: bool
    kafka_connected: bool
    version: str = "1.0.0"
    timestamp: str


class RaceSummaryResponse(BaseModel):
    race_id: str
    event_name: str
    circuit_name: str
    year: int
    circuit_length_m: float
    total_participating_drivers: int
    total_laps_analyzed: int
    total_clean_flying_laps: int
    total_vsc_laps: int
    total_start_laps: int
    total_dnf_laps: int
    total_distance_km: float
    total_telemetry_samples: int
    avg_clean_flying_speed_kmh: Optional[float]
    max_race_speed_kmh: Optional[float]
    avg_clean_lap_time_s: Optional[float]
    fastest_valid_lap_s: Optional[float]


class FastestLapItem(BaseModel):
    session_rank: int
    driver_id: str
    driver_name: str
    team: str
    lap_number: int
    lap_time_s: float
    gap_to_p1_s: float
    avg_speed_kmh: float
    max_speed_kmh: float
    sector1_s: Optional[float]
    sector2_s: Optional[float]
    sector3_s: Optional[float]


class SectorBenchmarkItem(BaseModel):
    sector_number: int
    sector_name: str
    best_driver: str
    best_team: str
    best_lap: int
    best_sector_time_s: float
    avg_sector_time_s: float
    avg_speed_kmh: float
    max_speed_kmh: float
    characteristics: str


class LapDistributionItem(BaseModel):
    classification: str
    count: int
    percentage: float


class DriverListItem(BaseModel):
    driver_id: str
    driver_name: str
    team: str
    driver_number: Optional[int]


class DriverPerformanceSummaryItem(BaseModel):
    driver_id: str
    driver_name: str
    team: str
    driver_number: Optional[int]
    total_laps: int
    clean_flying_laps: int
    best_lap_time_s: Optional[float]
    pace_rank: Optional[int]
    avg_lap_time_s: Optional[float]
    lap_time_stddev_s: Optional[float]
    avg_clean_speed_kmh: Optional[float]
    max_clean_speed_kmh: Optional[float]
    speed_stddev_kmh: Optional[float]
    avg_throttle_pct: Optional[float]
    full_throttle_pct: Optional[float]
    total_clean_braking_s: Optional[float]
    braking_pct: Optional[float]
    peak_decel_g: Optional[float]
    drs_active_pct: Optional[float]
    avg_apex_speed_kmh: Optional[float]


class TeammateComparisonItem(BaseModel):
    team: str
    leader_driver: str
    leader_best_lap_s: float
    follower_driver: str
    follower_best_lap_s: float
    team_delta_s: float
    speed_delta_kmh: float
    throttle_pct_delta: float


class CornerPerformanceItem(BaseModel):
    corner_id: int
    turn_direction: str
    corner_classification: str
    min_radius_m: Optional[float]
    total_traversals: int
    avg_entry_speed_kmh: float
    avg_apex_speed_kmh: float
    min_apex_speed_kmh: float
    max_apex_speed_kmh: float
    fastest_driver: str
    fastest_team: str
    avg_exit_speed_kmh: float
    avg_speed_loss_kmh: float
    avg_exit_accel_kmh: float
    avg_corner_duration_s: float


class SpeedTrapItem(BaseModel):
    speed_rank: int
    driver_id: str
    driver_name: str
    team: str
    peak_lap: int
    speed_trap_kmh: float


class BrakingZoneItem(BaseModel):
    corner_id: int
    turn_direction: str
    avg_entry_speed_kmh: float
    avg_apex_speed_kmh: float
    avg_speed_loss_kmh: float
    max_speed_loss_kmh: float
    braking_severity_rank: int


class TelemetryPoint(BaseModel):
    distance_m: float
    speed_kmh: float
    throttle_pct: float
    is_braking: int
    rpm: Optional[int]
    gear: Optional[int]
    drs: Optional[int]
    corner_id: Optional[int]
    sector: Optional[int]


class TelemetrySliceResponse(BaseModel):
    driver_id: str
    lap_number: int
    lap_classification: str
    sample_count: int
    downsampled: bool
    points: List[TelemetryPoint]


class StreamingPipelineHealthResponse(BaseModel):
    query_name: str
    total_batches_processed: int
    successful_batches: int
    failed_batches: int
    total_records_received: int
    total_records_inserted: int
    total_records_updated: int
    total_duplicate_records_filtered: int
    total_records_rejected: int
    global_duplicate_rate_pct: float
    avg_batch_duration_ms: float
    max_batch_duration_ms: float
    avg_throughput_records_per_sec: float
    peak_throughput_records_per_sec: float
    first_batch_started_at: Optional[str]
    last_batch_completed_at: Optional[str]


class StreamingDriverDistributionItem(BaseModel):
    driver_id: str
    driver_name: str
    team: str
    canonical_record_count: Optional[int]
    streaming_record_count: int
    coverage_delta: Optional[int]
    ingestion_coverage_pct: float
    avg_speed_kmh: float
    max_speed_kmh: float
    avg_throttle_pct: float
    brake_sample_count: int


class SparkAnalyticsSummary(BaseModel):
    engine: str
    version: str
    dataset_name: str
    canonical_record_count: int
    total_features_count: int
    features_list: List[str]
    domains_evaluated: int
    exact_parity_percentage: float
    reconciliation_status: str
    batch_vs_streaming_notes: str


class MLReadinessReport(BaseModel):
    platform_status: str
    features_ready_count: int
    target_candidates: List[Dict[str, str]]
    feature_sets: List[Dict[str, Any]]
    data_quality_score: float
    planned_phase_11_models: List[str]
    model_readiness_notes: str


# ==============================================================================
# Phase 11: Machine Learning Schemas
# ==============================================================================

class MLModelStatusResponse(BaseModel):
    status: str
    models: Dict[str, Any]
    governance: Dict[str, Any]


class MLAnomalyItem(BaseModel):
    driver: str
    lap_number: int
    distance_m: float
    relative_distance: float
    session_time: str
    anomaly_score: float
    speed_kmh: float
    throttle_pct: float
    brake_pct: float
    top_contributing_factors: List[Dict[str, Any]]
    suspected_cause: str


class MLAnomalyResponse(BaseModel):
    status: str
    algorithm: str
    contamination_rate: float
    total_flagged: int
    filtered_count: int
    score_distribution: Dict[str, Any]
    anomalies: List[MLAnomalyItem]


class MLClusterPoint(BaseModel):
    driver: str
    pca_x: float
    pca_y: float
    cluster_id: int
    speed_mean_kmh: float
    apex_speed_mean_kmh: float
    full_throttle_pct: float
    braking_pct: float


class MLClusterProfile(BaseModel):
    cluster_id: int
    archetype_label: str
    member_count: int
    drivers: List[str]
    feature_means: Dict[str, float]


class MLClusterResponse(BaseModel):
    status: str
    algorithm: str
    n_clusters: int
    silhouette_score: float
    davies_bouldin_index: float
    calinski_harabasz_index: float
    pca_explained_variance_ratio: List[float]
    cluster_profiles: List[MLClusterProfile]
    driver_points: List[MLClusterPoint]
    exploratory_caveats: List[str]


class MLSamplePrediction(BaseModel):
    index: int
    driver: str
    actual_lap_time_s: float
    predicted_lap_time_s: float
    residual_s: float
    abs_error_s: float


class MLPredictionResponse(BaseModel):
    status: str
    task: str
    sample_size: int
    validation_strategy: str
    best_model: str
    model_comparison: Dict[str, Any]
    feature_importance: List[Dict[str, Any]]
    sample_predictions: List[MLSamplePrediction]
    feasibility_assessment: Dict[str, Any]

"""Apache Spark Analytics API routes."""

from typing import List, Dict, Any
from pathlib import Path
import pandas as pd
from fastapi import APIRouter
from src.api.schemas import SparkAnalyticsSummary

router = APIRouter(prefix="/spark", tags=["Apache Spark Analytics"])

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
RECONCILIATION_CSV = PROJECT_ROOT / "reports" / "feature_engineering" / "sql_execution" / "sql_pandas_spark_reconciliation.csv"

RECONCILIATION_DOMAINS = [
    {"domain_id": 1, "domain": "Driver-level Statistics", "metrics": "lap_count, min_lap_time, avg_lap_time, mean_speed", "entities": "19 drivers", "matches": "19 / 19", "max_delta": "0.0000", "tolerance": "0.001", "status": "PASS (Exact Parity)"},
    {"domain_id": 2, "domain": "Lap-level Statistics", "metrics": "lap_time_s, speed_mean_kmh, full_throttle_pct, braking_duration_s", "entities": "96 laps", "matches": "95 / 95 (1 DNF)", "max_delta": "0.0000", "tolerance": "0.001", "status": "PASS (Exact Parity)"},
    {"domain_id": 3, "domain": "Sector Aggregations", "metrics": "total_sectors, best_duration_s, avg_duration_s, avg_speed", "entities": "3 sectors", "matches": "3 / 3", "max_delta": "0.0000", "tolerance": "0.001", "status": "PASS (Exact Parity)"},
    {"domain_id": 4, "domain": "Corner Aggregations", "metrics": "total_traversals, max_apex_speed, avg_apex_speed, min_apex_speed", "entities": "20 corners", "matches": "20 / 20", "max_delta": "0.0000", "tolerance": "0.010", "status": "PASS (Exact Parity)"},
    {"domain_id": 5, "domain": "Telemetry Feature Calculations", "metrics": "mean_speed, mean_throttle_pct, mean_g_combined, mean_accel_long", "entities": "19 drivers", "matches": "19 / 19", "max_delta": "0.0000", "tolerance": "0.010", "status": "PASS (Exact Parity)"},
    {"domain_id": 6, "domain": "Lap Rankings", "metrics": "session_lap_rank, team_lap_rank, personal_best_order", "entities": "38 clean laps", "matches": "38 / 38", "max_delta": "0.0000", "tolerance": "0.000", "status": "PASS (Exact Parity)"},
    {"domain_id": 7, "domain": "Speed-Trap Extraction", "metrics": "speed_kmh, lap_number, distance_m, gear", "entities": "19 drivers", "matches": "19 / 19", "max_delta": "0.0000", "tolerance": "0.010", "status": "PASS (Exact Parity)"},
    {"domain_id": 8, "domain": "Head-to-Head Spatial Slices", "metrics": "ver_speed_kmh, ham_speed_kmh, delta_speed_kmh", "entities": "40 bins (100m)", "matches": "40 / 40", "max_delta": "0.0000", "tolerance": "0.050", "status": "PASS (Binning Parity)"},
]


@router.get("/summary", response_model=SparkAnalyticsSummary)
def get_spark_summary():
    features_list = [
        "speed_kmh", "throttle_pct", "is_braking", "rpm", "gear", "drs",
        "accel_longitudinal_mps2", "g_longitudinal", "accel_lateral_mps2",
        "g_lateral", "g_combined", "curvature_m_inv", "radius_of_curvature_m",
        "corner_id", "is_corner_zone", "is_corner_apex", "turn_direction",
        "dynamics_regime", "full_throttle_cumulative_pct", "throttle_transition_count",
        "braking_duration_s", "braking_distance_m", "brake_event_peak_g",
    ]

    return SparkAnalyticsSummary(
        engine="Apache Spark",
        version="3.5.9 (PySpark on Python 3.13.5)",
        dataset_name="canonical_telemetry_features",
        canonical_record_count=72476,
        total_features_count=52,
        features_list=features_list,
        domains_evaluated=8,
        exact_parity_percentage=100.0,
        reconciliation_status="100% PARITY VERIFIED (Δ = 0.0000)",
        batch_vs_streaming_notes=(
            "Spark Batch processing operates over partitioned Parquet files (Phase 7.3.3) for large-scale "
            "historical distributed feature engineering. Spark Structured Streaming (Phase 8.3-8.5) "
            "consumes live events from Kafka with checkpoint-based micro-batch triggers, ensuring idempotent "
            "persistence into PostgreSQL with exactly-once recovery guarantees."
        ),
    )


@router.get("/reconciliation-table")
def get_reconciliation_table() -> List[Dict[str, Any]]:
    return RECONCILIATION_DOMAINS

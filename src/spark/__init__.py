"""
F1 Telemetry Intelligence - Apache Spark Distributed Processing Core
Milestone 7.1, 7.2 & 7.3: Session Factory, Schema Validation, Parquet Ingestion, Transformations & Analytics
"""

from src.spark.session import (
    get_spark_session,
    stop_spark_session,
    get_spark_diagnostics,
    SPARK_PYTHON_EXE,
)
from src.spark.schemas import (
    RESAMPLED_TELEMETRY_SCHEMA,
    LAP_FEATURES_SCHEMA,
    SECTOR_FEATURES_SCHEMA,
    CORNER_FEATURES_SCHEMA,
    TELEMETRY_FEATURES_COMPAT_SCHEMA,
    PROCESSED_RACE_LAPS_COMPAT_SCHEMA,
    SPEED_TRAP_SCHEMA,
    HEAD_TO_HEAD_SPATIAL_SCHEMA,
    LAP_RANKING_SCHEMA,
    validate_dataframe_schema,
)
from src.spark.ingestion import (
    load_resampled_telemetry,
    load_lap_features,
    load_sector_features,
    load_corner_features,
    load_telemetry_features_compat,
    load_processed_race_laps_compat,
    create_compat_parquet,
    run_windows_write_read_smoke_test,
)
from src.spark.transformations import (
    compute_spatial_derivatives,
    compute_rolling_telemetry_windows,
    filter_clean_flying_laps,
    aggregate_driver_lap_telemetry,
    DRIVER_LAP_AGGREGATE_SCHEMA,
)
from src.spark.aggregations import (
    aggregate_sector_telemetry,
    aggregate_corner_telemetry,
    compare_driver_sector_performance,
    compare_driver_corner_performance,
    aggregate_lap_features_spark,
)
from src.spark.analytics import (
    extract_speed_traps,
    compare_driver_head_to_head_spatial,
    rank_clean_flying_laps,
)

__all__ = [
    "get_spark_session",
    "stop_spark_session",
    "get_spark_diagnostics",
    "SPARK_PYTHON_EXE",
    "RESAMPLED_TELEMETRY_SCHEMA",
    "LAP_FEATURES_SCHEMA",
    "SECTOR_FEATURES_SCHEMA",
    "CORNER_FEATURES_SCHEMA",
    "TELEMETRY_FEATURES_COMPAT_SCHEMA",
    "PROCESSED_RACE_LAPS_COMPAT_SCHEMA",
    "SPEED_TRAP_SCHEMA",
    "HEAD_TO_HEAD_SPATIAL_SCHEMA",
    "LAP_RANKING_SCHEMA",
    "validate_dataframe_schema",
    "load_resampled_telemetry",
    "load_lap_features",
    "load_sector_features",
    "load_corner_features",
    "load_telemetry_features_compat",
    "load_processed_race_laps_compat",
    "create_compat_parquet",
    "run_windows_write_read_smoke_test",
    "compute_spatial_derivatives",
    "compute_rolling_telemetry_windows",
    "filter_clean_flying_laps",
    "aggregate_driver_lap_telemetry",
    "DRIVER_LAP_AGGREGATE_SCHEMA",
    "aggregate_sector_telemetry",
    "aggregate_corner_telemetry",
    "compare_driver_sector_performance",
    "compare_driver_corner_performance",
    "aggregate_lap_features_spark",
    "extract_speed_traps",
    "compare_driver_head_to_head_spatial",
    "rank_clean_flying_laps",
]

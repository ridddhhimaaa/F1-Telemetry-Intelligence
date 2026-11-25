"""
F1 Telemetry Intelligence: Spark Structured Streaming Aggregations
Phase 8.3: Driver-Level, Lap-Level & Event-Time Windowed Telemetry Metrics
"""

import logging
from typing import Optional

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

logger = logging.getLogger(__name__)


def aggregate_driver_speed_throttle(
    telemetry_df: DataFrame,
    filter_valid: bool = True,
    flying_laps_only: bool = False,
) -> DataFrame:
    """
    Compute live driver-level summary aggregations.

    Aggregations:
    - Event count
    - Average speed (km/h)
    - Peak top speed (km/h)
    - Average throttle percentage
    - Total braking samples count

    Parameters:
    -----------
    telemetry_df : DataFrame
        Validated or parsed telemetry DataFrame.
    filter_valid : bool
        If True, restrict aggregation to records with is_valid_telemetry == True.
    flying_laps_only : bool
        If True, restrict aggregation to lap_classification == 'COMPLETE_FLYING_LAP'.

    Returns:
    --------
    DataFrame
        Grouped driver aggregation DataFrame.
    """
    filtered = telemetry_df
    if filter_valid and "is_valid_telemetry" in filtered.columns:
        filtered = filtered.filter(F.col("is_valid_telemetry") == True)

    if flying_laps_only and "lap_classification" in filtered.columns:
        filtered = filtered.filter(F.col("lap_classification") == "COMPLETE_FLYING_LAP")

    agg_df = (
        filtered
        .groupBy("driver_id")
        .agg(
            F.count(F.lit(1)).alias("sample_count"),
            F.round(F.avg("speed_kmh"), 2).alias("avg_speed_kmh"),
            F.round(F.max("speed_kmh"), 2).alias("max_speed_kmh"),
            F.round(F.avg("throttle_pct"), 2).alias("avg_throttle_pct"),
            F.sum(F.coalesce(F.col("is_braking"), F.lit(0))).alias("brake_sample_count"),
        )
        .withColumn("event_count", F.col("sample_count"))
        .withColumn("braking_samples_count", F.col("brake_sample_count"))
    )

    return agg_df


def aggregate_lap_metrics(
    telemetry_df: DataFrame,
    filter_valid: bool = True,
) -> DataFrame:
    """
    Compute per-driver and per-lap telemetry benchmarks.

    Parameters:
    -----------
    telemetry_df : DataFrame
        Validated or parsed telemetry DataFrame.
    filter_valid : bool
        If True, filter only valid telemetry records.

    Returns:
    --------
    DataFrame
        Grouped driver and lap aggregation DataFrame.
    """
    filtered = telemetry_df
    if filter_valid and "is_valid_telemetry" in filtered.columns:
        filtered = filtered.filter(F.col("is_valid_telemetry") == True)

    agg_df = (
        filtered
        .groupBy("driver_id", "lap_number")
        .agg(
            F.count(F.lit(1)).alias("sample_count"),
            F.round(F.max("speed_kmh"), 2).alias("max_speed_kmh"),
            F.round(F.avg("speed_kmh"), 2).alias("avg_speed_kmh"),
            F.round(F.max("distance_m"), 2).alias("max_distance_m"),
        )
        .withColumn("lap_event_count", F.col("sample_count"))
        .withColumn("top_speed_kmh", F.col("max_speed_kmh"))
        .withColumn("avg_lap_speed_kmh", F.col("avg_speed_kmh"))
        .withColumn("max_lap_distance_m", F.col("max_distance_m"))
    )

    return agg_df


def aggregate_windowed_driver_telemetry(
    telemetry_df: DataFrame,
    window_duration: str = "1 minute",
    slide_duration: str = "30 seconds",
    filter_valid: bool = True,
) -> DataFrame:
    """
    Compute event-time tumbling or sliding window driver telemetry metrics.

    Parameters:
    -----------
    telemetry_df : DataFrame
        Watermarked telemetry DataFrame with 'event_timestamp'.
    window_duration : str
        Window size string (e.g. '1 minute', '30 seconds').
    slide_duration : str
        Slide interval string (e.g. '30 seconds', '10 seconds').
    filter_valid : bool
        If True, filter only valid telemetry records.

    Returns:
    --------
    DataFrame
        Windowed aggregation DataFrame with window start/end timestamps.
    """
    filtered = telemetry_df
    if filter_valid and "is_valid_telemetry" in filtered.columns:
        filtered = filtered.filter(F.col("is_valid_telemetry") == True)

    window_col = F.window(F.col("event_timestamp"), window_duration, slide_duration)

    agg_df = (
        filtered
        .groupBy(window_col, "driver_id")
        .agg(
            F.count(F.lit(1)).alias("window_event_count"),
            F.round(F.avg("speed_kmh"), 2).alias("avg_window_speed_kmh"),
            F.round(F.max("speed_kmh"), 2).alias("max_window_speed_kmh"),
            F.round(F.avg("throttle_pct"), 2).alias("avg_window_throttle_pct"),
        )
        .select(
            F.col("window"),
            F.col("window.start").alias("window_start"),
            F.col("window.end").alias("window_end"),
            "driver_id",
            "window_event_count",
            F.col("window_event_count").alias("sample_count"),
            "avg_window_speed_kmh",
            F.col("avg_window_speed_kmh").alias("avg_speed_kmh"),
            "max_window_speed_kmh",
            F.col("max_window_speed_kmh").alias("max_speed_kmh"),
            "avg_window_throttle_pct",
            F.col("avg_window_throttle_pct").alias("avg_throttle_pct"),
        )
    )

    return agg_df

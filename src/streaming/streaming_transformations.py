"""
F1 Telemetry Intelligence: Spark Structured Streaming Transformations
Phase 8.3: Explicit JSON Schema Parsing, Validation, Watermarking & Deduplication
"""

import logging
from typing import Any, Dict, List, Optional

from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql.types import (
    BooleanType,
    DoubleType,
    IntegerType,
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

logger = logging.getLogger(__name__)

# Explicit Spark StructType schema for the JSON payload emitted to Kafka topic 'f1-telemetry'
# Matches the exact serialized TelemetryEvent contract
TELEMETRY_EVENT_SPARK_SCHEMA = StructType([
    StructField("event_id", StringType(), False),
    StructField("race_id", StringType(), False),
    StructField("driver_id", StringType(), False),
    StructField("lap_number", IntegerType(), False),
    StructField("time_seconds", DoubleType(), False),
    StructField("distance_m", DoubleType(), False),
    StructField("timestamp", StringType(), False),
    StructField("speed_kmh", DoubleType(), False),
    StructField("throttle_pct", DoubleType(), False),
    StructField("rpm", IntegerType(), True),
    StructField("gear", IntegerType(), True),
    StructField("is_braking", IntegerType(), True),
    StructField("drs", IntegerType(), True),
    StructField("lap_classification", StringType(), True),
    StructField("x_m", DoubleType(), True),
    StructField("y_m", DoubleType(), True),
    StructField("accel_longitudinal_mps2", DoubleType(), True),
    StructField("g_longitudinal", DoubleType(), True),
    StructField("g_lateral", DoubleType(), True),
    StructField("g_combined", DoubleType(), True),
])


def parse_kafka_telemetry_stream(
    raw_kafka_df: DataFrame,
    schema: Optional[StructType] = None,
) -> DataFrame:
    """
    Parse raw Kafka DataFrame (key, value, metadata) into structured columns.

    Parameters:
    -----------
    raw_kafka_df : DataFrame
        Streaming DataFrame returned by spark.readStream.format('kafka').
    schema : Optional[StructType]
        Spark StructType to parse JSON value; defaults to TELEMETRY_EVENT_SPARK_SCHEMA.

    Returns:
    --------
    DataFrame
        Parsed DataFrame with Kafka metadata and flattened telemetry columns.
    """
    event_schema = schema or TELEMETRY_EVENT_SPARK_SCHEMA
    cols = raw_kafka_df.columns

    select_exprs = [
        (F.col("key").cast("string") if "key" in cols else F.lit(None)).alias("kafka_key"),
        (F.col("topic") if "topic" in cols else F.lit(None)).alias("kafka_topic"),
        (F.col("partition") if "partition" in cols else F.lit(0)).alias("kafka_partition"),
        (F.col("offset") if "offset" in cols else F.lit(0)).alias("kafka_offset"),
        (F.col("timestamp") if "timestamp" in cols else F.current_timestamp()).alias("kafka_timestamp"),
        (F.col("timestampType") if "timestampType" in cols else F.lit(0)).alias("kafka_timestamp_type"),
        F.from_json(F.col("value").cast("string"), event_schema).alias("payload"),
    ]

    parsed_df = (
        raw_kafka_df
        .select(*select_exprs)
        .select(
            "kafka_key",
            "kafka_topic",
            "kafka_partition",
            "kafka_offset",
            "kafka_timestamp",
            "kafka_timestamp_type",
            "payload.*",
        )
        .withColumn(
            "event_timestamp",
            F.to_timestamp(F.col("timestamp")),
        )
    )

    return parsed_df


def validate_and_filter_telemetry(
    parsed_df: DataFrame,
    filter_invalid: bool = False,
) -> DataFrame:
    """
    Apply business rules and physical bounds validation to telemetry records.
    Separates valid records from corrupted or malformed events via boolean flag.

    Parameters:
    -----------
    parsed_df : DataFrame
        Parsed telemetry DataFrame.
    filter_invalid : bool
        If True, returns only records where is_valid_telemetry is True.
        If False, returns all records with audit flags attached.

    Returns:
    --------
    DataFrame
        DataFrame with 'is_valid_telemetry' and 'validation_error' audit columns
        (optionally filtered to valid records).
    """
    valid_condition = (
        F.col("event_id").isNotNull()
        & F.col("driver_id").isNotNull()
        & F.col("lap_number").isNotNull()
        & F.col("event_timestamp").isNotNull()
        & (F.col("speed_kmh") >= 0.0)
        & (F.col("speed_kmh") <= 400.0)
        & (F.col("throttle_pct") >= 0.0)
        & (F.col("throttle_pct") <= 100.0)
        & (F.col("distance_m").isNull() | (F.col("distance_m") >= 0.0))
        & (F.col("time_seconds").isNull() | (F.col("time_seconds") >= 0.0))
        & (F.col("is_braking").isNull() | F.col("is_braking").isin([0, 1]))
        & (F.col("gear").isNull() | ((F.col("gear") >= 0) & (F.col("gear") <= 8)))
        & (F.col("rpm").isNull() | ((F.col("rpm") >= 0) & (F.col("rpm") <= 16000)))
    )

    validated_df = parsed_df.withColumn(
        "is_valid_telemetry",
        F.when(valid_condition, F.lit(True)).otherwise(F.lit(False)),
    ).withColumn(
        "validation_error",
        F.when(F.col("event_id").isNull(), F.lit("MISSING_EVENT_ID"))
        .when(F.col("driver_id").isNull(), F.lit("MISSING_DRIVER_ID"))
        .when(F.col("event_timestamp").isNull(), F.lit("INVALID_TIMESTAMP"))
        .when((F.col("speed_kmh") < 0.0) | (F.col("speed_kmh") > 400.0), F.lit("SPEED_OUT_OF_BOUNDS"))
        .when((F.col("throttle_pct") < 0.0) | (F.col("throttle_pct") > 100.0), F.lit("THROTTLE_OUT_OF_BOUNDS"))
        .when((F.col("is_braking").isNotNull()) & (~F.col("is_braking").isin([0, 1])), F.lit("INVALID_BRAKE_STATE"))
        .when((F.col("gear").isNotNull()) & ((F.col("gear") < 0) | (F.col("gear") > 8)), F.lit("INVALID_GEAR"))
        .when((F.col("rpm").isNotNull()) & ((F.col("rpm") < 0) | (F.col("rpm") > 16000)), F.lit("RPM_OUT_OF_BOUNDS"))
        .otherwise(F.lit(None)),
    )

    if filter_invalid:
        return validated_df.filter(F.col("is_valid_telemetry") == True)
    return validated_df


def deduplicate_telemetry_stream(
    stream_df: DataFrame,
    watermark_delay: Optional[str] = "10 seconds",
    dedup_cols: Optional[List[str]] = None,
) -> DataFrame:
    """
    Apply deduplication across unique event_id.

    Contract & Watermark Semantics:
    -------------------------------
    - The canonical unique identifier for telemetry events is 'event_id'.
    - For unbounded streaming DataFrames with watermarking enabled, Spark's stateful
      streaming engine requires the watermark column ('event_timestamp') in the
      dropDuplicates expression so that expired state can be evicted from memory.
    - Limits of streaming watermark deduplication: Events arriving after the watermark
      has advanced past their timestamp are dropped. Deduplication state is bounded
      by the watermark window and is NOT an infinite historical database of all events.
    - Full, absolute event_id uniqueness across all historical time is guaranteed
      at the persistent storage layer by PRIMARY KEY (event_id) and idempotent upserts.

    Parameters:
    -----------
    stream_df : DataFrame
        Validated telemetry DataFrame containing 'event_id' (and 'event_timestamp').
    watermark_delay : Optional[str]
        Watermark duration string (e.g. '10 seconds'). If None or if stream_df is not
        streaming, watermark is skipped.
    dedup_cols : Optional[List[str]]
        Explicit list of deduplication key columns. Defaults to ['event_id', 'event_timestamp']
        for watermarked streams, or ['event_id'] for micro-batches and static DataFrames.

    Returns:
    --------
    DataFrame
        Deduplicated DataFrame.
    """
    if stream_df.isStreaming and watermark_delay:
        watermarked_df = stream_df.withWatermark("event_timestamp", watermark_delay)
        cols = dedup_cols or ["event_id", "event_timestamp"]
        return watermarked_df.dropDuplicates(cols)
    else:
        cols = dedup_cols or ["event_id"]
        return stream_df.dropDuplicates(cols)

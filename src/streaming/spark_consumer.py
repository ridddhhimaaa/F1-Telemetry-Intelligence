"""
F1 Telemetry Intelligence: Spark Structured Streaming Consumer
Phase 8.3: Live Kafka Ingestion, Deduplication, Aggregations & Query Management
"""

import logging
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.streaming import StreamingQuery

from src.spark.session import get_spark_session
from src.streaming.config import KafkaSettings
from src.streaming.streaming_aggregations import (
    aggregate_driver_speed_throttle,
    aggregate_lap_metrics,
    aggregate_windowed_driver_telemetry,
)
from src.streaming.streaming_transformations import (
    TELEMETRY_EVENT_SPARK_SCHEMA,
    deduplicate_telemetry_stream,
    parse_kafka_telemetry_stream,
    validate_and_filter_telemetry,
)

logger = logging.getLogger(__name__)

DEFAULT_CHECKPOINT_ROOT = Path("data/streaming_checkpoints/phase_8_4")


class SparkTelemetryConsumer:
    """
    Manages Spark Structured Streaming consumption from the Kafka 'f1-telemetry' topic.
    
    Coordinates streaming pipeline execution:
    Raw Kafka -> Parsed JSON -> Business Validation -> Watermarking -> Deduplication -> Sinks
    """

    def __init__(
        self,
        settings: Optional[KafkaSettings] = None,
        starting_offsets: str = "earliest",
        consumer_group: str = "f1-telemetry-spark-phase-8-4",
        watermark_delay: str = "10 seconds",
        checkpoint_dir: Optional[Path] = None,
        max_offsets_per_trigger: Optional[int] = None,
    ) -> None:
        """
        Initialize consumer configuration.

        Parameters:
        -----------
        settings : Optional[KafkaSettings]
            Streaming configuration settings.
        starting_offsets : str
            'earliest' (historical replay processing) or 'latest' (real-time tail).
        consumer_group : str
            Unique Spark consumer group identifier.
        watermark_delay : str
            Event-time watermark duration (e.g. '10 seconds').
        checkpoint_dir : Optional[Path]
            Root directory for query checkpoint logs.
        max_offsets_per_trigger : Optional[int]
            Default maximum records per micro-batch trigger.
        """
        self.settings = settings or KafkaSettings()
        self.starting_offsets = starting_offsets
        self.consumer_group = consumer_group
        self.watermark_delay = watermark_delay
        self.checkpoint_dir = Path(checkpoint_dir or DEFAULT_CHECKPOINT_ROOT)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.max_offsets_per_trigger = max_offsets_per_trigger

        self.active_queries: Dict[str, StreamingQuery] = {}
        self._spark_instance: Optional[SparkSession] = None

    @property
    def spark(self) -> SparkSession:
        """Active SparkSession instance."""
        if self._spark_instance is None or self._spark_instance.sparkContext._jsc is None:
            self._spark_instance = self.get_spark_session()
        return self._spark_instance

    @property
    def checkpoint_base(self) -> Path:
        """Base directory for checkpoints."""
        return self.checkpoint_dir

    def get_spark_session(
        self,
        app_name: str = "F1_Spark_Structured_Streaming_Phase83",
    ) -> SparkSession:
        """Create or retrieve the conservative local SparkSession."""
        extra_configs = {
            "spark.sql.streaming.forceDeleteTempCheckpointLocation": "true",
            "spark.sql.caseSensitive": "true",
            "spark.sql.streaming.minBatchesToRetain": "5",
        }
        return get_spark_session(
            app_name=app_name,
            local_cores=2,
            driver_memory="1536m",
            executor_memory="1536m",
            extra_configs=extra_configs,
        )

    def read_kafka_stream(
        self,
        spark: Optional[SparkSession] = None,
        max_offsets_per_trigger: Optional[int] = None,
        topic: Optional[str] = None,
    ) -> DataFrame:
        """
        Construct the unbounded raw Kafka streaming DataFrame.

        Parameters:
        -----------
        spark : Optional[SparkSession]
            Active Spark session (defaults to self.spark).
        max_offsets_per_trigger : Optional[int]
            Optional rate limit (messages per partition per micro-batch).
        topic : Optional[str]
            Target Kafka topic (defaults to self.settings.topic_name).

        Returns:
        --------
        DataFrame
            Raw streaming DataFrame (key, value, topic, partition, offset, timestamp).
        """
        active_spark = spark or self.spark
        target_topic = topic or self.settings.topic_name
        rate_limit = max_offsets_per_trigger if max_offsets_per_trigger is not None else self.max_offsets_per_trigger

        reader = (
            active_spark.readStream
            .format("kafka")
            .option("kafka.bootstrap.servers", self.settings.bootstrap_servers)
            .option("subscribe", target_topic)
            .option("startingOffsets", self.starting_offsets)
            .option("kafka.group.id", self.consumer_group)
            .option("failOnDataLoss", "false")
        )

        if rate_limit is not None and rate_limit > 0:
            reader = reader.option("maxOffsetsPerTrigger", str(rate_limit))

        raw_stream = reader.load()
        logger.info(
            "Created Kafka readStream (topic=%s, servers=%s, startingOffsets=%s)",
            target_topic,
            self.settings.bootstrap_servers,
            self.starting_offsets,
        )
        return raw_stream

    def build_processed_stream(
        self,
        raw_stream_df: DataFrame,
        deduplicate: bool = True,
    ) -> DataFrame:
        """
        Transform raw Kafka stream into validated, deduplicated telemetry events.

        Parameters:
        -----------
        raw_stream_df : DataFrame
            Raw streaming DataFrame.
        deduplicate : bool
            If True, applies event-time watermark and event_id deduplication.

        Returns:
        --------
        DataFrame
            Processed streaming DataFrame.
        """
        parsed_df = parse_kafka_telemetry_stream(raw_stream_df)
        validated_df = validate_and_filter_telemetry(parsed_df, filter_invalid=True)

        if deduplicate:
            return deduplicate_telemetry_stream(validated_df, watermark_delay=self.watermark_delay)
        return validated_df

    def start_console_stream(
        self,
        stream_df: Optional[DataFrame] = None,
        topic: Optional[str] = None,
        query_name: str = "f1_telemetry_console",
        output_mode: str = "append",
        trigger_interval: str = "2 seconds",
        num_rows: int = 20,
    ) -> StreamingQuery:
        """
        Start an observable console sink stream.

        Parameters:
        -----------
        stream_df : Optional[DataFrame]
            Streaming DataFrame to output (if None, builds from Kafka source).
        topic : Optional[str]
            Kafka topic to stream from if stream_df is None.
        query_name : str
            Unique query identifier.
        output_mode : str
            'append', 'complete', or 'update'.
        trigger_interval : str
            Trigger interval string (e.g. '2 seconds').
        num_rows : int
            Rows printed per batch.

        Returns:
        --------
        StreamingQuery
            Active StreamingQuery handle.
        """
        if stream_df is None:
            raw_df = self.read_kafka_stream(topic=topic)
            stream_df = self.build_processed_stream(raw_df)

        query_checkpoint = str(self.checkpoint_dir / query_name)
        query = (
            stream_df.writeStream
            .queryName(query_name)
            .format("console")
            .outputMode(output_mode)
            .option("checkpointLocation", query_checkpoint)
            .option("truncate", "false")
            .option("numRows", str(num_rows))
            .trigger(processingTime=trigger_interval)
            .start()
        )
        self.active_queries[query_name] = query
        logger.info("Started console streaming query '%s' (outputMode=%s)", query_name, output_mode)
        return query

    def start_memory_stream(
        self,
        stream_df: Optional[DataFrame] = None,
        topic: Optional[str] = None,
        query_name: str = "f1_telemetry_memory",
        output_mode: str = "append",
        trigger_interval: str = "1 second",
        checkpoint_location: Optional[str] = None,
    ) -> StreamingQuery:
        """
        Start an in-memory streaming sink for unit and integration test verification.

        Parameters:
        -----------
        stream_df : Optional[DataFrame]
            Streaming DataFrame to collect (if None, builds from Kafka source).
        topic : Optional[str]
            Kafka topic to stream from if stream_df is None.
        query_name : str
            In-memory table name for SQL querying.
        output_mode : str
            'append', 'complete', or 'update'.
        trigger_interval : str
            Trigger interval.
        checkpoint_location : Optional[str]
            Optional checkpoint directory. Defaults to None (letting Spark manage temp checkpoint).

        Returns:
        --------
        StreamingQuery
            Active StreamingQuery handle.
        """
        if stream_df is None:
            raw_df = self.read_kafka_stream(topic=topic)
            stream_df = self.build_processed_stream(raw_df)

        writer = (
            stream_df.writeStream
            .queryName(query_name)
            .format("memory")
            .outputMode(output_mode)
            .trigger(processingTime=trigger_interval)
        )
        if checkpoint_location:
            writer = writer.option("checkpointLocation", checkpoint_location)

        query = writer.start()
        self.active_queries[query_name] = query
        logger.info("Started in-memory streaming query '%s' (outputMode=%s)", query_name, output_mode)
        return query

    def start_persistent_stream(
        self,
        topic: Optional[str] = None,
        query_name: str = "f1_telemetry_persistent",
        trigger_interval: str = "2 seconds",
        checkpoint_dir: Optional[Path] = None,
        fail_if_checkpoint_missing: bool = False,
        max_retries: int = 3,
    ) -> StreamingQuery:
        """
        Start an idempotent persistent streaming sink writing to PostgreSQL via foreachBatch.

        Parameters:
        -----------
        topic : Optional[str]
            Target Kafka topic.
        query_name : str
            Unique query identifier and checkpoint sub-directory name.
        trigger_interval : str
            Trigger interval (e.g. '2 seconds').
        checkpoint_dir : Optional[Path]
            Root checkpoint directory.
        fail_if_checkpoint_missing : bool
            If True (recovery mode), verifies existing checkpoint exists before resuming.
        max_retries : int
            Number of retries for transient database errors.

        Returns:
        --------
        StreamingQuery
            Active StreamingQuery handle.
        """
        from src.streaming.persistence import PostgresStreamingSink
        sink = PostgresStreamingSink(spark_session=self.spark, max_retries=max_retries)

        root_checkpoint = Path(checkpoint_dir or self.checkpoint_dir)
        target_checkpoint_dir = root_checkpoint / query_name

        if fail_if_checkpoint_missing:
            offsets_dir = target_checkpoint_dir / "offsets"
            if not offsets_dir.exists() or not any(offsets_dir.iterdir()):
                raise FileNotFoundError(
                    f"Recovery failed: No valid checkpoint found at '{target_checkpoint_dir}'. "
                    "Cannot resume a non-existent streaming checkpoint in recovery mode."
                )

        raw_df = self.read_kafka_stream(topic=topic)
        parsed_df = parse_kafka_telemetry_stream(raw_df)

        def batch_handler(batch_df: DataFrame, batch_id: int):
            sink.process_micro_batch(batch_df=batch_df, batch_id=batch_id, query_name=query_name)

        query = (
            parsed_df.writeStream
            .queryName(query_name)
            .foreachBatch(batch_handler)
            .option("checkpointLocation", str(target_checkpoint_dir))
            .trigger(processingTime=trigger_interval)
            .start()
        )
        self.active_queries[query_name] = query
        logger.info(
            "Started persistent streaming query '%s' -> PostgreSQL (checkpoint: %s)",
            query_name, target_checkpoint_dir
        )
        return query

    def stop_query(self, query_name: str) -> None:
        """Stop a specific active streaming query."""
        if query_name in self.active_queries:
            q = self.active_queries[query_name]
            if q.isActive:
                q.stop()
                logger.info("Stopped streaming query '%s'.", query_name)
            del self.active_queries[query_name]

    def stop_all_queries(self) -> None:
        """Stop all currently tracked streaming queries."""
        for name in list(self.active_queries.keys()):
            self.stop_query(name)

    def stop_spark_session(self) -> None:
        """Gracefully stop the underlying Spark session."""
        self.stop_all_queries()
        if self._spark_instance is not None:
            from src.spark.session import stop_spark_session as _stop_spark
            _stop_spark()
            self._spark_instance = None

    def get_query_metrics(self, query_name: str) -> Dict[str, Any]:
        """Retrieve recent progress and status metrics for an active query."""
        if query_name not in self.active_queries:
            return {"active": False, "error": f"Query '{query_name}' not found."}

        q = self.active_queries[query_name]
        last_progress = q.lastProgress or {}
        return {
            "query_name": query_name,
            "is_active": q.isActive,
            "status": q.status,
            "batch_id": last_progress.get("batchId"),
            "num_input_rows": last_progress.get("numInputRows", 0),
            "input_rows_per_second": last_progress.get("inputRowsPerSecond", 0.0),
            "processed_rows_per_second": last_progress.get("processedRowsPerSecond", 0.0),
        }

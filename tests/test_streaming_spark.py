"""
Unit and Integration Tests for Spark Structured Streaming Consumer
Phase 8.3: Spark Telemetry Stream Ingestion, Transformation, Deduplication, and Aggregation
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPARK_PYTHON = Path(r"C:\Spark\spark-env\Scripts\python.exe")


class TestSparkStreamingNative(unittest.TestCase):
    """
    In-process Spark Structured Streaming tests running under dedicated Python 3.13.5 Spark environment.
    """

    @classmethod
    def setUpClass(cls):
        if Path(sys.executable).resolve() != SPARK_PYTHON.resolve():
            raise unittest.SkipTest("Not running inside dedicated Spark Python environment; handled via delegation.")

        from src.spark.session import get_spark_session, stop_spark_session
        stop_spark_session()
        cls.spark = get_spark_session(
            app_name="F1_Phase_8_3_Streaming_Test",
            local_cores=2,
            driver_memory="1536m",
            executor_memory="1536m",
            force_new=True,
        )

    @classmethod
    def tearDownClass(cls):
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            from src.spark.session import stop_spark_session
            stop_spark_session()

    def test_01_schema_structure(self):
        """Verify TELEMETRY_EVENT_SPARK_SCHEMA contains required canonical fields and data types."""
        from pyspark.sql.types import (
            DoubleType,
            FloatType,
            IntegerType,
            StringType,
            StructType,
        )
        from src.streaming.streaming_transformations import TELEMETRY_EVENT_SPARK_SCHEMA

        self.assertIsInstance(TELEMETRY_EVENT_SPARK_SCHEMA, StructType)
        field_names = [f.name for f in TELEMETRY_EVENT_SPARK_SCHEMA.fields]
        required_fields = [
            "event_id", "race_id", "driver_id", "lap_number", "time_seconds",
            "distance_m", "timestamp", "speed_kmh", "throttle_pct", "rpm",
            "gear", "is_braking", "drs", "lap_classification", "x_m", "y_m",
            "accel_longitudinal_mps2", "g_longitudinal", "g_lateral", "g_combined",
        ]
        for field in required_fields:
            self.assertIn(field, field_names, f"Missing required field: {field}")

        # Check key types
        schema_dict = {f.name: f.dataType for f in TELEMETRY_EVENT_SPARK_SCHEMA.fields}
        self.assertIsInstance(schema_dict["event_id"], StringType)
        self.assertIsInstance(schema_dict["driver_id"], StringType)
        self.assertIsInstance(schema_dict["lap_number"], IntegerType)
        self.assertIsInstance(schema_dict["speed_kmh"], DoubleType)
        self.assertIsInstance(schema_dict["throttle_pct"], DoubleType)
        self.assertIsInstance(schema_dict["rpm"], IntegerType)
        self.assertIsInstance(schema_dict["gear"], IntegerType)
        self.assertIsInstance(schema_dict["is_braking"], IntegerType)

    def test_02_parse_kafka_stream_synthetic(self):
        """Verify parsing binary Kafka key/value pairs into typed columns."""
        from src.streaming.streaming_transformations import parse_kafka_telemetry_stream

        raw_payload = {
            "event_id": "a1b2c3d4e5f67890",
            "race_id": "2024_abu_dhabi",
            "driver_id": "HAM",
            "lap_number": 1,
            "time_seconds": 12.345,
            "distance_m": 450.2,
            "timestamp": "2024-12-08T13:02:15.123456Z",
            "speed_kmh": 285.5,
            "throttle_pct": 100.0,
            "rpm": 11200,
            "gear": 7,
            "is_braking": 0,
            "drs": 1,
            "lap_classification": "valid",
            "x_m": 120.5,
            "y_m": -45.2,
            "accel_longitudinal_mps2": 1.25,
            "g_longitudinal": 0.12,
            "g_lateral": -0.85,
            "g_combined": 0.86,
        }
        json_bytes = json.dumps(raw_payload).encode("utf-8")
        key_bytes = b"HAM"

        raw_df = self.spark.createDataFrame(
            [(key_bytes, json_bytes, "f1-telemetry", 0, 100, 1733662935123)],
            ["key", "value", "topic", "partition", "offset", "timestamp"],
        )

        parsed_df = parse_kafka_telemetry_stream(raw_df)
        rows = parsed_df.collect()
        self.assertEqual(len(rows), 1)
        row = rows[0]

        self.assertEqual(row.event_id, "a1b2c3d4e5f67890")
        self.assertEqual(row.driver_id, "HAM")
        self.assertEqual(row.kafka_key, "HAM")
        self.assertEqual(row.lap_number, 1)
        self.assertAlmostEqual(row.speed_kmh, 285.5, places=2)
        self.assertAlmostEqual(row.throttle_pct, 100.0, places=2)
        self.assertEqual(row.rpm, 11200)
        self.assertEqual(row.gear, 7)
        self.assertEqual(row.is_braking, 0)
        self.assertIsNotNone(row.event_timestamp)

    def test_03_validate_and_filter_telemetry(self):
        """Verify field validation and boundary filtering (speed, throttle, rpm, gear, braking)."""
        from src.streaming.streaming_transformations import (
            parse_kafka_telemetry_stream,
            validate_and_filter_telemetry,
        )

        records = [
            # 1. Valid record
            {"event_id": "rec_valid", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:01Z",
             "speed_kmh": 250.0, "throttle_pct": 80.0, "rpm": 10500, "gear": 6, "is_braking": 0},
            # 2. Invalid speed (< 0)
            {"event_id": "rec_neg_speed", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:02Z",
             "speed_kmh": -5.0, "throttle_pct": 50.0, "rpm": 10000, "gear": 5, "is_braking": 0},
            # 3. Invalid speed (> 400)
            {"event_id": "rec_high_speed", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:03Z",
             "speed_kmh": 450.0, "throttle_pct": 50.0, "rpm": 10000, "gear": 5, "is_braking": 0},
            # 4. Invalid throttle (> 100)
            {"event_id": "rec_high_throttle", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:04Z",
             "speed_kmh": 200.0, "throttle_pct": 120.0, "rpm": 10000, "gear": 5, "is_braking": 0},
            # 5. Invalid rpm (> 16000)
            {"event_id": "rec_high_rpm", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:05Z",
             "speed_kmh": 200.0, "throttle_pct": 50.0, "rpm": 22000, "gear": 5, "is_braking": 0},
            # 6. Invalid gear (> 8)
            {"event_id": "rec_high_gear", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:06Z",
             "speed_kmh": 200.0, "throttle_pct": 50.0, "rpm": 10000, "gear": 9, "is_braking": 0},
            # 7. Invalid braking (> 1)
            {"event_id": "rec_invalid_brake", "driver_id": "HAM", "lap_number": 1, "timestamp": "2024-12-08T13:00:07Z",
             "speed_kmh": 200.0, "throttle_pct": 0.0, "rpm": 10000, "gear": 5, "is_braking": 2},
        ]

        df_data = [(b"HAM", json.dumps(r).encode("utf-8"), "f1-telemetry", 0, i, 1733662935000 + i) for i, r in enumerate(records)]
        raw_df = self.spark.createDataFrame(df_data, ["key", "value", "topic", "partition", "offset", "timestamp"])

        parsed_df = parse_kafka_telemetry_stream(raw_df)
        validated_df = validate_and_filter_telemetry(parsed_df, filter_invalid=True)

        retained_rows = validated_df.collect()
        self.assertEqual(len(retained_rows), 1)
        self.assertEqual(retained_rows[0].event_id, "rec_valid")

    def test_04_deduplicate_telemetry_stream(self):
        """Verify deduplication removes records with duplicate (event_id, event_timestamp)."""
        from src.streaming.streaming_transformations import (
            deduplicate_telemetry_stream,
            parse_kafka_telemetry_stream,
        )

        rec = {
            "event_id": "dup_event_001",
            "driver_id": "VER",
            "lap_number": 5,
            "timestamp": "2024-12-08T13:10:00Z",
            "speed_kmh": 310.0,
            "throttle_pct": 100.0,
            "rpm": 11800,
            "gear": 8,
            "is_braking": 0,
        }
        json_bytes = json.dumps(rec).encode("utf-8")
        df_data = [
            (b"VER", json_bytes, "f1-telemetry", 0, 10, 1733662935000),
            (b"VER", json_bytes, "f1-telemetry", 0, 11, 1733662935000),  # Duplicate
        ]
        raw_df = self.spark.createDataFrame(df_data, ["key", "value", "topic", "partition", "offset", "timestamp"])
        parsed_df = parse_kafka_telemetry_stream(raw_df)

        deduped_df = deduplicate_telemetry_stream(parsed_df)
        results = deduped_df.collect()
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].event_id, "dup_event_001")

    def test_05_driver_speed_throttle_aggregation(self):
        """Verify aggregate_driver_speed_throttle computes correct summary statistics per driver."""
        from src.streaming.streaming_aggregations import aggregate_driver_speed_throttle
        from src.streaming.streaming_transformations import parse_kafka_telemetry_stream

        records = [
            {"event_id": "e1", "driver_id": "HAM", "timestamp": "2024-12-08T13:00:01Z", "speed_kmh": 200.0, "throttle_pct": 80.0, "is_braking": 0},
            {"event_id": "e2", "driver_id": "HAM", "timestamp": "2024-12-08T13:00:02Z", "speed_kmh": 300.0, "throttle_pct": 100.0, "is_braking": 0},
            {"event_id": "e3", "driver_id": "HAM", "timestamp": "2024-12-08T13:00:03Z", "speed_kmh": 100.0, "throttle_pct": 0.0, "is_braking": 1},
            {"event_id": "e4", "driver_id": "VER", "timestamp": "2024-12-08T13:00:01Z", "speed_kmh": 250.0, "throttle_pct": 90.0, "is_braking": 0},
            {"event_id": "e5", "driver_id": "VER", "timestamp": "2024-12-08T13:00:02Z", "speed_kmh": 270.0, "throttle_pct": 95.0, "is_braking": 0},
        ]
        df_data = [(r["driver_id"].encode(), json.dumps(r).encode(), "f1-telemetry", 0, i, 1000 + i) for i, r in enumerate(records)]
        raw_df = self.spark.createDataFrame(df_data, ["key", "value", "topic", "partition", "offset", "timestamp"])
        parsed_df = parse_kafka_telemetry_stream(raw_df)

        agg_df = aggregate_driver_speed_throttle(parsed_df)
        rows = {r.driver_id: r for r in agg_df.collect()}

        self.assertIn("HAM", rows)
        self.assertIn("VER", rows)

        ham = rows["HAM"]
        self.assertEqual(ham.sample_count, 3)
        self.assertAlmostEqual(ham.avg_speed_kmh, 200.0, places=2)
        self.assertAlmostEqual(ham.max_speed_kmh, 300.0, places=2)
        self.assertAlmostEqual(ham.avg_throttle_pct, 60.0, places=2)
        self.assertEqual(ham.brake_sample_count, 1)

        ver = rows["VER"]
        self.assertEqual(ver.sample_count, 2)
        self.assertAlmostEqual(ver.avg_speed_kmh, 260.0, places=2)
        self.assertAlmostEqual(ver.max_speed_kmh, 270.0, places=2)
        self.assertEqual(ver.brake_sample_count, 0)

    def test_06_lap_metrics_aggregation(self):
        """Verify aggregate_lap_metrics groups by driver_id and lap_number."""
        from src.streaming.streaming_aggregations import aggregate_lap_metrics
        from src.streaming.streaming_transformations import parse_kafka_telemetry_stream

        records = [
            {"event_id": "l1_1", "driver_id": "LEC", "lap_number": 1, "timestamp": "2024-12-08T13:00:01Z", "speed_kmh": 220.0, "throttle_pct": 90.0, "distance_m": 100.0, "is_braking": 0},
            {"event_id": "l1_2", "driver_id": "LEC", "lap_number": 1, "timestamp": "2024-12-08T13:00:02Z", "speed_kmh": 240.0, "throttle_pct": 100.0, "distance_m": 250.0, "is_braking": 0},
            {"event_id": "l2_1", "driver_id": "LEC", "lap_number": 2, "timestamp": "2024-12-08T13:02:01Z", "speed_kmh": 260.0, "throttle_pct": 100.0, "distance_m": 80.0, "is_braking": 0},
        ]
        df_data = [(r["driver_id"].encode(), json.dumps(r).encode(), "f1-telemetry", 0, i, 1000 + i) for i, r in enumerate(records)]
        raw_df = self.spark.createDataFrame(df_data, ["key", "value", "topic", "partition", "offset", "timestamp"])
        parsed_df = parse_kafka_telemetry_stream(raw_df)

        lap_agg = aggregate_lap_metrics(parsed_df)
        rows = lap_agg.collect()
        self.assertEqual(len(rows), 2)
        lap_map = {(r.driver_id, r.lap_number): r for r in rows}

        self.assertIn(("LEC", 1), lap_map)
        self.assertEqual(lap_map[("LEC", 1)].sample_count, 2)
        self.assertAlmostEqual(lap_map[("LEC", 1)].max_distance_m, 250.0, places=1)

        self.assertIn(("LEC", 2), lap_map)
        self.assertEqual(lap_map[("LEC", 2)].sample_count, 1)

    def test_07_windowed_driver_aggregation(self):
        """Verify aggregate_windowed_driver_telemetry creates window struct."""
        from src.streaming.streaming_aggregations import aggregate_windowed_driver_telemetry
        from src.streaming.streaming_transformations import parse_kafka_telemetry_stream

        records = [
            {"event_id": "w1", "driver_id": "NOR", "timestamp": "2024-12-08T13:00:05Z", "speed_kmh": 210.0, "throttle_pct": 85.0, "is_braking": 0},
            {"event_id": "w2", "driver_id": "NOR", "timestamp": "2024-12-08T13:00:15Z", "speed_kmh": 230.0, "throttle_pct": 95.0, "is_braking": 0},
        ]
        df_data = [(r["driver_id"].encode(), json.dumps(r).encode(), "f1-telemetry", 0, i, 1000 + i) for i, r in enumerate(records)]
        raw_df = self.spark.createDataFrame(df_data, ["key", "value", "topic", "partition", "offset", "timestamp"])
        parsed_df = parse_kafka_telemetry_stream(raw_df)

        win_agg = aggregate_windowed_driver_telemetry(parsed_df, window_duration="30 seconds", slide_duration="10 seconds")
        fields = [f.name for f in win_agg.schema.fields]
        self.assertIn("window", fields)
        self.assertIn("driver_id", fields)
        self.assertIn("sample_count", fields)
        self.assertIn("avg_speed_kmh", fields)

    def test_08_consumer_initialization(self):
        """Verify SparkTelemetryConsumer initializes cleanly with configuration defaults."""
        from src.streaming.config import KafkaSettings
        from src.streaming.spark_consumer import SparkTelemetryConsumer

        settings = KafkaSettings()
        consumer = SparkTelemetryConsumer(settings=settings, watermark_delay="15 seconds")
        self.assertEqual(consumer.watermark_delay, "15 seconds")
        self.assertEqual(consumer.starting_offsets, "earliest")
        self.assertIsNotNone(consumer.spark)
        self.assertTrue(consumer.checkpoint_base.exists())
        consumer.stop_all_queries()

    def test_09_live_kafka_streaming_microbatch(self):
        """Integration test: Stream real records from live Kafka f1-telemetry topic into memory table."""
        from src.streaming.config import KafkaSettings
        from src.streaming.connection import is_kafka_available
        from src.streaming.spark_consumer import SparkTelemetryConsumer

        settings = KafkaSettings()
        if not is_kafka_available(settings):
            raise unittest.SkipTest("Kafka broker offline on localhost:9092; skipping live streaming integration test.")

        consumer = SparkTelemetryConsumer(
            settings=settings,
            watermark_delay="10 seconds",
            starting_offsets="earliest",
            max_offsets_per_trigger=200,
        )

        query_name = "f1_test_memory_query"
        try:
            query = consumer.start_memory_stream(
                topic=settings.topic_name,
                query_name=query_name,
                trigger_interval="1 second",
            )
            self.assertTrue(query.isActive)

            # Wait for at least one micro-batch to process
            max_wait_sec = 15
            start_time = time.time()
            rows = []
            while time.time() - start_time < max_wait_sec:
                try:
                    df = consumer.spark.sql(f"SELECT COUNT(*) as cnt FROM {query_name}")
                    cnt = df.collect()[0]["cnt"]
                    if cnt > 0:
                        rows = consumer.spark.sql(f"SELECT * FROM {query_name} LIMIT 5").collect()
                        break
                except Exception:
                    pass
                time.sleep(1.5)

            self.assertGreater(len(rows), 0, "No rows were ingested from live Kafka topic into memory sink.")
            sample = rows[0]
            self.assertIsNotNone(sample.driver_id)
            self.assertIsNotNone(sample.speed_kmh)
            self.assertIsNotNone(sample.event_id)
        finally:
            consumer.stop_all_queries()


class TestSparkStreamingRunnerDelegation(unittest.TestCase):
    """
    Delegates streaming tests to the dedicated Python 3.13.5 Spark environment when running from .venv.
    """

    def test_streaming_spark_suite_via_dedicated_runtime(self):
        """Execute TestSparkStreamingNative under C:\\Spark\\spark-env\\Scripts\\python.exe."""
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            return  # Already native

        self.assertTrue(SPARK_PYTHON.exists(), f"Dedicated Spark Python missing at {SPARK_PYTHON}")
        cmd = [
            str(SPARK_PYTHON),
            "-m",
            "unittest",
            "tests.test_streaming_spark.TestSparkStreamingNative",
            "-v",
        ]
        env = os.environ.copy()
        env["PYSPARK_PYTHON"] = str(SPARK_PYTHON)
        env["PYSPARK_DRIVER_PYTHON"] = str(SPARK_PYTHON)
        env["PYTHONPATH"] = str(PROJECT_ROOT)

        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if result.returncode != 0:
            print("STDOUT:\n", result.stdout)
            print("STDERR:\n", result.stderr)

        self.assertEqual(result.returncode, 0, f"Spark streaming tests failed with code {result.returncode}")
        self.assertIn("OK", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()

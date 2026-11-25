"""
Unit and Integration Tests for Streaming Reliability, Fault Recovery & Persistent Storage
Phase 8.4: Relational Persistence, Idempotency, Checkpoint Recovery, and Failure Scenarios
"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPARK_PYTHON = Path(r"C:\Spark\spark-env\Scripts\python.exe")


class TestStreamingReliabilityNative(unittest.TestCase):
    """
    In-process Spark Structured Streaming reliability and persistence tests
    running under dedicated Python 3.13.5 Spark environment.
    """

    @classmethod
    def setUpClass(cls):
        if Path(sys.executable).resolve() != SPARK_PYTHON.resolve():
            raise unittest.SkipTest("Not running inside dedicated Spark Python environment; handled via delegation.")

        from src.spark.session import get_spark_session, stop_spark_session
        stop_spark_session()
        cls.spark = get_spark_session(
            app_name="F1_Phase_8_4_Reliability_Test",
            local_cores=2,
            driver_memory="1536m",
            executor_memory="1536m",
            force_new=True,
        )

        from src.streaming.persistence import PostgresStreamingSink
        cls.sink = PostgresStreamingSink(spark_session=cls.spark, schema="streaming")

    @classmethod
    def tearDownClass(cls):
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            from src.spark.session import stop_spark_session
            stop_spark_session()

    def setUp(self):
        """Clean up test staging/scratch records in PostgreSQL before each test."""
        from src.streaming.persistence import PostgresStreamingSink
        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()
        stmt.execute("DELETE FROM streaming.telemetry_events WHERE event_id LIKE 'test_%' OR event_id LIKE 'rel_%';")
        stmt.execute("DELETE FROM streaming.driver_telemetry_metrics WHERE race_id = 'test_race';")
        stmt.execute("DELETE FROM streaming.lap_telemetry_metrics WHERE race_id = 'test_race';")
        stmt.execute("DELETE FROM streaming.streaming_batch_audit WHERE query_name LIKE 'test_%';")
        stmt.close()
        conn.close()

    def _create_mock_batch_df(self, records):
        """Helper to create a Spark DataFrame matching parsed telemetry schema."""
        from src.streaming.streaming_transformations import TELEMETRY_EVENT_SPARK_SCHEMA
        from pyspark.sql.types import (
            DoubleType,
            IntegerType,
            LongType,
            StringType,
            StructField,
            StructType,
            TimestampType,
        )

        schema = StructType([
            StructField("kafka_key", StringType(), True),
            StructField("kafka_topic", StringType(), True),
            StructField("kafka_partition", IntegerType(), True),
            StructField("kafka_offset", LongType(), True),
            StructField("kafka_timestamp", TimestampType(), True),
            StructField("kafka_timestamp_type", IntegerType(), True),
            StructField("event_id", StringType(), False),
            StructField("race_id", StringType(), False),
            StructField("driver_id", StringType(), False),
            StructField("lap_number", IntegerType(), False),
            StructField("time_seconds", DoubleType(), True),
            StructField("distance_m", DoubleType(), True),
            StructField("timestamp", StringType(), True),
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
            StructField("event_timestamp", TimestampType(), True),
            StructField("is_valid_telemetry", StringType(), True),
            StructField("validation_error", StringType(), True),
        ])

        rows = []
        for r in records:
            ts_str = r.get("timestamp", "2024-12-08T13:00:00Z")
            ts_val = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
            row = (
                r.get("driver_id", "HAM"),
                "f1-telemetry",
                0,
                r.get("offset", 100),
                ts_val,
                0,
                r["event_id"],
                r.get("race_id", "test_race"),
                r.get("driver_id", "HAM"),
                r.get("lap_number", 1),
                r.get("time_seconds", 10.0),
                r.get("distance_m", 150.0),
                ts_str,
                float(r.get("speed_kmh", 250.0)),
                float(r.get("throttle_pct", 100.0)),
                r.get("rpm", 11000),
                r.get("gear", 7),
                r.get("is_braking", 0),
                r.get("drs", 1),
                r.get("lap_classification", "valid"),
                10.0, 20.0, 1.5, 0.1, 0.2, 0.22,
                ts_val,
                "true",
                None,
            )
            rows.append(row)

        return self.spark.createDataFrame(rows, schema=schema)

    def test_01_normal_micro_batch_persistence(self):
        """Scenario 1: Normal micro-batch processing writes to telemetry_events and updates audit."""
        records = [
            {"event_id": "test_norm_001", "driver_id": "HAM", "speed_kmh": 280.0, "throttle_pct": 100.0},
            {"event_id": "test_norm_002", "driver_id": "HAM", "speed_kmh": 285.0, "throttle_pct": 100.0},
            {"event_id": "test_norm_003", "driver_id": "VER", "speed_kmh": 290.0, "throttle_pct": 98.0},
        ]
        batch_df = self._create_mock_batch_df(records)

        result = self.sink.process_micro_batch(
            batch_df=batch_df,
            batch_id=1,
            query_name="test_normal_batch",
        )

        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.records_received, 3)
        self.assertEqual(result.records_inserted, 3)
        self.assertEqual(result.records_duplicate, 0)
        self.assertEqual(result.records_rejected, 0)

        # Verify database contents
        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()
        rs = stmt.executeQuery("SELECT COUNT(*) FROM streaming.telemetry_events WHERE event_id LIKE 'test_norm_%';")
        rs.next()
        self.assertEqual(rs.getInt(1), 3)

        # Verify audit record
        rs = stmt.executeQuery("SELECT processing_status, records_inserted FROM streaming.streaming_batch_audit WHERE query_name = 'test_normal_batch' AND batch_id = 1;")
        rs.next()
        self.assertEqual(rs.getString("processing_status"), "SUCCESS")
        self.assertEqual(rs.getLong("records_inserted"), 3)
        rs.close()
        stmt.close()
        conn.close()

    def test_02_duplicate_event_id_with_different_timestamps(self):
        """
        Deduplication Audit Test:
        Prove that two records with the same event_id but different timestamps
        cannot both enter persistent output (event_id is the primary unique identity).
        """
        records = [
            {"event_id": "test_dedup_unique_key", "driver_id": "LEC", "timestamp": "2024-12-08T13:00:00Z", "speed_kmh": 250.0},
            {"event_id": "test_dedup_unique_key", "driver_id": "LEC", "timestamp": "2024-12-08T13:00:15Z", "speed_kmh": 310.0},  # Different timestamp
        ]
        batch_df = self._create_mock_batch_df(records)

        result = self.sink.process_micro_batch(
            batch_df=batch_df,
            batch_id=2,
            query_name="test_dedup_query",
        )

        self.assertEqual(result.status, "SUCCESS")
        self.assertEqual(result.records_received, 2)
        self.assertEqual(result.records_inserted, 1)  # Only 1 entered
        self.assertEqual(result.records_duplicate, 1)

        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()
        rs = stmt.executeQuery("SELECT COUNT(*) FROM streaming.telemetry_events WHERE event_id = 'test_dedup_unique_key';")
        rs.next()
        self.assertEqual(rs.getInt(1), 1)  # Strictly exactly 1 row
        rs.close()
        stmt.close()
        conn.close()

    def test_03_reprocessing_same_micro_batch_idempotency(self):
        """Scenario 7: Reprocessing the exact same micro-batch does not create duplicate rows."""
        records = [
            {"event_id": "test_idempotent_01", "driver_id": "NOR", "speed_kmh": 260.0},
            {"event_id": "test_idempotent_02", "driver_id": "NOR", "speed_kmh": 270.0},
        ]
        batch_df = self._create_mock_batch_df(records)

        # First execution
        res1 = self.sink.process_micro_batch(batch_df, batch_id=3, query_name="test_reprocess_query")
        self.assertEqual(res1.records_inserted, 2)
        self.assertEqual(res1.records_duplicate, 0)

        # Second execution (retry / reprocess same micro-batch)
        res2 = self.sink.process_micro_batch(batch_df, batch_id=3, query_name="test_reprocess_query")
        self.assertEqual(res2.status, "SUCCESS")
        self.assertEqual(res2.records_inserted, 0)  # 0 new rows inserted
        self.assertEqual(res2.records_duplicate, 2)  # All accounted as duplicates

        # Total rows in DB remains 2
        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()
        rs = stmt.executeQuery("SELECT COUNT(*) FROM streaming.telemetry_events WHERE event_id LIKE 'test_idempotent_%';")
        rs.next()
        self.assertEqual(rs.getInt(1), 2)
        rs.close()
        stmt.close()
        conn.close()

    def test_04_invalid_event_payload_accounting(self):
        """Scenario 8: Records with invalid physical telemetry are rejected and accounted."""
        records = [
            {"event_id": "test_valid_rec", "driver_id": "SAI", "speed_kmh": 250.0, "throttle_pct": 90.0},
            {"event_id": "test_invalid_speed", "driver_id": "SAI", "speed_kmh": 480.0, "throttle_pct": 90.0},  # Speed > 400
            {"event_id": "test_invalid_throttle", "driver_id": "SAI", "speed_kmh": 200.0, "throttle_pct": 150.0},  # Throttle > 100
        ]
        batch_df = self._create_mock_batch_df(records)

        result = self.sink.process_micro_batch(batch_df, batch_id=4, query_name="test_validation_query")

        self.assertEqual(result.records_received, 3)
        self.assertEqual(result.records_inserted, 1)  # Only valid record inserted
        self.assertEqual(result.records_rejected, 2)  # 2 rejected

        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()
        rs = stmt.executeQuery("SELECT COUNT(*) FROM streaming.telemetry_events WHERE event_id = 'test_valid_rec';")
        rs.next()
        self.assertEqual(rs.getInt(1), 1)
        rs.close()
        stmt.close()
        conn.close()

    def test_05_driver_and_lap_aggregations_persistence(self):
        """Verify driver and lap aggregates synchronize accurately with persisted telemetry."""
        records = [
            {"event_id": "test_agg_01", "race_id": "test_race", "driver_id": "PIA", "lap_number": 1, "speed_kmh": 200.0, "throttle_pct": 80.0, "is_braking": 0, "distance_m": 100.0},
            {"event_id": "test_agg_02", "race_id": "test_race", "driver_id": "PIA", "lap_number": 1, "speed_kmh": 300.0, "throttle_pct": 100.0, "is_braking": 0, "distance_m": 250.0},
            {"event_id": "test_agg_03", "race_id": "test_race", "driver_id": "PIA", "lap_number": 1, "speed_kmh": 100.0, "throttle_pct": 0.0, "is_braking": 1, "distance_m": 350.0},
        ]
        batch_df = self._create_mock_batch_df(records)

        self.sink.process_micro_batch(batch_df, batch_id=5, query_name="test_agg_query")

        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()

        # Check driver aggregate
        rs = stmt.executeQuery("SELECT sample_count, avg_speed_kmh, max_speed_kmh, avg_throttle_pct, brake_sample_count FROM streaming.driver_telemetry_metrics WHERE race_id = 'test_race' AND driver_id = 'PIA';")
        self.assertTrue(rs.next())
        self.assertEqual(rs.getLong("sample_count"), 3)
        self.assertAlmostEqual(rs.getDouble("avg_speed_kmh"), 200.0, places=2)
        self.assertAlmostEqual(rs.getDouble("max_speed_kmh"), 300.0, places=2)
        self.assertAlmostEqual(rs.getDouble("avg_throttle_pct"), 60.0, places=2)
        self.assertEqual(rs.getLong("brake_sample_count"), 1)
        rs.close()

        # Check lap aggregate
        rs = stmt.executeQuery("SELECT sample_count, top_speed_kmh, avg_lap_speed_kmh, max_lap_distance_m FROM streaming.lap_telemetry_metrics WHERE race_id = 'test_race' AND driver_id = 'PIA' AND lap_number = 1;")
        self.assertTrue(rs.next())
        self.assertEqual(rs.getLong("sample_count"), 3)
        self.assertAlmostEqual(rs.getDouble("top_speed_kmh"), 300.0, places=2)
        self.assertAlmostEqual(rs.getDouble("avg_lap_speed_kmh"), 200.0, places=2)
        self.assertAlmostEqual(rs.getDouble("max_lap_distance_m"), 350.0, places=2)
        rs.close()

        stmt.close()
        conn.close()

    def test_06_database_write_failure_rolls_back_and_marks_audit_failed(self):
        """Scenario 4: When a batch fails during persistence, audit reflects FAILED and state rolls back."""
        records = [
            {"event_id": "test_fail_01", "driver_id": "GAS", "speed_kmh": 220.0},
        ]
        batch_df = self._create_mock_batch_df(records)

        from src.streaming.persistence import PostgresStreamingSink
        from unittest.mock import patch

        # 1. Test write failure on unreachable port
        bad_sink = PostgresStreamingSink(
            spark_session=self.spark,
            jdbc_url="jdbc:postgresql://localhost:5433/f1_telemetry",  # Wrong port
            max_retries=1,
            backoff_sec=0.1,
            ensure_schema=False,
        )

        with self.assertRaises(RuntimeError):
            bad_sink.process_micro_batch(batch_df, batch_id=998, query_name="test_unreachable_query")

        # 2. Test transactional failure on real DB: audit records FAILED and rollback occurs
        failing_sink = PostgresStreamingSink(
            spark_session=self.spark,
            max_retries=1,
            backoff_sec=0.1,
        )

        with patch.object(failing_sink, "_execute_transactional_upsert", side_effect=RuntimeError("Simulated write transaction abort")):
            with self.assertRaises(RuntimeError):
                failing_sink.process_micro_batch(batch_df, batch_id=999, query_name="test_failed_query")

        # Verify that record was NOT inserted into database
        conn = self.sink._get_jvm_connection()
        stmt = conn.createStatement()
        rs = stmt.executeQuery("SELECT COUNT(*) FROM streaming.telemetry_events WHERE event_id = 'test_fail_01';")
        rs.next()
        self.assertEqual(rs.getInt(1), 0)
        rs.close()

        # Verify that audit log recorded FAILED status with error details
        rs = stmt.executeQuery("SELECT processing_status, error_message FROM streaming.streaming_batch_audit WHERE query_name = 'test_failed_query' AND batch_id = 999;")
        self.assertTrue(rs.next())
        self.assertEqual(rs.getString("processing_status"), "FAILED")
        self.assertIn("Simulated write transaction abort", rs.getString("error_message"))
        rs.close()
        stmt.close()
        conn.close()

    def test_07_recovery_mode_fails_on_missing_checkpoint(self):
        """Scenario 10: stream-recover rejects starting when checkpoint directory does not exist."""
        from src.streaming.spark_consumer import SparkTelemetryConsumer
        consumer = SparkTelemetryConsumer()

        non_existent_query = "non_existent_query_xyz_123"
        with self.assertRaises(FileNotFoundError):
            consumer.start_persistent_stream(
                query_name=non_existent_query,
                fail_if_checkpoint_missing=True,
            )

    def test_08_live_stream_persistence_and_checkpoint_restart(self):
        """
        Scenarios 1, 2, 3: Live stream from Kafka to PostgreSQL, stop gracefully,
        and restart using the same checkpoint verifying zero duplicate records.
        """
        from src.streaming.config import KafkaSettings
        from src.streaming.connection import is_kafka_available
        from src.streaming.spark_consumer import SparkTelemetryConsumer

        settings = KafkaSettings()
        if not is_kafka_available(settings):
            raise unittest.SkipTest("Kafka broker offline; skipping live persistent test.")

        query_name = f"rel_test_persist_{int(time.time())}"
        checkpoint_dir = Path("data/streaming_checkpoints/phase_8_4")

        consumer = SparkTelemetryConsumer(
            settings=settings,
            checkpoint_dir=checkpoint_dir,
            starting_offsets="earliest",
            max_offsets_per_trigger=100,  # Small micro-batch
        )

        try:
            # 1. Start persistent query
            query = consumer.start_persistent_stream(
                topic=settings.topic_name,
                query_name=query_name,
                trigger_interval="1 second",
            )
            self.assertTrue(query.isActive)

            # Wait for at least 1 micro-batch to commit
            time.sleep(8)
            query.stop()
            self.assertFalse(query.isActive)

            # Check records in database
            conn = self.sink._get_jvm_connection()
            stmt = conn.createStatement()
            rs = stmt.executeQuery(f"SELECT COUNT(*) FROM streaming.streaming_batch_audit WHERE query_name = '{query_name}' AND processing_status = 'SUCCESS';")
            rs.next()
            successful_batches = rs.getInt(1)
            self.assertGreater(successful_batches, 0, "At least one micro-batch should have succeeded.")
            rs.close()

            # Record event count before restart
            rs = stmt.executeQuery("SELECT COUNT(*) FROM streaming.telemetry_events;")
            rs.next()
            count_before_restart = rs.getInt(1)
            rs.close()

            # 2. Restart query with the SAME checkpoint
            consumer_resumed = SparkTelemetryConsumer(
                settings=settings,
                checkpoint_dir=checkpoint_dir,
                starting_offsets="earliest",
                max_offsets_per_trigger=100,
            )
            query_resumed = consumer_resumed.start_persistent_stream(
                topic=settings.topic_name,
                query_name=query_name,
                trigger_interval="1 second",
                fail_if_checkpoint_missing=True,
            )
            self.assertTrue(query_resumed.isActive)
            time.sleep(6)
            query_resumed.stop()

            # Verify no duplicate records exist in telemetry_events
            rs = stmt.executeQuery(f"""
            SELECT event_id, COUNT(*)
            FROM streaming.telemetry_events
            GROUP BY event_id
            HAVING COUNT(*) > 1;
            """)
            self.assertFalse(rs.next(), "Duplicate event_ids discovered in streaming.telemetry_events!")
            rs.close()
            stmt.close()
            conn.close()

        finally:
            consumer.stop_all_queries()
            # Clean up test checkpoint
            shutil.rmtree(checkpoint_dir / query_name, ignore_errors=True)


class TestStreamingReliabilityRunnerDelegation(unittest.TestCase):
    """
    Delegates reliability tests to the dedicated Python 3.13.5 Spark environment when running from .venv.
    """

    def test_reliability_spark_suite_via_dedicated_runtime(self):
        """Execute TestStreamingReliabilityNative under C:\\Spark\\spark-env\\Scripts\\python.exe."""
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            return

        self.assertTrue(SPARK_PYTHON.exists(), f"Dedicated Spark Python missing at {SPARK_PYTHON}")
        cmd = [
            str(SPARK_PYTHON),
            "-m",
            "unittest",
            "tests.test_streaming_reliability.TestStreamingReliabilityNative",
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
            timeout=300,
        )
        if result.returncode != 0:
            print("STDOUT:\n", result.stdout)
            print("STDERR:\n", result.stderr)

        self.assertEqual(result.returncode, 0, f"Streaming reliability tests failed with code {result.returncode}")
        self.assertIn("OK", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()

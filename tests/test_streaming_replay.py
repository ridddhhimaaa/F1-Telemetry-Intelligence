"""
Unit and Integration Tests for HistoricalTelemetryReplay
Phase 8.2: Dataset Ingestion, Event Mapping, Replay Modes & Live Kafka Validation
"""

from datetime import datetime, timezone
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

from src.streaming.config import KafkaSettings
from src.streaming.connection import is_kafka_available
from src.streaming.producer import TelemetryProducer
from src.streaming.replay import DEFAULT_SOURCE_PATH, HistoricalTelemetryReplay, ReplayReport
from src.streaming.schemas import TelemetryEvent


class TestHistoricalTelemetryReplayMocked(unittest.TestCase):
    """Unit tests using synthetic data and mocked producer."""

    def setUp(self):
        self.mock_producer = MagicMock(spec=TelemetryProducer)
        self.mock_producer.publish_event.return_value = True
        self.mock_producer.publish_batch.side_effect = lambda batch, **kwargs: len(batch)
        self.mock_producer.flush.return_value = 0
        self.mock_producer.get_metrics.return_value = {
            "messages_attempted": 5,
            "messages_delivered": 5,
            "messages_failed": 0,
        }

        # Create a mock replay engine pointing to the verified parquet file
        self.replay = HistoricalTelemetryReplay(
            source_path=DEFAULT_SOURCE_PATH,
            producer=self.mock_producer,
        )

    def test_01_row_to_event_conversion_valid(self):
        """Verify _convert_row_to_event successfully constructs validated TelemetryEvent."""
        sample_row = pd.Series({
            "Date": pd.Timestamp("2024-12-08 13:05:00.123456", tz="UTC"),
            "Time": pd.Timedelta(seconds=15.5),
            "Driver": "VER",
            "LapNumber": 2,
            "Distance": 1250.4,
            "Speed": 285.6,
            "Throttle": 100.0,
            "Throttle_Pct": 100.0,
            "Brake": False,
            "IsBraking": False,
            "Brake_Int": 0,
            "RPM": 11200.0,
            "nGear": 6,
            "DRS": 1,
            "LapClassification": "COMPLETE_FLYING_LAP",
            "X_m": 150.2,
            "Y_m": -300.5,
            "Accel_Longitudinal_mps2": 2.1,
            "G_Longitudinal": 0.21,
            "G_Lateral": 1.5,
            "G_Combined": 1.51,
        })

        event, reason = self.replay._convert_row_to_event(sample_row, race_id="2024_abu_dhabi")
        self.assertIsNone(reason)
        self.assertIsNotNone(event)
        self.assertEqual(event.driver_id, "VER")
        self.assertEqual(event.lap_number, 2)
        self.assertEqual(event.time_seconds, 15.5)
        self.assertEqual(event.distance_m, 1250.4)
        self.assertEqual(event.speed_kmh, 285.6)
        self.assertEqual(event.gear, 6)
        self.assertEqual(event.rpm, 11200)

    def test_02_row_to_event_clamps_negative_boundary_distance(self):
        """Verify negative micro-distances (-0.05m near start line) are clamped to 0.0m."""
        sample_row = pd.Series({
            "Date": pd.Timestamp("2024-12-08 13:00:00.000000", tz="UTC"),
            "Time": pd.Timedelta(seconds=0.0),
            "Driver": "ALB",
            "LapNumber": 1,
            "Distance": -0.054321,  # Negative start-line interpolation artifact
            "Speed": 0.0,
            "Throttle_Pct": 20.0,
            "IsBraking": 0,
        })

        event, reason = self.replay._convert_row_to_event(sample_row, race_id="2024_abu_dhabi")
        self.assertIsNone(reason)
        self.assertIsNotNone(event)
        self.assertEqual(event.distance_m, 0.0)

    def test_03_row_to_event_rejects_missing_date(self):
        """Verify row with NaN timestamp is rejected gracefully."""
        sample_row = pd.Series({
            "Date": pd.NaT,
            "Time": pd.Timedelta(seconds=10.0),
            "Driver": "HAM",
            "LapNumber": 1,
            "Distance": 500.0,
            "Speed": 150.0,
            "Throttle_Pct": 50.0,
        })

        event, reason = self.replay._convert_row_to_event(sample_row, race_id="2024_abu_dhabi")
        self.assertIsNone(event)
        self.assertEqual(reason, "missing_timestamp")

    def test_04_row_to_event_deterministic_event_id(self):
        """Verify identical source rows always yield identical deterministic event IDs."""
        sample_row = pd.Series({
            "Date": pd.Timestamp("2024-12-08 13:10:00.000000", tz="UTC"),
            "Time": pd.Timedelta(seconds=45.123),
            "Driver": "LEC",
            "LapNumber": 5,
            "Distance": 3200.5,
            "Speed": 310.0,
            "Throttle_Pct": 98.0,
        })

        event1, _ = self.replay._convert_row_to_event(sample_row, race_id="2024_abu_dhabi")
        event2, _ = self.replay._convert_row_to_event(sample_row, race_id="2024_abu_dhabi")
        self.assertEqual(event1.event_id, event2.event_id)
        self.assertEqual(len(event1.event_id), 16)

    def test_05_load_dataset_driver_filter(self):
        """Verify load_dataset restricts rows to designated driver list."""
        df_filtered = self.replay.load_dataset(drivers=["VER"], max_records=100)
        self.assertLessEqual(len(df_filtered), 100)
        self.assertTrue((df_filtered["Driver"] == "VER").all())

    def test_06_accelerated_replay_accounting_mocked(self):
        """Verify accelerated replay executes and produces reconciled ReplayReport."""
        report = self.replay.run_replay(
            mode="accelerated",
            batch_size=50,
            max_records=100,
            drivers=["VER"],
            progress_interval=50,
        )

        self.assertEqual(report.records_considered, 100)
        self.assertEqual(report.published_records, 100)
        self.assertEqual(report.rejected_records, 0)
        self.assertEqual(report.failed_deliveries, 0)
        self.assertTrue(report.is_reconciled)
        self.assertEqual(report.drivers_replayed, ["VER"])

    def test_07_replay_interruption_handles_stop_flag(self):
        """Verify stop() halts the replay loop and flushes processed records."""
        # Signal stop after first batch
        def mock_publish_batch(batch, **kwargs):
            self.replay.stop()
            return len(batch)

        self.mock_producer.publish_batch.side_effect = mock_publish_batch

        report = self.replay.run_replay(
            mode="accelerated",
            batch_size=10,
            max_records=100,
            progress_interval=10,
        )

        self.assertLess(report.published_records, 100)
        self.mock_producer.flush.assert_called()


class TestHistoricalTelemetryReplayLive(unittest.TestCase):
    """Live integration tests requiring operational Kafka broker."""

    @classmethod
    def setUpClass(cls):
        cls.settings = KafkaSettings()
        if not is_kafka_available(cls.settings, timeout_sec=2.0):
            raise unittest.SkipTest("Kafka broker offline at localhost:9092. Skipping live integration tests.")

    def test_live_smoke_replay(self):
        """Execute a 50-record live smoke replay against topic f1-telemetry."""
        producer = TelemetryProducer(settings=self.settings)
        replay = HistoricalTelemetryReplay(
            source_path=DEFAULT_SOURCE_PATH,
            producer=producer,
            settings=self.settings,
        )

        report = replay.run_replay(
            mode="accelerated",
            batch_size=25,
            max_records=50,
            drivers=["VER"],
            progress_interval=25,
        )

        self.assertEqual(report.records_considered, 50)
        self.assertEqual(report.published_records, 50)
        self.assertEqual(report.rejected_records, 0)
        self.assertEqual(report.failed_deliveries, 0)
        self.assertEqual(report.in_flight_remaining, 0)
        self.assertTrue(report.is_reconciled)
        self.assertGreater(report.throughput_eps, 0.0)
        producer.close()


if __name__ == "__main__":
    unittest.main()

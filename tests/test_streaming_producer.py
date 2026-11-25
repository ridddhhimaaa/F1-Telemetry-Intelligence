"""
Unit and Integration Tests for TelemetryProducer
Phase 8.2: Producer Pipeline, Keying, Delivery Callbacks & Live Kafka Integration
"""

import unittest
from unittest.mock import MagicMock, patch

from confluent_kafka import KafkaError, Message

from src.streaming.config import KafkaSettings
from src.streaming.connection import is_kafka_available
from src.streaming.producer import ProducerMetrics, TelemetryProducer
from src.streaming.schemas import TelemetryEvent


class TestTelemetryProducerMocked(unittest.TestCase):
    """Unit tests using mocked Kafka Producer instance."""

    def setUp(self):
        self.settings = KafkaSettings(
            bootstrap_servers="mock:9092",
            topic_name="f1-telemetry",
            client_id="test-producer",
        )
        self.mock_inner_producer = MagicMock()
        self.producer = TelemetryProducer(
            settings=self.settings,
            producer_instance=self.mock_inner_producer,
        )

        self.sample_event = TelemetryEvent.create(
            race_id="2024_abu_dhabi",
            driver_id="VER",
            lap_number=1,
            time_seconds=10.5,
            distance_m=500.0,
            speed_kmh=315.0,
            throttle_pct=98.0,
        )

    def test_01_publish_event_enqueues_with_driver_key(self):
        """Verify publish_event supplies driver_id as UTF-8 message key and correct payload."""
        success = self.producer.publish_event(self.sample_event)
        self.assertTrue(success)
        self.mock_inner_producer.produce.assert_called_once()

        call_kwargs = self.mock_inner_producer.produce.call_args[1]
        self.assertEqual(call_kwargs["topic"], "f1-telemetry")
        self.assertEqual(call_kwargs["key"], b"VER")
        self.assertEqual(call_kwargs["value"], self.sample_event.to_bytes())
        self.assertEqual(self.producer.metrics.messages_attempted, 1)

    def test_02_publish_batch_enqueues_all_records(self):
        """Verify publish_batch iterates collection and polls periodically."""
        events = [
            TelemetryEvent.create(
                race_id="2024_abu_dhabi",
                driver_id=d,
                lap_number=1,
                time_seconds=10.0 + i,
                distance_m=100.0 * (i + 1),
                speed_kmh=300.0,
                throttle_pct=95.0,
            )
            for i, d in enumerate(["VER", "HAM", "LEC", "NOR"])
        ]

        enqueued = self.producer.publish_batch(events, poll_per_batch=0.01)
        self.assertEqual(enqueued, 4)
        self.assertEqual(self.mock_inner_producer.produce.call_count, 4)
        self.mock_inner_producer.poll.assert_called_with(0.01)
        self.assertEqual(self.producer.metrics.messages_attempted, 4)

    def test_03_delivery_report_success_accounting(self):
        """Verify successful delivery report increments messages_delivered."""
        mock_msg = MagicMock(spec=Message)
        mock_msg.topic.return_value = "f1-telemetry"
        mock_msg.partition.return_value = 1
        mock_msg.offset.return_value = 42
        mock_msg.key.return_value = b"VER"

        self.producer.metrics.record_attempt(1)
        self.producer._delivery_report(None, mock_msg)

        self.assertEqual(self.producer.metrics.messages_delivered, 1)
        self.assertEqual(self.producer.metrics.messages_failed, 0)
        self.assertEqual(self.producer.metrics.pending_messages, 0)

    def test_04_delivery_report_failure_accounting(self):
        """Verify failed delivery report increments messages_failed and retains error."""
        mock_msg = MagicMock(spec=Message)
        mock_msg.key.return_value = b"HAM"

        mock_err = MagicMock(spec=KafkaError)
        mock_err.str.return_value = "Broker: Message timed out"
        mock_err.code.return_value = -192

        self.producer.metrics.record_attempt(1)
        self.producer._delivery_report(mock_err, mock_msg)

        self.assertEqual(self.producer.metrics.messages_delivered, 0)
        self.assertEqual(self.producer.metrics.messages_failed, 1)
        self.assertEqual(len(self.producer.metrics.delivery_errors), 1)
        self.assertIn("Message timed out", self.producer.metrics.delivery_errors[0])

    def test_05_flush_and_close_lifecycle(self):
        """Verify flush calls inner flush and close sets closed state."""
        self.mock_inner_producer.flush.return_value = 0
        rem = self.producer.flush(timeout=10.0)
        self.assertEqual(rem, 0)
        self.mock_inner_producer.flush.assert_called_with(10.0)

        summary = self.producer.close(timeout=5.0)
        self.assertTrue(self.producer._is_closed)
        self.assertIn("messages_attempted", summary)

        # Attempting to publish on a closed producer must raise RuntimeError
        with self.assertRaises(RuntimeError):
            self.producer.publish_event(self.sample_event)


class TestTelemetryProducerLive(unittest.TestCase):
    """Live integration tests requiring operational Kafka broker on localhost:9092."""

    @classmethod
    def setUpClass(cls):
        cls.settings = KafkaSettings()
        if not is_kafka_available(cls.settings, timeout_sec=2.0):
            raise unittest.SkipTest("Kafka broker offline at localhost:9092. Skipping live integration tests.")

    def test_live_publish_and_delivery_acknowledgement(self):
        """Verify publish_event transmits message and receives broker ACK."""
        producer = TelemetryProducer(settings=self.settings)
        test_event = TelemetryEvent.create(
            race_id="2024_abu_dhabi",
            driver_id="VER",
            lap_number=99,
            time_seconds=999.0,
            distance_m=5280.0,
            speed_kmh=335.5,
            throttle_pct=100.0,
        )

        published = producer.publish_event(test_event)
        self.assertTrue(published)

        # Flush and wait for delivery callback
        remaining = producer.flush(timeout=10.0)
        self.assertEqual(remaining, 0)

        metrics = producer.get_metrics()
        self.assertGreaterEqual(metrics["messages_attempted"], 1)
        self.assertGreaterEqual(metrics["messages_delivered"], 1)
        self.assertEqual(metrics["messages_failed"], 0)
        producer.close()


if __name__ == "__main__":
    unittest.main()

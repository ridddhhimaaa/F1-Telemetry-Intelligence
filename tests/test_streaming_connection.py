"""
Unit & Integration Tests for Kafka Streaming Connection & Topic Lifecycle
Phase 8: Kafka Infrastructure & Connection Management
"""

import unittest
from unittest.mock import MagicMock, patch
from confluent_kafka.admin import AdminClient, ClusterMetadata, TopicMetadata, PartitionMetadata, NewTopic
from confluent_kafka import KafkaError, KafkaException

from src.streaming.config import KafkaSettings
from src.streaming.connection import (
    get_admin_client,
    is_kafka_available,
    get_topic_metadata,
    ensure_topic_exists,
)


class TestStreamingConnectionMocked(unittest.TestCase):
    """Mock-based unit tests for Kafka AdminClient and topic lifecycle management."""

    def setUp(self):
        self.settings = KafkaSettings(
            bootstrap_servers="localhost:9092",
            topic_name="f1-telemetry",
            partitions=4,
            replication_factor=1,
        )

    def test_01_broker_unavailable_behavior(self):
        """Verify is_kafka_available safely returns False when broker is offline without throwing."""
        with patch("src.streaming.connection.AdminClient") as mock_admin_cls:
            mock_admin = MagicMock()
            mock_admin.list_topics.side_effect = KafkaException(KafkaError(KafkaError._TRANSPORT, "Connection refused"))
            mock_admin_cls.return_value = mock_admin

            available = is_kafka_available(self.settings, timeout_sec=0.5)
            self.assertFalse(available)

    def test_02_broker_available_with_discovered_brokers(self):
        """Verify is_kafka_available returns True when brokers are discovered."""
        with patch("src.streaming.connection.AdminClient") as mock_admin_cls:
            mock_admin = MagicMock()
            mock_cluster = MagicMock()
            mock_cluster.brokers = {1: MagicMock()}
            mock_admin.list_topics.return_value = mock_cluster
            mock_admin_cls.return_value = mock_admin

            available = is_kafka_available(self.settings, timeout_sec=0.5)
            self.assertTrue(available)

    def test_03_get_topic_metadata_topic_not_found(self):
        """Verify get_topic_metadata returns None when topic does not exist."""
        mock_admin = MagicMock()
        mock_cluster = MagicMock()
        mock_cluster.topics = {}  # Empty cluster
        mock_admin.list_topics.return_value = mock_cluster

        meta = get_topic_metadata(
            topic_name="f1-telemetry",
            settings=self.settings,
            admin_client=mock_admin,
            timeout_sec=1.0
        )
        self.assertIsNone(meta)

    def test_04_get_topic_metadata_topic_found(self):
        """Verify get_topic_metadata parses partition and replica details accurately."""
        mock_admin = MagicMock()
        mock_cluster = MagicMock()
        
        # Build mock topic with 4 partitions and replication factor 1
        mock_t = MagicMock()
        mock_t.error = None
        mock_partitions = {}
        for p in range(4):
            pm = MagicMock()
            pm.leader = 1
            pm.replicas = [1]
            pm.isrs = [1]
            mock_partitions[p] = pm
        mock_t.partitions = mock_partitions
        mock_cluster.topics = {"f1-telemetry": mock_t}
        mock_admin.list_topics.return_value = mock_cluster

        meta = get_topic_metadata(
            topic_name="f1-telemetry",
            settings=self.settings,
            admin_client=mock_admin,
            timeout_sec=1.0
        )
        self.assertIsNotNone(meta)
        self.assertEqual(meta["topic"], "f1-telemetry")
        self.assertEqual(meta["partition_count"], 4)
        self.assertEqual(meta["replication_factor"], 1)
        self.assertEqual(len(meta["partitions"]), 4)

    def test_05_ensure_topic_exists_already_present(self):
        """Verify ensure_topic_exists does not attempt recreation if topic exists."""
        mock_admin = MagicMock()
        with patch("src.streaming.connection.get_topic_metadata") as mock_get_meta:
            mock_get_meta.return_value = {
                "topic": "f1-telemetry",
                "partition_count": 4,
                "replication_factor": 1,
                "partitions": {0: {}, 1: {}, 2: {}, 3: {}}
            }
            success, msg = ensure_topic_exists(self.settings, admin_client=mock_admin)
            self.assertTrue(success)
            self.assertIn("verified: 4 partitions", msg)
            mock_admin.create_topics.assert_not_called()

    def test_06_ensure_topic_exists_configuration_mismatch(self):
        """Verify existing topic with different partition count logs warning without destructive recreation."""
        mock_admin = MagicMock()
        with patch("src.streaming.connection.get_topic_metadata") as mock_get_meta:
            mock_get_meta.return_value = {
                "topic": "f1-telemetry",
                "partition_count": 2,  # Configured for 4, but 2 found
                "replication_factor": 1,
                "partitions": {0: {}, 1: {}}
            }
            success, msg = ensure_topic_exists(self.settings, admin_client=mock_admin)
            self.assertTrue(success)
            self.assertIn("already exists but with 2 partitions", msg)
            mock_admin.create_topics.assert_not_called()

    def test_07_ensure_topic_exists_creation_success(self):
        """Verify ensure_topic_exists calls create_topics when topic does not exist."""
        mock_admin = MagicMock()
        mock_future = MagicMock()
        mock_future.result.return_value = None  # Creation succeeds
        mock_admin.create_topics.return_value = {"f1-telemetry": mock_future}

        with patch("src.streaming.connection.get_topic_metadata") as mock_get_meta:
            mock_get_meta.return_value = None  # Topic absent

            success, msg = ensure_topic_exists(self.settings, admin_client=mock_admin)
            self.assertTrue(success)
            self.assertIn("created successfully with 4 partitions", msg)
            mock_admin.create_topics.assert_called_once()


class TestStreamingConnectionLive(unittest.TestCase):
    """
    Live integration tests executed against local Kafka broker if reachable.
    Skips cleanly if Docker or the Kafka daemon is offline.
    """

    def setUp(self):
        self.settings = KafkaSettings.from_env()
        if not is_kafka_available(self.settings, timeout_sec=1.0):
            raise unittest.SkipTest(
                f"Kafka broker offline at {self.settings.bootstrap_servers}. "
                "Docker Desktop must be running for live broker tests."
            )

    def test_08_live_broker_connectivity(self):
        """Verify live broker responds to metadata requests."""
        admin = get_admin_client(self.settings)
        cluster = admin.list_topics(timeout=3.0)
        self.assertGreater(len(cluster.brokers), 0)


if __name__ == "__main__":
    unittest.main()

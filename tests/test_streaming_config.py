"""
Unit Tests for Streaming Configuration
Phase 8: Kafka Settings & Configuration Auditing
"""

import os
import unittest
from src.streaming.config import KafkaSettings


class TestStreamingConfig(unittest.TestCase):
    """Unit tests validating Kafka configuration parameters and environment overrides."""

    def test_01_default_configuration(self):
        """Verify default configuration adheres to canonical project requirements."""
        settings = KafkaSettings()
        self.assertEqual(settings.bootstrap_servers, "localhost:9092")
        self.assertEqual(settings.topic_name, "f1-telemetry")
        self.assertEqual(settings.partitions, 4)
        self.assertEqual(settings.replication_factor, 1)
        self.assertEqual(settings.client_id, "f1-telemetry-client")
        self.assertEqual(settings.consumer_group, "f1-telemetry-group")
        self.assertEqual(settings.auto_offset_reset, "earliest")
        self.assertEqual(settings.request_timeout_ms, 30000)
        self.assertEqual(settings.retention_ms, 86400000)
        self.assertEqual(settings.retention_bytes, 1073741824)
        self.assertEqual(settings.cleanup_policy, "delete")

    def test_02_environment_variable_overrides(self):
        """Verify environment variables correctly override configuration settings."""
        env_patch = {
            "KAFKA_BOOTSTRAP_SERVERS": "kafka-cluster:9092",
            "KAFKA_TOPIC_NAME": "f1-telemetry-custom",
            "KAFKA_PARTITIONS": "8",
            "KAFKA_REPLICATION_FACTOR": "2",
            "KAFKA_CLIENT_ID": "custom-client",
            "KAFKA_CONSUMER_GROUP": "custom-group",
            "KAFKA_AUTO_OFFSET_RESET": "latest",
            "KAFKA_REQUEST_TIMEOUT_MS": "15000",
        }
        old_env = {k: os.environ.get(k) for k in env_patch}
        try:
            os.environ.update(env_patch)
            settings = KafkaSettings.from_env()
            self.assertEqual(settings.bootstrap_servers, "kafka-cluster:9092")
            self.assertEqual(settings.topic_name, "f1-telemetry-custom")
            self.assertEqual(settings.partitions, 8)
            self.assertEqual(settings.replication_factor, 2)
            self.assertEqual(settings.client_id, "custom-client")
            self.assertEqual(settings.consumer_group, "custom-group")
            self.assertEqual(settings.auto_offset_reset, "latest")
            self.assertEqual(settings.request_timeout_ms, 15000)
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_03_invalid_configuration_raises_value_error(self):
        """Verify invalid parameters trigger explicit descriptive ValueError exceptions."""
        with self.assertRaises(ValueError):
            KafkaSettings(bootstrap_servers="")

        with self.assertRaises(ValueError):
            KafkaSettings(topic_name="")

        with self.assertRaises(ValueError):
            KafkaSettings(partitions=0)

        with self.assertRaises(ValueError):
            KafkaSettings(partitions=-4)

        with self.assertRaises(ValueError):
            KafkaSettings(replication_factor=0)

        with self.assertRaises(ValueError):
            KafkaSettings(consumer_group="")

        with self.assertRaises(ValueError):
            KafkaSettings(auto_offset_reset="invalid_reset")

        with self.assertRaises(ValueError):
            KafkaSettings(request_timeout_ms=0)

    def test_04_invalid_environment_variable_types(self):
        """Verify invalid non-integer string values in environment raise ValueError."""
        old_val = os.environ.get("KAFKA_PARTITIONS")
        try:
            os.environ["KAFKA_PARTITIONS"] = "not_a_number"
            with self.assertRaises(ValueError):
                KafkaSettings.from_env()
        finally:
            if old_val is None:
                os.environ.pop("KAFKA_PARTITIONS", None)
            else:
                os.environ["KAFKA_PARTITIONS"] = old_val

    def test_05_client_config_dictionaries(self):
        """Verify transformation into confluent-kafka configuration mappings."""
        settings = KafkaSettings(
            bootstrap_servers="localhost:9092",
            topic_name="f1-telemetry",
            client_id="test-client",
            consumer_group="test-group",
        )
        admin_cfg = settings.to_admin_config()
        self.assertEqual(admin_cfg["bootstrap.servers"], "localhost:9092")
        self.assertEqual(admin_cfg["client.id"], "test-client-admin")
        self.assertIn("request.timeout.ms", admin_cfg)

        prod_cfg = settings.to_producer_config()
        self.assertEqual(prod_cfg["bootstrap.servers"], "localhost:9092")
        self.assertEqual(prod_cfg["acks"], "all")
        self.assertTrue(prod_cfg["enable.idempotence"])

        cons_cfg = settings.to_consumer_config()
        self.assertEqual(cons_cfg["group.id"], "test-group")
        self.assertEqual(cons_cfg["auto.offset.reset"], "earliest")
        self.assertFalse(cons_cfg["enable.auto.commit"])


if __name__ == "__main__":
    unittest.main()

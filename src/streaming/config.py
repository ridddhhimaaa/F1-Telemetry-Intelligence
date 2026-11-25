"""
F1 Telemetry Intelligence: Streaming Configuration
Phase 8: Kafka Infrastructure & Streaming Settings
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass(frozen=True)
class KafkaSettings:
    """
    Typed, validated configuration settings for Apache Kafka streaming infrastructure.
    Adheres to the project-wide configuration pattern using environment variables
    with safe, production-grade defaults.
    """
    bootstrap_servers: str = "localhost:9092"
    topic_name: str = "f1-telemetry"
    partitions: int = 4
    replication_factor: int = 1
    client_id: str = "f1-telemetry-client"
    consumer_group: str = "f1-telemetry-group"
    auto_offset_reset: str = "earliest"
    request_timeout_ms: int = 30000
    retention_ms: int = 86400000       # 24 hours
    retention_bytes: int = 1073741824  # 1 GB
    cleanup_policy: str = "delete"

    def __post_init__(self):
        """Validate configuration parameters upon initialization."""
        if not self.bootstrap_servers or not self.bootstrap_servers.strip():
            raise ValueError("Kafka bootstrap_servers cannot be empty.")
            
        if not self.topic_name or not self.topic_name.strip():
            raise ValueError("Kafka topic_name cannot be empty.")
            
        if self.partitions <= 0:
            raise ValueError(f"Kafka partitions must be a positive integer, got: {self.partitions}")
            
        if self.replication_factor <= 0:
            raise ValueError(f"Kafka replication_factor must be a positive integer, got: {self.replication_factor}")
            
        if not self.consumer_group or not self.consumer_group.strip():
            raise ValueError("Kafka consumer_group cannot be empty.")
            
        if self.auto_offset_reset not in ("earliest", "latest", "none"):
            raise ValueError(
                f"Invalid auto_offset_reset '{self.auto_offset_reset}'. Expected 'earliest', 'latest', or 'none'."
            )
            
        if self.request_timeout_ms <= 0:
            raise ValueError(f"request_timeout_ms must be positive, got: {self.request_timeout_ms}")

    @classmethod
    def from_env(cls) -> "KafkaSettings":
        """Factory method to instantiate KafkaSettings from environment variables."""
        raw_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
        raw_topic = os.getenv("KAFKA_TOPIC_NAME", "f1-telemetry")
        raw_partitions = os.getenv("KAFKA_PARTITIONS", "4")
        raw_rep = os.getenv("KAFKA_REPLICATION_FACTOR", "1")
        raw_client_id = os.getenv("KAFKA_CLIENT_ID", "f1-telemetry-client")
        raw_group = os.getenv("KAFKA_CONSUMER_GROUP", "f1-telemetry-group")
        raw_reset = os.getenv("KAFKA_AUTO_OFFSET_RESET", "earliest")
        raw_timeout = os.getenv("KAFKA_REQUEST_TIMEOUT_MS", "30000")

        try:
            partitions = int(raw_partitions)
        except ValueError:
            raise ValueError(f"Invalid integer for KAFKA_PARTITIONS: '{raw_partitions}'")

        try:
            replication_factor = int(raw_rep)
        except ValueError:
            raise ValueError(f"Invalid integer for KAFKA_REPLICATION_FACTOR: '{raw_rep}'")

        try:
            request_timeout_ms = int(raw_timeout)
        except ValueError:
            raise ValueError(f"Invalid integer for KAFKA_REQUEST_TIMEOUT_MS: '{raw_timeout}'")

        return cls(
            bootstrap_servers=raw_servers.strip(),
            topic_name=raw_topic.strip(),
            partitions=partitions,
            replication_factor=replication_factor,
            client_id=raw_client_id.strip(),
            consumer_group=raw_group.strip(),
            auto_offset_reset=raw_reset.strip(),
            request_timeout_ms=request_timeout_ms,
        )

    def to_admin_config(self) -> Dict[str, Any]:
        """Convert settings to confluent-kafka AdminClient configuration dictionary."""
        return {
            "bootstrap.servers": self.bootstrap_servers,
            "client.id": f"{self.client_id}-admin",
            "request.timeout.ms": self.request_timeout_ms,
        }

    def to_producer_config(self) -> Dict[str, Any]:
        """Convert settings to confluent-kafka Producer configuration dictionary."""
        return {
            "bootstrap.servers": self.bootstrap_servers,
            "client.id": f"{self.client_id}-producer",
            "request.timeout.ms": self.request_timeout_ms,
            "acks": "all",
            "enable.idempotence": True,
        }

    def to_consumer_config(self, group_id: Optional[str] = None) -> Dict[str, Any]:
        """Convert settings to confluent-kafka Consumer configuration dictionary."""
        return {
            "bootstrap.servers": self.bootstrap_servers,
            "group.id": group_id or self.consumer_group,
            "client.id": f"{self.client_id}-consumer",
            "auto.offset.reset": self.auto_offset_reset,
            "enable.auto.commit": False,
            "session.timeout.ms": min(45000, max(6000, self.request_timeout_ms)),
        }

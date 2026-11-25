"""
F1 Telemetry Intelligence: Streaming Module
Phase 8: Kafka Infrastructure, Streaming Events & Integration
"""

from src.streaming.config import KafkaSettings
from src.streaming.connection import (
    get_admin_client,
    is_kafka_available,
    ensure_topic_exists,
    get_topic_metadata,
)
from src.streaming.schemas import TelemetryEvent

try:
    from src.streaming.persistence import PostgresStreamingSink, BatchProcessingResult
except ImportError:
    pass

__all__ = [
    "KafkaSettings",
    "get_admin_client",
    "is_kafka_available",
    "ensure_topic_exists",
    "get_topic_metadata",
    "TelemetryEvent",
]

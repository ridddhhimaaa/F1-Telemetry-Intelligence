"""
F1 Telemetry Intelligence: Independent Kafka Verification Consumer
Phase 8.2: Validates Telemetry Messages, Keys, Partitions, Ordering, and Event IDs
"""

import json
import logging
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from confluent_kafka import Consumer, KafkaError, TopicPartition

from src.streaming.config import KafkaSettings
from src.streaming.schemas import TelemetryEvent

logger = logging.getLogger(__name__)


def verify_kafka_topic(
    topic: str = "f1-telemetry",
    group_id: Optional[str] = None,
    max_messages: Optional[int] = None,
    timeout_sec: float = 10.0,
    settings: Optional[KafkaSettings] = None,
) -> Dict[str, Any]:
    """
    Independently consumes and audits messages from a Kafka topic.

    Parameters:
    -----------
    topic : str
        Target Kafka topic name.
    group_id : Optional[str]
        Unique verification consumer group ID.
    max_messages : Optional[int]
        Stop consuming after reading N messages (reads until timeout if None).
    timeout_sec : float
        Idle timeout in seconds before considering stream drained.
    settings : Optional[KafkaSettings]
        Configuration settings.

    Returns:
    --------
    Dict[str, Any]
        Audit summary with message counts, partition distribution, driver keys,
        ordering checks, and schema validity.
    """
    settings = settings or KafkaSettings()
    unique_group = group_id or f"f1-verifier-{int(time.time() * 1000)}"

    conf = {
        "bootstrap.servers": settings.bootstrap_servers,
        "group.id": unique_group,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": True,
    }

    consumer = Consumer(conf)
    consumer.subscribe([topic])

    summary = {
        "topic": topic,
        "consumer_group": unique_group,
        "total_consumed": 0,
        "valid_events": 0,
        "invalid_events": 0,
        "duplicate_event_ids": 0,
        "keys_match_driver_id": 0,
        "key_mismatches": 0,
        "partition_distribution": {0: 0, 1: 0, 2: 0, 3: 0},
        "drivers_detected": {},
        "ordering_violations_per_driver": 0,
        "earliest_timestamp": None,
        "latest_timestamp": None,
        "errors": [],
    }

    seen_event_ids = set()
    last_driver_time: Dict[str, float] = {}

    start_drain = time.time()
    try:
        while True:
            msg = consumer.poll(timeout=1.0)
            if msg is None:
                # Check if idle timeout reached
                if time.time() - start_drain > timeout_sec:
                    break
                continue

            # Reset drain timer on message received
            start_drain = time.time()

            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                summary["errors"].append(msg.error().str())
                continue

            summary["total_consumed"] += 1
            pid = msg.partition()
            summary["partition_distribution"][pid] = summary["partition_distribution"].get(pid, 0) + 1

            raw_key = msg.key().decode("utf-8") if msg.key() else None
            raw_val = msg.value().decode("utf-8") if msg.value() else ""

            try:
                event = TelemetryEvent.from_json(raw_val)
                summary["valid_events"] += 1

                # Verify key matches driver_id
                if raw_key == event.driver_id:
                    summary["keys_match_driver_id"] += 1
                else:
                    summary["key_mismatches"] += 1

                # Track drivers
                driver = event.driver_id
                summary["drivers_detected"][driver] = summary["drivers_detected"].get(driver, 0) + 1

                # Check duplicate event IDs
                if event.event_id in seen_event_ids:
                    summary["duplicate_event_ids"] += 1
                else:
                    seen_event_ids.add(event.event_id)

                # Check per-driver ordering (time_seconds should be non-decreasing)
                if driver in last_driver_time:
                    if event.time_seconds < last_driver_time[driver]:
                        summary["ordering_violations_per_driver"] += 1
                last_driver_time[driver] = event.time_seconds

                # Track earliest & latest timestamps
                if summary["earliest_timestamp"] is None or event.timestamp < summary["earliest_timestamp"]:
                    summary["earliest_timestamp"] = event.timestamp
                if summary["latest_timestamp"] is None or event.timestamp > summary["latest_timestamp"]:
                    summary["latest_timestamp"] = event.timestamp

            except Exception as exc:
                summary["invalid_events"] += 1
                if len(summary["errors"]) < 10:
                    summary["errors"].append(f"Payload parse failure: {exc}")

            if max_messages is not None and summary["total_consumed"] >= max_messages:
                break

    finally:
        consumer.close()

    return summary


if __name__ == "__main__":
    import pprint
    logging.basicConfig(level=logging.INFO)
    print("Running Kafka Verification Consumer...")
    res = verify_kafka_topic(timeout_sec=5.0)
    pprint.pprint(res)

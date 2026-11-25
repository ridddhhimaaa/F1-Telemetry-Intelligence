"""
F1 Telemetry Intelligence: Kafka Connection & Admin Management
Phase 8: Kafka Infrastructure & Topic Lifecycle Management
"""

import logging
import socket
from typing import Any, Dict, List, Optional, Tuple

try:
    from confluent_kafka.admin import AdminClient, NewTopic
    from confluent_kafka import KafkaException, KafkaError
    HAS_CONFLUENT_KAFKA = True
except ImportError:
    AdminClient = None
    NewTopic = None
    KafkaException = Exception
    KafkaError = None
    HAS_CONFLUENT_KAFKA = False

from src.streaming.config import KafkaSettings

logger = logging.getLogger(__name__)


def get_admin_client(settings: Optional[KafkaSettings] = None) -> Any:
    """
    Instantiate and return a confluent-kafka AdminClient configured with the provided
    or environment-default Kafka settings.
    """
    if not HAS_CONFLUENT_KAFKA:
        raise RuntimeError("confluent-kafka is not installed in this Python environment.")
    if settings is None:
        settings = KafkaSettings.from_env()
    return AdminClient(settings.to_admin_config())


def is_kafka_available(settings: Optional[KafkaSettings] = None, timeout_sec: float = 3.0) -> bool:
    """
    Check if the Apache Kafka broker is reachable and responsive to metadata requests.
    
    Args:
        settings: KafkaSettings instance (or loaded from env if None).
        timeout_sec: Timeout in seconds for the cluster metadata query.
        
    Returns:
        bool: True if connection succeeded and brokers exist; False otherwise.
    """
    if settings is None:
        settings = KafkaSettings.from_env()

    if not HAS_CONFLUENT_KAFKA:
        # Fallback to pure-socket probe when confluent_kafka is not installed (e.g. in Spark env)
        try:
            # Handle multiple or single bootstrap servers
            first_server = settings.bootstrap_servers.split(",")[0].strip()
            host, port_str = first_server.split(":", 1)
            with socket.create_connection((host, int(port_str)), timeout=timeout_sec):
                return True
        except Exception as exc:
            logger.debug("Socket probe to %s failed: %s", settings.bootstrap_servers, exc)
            return False

    # Use a low request.timeout.ms for rapid connectivity probe
    quick_config = {
        "bootstrap.servers": settings.bootstrap_servers,
        "client.id": f"{settings.client_id}-probe",
        "request.timeout.ms": int(timeout_sec * 1000),
        "socket.timeout.ms": int(timeout_sec * 1000),
    }

    try:
        admin = AdminClient(quick_config)
        metadata = admin.list_topics(timeout=timeout_sec)
        if metadata and len(metadata.brokers) > 0:
            logger.debug(
                "Kafka broker reachable at %s. Discovered %d brokers.",
                settings.bootstrap_servers,
                len(metadata.brokers)
            )
            return True
        return False
    except (KafkaException, Exception) as exc:
        logger.debug("Kafka availability probe failed at %s: %s", settings.bootstrap_servers, exc)
        return False


def get_topic_metadata(
    topic_name: Optional[str] = None,
    settings: Optional[KafkaSettings] = None,
    admin_client: Optional[AdminClient] = None,
    timeout_sec: float = 5.0
) -> Optional[Dict[str, Any]]:
    """
    Retrieve metadata for a specific Kafka topic.
    
    Returns:
        dict with partition details if topic exists and is valid, None if topic does not exist.
        Raises KafkaException on communication or cluster failure.
    """
    if settings is None:
        settings = KafkaSettings.from_env()
    target_topic = topic_name or settings.topic_name
    admin = admin_client or get_admin_client(settings)

    cluster_meta = admin.list_topics(timeout=timeout_sec)
    if not cluster_meta or target_topic not in cluster_meta.topics:
        return None

    t_meta = cluster_meta.topics[target_topic]
    if t_meta.error is not None:
        if t_meta.error.code() == KafkaError.UNKNOWN_TOPIC_OR_PART:
            return None
        raise KafkaException(t_meta.error)

    partitions_info = {}
    for p_id, p_meta in t_meta.partitions.items():
        partitions_info[p_id] = {
            "leader": p_meta.leader,
            "replicas": list(p_meta.replicas),
            "isrs": list(p_meta.isrs),
        }

    rep_factor = len(p_meta.replicas) if t_meta.partitions else 0

    return {
        "topic": target_topic,
        "partition_count": len(t_meta.partitions),
        "replication_factor": rep_factor,
        "partitions": partitions_info,
    }


def ensure_topic_exists(
    settings: Optional[KafkaSettings] = None,
    admin_client: Optional[AdminClient] = None,
    timeout_sec: float = 10.0
) -> Tuple[bool, str]:
    """
    Idempotently ensure that the configured Kafka topic exists with the specified
    partition count and replication factor.
    
    - If the topic already exists: validates its configuration rather than deleting or recreating.
    - If the topic does not exist: creates it with the configured parameters.
    
    Returns:
        Tuple[bool, str]: (success, status_message)
    """
    if settings is None:
        settings = KafkaSettings.from_env()
    admin = admin_client or get_admin_client(settings)

    # 1. Check if topic already exists
    meta = get_topic_metadata(
        topic_name=settings.topic_name,
        settings=settings,
        admin_client=admin,
        timeout_sec=timeout_sec
    )

    if meta is not None:
        actual_parts = meta["partition_count"]
        actual_rep = meta["replication_factor"]
        
        # Validate configuration matches expected specification
        if actual_parts != settings.partitions:
            msg = (
                f"Topic '{settings.topic_name}' already exists but with {actual_parts} partitions "
                f"(expected {settings.partitions}). Existing data preserved without destruction."
            )
            logger.warning(msg)
            return True, msg
            
        msg = (
            f"Topic '{settings.topic_name}' verified: {actual_parts} partitions, "
            f"replication factor {actual_rep}."
        )
        logger.info(msg)
        return True, msg

    # 2. Topic does not exist: create it idempotently
    topic_config = {
        "retention.ms": str(settings.retention_ms),
        "retention.bytes": str(settings.retention_bytes),
        "cleanup.policy": settings.cleanup_policy,
    }

    new_topic = NewTopic(
        topic=settings.topic_name,
        num_partitions=settings.partitions,
        replication_factor=settings.replication_factor,
        config=topic_config
    )

    futures = admin.create_topics([new_topic], request_timeout=timeout_sec)
    future = futures[settings.topic_name]

    try:
        future.result()  # Blocks until creation finishes or raises exception
        msg = (
            f"Topic '{settings.topic_name}' created successfully with {settings.partitions} "
            f"partitions and replication factor {settings.replication_factor}."
        )
        logger.info(msg)
        return True, msg
    except KafkaException as e:
        err = e.args[0]
        if err.code() == KafkaError.TOPIC_ALREADY_EXISTS:
            msg = f"Topic '{settings.topic_name}' already created concurrently."
            logger.info(msg)
            return True, msg
        raise e

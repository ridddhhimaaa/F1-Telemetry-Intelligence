"""
F1 Telemetry Intelligence: Real-Time Kafka Telemetry Producer
Phase 8.2: Producer Pipeline with Asynchronous Delivery Callbacks & Metrics Accounting
"""

from dataclasses import dataclass, field
import logging
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

from confluent_kafka import KafkaError, KafkaException, Message, Producer

from src.streaming.config import KafkaSettings
from src.streaming.schemas import TelemetryEvent

logger = logging.getLogger(__name__)


@dataclass
class ProducerMetrics:
    """Thread-safe telemetry producer performance and delivery accounting."""
    messages_attempted: int = 0
    messages_delivered: int = 0
    messages_failed: int = 0
    delivery_errors: List[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record_attempt(self, count: int = 1) -> None:
        with self._lock:
            self.messages_attempted += count

    def record_success(self) -> None:
        with self._lock:
            self.messages_delivered += 1

    def record_failure(self, error_msg: str) -> None:
        with self._lock:
            self.messages_failed += 1
            if len(self.delivery_errors) < 100:  # Cap stored error strings to prevent memory leak
                self.delivery_errors.append(error_msg)

    @property
    def pending_messages(self) -> int:
        with self._lock:
            return max(0, self.messages_attempted - (self.messages_delivered + self.messages_failed))

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "messages_attempted": self.messages_attempted,
                "messages_delivered": self.messages_delivered,
                "messages_failed": self.messages_failed,
                "pending_messages": max(0, self.messages_attempted - (self.messages_delivered + self.messages_failed)),
                "error_sample_count": len(self.delivery_errors),
                "latest_error": self.delivery_errors[-1] if self.delivery_errors else None,
            }


class TelemetryProducer:
    """
    Robust, production-grade Kafka producer for high-frequency F1 telemetry events.
    
    Enforces per-driver keying (driver_id) to guarantee partition-level ordering
    under Kafka's default Murmur2 partitioner across the 4 partitions of 'f1-telemetry'.
    """

    def __init__(
        self,
        settings: Optional[KafkaSettings] = None,
        custom_config: Optional[Dict[str, Any]] = None,
        on_delivery_callback: Optional[Callable[[Optional[KafkaError], Message], None]] = None,
        producer_instance: Optional[Producer] = None,
    ) -> None:
        """
        Initialize TelemetryProducer with settings and underlying librdkafka client.

        Parameters:
        -----------
        settings : Optional[KafkaSettings]
            Configuration instance; defaults to project environment settings.
        custom_config : Optional[Dict[str, Any]]
            Direct librdkafka dictionary overrides.
        on_delivery_callback : Optional[Callable]
            External callback hook invoked on delivery completion alongside internal metrics.
        producer_instance : Optional[Producer]
            Dependency-injection hook primarily for unit testing with mocked producers.
        """
        self.settings = settings or KafkaSettings()
        self.topic = getattr(self.settings, "topic_name", "f1-telemetry")
        self.metrics = ProducerMetrics()
        self.user_callback = on_delivery_callback

        if producer_instance is not None:
            self._producer = producer_instance
        else:
            kafka_conf = self.settings.to_producer_config()
            if custom_config:
                kafka_conf.update(custom_config)
            
            logger.info(
                "Initializing TelemetryProducer (bootstrap=%s, client_id=%s, acks=%s, compression=%s)",
                kafka_conf.get("bootstrap.servers"),
                kafka_conf.get("client.id"),
                kafka_conf.get("acks"),
                kafka_conf.get("compression.type"),
            )
            self._producer = Producer(kafka_conf)

        self._is_closed = False

    def _delivery_report(self, err: Optional[KafkaError], msg: Message) -> None:
        """Internal callback invoked by librdkafka when message delivery completes or fails."""
        if err is not None:
            err_str = f"Delivery failed for key={msg.key()}: {err.str()} (code={err.code()})"
            logger.error(err_str)
            self.metrics.record_failure(err_str)
        else:
            self.metrics.record_success()
            logger.debug(
                "Delivered message to %s [partition %d] at offset %d (key=%s)",
                msg.topic(),
                msg.partition(),
                msg.offset(),
                msg.key(),
            )

        # Chain user callback if provided
        if self.user_callback is not None:
            try:
                self.user_callback(err, msg)
            except Exception as exc:
                logger.warning("Error in user delivery callback: %s", exc)

    def publish_event(
        self,
        event: TelemetryEvent,
        poll_timeout: float = 0.0,
        max_buffer_retries: int = 5,
    ) -> bool:
        """
        Publish a single validated TelemetryEvent to Kafka.

        Parameters:
        -----------
        event : TelemetryEvent
            Canonical telemetry event contract.
        poll_timeout : float
            Time in seconds to service delivery callbacks during publish (defaults to 0.0).
        max_buffer_retries : int
            Max retry attempts when local queue is full (BufferError).

        Returns:
        --------
        bool
            True if enqueued successfully; raises or returns False on failure.
        """
        if self._is_closed:
            raise RuntimeError("Cannot publish event on a closed TelemetryProducer.")

        # Key strictly by driver_id (normalized uppercase) to ensure per-driver partition affinity
        key_bytes = event.driver_id.strip().upper().encode("utf-8")
        payload_bytes = event.to_bytes()

        attempts = 0
        while attempts <= max_buffer_retries:
            try:
                self._producer.produce(
                    topic=self.topic,
                    key=key_bytes,
                    value=payload_bytes,
                    on_delivery=self._delivery_report,
                )
                self.metrics.record_attempt(1)
                
                # Service delivery callbacks if requested
                if poll_timeout >= 0.0:
                    self._producer.poll(poll_timeout)
                return True

            except BufferError as buf_err:
                attempts += 1
                logger.warning(
                    "Producer local queue full (BufferError). Applying backpressure (attempt %d/%d)...",
                    attempts,
                    max_buffer_retries,
                )
                # Flush pending callbacks to clear buffer space
                self._producer.poll(0.5)
                if attempts > max_buffer_retries:
                    err_msg = f"Failed to enqueue event {event.event_id} after {max_buffer_retries} buffer retries."
                    logger.error(err_msg)
                    self.metrics.record_failure(err_msg)
                    raise KafkaException(KafkaError(KafkaError._QUEUE_FULL, err_msg)) from buf_err

            except Exception as exc:
                err_msg = f"Unexpected exception producing event {event.event_id}: {exc}"
                logger.error(err_msg)
                self.metrics.record_failure(err_msg)
                raise

        return False

    def publish_batch(
        self,
        events: List[TelemetryEvent],
        poll_per_batch: float = 0.0,
    ) -> int:
        """
        Publish a batch of TelemetryEvents with backpressure management.

        Parameters:
        -----------
        events : List[TelemetryEvent]
            Collection of validated TelemetryEvents.
        poll_per_batch : float
            Time in seconds to poll for delivery reports after batch produce.

        Returns:
        --------
        int
            Number of events successfully enqueued.
        """
        if self._is_closed:
            raise RuntimeError("Cannot publish batch on a closed TelemetryProducer.")

        enqueued = 0
        for event in events:
            if self.publish_event(event, poll_timeout=0.0):
                enqueued += 1

        if poll_per_batch >= 0.0:
            self._producer.poll(poll_per_batch)

        return enqueued

    def flush(self, timeout: float = 30.0) -> int:
        """
        Wait for all pending messages to be delivered or expire.

        Parameters:
        -----------
        timeout : float
            Maximum seconds to block waiting for message delivery.

        Returns:
        --------
        int
            Number of messages still in queue (0 indicates all messages processed).
        """
        logger.debug("Flushing TelemetryProducer (timeout=%.1fs)...", timeout)
        remaining = self._producer.flush(timeout)
        if remaining > 0:
            logger.warning("TelemetryProducer flush timed out with %d messages still in flight.", remaining)
        else:
            logger.debug("TelemetryProducer flush completed successfully (0 pending).")
        return remaining

    def close(self, timeout: float = 30.0) -> Dict[str, Any]:
        """
        Gracefully shut down the producer, flushing all outstanding messages.

        Parameters:
        -----------
        timeout : float
            Maximum seconds to block waiting for pending deliveries.

        Returns:
        --------
        Dict[str, Any]
            Final producer delivery metrics summary.
        """
        if self._is_closed:
            return self.metrics.to_dict()

        logger.info("Closing TelemetryProducer...")
        self.flush(timeout=timeout)
        self._is_closed = True
        summary = self.metrics.to_dict()
        logger.info("TelemetryProducer closed. Final summary: %s", summary)
        return summary

    def get_metrics(self) -> Dict[str, Any]:
        """Return snapshot of current delivery metrics."""
        return self.metrics.to_dict()

    def __enter__(self) -> "TelemetryProducer":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

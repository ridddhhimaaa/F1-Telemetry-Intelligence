"""Kafka and Streaming Operations API routes."""

from typing import List, Dict, Any
from fastapi import APIRouter
from sqlalchemy import text
from src.database.connection import get_engine
from src.streaming.config import KafkaSettings
from src.streaming.connection import is_kafka_available, get_topic_metadata
from src.api.schemas import (
    StreamingPipelineHealthResponse,
    StreamingDriverDistributionItem,
)

router = APIRouter(prefix="/streaming", tags=["Streaming Intelligence"])


@router.get("/overview")
def get_streaming_overview() -> Dict[str, Any]:
    settings = KafkaSettings()
    kafka_online = is_kafka_available(settings)
    topic_meta = None
    if kafka_online:
        try:
            topic_meta = get_topic_metadata(topic_name=settings.topic_name, settings=settings)
        except Exception:
            topic_meta = None

    engine = get_engine()
    health_rows = []
    try:
        with engine.connect() as conn:
            res = conn.execute(text("SELECT * FROM analytics.v_streaming_pipeline_health;")).mappings().fetchall()
            health_rows = [dict(r) for r in res]
    except Exception:
        health_rows = []

    return {
        "kafka_broker": {
            "bootstrap_servers": settings.bootstrap_servers,
            "status": "ONLINE" if kafka_online else "OFFLINE",
            "cluster_mode": "KRaft (Apache Kafka 3.8.0)",
            "topic": settings.topic_name,
            "topic_metadata": topic_meta,
        },
        "spark_structured_streaming": {
            "checkpoint_directory": "data/streaming_checkpoints/phase_8_4",
            "watermark_delay": "10 seconds",
            "trigger_mode": "ProcessingTime (micro-batch)",
            "idempotent_recovery": "ENABLED (Event-ID SHA-256 deduplication)",
        },
        "pipeline_health": health_rows,
        "streaming_nature": (
            "HISTORICAL TELEMETRY REPLAY: Events are read from canonical datasets and published to Kafka "
            "with accelerated timing pacing to simulate live race telemetry. It is not an active FIA live broadcast."
        ),
    }


@router.get("/driver-distribution", response_model=List[StreamingDriverDistributionItem])
def get_streaming_driver_distribution():
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        return []
    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_streaming_driver_event_distribution ORDER BY streaming_record_count DESC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/batch-history")
def get_batch_history(limit: int = 25) -> List[Dict[str, Any]]:
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        return []
    with engine.connect() as conn:
        res = conn.execute(
            text("""
                SELECT 
                    batch_id,
                    query_name,
                    records_received,
                    records_inserted,
                    records_duplicate,
                    duplicate_rate_pct,
                    batch_duration_ms,
                    throughput_records_per_sec,
                    processing_status,
                    has_error,
                    batch_started_at,
                    batch_completed_at
                FROM analytics.fact_streaming_operations
                ORDER BY batch_id ASC
                LIMIT :limit;
            """),
            {"limit": limit},
        ).mappings().fetchall()
        return [dict(r) for r in res]

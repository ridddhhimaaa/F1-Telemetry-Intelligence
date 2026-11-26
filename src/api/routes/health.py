"""Health check endpoint."""

from datetime import datetime, timezone
from fastapi import APIRouter
from sqlalchemy import text
from src.database.connection import get_engine, is_postgres_available
from src.streaming.config import KafkaSettings
from src.streaming.connection import is_kafka_available
from src.api.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("", response_model=HealthStatus)
def get_health():
    db_connected = False
    if is_postgres_available():
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1;"))
                db_connected = True
        except Exception:
            db_connected = False

    kafka_connected = False
    try:
        settings = KafkaSettings()
        kafka_connected = is_kafka_available(settings)
    except Exception:
        kafka_connected = False

    overall_status = "healthy" if db_connected else "degraded"

    return HealthStatus(
        status=overall_status,
        database_connected=db_connected,
        kafka_connected=kafka_connected,
        version="1.0.0",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

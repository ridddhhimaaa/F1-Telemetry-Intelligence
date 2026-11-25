"""
F1 Telemetry Intelligence: Persistent Storage & Idempotent Database Sink
Phase 8.4: Relational Persistence, Audit Logging, Fault Tolerance, and Reconciled Aggregations
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, IntegerType, LongType, StringType, TimestampType

logger = logging.getLogger(__name__)


@dataclass
class BatchProcessingResult:
    """Audit and reconciliation metrics for a processed micro-batch."""
    query_name: str
    batch_id: int
    started_at: datetime
    completed_at: Optional[datetime]
    records_received: int
    records_inserted: int
    records_updated: int
    records_rejected: int
    records_duplicate: int
    status: str
    error_message: Optional[str] = None


class PostgresStreamingSink:
    """
    Production-minded persistent streaming sink for PostgreSQL.
    
    Provides:
    - Micro-batch processing via Spark foreachBatch without collecting to driver
    - Staging-table mediated idempotent upserts (ON CONFLICT (event_id) DO NOTHING)
    - Reconciled persistent driver and lap aggregations
    - Atomic transactional batch auditing (streaming.streaming_batch_audit)
    - Bounded retries with exponential backoff for transient failures
    """

    def __init__(
        self,
        spark_session: Any,
        jdbc_url: Optional[str] = None,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
        schema: str = "streaming",
        max_retries: int = 3,
        backoff_sec: float = 1.0,
        ensure_schema: bool = True,
    ) -> None:
        self.spark = spark_session
        self.schema = schema
        self.max_retries = max_retries
        self.backoff_sec = backoff_sec

        # Resolve connection credentials
        host = os.getenv("DB_HOST", "localhost")
        port = os.getenv("DB_PORT", "5432")
        database = os.getenv("DB_NAME", "f1_telemetry")
        self.user = db_user or os.getenv("DB_USER", "postgres")
        self.password = db_password or os.getenv("DB_PASSWORD", "postgres")
        self.jdbc_url = jdbc_url or f"jdbc:postgresql://{host}:{port}/{database}"

        # Test and ensure target schema and tables exist
        if ensure_schema:
            self.ensure_tables_exist()

    def _get_jvm_connection(self) -> Any:
        """Create a new JVM JDBC connection for transactional control."""
        jvm = self.spark._jvm
        return jvm.java.sql.DriverManager.getConnection(self.jdbc_url, self.user, self.password)

    def ensure_tables_exist(self) -> None:
        """Provision streaming schema and tables if not already present."""
        conn = None
        stmt = None
        try:
            conn = self._get_jvm_connection()
            stmt = conn.createStatement()

            # Create schema
            stmt.execute(f"CREATE SCHEMA IF NOT EXISTS {self.schema};")

            # Create telemetry_events table
            stmt.execute(f"""
            CREATE TABLE IF NOT EXISTS {self.schema}.telemetry_events (
                event_id VARCHAR(64) PRIMARY KEY,
                race_id VARCHAR(64) NOT NULL,
                event_timestamp TIMESTAMPTZ NOT NULL,
                driver_id VARCHAR(10) NOT NULL,
                lap_number INTEGER NOT NULL,
                time_seconds DOUBLE PRECISION,
                distance_m DOUBLE PRECISION,
                speed_kmh DOUBLE PRECISION NOT NULL,
                throttle_pct DOUBLE PRECISION NOT NULL,
                is_braking INTEGER,
                rpm INTEGER,
                gear INTEGER,
                drs INTEGER,
                lap_classification VARCHAR(32),
                x_m DOUBLE PRECISION,
                y_m DOUBLE PRECISION,
                accel_longitudinal_mps2 DOUBLE PRECISION,
                g_longitudinal DOUBLE PRECISION,
                g_lateral DOUBLE PRECISION,
                g_combined DOUBLE PRECISION,
                kafka_topic VARCHAR(64),
                kafka_partition INTEGER,
                kafka_offset BIGINT,
                processed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # Create indices
            stmt.execute(f"CREATE INDEX IF NOT EXISTS idx_{self.schema}_ev_driver ON {self.schema}.telemetry_events (driver_id);")
            stmt.execute(f"CREATE INDEX IF NOT EXISTS idx_{self.schema}_ev_ts ON {self.schema}.telemetry_events (event_timestamp);")
            stmt.execute(f"CREATE INDEX IF NOT EXISTS idx_{self.schema}_ev_race ON {self.schema}.telemetry_events (race_id);")
            stmt.execute(f"CREATE INDEX IF NOT EXISTS idx_{self.schema}_ev_dl ON {self.schema}.telemetry_events (driver_id, lap_number);")

            # Create driver_telemetry_metrics table
            stmt.execute(f"""
            CREATE TABLE IF NOT EXISTS {self.schema}.driver_telemetry_metrics (
                race_id VARCHAR(64) NOT NULL,
                driver_id VARCHAR(10) NOT NULL,
                sample_count BIGINT NOT NULL,
                avg_speed_kmh DOUBLE PRECISION NOT NULL,
                max_speed_kmh DOUBLE PRECISION NOT NULL,
                avg_throttle_pct DOUBLE PRECISION NOT NULL,
                brake_sample_count BIGINT NOT NULL,
                last_event_timestamp TIMESTAMPTZ,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (race_id, driver_id)
            );
            """)

            # Create lap_telemetry_metrics table
            stmt.execute(f"""
            CREATE TABLE IF NOT EXISTS {self.schema}.lap_telemetry_metrics (
                race_id VARCHAR(64) NOT NULL,
                driver_id VARCHAR(10) NOT NULL,
                lap_number INTEGER NOT NULL,
                sample_count BIGINT NOT NULL,
                top_speed_kmh DOUBLE PRECISION NOT NULL,
                avg_lap_speed_kmh DOUBLE PRECISION NOT NULL,
                max_lap_distance_m DOUBLE PRECISION NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (race_id, driver_id, lap_number)
            );
            """)

            # Create streaming_batch_audit table
            stmt.execute(f"""
            CREATE TABLE IF NOT EXISTS {self.schema}.streaming_batch_audit (
                audit_id BIGSERIAL PRIMARY KEY,
                query_name VARCHAR(128) NOT NULL,
                batch_id BIGINT NOT NULL,
                batch_started_at TIMESTAMPTZ NOT NULL,
                batch_completed_at TIMESTAMPTZ,
                records_received BIGINT NOT NULL DEFAULT 0,
                records_inserted BIGINT NOT NULL DEFAULT 0,
                records_updated BIGINT NOT NULL DEFAULT 0,
                records_rejected BIGINT NOT NULL DEFAULT 0,
                records_duplicate BIGINT NOT NULL DEFAULT 0,
                processing_status VARCHAR(32) NOT NULL,
                error_message TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT uq_{self.schema}_audit_query_batch UNIQUE (query_name, batch_id)
            );
            """)

            logger.info("Persistent streaming schema '%s' and tables validated.", self.schema)
        finally:
            if stmt is not None:
                stmt.close()
            if conn is not None:
                conn.close()

    def process_micro_batch(
        self,
        batch_df: DataFrame,
        batch_id: int,
        query_name: str = "f1_telemetry_persist",
    ) -> BatchProcessingResult:
        """
        Process a single streaming micro-batch with transactional guarantees and idempotent upserts.
        
        Parameters:
        -----------
        batch_df : DataFrame
            Micro-batch DataFrame from Spark Structured Streaming.
        batch_id : int
            Monotonically increasing micro-batch identifier.
        query_name : str
            Unique streaming query identifier.

        Returns:
        --------
        BatchProcessingResult
            Structured accounting of records received, inserted, duplicated, and rejected.
        """
        started_at = datetime.now(timezone.utc)
        clean_qname = re.sub(r"[^a-zA-Z0-9_]", "_", query_name)
        stage_table = f"{self.schema}._stage_{clean_qname}_{batch_id}"

        # 1. Handle empty batch
        if batch_df.isEmpty():
            logger.debug("Batch %d for query '%s' is empty; recording zero-count audit.", batch_id, query_name)
            self._record_audit_status(
                query_name=query_name,
                batch_id=batch_id,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                records_received=0,
                records_inserted=0,
                records_updated=0,
                records_rejected=0,
                records_duplicate=0,
                status="SUCCESS",
            )
            return BatchProcessingResult(
                query_name=query_name,
                batch_id=batch_id,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                records_received=0,
                records_inserted=0,
                records_updated=0,
                records_rejected=0,
                records_duplicate=0,
                status="SUCCESS",
            )

        records_received = batch_df.count()

        # 2. Validation & Boundary Checking
        from src.streaming.streaming_transformations import validate_and_filter_telemetry
        validated_df = validate_and_filter_telemetry(batch_df, filter_invalid=False)

        valid_df = validated_df.filter(F.col("is_valid_telemetry") == True)
        valid_count = valid_df.count()
        records_rejected = records_received - valid_count

        # 3. Deterministic In-Batch Deduplication by event_id
        deduped_df = valid_df.dropDuplicates(["event_id"])
        deduped_count = deduped_df.count()
        in_batch_duplicates = valid_count - deduped_count

        # Select required database columns
        target_cols = [
            "event_id", "race_id", "event_timestamp", "driver_id", "lap_number",
            "time_seconds", "distance_m", "speed_kmh", "throttle_pct", "is_braking",
            "rpm", "gear", "drs", "lap_classification", "x_m", "y_m",
            "accel_longitudinal_mps2", "g_longitudinal", "g_lateral", "g_combined",
            "kafka_topic", "kafka_partition", "kafka_offset",
        ]
        persist_df = deduped_df.select(*[c for c in target_cols if c in deduped_df.columns])

        # Execute write with bounded retries and exponential backoff
        try:
            last_error = None
            for attempt in range(1, self.max_retries + 1):
                try:
                    # Stage DataFrame via Spark JDBC (executors write in parallel, no driver memory collection)
                    (
                        persist_df.write
                        .format("jdbc")
                        .option("url", self.jdbc_url)
                        .option("dbtable", stage_table)
                        .option("user", self.user)
                        .option("password", self.password)
                        .option("driver", "org.postgresql.Driver")
                        .mode("overwrite")
                        .save()
                    )

                    # Execute atomic transactional upsert and aggregation update via JVM JDBC
                    result = self._execute_transactional_upsert(
                        stage_table=stage_table,
                        query_name=query_name,
                        batch_id=batch_id,
                        started_at=started_at,
                        records_received=records_received,
                        deduped_count=deduped_count,
                        records_rejected=records_rejected,
                        in_batch_duplicates=in_batch_duplicates,
                    )
                    return result

                except Exception as exc:
                    last_error = exc
                    logger.warning(
                        "Persistence attempt %d/%d failed for query '%s' batch %d: %s",
                        attempt, self.max_retries, query_name, batch_id, exc
                    )
                    if attempt < self.max_retries:
                        time.sleep(self.backoff_sec * (2 ** (attempt - 1)))

            # Bounded retries exhausted: record failure in audit table and re-raise
            completed_at = datetime.now(timezone.utc)
            error_msg = str(last_error)
            logger.error(
                "Batch %d for query '%s' failed all %d retries: %s",
                batch_id, query_name, self.max_retries, error_msg
            )
            self._record_audit_status(
                query_name=query_name,
                batch_id=batch_id,
                started_at=started_at,
                completed_at=completed_at,
                records_received=records_received,
                records_inserted=0,
                records_updated=0,
                records_rejected=records_rejected,
                records_duplicate=in_batch_duplicates,
                status="FAILED",
                error_message=error_msg,
            )
            raise RuntimeError(f"Micro-batch {batch_id} persistence failed after {self.max_retries} attempts: {error_msg}") from last_error
        finally:
            self._drop_staging_table(stage_table)

    def _drop_staging_table(self, stage_table: str) -> None:
        """Safely drop staging table if it exists."""
        conn = None
        stmt = None
        try:
            conn = self._get_jvm_connection()
            stmt = conn.createStatement()
            stmt.execute(f"DROP TABLE IF EXISTS {stage_table};")
        except Exception:
            pass
        finally:
            if stmt is not None:
                stmt.close()
            if conn is not None:
                conn.close()

    def _execute_transactional_upsert(
        self,
        stage_table: str,
        query_name: str,
        batch_id: int,
        started_at: datetime,
        records_received: int,
        deduped_count: int,
        records_rejected: int,
        in_batch_duplicates: int,
    ) -> BatchProcessingResult:
        """Execute atomic upsert, aggregation updates, and audit finalization in one transaction."""
        conn = None
        stmt = None
        try:
            conn = self._get_jvm_connection()
            conn.setAutoCommit(False)
            stmt = conn.createStatement()

            # 1. Record / update audit as IN_PROGRESS
            ts_str = started_at.isoformat()
            stmt.execute(f"""
            INSERT INTO {self.schema}.streaming_batch_audit (
                query_name, batch_id, batch_started_at, records_received,
                records_rejected, processing_status
            ) VALUES (
                '{query_name}', {batch_id}, '{ts_str}', {records_received},
                {records_rejected}, 'IN_PROGRESS'
            ) ON CONFLICT (query_name, batch_id) DO UPDATE SET
                batch_started_at = EXCLUDED.batch_started_at,
                records_received = EXCLUDED.records_received,
                records_rejected = EXCLUDED.records_rejected,
                processing_status = 'IN_PROGRESS',
                error_message = NULL;
            """)

            # 2. Idempotent upsert into telemetry_events
            upsert_sql = f"""
            WITH inserted AS (
                INSERT INTO {self.schema}.telemetry_events (
                    event_id, race_id, event_timestamp, driver_id, lap_number,
                    time_seconds, distance_m, speed_kmh, throttle_pct, is_braking,
                    rpm, gear, drs, lap_classification, x_m, y_m,
                    accel_longitudinal_mps2, g_longitudinal, g_lateral, g_combined,
                    kafka_topic, kafka_partition, kafka_offset, processed_at
                )
                SELECT
                    event_id, race_id, event_timestamp, driver_id, lap_number,
                    time_seconds, distance_m, speed_kmh, throttle_pct, is_braking,
                    rpm, gear, drs, lap_classification, x_m, y_m,
                    accel_longitudinal_mps2, g_longitudinal, g_lateral, g_combined,
                    kafka_topic, kafka_partition, kafka_offset, CURRENT_TIMESTAMP
                FROM {stage_table}
                ON CONFLICT (event_id) DO NOTHING
                RETURNING event_id
            )
            SELECT COUNT(*) FROM inserted;
            """
            rs = stmt.executeQuery(upsert_sql)
            rs.next()
            records_inserted = rs.getLong(1)
            rs.close()

            cross_batch_duplicates = deduped_count - records_inserted
            total_duplicates = in_batch_duplicates + cross_batch_duplicates

            # 3. Synchronize Driver Aggregations (reconciled over persisted telemetry for affected drivers)
            stmt.execute(f"""
            INSERT INTO {self.schema}.driver_telemetry_metrics (
                race_id, driver_id, sample_count, avg_speed_kmh, max_speed_kmh,
                avg_throttle_pct, brake_sample_count, last_event_timestamp, updated_at
            )
            SELECT
                race_id,
                driver_id,
                COUNT(*),
                ROUND(AVG(speed_kmh)::numeric, 2),
                ROUND(MAX(speed_kmh)::numeric, 2),
                ROUND(AVG(throttle_pct)::numeric, 2),
                COUNT(*) FILTER (WHERE is_braking = 1),
                MAX(event_timestamp),
                CURRENT_TIMESTAMP
            FROM {self.schema}.telemetry_events
            WHERE driver_id IN (SELECT DISTINCT driver_id FROM {stage_table})
            GROUP BY race_id, driver_id
            ON CONFLICT (race_id, driver_id) DO UPDATE SET
                sample_count = EXCLUDED.sample_count,
                avg_speed_kmh = EXCLUDED.avg_speed_kmh,
                max_speed_kmh = EXCLUDED.max_speed_kmh,
                avg_throttle_pct = EXCLUDED.avg_throttle_pct,
                brake_sample_count = EXCLUDED.brake_sample_count,
                last_event_timestamp = EXCLUDED.last_event_timestamp,
                updated_at = CURRENT_TIMESTAMP;
            """)

            # 4. Synchronize Lap Aggregations (reconciled over persisted telemetry for affected driver-laps)
            stmt.execute(f"""
            INSERT INTO {self.schema}.lap_telemetry_metrics (
                race_id, driver_id, lap_number, sample_count, top_speed_kmh,
                avg_lap_speed_kmh, max_lap_distance_m, updated_at
            )
            SELECT
                race_id,
                driver_id,
                lap_number,
                COUNT(*),
                ROUND(MAX(speed_kmh)::numeric, 2),
                ROUND(AVG(speed_kmh)::numeric, 2),
                ROUND(MAX(distance_m)::numeric, 2),
                CURRENT_TIMESTAMP
            FROM {self.schema}.telemetry_events
            WHERE (race_id, driver_id, lap_number) IN (
                SELECT DISTINCT race_id, driver_id, lap_number FROM {stage_table}
            )
            GROUP BY race_id, driver_id, lap_number
            ON CONFLICT (race_id, driver_id, lap_number) DO UPDATE SET
                sample_count = EXCLUDED.sample_count,
                top_speed_kmh = EXCLUDED.top_speed_kmh,
                avg_lap_speed_kmh = EXCLUDED.avg_lap_speed_kmh,
                max_lap_distance_m = EXCLUDED.max_lap_distance_m,
                updated_at = CURRENT_TIMESTAMP;
            """)

            # 5. Drop Staging Table
            stmt.execute(f"DROP TABLE IF EXISTS {stage_table};")

            # 6. Finalize Batch Audit as SUCCESS
            completed_at = datetime.now(timezone.utc)
            comp_str = completed_at.isoformat()
            stmt.execute(f"""
            UPDATE {self.schema}.streaming_batch_audit
            SET batch_completed_at = '{comp_str}',
                records_inserted = {records_inserted},
                records_updated = 0,
                records_duplicate = {total_duplicates},
                processing_status = 'SUCCESS',
                error_message = NULL
            WHERE query_name = '{query_name}' AND batch_id = {batch_id};
            """)

            conn.commit()
            logger.info(
                "Batch %d committed: received=%d, inserted=%d, duplicates=%d, rejected=%d",
                batch_id, records_received, records_inserted, total_duplicates, records_rejected
            )
            return BatchProcessingResult(
                query_name=query_name,
                batch_id=batch_id,
                started_at=started_at,
                completed_at=completed_at,
                records_received=records_received,
                records_inserted=records_inserted,
                records_updated=0,
                records_rejected=records_rejected,
                records_duplicate=total_duplicates,
                status="SUCCESS",
            )
        except Exception:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception as rb_err:
                    logger.warning("Rollback encountered error: %s", rb_err)
            raise
        finally:
            if stmt is not None:
                stmt.close()
            if conn is not None:
                conn.close()

    def _record_audit_status(
        self,
        query_name: str,
        batch_id: int,
        started_at: datetime,
        completed_at: datetime,
        records_received: int,
        records_inserted: int,
        records_updated: int,
        records_rejected: int,
        records_duplicate: int,
        status: str,
        error_message: Optional[str] = None,
    ) -> None:
        """Standalone audit status writer for empty or terminal batches."""
        conn = None
        stmt = None
        try:
            conn = self._get_jvm_connection()
            stmt = conn.createStatement()
            start_str = started_at.isoformat()
            comp_str = completed_at.isoformat()
            clean_err = error_message.replace("'", "''") if error_message else None
            err_literal = f"'{clean_err}'" if clean_err else "NULL"
            stmt.execute(f"""
            INSERT INTO {self.schema}.streaming_batch_audit (
                query_name, batch_id, batch_started_at, batch_completed_at,
                records_received, records_inserted, records_updated,
                records_rejected, records_duplicate, processing_status, error_message
            ) VALUES (
                '{query_name}', {batch_id}, '{start_str}', '{comp_str}',
                {records_received}, {records_inserted}, {records_updated},
                {records_rejected}, {records_duplicate}, '{status}', {err_literal}
            ) ON CONFLICT (query_name, batch_id) DO UPDATE SET
                batch_completed_at = EXCLUDED.batch_completed_at,
                records_inserted = EXCLUDED.records_inserted,
                records_updated = EXCLUDED.records_updated,
                records_rejected = EXCLUDED.records_rejected,
                records_duplicate = EXCLUDED.records_duplicate,
                processing_status = EXCLUDED.processing_status,
                error_message = EXCLUDED.error_message;
            """)
        except Exception as e:
            logger.warning("Failed to record batch audit status: %s", e)
        finally:
            if stmt is not None:
                stmt.close()
            if conn is not None:
                conn.close()

    def get_audit_records(self, query_name: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Query audit log entries."""
        conn = None
        stmt = None
        results = []
        try:
            conn = self._get_jvm_connection()
            stmt = conn.createStatement()
            filter_clause = f"WHERE query_name = '{query_name}'" if query_name else ""
            sql = f"""
            SELECT query_name, batch_id, batch_started_at, batch_completed_at,
                   records_received, records_inserted, records_updated, records_rejected,
                   records_duplicate, processing_status, error_message
            FROM {self.schema}.streaming_batch_audit
            {filter_clause}
            ORDER BY batch_id DESC
            LIMIT {limit};
            """
            rs = stmt.executeQuery(sql)
            while rs.next():
                results.append({
                    "query_name": rs.getString("query_name"),
                    "batch_id": rs.getLong("batch_id"),
                    "batch_started_at": str(rs.getTimestamp("batch_started_at")),
                    "batch_completed_at": str(rs.getTimestamp("batch_completed_at")),
                    "records_received": rs.getLong("records_received"),
                    "records_inserted": rs.getLong("records_inserted"),
                    "records_updated": rs.getLong("records_updated"),
                    "records_rejected": rs.getLong("records_rejected"),
                    "records_duplicate": rs.getLong("records_duplicate"),
                    "processing_status": rs.getString("processing_status"),
                    "error_message": rs.getString("error_message"),
                })
            rs.close()
        finally:
            if stmt is not None:
                stmt.close()
            if conn is not None:
                conn.close()
        return results

"""
F1 Telemetry Intelligence: Streaming CLI Utility
Phase 8.2: Command-Line Interface for Broker Health, Topic Inspection, and Historical Replay
"""

import argparse
import json
import logging
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional

from src.streaming.config import KafkaSettings
from src.streaming.connection import get_topic_metadata, is_kafka_available

DEFAULT_SOURCE_PATH = Path("data/processed/telemetry_features.parquet")

logger = logging.getLogger("src.streaming.cli")


def setup_cli_logging(log_level: str = "INFO") -> None:
    """Configure unified CLI logging format."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def cmd_health(settings: KafkaSettings) -> int:
    """Check Kafka broker availability."""
    print("=" * 60)
    print(" F1 TELEMETRY STREAMING: KAFKA HEALTH CHECK")
    print("=" * 60)
    print(f"Target Bootstrap Servers: {settings.bootstrap_servers}")
    print(f"Target Telemetry Topic : {settings.topic_name}")
    print("Probing broker connection...")

    available = is_kafka_available(settings, timeout_sec=3.0)
    if available:
        print("[SUCCESS] Kafka broker is ONLINE and responding to metadata requests.")
        return 0
    else:
        print("[FAILURE] Kafka broker is OFFLINE or unreachable at configured address.")
        return 1


def cmd_topic_info(settings: KafkaSettings, topic: Optional[str] = None) -> int:
    """Inspect topic partitions, leadership, and ISR topology."""
    topic_name = topic or settings.topic_name
    print("=" * 60)
    print(f" F1 TELEMETRY TOPIC METADATA: {topic_name}")
    print("=" * 60)

    meta = get_topic_metadata(topic_name, settings)
    if meta is None:
        print(f"[ERROR] Topic '{topic_name}' does not exist on broker {settings.bootstrap_servers}.")
        return 1

    print(f"Topic Name        : {meta['topic']}")
    print(f"Partition Count   : {meta['partition_count']}")
    print(f"Replication Factor: {meta['replication_factor']}")
    print("\nPartitions Topology:")
    for pid, pdata in meta["partitions"].items():
        print(f"  Partition {pid:2d} | Leader: {pdata['leader']} | Replicas: {pdata['replicas']} | ISRs: {pdata['isrs']}")
    print("=" * 60)
    return 0


def cmd_replay(args: argparse.Namespace, settings: KafkaSettings) -> int:
    """Execute historical telemetry replay."""
    print("=" * 60)
    print(f" F1 TELEMETRY: HISTORICAL STREAMING REPLAY ({args.mode.upper()})")
    print("=" * 60)

    source_path = Path(args.source)
    if not source_path.exists():
        print(f"[ERROR] Source Parquet file not found: {source_path}")
        return 1

    drivers = [d.strip().upper() for d in args.drivers.split(",")] if args.drivers else None

    print(f"Source Parquet    : {source_path}")
    print(f"Replay Mode       : {args.mode}")
    print(f"Speed Multiplier  : {args.speed}x")
    print(f"Batch Size        : {args.batch_size}")
    print(f"Max Records Cap   : {args.max_records or 'ALL'}")
    print(f"Driver Filter     : {drivers or 'ALL DRIVERS'}")
    print("-" * 60)

    # Pre-flight broker check
    if not is_kafka_available(settings):
        print("[ERROR] Cannot initiate replay: Kafka broker is offline.")
        return 1

    from src.streaming.producer import TelemetryProducer
    from src.streaming.replay import HistoricalTelemetryReplay

    producer = TelemetryProducer(settings=settings)
    replay_engine = HistoricalTelemetryReplay(source_path=source_path, producer=producer, settings=settings)

    try:
        report = replay_engine.run_replay(
            mode=args.mode,
            speed_multiplier=args.speed,
            batch_size=args.batch_size,
            max_records=args.max_records,
            drivers=drivers,
        )
    except KeyboardInterrupt:
        print("\n[WARNING] Replay interrupted by user. Flushing producer buffer...")
        replay_engine.stop()
        producer.flush(timeout=10.0)
        return 130
    finally:
        producer.close(timeout=15.0)

    print("\n" + "=" * 60)
    print(" REPLAY SUMMARY & RECONCILIATION REPORT")
    print("=" * 60)
    print(f"Source Records Considered : {report.records_considered:,}")
    print(f"Successfully Published     : {report.published_records:,}")
    print(f"Validation Rejected        : {report.rejected_records:,}")
    print(f"Delivery Failures          : {report.failed_deliveries:,}")
    print(f"In-Flight Remaining        : {report.in_flight_remaining:,}")
    print(f"Duration                   : {report.duration_seconds:.2f} seconds")
    print(f"Average Throughput         : {report.throughput_eps:.1f} events/sec")
    print(f"Reconciliation Check       : {'PASS (100% Accounted)' if report.is_reconciled else 'FAIL'}")
    
    if report.rejection_reasons:
        print("\nRejection Breakdown:")
        for rsn, cnt in report.rejection_reasons.items():
            print(f"  - {rsn}: {cnt}")

    print("=" * 60)
    return 0 if (report.is_reconciled and report.failed_deliveries == 0) else 1


def cmd_stream(args: argparse.Namespace, settings: KafkaSettings) -> int:
    """Execute Spark Structured Streaming consumer."""
    print("=" * 60)
    print(" F1 TELEMETRY SPARK STRUCTURED STREAMING CONSUMER")
    print("=" * 60)
    print(f"Broker Address          : {settings.bootstrap_servers}")
    target_topic = args.topic or settings.topic_name
    print(f"Target Topic            : {target_topic}")
    print(f"Execution Mode          : {args.mode}")
    print(f"Trigger Interval        : {args.trigger_interval}")
    print(f"Event-Time Watermark    : {args.watermark}")
    print(f"Starting Offsets        : {args.starting_offsets}")
    if args.max_offsets_per_trigger:
        print(f"Max Offsets/Trigger     : {args.max_offsets_per_trigger}")
    if args.duration:
        print(f"Execution Duration      : {args.duration}s")
    print("-" * 60)

    # Pre-flight broker check
    if not is_kafka_available(settings):
        print("[ERROR] Cannot initiate stream: Kafka broker is offline.")
        return 1

    try:
        from src.streaming.spark_consumer import SparkTelemetryConsumer
    except ImportError as e:
        spark_python = Path(r"C:\Spark\spark-env\Scripts\python.exe")
        if spark_python.exists() and sys.executable.lower() != str(spark_python).lower():
            print(f"[INFO] Delegating to dedicated Spark environment: {spark_python}")
            cmd = [str(spark_python), "-m", "src.streaming.cli"] + sys.argv[1:]
            res = subprocess.run(cmd)
            return res.returncode
        print(f"[ERROR] Failed to import PySpark / Spark streaming consumer: {e}")
        return 1

    consumer = SparkTelemetryConsumer(
        settings=settings,
        checkpoint_dir=args.checkpoint_dir,
        watermark_delay=args.watermark,
        starting_offsets=args.starting_offsets,
        max_offsets_per_trigger=args.max_offsets_per_trigger,
    )

    try:
        print("[INFO] Initializing Spark Structured Streaming query...")
        if args.mode == "console":
            query = consumer.start_console_stream(
                topic=target_topic,
                trigger_interval=args.trigger_interval,
            )
        elif args.mode == "memory":
            query = consumer.start_memory_stream(
                topic=target_topic,
                query_name="f1_telemetry_live",
                trigger_interval=args.trigger_interval,
            )
        elif args.mode == "driver-summary":
            stream_df = consumer.read_kafka_stream(topic=target_topic)
            clean_df = consumer.build_processed_stream(stream_df)
            from src.streaming.streaming_aggregations import aggregate_driver_speed_throttle
            agg_df = aggregate_driver_speed_throttle(clean_df)
            query = (
                agg_df.writeStream
                .format("console")
                .outputMode("complete")
                .trigger(processingTime=args.trigger_interval)
                .option("checkpointLocation", str(consumer.checkpoint_base / "driver_summary"))
                .start()
            )
            consumer.active_queries["driver_summary"] = query
        elif args.mode == "windowed":
            stream_df = consumer.read_kafka_stream(topic=target_topic)
            clean_df = consumer.build_processed_stream(stream_df)
            from src.streaming.streaming_aggregations import aggregate_windowed_driver_telemetry
            agg_df = aggregate_windowed_driver_telemetry(clean_df, window_duration="30 seconds", slide_duration="10 seconds")
            query = (
                agg_df.writeStream
                .format("console")
                .outputMode("update")
                .trigger(processingTime=args.trigger_interval)
                .option("checkpointLocation", str(consumer.checkpoint_base / "windowed"))
                .start()
            )
            consumer.active_queries["windowed"] = query
        else:
            print(f"[ERROR] Unsupported stream mode: {args.mode}")
            return 1

        print(f"[INFO] Streaming query started: id={query.id}, name={query.name or 'console'}")
        if args.duration:
            print(f"[INFO] Running for {args.duration} seconds...")
            query.awaitTermination(timeout=args.duration)
            print("[INFO] Duration elapsed. Stopping streaming query gracefully...")
            query.stop()
        else:
            print("[INFO] Streaming query running. Press Ctrl+C to terminate...")
            query.awaitTermination()

    except KeyboardInterrupt:
        print("\n[WARNING] Streaming interrupted by user. Stopping queries...")
    except Exception as e:
        print(f"[ERROR] Streaming execution encountered error: {e}")
        return 1
    finally:
        consumer.stop_all_queries()
        consumer.stop_spark_session()

    print("=" * 60)
    print(" STREAMING CONSUMER TERMINATED CLEANLY")
    print("=" * 60)
    return 0


def cmd_stream_persist(args: argparse.Namespace, settings: KafkaSettings, recover_mode: bool = False) -> int:
    """Execute persistent Spark Structured Streaming pipeline writing to PostgreSQL."""
    title = "F1 TELEMETRY PERSISTENT STREAMING (RECOVERY MODE)" if recover_mode else "F1 TELEMETRY PERSISTENT STREAMING PIPELINE"
    print("=" * 60)
    print(f" {title}")
    print("=" * 60)
    print(f"Broker Address          : {settings.bootstrap_servers}")
    target_topic = args.topic or settings.topic_name
    print(f"Target Topic            : {target_topic}")
    print(f"Query Identifier        : {args.query_name}")
    print(f"Trigger Interval        : {args.trigger_interval}")
    starting_offsets = getattr(args, "starting_offsets", "earliest")
    print(f"Starting Offsets        : {starting_offsets}")
    if args.max_offsets_per_trigger:
        print(f"Max Offsets/Trigger     : {args.max_offsets_per_trigger}")
    if args.duration:
        print(f"Execution Duration      : {args.duration}s")
    print("-" * 60)

    # Pre-flight broker check
    if not is_kafka_available(settings):
        print("[ERROR] Cannot initiate persistent stream: Kafka broker is offline.")
        return 1

    try:
        from src.streaming.spark_consumer import SparkTelemetryConsumer
    except ImportError as e:
        spark_python = Path(r"C:\Spark\spark-env\Scripts\python.exe")
        if spark_python.exists() and sys.executable.lower() != str(spark_python).lower():
            print(f"[INFO] Delegating to dedicated Spark environment: {spark_python}")
            cmd = [str(spark_python), "-m", "src.streaming.cli"] + sys.argv[1:]
            res = subprocess.run(cmd)
            return res.returncode
        print(f"[ERROR] Failed to import PySpark / Spark streaming consumer: {e}")
        return 1

    consumer = SparkTelemetryConsumer(
        settings=settings,
        checkpoint_dir=Path(args.checkpoint_dir) if args.checkpoint_dir else None,
        starting_offsets=starting_offsets,
        max_offsets_per_trigger=args.max_offsets_per_trigger,
    )

    try:
        print("[INFO] Initializing persistent stream to PostgreSQL...")
        query = consumer.start_persistent_stream(
            topic=target_topic,
            query_name=args.query_name,
            trigger_interval=args.trigger_interval,
            checkpoint_dir=Path(args.checkpoint_dir) if args.checkpoint_dir else None,
            fail_if_checkpoint_missing=recover_mode,
        )
        print(f"[INFO] Query started (id={query.id}, runId={query.runId})")
        if args.duration:
            print(f"[INFO] Running for {args.duration} seconds...")
            query.awaitTermination(timeout=args.duration)
            print("[INFO] Execution duration elapsed. Stopping query gracefully...")
            query.stop()
        else:
            print("[INFO] Streaming query running. Press Ctrl+C to stop...")
            query.awaitTermination()

    except FileNotFoundError as fnf:
        print(f"[ERROR] Recovery verification failed: {fnf}")
        return 1
    except KeyboardInterrupt:
        print("\n[WARNING] Streaming interrupted by user.")
    except Exception as exc:
        print(f"[ERROR] Persistent streaming error: {exc}")
        return 1
    finally:
        consumer.stop_all_queries()
        consumer.stop_spark_session()

    print("=" * 60)
    print(" PERSISTENT STREAMING TERMINATED CLEANLY")
    print("=" * 60)
    return 0


def cmd_stream_status(args: argparse.Namespace, settings: KafkaSettings) -> int:
    """Inspect checkpoint directory and query state."""
    print("=" * 60)
    print(" F1 TELEMETRY STREAMING CHECKPOINT & QUERY STATUS")
    print("=" * 60)
    root = Path(args.checkpoint_dir or "data/streaming_checkpoints/phase_8_4")
    query_dir = root / args.query_name if args.query_name else root
    print(f"Target Path: {query_dir.resolve()}")
    print("-" * 60)

    if not query_dir.exists():
        print(f"[WARNING] Checkpoint directory does not exist: {query_dir}")
        return 0

    queries = [query_dir] if (query_dir / "offsets").exists() else [d for d in query_dir.iterdir() if d.is_dir() and (d / "offsets").exists()]
    if not queries:
        print(f"No checkpointed queries discovered under {query_dir}")
        return 0

    for q in queries:
        print(f"\nQuery: {q.name}")
        metadata_file = q / "metadata"
        if metadata_file.exists():
            print(f"  - Metadata       : {metadata_file.read_text(encoding='utf-8').strip()}")
        offsets_dir = q / "offsets"
        commits_dir = q / "commits"
        offset_batches = sorted([int(p.name) for p in offsets_dir.iterdir() if p.name.isdigit()]) if offsets_dir.exists() else []
        commit_batches = sorted([int(p.name) for p in commits_dir.iterdir() if p.name.isdigit()]) if commits_dir.exists() else []
        print(f"  - Committed Batches : {len(commit_batches)} (latest: {commit_batches[-1] if commit_batches else 'none'})")
        print(f"  - Offset Batches    : {len(offset_batches)} (latest: {offset_batches[-1] if offset_batches else 'none'})")

        if commit_batches:
            latest_commit = commits_dir / str(commit_batches[-1])
            if latest_commit.exists():
                lines = [line.strip() for line in latest_commit.read_text(encoding='utf-8').splitlines() if line.strip()]
                print(f"  - Latest Commit Log : {lines[:2]}")

    print("=" * 60)
    return 0


def cmd_stream_audit(args: argparse.Namespace, settings: KafkaSettings) -> int:
    """Display batch audit records and database storage totals."""
    print("=" * 60)
    print(" F1 TELEMETRY STREAMING DATABASE AUDIT & RECONCILIATION")
    print("=" * 60)

    from src.database.connection import get_engine, text
    engine = get_engine()

    with engine.connect() as conn:
        # Check streaming tables
        tables = conn.execute(text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'streaming' ORDER BY table_name")).fetchall()
        print(f"Streaming Schema Tables: {[t[0] for t in tables]}")
        print("-" * 60)

        # Totals
        ev_cnt = conn.execute(text("SELECT count(*) FROM streaming.telemetry_events")).scalar() or 0
        drv_cnt = conn.execute(text("SELECT count(*) FROM streaming.driver_telemetry_metrics")).scalar() or 0
        lap_cnt = conn.execute(text("SELECT count(*) FROM streaming.lap_telemetry_metrics")).scalar() or 0
        audit_cnt = conn.execute(text("SELECT count(*) FROM streaming.streaming_batch_audit")).scalar() or 0

        print(f"Total Persisted Telemetry Events : {ev_cnt:,}")
        print(f"Driver Aggregate Rows             : {drv_cnt:,}")
        print(f"Lap Aggregate Rows                : {lap_cnt:,}")
        print(f"Total Batch Audit Records         : {audit_cnt:,}")
        print("-" * 60)

        # Recent Batch Audits
        filter_sql = f"WHERE query_name = '{args.query_name}'" if args.query_name else ""
        query = f"""
        SELECT query_name, batch_id, batch_started_at, records_received,
               records_inserted, records_duplicate, records_rejected, processing_status
        FROM streaming.streaming_batch_audit
        {filter_sql}
        ORDER BY batch_id DESC
        LIMIT {args.limit};
        """
        rows = conn.execute(text(query)).fetchall()
        if rows:
            print("Recent Micro-Batch Executions:")
            print(f"{'Batch':<8} {'Status':<10} {'Received':<10} {'Inserted':<10} {'Duplicate':<10} {'Rejected':<10} {'Query'}")
            print("-" * 75)
            for r in rows:
                print(f"{r[1]:<8} {r[7]:<10} {r[3]:<10} {r[4]:<10} {r[5]:<10} {r[6]:<10} {r[0]}")
        else:
            print("No batch audit records found.")

    print("=" * 60)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m src.streaming.cli",
        description="F1 Telemetry Streaming Infrastructure CLI Utility",
    )
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"], help="Logging verbosity")
    subparsers = parser.add_subparsers(dest="subcommand", required=True, help="Streaming subcommand")

    # health
    subparsers.add_parser("health", help="Check Kafka broker availability and network connectivity")

    # topic-info
    topic_parser = subparsers.add_parser("topic-info", help="Inspect topic partition and replica metadata")
    topic_parser.add_argument("--topic", default=None, help="Target topic (defaults to KAFKA_TOPIC_TELEMETRY)")

    # replay
    replay_parser = subparsers.add_parser("replay", help="Execute historical telemetry replay")
    replay_parser.add_argument("--mode", default="accelerated", choices=["accelerated", "realtime"], help="Replay mode")
    replay_parser.add_argument("--speed", type=float, default=1.0, help="Replay speed multiplier for realtime mode (e.g. 10.0)")
    replay_parser.add_argument("--batch-size", type=int, default=500, help="Producer batch size")
    replay_parser.add_argument("--max-records", type=int, default=None, help="Maximum records to replay (for smoke tests)")
    replay_parser.add_argument("--source", default=str(DEFAULT_SOURCE_PATH), help="Path to canonical telemetry Parquet file")
    replay_parser.add_argument("--drivers", default=None, help="Comma-separated driver filter (e.g. VER,HAM,LEC)")

    # stream (Phase 8.3)
    stream_parser = subparsers.add_parser("stream", help="Run Spark Structured Streaming consumer")
    stream_parser.add_argument("--mode", default="console", choices=["console", "memory", "driver-summary", "windowed"], help="Stream sink mode")
    stream_parser.add_argument("--topic", default=None, help="Target Kafka topic (defaults to f1-telemetry)")
    stream_parser.add_argument("--trigger-interval", default="2 seconds", help="Micro-batch trigger interval (e.g. '2 seconds')")
    stream_parser.add_argument("--watermark", default="10 seconds", help="Event-time watermark delay (e.g. '10 seconds')")
    stream_parser.add_argument("--starting-offsets", default="earliest", choices=["earliest", "latest"], help="Kafka starting offsets")
    stream_parser.add_argument("--max-offsets-per-trigger", type=int, default=None, help="Rate limit per trigger micro-batch")
    stream_parser.add_argument("--checkpoint-dir", default=None, help="Base directory for streaming checkpoints")
    stream_parser.add_argument("--duration", type=float, default=None, help="Max run duration in seconds before clean stop")

    # stream-persist (Phase 8.4)
    persist_parser = subparsers.add_parser("stream-persist", help="Run persistent streaming pipeline writing to PostgreSQL")
    persist_parser.add_argument("--query-name", default="f1_telemetry_persistent", help="Unique query name and checkpoint identifier")
    persist_parser.add_argument("--topic", default=None, help="Target Kafka topic (defaults to f1-telemetry)")
    persist_parser.add_argument("--trigger-interval", default="2 seconds", help="Micro-batch trigger interval")
    persist_parser.add_argument("--starting-offsets", default="earliest", choices=["earliest", "latest"], help="Starting offsets for new query")
    persist_parser.add_argument("--max-offsets-per-trigger", type=int, default=None, help="Rate limit per trigger micro-batch")
    persist_parser.add_argument("--checkpoint-dir", default=None, help="Base directory for checkpoints")
    persist_parser.add_argument("--duration", type=float, default=None, help="Max run duration in seconds before clean stop")

    # stream-recover (Phase 8.4)
    recover_parser = subparsers.add_parser("stream-recover", help="Resume an existing checkpointed persistent streaming query")
    recover_parser.add_argument("--query-name", default="f1_telemetry_persistent", help="Target existing query checkpoint to recover")
    recover_parser.add_argument("--topic", default=None, help="Target Kafka topic")
    recover_parser.add_argument("--trigger-interval", default="2 seconds", help="Micro-batch trigger interval")
    recover_parser.add_argument("--max-offsets-per-trigger", type=int, default=None, help="Rate limit per trigger micro-batch")
    recover_parser.add_argument("--checkpoint-dir", default=None, help="Base directory for checkpoints")
    recover_parser.add_argument("--duration", type=float, default=None, help="Max run duration in seconds before clean stop")

    # stream-status (Phase 8.4)
    status_parser = subparsers.add_parser("stream-status", help="Inspect checkpoint directory and query state")
    status_parser.add_argument("--query-name", default=None, help="Target query name (inspects all if omitted)")
    status_parser.add_argument("--checkpoint-dir", default=None, help="Base directory for checkpoints")

    # stream-audit (Phase 8.4)
    audit_parser = subparsers.add_parser("stream-audit", help="Display batch audit records and database storage totals")
    audit_parser.add_argument("--query-name", default=None, help="Filter by query name")
    audit_parser.add_argument("--limit", type=int, default=20, help="Number of recent audit records to display")

    return parser


def main() -> int:
    """CLI Entrypoint."""
    parser = build_parser()
    args = parser.parse_args()
    setup_cli_logging(args.log_level)
    settings = KafkaSettings()

    if args.subcommand == "health":
        return cmd_health(settings)
    elif args.subcommand == "topic-info":
        return cmd_topic_info(settings, topic=args.topic)
    elif args.subcommand == "replay":
        return cmd_replay(args, settings)
    elif args.subcommand == "stream":
        return cmd_stream(args, settings)
    elif args.subcommand == "stream-persist":
        return cmd_stream_persist(args, settings, recover_mode=False)
    elif args.subcommand == "stream-recover":
        return cmd_stream_persist(args, settings, recover_mode=True)
    elif args.subcommand == "stream-status":
        return cmd_stream_status(args, settings)
    elif args.subcommand == "stream-audit":
        return cmd_stream_audit(args, settings)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())

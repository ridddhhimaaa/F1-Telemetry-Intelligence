# Spark Structured Streaming Consumer: Architecture & Operations Guide

## Phase 8.3: Real-Time & Historical Telemetry Stream Processing with Apache Spark

---

## 1. Executive Summary

Phase 8.3 implements an enterprise-grade Apache Spark Structured Streaming consumer pipeline for the **F1 Telemetry Intelligence** platform. Reading directly from the production-ready Apache Kafka topic `f1-telemetry`, the consumer provides micro-batch ingestion, typed JSON deserialization, business and physical boundary validation, stateful event-time watermarking, deterministic event deduplication, and windowed telemetry aggregations.

The streaming engine operates seamlessly across the project's hybrid environment:
- **Main Environment:** Python 3.14.3 (`.venv`) for non-Spark CLI and orchestration.
- **Spark Environment:** Python 3.13.5 with PySpark 3.5.9 (`C:\Spark\spark-env`).
- **Hadoop Runtime:** Integrated local Windows `winutils` binary harness for fault-tolerant structured streaming checkpointing.

---

## 2. Streaming Architecture

```mermaid
flowchart TD
    subgraph KafkaCluster["Apache Kafka Cluster (localhost:9092)"]
        Topic["Topic: f1-telemetry\n(4 Partitions, Murmur2 Keyed by driver_id)"]
    end

    subgraph SparkStructuredStreaming["Spark Structured Streaming Pipeline (PySpark 3.5.9)"]
        Reader["spark.readStream.format('kafka')\nstartingOffsets='earliest'\nfailOnDataLoss=false"]
        Parser["JSON Deserialization\nTELEMETRY_EVENT_SPARK_SCHEMA\nExtract event_timestamp"]
        Validator["Validation & Physical Bound Check\nspeed: 0-400 km/h, throttle: 0-100%\nrpm: 0-16,000, gear: 0-8, brake: 0/1"]
        Watermarker["Event-Time Watermark\nwithWatermark('event_timestamp', '10 seconds')"]
        Dedup["Stateful Deduplication\ndropDuplicates(['event_id', 'event_timestamp'])"]
        Aggs["Streaming Aggregations\nDriver Summary | Lap Metrics | Windowed"]
    end

    subgraph Sinks["Observability & Storage Sinks"]
        ConsoleSink["Console Sink\n(outputMode='complete' / 'update')"]
        MemorySink["In-Memory SQL Sink\n(Queryable via spark.sql)"]
        Checkpoints["Checkpoint Directory\n(data/streaming_checkpoints/phase_8_3)"]
    end

    Topic --> Reader
    Reader --> Parser
    Parser --> Validator
    Validator --> Watermarker
    Watermarker --> Dedup
    Dedup --> Aggs
    Aggs --> ConsoleSink
    Aggs --> MemorySink
    ConsoleSink -.-> Checkpoints
    MemorySink -.-> Checkpoints
```

---

## 3. Kafka Source Configuration

The consumer connects to the Kafka cluster through the Spark SQL Kafka connector (`spark-sql-kafka-0-10_2.12-3.5.9.jar`).

| Parameter | Configuration Value | Purpose |
|---|---|---|
| `kafka.bootstrap.servers` | `localhost:9092` | Kafka cluster broker bootstrap endpoint. |
| `subscribe` | `f1-telemetry` | Target topic (4 partitions, replication factor 1). |
| `startingOffsets` | `earliest` (default) or `latest` | Consumes full historical replay or real-time live events. |
| `failOnDataLoss` | `false` | Prevents pipeline abort if Kafka offsets expire or roll over. |
| `maxOffsetsPerTrigger` | Configurable (e.g. 500, 1000) | Rate limits messages ingested per micro-batch trigger. |

---

## 4. Telemetry Schema & Payload Normalization

### 4.1 Schema Reconciliation (Phase 8.1 / 8.2 / 8.3)
During Phase 8.1 and 8.2, slight payload differences existed across earlier analytical modules. Phase 8.3 standardizes all streaming data against `TELEMETRY_EVENT_SPARK_SCHEMA`:

- **Speed Range:** Enforced at `0.0 <= speed_kmh <= 400.0`.
- **Engine RPM:** Bound to `0 <= rpm <= 16,000`.
- **Transmission Gear:** Bound to `0 <= gear <= 8`.
- **Throttle:** Bound to `0.0 <= throttle_pct <= 100.0`.
- **Braking State:** Canonical boolean integer `is_braking in (0, 1)`.
- **Session Identification:** Canonical `race_id` string (e.g. `'2024_abu_dhabi'`).

### 4.2 Spark Schema Definition
```python
TELEMETRY_EVENT_SPARK_SCHEMA = StructType([
    StructField("event_id", StringType(), False),
    StructField("race_id", StringType(), False),
    StructField("driver_id", StringType(), False),
    StructField("lap_number", IntegerType(), False),
    StructField("time_seconds", DoubleType(), False),
    StructField("distance_m", DoubleType(), False),
    StructField("timestamp", StringType(), False),
    StructField("speed_kmh", DoubleType(), False),
    StructField("throttle_pct", DoubleType(), False),
    StructField("rpm", IntegerType(), True),
    StructField("gear", IntegerType(), True),
    StructField("is_braking", IntegerType(), True),
    StructField("drs", IntegerType(), True),
    StructField("lap_classification", StringType(), True),
    StructField("x_m", DoubleType(), True),
    StructField("y_m", DoubleType(), True),
    StructField("accel_longitudinal_mps2", DoubleType(), True),
    StructField("g_longitudinal", DoubleType(), True),
    StructField("g_lateral", DoubleType(), True),
    StructField("g_combined", DoubleType(), True),
])
```

---

## 5. Event-Time Processing, Watermarking & Deduplication

### 5.1 Event Timestamp Parsing
Kafka payloads deliver ISO-8601 UTC timestamp strings (e.g. `'2024-12-08T13:02:15.123456Z'`). The parser extracts a true microsecond-level `TimestampType` column `event_timestamp`.

### 5.2 Watermark Semantics
To prevent unbounded state memory growth in stateful streaming operations, the consumer applies an event-time watermark:
```python
watermarked_df = validated_df.withWatermark("event_timestamp", "10 seconds")
```
- Late-arriving events older than `event_timestamp < max(event_timestamp) - 10s` are safely dropped from state aggregations.

### 5.3 Deterministic Deduplication
Kafka at-least-once delivery semantics can produce duplicate events upon producer retries or network retransmissions. Stateful deduplication is applied using the composite key `(event_id, event_timestamp)`:
```python
deduped_df = watermarked_df.dropDuplicates(["event_id", "event_timestamp"])
```

---

## 6. Real-Time Streaming Aggregations

The consumer provides three analytical aggregation topologies in `src/streaming/streaming_aggregations.py`:

### 6.1 Driver Summary Aggregations
Computes live driver performance summaries across the stream:
- `sample_count` / `event_count`: Total valid telemetry frames observed.
- `avg_speed_kmh`: Mean velocity across the session.
- `max_speed_kmh`: Peak top speed recorded.
- `avg_throttle_pct`: Mean throttle application percentage.
- `brake_sample_count`: Total braking activation samples (`is_braking == 1`).

### 6.2 Per-Lap Telemetry Metrics
Groups by `(driver_id, lap_number)` to provide lap-level telemetry telemetry tracking:
- `lap_event_count`: Telemetry samples per lap.
- `top_speed_kmh`: Highest speed achieved during the lap.
- `avg_lap_speed_kmh`: Mean lap speed.
- `max_lap_distance_m`: Track distance traversed.

### 6.3 Event-Time Sliding & Tumbling Windows
Computes rolling window telemetry metrics over event time:
- Tumbling / sliding windows using `F.window(F.col("event_timestamp"), window_duration, slide_duration)`.
- Outputs window boundaries (`window_start`, `window_end`), driver event counts, mean speeds, peak speeds, and throttle percentages.

---

## 7. Windows Hadoop Environment Integration

On Windows, Apache Spark Structured Streaming requires `winutils.exe` and `hadoop.dll` for filesystem operations (checkpoint directory creation and file mode permissions).

The project includes a self-contained local Windows Hadoop runtime:
- **Location:** `tools/hadoop/bin/` (`winutils.exe`, `hadoop.dll`).
- **Automatic Configuration:** `src/spark/session.py` dynamically detects the local tool directory, sets `HADOOP_HOME`, and registers `tools/hadoop/bin` on system `PATH` during session initialization.
- **Checkpoint Location:** Checkpoints are isolated under `data/streaming_checkpoints/phase_8_3/` (git-ignored).

---

## 8. CLI Usage Guide

The streaming consumer is invoked using the unified CLI `src.streaming.cli`:

### 8.1 Driver Summary Mode
Aggregates all 20 drivers and outputs a live summary table:
```powershell
python -m src.streaming.cli stream --mode driver-summary --duration 30 --starting-offsets earliest
```

### 8.2 Windowed Metric Stream
Aggregates driver metrics over rolling 30-second windows:
```powershell
python -m src.streaming.cli stream --mode windowed --duration 30 --trigger-interval "2 seconds"
```

### 8.3 Console Raw Telemetry Stream
Prints individual processed, deduplicated telemetry events:
```powershell
python -m src.streaming.cli stream --mode console --duration 10 --max-offsets-per-trigger 50
```

### 8.4 In-Memory Sink (SQL Querying)
Streams into an in-memory temporary table for real-time querying:
```powershell
python -m src.streaming.cli stream --mode memory --duration 20
```

---

## 9. Verification & Test Evidence

| Test Suite | Execution Target | Test Count | Result |
|---|---|---|---|
| `TestSparkStreamingNative` | In-process Python 3.13 Spark runtime | 9 tests | **PASS (100%)** |
| `TestSparkStreamingRunnerDelegation` | Main Python 3.14 venv delegation | 1 test (9 subtests) | **PASS (100%)** |
| Live Kafka Driver Aggregation | Topic `f1-telemetry` (72,627 events) | 20 drivers | **PASS (All 20 drivers)** |
| Windowed Stream Validation | Topic `f1-telemetry` | 30s / 10s windows | **PASS (Clean exit code 0)** |

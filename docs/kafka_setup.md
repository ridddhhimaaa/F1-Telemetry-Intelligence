# Apache Kafka Streaming Infrastructure Guide

**Phase 8.1: Kafka Infrastructure, Configuration & Connectivity**  
**Project:** F1 Telemetry Intelligence  
**Component:** Real-Time Streaming Ingestion Layer

---

## 1. Overview & Architectural Role

Phase 8 introduces the distributed streaming infrastructure for the F1 Telemetry Intelligence platform. The streaming pipeline ingests high-frequency Formula 1 telemetry data (speed, RPM, gear, throttle, brake, DRS, track coordinates, and delta times) and makes it available to Spark Structured Streaming and downstream consumers with sub-second latency.

```mermaid
flowchart LR
    A["Python Telemetry Producer<br/>(Phase 8.2 Streaming Replay)"] -->|"JSON TelemetryEvent<br/>Key: driver_id<br/>(Murmur2 Hash)"| B["Kafka Broker (KRaft)<br/>Topic: f1-telemetry<br/>4 Partitions"]
    B -->|"Spark Streaming Source<br/>(spark-sql-kafka-0-10)"| C["Spark Structured Streaming<br/>(Phase 8.3 Windowed Analytics)"]
    B -->|"Web Inspection"| D["Kafka UI Dashboard<br/>(http://localhost:8080)"]
    B -->|"AdminClient Probe"| E["Health & Monitoring<br/>(src/streaming/connection.py)"]
```

### Partitioning Strategy
- **Topic:** `f1-telemetry`
- **Partitions:** 4 partitions (`p0`, `p1`, `p2`, `p3`)
- **Key:** `driver_id` (3-letter uppercase code, e.g., `VER`, `HAM`, `LEC`, `NOR`)
- **Distribution:** With 20 active drivers and 4 partitions, key-based Murmur2 hashing distributes approximately 5 drivers per partition, guaranteeing in-order telemetry processing for each individual driver.
- **Replication Factor:** 1 (single-node local development broker).

---

## 2. Docker Infrastructure Specification

The local streaming infrastructure is deployed via `docker-compose.yml` located at the project root.

### 2.1 Service Definitions

| Service | Image | Internal Port | Host Port | Role |
|---|---|---|---|---|
| `kafka` | `apache/kafka:3.8.0` | 29092 (PLAINTEXT), 9093 (CONTROLLER) | 9092 | KRaft Single Broker & Controller |
| `kafka-ui` | `provectuslabs/kafka-ui:v0.7.2` | 8080 | 8080 | Web Management & Message Browser |

### 2.2 KRaft Mode (No ZooKeeper)
The cluster operates in KRaft (Kafka Raft Metadata) mode using Apache Kafka 3.8.0 official image:
- `KAFKA_NODE_ID=1`
- `KAFKA_PROCESS_ROLES=broker,controller`
- `KAFKA_CONTROLLER_QUORUM_VOTERS=1@kafka:9093`
- Pre-generated static Cluster ID: `4L622nShTUiT7YcQ3sDAZQ`

### 2.3 Listeners Configuration
- **Host Listener (`EXTERNAL`):** `PLAINTEXT://0.0.0.0:9092` advertised as `PLAINTEXT://localhost:9092` for host Python applications (`.venv`) and Spark jobs.
- **Container Listener (`INTERNAL`):** `PLAINTEXT_INTERNAL://0.0.0.0:29092` advertised as `PLAINTEXT_INTERNAL://kafka:29092` for container-to-container traffic (Kafka UI).
- **Controller Listener (`CONTROLLER`):** `0.0.0.0:9093` for KRaft consensus.

### 2.4 Persistence & Retention
- **Volume:** `f1_telemetry_kafka_data` mounted to `/var/lib/kafka/data`.
- **Retention Time:** `log.retention.ms=86400000` (24 hours).
- **Retention Size:** `log.retention.bytes=1073741824` (1 GB total).
- **Segment Size:** `log.segment.bytes=268435456` (256 MB).
- **Cleanup Policy:** `delete`.

### 2.5 Health Check
The broker container implements an automated health check:
```yaml
healthcheck:
  test: ["CMD-SHELL", "/opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list || exit 1"]
  interval: 10s
  timeout: 5s
  retries: 5
  start_period: 15s
```

---

## 3. Configuration & Environment Variables

All settings are configured through environment variables loaded via `python-dotenv` into typed dataclass `KafkaSettings` (`src/streaming/config.py`).

| Variable | Default Value | Description |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Comma-separated broker host:port addresses |
| `KAFKA_TOPIC_TELEMETRY` | `f1-telemetry` | Primary telemetry event stream topic |
| `KAFKA_NUM_PARTITIONS` | `4` | Number of partitions for automatic topic creation |
| `KAFKA_REPLICATION_FACTOR` | `1` | Replication factor for local broker |
| `KAFKA_RETENTION_MS` | `86400000` | Log retention window (24 hours in milliseconds) |
| `KAFKA_RETENTION_BYTES` | `1073741824` | Maximum log retention size (1 GB in bytes) |
| `KAFKA_PRODUCER_CLIENT_ID` | `f1-telemetry-producer` | Identifier sent with producer requests |
| `KAFKA_PRODUCER_ACKS` | `all` | Durability guarantee (`all` / `-1` for full quorum) |
| `KAFKA_PRODUCER_RETRIES` | `3` | Maximum retry attempts for transient producer errors |
| `KAFKA_PRODUCER_BATCH_SIZE` | `16384` | Producer batch buffer size (16 KB) |
| `KAFKA_PRODUCER_LINGER_MS` | `10` | Artificial wait window (ms) to coalesce records |
| `KAFKA_PRODUCER_COMPRESSION_TYPE` | `lz4` | Message wire compression (`lz4`, `snappy`, `gzip`) |
| `KAFKA_CONSUMER_GROUP_ID` | `f1-telemetry-consumer-group` | Default consumer group name |
| `KAFKA_CONSUMER_AUTO_OFFSET_RESET` | `earliest` | Offset strategy when no prior offset exists |

---

## 4. Telemetry Event Contract & Serialization

The real-time streaming schema is enforced by `TelemetryEvent` (`src/streaming/schemas.py`).

### 4.1 Schema Fields

| Field | Type | Unit / Format | Valid Range / Constraints |
|---|---|---|---|
| `event_id` | `str` | Hexadecimal string | 16-character SHA-256 deterministic hash |
| `timestamp` | `str` | ISO 8601 UTC | `YYYY-MM-DDTHH:MM:SS.ffffffZ` |
| `session_uid` | `str` | Text | Unique Grand Prix session identifier |
| `driver_id` | `str` | 3-letter code | Uppercase string, e.g., `VER`, `HAM` |
| `lap_number` | `int` | Integer | $\ge 0$ |
| `speed` | `float` | km/h | $[0.0, 400.0]$ |
| `rpm` | `int` | Revs / min | $[0, 16000]$ |
| `gear` | `int` | Selected gear | $[0, 8]$ ($0 = \text{Neutral}$) |
| `throttle` | `float` | Percentage | $[0.0, 100.0]$ |
| `brake` | `float` | Binary / Pct | $[0.0, 100.0]$ |
| `drs` | `int` | DRS status | $0, 1, 8, 10, 12, 14$ |
| `x` | `float` | Track X (m) | Coordinate value |
| `y` | `float` | Track Y (m) | Coordinate value |
| `z` | `float` | Track Z (m) | Coordinate value |
| `distance` | `float` | Lap distance (m) | $\ge 0.0$ |
| `relative_distance` | `float` | Progress ratio | $[0.0, 1.0]$ |
| `delta_to_ahead` | `Optional[float]` | Seconds | Gap to car ahead (or `None`) |
| `compound` | `Optional[str]` | Tyre compound | `SOFT`, `MEDIUM`, `HARD`, `INTER`, `WET` |
| `stint` | `Optional[int]` | Stint count | $\ge 1$ |

### 4.2 Deterministic Event Identification
To prevent duplicate records during network retries and replay execution, each record receives a deterministic 16-character event ID:
$$\text{event\_id} = \text{SHA256}(\text{session\_uid} + \text{driver\_id} + \text{lap\_number} + \text{timestamp} + \text{distance})[:16]$$

---

## 5. Spark Structured Streaming Integration

### 5.1 Connector Package
Spark Structured Streaming reads from Kafka using the official connector:
- **Maven Coordinate:** `org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.9`
- **PySpark Version:** `3.5.9`
- **Scala Version:** `2.12.18`
- **Python Environment:** `C:\Spark\spark-env` (Python 3.13.5)

### 5.2 ReadStream Usage Example
```python
from pyspark.sql import SparkSession

spark = (
    SparkSession.builder
    .appName("F1_Streaming_Consumer")
    .config("spark.jars.packages", "org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.9")
    .getOrCreate()
)

streaming_df = (
    spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", "localhost:9092")
    .option("subscribe", "f1-telemetry")
    .option("startingOffsets", "earliest")
    .load()
)

# Parsed JSON dataframe
from pyspark.sql.functions import from_json, col
from src.spark.schemas import TELEMETRY_STREAMING_SCHEMA

telemetry_stream = (
    streaming_df
    .selectExpr("CAST(key AS STRING)", "CAST(value AS STRING) as json_payload")
    .select(from_json(col("json_payload"), TELEMETRY_STREAMING_SCHEMA).alias("data"))
    .select("data.*")
)
```

---

## 6. Operating & Verification Instructions

### 6.1 Starting the Infrastructure
1. **Launch Docker Desktop:** Ensure the Docker Desktop Linux daemon is running.
2. **Start Containers:**
   ```bash
   docker compose up -d
   ```
3. **Verify Container Health:**
   ```bash
   docker compose ps
   ```
   Both `f1_telemetry_kafka` and `f1_telemetry_kafka_ui` should report `Up (healthy)`.

### 6.2 Accessing the Kafka Web UI
Open your browser to:
```
http://localhost:8080
```
The Kafka UI dashboard displays:
- Cluster health and KRaft controller state
- Active topics including `f1-telemetry`
- Partition offsets and message counts
- Live consumer groups and lag metrics

### 6.3 Validating Broker Connectivity via Python
Run the connectivity check utility:
```bash
python -c "from src.streaming.connection import is_kafka_available, get_topic_metadata; print('Kafka Available:', is_kafka_available()); print('Topic Metadata:', get_topic_metadata('f1-telemetry'))"
```

### 6.4 Stopping the Infrastructure
To stop containers while retaining topic data:
```bash
docker compose stop
```
To tear down containers and delete the persistent volume:
```bash
docker compose down -v
```

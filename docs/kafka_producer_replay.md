# Kafka Telemetry Producer & Historical Replay

**Phase 8.2: Historical Telemetry Replay Engine & Producer Pipeline**  
**Project:** F1 Telemetry Intelligence  
**Component:** Streaming Producer & Ingestion Layer

---

## 1. Architectural Overview

Phase 8.2 delivers the historical telemetry streaming pipeline, converting static high-frequency Formula 1 vehicle dynamics datasets into a real-time event stream. The pipeline reads canonical engineered features, applies strict schema validation, generates deterministic event identifiers, and publishes partition-aligned messages to Apache Kafka for consumption by downstream PySpark Structured Streaming engines.

```mermaid
flowchart TD
    A["Canonical Telemetry Parquet<br/>data/processed/features/telemetry_features.parquet<br/>(72,476 rows, 99 columns)"] --> B["HistoricalTelemetryReplay<br/>src/streaming/replay.py"]
    
    subgraph Engine ["Replay Engine Core"]
        B --> C["Schema Validator & Field Mapper"]
        C --> D["Deterministic ID Generator<br/>(SHA-256 16-hex hash)"]
        D --> E["Pacing Controller<br/>(Accelerated / Real-Time Multiplier)"]
    end
    
    E --> F["TelemetryProducer<br/>src/streaming/producer.py"]
    
    subgraph KafkaProducer ["Kafka Producer Layer"]
        F --> G["Key Serializer<br/>(Key: driver_id)"]
        F --> H["Payload Serializer<br/>(TelemetryEvent JSON -> UTF-8)"]
        F --> I["librdkafka Producer Client<br/>(acks=all, retries=3)"]
    end
    
    I -->|"Murmur2 Hash Partitioning"| J["Kafka Broker (KRaft mode)<br/>Topic: f1-telemetry (4 Partitions)"]
    
    subgraph Partitions ["Topic Partition Layout"]
        J --> P0["Partition 0<br/>(e.g., VER, ALB)"]
        J --> P1["Partition 1<br/>(e.g., HAM, PER)"]
        J --> P2["Partition 2<br/>(e.g., LEC, NOR)"]
        J --> P3["Partition 3<br/>(e.g., RUS, SAI)"]
    end

    Partitions --> K["Independent Verification Consumer<br/>scripts/verify_kafka_stream.py"]
    Partitions --> L["Spark Structured Streaming<br/>(Phase 8.3 Ingestion Target)"]
```

---

## 2. Source Dataset & Canonical Schema Mapping

The replay engine streams from the verified feature engineering dataset `data/processed/features/telemetry_features.parquet` containing 72,476 instantaneous observation rows.

| Canonical Source Column | TelemetryEvent Field | Target Data Type | Conversion / Semantic Rule |
|---|---|---|---|
| `Date` | `timestamp` | `str` (ISO 8601 UTC) | Microsecond resolution with explicit `+00:00` / `Z` timezone |
| `Time` | `time_seconds` | `float` | `row['Time'].total_seconds()` elapsed session duration |
| `Driver` | `driver_id` | `str` | Normalized 3-letter uppercase identifier (e.g., `VER`, `HAM`) |
| `LapNumber` | `lap_number` | `int` | Integer lap sequence ($\ge 1$) |
| `Distance` | `distance_m` | `float` | $\max(0.0, \text{Distance})$ (clamps small start-line interpolation artifacts) |
| `Speed` | `speed_kmh` | `float` | Instantaneous vehicle speed in km/h ($[0.0, 450.0]$) |
| `Throttle_Pct` / `Throttle`| `throttle_pct` | `float` | Pedal application percentage ($[0.0, 100.0]$) |
| `Brake_Int` / `IsBraking` | `is_braking` | `int` | Binary braking state (`0` or `1`) |
| `RPM` | `rpm` | `Optional[int]` | Engine revolutions per minute ($[0, 25000]$) |
| `nGear` | `gear` | `Optional[int]` | Selected transmission gear ($[0, 8]$) |
| `DRS` | `drs` | `Optional[int]` | DRS flap status integer |
| `LapClassification` | `lap_classification` | `Optional[str]` | String classification (e.g., `COMPLETE_FLYING_LAP`, `START_LAP`) |
| `X_m`, `Y_m` | `x_m`, `y_m` | `Optional[float]` | Yas Marina circuit 2D track coordinates (meters) |
| `Accel_Longitudinal_mps2` | `accel_longitudinal_mps2` | `Optional[float]` | Longitudinal acceleration in $\text{m/s}^2$ |
| `G_Longitudinal` | `g_longitudinal` | `Optional[float]` | Longitudinal G-force load |
| `G_Lateral` | `g_lateral` | `Optional[float]` | Lateral cornering G-force load |
| `G_Combined` | `g_combined` | `Optional[float]` | Total vector acceleration magnitude |
| *Derived Context* | `race_id` | `str` | Session identifier (`2024_abu_dhabi`) |
| *Derived Identity* | `event_id` | `str` | 16-hex character SHA-256 spatial-temporal hash |

---

## 3. TelemetryProducer Architecture & Delivery Guarantees

Implemented in `src/streaming/producer.py`, `TelemetryProducer` wraps `confluent_kafka.Producer` with enterprise safety mechanisms:

### 3.1 Per-Driver Partition Affinity & Ordering
- **Partition Key:** Every message is keyed with `driver_id` encoded as UTF-8 bytes (`key=b"VER"`).
- **Partitioning Mechanism:** Kafka's built-in Murmur2 hashing assigns the 20 active drivers consistently across the 4 topic partitions.
- **Ordering Guarantee:** Messages for any single driver always route to the exact same partition, guaranteeing **strict per-driver in-order processing** at the consumer.

### 3.2 Reliability & Delivery Acknowledgement
- **Producer ACKs:** Configured to `acks=all` (wait for full in-sync replica commit).
- **Retries:** Configured with `retries=3` for transient network hiccups.
- **Asynchronous Delivery Callbacks:** `_delivery_report(err, msg)` tracks completions asynchronously. Successful deliveries increment `messages_delivered`; broker rejections increment `messages_failed` and capture error descriptions.
- **Queue Backpressure:** Catching `BufferError` initiates an active `poll(0.5)` drain with up to 5 automated backpressure retry attempts.
- **Deterministic Event Deduplication:** Generates `event_id = hashlib.sha256(f"{race_id}_{driver_id}_{lap_number}_{distance_m:.1f}_{time_seconds:.3f}").hexdigest()[:16]`. Downstream Spark consumers use this deterministic ID for deduplication across multiple replay runs.

---

## 4. Replay Engine Modes & Execution

Implemented in `src/streaming/replay.py`, `HistoricalTelemetryReplay` supports two execution profiles:

### 4.1 Mode A: Accelerated Replay
- Enqueues records into Kafka buffers as quickly as the broker acknowledges them.
- Uses configurable batch sizes (default: `1000` records).
- Achieves high throughput ($\approx 6,385 \text{ events/sec}$) for high-volume offline training or batch ingestion testing.

### 4.2 Mode B: Real-Time Paced Replay
- Preserves historical relative time deltas between consecutive telemetry samples per driver.
- Accepts a configurable `speed_multiplier` ($\alpha$):
  $$\Delta t_{\text{delay}} = \frac{t_{\text{current}} - t_{\text{previous}}}{\alpha}$$
- Example: `--speed 10` compresses a 90-second lap into 9 seconds of live stream emission.

---

## 5. Command-Line Interface (CLI)

The CLI utility `src/streaming/cli.py` provides operational control over streaming components:

### 5.1 Health Probe
```bash
python -m src.streaming.cli health
```
*Output:*
```text
============================================================
 F1 TELEMETRY STREAMING: KAFKA HEALTH CHECK
============================================================
Target Bootstrap Servers: localhost:9092
Target Telemetry Topic : f1-telemetry
Probing broker connection...
[SUCCESS] Kafka broker is ONLINE and responding to metadata requests.
```

### 5.2 Topic Metadata Inspection
```bash
python -m src.streaming.cli topic-info
```
*Output:*
```text
============================================================
 F1 TELEMETRY TOPIC METADATA: f1-telemetry
============================================================
Topic Name        : f1-telemetry
Partition Count   : 4
Replication Factor: 1

Partitions Topology:
  Partition  0 | Leader: 1 | Replicas: [1] | ISRs: [1]
  Partition  1 | Leader: 1 | Replicas: [1] | ISRs: [1]
  Partition  2 | Leader: 1 | Replicas: [1] | ISRs: [1]
  Partition  3 | Leader: 1 | Replicas: [1] | ISRs: [1]
============================================================
```

### 5.3 Accelerated Historical Replay
```bash
python -m src.streaming.cli replay --mode accelerated --batch-size 1000
```

### 5.4 Paced Replay with Driver Filter
```bash
python -m src.streaming.cli replay --mode realtime --speed 10 --drivers VER,HAM,LEC
```

---

## 6. End-to-End Reconciliation & Live Verification

### 6.1 Full Historical Replay Audit (72,476 Records)
The complete canonical dataset was replayed against the live Kafka cluster at `localhost:9092`:

```text
============================================================
 REPLAY SUMMARY & RECONCILIATION REPORT
============================================================
Source Records Considered : 72,476
Successfully Published     : 72,476
Validation Rejected        : 0
Delivery Failures          : 0
In-Flight Remaining        : 0
Duration                   : 11.35 seconds
Average Throughput         : 6,385.6 events/sec
Reconciliation Check       : PASS (100% Accounted)
============================================================
```

### 6.2 Topic Partition Watermark Audit
Querying broker partition high watermarks confirmed balanced distribution across all 4 partitions:

| Partition ID | Low Watermark | High Watermark | Message Count | Assigned Drivers (Sample) |
|---|---:|---:|---:|---|
| **Partition 0** | 0 | 22,815 | 22,815 | ALB, ALO, VER, ZHO |
| **Partition 1** | 0 | 14,984 | 14,984 | COL, GAS, HAM, PER |
| **Partition 2** | 0 | 16,159 | 16,159 | BOT, DOO, LEC, NOR |
| **Partition 3** | 0 | 18,669 | 18,669 | HUL, LAW, MAG, RUS, SAI, STR, TSU |
| **Cluster Total** | **0** | **72,627** | **72,627** | **All 20 Drivers Distributed** |

*(Note: Cluster total reflects 72,476 full replay records + 100 smoke replay records + 51 unit integration test records).*

### 6.3 Independent Consumer Audit
An isolated verification consumer (`scripts/verify_kafka_stream.py`) attached to `f1-telemetry` under consumer group `f1-verifier-*`:
- **Messages Sampled:** `1,000`
- **Schema Validations Passed:** `1,000 / 1,000 (100.0%)`
- **Keys Matching Driver ID:** `1,000 / 1,000 (100.0%)`
- **Key Mismatches:** `0`
- **Parse Errors:** `0`
- **Duplicate Event Detection:** Successfully verified that replayed identical source records generate identical deterministic event IDs.

---

## 7. Known Limitations & Downstream Integration

1. **Producer Idempotence Scope:** Kafka's built-in producer idempotence (`enable.idempotence=true`) prevents duplicate deliveries *within a single producer session's network retries*. It does not prevent duplicates across distinct application runs. The deterministic 16-character `event_id` provides the foundation for downstream deduplication in Spark (Phase 8.3).
2. **Partition Ordering vs. Global Ordering:** Events are guaranteed in-order **per driver** within each partition. Because drivers are distributed across 4 partitions, global ordering across all drivers must be established in downstream consumers using event timestamps and watermarking.

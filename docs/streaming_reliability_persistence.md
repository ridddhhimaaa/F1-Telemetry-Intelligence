# Phase 8.4: Streaming Reliability, Fault Recovery & Persistent Storage

This document provides a comprehensive operational and architectural specification for the reliability, fault-recovery, and persistent storage layer implemented in **Phase 8.4** of the **F1 Telemetry Intelligence** project.

---

## 1. Architectural Overview

Phase 8.4 bridges the gap between real-time stream consumption and durable analytical storage. It establishes a resilient, production-minded ingestion pipeline that streams live or replayed Formula 1 telemetry from Apache Kafka, transforms and validates events in Apache Spark Structured Streaming, and atomically commits events and cumulative metrics into a dedicated PostgreSQL schema.

```
+-------------------------------------------------------------------------+
|                        Apache Kafka (KRaft)                             |
|  Topic: f1-telemetry | 4 Partitions | Partition Key: driver_id          |
+-------------------------------------------------------------------------+
                                    |
                                    v (Kafka Source)
+-------------------------------------------------------------------------+
|                   Spark Structured Streaming Consumer                   |
|  - JSON Deserialization & Schema Enforcement                            |
|  - Event-time parsing & Watermark specification (10s delay)             |
|  - Validation & Boundary Filtering (Physical limits: speed, throttle)    |
|  - In-batch deduplication                                               |
+-------------------------------------------------------------------------+
                                    |
                                    v (foreachBatch)
+-------------------------------------------------------------------------+
|                    PostgresStreamingSink (Micro-Batch)                  |
|                                                                         |
|  1. Executor Parallel Write: Staged via Spark JDBC to temporary table   |
|     _stage_{query_name}_{batch_id} (Zero driver memory collection)     |
|                                                                         |
|  2. Atomic PostgreSQL Transaction (JVM JDBC Gateway):                   |
|     a. INSERT INTO streaming_batch_audit (status='IN_PROGRESS')         |
|     b. INSERT INTO telemetry_events ... ON CONFLICT (event_id) DO NOTHING|
|     c. UPSERT INTO driver_telemetry_metrics                             |
|     d. UPSERT INTO lap_telemetry_metrics                                |
|     e. DROP TABLE IF EXISTS _stage_{query_name}_{batch_id}              |
|     f. UPDATE streaming_batch_audit (status='SUCCESS', inserted, etc.)  |
|     g. COMMIT                                                           |
|                                                                         |
|  3. Failure & Retry Management:                                         |
|     - Transaction ROLLBACK on SQL error                                 |
|     - Bounded exponential backoff retries (3 attempts)                  |
|     - If exhausted, mark audit 'FAILED' and raise RuntimeError          |
|     - finally: Ensure temporary staging table is dropped                |
+-------------------------------------------------------------------------+
                                    |
                                    v
+-------------------------------------------------------------------------+
|                      PostgreSQL 16 Storage Layer                        |
|                                                                         |
|  Schema: streaming                                                      |
|  - telemetry_events           (PK: event_id)                            |
|  - driver_telemetry_metrics   (PK: race_id, driver_id)                  |
|  - lap_telemetry_metrics      (PK: race_id, driver_id, lap_number)      |
|  - streaming_batch_audit      (UNIQUE: query_name, batch_id)            |
|                                                                         |
|  Schema: public (Canonical Datasets - Preserved & Untouched)            |
|  - races, drivers, laps, sectors, corners, telemetry_features           |
+-------------------------------------------------------------------------+
```

---

## 2. Dedicated Schema & Storage Design

All streaming persistence targets the dedicated `streaming` schema in PostgreSQL (`f1_telemetry` database on `localhost:5432`), ensuring strict physical and logical isolation from canonical batch analytical tables (`public.telemetry_features`, `public.laps`, etc.).

### 2.1 Schema DDL: `sql/12_streaming_schema.sql`

1. **`streaming.telemetry_events`**
   - **Primary Key:** `event_id VARCHAR(64)`
   - **Purpose:** Stores raw, validated individual telemetry samples ingested from Kafka.
   - **Columns:**
     - Identifiers: `event_id`, `race_id`, `driver_id`, `lap_number`
     - Time & Spatial: `event_timestamp`, `time_seconds`, `distance_m`, `x_m`, `y_m`
     - Dynamics & Controls: `speed_kmh`, `throttle_pct`, `is_braking`, `rpm`, `gear`, `drs`, `lap_classification`
     - Accelerations & Inertial: `accel_longitudinal_mps2`, `g_longitudinal`, `g_lateral`, `g_combined`
     - Kafka Metadata: `kafka_topic`, `kafka_partition`, `kafka_offset`
     - Audit: `ingested_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP`
   - **Indices:**
     - `idx_streaming_events_race_driver_lap` on `(race_id, driver_id, lap_number)`
     - `idx_streaming_events_timestamp` on `(event_timestamp)`
     - `idx_streaming_events_kafka` on `(kafka_topic, kafka_partition, kafka_offset)`

2. **`streaming.driver_telemetry_metrics`**
   - **Primary Key:** `(race_id, driver_id)`
   - **Purpose:** Real-time cumulative telemetry aggregations per driver and race session.
   - **Metrics:** `sample_count`, `avg_speed_kmh`, `max_speed_kmh`, `avg_throttle_pct`, `max_throttle_pct`, `brake_sample_count`, `brake_ratio_pct`, `max_g_lateral`, `max_g_longitudinal`, `max_g_combined`, `last_event_timestamp`, `updated_at`.

3. **`streaming.lap_telemetry_metrics`**
   - **Primary Key:** `(race_id, driver_id, lap_number)`
   - **Purpose:** Per-lap cumulative performance statistics.
   - **Metrics:** `sample_count`, `top_speed_kmh`, `avg_lap_speed_kmh`, `min_lap_speed_kmh`, `avg_throttle_pct`, `max_lap_distance_m`, `lap_duration_seconds`, `last_event_timestamp`, `updated_at`.

4. **`streaming.streaming_batch_audit`**
   - **Unique Key:** `(query_name, batch_id)`
   - **Purpose:** Transactional ledger of every streaming micro-batch.
   - **Columns:** `query_name`, `batch_id`, `batch_started_at`, `batch_completed_at`, `records_received`, `records_inserted`, `records_updated`, `records_rejected`, `records_duplicate`, `processing_status` (`IN_PROGRESS`, `SUCCESS`, `FAILED`), `error_message`, `created_at`.

---

## 3. Deduplication Audit & Idempotency Guarantee

### 3.1 Primary Key and Identity Semantics
The event identifier `event_id` is derived deterministically from the immutable attributes of the telemetry point:
$$\text{event\_id} = \text{SHA256}(\text{race\_id} \parallel \text{driver\_id} \parallel \text{lap\_number} \parallel \text{distance\_m:.1f} \parallel \text{time\_seconds:.3f})[:16]$$

The primary key of `streaming.telemetry_events` is **`event_id` alone**, **NOT** `(event_id, event_timestamp)`.

### 3.2 Impossibility of Multi-Timestamp Event Duplication
In earlier naive implementations, composite keys involving timestamps allowed the same logical event emitted with clock drift or altered timestamps to create duplicate records. In Phase 8.4:
- The persistent table enforces `PRIMARY KEY (event_id)`.
- If two records arrive with the same `event_id` but different `event_timestamp` values, the PostgreSQL constraint engine rejects the second insertion (`ON CONFLICT (event_id) DO NOTHING`).
- This guarantee is verified in automated unit test `test_02_duplicate_event_id_with_different_timestamps`.

### 3.3 Spark Watermark Deduplication vs. Storage Layer Deduplication
A key distinction exists between streaming state deduplication and storage deduplication:

1. **Spark Streaming State Deduplication:**
   - In Spark Structured Streaming, `dropDuplicates(["event_id", "event_timestamp"])` requires `event_timestamp` alongside the watermark to allow state store cleanup and prevent unbounded heap growth.
   - **Limitation:** If a duplicate event arrives after the watermark delay (e.g. 10 seconds late) has passed and its state entry has been evicted, Spark streaming cannot identify it as a duplicate in memory.
2. **Persistent Storage Layer (PostgreSQL):**
   - The PostgreSQL storage layer provides **absolute, historical deduplication**.
   - Because `event_id` is the primary key and the upsert issues `ON CONFLICT (event_id) DO NOTHING`, any replayed or late-arriving event—regardless of how far outside the streaming watermark it arrives—is safely ignored without altering existing data.
   - Reprocessing an entire micro-batch (verified in `test_03_reprocessing_same_micro_batch_idempotency`) results in 0 newly inserted rows and accounts all records as duplicates in the audit ledger.

---

## 4. `foreachBatch` Staging-Table Upsert Architecture

Writing streaming DataFrames directly into relational databases using simple append modes leads to duplicates on restarts and lock contention. Collecting the entire DataFrame to the Spark driver (`batch_df.collect()`) exhausts driver memory on high-throughput micro-batches.

Phase 8.4 implements a staging-table mediated pattern:

```
Spark Executors                    PostgreSQL Database
+--------------------+            +--------------------------------------------+
| Executor 1 (JDBC)  | ---------> | Staging Table:                             |
+--------------------+   parallel | streaming._stage_{query}_{batch}          |
| Executor 2 (JDBC)  | ---------> | (Fast parallel write, unconstrained)       |
+--------------------+            +--------------------------------------------+
                                                        |
                                                        v (Atomic JVM SQL Transaction)
                                  +--------------------------------------------+
                                  | 1. INSERT audit ('IN_PROGRESS')            |
                                  | 2. INSERT INTO telemetry_events            |
                                  |    SELECT * FROM _stage...                 |
                                  |    ON CONFLICT (event_id) DO NOTHING       |
                                  | 3. UPSERT driver_telemetry_metrics         |
                                  | 4. UPSERT lap_telemetry_metrics            |
                                  | 5. DROP TABLE _stage...                    |
                                  | 6. UPDATE audit ('SUCCESS', counts)        |
                                  | 7. COMMIT TRANSACTION                      |
                                  +--------------------------------------------+
```

### 4.1 Execution Sequence
1. **Parallel Stage:** Executors write the micro-batch directly into `streaming._stage_{query_name}_{batch_id}` via Spark JDBC.
2. **Transactional Upsert:** A JVM JDBC connection opens a dedicated PostgreSQL transaction with `setAutoCommit(False)`:
   - Sets audit row to `IN_PROGRESS`.
   - Executes set-based `INSERT INTO streaming.telemetry_events SELECT ... FROM _stage... ON CONFLICT (event_id) DO NOTHING`.
   - Computes delta count to calculate exactly how many rows were inserted vs duplicate.
   - Refreshes `streaming.driver_telemetry_metrics` and `streaming.lap_telemetry_metrics` using set-based aggregation over the staged data.
   - Drops the temporary staging table.
   - Updates the audit row with status `SUCCESS` and exact counts.
   - Issues `conn.commit()`.
3. **Safety Cleanup:** In a `finally` block, `_drop_staging_table` ensures that even if JVM crashes or transactions abort, no orphaned staging tables linger in the database.

---

## 5. Checkpointing & Fault Recovery

### 5.1 Checkpoint Directory Structure
Phase 8.4 streaming checkpoints are maintained completely separate from Phase 8.3 console/memory checkpoints:

```
data/streaming_checkpoints/
|-- phase_8_3/                           # Preserved Phase 8.3 checkpoints
|   |-- driver_summary/
|   `-- windowed/
`-- phase_8_4/                           # Dedicated Phase 8.4 persistence checkpoints
    `-- f1_telemetry_persistent/
        |-- metadata                     # Query identifier JSON
        |-- offsets/                     # Read Kafka offsets per micro-batch
        |   |-- 0
        |   |-- 1
        |   `-- ...
        |-- commits/                     # Confirmed committed micro-batches
        |   |-- 0
        |   |-- 1
        |   `-- ...
        `-- state/                       # Streaming state store (watermarks & operators)
```

### 5.2 Restart & Resume Semantics
- **Offset Tracking:** Kafka topic partitions and offsets are persisted in `offsets/{batch_id}` prior to processing and confirmed in `commits/{batch_id}` only after the sink successfully finishes.
- **Resumption Continuity:** Upon restart, Spark reads `commits/` to find the last committed batch, reads the corresponding offsets, and resumes Kafka consumption starting at the exact next uncommitted offset.
- **Duplicate Immunity:** If a process crashes mid-batch, the uncommitted batch is reprocessed upon restart. The staging-table upsert ensures that any records already inserted during the aborted run are skipped via `ON CONFLICT (event_id) DO NOTHING`.
- **Validation Guard:** The `stream-recover` command strictly enforces `fail_if_checkpoint_missing=True`. If an operator attempts recovery without an existing valid checkpoint directory, it raises `FileNotFoundError` immediately, preventing inadvertent offset reset.

---

## 6. Transient Failure Handling & Backoff Strategy

The persistence sink implements resilient retry logic for transient database hiccups:

1. **Configurable Retry Parameters:**
   - `max_retries`: 3 attempts.
   - `backoff_sec`: Initial wait of 1.0s, doubling exponentially (1s, 2s, 4s).
2. **Transaction Rollback:** If any SQL error occurs during batch processing, the JVM JDBC connection immediately issues `conn.rollback()`. No partial state enters the database.
3. **Audit Status on Failure:** When all retry attempts are exhausted:
   - An independent connection records `processing_status = 'FAILED'` and the sanitized error traceback in `streaming.streaming_batch_audit`.
   - A `RuntimeError` is raised to fail the Spark micro-batch cleanly, halting the stream before corrupted offsets can be committed.
   - Staging tables are dropped in `finally:`.

---

## 7. CLI Reference & Operational Commands

All CLI commands are accessible via the main virtual environment (`.\.venv\Scripts\python.exe -m src.streaming.cli`) or the dedicated Spark runtime (`C:\Spark\spark-env\Scripts\python.exe -m src.streaming.cli`).

### 7.1 `stream-persist`
Starts the persistent streaming query from Kafka to PostgreSQL.
```powershell
python -m src.streaming.cli stream-persist `
    --query-name f1_telemetry_persistent `
    --starting-offsets earliest `
    --trigger-interval "2 seconds" `
    --max-offsets-per-trigger 5000 `
    --duration 60
```
- `--query-name`: Unique query identifier and checkpoint subfolder (default: `f1_telemetry_persistent`).
- `--starting-offsets`: `earliest` or `latest` (applies only on initial initialization).
- `--trigger-interval`: Micro-batch processing interval.
- `--max-offsets-per-trigger`: Maximum Kafka records per micro-batch (rate limiting).
- `--duration`: Optional run duration in seconds before clean graceful shutdown.

### 7.2 `stream-recover`
Resumes an existing persistent streaming query from its saved checkpoint.
```powershell
python -m src.streaming.cli stream-recover `
    --query-name f1_telemetry_persistent `
    --trigger-interval "2 seconds" `
    --max-offsets-per-trigger 5000 `
    --duration 30
```
- Rejects execution with exit code 1 if the checkpoint directory does not exist.
- Automatically resumes from the latest committed Kafka offset.

### 7.3 `stream-status`
Inspects the physical checkpoint directory, metadata, committed batches, and latest commit log.
```powershell
python -m src.streaming.cli stream-status --query-name f1_telemetry_persistent
```
**Sample Output:**
```
============================================================
 F1 TELEMETRY STREAMING CHECKPOINT & QUERY STATUS
============================================================
Target Path: C:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence\data\streaming_checkpoints\phase_8_4\f1_telemetry_persistent
------------------------------------------------------------
Query: f1_telemetry_persistent
  - Metadata       : {"id":"c4b3c369-b600-4d80-8674-ce406ec47ad5"}
  - Committed Batches : 6 (latest: 8)
  - Offset Batches    : 6 (latest: 8)
  - Latest Commit Log : ['v1', '{"nextBatchWatermarkMs":0}']
============================================================
```

### 7.4 `stream-audit`
Queries `streaming.streaming_batch_audit` and displays cumulative persisted storage totals and recent micro-batch accounting.
```powershell
python -m src.streaming.cli stream-audit --limit 15
```
**Sample Output:**
```
============================================================
 F1 TELEMETRY STREAMING DATABASE AUDIT & RECONCILIATION
============================================================
Streaming Schema Tables: ['driver_telemetry_metrics', 'lap_telemetry_metrics', 'streaming_batch_audit', 'telemetry_events']
------------------------------------------------------------
Total Persisted Telemetry Events : 44,830
Driver Aggregate Rows             : 20
Lap Aggregate Rows                : 61
Total Batch Audit Records         : 20
------------------------------------------------------------
Recent Micro-Batch Executions:
Batch    Status     Received   Inserted   Duplicate  Rejected   Query
---------------------------------------------------------------------------
8        SUCCESS    4998       4998       0          0          f1_telemetry_persistent
7        SUCCESS    4998       4998       0          0          f1_telemetry_persistent
6        SUCCESS    4998       4998       0          0          f1_telemetry_persistent
5        SUCCESS    4998       4998       0          0          f1_telemetry_persistent
4        SUCCESS    4997       4997       0          0          f1_telemetry_persistent
3        SUCCESS    4997       4997       0          0          f1_telemetry_persistent
2        SUCCESS    4998       4998       0          0          f1_telemetry_persistent
1        SUCCESS    4998       4998       0          0          f1_telemetry_persistent
0        SUCCESS    4998       4377       621        0          f1_telemetry_persistent
============================================================
```

---

## 8. Reconciliation & Integrity Verification

To verify full pipeline reconciliation between Kafka, Spark streaming audit, and PostgreSQL tables, execute the following SQL checks in PostgreSQL:

### 8.1 Zero Duplicate Check
```sql
SELECT event_id, COUNT(*)
FROM streaming.telemetry_events
GROUP BY event_id
HAVING COUNT(*) > 1;
-- Expected Result: 0 rows returned
```

### 8.2 Batch Audit Reconciliation Check
Verify that the sum of `records_inserted` across all successful batches for a query matches the total row count in `streaming.telemetry_events`:
```sql
SELECT 
    (SELECT SUM(records_inserted) FROM streaming.streaming_batch_audit WHERE query_name = 'f1_telemetry_persistent' AND processing_status = 'SUCCESS') AS audit_inserted_sum,
    (SELECT COUNT(*) FROM streaming.telemetry_events WHERE kafka_topic = 'f1-telemetry') AS actual_persisted_events;
```

### 8.3 Metric Sync Verification
Verify that driver aggregate sample counts match the underlying row counts in `streaming.telemetry_events`:
```sql
SELECT 
    d.driver_id,
    d.sample_count AS aggregate_sample_count,
    COUNT(e.event_id) AS raw_sample_count,
    ROUND(d.avg_speed_kmh::numeric, 2) AS agg_avg_speed,
    ROUND(AVG(e.speed_kmh)::numeric, 2) AS raw_avg_speed
FROM streaming.driver_telemetry_metrics d
JOIN streaming.telemetry_events e ON d.race_id = e.race_id AND d.driver_id = e.driver_id
GROUP BY d.driver_id, d.sample_count, d.avg_speed_kmh;
-- Expected Result: aggregate_sample_count == raw_sample_count for all drivers
```

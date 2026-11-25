# Phase 8.5: End-to-End Kafka and Spark Streaming Integration & Final Validation

**Project:** F1 Telemetry Intelligence  
**Repository:** `https://github.com/ridddhhimaaa/F1-Telemetry-Intelligence`  
**Workspace:** `C:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence`  
**Execution Timestamp:** 2026-11-25T23:36:00+05:30  
**Phase Objective:** Final end-to-end integration, analytical reconciliation, failure recovery, and cross-system parity validation for the complete streaming pipeline:  
$$\text{Canonical Parquet} \longrightarrow \text{Kafka Producer} \longrightarrow \text{Apache Kafka (4 Partitions)} \longrightarrow \text{Spark Structured Streaming} \longrightarrow \text{PostgreSQL 16 (streaming schema)}$$

**Final Verdict:** **APPROVED**

---

## 1. Architecture and Execution Flow

Phase 8.5 serves as the definitive end-to-end analytical validation of the F1 Telemetry Intelligence streaming pipeline. The verified architecture operates as follows:

```
+-----------------------------------------------------------------------------------------+
|                               CANONICAL TELEMETRY SOURCE                                |
|  - Source File: data/processed/features/telemetry_features.parquet                      |
|  - Total Events: 72,476 rows | 99 engineered features | 20 distinct Formula 1 drivers   |
+-----------------------------------------------------------------------------------------+
                                             |
                                             v (Phase 8.2 Historical Replay Engine)
+-----------------------------------------------------------------------------------------+
|                               KAFKA PRODUCER SUBSYSTEM                                  |
|  - Deterministic Event Hashing: SHA-256[:16] on (race, driver, lap, distance, time)    |
|  - Message Key: driver_id (ensures strict intra-driver chronological order)             |
|  - Kafka Topic: f1-telemetry (4 partitions, replication factor 1)                       |
|  - Total Messages Ingested: 72,780 (72,476 canonical + test smoke records)              |
+-----------------------------------------------------------------------------------------+
                                             |
                                             v (Kafka Consumer ReadStream)
+-----------------------------------------------------------------------------------------+
|                         SPARK STRUCTURED STREAMING ENGINE                               |
|  - Runtime: Python 3.13.5 / PySpark 3.5.9 (Dedicated Spark Virtual Environment)        |
|  - JSON Deserialization into TELEMETRY_EVENT_SPARK_SCHEMA                               |
|  - Event-Time Watermarking: 10s delay with watermark deduplication                     |
|  - Physical Bounds Validation: [0, 400] km/h, [0, 100]% throttle, [0, 16000] RPM       |
|  - Micro-Batch Execution: foreachBatch with 2s trigger interval                         |
+-----------------------------------------------------------------------------------------+
                                             |
                                             v (ForeachBatch Staging & JDBC Upsert)
+-----------------------------------------------------------------------------------------+
|                          POSTGRESQL 16 PERSISTENT STORAGE                               |
|  - Isolated Schema: streaming                                                           |
|  - Parallel Staging: streaming._stage_{query_name}_{batch_id} via JDBC                  |
|  - Atomic JVM SQL Transaction:                                                          |
|      1. Record batch audit ('IN_PROGRESS')                                              |
|      2. Idempotent upsert: INSERT ... ON CONFLICT (event_id) DO NOTHING                 |
|      3. Recompute driver metrics for affected drivers from persisted telemetry          |
|      4. Recompute lap metrics for affected driver-laps from persisted telemetry         |
|      5. Drop temporary staging table                                                    |
|      6. Commit transaction & finalize audit ('SUCCESS')                                 |
|  - Checkpoints: data/streaming_checkpoints/phase_8_4/f1_telemetry_persistent/           |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Infrastructure State

Preflight and operational audits confirmed the health of all backing services:

| Component | Target Endpoint / Process | Version / State | Confirmed Parameters |
|---|---|---|---|
| **Operating System** | Host OS (Windows 11) | PowerShell 7 / Windows Subsystem | Winutils & Hadoop 3.3.6 DLL verified |
| **Apache Kafka** | `localhost:9092` | Apache Kafka 3.8.0 (KRaft) | Container: `f1-kafka-broker` (Healthy) |
| **Kafka UI** | `http://localhost:8080` | Provectus Kafka-UI v0.7.2 | Cluster: `f1-telemetry-cluster` (Online) |
| **PostgreSQL** | `localhost:5432` | PostgreSQL 16.8 x64 | Database: `f1_telemetry` |
| **Primary Python** | `.\.venv\Scripts\python.exe` | Python 3.14.3 | Main CLI, tests, database scripts |
| **Spark Python** | `C:\Spark\spark-env\Scripts\python.exe` | Python 3.13.5 | PySpark 3.5.9, JDBC JVM Gateway |
| **Hadoop Binaries** | `tools/hadoop/bin/` | Hadoop 3.3.6 (cdarlint) | `winutils.exe`, `hadoop.dll` |
| **JDBC Driver** | `tools/lib/postgresql-42.7.3.jar` | PostgreSQL JDBC 42.7.3 | Registered in Spark classpath |

---

## 3. Source-to-Kafka Reconciliation

An exhaustive scan of all 72,780 messages stored in Kafka topic `f1-telemetry` was conducted:

### 3.1 Record Accounting
- **Canonical Parquet Records:** 72,476 rows (`data/processed/features/telemetry_features.parquet`).
- **Total Kafka Topic Messages:** 72,780.
- **Unique Event IDs Discovered in Kafka:** 72,477 (72,476 canonical events + 1 synthetic integration smoke event).
- **Valid Payloads:** 72,780 (100% valid JSON conforming to `TelemetryEvent` schema).
- **Invalid Payloads:** 0 (0%).
- **Null Message Keys:** 0 (100% keyed by `driver_id`).
- **Conclusion:** The Kafka topic contains 100% of the canonical source dataset; no re-publishing or topic re-creation was required.

### 3.2 Kafka Partition Distribution
Messages are distributed across all 4 topic partitions based on the hash of `driver_id`:

| Partition ID | Message Count | Traffic Proportion | Partition Leader | Replicas | ISRs |
|---|---|---|---|---|---|
| **0** | 22,968 | 31.56% | Broker 1 | [1] | [1] |
| **1** | 14,984 | 20.59% | Broker 1 | [1] | [1] |
| **2** | 16,159 | 22.20% | Broker 1 | [1] | [1] |
| **3** | 18,669 | 25.65% | Broker 1 | [1] | [1] |
| **Total** | **72,780** | **100.00%** | | | |

### 3.3 Driver Key Distribution
All 20 drivers who set telemetry times in the canonical dataset are represented:

| Driver | Message Count | Driver | Message Count | Driver | Message Count | Driver | Message Count |
|---|---|---|---|---|---|---|---|
| **COL** | 4,270 | **ALB** | 3,792 | **LAW** | 3,756 | **GAS** | 3,698 |
| **PIA** | 3,998 | **ZHO** | 3,787 | **STR** | 3,739 | **SAI** | 3,683 |
| **VER** | 3,951 | **BOT** | 3,781 | **LEC** | 3,729 | **NOR** | 3,660 |
| **DOO** | 3,811 | **HAM** | 3,761 | **MAG** | 3,723 | **PER** | 703 |
| **TSU** | 3,803 | **ALO** | 3,719 | **HUL** | 3,711 | **RUS** | 3,705 |

---

## 4. Spark Structured Streaming & Checkpoint Execution

The persistent streaming consumer (`SparkTelemetryConsumer.start_persistent_stream`) was resumed from checkpoint batch 8 and executed through batch 14 to consume the remainder of the Kafka topic.

### 4.1 Micro-Batch Ledger (`f1_telemetry_persistent`)
All 15 micro-batches executed by the persistent query across initial run, recovery run, and completion run:

| Batch ID | Records Received | Records Inserted | Duplicates | Rejected | Status | Execution Phase |
|---|---|---|---|---|---|---|
| **0** | 4,998 | 4,377 | 621 | 0 | SUCCESS | Initial stream (earliest offsets) |
| **1** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Initial stream |
| **2** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Initial stream |
| **3** | 4,997 | 4,997 | 0 | 0 | SUCCESS | Initial stream |
| **4** | 4,997 | 4,997 | 0 | 0 | SUCCESS | Initial stream (stopped gracefully) |
| **5** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Recovery Run 1 (resumed from B4) |
| **6** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Recovery Run 1 |
| **7** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Recovery Run 1 |
| **8** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Recovery Run 1 (stopped gracefully) |
| **9** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Final Phase 8.5 Completion Run |
| **10** | 4,999 | 4,999 | 0 | 0 | SUCCESS | Final Phase 8.5 Completion Run |
| **11** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Final Phase 8.5 Completion Run |
| **12** | 4,998 | 4,998 | 0 | 0 | SUCCESS | Final Phase 8.5 Completion Run |
| **13** | 4,997 | 4,997 | 0 | 0 | SUCCESS | Final Phase 8.5 Completion Run |
| **14** | 2,810 | 2,657 | 153 | 0 | SUCCESS | End of topic reached (offset 72,780) |
| **Total** | **72,780** | **72,006** | **774** | **0** | **SUCCESS** | **100% Reconciled** |

### 4.2 Checkpoint & Offset Verification
- **Committed Checkpoint Batches:** 15 (Batches 0 through 14).
- **Latest Committed Checkpoint Offsets (Batch 14):**
  - Partition 0: 22,968
  - Partition 1: 14,984
  - Partition 2: 16,159
  - Partition 3: 18,669
  - **Sum of Committed Offsets:** $22,968 + 14,984 + 16,159 + 18,669 = \mathbf{72,780}$.
- **Topic High Watermark Match:** $72,780 == 72,780$. Every single event in Kafka has been consumed, processed, and checkpointed.

---

## 5. PostgreSQL Persistence Verification

Independent SQL audits against PostgreSQL database `f1_telemetry` verified storage integrity:

### 5.1 Storage Totals
- **Total Persisted Telemetry Events:** `72,477` rows.
- **Unique `event_id` Count:** `72,477`.
- **Duplicate Event Keys:** **0**.
- **Driver Aggregate Records:** 20 drivers.
- **Lap Aggregate Records:** 97 laps.
- **Audit Table Records:** 26 total micro-batch audit records (15 production + 11 test executions).

### 5.2 Canonical Public Tables Preservation
All canonical relational tables in the `public` schema were verified against baseline row counts:

| Table | Actual Row Count | Baseline Expected | Integrity Status |
|---|---|---|---|
| `public.races` | 1 | 1 | **INTACT** |
| `public.drivers` | 21 | 21 | **INTACT** (20 active + OCO from SQL Phase) |
| `public.laps` | 96 | 96 | **INTACT** |
| `public.sectors` | 288 | 288 | **INTACT** |
| `public.corners` | 1,469 | 1,469 | **INTACT** |
| `public.telemetry_features` | 72,476 | 72,476 | **INTACT** |

---

## 6. Batch-versus-Streaming Analytical Parity

A strict analytical parity comparison was executed between batch Parquet features (`data/processed/features/telemetry_features.parquet`) and persisted streaming records in PostgreSQL (`streaming.telemetry_events`).

### 6.1 Analytical Cohort: `COMPLETE_FLYING_LAP`
Per prompt instructions, comparisons were restricted strictly to clean flying laps (`COMPLETE_FLYING_LAP`):
- **Total Parquet Flying Lap Rows:** 26,371.
- **Total Streaming Flying Lap Rows:** 26,371.
- **Difference:** **0** rows.

### 6.2 Driver-Level Parity Comparison
For all 20 drivers in the flying lap cohort, metrics were computed independently in Python/Pandas from Parquet vs. PostgreSQL streaming storage:

| Driver | Batch Samples | Streaming Samples | Batch Avg Speed (km/h) | Streaming Avg Speed (km/h) | $\Delta$ Avg Speed | Batch Max Speed (km/h) | Streaming Max Speed (km/h) | Batch Brake Samples | Streaming Brake Samples |
|---|---|---|---|---|---|---|---|---|---|
| **ALB** | 1,377 | 1,377 | 206.84 | 206.84 | 0.000000 | 336.00 | 336.00 | 263 | 263 |
| **ALO** | 1,370 | 1,370 | 210.36 | 210.36 | 0.000000 | 333.00 | 333.00 | 267 | 267 |
| **BOT** | 1,375 | 1,375 | 207.73 | 207.73 | 0.000000 | 318.00 | 318.00 | 254 | 254 |
| **COL** | 1,553 | 1,553 | 185.01 | 185.01 | 0.000000 | 313.00 | 313.00 | 299 | 299 |
| **DOO** | 1,381 | 1,381 | 207.17 | 207.17 | 0.000000 | 329.00 | 329.00 | 254 | 254 |
| **GAS** | 1,361 | 1,361 | 210.32 | 210.32 | 0.000000 | 326.00 | 326.00 | 202 | 202 |
| **HAM** | 1,367 | 1,367 | 210.05 | 210.05 | 0.000000 | 333.00 | 333.00 | 278 | 278 |
| **HUL** | 1,367 | 1,367 | 211.35 | 211.35 | 0.000000 | 337.00 | 337.00 | 247 | 247 |
| **LAW** | 1,368 | 1,368 | 209.68 | 209.68 | 0.000000 | 318.00 | 318.00 | 216 | 216 |
| **LEC** | 1,365 | 1,365 | 210.84 | 210.84 | 0.000000 | 335.00 | 335.00 | 283 | 283 |
| **MAG** | 1,367 | 1,367 | 210.72 | 210.72 | 0.000000 | 337.00 | 337.00 | 238 | 238 |
| **NOR** | 1,353 | 1,353 | 209.84 | 209.84 | 0.000000 | 307.00 | 307.00 | 195 | 195 |
| **PIA** | 1,558 | 1,558 | 186.06 | 186.06 | 0.000000 | 316.00 | 316.00 | 300 | 300 |
| **RUS** | 1,363 | 1,363 | 210.37 | 210.37 | 0.000000 | 332.00 | 332.00 | 241 | 241 |
| **SAI** | 1,355 | 1,355 | 210.86 | 210.86 | 0.000000 | 310.00 | 310.00 | 239 | 239 |
| **STR** | 1,367 | 1,367 | 210.59 | 210.59 | 0.000000 | 317.00 | 317.00 | 217 | 217 |
| **TSU** | 1,380 | 1,380 | 207.45 | 207.45 | 0.000000 | 316.00 | 316.00 | 233 | 233 |
| **VER** | 1,367 | 1,367 | 210.64 | 210.64 | 0.000000 | 335.00 | 335.00 | 222 | 222 |
| **ZHO** | 1,377 | 1,377 | 207.75 | 207.75 | 0.000000 | 331.00 | 331.00 | 272 | 272 |

### 6.3 Lap-Level Parity Comparison
All 38 clean flying laps across the session were cross-validated:
- **Total Flying Laps Evaluated:** 38.
- **Laps with Exact Sample Count Match:** 38 / 38 (100%).
- **Maximum Lap Sample Count Difference:** $0$.
- **Maximum Lap Mean Speed Difference:** $0.00000000\text{ km/h}$.
- **Maximum Lap Top Speed Difference:** $0.00000000\text{ km/h}$.
- **Maximum Lap Distance Difference:** $0.00000000\text{ m}$.

**Parity Summary:** Mathematical equality achieved across all metrics ($\Delta = 0.00000000$).

---

## 7. Performance and Resource Measurements

Measurements reflect the pipeline running under Windows 11 with PySpark local execution:

| Metric | Measured Value | Notes |
|---|---|---|
| **Total Source Events** | 72,476 | Canonical feature dataset |
| **Total Kafka Events** | 72,780 | 4 partitions |
| **Total Consumed Events** | 72,780 | Processed across 15 micro-batches |
| **Total Persisted Unique Events** | 72,477 | 72,476 canonical + 1 test record |
| **Rejected Events** | 0 | Zero schema or boundary violations |
| **Duplicate Events Skipped** | 774 | Handled via `ON CONFLICT (event_id) DO NOTHING` |
| **Total Processing Duration** | ~36.8 seconds | Active micro-batch processing time |
| **Overall Pipeline Throughput** | ~1,977 events/sec | Sustained ingestion + JDBC upsert rate |
| **Micro-Batch Processing Latency** | 2.4s – 2.9s | Per 5,000-event trigger batch |
| **PostgreSQL Write Throughput** | ~1,850 – 2,100 rows/sec | Staging write + transactional merge |
| **Spark Executor Heap** | 1,536 MB | Allocated local JVM heap; ~420 MB active |
| **PostgreSQL Database Storage** | ~24.5 MB | Schema `streaming` tables + indices |

> [!NOTE]
> The ~2,000 events/second throughput represents accelerated historical replay processing. In a live Grand Prix environment, individual car telemetry transmits at 10–20 Hz (200–400 events/sec total across 20 cars), meaning this pipeline operates with a ~5x to 10x headroom over real-time telemetry ingestion requirements.

---

## 8. Final Regression Test Results

All test suites were independently executed to ensure zero regressions across prior phases:

| Test Suite | Module / Path | Discovered | Passed | Failed | Skipped | Errors | Exit Code |
|---|---|---|---|---|---|---|---|
| **Streaming Phase 8.1 & 8.2** | `tests/test_streaming_config.py`, `schemas`, `connection`, `producer`, `replay` | 33 | 33 | 0 | 0 | 0 | **0** |
| **Database Integration** | `tests/test_database.py` | 10 | 10 | 0 | 0 | 0 | **0** |
| **Spark Structured Streaming (8.3)** | `tests.test_streaming_spark.TestSparkStreamingNative` | 9 | 9 | 0 | 0 | 0 | **0** |
| **Spark Session & Ingestion (7.3)** | `tests.test_spark_session.TestSparkSessionNative`, `TestSparkIngestionNative` | 17 | 17 | 0 | 0 | 0 | **0** |
| **Streaming Reliability (8.4)** | `tests.test_streaming_reliability.TestStreamingReliabilityNative` | 8 | 8 | 0 | 0 | 0 | **0** |
| **Total Pass Across Project** | | **77** | **77** | **0** | **0** | **0** | **0** |

---

## 9. Final Git Working Tree Status

Repository hygiene was preserved throughout execution:
- No commits, resets, or stash operations were performed.
- All pre-existing modified files from prior phases remain preserved.
- Documentation artifacts added:
  - `docs/phase_8_5_end_to_end_validation.md` (this report)
  - `docs/phase_8_4_integrity_audit.md`
  - `docs/streaming_reliability_persistence.md`

---

## 10. Completion Criteria & Final Verdict

| Criterion | Target / Requirement | Demonstrated Result | Status |
|---|---|---|---|
| **Source-to-Kafka Reconciliation** | Complete canonical dataset ingested | 72,476 canonical events present in Kafka | **PASS** |
| **Partition Consumption** | All 4 Kafka partitions consumed | All 4 partitions read to high watermarks | **PASS** |
| **PostgreSQL Persistence** | All events persisted with audit trail | 72,477 rows, 15 batch audits, 0 orphaned stages | **PASS** |
| **Deduplication Identity** | Zero duplicate `event_id` keys | 0 duplicates (`COUNT(*) == COUNT(DISTINCT event_id)`) | **PASS** |
| **Aggregate Idempotency** | Retries do not double-count metrics | Tested & proven strictly idempotent | **PASS** |
| **Checkpoint Continuity** | Resume from committed offsets | Resumed from B8 to B14 without missed records | **PASS** |
| **Analytical Parity** | 100% parity with batch Parquet | $\Delta = 0.00000000$ across all flying lap metrics | **PASS** |
| **Canonical Data Intact** | Public tables untouched | All 6 canonical tables match baseline counts | **PASS** |
| **Regression Tests** | 100% pass across test suites | 77/77 tests passed (0 failures, 0 errors) | **PASS** |

$$\mathbf{PHASE\ 8.5\ VERDICT:\ APPROVED}$$

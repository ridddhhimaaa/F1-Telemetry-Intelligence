# Phase 10: Unified F1 Intelligence Dashboard Architecture

**Project:** F1 Telemetry Intelligence  
**Component:** Full-Stack Analytical Web Application  
**Status:** Completed & Validated  
**Baseline Commit:** `d935302979e3892bcf6bb5f1df39047ddfc8717b`  

---

## 1. Executive Summary

Phase 10 delivers a production-grade, interactive **F1 Telemetry Intelligence Dashboard** that unifies all engineering achievements from Phases 1 through 9 into a single cohesive interface:
1. **Historical Race Analytics** (Phase 1–4, 9)
2. **Driver Performance & Teammate Benchmarks** (Phase 4, 9)
3. **High-Frequency Telemetry & Apex Dynamics** (Phase 2, 4, 9)
4. **PostgreSQL Analytical Data Marts & Query Latency** (Phase 9)
5. **Apache Spark Distributed Processing & 8-Domain Reconciliation** (Phase 7)
6. **Kafka KRaft Broker & Spark Structured Streaming Micro-Batch Operations** (Phase 8)
7. **Machine Learning Feature Store Readiness & Candidate Target Formulation** (Phase 3, 5, 10)

The system is constructed with a high-performance **FastAPI** backend querying live PostgreSQL data marts and Kafka/Spark runtime metadata, coupled to a **React 19 + TypeScript + Vite + Tailwind CSS** frontend featuring bespoke Formula 1 motorsport aesthetics (Titillium Web typography, carbon-fiber panels, telemetry trace overlays, and telemetry delta gauges).

---

## 2. System Architecture

```mermaid
flowchart TD
    subgraph UI ["Frontend (React 19 + TypeScript + Vite)"]
        M1[Module 1: Race Overview]
        M2[Module 2: Driver Intelligence]
        M3[Module 3: Telemetry Explorer]
        M4[Module 4: SQL Marts Explorer]
        M5[Module 5: Spark Analytics]
        M6[Module 6: Streaming Telemetry]
        M7[Module 7: ML Readiness]
    end

    subgraph API ["Backend API (FastAPI + Pydantic v2)"]
        R_Health["/api/health"]
        R_Race["/api/race/*"]
        R_Drivers["/api/drivers/*"]
        R_Telem["/api/telemetry/*"]
        R_SQL["/api/analytics/*"]
        R_Spark["/api/spark/*"]
        R_Stream["/api/streaming/*"]
        R_ML["/api/ml/*"]
    end

    subgraph DataSinks ["Data & Streaming Infrastructure"]
        PG_Analytics[("PostgreSQL: analytics.* Data Marts")]
        PG_Canonical[("PostgreSQL: public.* Canonical Tables")]
        PG_Streaming[("PostgreSQL: streaming.telemetry_events")]
        Kafka_KRaft[["Apache Kafka 3.8 KRaft Broker (f1-telemetry)"]]
        Spark_Stream[["Spark Structured Streaming Checkpoint"]]
    end

    UI -->|HTTP / JSON via Vite Proxy| API
    R_Health --> PG_Analytics
    R_Health --> Kafka_KRaft
    R_Race --> PG_Analytics
    R_Drivers --> PG_Analytics
    R_Telem --> PG_Analytics
    R_Telem --> PG_Canonical
    R_SQL --> PG_Analytics
    R_Spark --> PG_Analytics
    R_Stream --> Kafka_KRaft
    R_Stream --> PG_Streaming
    R_Stream --> Spark_Stream
    R_ML --> PG_Analytics
```

---

## 3. Backend Implementation (`src/api/`)

The backend is built with **FastAPI** using asynchronous route handlers, strict Pydantic schemas, and connection pooling through `src.database.connection.get_db_connection()`.

### 3.1 Endpoint Directory

| Module | Route | HTTP | Description | Backing Source |
|---|---|---|---|---|
| **Health** | `/api/health` | GET | Database & Kafka KRaft cluster health checks | PostgreSQL `SELECT 1`, Kafka admin socket |
| **M1: Race** | `/api/race/summary` | GET | Grand Prix overview KPIs, lap classifications | `analytics.v_race_summary` |
| **M1: Race** | `/api/race/fastest-laps` | GET | Session fastest lap leaderboards | `analytics.v_race_fastest_laps` |
| **M1: Race** | `/api/race/sector-benchmarks`| GET | Sector 1, 2, 3 speed & delta benchmarks | `analytics.v_race_sector_benchmarks` |
| **M1: Race** | `/api/race/lap-distribution` | GET | Clean, start, VSC, DNF lap classifications | `analytics.fact_driver_lap` |
| **M2: Driver** | `/api/drivers/list` | GET | Driver codes, names, and team affiliations | `analytics.dim_driver` |
| **M2: Driver** | `/api/drivers/summary` | GET | Aggregated driver pace, speed, throttle stats | `analytics.v_driver_performance_summary` |
| **M2: Driver** | `/api/drivers/teammates` | GET | Teammate gap analysis & lap deltas | `analytics.v_teammate_comparison` |
| **M2: Driver** | `/api/drivers/head-to-head` | GET | Direct parametric comparison between 2 drivers | `analytics.v_driver_performance_summary` |
| **M3: Telemetry**| `/api/telemetry/slices` | GET | High-frequency distance-indexed telemetry curves | `public.telemetry_features`, `dim_lap` |
| **M3: Telemetry**| `/api/telemetry/corners` | GET | 16-corner apex speeds, entry, exit & deltas | `analytics.v_corner_performance_analysis` |
| **M3: Telemetry**| `/api/telemetry/speed-traps`| GET | Maximum trap speeds achieved by drivers | `analytics.v_speed_trap_standings` |
| **M3: Telemetry**| `/api/telemetry/braking-zones`| GET | Corner deceleration severity and speed loss | `analytics.v_braking_zones_analysis` |
| **M4: SQL Marts**| `/api/analytics/views` | GET | View catalog & dimensional schema metadata | `analytics` data dictionary |
| **M4: SQL Marts**| `/api/analytics/view-data/{name}`| GET | Dynamic query engine with limit/offset/sort | `analytics.*` data marts |
| **M4: SQL Marts**| `/api/analytics/benchmarks` | GET | Execution planning & run-time latencies (ms) | `EXPLAIN ANALYZE` benchmarks |
| **M5: Spark** | `/api/spark/summary` | GET | Distributed processing metrics & parity score | Spark audit logs & DB parity records |
| **M5: Spark** | `/api/spark/reconciliation-table`| GET| 8-domain SQL vs. PySpark reconciliation matrix| Phase 7.3.3 cross-engine audits |
| **M6: Streaming**| `/api/streaming/overview` | GET | Broker status, partition info & pipeline health | Kafka admin API & `fact_streaming_operations` |
| **M6: Streaming**| `/api/streaming/driver-distribution`| GET| Ingestion parity & coverage by driver | `streaming.telemetry_events` vs canonical |
| **M6: Streaming**| `/api/streaming/batch-history` | GET | Spark micro-batch processing execution records| Checkpoint metadata & persistence logs |
| **M7: ML** | `/api/ml/readiness` | GET | Feature store status, targets, data quality | Feature store schema & Phase 11 specs |

### 3.2 Security Controls
- **CORS Lockdown:** Configured via `CORSMiddleware` restricted strictly to `http://localhost:5173` and `http://127.0.0.1:5173` (Vite dev) and `http://localhost:3000`.
- **SQL Injection Prevention:** Dynamic view querying sanitizes view names against a strict whitelist of known `analytics.v_*` and `analytics.fact_*` tables. Columns are validated against valid table identifiers.
- **Parametric Bounds:** Telemetry downsample steps are bounded to `[1, 50]`, and query pagination is clamped between `1` and `200` rows per page.

---

## 4. Frontend Implementation (`frontend/`)

Built with modern React standards:
- **Framework:** React 19.0.0 with TypeScript 5.7.2.
- **Build System:** Vite 6.2.0 with `@tailwindcss/vite` and Tailwind CSS.
- **Visualization:** Recharts 2.15.0 for distance-indexed telemetry curves, sector bar charts, driver pace distributions, and streaming throughput.
- **Icons:** Lucide React 1.16.0 motorsport iconography.
- **Theming:** Custom Formula 1 dark-mode styling (`#0b0e14` main background, `#12161f` carbon cards, `#ff1801` Ferrari/F1 red, `#00f0ff` Mercedes electric cyan, `#ffd700` golden telemetry accents, `#00e676` green sector delta badges).

### 4.1 Component Breakdown
- `Header.tsx`: System header showing event badges (Yas Marina Circuit, 2024 Abu Dhabi Grand Prix), database connectivity pill, and Kafka KRaft broker live status.
- `Sidebar.tsx`: Navigation menu with module IDs (`M1` to `M7`) and historical cohort disclaimer pill.
- `MetricCard.tsx`: Standardized motorsport KPI card with colored left-accent borders (`red`, `cyan`, `gold`, `green`).
- `RaceOverview.tsx` (M1): Circuit benchmarks, lap classification distributions, sector benchmarks, and fastest lap tables.
- `DriverIntelligence.tsx` (M2): Head-to-head driver comparator, teammate gap analysis, and driver performance summary table.
- `TelemetryExplorer.tsx` (M3): Interactive distance-based telemetry viewer (Speed, Throttle, Brake traces downsampled for 60fps rendering), speed trap standings, braking severity rankings, and corner apex dynamics.
- `SqlAnalytics.tsx` (M4): Interactive data mart browser allowing real-time inspection, pagination, and sorting of Phase 9 analytical views, plus query execution latency benchmarks.
- `SparkAnalytics.tsx` (M5): Visualizes 100% parity across all 8 evaluated analytical domains between PySpark and PostgreSQL, complete with batch-vs-streaming architectural distinctions.
- `StreamingIntelligence.tsx` (M6): Live Kafka KRaft broker topology, Spark Structured Streaming micro-batch ledger, deduplication efficiency gauges, and historical replay disclaimers.
- `MlIntelligence.tsx` (M7): Feature store audit covering 72,476 canonical instances, 100% boundary compliance, 0.0% missingness, candidate target variable formulation, and Phase 11 model roadmap.

---

## 5. Verification & Test Suite

The unified platform passed all verification checks without regression:

```text
======================== test session starts =========================
platform win32 -- Python 3.14.3, pytest-9.2.0
tests/test_api.py ...................                           [ 41%] (19 passed)
tests/test_analytics_marts.py .................                 [ 78%] (17 passed)
tests/test_database.py ..........                              [100%] (10 passed)
======================== 46 passed in 7.08s =========================
```

### 5.1 Frontend Compilation
Production bundle generated via `npm run build`:
- `dist/index.html`: 0.87 kB (gzip: 0.49 kB)
- `dist/assets/index-CYn-MhWG.css`: 23.93 kB (gzip: 5.49 kB)
- `dist/assets/index-BwlDTX-A.js`: 714.64 kB (gzip: 199.48 kB)
- TypeScript diagnostics: 0 errors.

---

## 6. Local Startup Runbook

To launch the complete application locally:

### Terminal 1: Backend API
```powershell
# Activate Python virtual environment and launch FastAPI with Uvicorn
.\.venv\Scripts\Activate.ps1
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```
*API Swagger Documentation is accessible at `http://127.0.0.1:8000/docs`.*

### Terminal 2: Frontend Dashboard
```powershell
# Navigate to frontend and start Vite development server
cd frontend
npm run dev
```
*The interactive dashboard will be accessible at `http://localhost:5173`.*

---

## 7. Architectural Decisions & Scope Governance

1. **Historical Telemetry Replay Integrity:**
   The streaming dashboard explicitly displays notifications indicating that Kafka messages represent a deterministic, idempotent replay of historical Grand Prix telemetry rather than live race broadcasts.
2. **Machine Learning Scope Discipline:**
   In compliance with project specifications, Phase 10 exclusively reports feature store readiness, data quality scores, and candidate target formulations. No synthetic, simulated, or mock model predictions are generated. Model training is preserved for Phase 11.
3. **Responsive Performance:**
   Distance telemetry slices are downsampled by default (2x) to ensure smooth 60fps graph rendering while preserving peak corner apexes and speed trap extremes.

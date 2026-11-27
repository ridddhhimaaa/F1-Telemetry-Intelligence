# F1 Telemetry Intelligence

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-1.0.0-009688.svg)](https://fastapi.tiangolo.com/)
[![Apache Spark](https://img.shields.io/badge/Apache%20Spark-3.5.9-E25A1C.svg)](https://spark.apache.org/)
[![Apache Kafka](https://img.shields.io/badge/Apache%20Kafka-Replay%20Engine-231F20.svg)](https://kafka.apache.org/)
[![scikit-learn](https://img.shields.io/badge/scikit--learn-ML%20Pipelines-F7931E.svg)](https://scikit-learn.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Data%20Marts-336791.svg)](https://www.postgresql.org/)
[![SQLite Fallback](https://img.shields.io/badge/SQLite-Offline%20Engine-003B57.svg)](https://www.sqlite.org/)

**F1 Telemetry Intelligence** is an end-to-end data engineering and machine learning pipeline for historical Formula 1 race telemetry. Built upon session data from the 2024 Abu Dhabi Grand Prix (Yas Marina Circuit), the platform ingests raw time-series sensor feeds, performs spatial track-distance resampling, extracts physics-based kinematics and domain features, stores dimensional data marts, processes distributed batch aggregates via Apache Spark, replays streaming events via Apache Kafka, and trains cross-validated machine learning models evaluated under strict cohort controls.

---

## Table of Contents

1. [Project Overview & Problem Statement](#1-project-overview--problem-statement)
2. [Data Source and Attribution](#2-data-source-and-attribution)
3. [Key Capabilities](#3-key-capabilities)
4. [Technology Stack](#4-technology-stack)
5. [System Architecture & Data Lineage](#5-system-architecture--data-lineage)
6. [Data Scope & Canonical Cohort Definitions](#6-data-scope--canonical-cohort-definitions)
7. [Exploratory Data Analysis (EDA)](#7-exploratory-data-analysis-eda)
8. [SQL & Dimensional Data Marts](#8-sql--dimensional-data-marts)
9. [Apache Spark Distributed Processing](#9-apache-spark-distributed-processing)
10. [Apache Kafka Historical Event Streaming](#10-apache-kafka-historical-event-streaming)
11. [Machine Learning Engineering & Evaluation](#11-machine-learning-engineering--evaluation)
12. [FastAPI Programmatic Interfaces](#12-fastapi-programmatic-interfaces)
13. [Final Project Outputs](#13-final-project-outputs)
14. [Repository Structure](#14-repository-structure)
15. [Installation & Setup](#15-installation--setup)
16. [Testing & Verification](#16-testing--verification)
17. [Known Limitations](#17-known-limitations)
18. [Future Roadmap](#18-future-roadmap)
19. [License & Acknowledgements](#19-license--acknowledgements)

---

## 1. Project Overview & Problem Statement

### The Engineering Challenge
Modern Formula 1 cars generate millions of telemetry data points per Grand Prix weekend across hundreds of sensor channels, including vehicle velocity, engine RPM, throttle application, hydraulic brake pressure, steering angle, gear ratios, and DRS states. However, raw telemetry presents substantial engineering challenges:
- **Non-Uniform Temporal Sampling:** Sensor readings arrive at variable frequencies (~5–10 Hz) with temporal jitter, making direct inter-lap or cross-driver time-index alignment mathematically invalid.
- **Circuit Spatial Drift:** Drivers travel at wildly disparate speeds across different sectors; comparing telemetry at $t = 12.4\text{s}$ compares cars at entirely different geographic coordinates on the circuit.
- **In-Lap & Out-Lap Distortion:** Pit stops, safety cars, red flags, and formation laps severely contaminate performance distributions, requiring rigorous rule-based cohort filtering.
- **Multi-System Disconnect:** Analytical workflows frequently isolate data engineering, streaming, and ML modeling, preventing unified data lineage from raw sensor frames to predictive scoring.

### The Solution
F1 Telemetry Intelligence addresses these challenges by transforming raw FastF1 race data into a standardized, track-distance-resampled coordinate grid (1.0-meter resolution). The platform combines:
- **Data Engineering:** Automated FastF1 acquisition, signal filtering, outlier clipping, and 1-meter spatial interpolation.
- **Relational Analytics:** Star-schema SQL data marts (PostgreSQL with complete SQLite offline emulation) serving 8 analytical views.
- **Distributed Big Data:** Apache Spark transformations computing aggregations, corner apex analysis, and sector benchmarks.
- **Streaming Ingestion:** Apache Kafka event producer and consumer with micro-batch windowing and state checkpointing.
- **Machine Learning:** Unsupervised anomaly detection (Isolation Forest), driver behavioral clustering (K-Means), and driver-grouped cross-validated lap-time regression (Ridge).
- **Service Integration:** FastAPI REST microservices exposing model inference and analytical views programmatically.

*Note on Data Sourcing:* This project exclusively utilizes public, historical timing and telemetry data accessed via the FastF1 Python API. It does not utilize, access, or expose proprietary, confidential live team telemetry.

---

## 2. Data Source and Attribution

### FastF1 Library Overview
This project relies on the open-source **FastF1** Python package to retrieve historical Formula 1 session, timing, and car telemetry data.
- **Library:** FastF1
- **Official Documentation:** [https://docs.fastf1.dev/](https://docs.fastf1.dev/)
- **Telemetry API Reference:** [https://docs.fastf1.dev/api_reference/telemetry.html](https://docs.fastf1.dev/api_reference/telemetry.html)
- **FastF1 GitHub Repository:** [https://github.com/theOehrly/Fast-F1](https://github.com/theOehrly/Fast-F1)

### Data Accessed & Channel Coverage
- **Data Accessed:** Historical Formula 1 session information, lap timing, driver classifications, circuit layout metrics, and high-frequency car telemetry.
- **Telemetry Channels:** Vehicle speed (`Speed`), throttle position (`Throttle`), braking application (`Brake`), engine revolutions (`RPM`), transmission gear (`nGear`), Drag Reduction System status (`DRS`), relative/elapsed session time (`Time`, `SessionTime`), and track distance (`Distance`), along with related positional signals depending on session availability.
- **Channel Availability Notice:** Telemetry channel coverage, sampling fidelity, and signal completeness may vary naturally across individual sessions, practice/qualifying/race formats, and specific drivers.

### Project Usage
FastF1 is utilized strictly within the **ingestion layer** (`src/ingestion/loader.py`) to query and cache historical session feeds. Once ingested into raw CSV/Parquet formats, all subsequent data profiling, boundary validation, 1.0-meter spatial track distance resampling, kinematic feature engineering, distributed Spark aggregations, Kafka event streaming, and machine learning models are designed and executed entirely within this project's custom engineering pipeline.

*Attribution & Terms:* FastF1 acts as an interface to access publicly broadcast timing feeds; neither FastF1 nor this project owns the underlying Formula 1 telemetry data. Data access and redistribution remain subject to the applicable source and provider terms.

---

## 3. Key Capabilities

### Implemented & Verified Capabilities
- **FastF1 Ingestion Pipeline:** Automated extraction of session metadata, lap records, and high-frequency telemetry channels for the 2024 Abu Dhabi Grand Prix.
- **Spatial Track Resampling:** Re-indexing variable time-domain points onto a continuous 1.0-meter track-distance grid ($0\text{ m} \to 5,281\text{ m}$ for Yas Marina Circuit).
- **Domain Feature Extraction:** Derivation of vehicle acceleration ($G$-forces), throttle aggressiveness, braking severity, corner apex velocities, gear change profiles, and sector splits.
- **SQL Data Marts:** Dimensional schema (dimensions: `dim_driver`, `dim_lap`, `dim_corner`, `dim_session`; facts: `fact_telemetry`, `fact_lap_summary`) and 8 analytical views.
- **Offline SQLite Analytics Engine:** Full SQL query fallback (`src/database/sqlite_analytics.py`) ensuring zero database downtime when PostgreSQL is offline.
- **Apache Spark Analytics:** PySpark batch jobs for telemetry aggregation, Parquet exports, and schema validation.
- **Kafka Event Replay Engine:** Historical event producer replaying 72,476 canonical telemetry events with configurable batch sizes and consumer checkpointing.
- **Strict ML Cohort Filtering:** Implementation of the Canonical Lap Cohort Policy, isolating exactly 34 clean flying laps across 18 eligible drivers, strictly eliminating pit-in, pit-out, and safety car laps.
- **Model Registry & Governance:** Fully versioned `.joblib` model binaries with explicit `metadata.json` tracking feature schemas, hyperparameters, random seeds, and evaluation metrics.
- **FastAPI Programmatic API:** 25 REST endpoints serving ML inference, race KPIs, telemetry slices, and analytical marts.
- **Automated Pytest Suite:** Comprehensive test coverage across data processing, feature engineering, ML contracts, SQLite fallback, and streaming configuration.

### Architectural Note: Dashboard Removal
In alignment with the engineering-first focus of this repository, the experimental React/Vite dashboard was **intentionally and completely removed**. All analytical outputs, model inference functions, and metrics are served cleanly via Python modules, Jupyter notebooks, persisted Parquet/CSV artifacts, and the FastAPI backend service.

---

## 4. Technology Stack

| Category / Layer | Technology | Implemented Version | Purpose / Scope | Status |
|:---|:---|:---|:---|:---:|
| **Historical Data Access** | FastF1 | 3.4.0+ | Retrieve Formula 1 session, lap, timing and telemetry data | **Implemented** |
| **Telemetry API** | FastF1 Telemetry | 3.4.0+ | Access car telemetry channels and lap-aligned measurements | **Implemented** |
| **Language & Core** | Python, NumPy, Pandas | Python 3.10+, Pandas 2.2+ | Data manipulation, vector math, pipeline orchestration | **Implemented** |
| **Storage & Formats** | PyArrow, Parquet, CSV | Parquet 2.6 | Columnar storage for high-frequency spatial telemetry | **Implemented** |
| **Relational Database**| PostgreSQL, SQLAlchemy | PostgreSQL 15 / SQLAlchemy 2.0 | Star-schema dimensional data warehouse and marts | **Implemented** |
| **Offline DB Fallback**| SQLite | SQLite 3 | Embedded fallback engine emulating PostgreSQL views | **Implemented** |
| **Distributed Engine** | Apache Spark, PySpark | Spark 3.5.9 / Scala 2.12.18 / Java 21 | Batch telemetry aggregation and Parquet processing | **Implemented** |
| **Streaming Engine** | Apache Kafka, kafka-python | Kafka 3.6+ / Protocol 2.8+ | Historical event streaming, replay, and checkpointing | **Implemented** |
| **Machine Learning** | scikit-learn, SciPy, Joblib | scikit-learn 1.4+ | Unsupervised anomaly detection, clustering, Ridge regression | **Implemented** |
| **API & Service** | FastAPI, Uvicorn, Pydantic | FastAPI 0.110+ | REST endpoints, request validation, inference serving | **Implemented** |
| **Testing & Quality** | Pytest | Pytest 8.0+ | Unit testing, integration contracts, schema verification | **Implemented** |
| **Visualization & EDA**| Matplotlib, Seaborn | Matplotlib 3.8+ | Kinematic plots, friction circles, telemetry traces | **Implemented** |

---

## 5. System Architecture & Data Lineage

The following diagram illustrates the validated data lineage from raw historical Formula 1 data sources through FastF1, processing, storage, analytics, and serving:

```mermaid
flowchart TD
    subgraph External ["0. Data Source Layer"]
        Ext["Historical Formula 1 Data Sources<br/>(Live Timing & Telemetry Feeds)"] --> Lib["FastF1 Python Library<br/>(Session & Telemetry API)"]
    end

    subgraph Sourcing ["1. Ingestion Layer"]
        Lib --> B["Raw Ingestion Pipeline<br/><code>src/ingestion/loader.py</code>"]
        B --> C["Raw CSV & Parquet Storage<br/><code>data/raw/*.csv</code>"]
    end

    subgraph Cleaning ["2. Validation & Preprocessing"]
        C --> D["Data Cleaner & Outlier Filter<br/><code>src/preprocessing/cleaner.py</code>"]
        D --> E["Spatial Track Resampler (1.0m)<br/><code>src/preprocessing/resampler.py</code>"]
        E --> F["Processed Parquet Telemetry<br/><code>data/processed/abu_dhabi_2024/</code>"]
    end

    subgraph Features ["3. Feature Engineering"]
        F --> G["Feature Pipeline Engine<br/><code>src/features/pipeline.py</code>"]
        G --> H["Canonical Telemetry Features (72,476 rows)<br/><code>data/processed/features/telemetry_features.parquet</code>"]
    end

    subgraph Storage ["4. Multi-Modal Storage & Analytics"]
        H --> I["PostgreSQL Warehouse / SQLite Fallback<br/><code>src/database/sqlite_analytics.py</code>"]
        H --> J["Apache Kafka Event Producer (Replay)<br/><code>src/streaming/producer.py</code>"]
        H --> K["Apache Spark Batch Analytics<br/><code>src/spark/analytics.py</code>"]
    end

    subgraph ML ["5. Machine Learning & Inference"]
        H --> L["Canonical Cohort Manifest (34 Clean Laps)<br/><code>data/processed/canonical_cohort_manifest.json</code>"]
        L --> M["Isolation Forest Anomaly Detection<br/><code>models/anomaly_detection/</code>"]
        L --> N["K-Means Driver Clustering<br/><code>models/driver_clustering/</code>"]
        L --> O["GroupKFold Ridge Lap Prediction<br/><code>models/lap_prediction/</code>"]
    end

    subgraph Serving ["6. Programmatic Serving"]
        I --> P["FastAPI Application (25 Routes)<br/><code>src/api/main.py</code>"]
        M --> P
        N --> P
        O --> P
        K --> P
        J --> P
    end
```

---

## 6. Data Scope & Canonical Cohort Definitions

To ensure strict scientific integrity, the project enforces a clear separation between the full race session telemetry and the corrected machine learning evaluation cohort.

### Canonical Data Quantities
- **Grand Prix:** 2024 Abu Dhabi Grand Prix, Yas Marina Circuit ($5,281\text{ m}$ lap distance).
- **Session:** Race Session (58 laps scheduled).
- **Participating Drivers:** 20 drivers in original ingestion; 18 eligible drivers in the clean ML cohort (excluding early retirements).
- **Total Ingested Telemetry Points:** 72,476 canonical time-domain records across analyzed laps.
- **Boundary-Cleaned Resampled Points:** 490,624 spatial records ($1.0\text{m}$ grid interpolation across clean laps).
- **Total Laps Profiled:** 96 driver-laps across participating drivers.
- **Eligible Clean Flying Laps:** **34 laps** meeting all criteria of the Canonical Lap Cohort Policy.
- **Clean Sector Records:** 102 individual sector splits across the 34 clean laps.
- **ML Anomaly Training Samples:** 23,254 clean telemetry observations used for baseline distribution fitting.

### Canonical Lap Cohort Policy
The machine learning pipeline strictly enforces the following inclusion filters to prevent training contamination:
1. **Lap Classification:** `lap_classification == 'CLEAN'`.
2. **Pit In / Out Exclusion:** `pit_in == False` and `pit_out == False`.
3. **Pace Envelope:** Total lap time must fall within $[88.0\text{s}, 94.0\text{s}]$ ($<107\%$ of session benchmark).
4. **Yellow / Safety Car Flag Exclusion:** Zero localized or full-course cautions during the lap.
5. **Telemetry Completeness:** Unbroken distance sequence covering $100\%$ of circuit coordinates.

---

## 7. Exploratory Data Analysis (EDA)

The EDA suite comprises **12 production Jupyter notebooks** (`notebooks/eda/`) mapped 1-to-1 with modular Python validation scripts (`src/analysis/`):

| Notebook | Focus & Objective | Key Analytical Methodology | Outputs / Figures Generated |
|:---|:---|:---|:---|
| `01_dataset_overview.ipynb` | Structural profiling & metadata validation | Schema inspection, null checks, driver lap matrices | Session summary tables, memory footprint |
| `02_data_quality_analysis.ipynb` | Sensor boundaries & anomaly identification | IQR outlier bounds, clipping checks, timestamp delta | Sensor boundary distributions |
| `03_driver_performance_analysis.ipynb` | Driver-level velocity & throttle profiles | Pace distribution, intrateam comparisons | Driver lap-time violin plots, pace rankings |
| `04_speed_analysis.ipynb` | Velocity envelopes & DRS effectiveness | Speed vs. distance, speed traps ($320+\text{ km/h}$) | Circuit velocity profiles, DRS speed deltas |
| `05_braking_analysis.ipynb` | Deceleration dynamics & braking severity | Longitudinal deceleration ($G$), brake application points | Braking zone heatmaps, Turn 6 deceleration |
| `06_throttle_analysis.ipynb` | Throttle application regimes | Corner exit throttle ramping, full-throttle % | Throttle trace comparisons by constructor |
| `07_gear_rpm_analysis.ipynb` | Gear utilization & engine RPM ranges | Shift point spatial mapping, engine rev limits | Gear shift position map, RPM vs. speed |
| `08_lap_comparison_analysis.ipynb` | Head-to-head lap delta | Spatial telemetry subtraction, micro-sector gaps | NOR vs. VER lap delta trace, delta-time curve |
| `09_spatial_telemetry_analysis.ipynb` | 2D track coordinate mapping | GPS coordinate normalization, apex speed indexing | Yas Marina 2D circuit map colored by speed |
| `10_correlation_analysis.ipynb` | Cross-signal correlation & collinearity | Pearson & Spearman correlation matrices | Telemetry feature heatmap, collinearity report |
| `11_machine_learning_eda.ipynb` | Feature distributions for ML readiness | Feature skewness, variance thresholding, leakage scan | Feature distributions, group variance plots |
| `12_eda_validation_audit.ipynb` | Scientific statistical validation | Non-parametric bootstrap CIs, causal caveats | Statistical audit report, bootstrap intervals |

*Analytical Note on Causality:* All EDA relationships (e.g., DRS status and top speed, corner minimum speed and sector time) are observational. In accordance with statistical governance, observational correlations are never interpreted as causal mechanisms without controlled experimental interventional data.

---

## 8. SQL & Dimensional Data Marts

### Relational Schema Design
The data architecture implements a dimensional Star Schema located in `sql/` and loaded into PostgreSQL (with 100% emulation via SQLite):
- **Fact Tables:**
  - `fact_telemetry`: High-frequency spatial telemetry records (72,476 rows).
  - `fact_lap_summary`: Aggregated lap-level metrics, sector times, and validity flags.
- **Dimension Tables:**
  - `dim_driver`: Driver metadata, code, permanent number, team affiliation.
  - `dim_lap`: Lap number, session phase, tyre compound, stint length.
  - `dim_corner`: Yas Marina 16-corner catalog, radius, apex distance coordinate.
  - `dim_session`: Grand Prix session metadata, weather conditions, track temperature.

### Analytical Views
Eight primary analytical views are defined across `sql/analytics/` and fully supported by the API:
1. `v_race_summary`: High-level event KPIs, total laps, driver counts, session fastest lap.
2. `v_race_fastest_laps`: Fastest valid flying lap per driver with sector breakdowns and ranks.
3. `v_race_sector_benchmarks`: Theoretical best lap time computed from theoretical best sector combinations.
4. `v_driver_performance_summary`: Comprehensive driver statistics (clean lap counts, median speed, pace rank).
5. `v_teammate_comparison`: Pairwise intrateam delta analysis (e.g., NOR vs. PIA, VER vs. PER).
6. `v_corner_performance_analysis`: Corner-by-corner apex speeds, entry braking points, and exit throttle speeds.
7. `v_speed_trap_standings`: Maximum recorded trap velocities across designated circuit straightaways.
8. `v_braking_zones_analysis`: Deceleration severity rankings and braking point distance variations.

*SQLite Offline Engine:* Implemented in `src/database/sqlite_analytics.py`, this engine translates analytical queries into native SQLite syntax and programmatic dictionary structures when PostgreSQL is offline, ensuring zero downtime for analytical endpoints.

---

## 9. Apache Spark Distributed Processing

The distributed processing layer (`src/spark/`) executes batch telemetry transformations and aggregations:

### Runtime Environment
- **Spark Version:** Apache Spark 3.5.9 (Local execution: `local[2]`).
- **Scala Version:** 2.12.18.
- **Java Runtime:** OpenJDK 21.0.11 LTS.
- **Driver Heap Memory:** 1,536 MB.
- **Shuffle Partitions:** 4.
- **Native Windows Dependencies:** Native Hadoop binaries (`winutils.exe`, `hadoop.dll`) stored in `tools/bin/`.

### Spark Batch Transformations
- **Ingestion & Validation:** Reads processed Parquet telemetry files, enforces schema contracts (`src/spark/schemas.py`), and validates data types.
- **Sector Aggregations:** Computes rolling sector mean speeds, peak throttle percentages, and minimum corner velocities.
- **Parquet Output Storage:** Writes optimized partitioned Parquet datasets to `data/spark_output/`.
- **Numerical Parity Verification:** Numerical validation tests (`tests/test_spark_aggregations.py`) confirm exact parity between Spark batch outputs and Pandas reference values ($<0.001\text{s}$ tolerance).

---

## 10. Apache Kafka Historical Event Streaming

The streaming pipeline (`src/streaming/`) models a real-time event-driven telemetry platform by replaying canonical historical data:

### Streaming Architecture
- **Event Schema (`src/streaming/schemas.py`):** Structured JSON event containing `event_id`, `driver_id`, `lap_number`, `distance_m`, `speed_kmh`, `throttle`, `brake`, `gear`, `rpm`, `drs`, and `timestamp`.
- **Topic Configuration:**
  - Topic Name: `f1-telemetry`
  - Partitions: 4
  - Replication Factor: 1
  - Retention: 24 hours / 1,073,741,824 bytes (1 GB)
- **Producer (`src/streaming/producer.py`):** Replays 72,476 canonical telemetry events with configurable throttle delays and partition assignment based on `hash(driver_id)`.
- **Consumer (`src/streaming/spark_consumer.py`, `persistence.py`):** Consumes streaming events, computes tumbling window metrics, and writes state checkpoints to `data/streaming_checkpoints/`.
- **Verification Note:** Live streaming requires an active Kafka broker (e.g., via `docker-compose.yml`). The repository includes comprehensive configuration tests (`tests/test_streaming_config.py`) verifying partition and serializer integrity offline.

---

## 11. Machine Learning Engineering & Evaluation

The machine learning architecture (`src/ml/`) implements three core modeling tasks, strictly validated against the Canonical Lap Cohort Policy.

### Summary of Evaluated Models

| Task | Algorithm | Cohort / Dataset | Key Hyperparameters | Primary Evaluation Metric | Result / Finding |
|:---|:---|:---|:---|:---|:---|
| **Anomaly Detection** | Isolation Forest | 23,254 clean train / 72,476 eval | `contamination=0.03`, `n_est=100`, `seed=42` | Contamination Score Threshold | **698 clean anomalies flagged** (Score threshold: $-0.00$) |
| **Driver Clustering** | PCA + K-Means | 18 eligible drivers ($N=18$) | $k=2$, `random_state=42` | Silhouette / Davies-Bouldin | **Silhouette: 0.205** / DB: 1.589 (Weak separation) |
| **Lap-Time Prediction** | Ridge Regression | 34 clean flying laps ($N=34$) | `alpha=10.0`, GroupKFold ($k=4$) | Mean Absolute Error (MAE) | **MAE: 0.339s** (vs Baseline: 0.372s, $R^2: -0.349$) |

---

### 11.1 Anomaly Detection (Isolation Forest)
- **Objective:** Detect abnormal driving telemetry (sensor anomalies, excessive oversteer, lockups, off-track excursions) without supervision.
- **Training Population:** 23,254 clean telemetry observations representing nominal clean lap dynamics.
- **Evaluation Population:** 72,476 full-session records.
- **Results:** Exactly **698 anomalies** were flagged in the clean cohort at the $3\%$ contamination cutoff. The anomaly score distribution spans min: $-0.0848$, median: $0.1199$, max: $0.1974$. Spatial analysis confirms a $6.0\%$ concentration in Sector 1.
- **Governance Caveat:** Evaluated purely as unsupervised outlier identification. In the absence of human-labeled telemetry ground truth, precision, recall, and classification accuracy are not claimed.

---

### 11.2 Driver Clustering (K-Means & PCA)
- **Objective:** Group drivers by behavioral driving styles using aggregated kinematics (braking aggressiveness, throttle smoothness, apex speeds, gear shift frequency).
- **Cohort:** 18 eligible drivers ($N=18$) across 9 constructors.
- **Dimensionality Reduction:** 2 principal components explaining $>70\%$ of driver feature variance.
- **Results:**
  - Optimal Clusters: $k = 2$.
  - Silhouette Score: **0.205**.
  - Davies-Bouldin Index: **1.589**.
  - Calinski-Harabasz Index: **5.700**.
  - Seed Stability (Mean ARI across 10 random seeds): **0.9554**.
  - Teammate Concordance Rate: **0.50** (50% of teammates share the same cluster).
- **Scientific Interpretation:** The low silhouette score ($0.205$) reflects the tight mechanical and aerodynamic convergence of modern Formula 1 cars. The clusters represent a smooth/conservative vs. aggressive/rotational spectrum rather than distinct, discrete skill tiers.

---

### 11.3 Lap-Time Prediction (Ridge Regression)
- **Objective:** Predict total lap time from early Sector 1 feature inputs ($0\text{ m} \to 1,500\text{ m}$).
- **Cohort:** Exactly 34 clean flying laps across 18 drivers ($N=34$).
- **Validation Strategy:** 4-fold **GroupKFold** grouped strictly by `driver_id`, preventing intra-driver data leakage between training and evaluation folds.

#### Model Comparison Table
| Model | Cross-Validated MAE (s) | Cross-Validated RMSE (s) | Cross-Validated $R^2$ |
|:---|---:|---:|---:|
| **Ridge Regression (Best)** | **0.339** | **0.420** | **-0.349** |
| **Dummy Baseline (Mean Predictor)** | 0.372 | 0.439 | -0.454 |
| **Gradient Boosting Regressor** | 0.364 | 0.453 | -0.617 |
| **Random Forest Regressor** | 0.371 | 0.437 | -0.491 |

#### Technical Assessment of Negative $R^2$
- **Interpretation:** Under standard scikit-learn definitions:
  $$R^2 = 1 - \frac{\sum (y_i - \hat{y}_i)^2}{\sum (y_i - \bar{y})^2}$$
  An $R^2$ of $-0.349$ indicates that the model's out-of-fold predictions have higher mean squared error than simply predicting the global evaluation mean.
- **Root Cause:** In a highly constrained cohort of 34 clean flying laps, lap times have very low variance ($\sigma \approx 0.38\text{s}$). When evaluating with GroupKFold, unseen drivers exhibit slight fixed-effect timing offsets that penalize linear models.
- **Honest Finding:** Ridge regression achieved a modest MAE improvement of $0.033\text{s}$ over the dummy baseline (339 ms error), but the negative $R^2$ and small sample size confirm that single-race lap time prediction is underfit and not production-ready without multi-circuit historical datasets.

---

## 12. FastAPI Programmatic Interfaces

The backend service (`src/api/main.py`) provides 25 REST endpoints organized across 8 modular routers:

```
FastAPI Endpoints (http://127.0.0.1:8000)
├── /                              (Root metadata & operational status)
├── /api/health                    (Health check & DB connectivity probe)
├── /api/ml/
│   ├── /status                    (Model registry availability)
│   ├── /anomalies                 (Detected telemetry anomalies)
│   ├── /clusters                  (Driver PCA coordinates & cluster IDs)
│   ├── /predictions               (Lap time predictions & residuals)
│   ├── /experiments               (Model benchmarking summaries)
│   └── /readiness                 (ML dataset readiness audit)
├── /api/race/
│   ├── /summary                   (Grand Prix KPIs & session stats)
│   ├── /fastest-laps              (Fastest flying laps per driver)
│   ├── /sector-benchmarks         (Sector splits & theoretical lap)
│   └── /lap-distribution          (Lap count breakdown by status)
├── /api/drivers/
│   ├── /list                      (Driver catalog & numbers)
│   ├── /summary                   (Driver pace rankings & metrics)
│   ├── /teammates                 (Intrateam performance deltas)
│   └── /head-to-head              (Pairwise driver comparison)
├── /api/telemetry/
│   ├── /slices                    (High-frequency spatial telemetry)
│   ├── /corners                   (Corner apex speeds & acceleration)
│   ├── /speed-traps               (Speed trap velocity standings)
│   ├── /braking-zones             (Braking deceleration severity)
│   └── /available-laps            (Catalog of valid laps for slicing)
├── /api/analytics/
│   ├── /views                     (Dimensional data mart catalog)
│   ├── /view-data/{view_name}     (Paginated SQL view extraction)
│   └── /benchmarks                (System analytical benchmarks)
├── /api/spark/
│   ├── /summary                   (Spark batch processing metrics)
│   └── /reconciliation-table      (Parquet vs. SQL parity verification)
└── /api/streaming/
    ├── /overview                  (Kafka stream replay status & offsets)
    ├── /driver-distribution       (Streaming event distribution by driver)
    └── /batch-history             (Micro-batch commit history)
```

---

## 13. Final Project Outputs

The project maintains version-controlled artifacts, code, and reports across the following locations:

| Output Category | File / Directory Path | Description & Contents |
|:---|:---|:---|
| **Raw Telemetry** | `data/raw/` | Raw FastF1 timing CSVs (`2024_abu_dhabi_race_telemetry.csv`, `abu_dhabi_2024_laps.csv`) |
| **Processed Telemetry**| `data/processed/abu_dhabi_2024/` | Processed and 1-meter resampled Parquet telemetry datasets |
| **Engineered Features**| `data/processed/features/` | Feature-engineered Parquet datasets (`telemetry_features.parquet`, 72,476 rows) |
| **Cohort Manifest** | `data/processed/canonical_cohort_manifest.json` | Exact JSON definition of the 34 clean flying laps and 18 drivers |
| **SQLite Fallback DB** | `data/processed/f1_telemetry.db` | Embedded database storing 72,476 telemetry rows and all dimensional tables |
| **Trained Models** | `models/*/model.joblib` | Serialized scikit-learn model binaries (Isolation Forest, KMeans, Ridge) |
| **Model Metadata** | `models/*/metadata.json` | Complete provenance metadata, feature schemas, seeds, and metrics |
| **SQL Data Marts** | `sql/analytics/*.sql` | Production DDL and analytical query definitions for 8 data marts |
| **Spark Outputs** | `data/spark_output/` | Parquet datasets generated by Apache Spark batch transformations |
| **Streaming Checkpoints**| `data/streaming_checkpoints/` | Kafka consumer state transaction logs and offset commit deltas |
| **Analysis Modules** | `src/analysis/*.py` | Production Python analysis engines backing the 12 EDA notebooks |
| **EDA Notebooks** | `notebooks/eda/*.ipynb` | 12 research notebooks covering vehicle kinematics, tires, and statistics |
| **Evaluation Reports** | `reports/ml/` | Reconciled Phase 11.6 evaluation summaries and metric JSONs |
| **Architecture Audits**| `docs/` | Comprehensive technical audits and architecture documents |

---

## 14. Repository Structure

```
F1-Telemetry-Intelligence/
├── .env.example                       # Environment configuration template
├── .gitignore                         # Exclusions for virtual environments, caches, DBs
├── docker-compose.yml                 # PostgreSQL & Kafka container configurations
├── README.md                          # Primary project documentation
├── requirements-streaming.txt         # Dependencies for Kafka streaming engine
│
├── data/                              # Data directory
│   ├── metadata/                      # Schema specifications & data dictionaries
│   ├── processed/                     # Processed Parquet, cohort manifest & SQLite DB
│   │   ├── abu_dhabi_2024/            # Cleaned & resampled telemetry Parquet files
│   │   ├── features/                  # Canonical engineered features Parquet
│   │   ├── canonical_cohort_manifest.json # 34-lap clean cohort manifest
│   │   └── f1_telemetry.db            # Offline SQLite analytics database
│   ├── raw/                           # Raw FastF1 timing and lap CSV files
│   ├── spark_output/                  # Parquet outputs generated by Apache Spark
│   └── streaming_checkpoints/         # Micro-batch streaming checkpoint logs
│
├── docs/                              # Technical specifications and audit reports
│   ├── data_dictionary.md             # Canonical definitions of telemetry variables
│   ├── database_schema.md             # Star-schema dimensional documentation
│   ├── final_repository_engineering_audit.md # Ground-truth repository audit
│   └── ...                            # Detailed phase implementation reports
│
├── models/                            # Versioned ML model artifacts & metadata
│   ├── anomaly_detection/             # Isolation Forest model & metadata JSON
│   ├── driver_clustering/             # K-Means clustering model & metadata JSON
│   └── lap_prediction/                # Ridge regression model & metadata JSON
│
├── notebooks/                         # Research and exploratory data analysis
│   ├── eda/                           # 12 production EDA notebooks (01 to 12)
│   ├── features/                      # Feature engineering research notebook
│   └── ml_experiments/                # ML validation & model audit notebooks
│
├── reports/                           # Generated analytical plots, CSVs, and reports
│   ├── feature_engineering/           # Kinematic friction circles & RPM plots
│   └── ml/                            # ML evaluation metrics and reconciliation JSONs
│
├── scripts/                           # Database migration and verification scripts
│   ├── load_data.py                   # Automated database loader script
│   └── verify_api_and_dashboard_integration.py # API endpoint validation script
│
├── sql/                               # SQL DDL, migrations, and analytical views
│   ├── 01_create_database.sql         # Database initialization
│   ├── 02_create_tables.sql           # Table DDL
│   ├── analytics/                     # 8 analytical views (race, driver, telemetry)
│   └── marts/                         # Star-schema dimension and fact DDL
│
├── src/                               # Production Python source code
│   ├── analysis/                      # Reusable EDA and statistical validation engines
│   ├── api/                           # FastAPI application & 8 modular routers
│   ├── database/                      # DB connection & SQLite fallback engine
│   ├── features/                      # Physics-based feature extraction pipeline
│   ├── ingestion/                     # FastF1 loader & raw validation
│   ├── ml/                            # ML pipelines, model registry & inference
│   ├── preprocessing/                 # Cleaning, filtering & 1m spatial resampling
│   ├── spark/                         # PySpark batch analytics & transformations
│   └── streaming/                     # Kafka producer, consumer & schemas
│
├── tests/                             # Comprehensive automated test suites
│   ├── test_analysis.py               # EDA & statistical integrity tests
│   ├── test_api.py                    # FastAPI endpoint tests (requires PostgreSQL)
│   ├── test_features_pipeline.py      # Feature engineering pipeline tests
│   ├── test_ml.py                     # ML inference & model contract tests
│   ├── test_spark_aggregations.py     # Spark transformation & parity tests
│   ├── test_sqlite_fallback.py        # Offline SQLite data mart tests
│   └── test_streaming_config.py       # Kafka configuration & schema tests
│
└── tools/                             # Windows native Hadoop binaries & JDBC drivers
    ├── bin/                           # winutils.exe and hadoop.dll
    └── lib/                           # postgresql-42.7.3.jar
```

---

## 15. Installation & Setup

### Prerequisites
- **Python:** 3.10, 3.11, or 3.12 (Recommended: Python 3.11).
- **Java:** OpenJDK 21 LTS (Required for Apache Spark execution).
- **Docker:** Optional (Required only for live PostgreSQL and Kafka containers).

### Step 1: Clone Repository & Create Virtual Environment
```bash
git clone https://github.com/ridddhhimaaa/F1-Telemetry-Intelligence.git
cd F1-Telemetry-Intelligence

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate
```

### Step 2: Install Core Dependencies
```bash
pip install --upgrade pip
pip install -r requirements-streaming.txt
pip install fastapi uvicorn pydantic sqlalchemy psycopg2-binary scikit-learn pyarrow fastf1 pytest
```

### Step 3: Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Default configuration automatically uses the embedded SQLite fallback database (`data/processed/f1_telemetry.db`) if PostgreSQL is not running.

### Step 4: Run the FastAPI Microservice
```bash
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```
Access the interactive OpenAPI Swagger documentation at: [http://127.0.0.1:8000/api/docs](http://127.0.0.1:8000/api/docs).

### Step 5: Execute Individual Pipeline Components
- **Run Offline SQLite Marts:**
  ```bash
  pytest tests/test_sqlite_fallback.py
  ```
- **Execute ML Model Evaluation:**
  ```bash
  python -m src.ml.inference
  ```
- **Run Kafka Stream Simulation (Replay):**
  ```bash
  python -m src.streaming.producer --rate 100 --batch-size 50
  ```

---

## 16. Testing & Verification

The repository contains modular test suites separating offline code contracts from live-service integration tests.

### Retained Core Verification Suite (Offline)
The 47-test offline verification suite validates all core engineering logic without requiring external database or messaging brokers:
```bash
pytest tests/test_sqlite_fallback.py tests/test_ml.py tests/test_analysis.py tests/test_features_pipeline.py tests/test_streaming_config.py
```
**Test Results:** **47 passed in ~88s (100% pass rate, 0 failures)**
- `tests/test_sqlite_fallback.py`: **12/12 PASSED** (Validates 8 analytical data marts against local SQLite database).
- `tests/test_ml.py`: **13/13 PASSED** (Validates model loading, schema constraints, inference outputs, Ridge, KMeans, Isolation Forest).
- `tests/test_analysis.py`: **12/12 PASSED** (Validates statistical methods, correlation matrices, bootstrap intervals).
- `tests/test_features_pipeline.py`: **5/5 PASSED** (Validates corner, braking, and kinematic feature derivations).
- `tests/test_streaming_config.py`: **5/5 PASSED** (Validates Kafka producer/consumer buffer and connection settings).

### Live Integration Tests (Infrastructure Dependent)
- **`tests/test_api.py`:** Requires live PostgreSQL container running on `localhost:5432`. When PostgreSQL is offline, tests halt with `AssertionError: PostgreSQL must be running for API tests.` (The API itself is verified operational via `test_sqlite_fallback.py`).
- **`tests/test_streaming_connection.py`:** Requires live Kafka broker running on `localhost:9092`.

---

## 17. Known Limitations

In the interest of scientific and engineering rigor, the following limitations are explicitly documented:

1. **Single-Race Temporal Scope:** All telemetry is derived exclusively from the 2024 Abu Dhabi Grand Prix. Cross-circuit generalization, track temperature variations across seasons, and multi-year aerodynamic regulations are not represented.
2. **Small Machine Learning Cohort:** The Canonical Lap Cohort Policy strictly isolates 34 clean flying laps across 18 drivers. While mathematically clean, $N=34$ represents a small sample size for regression modeling, limiting model generalization.
3. **Negative $R^2$ in Lap Prediction:** Cross-validated Ridge regression produces $R^2 = -0.349$. While achieving a low absolute error ($\text{MAE} = 0.339\text{s}$), the negative $R^2$ demonstrates that linear models underfit tightly-bounded lap times across unseen drivers.
4. **Weak Clustering Separation:** K-Means clustering achieves a Silhouette score of $0.205$, reflecting the continuous nature of modern Formula 1 driving styles rather than distinct, separable clusters.
5. **Absence of Ground-Truth Anomaly Labels:** Isolation Forest detects statistical outliers ($3\%$ contamination), but detected events are not verified against team telemetry engineering debriefs.
6. **Local Spark Execution:** Apache Spark runs in `local[2]` mode on single-node instances rather than on a multi-node distributed cluster.
7. **Historical Replay vs. Live Telemetry:** Streaming pipelines simulate real-time ingestion by replaying historical Parquet records over Kafka, which does not capture real-world telemetry packet loss or hardware latency.
8. **No Web Dashboard:** The browser frontend was removed; all analytical outputs are accessed programmatically via REST endpoints, Parquet files, or notebooks.

---

## 18. Future Roadmap

- **Multi-Race & Multi-Season Expansion:** Ingest full-season telemetry across diverse circuit topologies (e.g., Monza high-speed, Monaco low-speed, Spa-Francorchamps elevation).
- **Hierarchical Mixed-Effects Models:** Implement Bayesian hierarchical models or driver fixed-effect regressions to better capture intra-driver variance and resolve negative $R^2$.
- **Deep Kinematic Telemetry Representation:** Explore 1D Convolutional Neural Networks (1D-CNN) and Recurrent Neural Networks (LSTM/GRU) on continuous distance-series telemetry traces.
- **Distributed Streaming Benchmarking:** Benchmark Kafka consumer throughput and Spark Streaming micro-batch latency under simulated multi-car full-race load ($20\text{ cars} \times 10\text{ Hz}$).
- **Automated CI/CD Pipeline:** Implement GitHub Actions running the 47-test core verification suite and automated model artifact integrity scans on push.

---

## 19. License & Acknowledgements

### License
This project is open-sourced under the **MIT License**. See `LICENSE` for details.

### Acknowledgements & Attribution
"This project uses the FastF1 Python package to access historical Formula 1 timing and telemetry data. We acknowledge the FastF1 developers and contributors for providing the library and its documentation. Data availability, usage and redistribution remain subject to the applicable source and provider terms."

### References & Links
- [FastF1 Documentation](https://docs.fastf1.dev/)
- [FastF1 Telemetry API Reference](https://docs.fastf1.dev/api_reference/telemetry.html)
- [FastF1 GitHub Repository](https://github.com/theOehrly/Fast-F1)

### Formula 1 Data Notice
Formula 1, F1, Grand Prix, and related marks are trademarks of Formula One Licensing B.V. FastF1 acts as an interface to access publicly broadcast timing feeds; neither FastF1 nor this project owns the underlying Formula 1 telemetry data. Telemetry and timing data accessed via FastF1 are historical and non-commercial, subject to Formula 1's terms of service and acceptable use policies.

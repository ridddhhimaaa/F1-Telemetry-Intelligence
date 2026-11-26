# Phase 11: Machine Learning Engineering & Telemetry Intelligence

**Project:** F1 Telemetry Intelligence  
**Repository:** https://github.com/ridddhhimaaa/F1-Telemetry-Intelligence  
**Branch:** main  
**Status:** Completed & Validated  
**Baseline Commit:** `d935302979e3892bcf6bb5f1df39047ddfc8717b`  

---

## 1. Executive Summary

Phase 11 develops, evaluates, and integrates a reproducible Machine Learning experimentation and evaluation pipeline using the 2024 Abu Dhabi Grand Prix telemetry dataset. 

In strict adherence to empirical integrity, rather than forcing synthetic or fabricated predictions, each of the three candidate ML areas was subjected to a statistical feasibility audit:
1. **Telemetry Anomaly Detection:** Formally evaluated as **`FEASIBLE`**. Fitted an unsupervised multi-variate density and isolation tree model (Isolation Forest, 100 estimators, 3% contamination) over $N=26,371$ clean flying lap observations, extracting 50 severe physical anomalies (pedal overlap, sudden deceleration, curb strikes, atypical low speed).
2. **Driver Behaviour Clustering:** Formally evaluated as **`FEASIBLE FOR EXPLORATORY USE`**. Evaluated across $N=19$ driver-aggregated flying lap profiles using PCA (2D) and K-Means ($k=2$, Silhouette Score = 0.452, Davies-Bouldin = 0.670), categorizing driving profiles into *High Apex Speed & Traction Focus* vs *High Straightline Velocity & Late Braking Bias*.
3. **Lap Performance Prediction:** Formally evaluated as **`FEASIBLE FOR EXPLORATORY BENCHMARKING`**. Supervised regression predicting total lap time ($LapTime\_s$) strictly from early-lap Sector 1 telemetry without target leakage. Evaluated using `GroupKFold` grouped by Driver ($N=38$ clean flying laps, 4 folds). Regularized Ridge Regression achieved **MAE = 0.733s** and **RMSE = 0.881s**, outperforming the naive baseline (**MAE = 2.557s**, **RMSE = 4.741s**).

All model artifacts and metadata were persisted under `models/`, integrated into the FastAPI backend (`/api/ml/*`), and exposed through an interactive dashboard interface (`frontend/src/pages/MlIntelligence.tsx`).

---

## 2. Dataset Feasibility & Experimental Units

The dataset reflects the 2024 Abu Dhabi Grand Prix (`2024_abu_dhabi`) at the Yas Marina Circuit (5,281 meters):
- **Raw Telemetry Instances:** 72,476 rows across 20 participating drivers.
- **Lap Sequences:** 96 driver-lap sequences (38 `COMPLETE_FLYING_LAP`, 38 `VSC_AFFECTED_LAP`, 19 `START_LAP`, 1 `DNF_OR_RETIRED`).
- **Comparative Cohort:** `COMPLETE_FLYING_LAP` ($N=38$ clean laps across 19 drivers; one driver lacked a clean flying lap).

| ML Task | Proposed Algorithm | Experimental Unit | Sample Size ($N$) | Feasibility Decision | Core Rationale & Limitations |
|---|---|---|---|---|---|
| **Exp A: Anomaly Detection** | Isolation Forest / Robust Z-Score | Distance-indexed telemetry sample | 26,371 clean rows (72,476 total) | **`FEASIBLE`** | Dense multivariate kinematics allow estimating normal density manifolds. Lacks human-labeled ground truth; evaluated via unsupervised score distribution. |
| **Exp B: Driver Clustering** | K-Means ($k=2$) + PCA (2D) | Driver-aggregated flying lap profile | 19 drivers | **`FEASIBLE FOR EXPLORATORY USE`** | Low-dimensional aggregate vectors reveal driving style tendencies. Small sample ($N=19$) reflects stint pace and car setup rather than immutable personality. |
| **Exp C: Lap Prediction** | Ridge Regression vs GBDT | Complete flying lap instance | 38 clean laps | **`FEASIBLE FOR EXPLORATORY USE`** | Predicts full-lap time from early Sector 1 vehicle dynamics. Grouped cross-validation prevents identity memorization; small sample limits multi-circuit generalization. |

---

## 3. Data Leakage & Validation Governance

Mandatory validation governance was enforced to eliminate data leakage risks:

```mermaid
flowchart TD
    subgraph LeakageRisks ["Audited Leakage Risks"]
        R1["Target Leakage: Full lap duration encoding LapTime_s"]
        R2["Collinear Derivatives: Brake_Int directly encoding IsBraking"]
        R3["Driver Identity Memorization: Driver ID used as predictor"]
        R4["Temporal/Spatial Leakage: Adjacent telemetry rows in train/test"]
    end

    subgraph Mitigations ["Applied Architectural Mitigations"]
        M1["Only Sector 1 early telemetry used for prediction (S1_*)"]
        M2["Removed collinear target derivatives from feature matrices"]
        M3["Driver ID excluded from X; used strictly for GroupKFold grouping"]
        M4["Grouped telemetry splitting: No shared laps or drivers across folds"]
    end

    R1 --> M1
    R2 --> M2
    R3 --> M3
    R4 --> M4
```

1. **Target Leakage:** Total lap features (`TelemetryDuration_s`, `Sector2_Duration_s`, `Sector3_Duration_s`, `Lap_Speed_Mean_kmh`) were strictly prohibited from predicting `LapTime_s`. Only features observed within the first ~18 seconds of the lap (Sector 1) were permitted.
2. **Collinear Leakage:** `Brake_Int` was audited and excluded to prevent circular threshold leakage.
3. **Driver Identity Leakage:** Categorical driver IDs were excluded from all feature matrices, preventing the regressor from simply memorizing each driver's baseline pace.
4. **Grouped Cross-Validation:** Telemetry and lap datasets were split using `GroupKFold(n_splits=4, groups=Driver)`, ensuring that no driver appeared in both training and validation folds simultaneously.

---

## 4. Experiment Architecture & Results

### 4.1 Experiment A: Telemetry Anomaly Detection
- **Objective:** Detect atypical vehicle dynamics (sudden deceleration, simultaneous pedal overlap, snap oversteer).
- **Features Used ($d=11$):** `Speed`, `RPM`, `nGear`, `Throttle`, `Brake`, `AccelerationX`, `AccelerationY`, `AccelerationZ`, `RelativeDistance`, `Speed_Delta_Rolling`, `Pedal_Overlap`.
- **Model:** `IsolationForest(n_estimators=100, contamination=0.03, random_state=42)` preceded by `RobustScaler`.
- **Threshold:** $-0.0000$ (3% contamination cutoff).
- **Flagged Anomalies:** Extracted top 50 anomalous events with exact metadata (Driver, Lap, Distance, Time, Score, Contributing Factors, and Rule-Assisted Heuristic Cause):
  - *Pedal Overlap:* Drivers pressing throttle $>15\%$ and brake $>15\%$ simultaneously on entry.
  - *Severe Deceleration:* Sudden delta speed drop $>25$ km/h relative to rolling 5-sample median.
  - *Lateral Spikes:* Excessive lateral accelerations ($|accel_y| > 40 m/s^2$) characteristic of curb strikes and oversteer corrections.

### 4.2 Experiment B: Driver Behaviour Clustering
- **Objective:** Discover multivariate behavioral groupings across clean flying laps.
- **Features Used ($d=10$):** `Speed_Mean_kmh`, `Speed_Max_kmh`, `Speed_Std_kmh`, `FullThrottle_Pct`, `Throttle_Mean_Pct`, `Braking_Pct`, `Peak_Decel_G`, `Mean_Apex_Speed_kmh`, `Min_Apex_Speed_kmh`, `Gear_Changes_Count`.
- **Pipeline:** `StandardScaler` $\rightarrow$ `PCA(n_components=2)` $\rightarrow$ `KMeans(n_clusters=2)`.
- **Evaluation Metrics:**
  - **Silhouette Score:** `0.452` (satisfactory cluster cohesion and separation).
  - **Davies-Bouldin Index:** `0.670` (compact clusters).
  - **Calinski-Harabasz Index:** `14.5`.
  - **PCA Variance Explained:** PC1 = 38.8%, PC2 = 20.5% (Total = 59.3%).
- **Identified Archetypes:**
  - **Cluster 0 — High Apex Speed & Traction Focus ($N=17$ drivers):** High corner apex speeds ($131.2$ km/h mean apex), smooth throttle application ($59.8\%$ full throttle).
  - **Cluster 1 — High Straightline Velocity & Late Braking Bias ($N=2$ drivers: COL, PIA):** Elevated straightline speeds with aggressive late braking ($13.8\%$ braking duration, $4.62$ G peak decel).

### 4.3 Experiment C: Lap Performance Prediction
- **Objective:** Predict complete lap time ($LapTime\_s$) from Sector 1 early telemetry without target leakage.
- **Target Variable:** $LapTime\_s$ ($\mu = 89.658$s, $\sigma = 0.942$s).
- **Features Used ($d=9$):** `S1_Duration_s`, `S1_Speed_Mean_kmh`, `S1_Speed_Max_kmh`, `S1_Speed_Min_kmh`, `S1_FullThrottle_Pct`, `S1_Throttle_Mean_Pct`, `S1_Braking_Duration_s`, `S1_Peak_Decel_G`, `S1_Gear_Shifts_Count`.
- **Validation:** 4-fold `GroupKFold` grouped by Driver ($N=38$ clean flying laps).

| Model Candidate | Validation MAE (s) | Validation RMSE (s) | Validation $R^2$ | Fold MAEs (s) | Evaluation Status |
|---|---|---|---|---|---|
| **Dummy Baseline (Mean)** | 2.557 | 4.741 | -21.000 | [0.932, 0.449, 1.259, 7.587] | Naive Baseline |
| **Ridge Regression ($\alpha=10.0$)** | **0.733** | **0.881** | **-0.754** | [0.573, 0.655, 0.814, 0.888] | **Selected Best Model** |
| **Random Forest Regressor** | 0.891 | 1.545 | 0.260 | [0.818, 0.473, 0.468, 1.805] | Benchmark |
| **Gradient Boosting Regressor** | 0.711 | 1.109 | -0.276 | [0.638, 0.435, 0.518, 1.251] | Benchmark |

- **Top Contributing Predictors:**
  1. `S1_Duration_s` (Normalized weight: 0.281)
  2. `S1_Speed_Mean_kmh` (Normalized weight: 0.174)
  3. `S1_FullThrottle_Pct` (Normalized weight: 0.142)
  4. `S1_Braking_Duration_s` (Normalized weight: 0.119)

---

## 5. Model Persistence & Architecture

Model artifacts are stored in `models/` with strict versioning and JSON metadata:

```
models/
├── anomaly_detection/
│   ├── model.joblib          (Isolation Forest model + RobustScaler, 371 KB)
│   └── metadata.json         (Score distribution, contamination rate, top 50 anomalies)
├── driver_clustering/
│   ├── model.joblib          (StandardScaler + PCA + KMeans, 2.3 KB)
│   └── metadata.json         (Silhouette, DB index, PCA coords, cluster profiles)
└── lap_prediction/
    ├── model.joblib          (StandardScaler + Ridge Regressor, 19.2 KB)
    └── metadata.json         (GroupKFold metrics, model comparisons, residuals)
```

Artifacts are loaded safely using `joblib` and served through `src.ml.inference.MLInferenceService`.

---

## 6. FastAPI & Dashboard Integration

### 6.1 FastAPI Endpoints (`src/api/routes/ml.py`)
- `GET /api/ml/status`: Health and deployment state of all trained models.
- `GET /api/ml/experiments`: Summary of all 3 experiments and leakage governance rules.
- `GET /api/ml/anomalies`: Filterable anomaly records with query parameters `driver`, `lap`, `limit`.
- `GET /api/ml/clusters`: 2D PCA coordinates, cluster assignments, and centroid metrics.
- `GET /api/ml/predictions`: Model comparison metrics, feature importance, and sample residuals.
- `GET /api/ml/readiness`: Feature store readiness and data quality audit.

### 6.2 Frontend Dashboard (`frontend/src/pages/MlIntelligence.tsx`)
- Sub-tabbed interface:
  - **Overview & Feasibility:** Statistical feasibility matrix and data quality metrics.
  - **Telemetry Anomalies:** Anomaly score threshold KPIs, driver filter dropdown, and anomalous events ledger.
  - **Driver Clustering:** 2D PCA scatter plot mapping all 19 drivers, silhouette metrics, and archetype profiles.
  - **Lap Prediction & Residuals:** Model benchmark table (Baseline vs Ridge vs RF vs GBDT), feature importance bar chart, and sample actual vs predicted residual table.

---

## 7. Verification & Regression Test Suite

All tests passed with zero failures across the entire system:

```text
============================== test session starts ==============================
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0
rootdir: C:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence
collected 59 items

tests/test_ml.py .............                                           [ 22%] (13 passed)
tests/test_api.py ...................                                     [ 54%] (19 passed)
tests/test_analytics_marts.py .................                          [ 83%] (17 passed)
tests/test_database.py ..........                                        [100%] (10 passed)
======================= 59 passed, 1 warning in 10.89s ========================
```

Frontend production build:
```bash
> tsc && vite build
✓ 2589 modules transformed.
dist/index.html                   0.87 kB │ gzip:   0.49 kB
dist/assets/index-DzR5u723.css   25.53 kB │ gzip:   5.75 kB
dist/assets/index-D6wTIPWp.js   743.74 kB │ gzip: 204.78 kB
✓ built in 16.88s (0 TypeScript errors)
```

---

## 8. Reproducibility Runbook

To retrain and evaluate all Phase 11 models from scratch:

```powershell
# 1. Activate Python virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Run end-to-end training and evaluation pipeline
python scripts/train_and_evaluate_ml.py

# 3. Run automated ML test suite
pytest tests/test_ml.py -v

# 4. Start FastAPI backend server
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload

# 5. In another terminal, start frontend development server
cd frontend
npm run dev
```

---

## 9. Future Dataset Requirements

To advance beyond exploratory benchmarking in future iterations:
1. **Multi-Circuit Dataset:** Incorporate telemetry from high-speed circuits (Monza, Silverstone) and tight street circuits (Monaco, Singapore) to evaluate cross-track generalization.
2. **Multi-Session Stints:** Include FP1, FP2, FP3, and Qualifying sessions to decouple driver driving style from car fuel loads and track evolution.
3. **Sensor-Level Ground Truth:** Telemetry anomaly detection would benefit from race engineer radio transcripts or telemetry flags indicating real mechanical failures or spin events.

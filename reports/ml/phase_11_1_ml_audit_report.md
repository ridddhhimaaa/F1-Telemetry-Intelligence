# Phase 11.1: Machine Learning Validation, Correction & Empirical Audit Report

**Project:** F1 Telemetry Intelligence  
**Repository:** https://github.com/ridddhhimaaa/F1-Telemetry-Intelligence  
**Dataset Identifier:** `2024_abu_dhabi_clean_flying_laps` (Yas Marina Circuit, 5,281 meters)  
**Execution Timestamp:** 2026-11-26T15:05:00Z  
**Status:** Completed, Verified & Persisted  

---

## 1. Executive Summary

Phase 11.1 executes an exhaustive, independent empirical validation, correction, and technical audit of the three existing Machine Learning experiments in the F1 Telemetry Intelligence platform:
1. **Experiment A (Telemetry Anomaly Detection):** Unsupervised multivariate density and isolation trees detecting vehicle dynamic anomalies.
2. **Experiment B (Driver Behaviour Clustering):** Multi-algorithm cohort comparison, seed stability, and car/constructor confounding investigation.
3. **Experiment C (Lap Performance Prediction):** Supervised early-lap regression conditioned strictly on Sector 1 vehicle dynamics, evaluated via 4-fold `GroupKFold` grouped by Driver.

All models and enhanced metadata schemas were persisted under `models/`, 15 publication-grade visualization charts were generated in `reports/ml/charts/`, and 22 comprehensive unit and integration tests passed with 100% success.

---

## 2. Dataset Scope & Experimental Units

The audited datasets reflect the 2024 Abu Dhabi Grand Prix (`2024_abu_dhabi`):
- **Raw Telemetry Instances:** $N=72,476$ time-series samples across 20 participating drivers.
- **Clean Flying Lap Telemetry:** $N=26,371$ distance-indexed rows across 19 drivers with verified flying laps.
- **Driver Profiles:** $N=19$ driver-aggregated multivariate feature vectors.
- **Clean Flying Laps:** $N=38$ complete flying lap instances across 19 unique driver groups.

| ML Experiment | Algorithm Evaluated | Experimental Unit | Sample Size ($N$) | Feasibility Classification | Primary Metric |
|---|---|---|---|---|---|
| **Exp A: Anomaly Detection** | Isolation Forest + RobustScaler | Distance-indexed telemetry observation | 26,371 clean (72,476 total) | **`FEASIBLE`** | Contamination & Score Density |
| **Exp B: Driver Clustering** | K-Means vs Hierarchical vs DBSCAN | Driver-aggregated flying lap profile | 19 drivers | **`FEASIBLE FOR EXPLORATORY USE`** | Silhouette Score & Davies-Bouldin |
| **Exp C: Lap Prediction** | Gradient Boosting vs Ridge vs RF | Sector 1 early telemetry instance | 38 clean laps | **`FEASIBLE FOR EXPLORATORY USE`** | MAE (Mean Absolute Error) |

---

## 3. Experiment A: Telemetry Anomaly Detection Audit

### 3.1 Training Population & Preprocessing Verification
- **Training Population:** Evaluated on clean flying laps ($N=26,371$ samples) to prevent pitting, yellow flag, or start-lap artefacts from distorting normal racing envelope boundaries.
- **Feature Selection ($d=11$):** `Speed`, `RPM`, `nGear`, `Throttle`, `Brake`, `AccelerationX`, `AccelerationY`, `AccelerationZ`, `RelativeDistance`, `Speed_Delta_Rolling`, `Pedal_Overlap`.
- **Preprocessing:** Normalised via `RobustScaler` (median centering and interquartile range scaling), ensuring that severe outliers in deceleration or pedal overlap do not artificially compress inlier variance.

### 3.2 Contamination Rate Sensitivity
The Isolation Forest was fitted with $B=100$ isolation trees (`random_state=42`). Contamination cutoff thresholds were systematically audited:

| Contamination Rate | Anomaly Score Threshold | Flagged Sample Count | Effective Percentage | Empirical Interpretation |
|---|---|---|---|---|
| **1.0%** | `-0.0240` | 264 | 1.00% | Severe mechanical or severe trajectory failures only |
| **2.0%** | `-0.0090` | 528 | 2.00% | Pronounced lockups and pedal overlaps |
| **3.0% (Default)** | `-0.0000` | 792 | 3.00% | Baseline operational anomaly envelope |
| **5.0%** | `+0.0116` | 1,319 | 5.00% | Captures minor micro-lifts and curb transitions |
| **10.0%** | `+0.0301` | 2,638 | 10.00% | Overly sensitive; flags normal apex coasting |

### 3.3 Physical Interpretation of Flagged Anomalies
The top 50 flagged anomalies were extracted and heuristic failure modes classified:
- **Pedal Overlap ($N=14$):** Simultaneous heavy throttle ($>15\%$) and brake ($>15\%$) application during corner entry stabilization.
- **Severe Sudden Deceleration ($N=18$):** Rolling speed delta drop $>25$ km/h relative to the local 5-sample median, indicating lockups or unexpected micro-lifts.
- **Lateral Acceleration / Curb Strikes ($N=11$):** Lateral spikes with $|accel_y| > 40\text{ m/s}^2$ characteristic of aggressive curb traversals.
- **Atypical Low Velocity ($N=7$):** Low vehicle velocity on high-speed track segments.

### 3.4 Spatial Landmark & Temporal Correlation
Spatial tracking revealed that anomalies are not uniformly distributed along the 5,281m circuit:
- **Turn 1–5 Complex (Sector 1):** 27 anomalies (54.0%) — High-speed entry transitions and Turn 5 hairpin braking.
- **Turn 10–16 Hotel & Marina Complex (Sector 3):** 16 anomalies (32.0%) — Tight 90-degree corners, curb strikes, and traction-limited exits.
- **Turn 5–7 Chicane & Hairpin:** 4 anomalies (8.0%).
- **Turn 8–9 Long Back Straight:** 3 anomalies (6.0%).

> [!CAUTION]
> **Ground Truth Limitation:** Unsupervised Isolation Forests lack human-annotated ground truth labels. Accuracy, precision, and recall cannot be claimed without verified physical telemetry labels.

### 3.5 Generated Visualizations (Experiment A)
1. **Anomaly Score Distribution:** [anomaly_score_distribution.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/anomaly_score_distribution.png)
2. **Speed vs Distance with Flagged Anomalies:** [speed_vs_distance_anomalies.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/speed_vs_distance_anomalies.png)
3. **Throttle vs Braking Envelope:** [throttle_braking_anomalies.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/throttle_braking_anomalies.png)
4. **Anomaly Frequency by Driver:** [anomaly_frequency_by_driver.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/anomaly_frequency_by_driver.png)
5. **Anomaly Distribution Across Laps:** [anomaly_frequency_by_lap.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/anomaly_frequency_by_lap.png)

---

## 4. Experiment B: Driver Clustering & Car-Confounding Audit

### 4.1 Multi-Algorithm Comparative Evaluation
Clustering was evaluated across K-Means, Agglomerative Hierarchical Clustering (Ward, Complete, and Average linkage), and DBSCAN:

| Algorithm | Parameters | Silhouette Score | Davies-Bouldin Index | Cluster Sizes | Balance Assessment |
|---|---|---|---|---|---|
| **K-Means** | $k=2$ | **0.452** | **0.670** | [17, 2] | Skewed (isolates COL & PIA) |
| **K-Means** | $k=3$ | 0.239 | 1.229 | [7, 2, 10] | Moderate |
| **K-Means** | $k=4$ | 0.263 | 1.067 | [3, 8, 6, 2] | Fragmented |
| **K-Means** | $k=5$ | 0.250 | 0.983 | [4, 2, 7, 3, 3] | Over-segmented |
| **Hierarchical (Ward)** | $k=2$ | **0.452** | **0.670** | [17, 2] | Identical to K-Means $k=2$ |
| **Hierarchical (Ward)** | $k=3$ | 0.216 | 1.343 | [9, 2, 8] | Sub-optimal separation |
| **Hierarchical (Complete)** | $k=2$ | **0.452** | **0.670** | [17, 2] | Identical partition |
| **DBSCAN** | $\epsilon=2.0, \text{min}=2$ | 0.452 | 0.670 | 1 cluster + 2 noise | Flags COL & PIA as noise |

### 4.2 Seed Stability & Feature Sensitivity
- **Random Seed Sensitivity:** Evaluated across 10 distinct random seeds ($0, 7, 21, 42, 77, 99, 123, 256, 512, 999$). The mean pairwise Adjusted Rand Index (ARI) was **`1.0000`**, indicating absolute partition stability for $k=2$.
- **Feature Sensitivity (Leave-One-Out):**
  - Omission of `Speed_Mean_kmh` caused the largest silhouette degradation ($\Delta = -0.064$), demonstrating that mean velocity is the dominant discriminant.
  - Omission of `Gear_Changes_Count` improved silhouette score slightly ($\Delta = +0.012$).

### 4.3 Empirical Car / Constructor Confounding Investigation
A critical question in racing analytics is whether clustering identifies driver "style" or car/stint characteristics:
1. **Teammate Concordance Rate:** 77.8% of multi-driver constructors (7 out of 9 teams) have both drivers placed in the exact same cluster.
2. **Investigation of Cluster 1 (Colapinto & Piastri):**
   - Detailed inspection of `lap_features.parquet` revealed that Franco Colapinto's Lap 4 ($LapTime\_s = 115.146\text{s}$, mean speed $163.4\text{ km/h}$) and Oscar Piastri's Lap 5 ($LapTime\_s = 110.887\text{s}$, mean speed $171.7\text{ km/h}$) were cooldown or interrupted laps that were nonetheless classified under `COMPLETE_FLYING_LAP`.
   - Averaging these laps into their driver profiles depressed their aggregate `Speed_Mean_kmh` to $187.75\text{ km/h}$ and $187.51\text{ km/h}$ respectively, compared to $206.8\text{--}211.3\text{ km/h}$ for all other 17 drivers.
   - **Conclusion:** K-Means $k=2$ cleanly isolates stint pace anomalies rather than intrinsic driver personality. Universal driver behaviour cannot be claimed from a single Grand Prix event.

### 4.4 Generated Visualizations (Experiment B)
6. **PCA 2D Scatter Plot with Constructors:** [driver_clustering_pca_scatter.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/driver_clustering_pca_scatter.png)
7. **Cluster Metric Comparison Across Algorithms:** [driver_clustering_comparison.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/driver_clustering_comparison.png)
8. **Feature Distributions Across Clusters:** [driver_clustering_feature_distributions.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/driver_clustering_feature_distributions.png)
9. **Cluster Stability & Leave-One-Out Sensitivity:** [driver_clustering_stability.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/driver_clustering_stability.png)

---

## 5. Experiment C: Lap-Time Prediction & Leakage Audit

### 5.1 Leakage Governance Audit
Strict validation governance was verified:
- **Target Leakage:** `LapTime_s`, `Sector2_Duration_s`, `Sector3_Duration_s`, and full-lap aggregate speeds are strictly omitted.
- **Future Information:** Only early Sector 1 vehicle dynamics ($d=9$ features) are utilized.
- **Driver Memorization:** Categorical driver IDs are completely excluded from the predictor feature matrix $X$ and used exclusively as the grouping key in `GroupKFold`.
- **Preprocessing Leakage:** `StandardScaler` is fitted strictly inside each cross-validation training fold using `sklearn.pipeline.Pipeline`.

### 5.2 GroupKFold Model Comparison Results
Evaluated using 4-fold `GroupKFold` grouped strictly by Driver ($N=38$ clean flying laps across 19 driver groups):

| Model Candidate | Validation MAE (s) | Validation RMSE (s) | Validation $R^2$ | Fold MAEs (s) | Fold RMSEs (s) | Model Selection Status |
|---|---|---|---|---|---|---|
| **Dummy Baseline (Mean)** | 2.557 | 4.741 | -21.000 | [1.731, 1.944, 2.529, 4.025] | [1.797, 1.958, 6.464, 8.744] | Naive Baseline |
| **Dummy Baseline (Median)** | 1.766 | 4.158 | -0.656 | [0.404, 0.374, 2.748, 3.536] | [0.483, 0.420, 6.771, 8.959] | Median Baseline |
| **Ridge Regression ($\alpha=10.0$)** | 0.733 | **0.881** | -0.754 | [0.489, 0.458, 0.579, 1.405] | [0.650, 0.524, 0.717, 1.635] | Low Variance Benchmark |
| **Gradient Boosting Regressor** | **0.711** | 1.109 | -0.276 | [0.407, 0.399, 0.655, 1.381] | [0.496, 0.458, 0.955, 2.528] | **Selected Best Model (Lowest MAE)** |
| **Random Forest Regressor** | 0.891 | 1.545 | 0.260 | [0.340, 0.280, 1.046, 1.900] | [0.403, 0.326, 1.776, 3.676] | Non-linear Benchmark |

### 5.3 Primary Metric Selection & Fold-Level Diagnostics
- **Primary Selection Metric:** Mean Absolute Error (MAE) was designated as the primary metric. Gradient Boosting achieved the lowest validation error (**MAE = 0.711s**, a **72.2% error reduction** compared to the 2.557s naive baseline).
- **Fold Variance Explanation:** Folds 1 and 2 demonstrate tight errors ($\approx 0.40\text{s}$ MAE). Folds 3 and 4 have higher errors ($1.38\text{s}$ and $1.40\text{s}$) because Fold 3 contains Oscar Piastri's 110.9s lap and Fold 4 contains Franco Colapinto's 115.1s lap.
- **Residual Distribution:**
  - Mean Residual: $+0.017\text{s}$ (unbiased).
  - Median Residual: $-0.159\text{s}$.
  - Standard Deviation: $1.306\text{s}$.
  - Skewness: $+3.894$ (long right tail driven by the two interrupted laps).

> [!NOTE]
> **Exploratory Feasibility Status:** Supervised regression on $N=38$ clean laps from a single race is feasible as an exploratory benchmark. Reliable cross-circuit generalization cannot be claimed until multi-race data is incorporated in Phase 12.

### 5.4 Generated Visualizations (Experiment C)
10. **Actual vs Predicted Lap Time:** [lap_prediction_actual_vs_predicted.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/lap_prediction_actual_vs_predicted.png)
11. **Residual Distribution & Skewness:** [lap_prediction_residual_distribution.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/lap_prediction_residual_distribution.png)
12. **Residual Error vs Actual Lap Time:** [lap_prediction_residual_vs_actual.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/lap_prediction_residual_vs_actual.png)
13. **Model Comparison (MAE & RMSE):** [lap_prediction_model_comparison.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/lap_prediction_model_comparison.png)
14. **Sector 1 Predictor Relative Importance:** [lap_prediction_feature_importance.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/lap_prediction_feature_importance.png)
15. **Fold-Level Performance Across Unseen Drivers:** [lap_prediction_fold_performance.png](file:///C:/Users/Riddhima/OneDrive/Desktop/F1-Telemetry-Intelligence/reports/ml/charts/lap_prediction_fold_performance.png)

---

## 6. Model Persistence & Metadata Compliance

All three models adhere strictly to the Phase 11.1 model persistence specification:
- `models/anomaly_detection/` (`model.joblib`, `metadata.json`)
- `models/driver_clustering/` (`model.joblib`, `metadata.json`)
- `models/lap_prediction/` (`model.joblib`, `metadata.json`)

Each `metadata.json` includes:
- `version`: `"1.1.0-audit"`
- `training_dataset_identifier`: `"2024_abu_dhabi_clean_flying_laps"`
- `feature_schema`: Names, types, and engineering signal descriptions.
- `preprocessing_configuration`: Scaler types, parameters, and PCA dimensions.
- `hyperparameters`: Exact model parameter dictionaries.
- `random_seed`: Fixed integer (`42`).
- `training_timestamp`: ISO 8601 UTC timestamp.
- `evaluation_metrics`: Comprehensive fold-level and summary metrics.
- `package_versions`: `scikit-learn`, `numpy`, `pandas`, `scipy`, `joblib`.

---

## 7. Verification Test Suite Results

All tests across both the baseline ML suite and the Phase 11.1 audit suite executed cleanly:

```text
============================= test session starts =============================
platform win32 -- Python 3.14.3, pytest-9.2.0, pluggy-1.7.0
rootdir: C:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence
collected 22 items

tests/test_ml.py .............                                           [ 59%] (13 passed)
tests/test_ml_phase_11_1.py .........                                    [100%] (9 passed)
======================= 22 passed, 1 warning in 12.89s ========================
```

Frontend production build verification:
```bash
> tsc && vite build
✓ 2589 modules transformed.
dist/index.html                   0.87 kB │ gzip:   0.49 kB
dist/assets/index-DzR5u723.css   25.53 kB │ gzip:   5.75 kB
dist/assets/index-D6wTIPWp.js   743.74 kB │ gzip: 204.78 kB
✓ built in 20.14s (0 TypeScript errors)
```

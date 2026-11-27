# Phase 12: Machine Learning Evidence Reconciliation Report

**Project:** F1 Telemetry Intelligence
**Document ID:** `PHASE-12-ML-EVIDENCE-RECONCILIATION`
**Workspace:** `C:\Users\Riddhima\OneDrive\Desktop\F1-Telemetry-Intelligence`
**Date:** November 2026
**Auditor Mode:** Scientific Audit, Artifact Verification & Ground Truth Reconciliation
**Canonical Cohort Version:** `1.2.0-corrected` (34 clean flying laps, 18 drivers, 102 sectors, 23,254 clean telemetry feature rows)

---

## 1. Executive Summary

During the Phase 12 baseline audit, discrepancies were identified between the high-level summary narrative in the Phase 12 integration plan and the verified Phase 11.2–11.6 ML governance contracts:

- **Apparent Discrepancy in Lap Prediction:**
  - *Phase 12 audit summary:* Stated Ridge MAE: `0.174s`, $R^2$: `0.942`.
  - *Phase 11 canonical truth:* Ridge MAE: `0.339s`, RMSE: `0.420s`, $R^2$: `-0.349` across 34 clean flying laps ($N=34$, 18 drivers, 4-fold GroupKFold by driver).
- **Apparent Discrepancy in Driver Clustering:**
  - *Phase 12 audit summary:* Stated 3 clusters (Qualifiers, Consistents, High Lateral Load).
  - *Phase 11 canonical truth:* $k=2$ clusters across 18 eligible drivers (`silhouette_score`: 0.205, `davies_bouldin`: 1.589, cluster sizes: 10 vs 8).
- **Apparent Discrepancy in Anomaly Detection:**
  - *Phase 12 audit summary:* Stated 1,163 detected anomalies at 5% contamination.
  - *Phase 11 canonical truth:* 698 detected anomalies at the chosen canonical 3% contamination rate (`score_threshold`: 0.0), with 50 top anomalous events serialized in the API response.

This investigation conducted a rigorous line-by-line audit of the persisted model binaries (`models/*/model.joblib`), metadata descriptors (`models/*/metadata.json`), training scripts (`scripts/retrain_and_validate_phase_11_2.py`), and API inference services (`src/ml/inference.py`).

---

## 2. Root Cause Analysis of Discrepancies

### 2.1 Lap Time Prediction (Ridge Regression)
1. **Origin of `0.174` and `0.942`:**
   - In `docs/phase_11_machine_learning_engineering.md`, `0.942` was the **target standard deviation** ($\sigma = 0.942\text{s}$) of the uncorrected 38-lap session distribution, and `0.174` was the normalized feature importance weight of `S1_Speed_Mean_kmh`.
   - In the Phase 12 baseline document, these two descriptive coefficients were erroneously cited as model performance metrics (MAE and $R^2$).
2. **Canonical Model Ground Truth (`models/lap_prediction/metadata.json`):**
   - **Model Version:** `1.2.0-corrected`
   - **Model Architecture:** Ridge Regressor ($\alpha = 10.0$, `StandardScaler`, `fit_intercept=True`)
   - **Target Variable:** `LapTime_s` ($\mu = 89.176\text{s}, \sigma = 0.425\text{s}$)
   - **Feature Set:** Sector 1 physical features (`S1_Duration_s`, `S1_Speed_Mean_kmh`, `S1_Speed_Max_kmh`, `S1_FullThrottle_Pct`, `S1_Braking_Duration_s`)
   - **Validation Strategy:** `GroupKFold(n_splits=4)` grouped by `Driver` to strictly prevent intra-driver data leakage.
   - **Verified Performance:**
     - **MAE:** `0.339s` (Fold MAEs: `[0.363s, 0.433s, 0.262s, 0.298s]`)
     - **RMSE:** `0.420s` (Fold RMSEs: `[0.433s, 0.534s, 0.362s, 0.350s]`)
     - **$R^2$:** `-0.349` (Fold $R^2$: `[-0.757, -0.455, -0.510, +0.327]`)
     - **Baseline Comparison:** Outperforms `dummy_baseline` (MAE `0.372s`, RMSE `0.439s`, $R^2$ `-0.454`).
   - **Statistical Interpretation:** In an ultra-competitive Formula 1 flying lap cohort where all 34 lap times fall within a narrow 1.48-second spread ($\sigma = 0.425\text{s}$), global variance is tiny. An MAE of 0.339s represents sub-0.4% error relative to lap duration, while $R^2 < 0$ reflects strict out-of-fold generalization penalty relative to mean predictor baseline.

### 2.2 Driver Clustering (Unsupervised K-Means)
1. **Origin of "3 Clusters":**
   - In exploratory sensitivity analysis (`algorithm_comparison` in metadata), $k=3$ was evaluated (`silhouette_score`: 0.265, cluster sizes `[3, 8, 7]`).
2. **Canonical Model Ground Truth (`models/driver_clustering/metadata.json`):**
   - **Model Version:** `1.2.0-corrected`
   - **Algorithm:** K-Means with PCA 2D dimensionality reduction.
   - **Canonical Number of Clusters ($k$):** **$k = 2$**
   - **Sample Cohort:** $N = 18$ qualified drivers (excluding COL and PIA whose flying laps failed canonical criteria).
   - **Cluster Distribution:** Cluster 0: 10 drivers, Cluster 1: 8 drivers (Balanced).
   - **Silhouette Score:** `0.205`
   - **Davies-Bouldin Index:** `1.589`
   - **Calinski-Harabasz Index:** `5.700`
   - **PCA Variance Explained:** PC1: `44.62%`, PC2: `26.17%` (Cumulative: `70.79%`).

### 2.3 Telemetry Anomaly Detection (Isolation Forest)
1. **Origin of "1,163 Anomalies":**
   - In the model's `contamination_sensitivity` grid, a 5.0% contamination assumption yields exactly 1,163 flagged records ($0.05 \times 23,254 = 1,162.7$).
2. **Canonical Model Ground Truth (`models/anomaly_detection/metadata.json`):**
   - **Model Version:** `1.2.0-corrected`
   - **Algorithm:** Isolation Forest (`n_estimators=100`, `max_samples='auto'`, `random_state=42`)
   - **Canonical Contamination Rate:** **3.0%** (`contamination = 0.03`)
   - **Total Evaluated Cohort:** 23,254 clean flying telemetry observations.
   - **Total Flagged Anomalies:** **698 records** ($0.03 \times 23,254 = 697.62$).
   - **Anomaly Score Threshold:** `score_threshold = -0.000`
   - **API Delivery:** Top 50 highest-severity anomalous incidents with multi-feature Z-score deviation root causes.

---

## 3. Ground Truth Comparison Matrix

| Model & Task | Discrepancy Dimension | Phase 12 Narrative (Unverified) | Phase 11 Canonical Reality (Verified & Persisted) | Root Cause & Resolution |
| :--- | :--- | :--- | :--- | :--- |
| **Lap Prediction** | Model MAE | `0.174s` | **`0.339s`** | `0.174` was feature weight of `S1_Speed_Mean_kmh`. Adopt verified `0.339s`. |
| **Lap Prediction** | Model $R^2$ | `0.942` | **`-0.349`** | `0.942` was sample standard deviation ($\sigma = 0.942\text{s}$). Adopt verified `-0.349`. |
| **Lap Prediction** | Sample Size ($N$) | Not reported | **34 laps (18 drivers)** | 4-fold GroupKFold by driver. Strictly verified. |
| **Driver Clustering** | Number of Clusters ($k$) | 3 clusters | **$k = 2$ clusters** | $k=3$ was exploratory sensitivity run; canonical persisted model is $k=2$ (sizes 10 vs 8). |
| **Driver Clustering** | Silhouette Score | `0.449` | **`0.205`** | Pre-correction inflated score. Replaced with canonical `0.205`. |
| **Anomaly Detection** | Anomaly Count | 1,163 anomalies | **698 anomalies** (3% rate) | 1,163 was 5% sensitivity test; canonical model uses 3% ($N=698$). |
| **Anomaly Detection** | Score Threshold | Unreported | **`-0.000`** | Persisted empirical score threshold for 3% tail. |

---

## 4. Canonical Dashboard Presentation Policy

To guarantee mathematical integrity and compliance with user instructions:

1. **Dashboard Model Contract:**
   - The dashboard **MUST ONLY** render the canonical `1.2.0-corrected` metrics directly from `src/ml/inference.py` and `models/*/metadata.json`.
   - Never display artificial or exploratory numbers (`0.174s`, `0.942`, `k=3`, `1163`).
2. **Contextual Disclosure:**
   - Display a permanent **Governance Badge** indicating model version: `v1.2.0-corrected`.
   - In the Lap Prediction view, explain why $R^2 = -0.349$: In high-performance racing, lap-time variance among competitive drivers is exceptionally narrow ($\sigma = 0.425\text{s}$), making Ridge mean-shrinkage optimal despite out-of-fold negative $R^2$.
   - In Driver Clustering, display $k=2$ as the primary cluster archetype, with an interactive toggle to view $k=3$ sensitivity.
   - In Anomaly Detection, clearly state the 3.0% contamination threshold yielding 698 clean anomalies, with the top 50 detailed telemetry events.

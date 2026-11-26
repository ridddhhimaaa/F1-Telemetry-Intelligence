# Phase 11.1 Completion Report: ML Validation, Correction & Empirical Audit

**Project:** F1 Telemetry Intelligence  
**Repository:** https://github.com/ridddhhimaaa/F1-Telemetry-Intelligence  
**Branch:** main  
**Status:** Completed, Verified & Persisted  

---

## 1. Overview of Phase 11.1

Phase 11.1 executes an exhaustive empirical audit and correction of the three Phase 11 Machine Learning experiments:
1. **Experiment A (Telemetry Anomaly Detection):** Verified training population ($N=26,371$ clean flying lap rows), RobustScaler preprocessing, contamination sensitivities (1%, 2%, 3%, 5%, 10%), spatial tracking (54% in Sector 1, 32% in Sector 3), and physical failure mode heuristics (pedal overlap, sudden deceleration, curb strikes, low velocity). Documented that no ground-truth accuracy can be claimed for unsupervised anomaly detection.
2. **Experiment B (Driver Behaviour Clustering):** Compared K-Means ($k \in [2, 5]$) against Hierarchical Agglomerative Clustering (Ward, Complete, Average) and DBSCAN. Confirmed partition stability via 10 random seeds (mean ARI = 1.0000). Investigated car/constructor confounding: 77.8% teammate concordance, and discovered that Colapinto and Piastri's separation in Cluster 1 was driven by interrupted/cooldown laps (115.1s and 110.9s) included in `COMPLETE_FLYING_LAP`, rather than intrinsic driver personality.
3. **Experiment C (Lap-Time Prediction):** Evaluated early-lap Sector 1 regression models against target leakage, future-sector leakage, driver memorization, and preprocessing leakage using 4-fold `GroupKFold` grouped strictly by Driver. Gradient Boosting achieved **MAE = 0.711s** (primary metric) and Ridge achieved **RMSE = 0.881s**, outperforming the naive baseline (MAE = 2.557s, RMSE = 4.741s). Reported fold-level MAE/RMSE and complete residual distribution statistics honestly.

---

## 2. Deliverables Summary

- **Source Code Updates:**
  - `src/ml/anomaly_detection.py`: Contamination sensitivity, spatial landmark analysis, frequency aggregation.
  - `src/ml/driver_clustering.py`: Multi-algorithm comparison, seed stability (ARI), feature ablation sensitivity, constructor confounding.
  - `src/ml/lap_prediction.py`: MAE primary metric selection, fold-level MAE/RMSE/R² reporting, residual distributions.
  - `src/ml/model_registry.py`: Mandatory persistence metadata schema (version, dataset ID, schema, preprocessing, hyperparameters, seed, timestamp, metrics, package versions).
- **Audit Execution Pipeline:**
  - `scripts/audit_and_validate_ml_phase_11_1.py`: Standalone, reproducible audit pipeline generating all models and artifacts.
- **Jupyter Notebook:**
  - `notebooks/ml_experiments/01_phase_11_1_ml_validation_audit.ipynb`: Self-contained interactive audit notebook.
- **Visualizations (15 Charts Generated):**
  - Stored in `reports/ml/charts/`:
    1. `anomaly_score_distribution.png`
    2. `speed_vs_distance_anomalies.png`
    3. `throttle_braking_anomalies.png`
    4. `anomaly_frequency_by_driver.png`
    5. `anomaly_frequency_by_lap.png`
    6. `driver_clustering_pca_scatter.png`
    7. `driver_clustering_comparison.png`
    8. `driver_clustering_feature_distributions.png`
    9. `driver_clustering_stability.png`
    10. `lap_prediction_actual_vs_predicted.png`
    11. `lap_prediction_residual_distribution.png`
    12. `lap_prediction_residual_vs_actual.png`
    13. `lap_prediction_model_comparison.png`
    14. `lap_prediction_feature_importance.png`
    15. `lap_prediction_fold_performance.png`
- **Testing & Quality Assurance:**
  - `tests/test_ml_phase_11_1.py`: 9 comprehensive audit tests (22 total ML tests passing).
  - Frontend TypeScript build: 0 errors.

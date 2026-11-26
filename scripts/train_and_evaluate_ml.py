"""
End-to-End Training and Evaluation Pipeline for Phase 11 ML Models.
Executes Anomaly Detection, Driver Clustering, and Lap Prediction experiments,
validates leakage governance, and persists model artifacts and metadata.
"""

import sys
from pathlib import Path
import pandas as pd
import numpy as np

# Ensure project root is in sys.path
root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from src.ml.data_validation import audit_dataset_feasibility, audit_leakage_risks
from src.ml.feature_pipeline import TelemetryFeaturePipeline
from src.ml.anomaly_detection import TelemetryAnomalyDetector
from src.ml.driver_clustering import DriverBehaviourClusterer
from src.ml.lap_prediction import LapPerformancePredictor
from src.ml.evaluation import calculate_anomaly_summary
from src.ml.model_registry import ModelRegistry


def run_pipeline():
    print("=" * 80)
    print("F1 TELEMETRY INTELLIGENCE: PHASE 11 ML PIPELINE EXECUTION")
    print("=" * 80)

    # 1. Load Data
    print("\n[Step 1/5] Loading canonical feature datasets...")
    telem_path = root_dir / "data" / "processed" / "features" / "telemetry_features.parquet"
    lap_path = root_dir / "data" / "processed" / "features" / "lap_features.parquet"
    sector_path = root_dir / "data" / "processed" / "features" / "sector_features.parquet"

    telemetry_df = pd.read_parquet(telem_path)
    lap_features_df = pd.read_parquet(lap_path)
    sector_features_df = pd.read_parquet(sector_path)

    print(f"  - Telemetry features shape: {telemetry_df.shape}")
    print(f"  - Lap features shape:       {lap_features_df.shape}")
    print(f"  - Sector features shape:    {sector_features_df.shape}")

    # 2. Feasibility & Leakage Audit
    print("\n[Step 2/5] Running Feasibility Audit and Leakage Verification...")
    feasibility = audit_dataset_feasibility(telemetry_df, lap_features_df)
    for task_k, f_assess in feasibility.items():
        print(f"  * {f_assess.task_name}: {f_assess.feasibility_status} (N={f_assess.sample_size:,})")

    pipeline = TelemetryFeaturePipeline()
    registry = ModelRegistry(root_dir / "models")

    # 3. Experiment A: Telemetry Anomaly Detection
    print("\n[Step 3/5] Executing Experiment A: Telemetry Anomaly Detection...")
    X_telem, meta_telem = pipeline.prepare_anomaly_features(
        telemetry_df, lap_features_df, clean_only=True
    )
    print(f"  - Clean flying lap telemetry observations: N={len(X_telem):,}")

    detector = TelemetryAnomalyDetector(
        algorithm="isolation_forest",
        contamination=0.03,
        random_state=42
    )
    detector.fit(X_telem)
    scores = detector.score_samples(X_telem)
    score_dist = calculate_anomaly_summary(scores, contamination=0.03)
    flagged_anomalies = detector.get_flagged_anomalies(X_telem, meta_telem, top_n=50)

    print(f"  - Model fitted: IsolationForest (100 estimators, contamination=0.03)")
    print(f"  - Anomaly score threshold: {score_dist['score_threshold']:.4f}")
    print(f"  - Flagged anomalies extracted: {len(flagged_anomalies)} events")

    # Persist Anomaly Artifacts
    anomaly_meta = {
        "task": "telemetry_anomaly_detection",
        "algorithm": "isolation_forest",
        "contamination": 0.03,
        "sample_size": len(X_telem),
        "score_distribution": score_dist,
        "feature_names": list(X_telem.columns),
        "flagged_anomalies": flagged_anomalies,
        "feasibility": {
            "status": feasibility["anomaly_detection"].feasibility_status,
            "rationale": feasibility["anomaly_detection"].rationale,
            "limitations": feasibility["anomaly_detection"].limitations
        }
    }
    registry.save_artifact("anomaly_detection", detector, anomaly_meta)
    print("  -> Saved artifact to models/anomaly_detection/")

    # 4. Experiment B: Driver Behaviour Clustering
    print("\n[Step 4/5] Executing Experiment B: Driver Behaviour Clustering...")
    X_cluster, cluster_features = pipeline.prepare_clustering_features(
        lap_features_df, clean_only=True
    )
    print(f"  - Evaluated drivers: N={len(X_cluster)} across {len(cluster_features)} features")

    clusterer = DriverBehaviourClusterer(n_clusters=2, random_state=42)
    clusterer.fit(X_cluster)
    cluster_summary = clusterer.get_clustering_summary(X_cluster)

    print(f"  - Silhouette Score: {cluster_summary['silhouette_score']}")
    print(f"  - Davies-Bouldin Index: {cluster_summary['davies_bouldin_index']}")
    print(f"  - PCA Explained Variance (2D): {cluster_summary['pca_explained_variance_ratio']}")
    for cp in cluster_summary["cluster_profiles"]:
        print(f"    * {cp['archetype_label']} (N={cp['member_count']}): Drivers {cp['drivers']}")

    # Persist Clustering Artifacts
    registry.save_artifact("driver_clustering", clusterer, cluster_summary)
    print("  -> Saved artifact to models/driver_clustering/")

    # 5. Experiment C: Lap Performance Prediction
    print("\n[Step 5/5] Executing Experiment C: Lap Performance Prediction...")
    X_pred, y_pred, groups_pred, meta_pred = pipeline.prepare_prediction_features(
        sector_features_df, lap_features_df, clean_only=True
    )
    print(f"  - Clean flying lap samples: N={len(X_pred)} (Predictors: {list(X_pred.columns)})")

    # Leakage audit check
    leak_res = audit_leakage_risks(list(X_pred.columns), target_column="LapTime_s", task_type="lap_prediction")
    print(f"  - Target Leakage Check Passed: {leak_res.passed} (Risks: {len(leak_res.identified_risks)})")

    predictor = LapPerformancePredictor(random_state=42)
    pred_results = predictor.evaluate_grouped_cv(X_pred, y_pred, groups=groups_pred, n_splits=4)

    print(f"  - Validation Strategy: {pred_results['validation_strategy']}")
    print(f"  - Best Model: {pred_results['best_model']}")
    for model_name, metrics in pred_results["model_comparison"].items():
        print(f"    * {model_name:20s}: MAE={metrics['mae_s']:.3f}s | RMSE={metrics['rmse_s']:.3f}s | R²={metrics['r2']:.3f}")

    # Persist Prediction Artifacts
    registry.save_artifact("lap_prediction", predictor, pred_results)
    print("  -> Saved artifact to models/lap_prediction/")

    print("\n" + "=" * 80)
    print("PHASE 11 ML PIPELINE EXECUTION SUCCESSFUL")
    print("=" * 80)


if __name__ == "__main__":
    run_pipeline()

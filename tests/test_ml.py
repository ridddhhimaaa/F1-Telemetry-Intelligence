"""
Unit & Integration Tests for Phase 11 Machine Learning Engineering.
Tests data validation, leakage audits, grouped splitting, anomaly detection,
driver clustering, lap prediction, model persistence, and API integration.
"""

import pytest
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from src.api.main import app
from src.ml.data_validation import audit_dataset_feasibility, audit_leakage_risks
from src.ml.validation import GroupedTelemetrySplitter, verify_split_isolation
from src.ml.feature_pipeline import TelemetryFeaturePipeline
from src.ml.anomaly_detection import TelemetryAnomalyDetector
from src.ml.driver_clustering import DriverBehaviourClusterer
from src.ml.lap_prediction import LapPerformancePredictor
from src.ml.model_registry import ModelRegistry
from src.ml.inference import MLInferenceService


@pytest.fixture(scope="module")
def client():
    return TestClient(app)


def test_feasibility_audit():
    # Synthetic small DFs to test audit logic
    telemetry_dummy = pd.DataFrame({
        "Speed": [100.0] * 50,
        "Driver": ["VER"] * 50,
        "LapNumber": [1] * 50
    })
    lap_dummy = pd.DataFrame({
        "Driver": ["VER", "HAM"],
        "LapNumber": [1, 1],
        "LapClassification": ["COMPLETE_FLYING_LAP", "COMPLETE_FLYING_LAP"]
    })
    feasibility = audit_dataset_feasibility(telemetry_dummy, lap_dummy)

    assert "anomaly_detection" in feasibility
    assert "driver_clustering" in feasibility
    assert "lap_prediction" in feasibility
    assert feasibility["anomaly_detection"].feasibility_status == "FEASIBLE"
    assert feasibility["driver_clustering"].feasibility_status == "FEASIBLE FOR EXPLORATORY USE"
    assert feasibility["lap_prediction"].feasibility_status == "FEASIBLE FOR EXPLORATORY USE"


def test_leakage_audit_detects_risk():
    # If full lap time is in features for lap prediction, it must flag risk
    prohibited_features = ["LapTime_s", "S1_Duration_s", "Speed_Max_kmh"]
    result = audit_leakage_risks(prohibited_features, target_column="LapTime_s", task_type="lap_prediction")
    assert result.passed is False
    assert len(result.identified_risks) > 0

    # If only clean S1 features are present, it must pass
    clean_features = ["S1_Duration_s", "S1_Speed_Mean_kmh", "S1_FullThrottle_Pct"]
    result_clean = audit_leakage_risks(clean_features, target_column="LapTime_s", task_type="lap_prediction")
    assert result_clean.passed is True
    assert len(result_clean.identified_risks) == 0


def test_grouped_telemetry_splitter():
    df = pd.DataFrame({
        "Driver": ["VER"] * 10 + ["HAM"] * 10 + ["LEC"] * 10 + ["NOR"] * 10,
        "Val": np.random.randn(40)
    })
    splitter = GroupedTelemetrySplitter(group_col="Driver", n_splits=4, random_state=42)
    splits = list(splitter.split(df))
    assert len(splits) == 4

    for train_idx, val_idx in splits:
        train_drivers = set(df.iloc[train_idx]["Driver"].unique())
        val_drivers = set(df.iloc[val_idx]["Driver"].unique())
        assert len(train_drivers.intersection(val_drivers)) == 0

    train_df, test_df = splitter.get_holdout_split(df, test_group_ratio=0.25)
    assert verify_split_isolation(train_df, test_df, group_col="Driver") is True


def test_feature_pipeline_clustering():
    lap_dummy = pd.DataFrame({
        "Driver": ["VER", "VER", "HAM", "HAM"],
        "LapNumber": [1, 2, 1, 2],
        "LapClassification": ["COMPLETE_FLYING_LAP"] * 4,
        "Speed_Mean_kmh": [220.0, 222.0, 218.0, 219.0],
        "Speed_Max_kmh": [320.0, 322.0, 318.0, 319.0],
        "Speed_Std_kmh": [50.0, 52.0, 48.0, 49.0],
        "FullThrottle_Pct": [60.0, 62.0, 58.0, 59.0],
        "Throttle_Mean_Pct": [70.0, 72.0, 68.0, 69.0],
        "Braking_Pct": [15.0, 14.0, 16.0, 15.0],
        "Peak_Decel_G": [4.5, 4.6, 4.4, 4.5],
        "Mean_Apex_Speed_kmh": [110.0, 112.0, 108.0, 109.0],
        "Min_Apex_Speed_kmh": [80.0, 82.0, 78.0, 79.0],
        "Gear_Changes_Count": [45, 46, 44, 45],
    })
    pipeline = TelemetryFeaturePipeline()
    X_clust, feats = pipeline.prepare_clustering_features(lap_dummy, clean_only=True)
    assert len(X_clust) == 2
    assert "VER" in X_clust.index
    assert "HAM" in X_clust.index


def test_anomaly_detector_training_and_scoring():
    np.random.seed(42)
    normal_data = pd.DataFrame({
        "Speed": np.random.normal(200, 20, 100),
        "RPM": np.random.normal(10000, 500, 100),
        "nGear": np.random.choice([4, 5, 6], 100),
        "Throttle": np.random.uniform(50, 100, 100),
        "Brake": np.zeros(100),
        "AccelerationX": np.random.normal(0, 2, 100),
        "AccelerationY": np.random.normal(0, 5, 100),
        "AccelerationZ": np.random.normal(0, 1, 100),
        "RelativeDistance": np.linspace(0, 1, 100),
        "Speed_Delta_Rolling": np.random.normal(0, 1, 100),
        "Pedal_Overlap": np.zeros(100)
    })
    detector = TelemetryAnomalyDetector(contamination=0.05, random_state=42)
    detector.fit(normal_data)
    scores = detector.score_samples(normal_data)
    assert len(scores) == 100
    preds = detector.predict(normal_data)
    assert np.sum(preds == -1) > 0


def test_driver_clusterer():
    np.random.seed(42)
    X = pd.DataFrame(
        np.random.randn(6, 4),
        index=["VER", "HAM", "LEC", "NOR", "PIA", "RUS"],
        columns=["Speed_Mean_kmh", "Mean_Apex_Speed_kmh", "FullThrottle_Pct", "Braking_Pct"]
    )
    clusterer = DriverBehaviourClusterer(n_clusters=2, random_state=42)
    clusterer.fit(X)
    summary = clusterer.get_clustering_summary(X)
    assert summary["n_clusters"] == 2
    assert len(summary["cluster_profiles"]) == 2
    assert len(summary["driver_points"]) == 6


def test_lap_predictor_grouped_cv():
    np.random.seed(42)
    X = pd.DataFrame({
        "S1_Duration_s": np.random.normal(18.5, 0.4, 20),
        "S1_Speed_Mean_kmh": np.random.normal(210, 5, 20)
    })
    y = pd.Series(88.0 + X["S1_Duration_s"] * 1.5 + np.random.normal(0, 0.2, 20))
    groups = np.array(["VER", "VER", "HAM", "HAM", "LEC", "LEC", "NOR", "NOR"] * 2 + ["PIA", "PIA", "RUS", "RUS"])

    predictor = LapPerformancePredictor(random_state=42)
    res = predictor.evaluate_grouped_cv(X, y, groups=groups, n_splits=3)
    assert "model_comparison" in res
    assert "dummy_baseline" in res["model_comparison"]
    assert "ridge_regression" in res["model_comparison"]
    assert len(res["sample_predictions"]) == 20


def test_model_registry_and_inference_service():
    registry = ModelRegistry()
    status = registry.get_status()
    assert "anomaly_detection" in status
    assert "driver_clustering" in status
    assert "lap_prediction" in status

    service = MLInferenceService(registry)
    service_status = service.get_status()
    assert service_status["status"] in ("ready", "partial")


# ==============================================================================
# FastAPI Integration Tests
# ==============================================================================

def test_api_ml_status_endpoint(client):
    res = client.get("/api/ml/status")
    assert res.status_code == 200
    data = res.json()
    assert "status" in data
    assert "models" in data
    assert data["governance"]["simulated_predictions"] is False


def test_api_ml_experiments_endpoint(client):
    res = client.get("/api/ml/experiments")
    assert res.status_code == 200
    data = res.json()
    assert len(data["experiments"]) == 3
    assert data["governance"]["target_leakage_prevented"] is True


def test_api_ml_anomalies_endpoint(client):
    res = client.get("/api/ml/anomalies?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "available"
    assert len(data["anomalies"]) <= 10
    if len(data["anomalies"]) > 0:
        first = data["anomalies"][0]
        assert "driver" in first
        assert "anomaly_score" in first
        assert "suspected_cause" in first


def test_api_ml_clusters_endpoint(client):
    res = client.get("/api/ml/clusters")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "available"
    assert "silhouette_score" in data
    assert len(data["cluster_profiles"]) >= 2
    assert len(data["driver_points"]) >= 10


def test_api_ml_predictions_endpoint(client):
    res = client.get("/api/ml/predictions")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "available"
    assert "model_comparison" in data
    assert "sample_predictions" in data
    assert len(data["sample_predictions"]) in (34, 38)

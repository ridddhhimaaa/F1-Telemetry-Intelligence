"""
Phase 11.1 Test Suite: ML Validation, Correction & Independent Audit.
Tests Anomaly Detection sensitivity & spatial analysis, Driver Clustering multi-algorithm
comparisons, seed stability, team confounding, Lap-Time Prediction fold-level metrics,
leakage elimination, model persistence schemas, and chart artifacts.
"""

import pytest
import numpy as np
import pandas as pd
from pathlib import Path

from src.ml.feature_pipeline import TelemetryFeaturePipeline
from src.ml.anomaly_detection import TelemetryAnomalyDetector
from src.ml.driver_clustering import DriverBehaviourClusterer
from src.ml.lap_prediction import LapPerformancePredictor
from src.ml.model_registry import ModelRegistry
from src.ml.inference import MLInferenceService


@pytest.fixture(scope="module")
def sample_telemetry_data():
    np.random.seed(42)
    n = 200
    df = pd.DataFrame({
        "Speed": np.random.uniform(100, 320, n),
        "RPM": np.random.uniform(9000, 13000, n),
        "nGear": np.random.randint(3, 8, n),
        "Throttle": np.random.uniform(0, 100, n),
        "Brake": np.random.choice([0.0, 50.0, 100.0], n, p=[0.7, 0.2, 0.1]),
        "AccelerationX": np.random.normal(0, 2, n),
        "AccelerationY": np.random.normal(0, 10, n),
        "AccelerationZ": np.random.normal(0, 1, n),
        "RelativeDistance": np.linspace(0, 1, n),
        "Speed_Delta_Rolling": np.random.normal(0, 2, n),
        "Pedal_Overlap": np.random.choice([0.0, 1.0], n, p=[0.95, 0.05])
    })
    meta = pd.DataFrame({
        "Driver": np.random.choice(["VER", "HAM", "LEC", "NOR"], n),
        "LapNumber": np.random.choice([1, 2, 3], n),
        "Distance": np.linspace(0, 5281, n),
        "RelativeDistance": np.linspace(0, 1, n),
        "SessionTime": [f"0 days 01:00:{i:02d}" for i in range(n)]
    })
    return df, meta


@pytest.fixture(scope="module")
def sample_driver_profiles():
    np.random.seed(42)
    drivers = ["VER", "HAM", "LEC", "NOR", "PIA", "RUS", "SAI", "ALO"]
    data = np.random.randn(len(drivers), 10)
    cols = [
        "Speed_Mean_kmh", "Speed_Max_kmh", "Speed_Std_kmh", "FullThrottle_Pct",
        "Throttle_Mean_Pct", "Braking_Pct", "Peak_Decel_G", "Mean_Apex_Speed_kmh",
        "Min_Apex_Speed_kmh", "Gear_Changes_Count"
    ]
    return pd.DataFrame(data, index=drivers, columns=cols)


# -----------------------------------------------------------------------------
# EXPERIMENT A TESTS
# -----------------------------------------------------------------------------

def test_anomaly_detector_contamination_sensitivity(sample_telemetry_data):
    X, _ = sample_telemetry_data
    detector = TelemetryAnomalyDetector(contamination=0.03, random_state=42)
    detector.fit(X)

    sensitivity = detector.evaluate_contamination_sensitivity(X, [0.01, 0.03, 0.05])
    assert "1%" in sensitivity
    assert "3%" in sensitivity
    assert "5%" in sensitivity
    assert sensitivity["1%"]["score_threshold"] < sensitivity["5%"]["score_threshold"]
    assert sensitivity["1%"]["flagged_count"] < sensitivity["5%"]["flagged_count"]


def test_anomaly_detector_spatial_and_frequency_analysis(sample_telemetry_data):
    X, meta = sample_telemetry_data
    detector = TelemetryAnomalyDetector(contamination=0.05, random_state=42)
    detector.fit(X)

    flagged = detector.get_flagged_anomalies(X, meta, top_n=10)
    assert len(flagged) <= 10

    spatial = detector.analyze_spatial_distribution(flagged)
    assert "by_sector" in spatial
    assert "by_zone" in spatial
    assert sum(spatial["by_sector"].values()) == len(flagged)

    freq = detector.analyze_driver_lap_frequencies(flagged)
    assert "driver_frequency" in freq
    assert "lap_frequency" in freq


# -----------------------------------------------------------------------------
# EXPERIMENT B TESTS
# -----------------------------------------------------------------------------

def test_driver_clustering_multi_algorithm_comparison(sample_driver_profiles):
    clusterer = DriverBehaviourClusterer(n_clusters=2, random_state=42)
    clusterer.fit(sample_driver_profiles)

    comparison = clusterer.compare_algorithms(sample_driver_profiles)
    assert "KMeans_k2" in comparison
    assert "Hierarchical_ward_k2" in comparison
    assert comparison["KMeans_k2"]["k"] == 2
    assert -1.0 <= comparison["KMeans_k2"]["silhouette_score"] <= 1.0
    assert comparison["KMeans_k2"]["davies_bouldin_index"] >= 0.0


def test_driver_clustering_seed_and_feature_sensitivity(sample_driver_profiles):
    clusterer = DriverBehaviourClusterer(n_clusters=2, random_state=42)
    clusterer.fit(sample_driver_profiles)

    seed_sens = clusterer.evaluate_seed_sensitivity(sample_driver_profiles, seeds=[0, 42, 99])
    assert "mean_pairwise_ari" in seed_sens
    assert 0.0 <= seed_sens["mean_pairwise_ari"] <= 1.0

    feat_sens = clusterer.evaluate_feature_sensitivity(sample_driver_profiles)
    assert "feature_sensitivity" in feat_sens
    assert len(feat_sens["feature_sensitivity"]) == 10


def test_driver_clustering_team_confounding(sample_driver_profiles):
    clusterer = DriverBehaviourClusterer(n_clusters=2, random_state=42)
    clusterer.fit(sample_driver_profiles)

    driver_to_team = {
        "VER": "Red Bull", "HAM": "Mercedes", "LEC": "Ferrari", "NOR": "McLaren",
        "PIA": "McLaren", "RUS": "Mercedes", "SAI": "Ferrari", "ALO": "Aston Martin"
    }
    confounding = clusterer.analyze_team_confounding(sample_driver_profiles, driver_to_team)
    assert "teammate_concordance_rate" in confounding
    assert 0.0 <= confounding["teammate_concordance_rate"] <= 1.0
    assert confounding["multi_driver_teams"] == 3  # McLaren, Mercedes, Ferrari


# -----------------------------------------------------------------------------
# EXPERIMENT C TESTS
# -----------------------------------------------------------------------------

def test_lap_prediction_grouped_cv_fold_metrics():
    np.random.seed(42)
    n = 24
    X = pd.DataFrame({
        "S1_Duration_s": np.random.normal(18.5, 0.4, n),
        "S1_Speed_Mean_kmh": np.random.normal(210, 5, n),
        "S1_FullThrottle_Pct": np.random.normal(60, 5, n)
    })
    y = pd.Series(89.0 + X["S1_Duration_s"] * 1.2 + np.random.normal(0, 0.2, n))
    groups = np.array(["VER", "VER", "HAM", "HAM", "LEC", "LEC", "NOR", "NOR", "PIA", "PIA", "RUS", "RUS"] * 2)

    predictor = LapPerformancePredictor(random_state=42)
    res = predictor.evaluate_grouped_cv(X, y, groups=groups, n_splits=3, selection_metric="mae_s")

    assert res["primary_selection_metric"] == "mae_s"
    assert "residual_distribution" in res
    assert "mean_residual_s" in res["residual_distribution"]
    assert "std_residual_s" in res["residual_distribution"]
    assert "skewness" in res["residual_distribution"]

    for model_name, m in res["model_comparison"].items():
        assert "fold_maes" in m
        assert "fold_rmses" in m
        assert len(m["fold_maes"]) == 3
        assert len(m["fold_rmses"]) == 3


# -----------------------------------------------------------------------------
# PERSISTENCE & INFERENCE SERVICE TESTS
# -----------------------------------------------------------------------------

def test_model_registry_phase_11_1_metadata_schema():
    root = Path(__file__).resolve().parent.parent
    registry = ModelRegistry(root / "models")

    required_keys = [
        "version",
        "training_dataset_identifier",
        "feature_schema",
        "preprocessing_configuration",
        "hyperparameters",
        "random_seed",
        "training_timestamp",
        "evaluation_metrics",
        "package_versions"
    ]

    for task in ["anomaly_detection", "driver_clustering", "lap_prediction"]:
        _, meta = registry.load_artifact(task)
        assert meta is not None, f"Metadata for {task} was not loaded."
        for key in required_keys:
            assert key in meta, f"Required persistence key '{key}' missing from {task} metadata."


def test_ml_inference_service_serves_audited_artifacts():
    service = MLInferenceService()
    status = service.get_status()
    assert status["status"] == "ready"

    anomalies = service.get_anomalies(limit=5)
    assert anomalies["status"] == "available"
    assert len(anomalies["anomalies"]) <= 5

    clusters = service.get_clusters()
    assert clusters["status"] == "available"
    assert len(clusters["cluster_profiles"]) >= 2
    assert len(clusters["driver_points"]) >= 10

    preds = service.get_predictions()
    assert preds["status"] == "available"
    assert "model_comparison" in preds
    assert len(preds["sample_predictions"]) in (34, 38)


def test_phase_11_1_chart_artifacts_exist():
    root = Path(__file__).resolve().parent.parent
    charts_dir = root / "reports" / "ml" / "charts"
    expected_charts = [
        "anomaly_score_distribution.png",
        "speed_vs_distance_anomalies.png",
        "throttle_braking_anomalies.png",
        "anomaly_frequency_by_driver.png",
        "anomaly_frequency_by_lap.png",
        "driver_clustering_pca_scatter.png",
        "driver_clustering_comparison.png",
        "driver_clustering_feature_distributions.png",
        "driver_clustering_stability.png",
        "lap_prediction_actual_vs_predicted.png",
        "lap_prediction_residual_distribution.png",
        "lap_prediction_residual_vs_actual.png",
        "lap_prediction_model_comparison.png",
        "lap_prediction_feature_importance.png",
        "lap_prediction_fold_performance.png"
    ]

    for chart_name in expected_charts:
        chart_path = charts_dir / chart_name
        assert chart_path.exists(), f"Expected chart missing: {chart_name}"
        assert chart_path.stat().st_size > 10000, f"Chart file appears truncated: {chart_name}"

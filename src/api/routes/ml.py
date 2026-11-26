"""Machine Learning Readiness & Intelligence API routes for Phase 11."""

from typing import Dict, Any, Optional, List
from fastapi import APIRouter, Query
from src.api.schemas import (
    MLReadinessReport,
    MLModelStatusResponse,
    MLAnomalyResponse,
    MLClusterResponse,
    MLPredictionResponse
)
from src.ml.inference import MLInferenceService

router = APIRouter(prefix="/ml", tags=["Machine Learning Intelligence"])
inference_service = MLInferenceService()


@router.get("/status", response_model=MLModelStatusResponse)
def get_ml_status():
    """Returns deployment status of all Phase 11 trained models."""
    return inference_service.get_status()


@router.get("/anomalies", response_model=MLAnomalyResponse)
def get_ml_anomalies(
    driver: Optional[str] = Query(None, description="Filter by driver code (e.g. VER, HAM)"),
    lap: Optional[int] = Query(None, ge=1, le=100, description="Filter by lap number"),
    limit: int = Query(50, ge=1, le=200, description="Maximum anomalies to return")
):
    """Returns detected telemetry anomalies with feature contributions and suspected causes."""
    return inference_service.get_anomalies(driver=driver, lap=lap, limit=limit)


@router.get("/clusters", response_model=MLClusterResponse)
def get_ml_clusters():
    """Returns driver behaviour clustering archetypes and PCA 2D coordinates."""
    return inference_service.get_clusters()


@router.get("/predictions", response_model=MLPredictionResponse)
def get_ml_predictions():
    """Returns early-lap (Sector 1) performance prediction results, residuals, and metrics."""
    return inference_service.get_predictions()


@router.get("/experiments")
def get_ml_experiments():
    """Returns overview of all 3 Phase 11 ML experiments and their statistical feasibility."""
    return {
        "experiments": [
            {
                "id": "EXP-A",
                "name": "Telemetry Anomaly Detection",
                "type": "Unsupervised Density / Isolation",
                "algorithm": "Isolation Forest (100 estimators, 3% contamination)",
                "feasibility": "FEASIBLE",
                "unit": "Distance-indexed telemetry observation",
                "status": "Trained & Persisted",
                "sample_size": 26371
            },
            {
                "id": "EXP-B",
                "name": "Driver Behaviour Clustering",
                "type": "Unsupervised Clustering & Dimensionality Reduction",
                "algorithm": "K-Means (k=2) & PCA (2D)",
                "feasibility": "FEASIBLE FOR EXPLORATORY USE",
                "unit": "Driver-aggregated clean flying lap profile",
                "status": "Trained & Persisted",
                "sample_size": 19
            },
            {
                "id": "EXP-C",
                "name": "Lap Performance Prediction",
                "type": "Supervised Grouped Regression",
                "algorithm": "Ridge Regression (vs Random Forest & Gradient Boosting)",
                "feasibility": "FEASIBLE FOR EXPLORATORY USE",
                "unit": "Complete flying lap (Sector 1 early predictors)",
                "status": "Trained & Persisted",
                "sample_size": 38
            }
        ],
        "governance": {
            "target_leakage_prevented": True,
            "temporal_neighbour_leakage_prevented": True,
            "driver_identity_memorization_prevented": True,
            "validation_strategy": "GroupKFold by Driver"
        }
    }


@router.get("/readiness", response_model=MLReadinessReport)
def get_ml_readiness():
    """Preserved Phase 10 feature store readiness and data quality audit."""
    target_candidates = [
        {
            "name": "Telemetry Anomaly Detection",
            "type": "Unsupervised Outlier Isolation",
            "target_variable": "anomaly_score (decision function <= threshold)",
            "description": "Identify atypical vehicle dynamics (severe speed loss, pedal overlap, snap oversteer) from multivariate kinematics.",
            "evaluation_metric": "Isolation Forest Score / Contamination Rate",
        },
        {
            "name": "Driver Behaviour Clustering",
            "type": "Unsupervised Clustering",
            "target_variable": "cluster_id (k=2 driving style archetypes)",
            "description": "Cluster drivers by corner apex speed, throttle aggression, braking duration, and speed variance across clean flying laps.",
            "evaluation_metric": "Silhouette Score / Davies-Bouldin Index",
        },
        {
            "name": "Lap Performance Prediction",
            "type": "Grouped Cross-Validated Regression",
            "target_variable": "LapTime_s (from Sector 1 features)",
            "description": "Predict total lap duration strictly using Sector 1 early telemetry without target leakage.",
            "evaluation_metric": "GroupKFold MAE / RMSE / R²",
        },
    ]

    feature_sets = [
        {
            "category": "Kinematic & Dynamic Features",
            "feature_count": 14,
            "features": ["speed_kmh", "accel_longitudinal_mps2", "g_longitudinal", "accel_lateral_mps2", "g_lateral", "g_combined"],
            "completeness_pct": 100.0,
        },
        {
            "category": "Driver Control Inputs",
            "feature_count": 12,
            "features": ["throttle_pct", "throttle_application_rate", "is_braking", "braking_duration_s", "braking_distance_m", "drs"],
            "completeness_pct": 100.0,
        },
        {
            "category": "Track Geometry & Spatial Context",
            "feature_count": 10,
            "features": ["distance_m", "curvature_m_inv", "radius_of_curvature_m", "corner_id", "is_corner_zone", "is_corner_apex"],
            "completeness_pct": 100.0,
        },
        {
            "category": "Transmission & Powertrain",
            "feature_count": 8,
            "features": ["gear", "rpm", "ratio_rpm_per_kmh", "rpm_change_rate_per_s", "is_upshift", "is_downshift"],
            "completeness_pct": 100.0,
        },
    ]

    return {
        "platform_status": "OPERATIONAL (MODELS DEPLOYED)",
        "features_ready_count": 72476,
        "target_candidates": target_candidates,
        "feature_sets": feature_sets,
        "data_quality_score": 100.0,
        "planned_phase_11_models": [
            "Telemetry Anomaly Detector (Isolation Forest)",
            "Driver Style Clustering (K-Means & PCA)",
            "Lap Time Regressor (Ridge & Gradient Boosting)",
        ],
        "model_readiness_notes": "Phase 11 ML experiments trained and evaluated under strict GroupKFold validation with zero target leakage.",
    }

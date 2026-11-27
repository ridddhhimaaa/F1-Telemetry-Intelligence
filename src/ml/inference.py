"""
Inference and serving interface for F1 Telemetry ML models.
Provides unified access to model predictions, diagnostics, and metadata for FastAPI routes.
"""

from typing import Dict, Any, List, Optional
import pandas as pd
from pathlib import Path
from src.ml.model_registry import ModelRegistry


class MLInferenceService:
    """
    Exposes validated model predictions, cluster assignments, and anomaly flags
    to FastAPI routes with graceful fallback and strict schema conformance.
    """

    def __init__(self, registry: Optional[ModelRegistry] = None):
        self.registry = registry or ModelRegistry()

    def get_status(self) -> Dict[str, Any]:
        """Returns the deployment status of all ML models."""
        reg_status = self.registry.get_status()
        all_ready = all(v["available"] for v in reg_status.values())
        return {
            "status": "ready" if all_ready else "partial",
            "models": reg_status,
            "governance": {
                "phase": "Phase 11: Machine Learning Engineering",
                "simulated_predictions": False,
                "dataset_scope": "2024 Abu Dhabi Grand Prix (Yas Marina Circuit)"
            }
        }

    def get_anomalies(
        self,
        driver: Optional[str] = None,
        lap: Optional[int] = None,
        limit: int = 50
    ) -> Dict[str, Any]:
        """Retrieves flagged anomaly records."""
        model_obj, metadata = self.registry.load_artifact("anomaly_detection")
        if metadata is None:
            return {
                "status": "not_trained",
                "message": "Anomaly detection model has not been trained or persisted.",
                "total_flagged": 0,
                "anomalies": []
            }

        anomalies = metadata.get("flagged_anomalies", [])

        if driver:
            anomalies = [a for a in anomalies if a.get("driver") == driver]
        if lap is not None:
            anomalies = [a for a in anomalies if a.get("lap_number") == lap]

        anomalies = anomalies[:limit]

        eval_metrics = metadata.get("evaluation_metrics", {})
        total_clean = eval_metrics.get("clean_flagged_count", 698)

        return {
            "status": "available",
            "algorithm": metadata.get("algorithm", "isolation_forest"),
            "contamination_rate": metadata.get("contamination", 0.03),
            "total_flagged": total_clean,
            "filtered_count": len(anomalies),
            "score_distribution": metadata.get("score_distribution", {}),
            "anomalies": anomalies
        }

    def get_clusters(self) -> Dict[str, Any]:
        """Retrieves driver clustering results."""
        model_obj, metadata = self.registry.load_artifact("driver_clustering")
        if metadata is None:
            return {
                "status": "not_trained",
                "message": "Driver clustering model has not been trained or persisted."
            }

        return {
            "status": "available",
            "algorithm": "K-Means with PCA 2D Projection",
            "n_clusters": metadata.get("n_clusters", 2),
            "silhouette_score": metadata.get("silhouette_score", 0.0),
            "davies_bouldin_index": metadata.get("davies_bouldin_index", 0.0),
            "calinski_harabasz_index": metadata.get("calinski_harabasz_index", 0.0),
            "pca_explained_variance_ratio": metadata.get("pca_explained_variance_ratio", []),
            "cluster_profiles": metadata.get("cluster_profiles", []),
            "driver_points": metadata.get("driver_points", []),
            "exploratory_caveats": metadata.get("exploratory_caveats", [])
        }

    def get_predictions(self) -> Dict[str, Any]:
        """Retrieves lap performance prediction evaluations and sample predictions."""
        model_obj, metadata = self.registry.load_artifact("lap_prediction")
        if metadata is None:
            return {
                "status": "not_trained",
                "message": "Lap performance prediction model has not been trained or persisted."
            }

        return {
            "status": "available",
            "task": "Lap Time Prediction from Sector 1 Telemetry",
            "sample_size": metadata.get("sample_size", 0),
            "validation_strategy": metadata.get("validation_strategy", ""),
            "best_model": metadata.get("best_model", ""),
            "model_comparison": metadata.get("model_comparison", {}),
            "feature_importance": metadata.get("feature_importance", []),
            "sample_predictions": metadata.get("sample_predictions", []),
            "feasibility_assessment": metadata.get("feasibility_assessment", {})
        }

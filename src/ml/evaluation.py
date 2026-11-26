"""
Evaluation utilities and diagnostic metrics for F1 Telemetry Machine Learning.
"""

from typing import Dict, Any, List, Union
import numpy as np
from sklearn.metrics import (
    mean_absolute_error,
    root_mean_squared_error,
    r2_score,
    median_absolute_error,
    silhouette_score,
    davies_bouldin_score,
    calinski_harabasz_score
)


def calculate_regression_metrics(
    y_true: np.ndarray, y_pred: np.ndarray
) -> Dict[str, float]:
    """Computes comprehensive regression evaluation metrics."""
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))
    medae = float(median_absolute_error(y_true, y_pred))

    residuals = y_true - y_pred
    mean_res = float(np.mean(residuals))
    std_res = float(np.std(residuals))

    return {
        "mae_s": round(mae, 3),
        "rmse_s": round(rmse, 3),
        "r2": round(r2, 3),
        "medae_s": round(medae, 3),
        "residual_mean_s": round(mean_res, 3),
        "residual_std_s": round(std_res, 3),
        "max_overprediction_s": round(float(np.min(residuals)), 3),
        "max_underprediction_s": round(float(np.max(residuals)), 3),
    }


def calculate_clustering_metrics(
    X_scaled: np.ndarray, labels: np.ndarray
) -> Dict[str, float]:
    """Computes cluster separation and compactness diagnostics."""
    if len(np.unique(labels)) < 2:
        return {"silhouette_score": 0.0, "davies_bouldin_index": 0.0, "calinski_harabasz_index": 0.0}

    return {
        "silhouette_score": round(float(silhouette_score(X_scaled, labels)), 3),
        "davies_bouldin_index": round(float(davies_bouldin_score(X_scaled, labels)), 3),
        "calinski_harabasz_index": round(float(calinski_harabasz_score(X_scaled, labels)), 1),
    }


def calculate_anomaly_summary(scores: np.ndarray, contamination: float) -> Dict[str, Any]:
    """Summarizes anomaly score distribution and thresholding properties."""
    threshold = float(np.percentile(scores, contamination * 100))
    return {
        "total_observations": len(scores),
        "contamination_rate": contamination,
        "score_threshold": round(threshold, 4),
        "score_min": round(float(np.min(scores)), 4),
        "score_max": round(float(np.max(scores)), 4),
        "score_median": round(float(np.median(scores)), 4),
        "score_p01": round(float(np.percentile(scores, 1)), 4),
        "score_p05": round(float(np.percentile(scores, 5)), 4),
        "score_p95": round(float(np.percentile(scores, 95)), 4),
    }

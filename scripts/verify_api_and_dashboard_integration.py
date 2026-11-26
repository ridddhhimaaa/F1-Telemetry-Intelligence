"""
verify_api_and_dashboard_integration.py
Audits FastAPI endpoint payloads for Phase 11.3 compliance against canonical contract.
"""

import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from src.api.main import app

def verify_all_endpoints():
    client = TestClient(app)
    results = {}

    # 1. Health
    res_health = client.get("/api/health")
    results["health"] = {
        "status_code": res_health.status_code,
        "payload": res_health.json()
    }

    # 2. ML Status
    res_status = client.get("/api/ml/status")
    results["ml_status"] = {
        "status_code": res_status.status_code,
        "payload": res_status.json()
    }

    # 3. ML Experiments
    res_exp = client.get("/api/ml/experiments")
    results["ml_experiments"] = {
        "status_code": res_exp.status_code,
        "experiments_count": len(res_exp.json().get("experiments", [])),
        "payload": res_exp.json()
    }

    # 4. ML Anomalies
    res_anom = client.get("/api/ml/anomalies?limit=10")
    results["ml_anomalies"] = {
        "status_code": res_anom.status_code,
        "count": len(res_anom.json().get("anomalies", [])),
        "total_anomalies_flagged": res_anom.json().get("total_anomalies_flagged"),
        "contamination": res_anom.json().get("contamination")
    }

    # 5. ML Clusters
    res_clust = client.get("/api/ml/clusters")
    results["ml_clusters"] = {
        "status_code": res_clust.status_code,
        "n_clusters": res_clust.json().get("n_clusters"),
        "silhouette_score": res_clust.json().get("silhouette_score"),
        "davies_bouldin_index": res_clust.json().get("davies_bouldin_index"),
        "driver_points_count": len(res_clust.json().get("driver_points", [])),
        "drivers_included": sorted([d["driver"] for d in res_clust.json().get("driver_points", [])])
    }

    # 6. ML Predictions
    res_pred = client.get("/api/ml/predictions")
    results["ml_predictions"] = {
        "status_code": res_pred.status_code,
        "best_model": res_pred.json().get("best_model"),
        "sample_predictions_count": len(res_pred.json().get("sample_predictions", [])),
        "evaluation_metrics": res_pred.json().get("model_comparison", {}).get(res_pred.json().get("best_model", ""))
    }

    # 7. Spark Summary
    res_spark = client.get("/api/spark/summary")
    results["spark_summary"] = {
        "status_code": res_spark.status_code,
        "payload": res_spark.json()
    }

    # 8. Streaming Overview
    res_stream = client.get("/api/streaming/overview")
    results["streaming_overview"] = {
        "status_code": res_stream.status_code,
        "kafka_status": res_stream.json().get("kafka_broker", {}).get("status"),
        "streaming_nature": res_stream.json().get("streaming_nature")
    }

    print(json.dumps(results, indent=2))
    return results

if __name__ == "__main__":
    verify_all_endpoints()

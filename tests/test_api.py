"""
F1 Telemetry Intelligence: Backend API Unit & Integration Tests
Tests all endpoints using FastAPI TestClient against actual PostgreSQL database.
"""

import pytest
from fastapi.testclient import TestClient
from src.api.main import app
from src.database.connection import is_postgres_available


@pytest.fixture(scope="module")
def client():
    assert is_postgres_available(), "PostgreSQL must be running for API tests."
    return TestClient(app)


def test_root_endpoint(client):
    res = client.get("/")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "OPERATIONAL"
    assert "version" in data


def test_health_endpoint(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["database_connected"] is True
    assert data["status"] in ("healthy", "degraded")


def test_race_summary_endpoint(client):
    res = client.get("/api/race/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["race_id"] == "2024_abu_dhabi"
    assert data["total_participating_drivers"] == 20
    assert data["total_laps_analyzed"] == 96
    # Canonical Phase 11.2 cohort has 34 clean flying laps; historical mart had 38
    assert data["total_clean_flying_laps"] in (34, 38)
    assert data["fastest_valid_lap_s"] == 88.995


def test_fastest_laps_endpoint(client):
    res = client.get("/api/race/fastest-laps?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 10
    assert data[0]["session_rank"] == 1
    assert data[0]["driver_id"] == "SAI"
    assert data[0]["lap_time_s"] == 88.995


def test_sector_benchmarks_endpoint(client):
    res = client.get("/api/race/sector-benchmarks")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 3
    assert data[0]["sector_number"] == 1
    assert data[0]["best_sector_time_s"] == 17.738


def test_lap_distribution_endpoint(client):
    res = client.get("/api/race/lap-distribution")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 4
    classifications = [d["classification"] for d in data]
    assert "COMPLETE_FLYING_LAP" in classifications
    assert "VSC_AFFECTED_LAP" in classifications
    assert "START_LAP" in classifications
    assert "DNF_OR_RETIRED" in classifications


def test_drivers_list_endpoint(client):
    res = client.get("/api/drivers/list")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 21
    driver_ids = [d["driver_id"] for d in data]
    assert "VER" in driver_ids
    assert "HAM" in driver_ids
    assert "NOR" in driver_ids


def test_driver_performance_summary_endpoint(client):
    res = client.get("/api/drivers/summary?clean_only=true")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 19
    assert data[0]["pace_rank"] == 1
    assert data[0]["driver_id"] == "SAI"


def test_teammates_endpoint(client):
    res = client.get("/api/drivers/teammates")
    assert res.status_code == 200
    data = res.json()
    assert len(data) > 0
    teams = [t["team"] for t in data]
    assert "Ferrari" in teams
    assert "McLaren" in teams


def test_head_to_head_endpoint(client):
    res = client.get("/api/drivers/head-to-head?driver_a=VER&driver_b=HAM")
    assert res.status_code == 200
    data = res.json()
    assert "driver_a" in data
    assert "driver_b" in data
    assert data["driver_a"]["driver_id"] == "VER"
    assert data["driver_b"]["driver_id"] == "HAM"
    assert len(data["comparison_metrics"]) >= 5


def test_telemetry_slices_endpoint(client):
    res = client.get("/api/telemetry/slices?driver_id=VER&lap_number=4&downsample_step=2")
    assert res.status_code == 200
    data = res.json()
    assert data["driver_id"] == "VER"
    assert data["lap_number"] == 4
    assert data["lap_classification"] == "COMPLETE_FLYING_LAP"
    assert len(data["points"]) > 200
    assert "speed_kmh" in data["points"][0]


def test_corners_endpoint(client):
    res = client.get("/api/telemetry/corners")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 20


def test_speed_traps_endpoint(client):
    res = client.get("/api/telemetry/speed-traps")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 19
    assert data[0]["speed_rank"] == 1


def test_braking_zones_endpoint(client):
    res = client.get("/api/telemetry/braking-zones")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 20


def test_analytics_views_endpoint(client):
    res = client.get("/api/analytics/views")
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 8


def test_analytics_view_data_endpoint(client):
    res = client.get("/api/analytics/view-data/v_race_summary")
    assert res.status_code == 200
    data = res.json()
    assert data["total_rows"] == 1
    assert len(data["rows"]) == 1


def test_spark_summary_endpoint(client):
    res = client.get("/api/spark/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["engine"] == "Apache Spark"
    assert data["canonical_record_count"] == 72476


def test_streaming_overview_endpoint(client):
    res = client.get("/api/streaming/overview")
    assert res.status_code == 200
    data = res.json()
    assert "kafka_broker" in data
    assert "pipeline_health" in data


def test_ml_readiness_endpoint(client):
    res = client.get("/api/ml/readiness")
    assert res.status_code == 200
    data = res.json()
    assert data["features_ready_count"] == 72476
    assert len(data["target_candidates"]) == 3
    assert len(data["feature_sets"]) == 4

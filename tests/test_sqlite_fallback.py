"""
Phase 12.4: Focused SQLite Fallback Analytical API Integration Tests
Tests all analytical endpoints under forced SQLite fallback mode to ensure
zero HTTP 500 errors, canonical cohort preservation, and exact ranking logic.
"""

import pytest
from fastapi.testclient import TestClient
from src.api.main import app
from src.database.connection import get_engine

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def verify_sqlite_engine():
    engine = get_engine()
    assert engine.dialect.name == "sqlite", "Tests must execute under SQLite fallback"


def test_race_summary_sqlite_fallback():
    """Verify /api/race/summary returns canonical 34 clean laps under SQLite."""
    res = client.get("/api/race/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["race_id"] == "2024_abu_dhabi"
    assert data["total_participating_drivers"] == 20
    assert data["total_laps_analyzed"] == 96
    assert data["total_clean_flying_laps"] == 34
    assert data["fastest_valid_lap_s"] == 88.995


def test_race_fastest_laps_sqlite_fallback():
    """Verify /api/race/fastest-laps ranking and gap to P1."""
    res = client.get("/api/race/fastest-laps?limit=15")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 15
    # P1 must be Carlos Sainz (SAI) 88.995s
    assert data[0]["session_rank"] == 1
    assert data[0]["driver_id"] == "SAI"
    assert data[0]["lap_time_s"] == 88.995
    assert data[0]["gap_to_p1_s"] == 0.0
    # P2 must be Lando Norris (NOR) 89.010s
    assert data[1]["driver_id"] == "NOR"
    assert data[1]["lap_time_s"] == 89.010
    assert data[1]["gap_to_p1_s"] == 0.015


def test_sector_benchmarks_sqlite_fallback():
    """Verify /api/race/sector-benchmarks returns 3 sectors with valid best drivers."""
    res = client.get("/api/race/sector-benchmarks")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 3
    sectors = [d["sector_number"] for d in data]
    assert sectors == [1, 2, 3]


def test_drivers_list_sqlite_fallback():
    """Verify /api/drivers/list returns 20 drivers."""
    res = client.get("/api/drivers/list")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 20


def test_driver_summary_clean_only_sqlite_fallback():
    """Verify /api/drivers/summary?clean_only=true returns exactly 18 eligible drivers."""
    res = client.get("/api/drivers/summary?clean_only=true")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 18
    # Top driver must be SAI with 88.995s best lap
    assert data[0]["driver_id"] == "SAI"
    assert data[0]["best_lap_time_s"] == 88.995
    assert data[0]["clean_flying_laps"] == 2
    # Check that PER and PIA are excluded from clean-only
    driver_ids = [d["driver_id"] for d in data]
    assert "PER" not in driver_ids
    assert "PIA" not in driver_ids


def test_driver_summary_all_drivers_sqlite_fallback():
    """Verify /api/drivers/summary?clean_only=false returns all 20 drivers."""
    res = client.get("/api/drivers/summary?clean_only=false")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 20
    driver_ids = [d["driver_id"] for d in data]
    assert "PER" in driver_ids
    assert "PIA" in driver_ids


def test_head_to_head_sqlite_fallback():
    """Verify /api/drivers/head-to-head compares two drivers."""
    res = client.get("/api/drivers/head-to-head?driver_a=VER&driver_b=LEC")
    assert res.status_code == 200
    data = res.json()
    assert data["driver_a"]["driver_id"] == "VER"
    assert data["driver_b"]["driver_id"] == "LEC"
    assert len(data["metrics"]) >= 8


def test_telemetry_corners_sqlite_fallback():
    """Verify /api/telemetry/corners returns 20 corners."""
    res = client.get("/api/telemetry/corners")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 20


def test_telemetry_speed_traps_sqlite_fallback():
    """Verify /api/telemetry/speed-traps returns 18 clean driver peaks."""
    res = client.get("/api/telemetry/speed-traps")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 18
    assert data[0]["speed_rank"] == 1


def test_telemetry_braking_zones_sqlite_fallback():
    """Verify /api/telemetry/braking-zones returns ranked braking zones."""
    res = client.get("/api/telemetry/braking-zones")
    assert res.status_code == 200
    data = res.json()
    assert len(data) > 0


def test_analytics_views_data_sqlite_fallback():
    """Verify /api/analytics/view-data/v_driver_performance_summary executes successfully under SQLite."""
    res = client.get("/api/analytics/view-data/v_driver_performance_summary?limit=10")
    assert res.status_code == 200
    data = res.json()
    assert data["view_name"] == "v_driver_performance_summary"
    assert len(data["rows"]) == 10
    assert data["total_rows"] == 20


def test_streaming_endpoints_sqlite_graceful():
    """Verify streaming endpoints return honest empty state under SQLite instead of 500."""
    res_dist = client.get("/api/streaming/driver-distribution")
    assert res_dist.status_code == 200
    assert res_dist.json() == []

    res_batch = client.get("/api/streaming/batch-history?limit=10")
    assert res_batch.status_code == 200
    assert res_batch.json() == []

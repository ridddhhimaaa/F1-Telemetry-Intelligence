"""Driver intelligence API routes."""

from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text
from src.database.connection import get_engine
from src.database.sqlite_analytics import SQLiteAnalyticsRepository
from src.api.schemas import (
    DriverListItem,
    DriverPerformanceSummaryItem,
    TeammateComparisonItem,
)

router = APIRouter(prefix="/drivers", tags=["Driver Intelligence"])


@router.get("/list", response_model=List[DriverListItem])
def get_drivers():
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        return repo.get_driver_list()

    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT driver_id, driver_name, team, driver_number FROM analytics.dim_driver ORDER BY driver_id ASC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/summary", response_model=List[DriverPerformanceSummaryItem])
def get_driver_performance_summary(clean_only: bool = True):
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        return repo.get_driver_performance_summary(clean_only=clean_only)

    where_clause = "WHERE clean_flying_laps > 0" if clean_only else ""
    query = f"SELECT * FROM analytics.v_driver_performance_summary {where_clause} ORDER BY pace_rank ASC NULLS LAST;"
    with engine.connect() as conn:
        res = conn.execute(text(query)).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/teammates", response_model=List[TeammateComparisonItem])
def get_teammate_comparisons():
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        return repo.get_teammate_comparisons()

    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_teammate_comparison ORDER BY team_delta_s DESC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/head-to-head")
def get_head_to_head(
    driver_a: str = Query("VER", description="First driver code (e.g. VER)"),
    driver_b: str = Query("HAM", description="Second driver code (e.g. HAM)"),
) -> Dict[str, Any]:
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        summary = repo.get_driver_performance_summary(clean_only=False)
        driver_map = {d["driver_id"]: d for d in summary}
    else:
        with engine.connect() as conn:
            query = text("""
                SELECT * FROM analytics.v_driver_performance_summary
                WHERE driver_id IN (:d1, :d2);
            """)
            rows = conn.execute(query, {"d1": driver_a.upper(), "d2": driver_b.upper()}).mappings().fetchall()
            driver_map = {r["driver_id"]: dict(r) for r in rows}

    if driver_a.upper() not in driver_map or driver_b.upper() not in driver_map:
        raise HTTPException(status_code=404, detail="One or both drivers not found in performance summary.")

    d1 = driver_map[driver_a.upper()]
    d2 = driver_map[driver_b.upper()]

    # Compute normalized radar/comparison metrics
    metrics = [
        {"metric": "Best Lap Time (s)", "driver_a": d1.get("best_lap_time_s"), "driver_b": d2.get("best_lap_time_s")},
        {"metric": "Average Speed (km/h)", "driver_a": d1.get("avg_clean_speed_kmh"), "driver_b": d2.get("avg_clean_speed_kmh")},
        {"metric": "Maximum Speed (km/h)", "driver_a": d1.get("max_clean_speed_kmh"), "driver_b": d2.get("max_clean_speed_kmh")},
        {"metric": "Full Throttle %", "driver_a": d1.get("full_throttle_pct"), "driver_b": d2.get("full_throttle_pct")},
        {"metric": "Braking %", "driver_a": d1.get("braking_pct"), "driver_b": d2.get("braking_pct")},
        {"metric": "DRS Active %", "driver_a": d1.get("drs_active_pct"), "driver_b": d2.get("drs_active_pct")},
        {"metric": "Mean Apex Speed (km/h)", "driver_a": d1.get("avg_apex_speed_kmh"), "driver_b": d2.get("avg_apex_speed_kmh")},
        {"metric": "Lap Consistency (stddev s)", "driver_a": d1.get("lap_time_stddev_s"), "driver_b": d2.get("lap_time_stddev_s")},
    ]

    return {
        "driver_a": d1,
        "driver_b": d2,
        "metrics": metrics,
    }

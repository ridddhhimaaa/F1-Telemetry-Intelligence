"""SQL Analytics Data Mart explorer routes."""

from typing import List, Dict, Any, Optional
from pathlib import Path
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text
from src.database.connection import get_engine
from src.database.sqlite_analytics import SQLiteAnalyticsRepository

router = APIRouter(prefix="/analytics", tags=["SQL Analytics Data Marts"])

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BENCHMARK_CSV = PROJECT_ROOT / "reports" / "feature_engineering" / "sql_execution" / "mart_benchmarks.csv"

ALLOWED_VIEWS = {
    "v_race_summary": {
        "title": "Race Intelligence Summary",
        "domain": "Race",
        "description": "Grand Prix level overview, driver counts, lap regime distribution, and speed extremes.",
    },
    "v_race_fastest_laps": {
        "title": "Fastest Clean Flying Laps",
        "domain": "Race",
        "description": "Session lap ranking strictly on COMPLETE_FLYING_LAP with delta to P1.",
    },
    "v_race_sector_benchmarks": {
        "title": "Sector Benchmarks & Theoretical Best",
        "domain": "Race",
        "description": "Best sector durations across drivers and theoretical optimal lap calculation.",
    },
    "v_driver_performance_summary": {
        "title": "Driver Performance Summary",
        "domain": "Driver",
        "description": "Comparative driver performance, lap consistency, speed consistency, and throttle/braking dynamics.",
    },
    "v_teammate_comparison": {
        "title": "Teammate Intra-Team Pace Gap",
        "domain": "Driver",
        "description": "Head-to-head comparison between constructor teammates across clean laps.",
    },
    "v_corner_performance_analysis": {
        "title": "Corner Performance & Apex Dynamics",
        "domain": "Telemetry",
        "description": "Curvature-derived apex speeds, deceleration speed loss, and apex pace leaders.",
    },
    "v_speed_trap_standings": {
        "title": "Speed Trap Velocity Standings",
        "domain": "Telemetry",
        "description": "Maximum straight-line velocity observed on clean flying laps.",
    },
    "v_braking_zones_analysis": {
        "title": "Braking Severity Analysis",
        "domain": "Telemetry",
        "description": "Ranking of circuit braking zones by entry deceleration speed loss.",
    },
    "v_streaming_pipeline_health": {
        "title": "Streaming Pipeline Health",
        "domain": "Streaming",
        "description": "Kafka to Spark Structured Streaming micro-batch operational metrics and deduplication rates.",
    },
    "v_streaming_driver_event_distribution": {
        "title": "Driver Streaming Event Distribution",
        "domain": "Streaming",
        "description": "Ingestion coverage and sample reconciliation per driver between batch and streaming.",
    },
}


@router.get("/views")
def list_views():
    return [
        {"view_name": k, "title": v["title"], "domain": v["domain"], "description": v["description"]}
        for k, v in ALLOWED_VIEWS.items()
    ]


@router.get("/view-data/{view_name}")
def get_view_data(
    view_name: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    sort_by: Optional[str] = None,
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
) -> Dict[str, Any]:
    if view_name not in ALLOWED_VIEWS:
        raise HTTPException(status_code=400, detail=f"Invalid view name. Allowed views: {list(ALLOWED_VIEWS.keys())}")

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        dispatch = {
            "v_race_summary": lambda: [repo.get_race_summary()] if repo.get_race_summary() else [],
            "v_race_fastest_laps": lambda: repo.get_fastest_laps(limit=200),
            "v_race_sector_benchmarks": lambda: repo.get_sector_benchmarks(),
            "v_driver_performance_summary": lambda: repo.get_driver_performance_summary(clean_only=False),
            "v_teammate_comparison": lambda: repo.get_teammate_comparisons(),
            "v_corner_performance_analysis": lambda: repo.get_corner_performance(),
            "v_speed_trap_standings": lambda: repo.get_speed_traps(),
            "v_braking_zones_analysis": lambda: repo.get_braking_zones(),
        }
        all_rows = dispatch.get(view_name, lambda: [])()
        if sort_by and all_rows and sort_by in all_rows[0]:
            reverse = sort_dir.lower() == "desc"
            all_rows.sort(key=lambda r: (r.get(sort_by) is None, r.get(sort_by)), reverse=reverse)
        paged_rows = all_rows[offset : offset + limit]
        cols = list(all_rows[0].keys()) if all_rows else []
        return {
            "view_name": view_name,
            "metadata": ALLOWED_VIEWS[view_name],
            "total_rows": len(all_rows),
            "limit": limit,
            "offset": offset,
            "columns": cols,
            "rows": paged_rows,
        }

    with engine.connect() as conn:
        # Get total count
        count_query = text(f"SELECT COUNT(*) FROM analytics.{view_name};")
        total_rows = conn.execute(count_query).scalar()

        # Build query safely
        order_clause = ""
        if sort_by:
            # Validate sort_by against column names
            col_check = conn.execute(
                text("""
                    SELECT column_name FROM information_schema.columns 
                    WHERE table_schema = 'analytics' AND table_name = :v;
                """),
                {"v": view_name},
            ).fetchall()
            valid_cols = [c[0] for c in col_check]
            if sort_by in valid_cols:
                direction = "DESC" if sort_dir.lower() == "desc" else "ASC"
                order_clause = f"ORDER BY {sort_by} {direction}"

        data_query = text(f"SELECT * FROM analytics.{view_name} {order_clause} LIMIT :limit OFFSET :offset;")
        res = conn.execute(data_query, {"limit": limit, "offset": offset})
        rows = [dict(r) for r in res.mappings().fetchall()]

        # Columns metadata
        columns = list(rows[0].keys()) if rows else []

        return {
            "view_name": view_name,
            "metadata": ALLOWED_VIEWS[view_name],
            "total_rows": total_rows,
            "limit": limit,
            "offset": offset,
            "columns": columns,
            "rows": rows,
        }


@router.get("/benchmarks")
def get_benchmarks():
    if not BENCHMARK_CSV.exists():
        return {"benchmarks": []}
    df = pd.read_csv(BENCHMARK_CSV)
    return {"benchmarks": df.to_dict(orient="records")}

"""Telemetry intelligence API routes."""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text
from src.database.connection import get_engine
from src.database.sqlite_analytics import SQLiteAnalyticsRepository
from src.api.schemas import (
    CornerPerformanceItem,
    SpeedTrapItem,
    BrakingZoneItem,
    TelemetryPoint,
    TelemetrySliceResponse,
)

router = APIRouter(prefix="/telemetry", tags=["Telemetry Intelligence"])


@router.get("/slices", response_model=TelemetrySliceResponse)
def get_telemetry_slice(
    driver_id: str = Query("VER", description="Driver identifier (e.g. VER)"),
    lap_number: int = Query(4, description="Lap number (1-5)"),
    min_distance: Optional[float] = Query(None, description="Start distance (m)"),
    max_distance: Optional[float] = Query(None, description="End distance (m)"),
    downsample_step: int = Query(2, ge=1, le=10, description="Downsample step to keep payload light"),
):
    engine = get_engine()
    laps_table = "laps" if engine.dialect.name == "sqlite" else "public.laps"
    telemetry_table = "telemetry_features" if engine.dialect.name == "sqlite" else "public.telemetry_features"
    with engine.connect() as conn:
        # Check lap classification
        lap_info = conn.execute(
            text(f"SELECT lap_classification FROM {laps_table} WHERE driver_id = :d AND lap_number = :l;"),
            {"d": driver_id.upper(), "l": lap_number},
        ).fetchone()

        if not lap_info:
            raise HTTPException(status_code=404, detail=f"No telemetry data found for driver {driver_id} lap {lap_number}")

        classification = lap_info[0]

        # Query telemetry points
        where_conds = ["driver_id = :d", "lap_number = :l"]
        params = {"d": driver_id.upper(), "l": lap_number}

        if min_distance is not None:
            where_conds.append("distance_m >= :min_d")
            params["min_d"] = min_distance
        if max_distance is not None:
            where_conds.append("distance_m <= :max_d")
            params["max_d"] = max_distance

        where_clause = " AND ".join(where_conds)

        sql = f"""
            SELECT 
                distance_m,
                speed_kmh,
                throttle_pct,
                is_braking,
                rpm,
                gear,
                drs,
                corner_id,
                sector
            FROM {telemetry_table}
            WHERE {where_clause}
            ORDER BY distance_m ASC;
        """

        rows = conn.execute(text(sql), params).mappings().fetchall()
        total_samples = len(rows)

        # Apply downsample step
        selected_rows = rows[::downsample_step] if downsample_step > 1 else rows

        points = [
            TelemetryPoint(
                distance_m=round(r["distance_m"], 1),
                speed_kmh=round(r["speed_kmh"], 1),
                throttle_pct=round(r["throttle_pct"], 1),
                is_braking=r["is_braking"] or 0,
                rpm=r["rpm"],
                gear=r["gear"],
                drs=r["drs"],
                corner_id=r["corner_id"],
                sector=r["sector"],
            )
            for r in selected_rows
        ]

        return TelemetrySliceResponse(
            driver_id=driver_id.upper(),
            lap_number=lap_number,
            lap_classification=classification,
            sample_count=total_samples,
            downsampled=(downsample_step > 1),
            points=points,
        )


@router.get("/corners", response_model=List[CornerPerformanceItem])
def get_corner_performance():
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        return repo.get_corner_performance()

    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_corner_performance_analysis ORDER BY corner_id ASC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/speed-traps", response_model=List[SpeedTrapItem])
def get_speed_traps():
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        return repo.get_speed_traps()

    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_speed_trap_standings ORDER BY speed_rank ASC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/braking-zones", response_model=List[BrakingZoneItem])
def get_braking_zones():
    engine = get_engine()
    if engine.dialect.name == "sqlite":
        repo = SQLiteAnalyticsRepository(engine)
        return repo.get_braking_zones()

    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_braking_zones_analysis ORDER BY braking_severity_rank ASC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/available-laps")
def get_available_laps(driver_id: Optional[str] = None):
    engine = get_engine()
    laps_table = "laps" if engine.dialect.name == "sqlite" else "public.laps"
    with engine.connect() as conn:
        where = "WHERE driver_id = :d" if driver_id else ""
        params = {"d": driver_id.upper()} if driver_id else {}
        res = conn.execute(
            text(f"SELECT driver_id, lap_number, lap_classification, lap_time_s FROM {laps_table} {where} ORDER BY driver_id, lap_number;"),
            params,
        ).mappings().fetchall()
        return [dict(r) for r in res]

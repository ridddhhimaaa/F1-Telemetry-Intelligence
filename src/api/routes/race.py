"""Race intelligence API routes."""

from typing import List
from fastapi import APIRouter, HTTPException
from sqlalchemy import text
from src.database.connection import get_engine
from src.api.schemas import (
    RaceSummaryResponse,
    FastestLapItem,
    SectorBenchmarkItem,
    LapDistributionItem,
)

router = APIRouter(prefix="/race", tags=["Race Intelligence"])


@router.get("/summary", response_model=RaceSummaryResponse)
def get_race_summary():
    engine = get_engine()
    with engine.connect() as conn:
        res = conn.execute(text("SELECT * FROM analytics.v_race_summary;")).mappings().fetchone()
        if not res:
            raise HTTPException(status_code=404, detail="Race summary not found.")
        return dict(res)


@router.get("/fastest-laps", response_model=List[FastestLapItem])
def get_fastest_laps(limit: int = 20):
    engine = get_engine()
    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_race_fastest_laps ORDER BY session_rank ASC LIMIT :limit;"),
            {"limit": limit},
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/sector-benchmarks", response_model=List[SectorBenchmarkItem])
def get_sector_benchmarks():
    engine = get_engine()
    with engine.connect() as conn:
        res = conn.execute(
            text("SELECT * FROM analytics.v_race_sector_benchmarks ORDER BY sector_number ASC;")
        ).mappings().fetchall()
        return [dict(r) for r in res]


@router.get("/lap-distribution", response_model=List[LapDistributionItem])
def get_lap_distribution():
    engine = get_engine()
    with engine.connect() as conn:
        res = conn.execute(text("""
            SELECT 
                lap_classification AS classification,
                COUNT(*) AS count,
                ROUND((COUNT(*)::numeric / SUM(COUNT(*)) OVER () * 100.0), 2) AS percentage
            FROM public.laps
            GROUP BY lap_classification
            ORDER BY count DESC;
        """)).mappings().fetchall()
        return [dict(r) for r in res]

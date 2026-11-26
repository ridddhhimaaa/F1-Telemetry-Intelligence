"""
F1 Telemetry Intelligence: Data Mart Performance Benchmarking
Executes EXPLAIN ANALYZE and benchmarks queries on Phase 9 Data Marts.
Exports detailed plan output and latency metrics to reports.
"""

import sys
import os
import time
import pandas as pd
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text
from src.database.connection import get_engine
OUTPUT_DIR = PROJECT_ROOT / "reports" / "feature_engineering" / "sql_execution"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

BENCHMARK_QUERIES = [
    {
        "query_id": "MART_RACE_01",
        "name": "Race Intelligence Summary",
        "sql": "SELECT * FROM analytics.v_race_summary;",
    },
    {
        "query_id": "MART_RACE_02",
        "name": "Fastest Clean Flying Laps Ranking",
        "sql": "SELECT * FROM analytics.v_race_fastest_laps;",
    },
    {
        "query_id": "MART_RACE_03",
        "name": "Sector Benchmarks & Theoretical Best Lap",
        "sql": "SELECT * FROM analytics.v_race_sector_benchmarks;",
    },
    {
        "query_id": "MART_DRIVER_01",
        "name": "Driver Performance Summary (Clean Laps)",
        "sql": "SELECT * FROM analytics.v_driver_performance_summary WHERE clean_flying_laps > 0;",
    },
    {
        "query_id": "MART_DRIVER_02",
        "name": "Teammate Pace Comparison",
        "sql": "SELECT * FROM analytics.v_teammate_comparison;",
    },
    {
        "query_id": "MART_TELEMETRY_01",
        "name": "Corner Performance Analysis",
        "sql": "SELECT * FROM analytics.v_corner_performance_analysis;",
    },
    {
        "query_id": "MART_TELEMETRY_02",
        "name": "Speed Trap Velocity Standings",
        "sql": "SELECT * FROM analytics.v_speed_trap_standings;",
    },
    {
        "query_id": "MART_STREAMING_01",
        "name": "Streaming Pipeline Health",
        "sql": "SELECT * FROM analytics.v_streaming_pipeline_health;",
    },
    {
        "query_id": "MART_STREAMING_02",
        "name": "Driver Streaming Event Distribution",
        "sql": "SELECT * FROM analytics.v_streaming_driver_event_distribution;",
    },
]


def benchmark_data_marts():
    engine = get_engine()
    results = []
    
    print("=" * 80)
    print("EXPLAIN ANALYZE & LATENCY BENCHMARKS FOR PHASE 9 DATA MARTS")
    print("=" * 80)
    
    with engine.connect() as conn:
        for q in BENCHMARK_QUERIES:
            qid = q["query_id"]
            qname = q["name"]
            query_sql = q["sql"]
            
            # Execute EXPLAIN ANALYZE
            explain_sql = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) {query_sql}"
            explain_res = conn.execute(text(explain_sql))
            plan_lines = [row[0] for row in explain_res.fetchall()]
            plan_text = "\n".join(plan_lines)
            
            # Extract planning and execution time from plan text
            exec_time_ms = 0.0
            plan_time_ms = 0.0
            for line in plan_lines:
                if "Execution Time:" in line:
                    exec_time_ms = float(line.replace("Execution Time:", "").replace("ms", "").strip())
                elif "Planning Time:" in line:
                    plan_time_ms = float(line.replace("Planning Time:", "").replace("ms", "").strip())
                    
            # Multiple timed runs for empirical latency
            durations = []
            for _ in range(5):
                t0 = time.perf_counter()
                conn.execute(text(query_sql))
                durations.append((time.perf_counter() - t0) * 1000.0)
                
            median_ms = sorted(durations)[len(durations) // 2]
            
            print(f"[{qid}] {qname}")
            print(f"   Planning: {plan_time_ms:.3f} ms | Plan Exec: {exec_time_ms:.3f} ms | Median Run: {median_ms:.3f} ms")
            
            results.append({
                "query_id": qid,
                "query_name": qname,
                "planning_time_ms": plan_time_ms,
                "execution_time_ms": exec_time_ms,
                "median_latency_ms": round(median_ms, 3),
                "plan_snippet": plan_lines[0] if plan_lines else "",
            })
            
    df = pd.DataFrame(results)
    out_csv = OUTPUT_DIR / "mart_benchmarks.csv"
    df.to_csv(out_csv, index=False)
    print(f"\nSaved benchmark results to {out_csv}")
    return df


if __name__ == "__main__":
    benchmark_data_marts()

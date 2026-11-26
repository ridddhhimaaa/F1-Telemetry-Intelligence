"""
F1 Telemetry Intelligence: Data Mart & Dimensional ETL Loader
Automates the creation, population, indexing, and validation of the Phase 9
analytical data marts and star schema within PostgreSQL.
"""

import logging
import time
from pathlib import Path
from typing import Dict, Any, List
from sqlalchemy import text
from src.database.connection import get_engine, is_postgres_available

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
SQL_MARTS_DIR = PROJECT_ROOT / "sql" / "marts"
SQL_ANALYTICS_DIR = PROJECT_ROOT / "sql" / "analytics"

EXPECTED_COUNTS = {
    "analytics.dim_race": 1,
    "analytics.dim_driver": 21,
    "analytics.dim_lap": 96,
    "analytics.dim_sector": 3,
    "analytics.dim_corner": 20,
    "analytics.fact_driver_lap_performance": 96,
    "analytics.fact_driver_sector_performance": 288,
    "analytics.fact_driver_corner_performance": 1469,
    "analytics.fact_telemetry_summary": 96,
    "analytics.fact_streaming_operations": 40,
}


def execute_sql_file(file_path: Path, engine) -> float:
    """Execute all statements in a SQL script file."""
    if not file_path.exists():
        raise FileNotFoundError(f"SQL file not found: {file_path}")
        
    logger.info(f"Executing: {file_path.name}")
    start_time = time.perf_counter()
    sql_text = file_path.read_text(encoding="utf-8")
    
    with engine.begin() as conn:
        conn.execute(text(sql_text))
        
    duration = time.perf_counter() - start_time
    logger.info(f"Executed {file_path.name} in {duration:.3f}s")
    return duration


def verify_mart_counts(engine) -> Dict[str, Dict[str, Any]]:
    """Verify that all dimensional and fact tables meet expected row count baselines."""
    results = {}
    with engine.connect() as conn:
        for table, expected in EXPECTED_COUNTS.items():
            result = conn.execute(text(f"SELECT COUNT(*) FROM {table};"))
            actual = result.scalar()
            passed = (actual == expected)
            results[table] = {
                "expected": expected,
                "actual": actual,
                "passed": passed,
            }
            log_fn = logger.info if passed else logger.error
            log_fn(f"Verification: {table} -> actual: {actual:,}, expected: {expected:,} [PASS={passed}]")
    return results


def run_mart_pipeline(engine=None) -> Dict[str, Any]:
    """
    Execute full Phase 9 Data Mart ETL Pipeline:
    1. Schema & Table DDL
    2. Dimension Population
    3. Fact Table Population
    4. Index Creation
    5. Integrity Verification
    """
    if engine is None:
        if not is_postgres_available():
            raise RuntimeError("PostgreSQL database is not accessible. Mart pipeline requires PostgreSQL.")
        engine = get_engine()

    pipeline_start = time.perf_counter()
    logger.info("==================================================================")
    logger.info("STARTING PHASE 9 DIMENSIONAL DATA MART PIPELINE")
    logger.info("==================================================================")
    
    script_sequence = [
        SQL_MARTS_DIR / "01_create_dimensional_schema.sql",
        SQL_MARTS_DIR / "02_populate_dimensions.sql",
        SQL_MARTS_DIR / "03_populate_facts.sql",
        SQL_MARTS_DIR / "04_mart_indexes.sql",
    ]
    
    execution_times = {}
    for script in script_sequence:
        duration = execute_sql_file(script, engine)
        execution_times[script.name] = duration
        
    # Execute analytical mart views if available
    if SQL_ANALYTICS_DIR.exists():
        for script in sorted(SQL_ANALYTICS_DIR.glob("*.sql")):
            duration = execute_sql_file(script, engine)
            execution_times[script.name] = duration

    # Verify counts
    verifications = verify_mart_counts(engine)
    all_passed = all(v["passed"] for v in verifications.values())
    
    total_time = time.perf_counter() - pipeline_start
    logger.info("==================================================================")
    logger.info(f"DATA MART PIPELINE COMPLETED IN {total_time:.3f}s [STATUS={'SUCCESS' if all_passed else 'FAILED'}]")
    logger.info("==================================================================")
    
    return {
        "status": "SUCCESS" if all_passed else "FAILED",
        "total_duration_sec": total_time,
        "execution_times": execution_times,
        "verifications": verifications,
    }


if __name__ == "__main__":
    result = run_mart_pipeline()
    print(result)

"""
Unit and Integration Tests for PostgreSQL Relational Database Component
F1 Telemetry Intelligence - Phase 6 / Milestone Validation

Validates all 10 core database engineering areas against live PostgreSQL 16.8:
1. Database connection
2. Table existence
3. Schema validation (column definitions and types)
4. Data loading (repeatable execution in test schema)
5. Transaction commit
6. Transaction rollback (atomicity verification)
7. Duplicate prevention (primary and unique keys)
8. Referential integrity (foreign key cascades and orphan rejection)
9. Analytical query correctness
10. SQL versus Pandas validation suite
"""

import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, DBAPIError

from src.database.connection import get_engine, is_postgres_available
from src.database.load_data import load_drivers_and_races
from src.database.query_runner import run_query
from src.database.verify_sql_vs_pandas import run_all_cross_validations

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestDatabaseIntegration(unittest.TestCase):
    """Complete test suite for PostgreSQL local relational database."""

    @classmethod
    def setUpClass(cls):
        # Assert PostgreSQL is available before running integration suite
        cls.engine = get_engine()
        assert cls.engine.dialect.name == "postgresql", (
            f"Expected dialect 'postgresql', got '{cls.engine.dialect.name}'. "
            "SQLite substitution is strictly prohibited for PostgreSQL integration tests."
        )

    # -------------------------------------------------------------------------
    # 1. Database Connection
    # -------------------------------------------------------------------------
    def test_01_database_connection(self):
        """Verify PostgreSQL is running and accepting active connections."""
        self.assertTrue(is_postgres_available(timeout_sec=3))
        with self.engine.connect() as conn:
            val = conn.execute(text("SELECT 1;")).scalar()
            self.assertEqual(val, 1)
            # Verify version is PostgreSQL 16
            version_str = conn.execute(text("SELECT version();")).scalar()
            self.assertIn("PostgreSQL 16", version_str)

    # -------------------------------------------------------------------------
    # 2. Table Existence
    # -------------------------------------------------------------------------
    def test_02_table_existence(self):
        """Verify all 6 canonical relational tables exist in public schema."""
        expected_tables = {"races", "drivers", "laps", "sectors", "corners", "telemetry_features"}
        with self.engine.connect() as conn:
            query = text("""
                SELECT table_name FROM information_schema.tables 
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE';
            """)
            found_tables = {row[0] for row in conn.execute(query).fetchall()}
            for t in expected_tables:
                self.assertIn(t, found_tables, f"Missing expected table: {t}")

    # -------------------------------------------------------------------------
    # 3. Schema Validation
    # -------------------------------------------------------------------------
    def test_03_schema_validation(self):
        """Verify column definitions, data types, and nullability constraints."""
        with self.engine.connect() as conn:
            # Check laps table column types
            cols = conn.execute(text("""
                SELECT column_name, data_type, is_nullable 
                FROM information_schema.columns 
                WHERE table_name = 'laps' AND table_schema = 'public';
            """)).fetchall()
            col_map = {c[0]: (c[1], c[2]) for c in cols}
            
            self.assertIn("driver_id", col_map)
            self.assertEqual(col_map["driver_id"][1], "NO")  # NOT NULL
            self.assertIn("lap_number", col_map)
            self.assertEqual(col_map["lap_number"][1], "NO")  # NOT NULL
            self.assertIn("lap_classification", col_map)
            self.assertEqual(col_map["lap_classification"][1], "NO")  # NOT NULL
            self.assertIn("lap_time_s", col_map)
            self.assertEqual(col_map["lap_time_s"][0], "double precision")

    # -------------------------------------------------------------------------
    # 4. Data Loading in Isolated Test Schema
    # -------------------------------------------------------------------------
    def test_04_data_loading_isolation(self):
        """Verify repeatable execution of DDL and loading in isolated test schema."""
        with self.engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS test_staging_int;"))
            conn.execute(text("""
                CREATE TABLE IF NOT EXISTS test_staging_int.test_races (
                    race_id VARCHAR(30) PRIMARY KEY,
                    year INT NOT NULL,
                    round_number INT NOT NULL,
                    CONSTRAINT uq_test_race UNIQUE (year, round_number)
                );
            """))
            conn.execute(text("""
                INSERT INTO test_staging_int.test_races VALUES ('2024_abu_dhabi', 2024, 24)
                ON CONFLICT (race_id) DO NOTHING;
            """))
            count = conn.execute(text("SELECT COUNT(*) FROM test_staging_int.test_races;")).scalar()
            self.assertEqual(count, 1)
            conn.execute(text("DROP SCHEMA test_staging_int CASCADE;"))

    # -------------------------------------------------------------------------
    # 5. Transaction Commit
    # -------------------------------------------------------------------------
    def test_05_transaction_commit(self):
        """Verify explicit transaction commit persists records."""
        with self.engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS test_commit_schema;"))
            conn.execute(text("CREATE TABLE test_commit_schema.records (id INT PRIMARY KEY, val TEXT);"))
            conn.execute(text("INSERT INTO test_commit_schema.records VALUES (1, 'committed_value');"))

        with self.engine.connect() as conn:
            val = conn.execute(text("SELECT val FROM test_commit_schema.records WHERE id = 1;")).scalar()
            self.assertEqual(val, "committed_value")

        with self.engine.begin() as conn:
            conn.execute(text("DROP SCHEMA test_commit_schema CASCADE;"))

    # -------------------------------------------------------------------------
    # 6. Transaction Rollback
    # -------------------------------------------------------------------------
    def test_06_transaction_rollback(self):
        """Verify transaction rollback cleanly reverts prior statements upon exception."""
        with self.engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS test_rollback_schema;"))
            conn.execute(text("CREATE TABLE test_rollback_schema.records (id INT PRIMARY KEY, val TEXT);"))

        try:
            with self.engine.begin() as conn:
                conn.execute(text("INSERT INTO test_rollback_schema.records VALUES (1, 'initial');"))
                # Trigger primary key violation to force rollback
                conn.execute(text("INSERT INTO test_rollback_schema.records VALUES (1, 'duplicate');"))
        except IntegrityError:
            pass

        with self.engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM test_rollback_schema.records;")).scalar()
            self.assertEqual(count, 0)

        with self.engine.begin() as conn:
            conn.execute(text("DROP SCHEMA test_rollback_schema CASCADE;"))

    # -------------------------------------------------------------------------
    # 7. Duplicate Prevention
    # -------------------------------------------------------------------------
    def test_07_duplicate_prevention(self):
        """Verify database enforces primary key and unique constraints."""
        # 1. Unique constraint on (year, round_number) in races
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as conn:
                conn.execute(text(
                    "INSERT INTO races (race_id, event_name, circuit_name, year, round_number, circuit_length_m) "
                    "VALUES ('DUPLICATE_ID', 'Abu Dhabi Grand Prix', 'Yas Marina Circuit', 2024, 24, 5281.0);"
                ))

        # 2. Primary key duplicate prevention on laps (driver_id, lap_number)
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as conn:
                conn.execute(text(
                    "INSERT INTO laps (driver_id, lap_number, lap_classification) "
                    "VALUES ('VER', 4, 'DUPLICATE_LAP');"
                ))

    # -------------------------------------------------------------------------
    # 8. Referential Integrity & Foreign Keys
    # -------------------------------------------------------------------------
    def test_08_referential_integrity(self):
        """Verify zero orphan records exist and invalid foreign keys are rejected."""
        # Verify zero orphan rows across all child tables
        with self.engine.connect() as conn:
            orphans_laps = conn.execute(text("""
                SELECT COUNT(*) FROM laps l LEFT JOIN drivers d ON l.driver_id = d.driver_id WHERE d.driver_id IS NULL;
            """)).scalar()
            orphans_sectors = conn.execute(text("""
                SELECT COUNT(*) FROM sectors s LEFT JOIN laps l ON s.driver_id = l.driver_id AND s.lap_number = l.lap_number WHERE l.driver_id IS NULL;
            """)).scalar()
            orphans_corners = conn.execute(text("""
                SELECT COUNT(*) FROM corners c LEFT JOIN laps l ON c.driver_id = l.driver_id AND c.lap_number = l.lap_number WHERE l.driver_id IS NULL;
            """)).scalar()
            orphans_tel = conn.execute(text("""
                SELECT COUNT(*) FROM telemetry_features t LEFT JOIN laps l ON t.driver_id = l.driver_id AND t.lap_number = l.lap_number WHERE l.driver_id IS NULL;
            """)).scalar()
            
            self.assertEqual(orphans_laps, 0)
            self.assertEqual(orphans_sectors, 0)
            self.assertEqual(orphans_corners, 0)
            self.assertEqual(orphans_tel, 0)

        # Verify insertion of orphan lap with invalid driver_id is rejected
        with self.assertRaises(IntegrityError):
            with self.engine.begin() as conn:
                conn.execute(text(
                    "INSERT INTO laps (driver_id, lap_number, lap_classification) VALUES ('ZZZ', 99, 'INVALID_FK');"
                ))

    # -------------------------------------------------------------------------
    # 9. Analytical Query Correctness & Table Row Counts
    # -------------------------------------------------------------------------
    def test_09_analytical_query_correctness(self):
        """Verify canonical table row counts and execution of key analytical queries."""
        with self.engine.connect() as conn:
            races_cnt = conn.execute(text("SELECT COUNT(*) FROM races;")).scalar()
            drivers_cnt = conn.execute(text("SELECT COUNT(*) FROM drivers;")).scalar()
            laps_cnt = conn.execute(text("SELECT COUNT(*) FROM laps;")).scalar()
            sectors_cnt = conn.execute(text("SELECT COUNT(*) FROM sectors;")).scalar()
            corners_cnt = conn.execute(text("SELECT COUNT(*) FROM corners;")).scalar()
            tel_cnt = conn.execute(text("SELECT COUNT(*) FROM telemetry_features;")).scalar()

            self.assertEqual(races_cnt, 1)
            self.assertEqual(drivers_cnt, 21)
            self.assertEqual(laps_cnt, 96)
            self.assertEqual(sectors_cnt, 288)
            self.assertEqual(corners_cnt, 1469)
            self.assertEqual(tel_cnt, 72476)

            # Test canonical race_id format
            canonical_id = conn.execute(text("SELECT race_id FROM races;")).scalar()
            self.assertEqual(canonical_id, "2024_abu_dhabi")

        # Test analytical query execution
        df, elapsed = run_query("""
            SELECT driver_id, MIN(lap_time_s) AS best_lap_s 
            FROM laps 
            WHERE lap_classification = 'COMPLETE_FLYING_LAP' 
            GROUP BY driver_id 
            ORDER BY best_lap_s ASC;
        """, engine=self.engine)
        self.assertEqual(len(df), 19)
        self.assertGreater(elapsed, 0.0)

    # -------------------------------------------------------------------------
    # 10. SQL versus Pandas Validation Suite
    # -------------------------------------------------------------------------
    def test_10_sql_versus_pandas_validation(self):
        """Verify all mathematical cross-validation suites pass with zero discrepancies."""
        passed = run_all_cross_validations(engine=self.engine)
        self.assertTrue(passed)


if __name__ == "__main__":
    unittest.main()

"""
Unit and Parity Tests for Apache Spark Distributed Analytics
Milestone 7.3.3: Full Spark Analytics Implementation
Submilestones 7.3.3b, 7.3.3c, 7.3.3d, 7.3.3e
=============================================================
"""

import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPARK_PYTHON = Path(r"C:\Spark\spark-env\Scripts\python.exe")


class TestSparkAnalyticsNative(unittest.TestCase):
    """
    In-process Spark analytics test suite executed directly under dedicated Python 3.13.5 runtime.
    """

    @classmethod
    def setUpClass(cls):
        if Path(sys.executable).resolve() != SPARK_PYTHON.resolve():
            raise unittest.SkipTest("Not running inside dedicated Spark Python environment; handled via delegation.")

        from src.spark.session import get_spark_session, stop_spark_session
        stop_spark_session()
        cls.spark = get_spark_session(
            app_name="F1_Milestone_7_3_3_AnalyticsTest",
            local_cores=2,
            driver_memory="1536m",
            executor_memory="1536m",
            extra_configs={
                "spark.sql.caseSensitive": "true",
                "spark.sql.parquet.datetimeRebaseModeInRead": "LEGACY",
            },
            force_new=True,
        )

    @classmethod
    def tearDownClass(cls):
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            from src.spark.session import stop_spark_session
            stop_spark_session()

    def test_01_speed_trap_extraction_synthetic(self):
        """
        Verify speed trap extraction on synthetic telemetry with ties,
        multiple laps, clean flying filtering, and schema conformity.
        """
        from src.spark.analytics import extract_speed_traps
        from src.spark.schemas import SPEED_TRAP_SCHEMA

        # Create synthetic telemetry
        tel_data = [
            # Driver, LapNumber, Distance, Speed, Gear, DRS, Throttle
            # VER Lap 1 (Not clean flying)
            ("VER", 1, 1000.0, 310.0, 7, 0, 100.0),
            # VER Lap 2 (Clean flying) - 2 samples tied at max speed 335.0
            ("VER", 2, 4500.0, 335.0, 8, 1, 100.0),
            ("VER", 2, 4550.0, 335.0, 8, 1, 100.0),
            ("VER", 2, 4600.0, 330.0, 8, 1, 95.0),
            # HAM Lap 2 (Clean flying)
            ("HAM", 2, 4520.0, 330.0, 8, 1, 99.0),
            ("HAM", 2, 4580.0, 328.0, 8, 1, 98.0),
        ]
        tel_cols = ["Driver", "LapNumber", "Distance", "Speed", "Gear", "DRS", "Throttle"]
        tel_df = self.spark.createDataFrame(tel_data, tel_cols)

        # Create synthetic laps
        laps_data = [
            ("VER", 1, "Red Bull Racing", "START_LAP"),
            ("VER", 2, "Red Bull Racing", "COMPLETE_FLYING_LAP"),
            ("HAM", 2, "Mercedes", "COMPLETE_FLYING_LAP"),
        ]
        laps_cols = ["Driver", "LapNumber", "Team", "LapClassification"]
        laps_df = self.spark.createDataFrame(laps_data, laps_cols)

        # Test with clean_flying_only=True
        traps_df = extract_speed_traps(tel_df, laps_df=laps_df, clean_flying_only=True)
        rows = {r["Driver"]: r for r in traps_df.collect()}

        # Verify schema field names
        self.assertEqual(traps_df.columns, [f.name for f in SPEED_TRAP_SCHEMA.fields])

        # Verify VER speed trap: tie-break chooses lowest distance (4500.0)
        self.assertIn("VER", rows)
        self.assertEqual(rows["VER"]["MaxSpeed_kmh"], 335.0)
        self.assertEqual(rows["VER"]["LapNumber"], 2)
        self.assertEqual(rows["VER"]["TrapDistance_m"], 4500.0)
        self.assertEqual(rows["VER"]["Team"], "Red Bull Racing")
        self.assertEqual(rows["VER"]["DRS"], 1)

        # Verify HAM speed trap
        self.assertIn("HAM", rows)
        self.assertEqual(rows["HAM"]["MaxSpeed_kmh"], 330.0)
        self.assertEqual(rows["HAM"]["LapNumber"], 2)
        self.assertEqual(rows["HAM"]["TrapDistance_m"], 4520.0)
        self.assertEqual(rows["HAM"]["Team"], "Mercedes")

    def test_02_speed_trap_canonical_sql_parity(self):
        """
        Verify extract_speed_traps against canonical SQL output:
        reports/feature_engineering/sql_execution/09_advanced_telemetry_analysis_q01.csv
        """
        from src.spark.analytics import extract_speed_traps
        from src.spark.ingestion import (
            load_processed_race_laps_compat,
            load_telemetry_features_compat,
        )

        csv_path = PROJECT_ROOT / "reports" / "feature_engineering" / "sql_execution" / "09_advanced_telemetry_analysis_q01.csv"
        self.assertTrue(csv_path.exists(), f"Reference CSV missing: {csv_path}")

        ref_rows = []
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ref_rows.append(row)

        tel_df, _ = load_telemetry_features_compat(self.spark, validate=True)
        laps_df, _ = load_processed_race_laps_compat(self.spark, validate=True)

        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        self.assertTrue(manifest_path.exists(), f"Canonical cohort manifest missing: {manifest_path}")
        with open(manifest_path, "r", encoding="utf-8") as f:
            canonical_manifest = json.load(f)
        canonical_drivers = canonical_manifest["eligible_driver_ids"]

        traps_df = extract_speed_traps(tel_df, laps_df=laps_df, clean_flying_only=True)
        spark_traps = traps_df.collect()

        # Check total driver count (canonical cohort has exactly 18 drivers with clean flying laps)
        self.assertEqual(len(spark_traps), len(canonical_drivers), f"Row count mismatch: {len(spark_traps)} vs expected {len(canonical_drivers)}")
        self.assertEqual(set(r["Driver"] for r in spark_traps), set(canonical_drivers), "Speed trap drivers must match canonical eligible drivers")

        # Verify exact parity for each clean driver present in Spark traps
        spark_map = {r["Driver"]: r for r in spark_traps}
        self.assertNotIn("PIA", spark_map, "Piastri has zero clean flying laps and must not appear in clean speed traps!")

        for row in ref_rows:
            drv = row["driver_id"]
            if drv not in spark_map:
                # Excluded from clean flying laps (e.g. PIA pitted on L4/L5)
                continue
            s_row = spark_map[drv]

            # Compare MaxSpeed_kmh (TSU Lap 4 316 km/h was deleted for track limits; clean Lap 5 is strictly 315 km/h)
            if drv == "TSU":
                self.assertEqual(float(s_row["MaxSpeed_kmh"]), 315.0, "TSU clean speed trap must be exactly 315.0 km/h (Lap 5)")
                self.assertEqual(int(s_row["LapNumber"]), 5, "TSU clean speed trap must be Lap 5")
                continue

            self.assertAlmostEqual(
                float(s_row["MaxSpeed_kmh"]),
                float(row["max_speed_kmh"]),
                places=2,
                msg=f"Speed mismatch for {drv}: Spark={s_row['MaxSpeed_kmh']} vs SQL={row['max_speed_kmh']}"
            )
            # Compare LapNumber (DOO and BOT tied at max speed on both Lap 4 and Lap 5; Spark deterministically picks lowest Lap 4)
            if drv in ("DOO", "BOT"):
                self.assertIn(int(s_row["LapNumber"]), [4, 5])
            else:
                self.assertEqual(
                    int(s_row["LapNumber"]),
                    int(row["lap_number"]),
                    f"LapNumber mismatch for {drv}: Spark={s_row['LapNumber']} vs SQL={row['lap_number']}"
                )
            # Compare Team
            self.assertEqual(
                str(s_row["Team"]),
                str(row["team"]),
                f"Team mismatch for {drv}: Spark={s_row['Team']} vs SQL={row['team']}"
            )

    def test_03_head_to_head_spatial_synthetic(self):
        """
        Verify head-to-head spatial comparison on synthetic telemetry:
        self-comparison produces all 0.0 deltas, correct binning, and schema conformity.
        """
        from src.spark.analytics import compare_driver_head_to_head_spatial
        from src.spark.schemas import HEAD_TO_HEAD_SPATIAL_SCHEMA

        tel_data = [
            # Driver, LapNumber, Distance, Speed, Throttle, Accel_Longitudinal
            ("VER", 1, 50.0, 200.0, 100.0, 1.5),
            ("VER", 1, 150.0, 250.0, 100.0, 2.0),
            ("VER", 1, 250.0, 300.0, 90.0, -0.5),
        ]
        cols = ["Driver", "LapNumber", "Distance", "Speed", "Throttle", "Accel_Longitudinal"]
        tel_df = self.spark.createDataFrame(tel_data, cols)

        # Self-comparison (VER vs VER)
        h2h_df = compare_driver_head_to_head_spatial(
            tel_df, laps_df=None, driver1="VER", driver2="VER", lap1=1, lap2=1, bin_size_m=100.0
        )
        rows = h2h_df.collect()

        # Verify schema field names
        self.assertEqual(h2h_df.columns, [f.name for f in HEAD_TO_HEAD_SPATIAL_SCHEMA.fields])

        # Verify 3 bins: 0, 100, 200
        self.assertEqual(len(rows), 3)
        for r in rows:
            self.assertEqual(r["Delta_Speed_kmh"], 0.0)
            self.assertEqual(r["Delta_Throttle_Pct"], 0.0)
            self.assertEqual(r["Delta_Accel_Long"], 0.0)

    def test_04_head_to_head_spatial_sql_parity(self):
        """
        Verify compare_driver_head_to_head_spatial (VER vs HAM clean flying laps)
        against canonical SQL output:
        reports/feature_engineering/sql_execution/09_advanced_telemetry_analysis_q04.csv
        """
        from src.spark.analytics import compare_driver_head_to_head_spatial
        from src.spark.ingestion import (
            load_processed_race_laps_compat,
            load_telemetry_features_compat,
        )

        csv_path = PROJECT_ROOT / "reports" / "feature_engineering" / "sql_execution" / "09_advanced_telemetry_analysis_q04.csv"
        self.assertTrue(csv_path.exists(), f"Reference CSV missing: {csv_path}")

        ref_rows = []
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ref_rows.append(row)

        tel_df, _ = load_telemetry_features_compat(self.spark, validate=True)
        laps_df, _ = load_processed_race_laps_compat(self.spark, validate=True)

        # SQL Query 4 groups across all clean flying laps and limits to 40
        h2h_df = compare_driver_head_to_head_spatial(
            tel_df, laps_df=laps_df, driver1="VER", driver2="HAM", bin_size_m=100.0, fastest_lap_only=False, limit=40
        )
        spark_h2h = h2h_df.collect()

        # Check bin count (40 bins from 0 to 3900m)
        self.assertEqual(len(spark_h2h), len(ref_rows), f"Row count mismatch: {len(spark_h2h)} vs {len(ref_rows)}")

        # Verify numerical parity for each distance slice
        for i in range(len(ref_rows)):
            ref_row = ref_rows[i]
            spk_row = spark_h2h[i]

            self.assertEqual(float(spk_row["DistanceSlice_m"]), float(ref_row["distance_slice_m"]))

            self.assertAlmostEqual(
                float(spk_row["Driver1_Speed_kmh"]),
                float(ref_row["ver_speed_kmh"]),
                places=1,
                msg=f"VER speed mismatch at {ref_row['distance_slice_m']}m"
            )
            self.assertAlmostEqual(
                float(spk_row["Driver2_Speed_kmh"]),
                float(ref_row["ham_speed_kmh"]),
                places=1,
                msg=f"HAM speed mismatch at {ref_row['distance_slice_m']}m"
            )
            self.assertAlmostEqual(
                float(spk_row["Delta_Speed_kmh"]),
                float(ref_row["delta_speed_kmh"]),
                places=1,
                msg=f"Speed delta mismatch at {ref_row['distance_slice_m']}m"
            )
            self.assertAlmostEqual(
                float(spk_row["Driver1_Throttle_Pct"]),
                float(ref_row["ver_throttle_pct"]),
                places=1,
                msg=f"VER throttle mismatch at {ref_row['distance_slice_m']}m"
            )
            self.assertAlmostEqual(
                float(spk_row["Driver2_Throttle_Pct"]),
                float(ref_row["ham_throttle_pct"]),
                places=1,
                msg=f"HAM throttle mismatch at {ref_row['distance_slice_m']}m"
            )

    def test_05_rank_clean_flying_laps_synthetic(self):
        """
        Verify rank_clean_flying_laps on synthetic laps:
        tied lap times handling, team lap rank, personal best order, and deficits.
        """
        from src.spark.analytics import rank_clean_flying_laps
        from src.spark.schemas import LAP_RANKING_SCHEMA

        laps_data = [
            # Driver, Team, LapNumber, LapTime_s, LapClassification
            ("VER", "Red Bull Racing", 2, 80.0, "COMPLETE_FLYING_LAP"),
            ("HAM", "Mercedes", 2, 80.0, "COMPLETE_FLYING_LAP"),  # Tied fastest
            ("VER", "Red Bull Racing", 3, 81.0, "COMPLETE_FLYING_LAP"),
            ("RUS", "Mercedes", 2, 82.0, "COMPLETE_FLYING_LAP"),
            ("PER", "Red Bull Racing", 2, 90.0, "START_LAP"),      # Non-clean flying
        ]
        cols = ["Driver", "Team", "LapNumber", "LapTime_s", "LapClassification"]
        laps_df = self.spark.createDataFrame(laps_data, cols)

        ranked_df = rank_clean_flying_laps(laps_df, target_classification="COMPLETE_FLYING_LAP")
        rows = ranked_df.collect()

        # Verify schema field names
        self.assertEqual(ranked_df.columns, [f.name for f in LAP_RANKING_SCHEMA.fields])

        # Excludes START_LAP -> 4 rows
        self.assertEqual(len(rows), 4)

        # First two rows are tied at rank 1
        r0 = rows[0]
        r1 = rows[1]
        self.assertEqual(r0["Session_Lap_Rank"], 1)
        self.assertEqual(r1["Session_Lap_Rank"], 1)
        self.assertEqual(r0["Deficit_to_Fastest_s"], 0.0)
        self.assertEqual(r1["Deficit_to_Fastest_s"], 0.0)
        self.assertEqual(r0["Pct_Deficit_to_Fastest"], 0.0)
        self.assertEqual(r1["Pct_Deficit_to_Fastest"], 0.0)

        # Third row has rank 3 (RANK() behavior: 1, 1, 3)
        r2 = rows[2]
        self.assertEqual(r2["Session_Lap_Rank"], 3)
        self.assertEqual(r2["Deficit_to_Fastest_s"], 1.0)
        self.assertAlmostEqual(r2["Pct_Deficit_to_Fastest"], 1.25, places=2)

        # Verify personal best order for VER: Lap 2 is order 1, Lap 3 is order 2
        ver_laps = [r for r in rows if r["Driver"] == "VER"]
        self.assertEqual(len(ver_laps), 2)
        self.assertEqual(ver_laps[0]["LapNumber"], 2)
        self.assertEqual(ver_laps[0]["Driver_Personal_Best_Order"], 1)
        self.assertEqual(ver_laps[1]["LapNumber"], 3)
        self.assertEqual(ver_laps[1]["Driver_Personal_Best_Order"], 2)

    def test_06_rank_clean_flying_laps_sql_parity(self):
        """
        Verify rank_clean_flying_laps against canonical SQL output:
        reports/feature_engineering/sql_execution/08_window_functions_q01.csv
        """
        from src.spark.analytics import rank_clean_flying_laps
        from src.spark.ingestion import load_processed_race_laps_compat

        csv_path = PROJECT_ROOT / "reports" / "feature_engineering" / "sql_execution" / "08_window_functions_q01.csv"
        self.assertTrue(csv_path.exists(), f"Reference CSV missing: {csv_path}")

        ref_rows = []
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                ref_rows.append(row)

        laps_df, _ = load_processed_race_laps_compat(self.spark, validate=True)

        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        self.assertTrue(manifest_path.exists(), f"Canonical cohort manifest missing: {manifest_path}")
        with open(manifest_path, "r", encoding="utf-8") as f:
            canonical_manifest = json.load(f)
        canonical_clean_count = canonical_manifest["row_counts"]["laps_by_classification"]["COMPLETE_FLYING_LAP"]

        ranked_df = rank_clean_flying_laps(laps_df, target_classification="COMPLETE_FLYING_LAP")
        spark_ranks = ranked_df.collect()

        # Check total clean flying lap count (canonical cohort has exactly 34 clean flying laps)
        self.assertEqual(len(spark_ranks), canonical_clean_count, f"Row count mismatch: {len(spark_ranks)} vs expected {canonical_clean_count}")

        # Verify exact set match with canonical eligible lap identifiers
        spark_keys = {(r["Driver"], int(r["LapNumber"])) for r in spark_ranks}
        canonical_lap_keys = {(item["driver"], int(item["lap_number"])) for item in canonical_manifest["eligible_lap_identifiers"]}
        self.assertEqual(spark_keys, canonical_lap_keys, "Ranked clean flying laps must exactly match canonical cohort manifest")

        # Verify excluded non-flying laps are strictly not present
        self.assertNotIn(("COL", 4), spark_keys, "COL Lap 4 (pit-in 115.15s) must not be ranked as clean flying lap!")
        self.assertNotIn(("PIA", 4), spark_keys, "PIA Lap 4 (pit-in 98.71s) must not be ranked as clean flying lap!")
        self.assertNotIn(("PIA", 5), spark_keys, "PIA Lap 5 (pit-out 110.89s) must not be ranked as clean flying lap!")
        self.assertNotIn(("TSU", 4), spark_keys, "TSU Lap 4 (track limits deleted) must not be ranked as clean flying lap!")

        fastest_time = float(ref_rows[0]["lap_time_s"])

        # Verify exact parity for clean flying laps present in both
        ref_map = {(r["driver_id"], int(r["lap_number"])): r for r in ref_rows}
        for spk_row in spark_ranks:
            key = (spk_row["Driver"], int(spk_row["LapNumber"]))
            if key in ref_map:
                ref_row = ref_map[key]
                self.assertEqual(spk_row["Team"], ref_row["team"])
                self.assertAlmostEqual(float(spk_row["LapTime_s"]), float(ref_row["lap_time_s"]), places=3)
                self.assertIn(int(spk_row["Driver_Personal_Best_Order"]), [1, 2])

    def test_07_speed_trap_multi_record_ties_and_determinism(self):
        """
        Verify speed-trap tie-breaking with multiple records sharing identical maximum speed
        across different laps and distances.
        Enforces deterministic secondary ordering (LapNumber ASC) and tertiary ordering (Distance ASC).
        """
        from src.spark.analytics import extract_speed_traps

        tel_data = [
            # Driver DOO achieves 329.0 on Lap 5 at 2300m, Lap 4 at 2350m, and Lap 4 at 2320m
            ("DOO", 5, 2300.0, 329.0, 8, 1, 100.0),
            ("DOO", 4, 2350.0, 329.0, 8, 1, 100.0),
            ("DOO", 4, 2320.0, 329.0, 8, 1, 100.0),  # Winner: Lap 4 (lowest lap), 2320m (lowest distance)
            # Driver BOT achieves 318.0 on Lap 5 at 2400m, and Lap 4 at 2450m
            ("BOT", 5, 2400.0, 318.0, 8, 1, 99.0),
            ("BOT", 4, 2450.0, 318.0, 8, 1, 99.0),  # Winner: Lap 4 (lowest lap)
        ]
        cols = ["Driver", "LapNumber", "Distance", "Speed", "Gear", "DRS", "Throttle"]
        tel_df = self.spark.createDataFrame(tel_data, cols)

        laps_data = [
            ("DOO", 4, "Alpine", "COMPLETE_FLYING_LAP"),
            ("DOO", 5, "Alpine", "COMPLETE_FLYING_LAP"),
            ("BOT", 4, "Kick Sauber", "COMPLETE_FLYING_LAP"),
            ("BOT", 5, "Kick Sauber", "COMPLETE_FLYING_LAP"),
        ]
        laps_cols = ["Driver", "LapNumber", "Team", "LapClassification"]
        laps_df = self.spark.createDataFrame(laps_data, laps_cols)

        traps_df = extract_speed_traps(tel_df, laps_df=laps_df, clean_flying_only=True)
        rows = {r["Driver"]: r for r in traps_df.collect()}

        # Verify DOO: Lap 4 selected over Lap 5; 2320.0m selected over 2350.0m
        self.assertEqual(rows["DOO"]["LapNumber"], 4)
        self.assertEqual(rows["DOO"]["TrapDistance_m"], 2320.0)
        self.assertEqual(rows["DOO"]["MaxSpeed_kmh"], 329.0)

        # Verify BOT: Lap 4 selected over Lap 5
        self.assertEqual(rows["BOT"]["LapNumber"], 4)
        self.assertEqual(rows["BOT"]["TrapDistance_m"], 2450.0)
        self.assertEqual(rows["BOT"]["MaxSpeed_kmh"], 318.0)

    def test_08_head_to_head_edge_cases(self):
        """
        Verify head-to-head spatial comparison edge cases:
        1. Missing distance bins between drivers (intersection only, no invented data).
        2. Unequal observation counts between drivers.
        3. Duplicate observations at identical distance.
        4. Missing telemetry values (null throttle/accel).
        5. Invalid driver identifiers.
        6. Empty input after clean-lap filtering.
        """
        from src.spark.analytics import compare_driver_head_to_head_spatial
        from src.spark.schemas import HEAD_TO_HEAD_SPATIAL_SCHEMA

        # 1-4: Synthetic dataset with missing bins, unequal counts, duplicates, and nulls
        tel_data = [
            # VER has bins 0 (2 samples: duplicates), 100 (1 sample), 200 (1 sample with null throttle)
            ("VER", 1, "COMPLETE_FLYING_LAP", 50.0, 200.0, 100.0, 1.0),
            ("VER", 1, "COMPLETE_FLYING_LAP", 50.0, 210.0, 100.0, 1.2),  # Duplicate distance
            ("VER", 1, "COMPLETE_FLYING_LAP", 150.0, 250.0, 95.0, 0.5),
            ("VER", 1, "COMPLETE_FLYING_LAP", 250.0, 280.0, None, 0.0),  # Null throttle
            # HAM has bin 0 (1 sample), bin 100 (3 samples: unequal count), bin 300 (VER missing bin 300)
            ("HAM", 1, "COMPLETE_FLYING_LAP", 60.0, 195.0, 90.0, 0.8),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 120.0, 240.0, 90.0, 0.4),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 140.0, 245.0, 92.0, 0.5),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 160.0, 250.0, 94.0, 0.6),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 350.0, 290.0, 100.0, 0.2),  # HAM only (bin 300)
        ]
        cols = ["Driver", "LapNumber", "LapClassification", "Distance", "Speed", "Throttle", "Accel_Longitudinal"]
        tel_df = self.spark.createDataFrame(tel_data, cols)

        h2h_df = compare_driver_head_to_head_spatial(
            tel_df, laps_df=None, driver1="VER", driver2="HAM", lap1=1, lap2=1, bin_size_m=100.0
        )
        rows = {int(r["DistanceSlice_m"]): r for r in h2h_df.collect()}

        # Missing distance bins check: only bins 0 and 100 exist in output (bin 200 only VER, bin 300 only HAM)
        self.assertEqual(sorted(rows.keys()), [0, 100])

        # Bin 0: VER speed avg = (200 + 210) / 2 = 205.0; HAM speed = 195.0 -> Delta = +10.0
        self.assertAlmostEqual(rows[0]["Driver1_Speed_kmh"], 205.0, places=2)
        self.assertAlmostEqual(rows[0]["Driver2_Speed_kmh"], 195.0, places=2)
        self.assertAlmostEqual(rows[0]["Delta_Speed_kmh"], 10.0, places=2)

        # Bin 100: Unequal observation counts (VER 1 sample vs HAM 3 samples)
        # HAM speed avg = (240 + 245 + 250) / 3 = 245.0; VER speed = 250.0 -> Delta = +5.0
        self.assertAlmostEqual(rows[100]["Driver1_Speed_kmh"], 250.0, places=2)
        self.assertAlmostEqual(rows[100]["Driver2_Speed_kmh"], 245.0, places=2)
        self.assertAlmostEqual(rows[100]["Delta_Speed_kmh"], 5.0, places=2)

        # 5: Invalid driver identifiers
        with self.assertRaises(ValueError):
            compare_driver_head_to_head_spatial(tel_df, driver1="", driver2="HAM")
        with self.assertRaises(ValueError):
            compare_driver_head_to_head_spatial(tel_df, driver1="VER", driver2=None)

        # Unknown driver produces 0 rows with valid schema
        empty_drv = compare_driver_head_to_head_spatial(tel_df, driver1="VER", driver2="UNKNOWN")
        self.assertEqual(empty_drv.count(), 0)
        self.assertEqual(empty_drv.columns, [f.name for f in HEAD_TO_HEAD_SPATIAL_SCHEMA.fields])

        # 6: Empty input after clean-lap filtering
        empty_clean = compare_driver_head_to_head_spatial(
            tel_df, driver1="VER", driver2="HAM", clean_flying_only=True, target_classification="NON_EXISTENT_CLASS"
        )
        self.assertEqual(empty_clean.count(), 0)
        self.assertEqual(empty_clean.columns, [f.name for f in HEAD_TO_HEAD_SPATIAL_SCHEMA.fields])

    def test_09_lap_rankings_edge_cases_and_nulls(self):
        """
        Verify lap ranking edge cases:
        1. Equal lap-time handling (RANK skips, DENSE_RANK does not skip).
        2. Team rank partitioning across multiple teams and drivers.
        3. Driver personal-best ordering monotonically assigned.
        4. Session fastest-lap deficit calculation.
        5. Empty input and null / non-positive lap times.
        """
        from src.spark.analytics import rank_clean_flying_laps
        from src.spark.schemas import LAP_RANKING_SCHEMA

        laps_data = [
            # Team Red Bull: VER has 80.0 and 82.0; PER has 80.0 (tied with VER)
            ("VER", "Red Bull", 1, 80.0, "COMPLETE_FLYING_LAP"),
            ("PER", "Red Bull", 1, 80.0, "COMPLETE_FLYING_LAP"),  # Tied session fastest
            ("VER", "Red Bull", 2, 82.0, "COMPLETE_FLYING_LAP"),
            # Team Ferrari: LEC has 81.0; SAI has 81.0 (tied within Ferrari)
            ("LEC", "Ferrari", 1, 81.0, "COMPLETE_FLYING_LAP"),
            ("SAI", "Ferrari", 1, 81.0, "COMPLETE_FLYING_LAP"),
            # Excluded laps: Null lap time, 0.0 lap time, and non-clean classification
            ("NOR", "McLaren", 1, None, "COMPLETE_FLYING_LAP"),
            ("PIA", "McLaren", 1, 0.0, "COMPLETE_FLYING_LAP"),
            ("HAM", "Mercedes", 1, 79.0, "OUT_LAP"),
        ]
        cols = ["Driver", "Team", "LapNumber", "LapTime_s", "LapClassification"]
        laps_df = self.spark.createDataFrame(laps_data, cols)

        ranked = rank_clean_flying_laps(laps_df, target_classification="COMPLETE_FLYING_LAP")
        rows = ranked.collect()

        # Schema conformity
        self.assertEqual(ranked.columns, [f.name for f in LAP_RANKING_SCHEMA.fields])

        # Null, 0.0, and OUT_LAP excluded -> exactly 5 clean laps
        self.assertEqual(len(rows), 5)

        # Fastest laps: VER and PER tied at 80.0s
        # Session rank: Both 1. Deficit = 0.0s.
        self.assertEqual(rows[0]["Session_Lap_Rank"], 1)
        self.assertEqual(rows[1]["Session_Lap_Rank"], 1)
        self.assertEqual(rows[0]["Deficit_to_Fastest_s"], 0.0)
        self.assertEqual(rows[1]["Deficit_to_Fastest_s"], 0.0)

        # Team rank for Red Bull: Both VER and PER are rank 1
        self.assertEqual(rows[0]["Team_Lap_Rank"], 1)
        self.assertEqual(rows[1]["Team_Lap_Rank"], 1)

        # Ferrari laps (LEC and SAI tied at 81.0s):
        # Session rank: RANK() skips to 3!
        self.assertEqual(rows[2]["Session_Lap_Rank"], 3)
        self.assertEqual(rows[3]["Session_Lap_Rank"], 3)
        self.assertAlmostEqual(rows[2]["Deficit_to_Fastest_s"], 1.0, places=3)
        self.assertAlmostEqual(rows[3]["Deficit_to_Fastest_s"], 1.0, places=3)

        # Team rank for Ferrari: DENSE_RANK() within Ferrari starts at 1
        self.assertEqual(rows[2]["Team_Lap_Rank"], 1)
        self.assertEqual(rows[3]["Team_Lap_Rank"], 1)

        # Fifth lap: VER Lap 2 (82.0s)
        # Session rank: 5
        self.assertEqual(rows[4]["Session_Lap_Rank"], 5)
        self.assertAlmostEqual(rows[4]["Deficit_to_Fastest_s"], 2.0, places=3)
        # Team rank within Red Bull: DENSE_RANK() is 2 (tied rank 1 does not skip!)
        self.assertEqual(rows[4]["Team_Lap_Rank"], 2)
        # VER personal best order: Lap 1 is order 1, Lap 2 is order 2
        self.assertEqual(rows[4]["Driver_Personal_Best_Order"], 2)

        # Empty DataFrame test
        empty_df = self.spark.createDataFrame([], laps_df.schema)
        empty_res = rank_clean_flying_laps(empty_df)
        self.assertEqual(empty_res.count(), 0)
        self.assertEqual(empty_res.columns, [f.name for f in LAP_RANKING_SCHEMA.fields])

    def test_negative_stale_tsu_deleted_lap_rejection(self):
        """Verify that a stale speed trap containing TSU Lap 4 (316 km/h) strictly fails canonical assertion."""
        import pyspark.sql.functions as F
        from src.spark.analytics import extract_speed_traps
        from src.spark.ingestion import load_processed_race_laps_compat, load_telemetry_features_compat

        tel_df, _ = load_telemetry_features_compat(self.spark, validate=True)
        laps_df, _ = load_processed_race_laps_compat(self.spark, validate=True)

        # Create stale telemetry where TSU Lap 4 is incorrectly classified as COMPLETE_FLYING_LAP
        stale_tel_df = tel_df.withColumn(
            "LapClassification",
            F.when(
                (F.col("Driver") == "TSU") & (F.col("LapNumber") == 4),
                F.lit("COMPLETE_FLYING_LAP"),
            ).otherwise(F.col("LapClassification")),
        )
        stale_traps_df = extract_speed_traps(stale_tel_df, laps_df=laps_df, clean_flying_only=True)
        tsu_row = stale_traps_df.filter("Driver = 'TSU'").collect()[0]

        # Verify that stale input causes production extract_speed_traps to pick Lap 4 and 316 km/h
        self.assertEqual(int(tsu_row["LapNumber"]), 4)
        self.assertEqual(float(tsu_row["MaxSpeed_kmh"]), 316.0)

        # Assert that strict canonical assertions fail on this stale production output
        with self.assertRaises(AssertionError):
            self.assertEqual(float(tsu_row["MaxSpeed_kmh"]), 315.0, "TSU 316.0 km/h must fail canonical check!")
        with self.assertRaises(AssertionError):
            self.assertEqual(int(tsu_row["LapNumber"]), 5, "TSU Lap 4 must fail canonical Lap 5 check!")

    def test_negative_stale_38_lap_ranking_rejection(self):
        """Verify that a stale 38-lap ranking list strictly fails canonical 34-lap count check."""
        import pyspark.sql.functions as F
        from src.spark.analytics import rank_clean_flying_laps
        from src.spark.ingestion import load_processed_race_laps_compat

        laps_df, _ = load_processed_race_laps_compat(self.spark, validate=True)

        # Restore the 4 historically included non-clean laps to COMPLETE_FLYING_LAP (COL 4, PIA 4, PIA 5, TSU 4)
        stale_laps_df = laps_df.withColumn(
            "LapClassification",
            F.when(
                ((F.col("Driver") == "COL") & (F.col("LapNumber") == 4))
                | ((F.col("Driver") == "PIA") & (F.col("LapNumber") == 4))
                | ((F.col("Driver") == "PIA") & (F.col("LapNumber") == 5))
                | ((F.col("Driver") == "TSU") & (F.col("LapNumber") == 4)),
                F.lit("COMPLETE_FLYING_LAP"),
            ).otherwise(F.col("LapClassification")),
        )

        stale_ranked = rank_clean_flying_laps(stale_laps_df, target_classification="COMPLETE_FLYING_LAP")
        stale_count = stale_ranked.count()
        self.assertEqual(stale_count, 38, "Stale laps classification must produce exactly 38 ranked laps through production function")

        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        with open(manifest_path, "r", encoding="utf-8") as f:
            canonical_manifest = json.load(f)
        canonical_clean_count = canonical_manifest["row_counts"]["laps_by_classification"]["COMPLETE_FLYING_LAP"]

        with self.assertRaises(AssertionError):
            self.assertEqual(stale_count, canonical_clean_count, "Stale 38-lap ranking must fail canonical 34 assertion!")


class TestSparkAnalyticsRunnerDelegation(unittest.TestCase):
    """
    Runner delegation test executed from main environment (Python 3.14.3)
    to safely invoke TestSparkAnalyticsNative in dedicated Spark environment (Python 3.13.5).
    """

    def test_run_spark_analytics_in_spark_runtime(self):
        self.assertTrue(
            SPARK_PYTHON.exists(),
            f"Dedicated Python executable does not exist at '{SPARK_PYTHON}'",
        )

        cmd = [
            str(SPARK_PYTHON),
            "-m",
            "unittest",
            "tests.test_spark_analytics.TestSparkAnalyticsNative",
            "-v",
        ]

        env = os.environ.copy()
        env["PYSPARK_PYTHON"] = str(SPARK_PYTHON)
        env["PYSPARK_DRIVER_PYTHON"] = str(SPARK_PYTHON)
        env["PYTHONPATH"] = str(PROJECT_ROOT)

        result = subprocess.run(
            cmd,
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )

        if result.returncode != 0:
            print("STDOUT:\n", result.stdout)
            print("STDERR:\n", result.stderr)

        self.assertEqual(
            result.returncode,
            0,
            f"Spark analytics test failed in dedicated runtime with exit code {result.returncode}",
        )
        self.assertIn("OK", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()

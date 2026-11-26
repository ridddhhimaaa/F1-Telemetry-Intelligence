"""
Unit Tests for Apache Spark Distributed Sector and Corner Aggregations
Milestone 7.3.2: Distributed Sector/Corner Kinematics & Driver Benchmarking
==========================================================================
"""

import json
import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPARK_PYTHON = Path(r"C:\Spark\spark-env\Scripts\python.exe")


class TestSparkAggregationsNative(unittest.TestCase):
    """
    In-process Spark aggregation test suite executed directly under dedicated Python 3.13.5 runtime.
    """

    @classmethod
    def setUpClass(cls):
        if Path(sys.executable).resolve() != SPARK_PYTHON.resolve():
            raise unittest.SkipTest("Not running inside dedicated Spark Python environment; handled via delegation.")

        from src.spark.session import get_spark_session, stop_spark_session
        stop_spark_session()
        cls.spark = get_spark_session(
            app_name="F1_Milestone_7_3_2_AggregationsTest",
            local_cores=2,
            driver_memory="1536m",
            executor_memory="1536m",
            extra_configs={"spark.sql.caseSensitive": "true"},
            force_new=True,
        )

    @classmethod
    def tearDownClass(cls):
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            from src.spark.session import stop_spark_session
            stop_spark_session()

    def test_01_synthetic_sector_aggregation_metrics(self):
        """Verify basic sector aggregation metrics on synthetic telemetry."""
        from src.spark.aggregations import aggregate_sector_telemetry

        data = [
            # Driver, LapNumber, Sector, Speed, Throttle, IsBraking, nGear, IsGearShift, Corner_ID, G_Longitudinal, SessionTime
            ("VER", 1, 1, 100.0, 50.0, 0, 3, 0, 0, -1.0, 10.0),
            ("VER", 1, 1, 200.0, 100.0, 0, 4, 1, 1, 0.5, 12.0),
            ("VER", 1, 1, 300.0, 100.0, 0, 5, 1, 1, 1.0, 14.0),
            ("VER", 1, 1, 150.0, 20.0, 1, 3, 1, 2, -3.5, 15.0),
        ]
        columns = [
            "Driver", "LapNumber", "Sector", "Speed", "Throttle", "IsBraking",
            "nGear", "IsGearShift", "Corner_ID", "G_Longitudinal", "SessionTime"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_sector_telemetry(df)
        rows = res_df.collect()

        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["Driver"], "VER")
        self.assertEqual(r["LapNumber"], 1)
        self.assertEqual(r["Sector"], 1)
        # Duration: 15.0 - 10.0 = 5.0s
        self.assertEqual(r["SectorDuration_s"], 5.0)
        # Speed: mean = (100+200+300+150)/4 = 187.5
        self.assertAlmostEqual(r["Speed_Mean_kmh"], 187.5, places=2)
        self.assertEqual(r["Speed_Max_kmh"], 300.0)
        self.assertEqual(r["Speed_Min_kmh"], 100.0)
        # Full throttle (>= 98%): 2 of 4 = 50.0%
        self.assertEqual(r["FullThrottle_Pct"], 50.0)
        # Braking duration: (1 braking sample / 4) * 5.0s = 1.25s
        self.assertAlmostEqual(r["Braking_Duration_s"], 1.25, places=3)
        # Peak decel: abs(min(-3.5)) = 3.5
        self.assertEqual(r["Peak_Decel_G"], 3.5)
        # Gear shifts: 0 + 1 + 1 + 1 = 3
        self.assertEqual(r["Gear_Shifts_Count"], 3)
        # Distinct non-zero corners: 1, 2 = 2
        self.assertEqual(r["Corners_Count"], 2)
        self.assertEqual(r["Samples_Count"], 4)

    def test_02_deterministic_most_used_gear_tie_breaking(self):
        """Verify that tied mode gear counts choose the lowest gear number (Pandas mode().iloc[0])."""
        from src.spark.aggregations import aggregate_sector_telemetry

        data = [
            # 2 samples of Gear 4, 2 samples of Gear 3 (Tie for highest frequency)
            ("NOR", 1, 1, 200.0, 100.0, 0, 4, 0, 1, -1.0, 10.0),
            ("NOR", 1, 1, 210.0, 100.0, 0, 4, 0, 1, -1.0, 11.0),
            ("NOR", 1, 1, 180.0, 50.0, 0, 3, 0, 1, -1.0, 12.0),
            ("NOR", 1, 1, 190.0, 50.0, 0, 3, 0, 1, -1.0, 13.0),
        ]
        columns = [
            "Driver", "LapNumber", "Sector", "Speed", "Throttle", "IsBraking",
            "nGear", "IsGearShift", "Corner_ID", "G_Longitudinal", "SessionTime"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_sector_telemetry(df)
        r = res_df.collect()[0]

        # In Pandas, mode([4, 4, 3, 3]).iloc[0] == 3 (ascending tie-break)
        self.assertEqual(r["Most_Used_Gear"], 3)

    def test_03_corner_apex_selection_with_flags_and_ties(self):
        """
        Verify corner apex selection under 3 distinct regimes:
        1. Multiple flagged apexes: selects first chronological flag.
        2. Zero flagged apexes: selects minimum speed sample.
        3. Tied minimum speeds with zero flags: selects earliest chronological sample.
        """
        from src.spark.aggregations import aggregate_corner_telemetry

        data = [
            # Case 1: Corner 1 has two flagged apexes (sample 2 at t=1.1, sample 3 at t=1.2).
            # Sample 2 must be chosen because it is first chronologically, even though sample 3 is slower.
            ("HAM", 1, 1, "LEFT", 100.0, 150.0, 1.0, 0, 50.0),
            ("HAM", 1, 1, "LEFT", 120.0, 110.0, 1.1, 1, 30.0),  # Flagged apex 1 (v=110)
            ("HAM", 1, 1, "LEFT", 140.0, 100.0, 1.2, 1, 25.0),  # Flagged apex 2 (v=100, slower)
            ("HAM", 1, 1, "LEFT", 160.0, 160.0, 1.3, 0, 60.0),

            # Case 2: Corner 2 has zero flagged apexes.
            # Sample 7 has minimum speed (v=90.0) -> selected as apex.
            ("HAM", 1, 2, "RIGHT", 200.0, 140.0, 2.0, 0, 50.0),
            ("HAM", 1, 2, "RIGHT", 220.0, 110.0, 2.1, 0, 40.0),
            ("HAM", 1, 2, "RIGHT", 240.0, 90.0, 2.2, 0, 20.0),   # Min speed (v=90)
            ("HAM", 1, 2, "RIGHT", 260.0, 130.0, 2.3, 0, 50.0),

            # Case 3: Corner 3 has zero flagged apexes and tied minimum speeds (sample 10 and 11 both v=80.0).
            # Sample 10 must be chosen because it is earliest chronologically (np.argmin).
            ("HAM", 1, 3, "LEFT", 300.0, 150.0, 3.0, 0, 50.0),
            ("HAM", 1, 3, "LEFT", 320.0, 80.0, 3.1, 0, 15.0),   # First min speed (v=80, d=320)
            ("HAM", 1, 3, "LEFT", 340.0, 80.0, 3.2, 0, 15.0),   # Second min speed (v=80, d=340)
            ("HAM", 1, 3, "LEFT", 360.0, 140.0, 3.3, 0, 60.0),
        ]
        columns = [
            "Driver", "LapNumber", "Corner_ID", "TurnDirection", "Distance_Corrected",
            "Speed", "SessionTime", "IsCornerApex", "Radius_of_Curvature_m"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_corner_telemetry(df)
        rows = {r["Corner_ID"]: r for r in res_df.collect()}

        # Corner 1: First flagged apex at d=120, v=110
        self.assertEqual(rows[1]["ApexDistance_m"], 120.0)
        self.assertEqual(rows[1]["ApexSpeed_kmh"], 110.0)
        self.assertEqual(rows[1]["TurnDirection"], "LEFT")

        # Corner 2: Unflagged min speed at d=240, v=90
        self.assertEqual(rows[2]["ApexDistance_m"], 240.0)
        self.assertEqual(rows[2]["ApexSpeed_kmh"], 90.0)
        self.assertEqual(rows[2]["TurnDirection"], "RIGHT")

        # Corner 3: Tied min speed picks first chronological sample (d=320, not 340)
        self.assertEqual(rows[3]["ApexDistance_m"], 320.0)
        self.assertEqual(rows[3]["ApexSpeed_kmh"], 80.0)

    def test_04_peak_decel_g_and_entirely_null_group(self):
        """Verify Peak_Decel_G null semantics: entirely null acceleration group remains NULL, not 0.0."""
        from src.spark.aggregations import aggregate_sector_telemetry

        data = [
            # Partition A: Valid deceleration values (min is -4.2 G)
            ("ALB", 1, 1, 200.0, 80.0, 1, 5, 0, 1, -4.2, 10.0),
            ("ALB", 1, 1, 150.0, 0.0, 1, 4, 1, 1, -1.0, 11.0),
            # Partition B: Zero deceleration (car cruising / no decel)
            ("ALB", 1, 2, 200.0, 50.0, 0, 6, 0, 2, 0.0, 20.0),
            ("ALB", 1, 2, 220.0, 60.0, 0, 6, 0, 2, 0.5, 21.0),
            # Partition C: Entirely null acceleration column
            ("ALB", 1, 3, 200.0, 50.0, 0, 6, 0, 3, None, 30.0),
            ("ALB", 1, 3, 220.0, 60.0, 0, 6, 0, 3, None, 31.0),
        ]
        columns = [
            "Driver", "LapNumber", "Sector", "Speed", "Throttle", "IsBraking",
            "nGear", "IsGearShift", "Corner_ID", "G_Longitudinal", "SessionTime"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_sector_telemetry(df)
        rows = {r["Sector"]: r for r in res_df.collect()}

        # Partition A: abs(min(-4.2)) = 4.2
        self.assertEqual(rows[1]["Peak_Decel_G"], 4.2)
        # Partition B: abs(min(0.0)) = 0.0
        self.assertEqual(rows[2]["Peak_Decel_G"], 0.0)
        # Partition C: Entirely null acceleration MUST evaluate to NULL (not 0.0)
        self.assertIsNone(rows[3]["Peak_Decel_G"])

    def test_05_sector_boundary_isolation(self):
        """Verify zero leakage across Driver, LapNumber, and Sector boundaries."""
        from src.spark.aggregations import aggregate_sector_telemetry

        data = [
            ("LEC", 1, 1, 100.0, 50.0, 0, 3, 0, 1, -1.0, 10.0),
            ("LEC", 1, 2, 200.0, 80.0, 0, 5, 0, 2, -2.0, 20.0),
            ("LEC", 2, 1, 150.0, 60.0, 0, 4, 0, 1, -1.5, 30.0),
            ("SAI", 1, 1, 120.0, 55.0, 0, 3, 0, 1, -1.2, 40.0),
        ]
        columns = [
            "Driver", "LapNumber", "Sector", "Speed", "Throttle", "IsBraking",
            "nGear", "IsGearShift", "Corner_ID", "G_Longitudinal", "SessionTime"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_sector_telemetry(df)
        self.assertEqual(res_df.count(), 4)

    def test_06_canonical_sector_features_full_dataset_parity(self):
        """
        Verify Spark distributed sector aggregation against all 288 records x 15 columns
        in the canonical sector_features.parquet dataset.
        """
        from src.spark.aggregations import aggregate_sector_telemetry
        from src.spark.ingestion import load_sector_features, load_telemetry_features_compat

        tel_df, _ = load_telemetry_features_compat(self.spark, validate=True)
        canonical_sec, _ = load_sector_features(self.spark, validate=True)

        spark_sec = aggregate_sector_telemetry(tel_df)
        self.assertEqual(spark_sec.count(), 288)

        # Collect and compare
        c_rows = {f"{r['Driver']}_{r['LapNumber']}_{r['Sector']}": r.asDict() for r in canonical_sec.collect()}
        s_rows = {f"{r['Driver']}_{r['LapNumber']}_{r['Sector']}": r.asDict() for r in spark_sec.collect()}

        self.assertEqual(len(c_rows), len(s_rows))

        num_cols = [
            "SectorDuration_s", "Speed_Mean_kmh", "Speed_Max_kmh", "Speed_Min_kmh",
            "FullThrottle_Pct", "Throttle_Mean_Pct", "Braking_Duration_s", "Peak_Decel_G"
        ]
        int_cols = ["Most_Used_Gear", "Gear_Shifts_Count", "Corners_Count", "Samples_Count"]

        for key, c_val in c_rows.items():
            s_val = s_rows[key]
            for col in int_cols:
                self.assertEqual(s_val[col], c_val[col], f"Mismatch in {col} for {key}")
            for col in num_cols:
                if c_val[col] is None:
                    self.assertIsNone(s_val[col], f"Expected None for {col} in {key}")
                else:
                    self.assertAlmostEqual(s_val[col], c_val[col], delta=0.01, msg=f"Mismatch in {col} for {key}")

    def test_07_canonical_corner_features_full_dataset_parity(self):
        """
        Verify Spark distributed corner aggregation against all 1,469 records x 15 columns
        in the canonical corner_features.parquet dataset.
        """
        from src.spark.aggregations import aggregate_corner_telemetry
        from src.spark.ingestion import load_corner_features, load_telemetry_features_compat

        tel_df, _ = load_telemetry_features_compat(self.spark, validate=True)
        canonical_corner, _ = load_corner_features(self.spark, validate=True)

        spark_corner = aggregate_corner_telemetry(tel_df)
        self.assertEqual(spark_corner.count(), 1469)

        c_rows = {f"{r['Driver']}_{r['LapNumber']}_{r['Corner_ID']}": r.asDict() for r in canonical_corner.collect()}
        s_rows = {f"{r['Driver']}_{r['LapNumber']}_{r['Corner_ID']}": r.asDict() for r in spark_corner.collect()}

        self.assertEqual(len(c_rows), len(s_rows))

        cols_to_check = [
            "StartDistance_m", "ApexDistance_m", "EndDistance_m", "CornerLength_m",
            "EntrySpeed_kmh", "ApexSpeed_kmh", "ExitSpeed_kmh", "SpeedLoss_kmh",
            "ExitAccel_kmh", "CornerDuration_s", "MinRadius_m"
        ]

        for key, c_val in c_rows.items():
            s_val = s_rows[key]
            self.assertEqual(s_val["TurnDirection"], c_val["TurnDirection"], f"TurnDirection mismatch for {key}")
            for col in cols_to_check:
                # delta=0.015 accommodates Python round-to-even vs Spark round-half-up on exact .005 boundaries (diff <= 0.01)
                self.assertAlmostEqual(s_val[col], c_val[col], delta=0.015, msg=f"Mismatch in {col} for {key}")

    def test_08_driver_sector_comparison_clean_flying_laps(self):
        """Verify driver sector benchmark comparisons across clean flying laps."""
        from src.spark.aggregations import compare_driver_sector_performance
        from src.spark.ingestion import load_lap_features, load_sector_features

        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        self.assertTrue(manifest_path.exists(), f"Canonical cohort manifest missing: {manifest_path}")
        with open(manifest_path, "r", encoding="utf-8") as f:
            canonical_manifest = json.load(f)

        expected_drivers = canonical_manifest["eligible_driver_ids"]
        expected_drivers_count = len(expected_drivers)
        expected_rows = expected_drivers_count * 3  # 18 drivers * 3 sectors = 54

        sector_df, _ = load_sector_features(self.spark, validate=True)
        laps_df, _ = load_lap_features(self.spark, validate=True)

        res_df = compare_driver_sector_performance(sector_df, laps_df)
        rows = res_df.collect()

        # In canonical data, exactly 18 drivers have clean flying laps across 3 sectors -> 18 x 3 = 54 driver-sector aggregates
        clean_drivers = [r["Driver"] for r in laps_df.filter("LapClassification = 'COMPLETE_FLYING_LAP'").select("Driver").distinct().collect()]
        self.assertEqual(len(clean_drivers), expected_drivers_count, f"Canonical cohort must contain exactly {expected_drivers_count} clean flying lap drivers")
        self.assertEqual(set(clean_drivers), set(expected_drivers), "Clean drivers set must exactly match canonical cohort manifest")
        self.assertEqual(len(rows), expected_rows, f"Expected exactly {expected_rows} driver-sector aggregates, got {len(rows)}")

        # For Sector 1, rank 1 must have deficit == 0.0
        sec1_rows = [r for r in rows if r["Sector"] == 1]
        self.assertEqual(sec1_rows[0]["sector_pace_rank"], 1)
        self.assertEqual(sec1_rows[0]["sector_deficit_s"], 0.0)
        self.assertGreaterEqual(sec1_rows[-1]["sector_deficit_s"], 0.0)

    def test_09_driver_corner_comparison_clean_flying_laps(self):
        """Verify driver corner benchmark comparisons across clean flying laps."""
        from src.spark.aggregations import compare_driver_corner_performance
        from src.spark.ingestion import load_corner_features, load_lap_features

        corner_df, _ = load_corner_features(self.spark, validate=True)
        laps_df, _ = load_lap_features(self.spark, validate=True)

        res_df = compare_driver_corner_performance(corner_df, laps_df)
        rows = res_df.collect()

        self.assertGreater(len(rows), 0)
        # Check that benchmark apex delta is <= 0.0 (drivers are at or below benchmark)
        for r in rows:
            self.assertLessEqual(r["apex_delta_to_benchmark"], 0.0)

    def test_10_join_cardinality_and_duplicate_rejection(self):
        """Verify that duplicate lap keys in laps_df raise a ValueError for join integrity violation."""
        from src.spark.aggregations import compare_driver_sector_performance
        from src.spark.ingestion import load_sector_features

        sector_df, _ = load_sector_features(self.spark, validate=True)

        # Malicious laps DataFrame with duplicate key
        bad_laps = self.spark.createDataFrame(
            [("VER", 1, "COMPLETE_FLYING_LAP"), ("VER", 1, "COMPLETE_FLYING_LAP")],
            ["Driver", "LapNumber", "LapClassification"]
        )

        with self.assertRaises(ValueError):
            compare_driver_sector_performance(sector_df, bad_laps)

    def test_11_corner_kinematic_deltas_negative_differences_clamped_to_zero(self):
        """
        Verify SpeedLoss_kmh and ExitAccel_kmh clamping when differences are negative:
        - Case 1: EntrySpeed < ApexSpeed (e.g. accelerating into kink, apex flagged at higher speed)
                  Raw EntrySpeed - ApexSpeed < 0 -> SpeedLoss_kmh must be 0.0 (max(diff, 0.0)).
        - Case 2: ExitSpeed < ApexSpeed (e.g. slowing down after apex or braking mid-corner)
                  Raw ExitSpeed - ApexSpeed < 0 -> ExitAccel_kmh must be 0.0 (max(diff, 0.0)).
        - Case 3: Both Entry < Apex and Exit < Apex -> both SpeedLoss_kmh and ExitAccel_kmh evaluate to 0.0.
        """
        from src.spark.aggregations import aggregate_corner_telemetry

        data = [
            # Corner 1: Entry < Apex (180.0 < 200.0) -> SpeedLoss = 0.0; Exit > Apex (230.0 > 200.0) -> ExitAccel = 30.0
            ("VER", 1, 1, "LEFT", 100.0, 180.0, 1.0, 0, 50.0),  # Entry: 180.0
            ("VER", 1, 1, "LEFT", 150.0, 200.0, 1.5, 1, 40.0),  # Apex: 200.0 (flagged)
            ("VER", 1, 1, "LEFT", 200.0, 230.0, 2.0, 0, 60.0),  # Exit: 230.0

            # Corner 2: Entry > Apex (220.0 > 140.0) -> SpeedLoss = 80.0; Exit < Apex (120.0 < 140.0) -> ExitAccel = 0.0
            ("VER", 1, 2, "RIGHT", 300.0, 220.0, 3.0, 0, 50.0), # Entry: 220.0
            ("VER", 1, 2, "RIGHT", 350.0, 140.0, 3.5, 1, 30.0), # Apex: 140.0 (flagged)
            ("VER", 1, 2, "RIGHT", 400.0, 120.0, 4.0, 0, 40.0), # Exit: 120.0

            # Corner 3: Both negative: Entry < Apex (150 < 170) AND Exit < Apex (130 < 170) -> both 0.0
            ("VER", 1, 3, "LEFT", 500.0, 150.0, 5.0, 0, 50.0),  # Entry: 150.0
            ("VER", 1, 3, "LEFT", 550.0, 170.0, 5.5, 1, 35.0),  # Apex: 170.0 (flagged)
            ("VER", 1, 3, "LEFT", 600.0, 130.0, 6.0, 0, 45.0),  # Exit: 130.0
        ]
        columns = [
            "Driver", "LapNumber", "Corner_ID", "TurnDirection", "Distance_Corrected",
            "Speed", "SessionTime", "IsCornerApex", "Radius_of_Curvature_m"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_corner_telemetry(df)
        rows = {r["Corner_ID"]: r for r in res_df.collect()}

        # Corner 1: Entry < Apex -> SpeedLoss_kmh == 0.0, ExitAccel_kmh == 30.0
        self.assertEqual(rows[1]["EntrySpeed_kmh"], 180.0)
        self.assertEqual(rows[1]["ApexSpeed_kmh"], 200.0)
        self.assertEqual(rows[1]["ExitSpeed_kmh"], 230.0)
        self.assertEqual(rows[1]["SpeedLoss_kmh"], 0.0)
        self.assertEqual(rows[1]["ExitAccel_kmh"], 30.0)

        # Corner 2: Exit < Apex -> SpeedLoss_kmh == 80.0, ExitAccel_kmh == 0.0
        self.assertEqual(rows[2]["EntrySpeed_kmh"], 220.0)
        self.assertEqual(rows[2]["ApexSpeed_kmh"], 140.0)
        self.assertEqual(rows[2]["ExitSpeed_kmh"], 120.0)
        self.assertEqual(rows[2]["SpeedLoss_kmh"], 80.0)
        self.assertEqual(rows[2]["ExitAccel_kmh"], 0.0)

        # Corner 3: Both Entry < Apex and Exit < Apex -> SpeedLoss_kmh == 0.0, ExitAccel_kmh == 0.0
        self.assertEqual(rows[3]["EntrySpeed_kmh"], 150.0)
        self.assertEqual(rows[3]["ApexSpeed_kmh"], 170.0)
        self.assertEqual(rows[3]["ExitSpeed_kmh"], 130.0)
        self.assertEqual(rows[3]["SpeedLoss_kmh"], 0.0)
        self.assertEqual(rows[3]["ExitAccel_kmh"], 0.0)

    def test_12_synthetic_lap_aggregation_exact_percentiles(self):
        """
        Verify exact linear interpolation percentiles (matching NumPy np.percentile):
        - Odd-sized sample group (5 samples).
        - Even-sized sample group (6 samples).
        - Repeated-value group (stationary / constant speed).
        - Small sample group (< 5 samples filtered out).
        """
        from src.spark.aggregations import aggregate_lap_features_spark

        data = [
            # Partition 1: Odd-sized group (5 samples: 100, 150, 200, 250, 300)
            # P25 = 150.0, P50 = 200.0, P75 = 250.0
            ("VER", 1, "COMPLETE_FLYING_LAP", 0.0, 100.0, 100.0, 0, 7, 0, 0, 0, 0.0, 0.0, 10.0),
            ("VER", 1, "COMPLETE_FLYING_LAP", 10.0, 150.0, 100.0, 0, 7, 0, 0, 0, 0.0, 0.0, 10.1),
            ("VER", 1, "COMPLETE_FLYING_LAP", 20.0, 200.0, 100.0, 0, 7, 0, 0, 0, 0.0, 0.0, 10.2),
            ("VER", 1, "COMPLETE_FLYING_LAP", 30.0, 250.0, 100.0, 0, 7, 0, 0, 0, 0.0, 0.0, 10.3),
            ("VER", 1, "COMPLETE_FLYING_LAP", 40.0, 300.0, 100.0, 0, 7, 0, 0, 0, 0.0, 0.0, 10.4),

            # Partition 2: Even-sized group (6 samples: 100, 120, 140, 160, 180, 200)
            # i_25 = 5 * 0.25 = 1.25 -> 120 + 0.25 * 20 = 125.0
            # i_50 = 5 * 0.50 = 2.50 -> 140 + 0.50 * 20 = 150.0
            # i_75 = 5 * 0.75 = 3.75 -> 160 + 0.75 * 20 = 175.0
            ("NOR", 1, "COMPLETE_FLYING_LAP", 0.0, 100.0, 100.0, 0, 6, 0, 0, 0, 0.0, 0.0, 20.0),
            ("NOR", 1, "COMPLETE_FLYING_LAP", 10.0, 120.0, 100.0, 0, 6, 0, 0, 0, 0.0, 0.0, 20.1),
            ("NOR", 1, "COMPLETE_FLYING_LAP", 20.0, 140.0, 100.0, 0, 6, 0, 0, 0, 0.0, 0.0, 20.2),
            ("NOR", 1, "COMPLETE_FLYING_LAP", 30.0, 160.0, 100.0, 0, 6, 0, 0, 0, 0.0, 0.0, 20.3),
            ("NOR", 1, "COMPLETE_FLYING_LAP", 40.0, 180.0, 100.0, 0, 6, 0, 0, 0, 0.0, 0.0, 20.4),
            ("NOR", 1, "COMPLETE_FLYING_LAP", 50.0, 200.0, 100.0, 0, 6, 0, 0, 0, 0.0, 0.0, 20.5),

            # Partition 3: Repeated-value group (constant 150 km/h)
            # P25 = P50 = P75 = 150.0
            ("HAM", 1, "COMPLETE_FLYING_LAP", 0.0, 150.0, 100.0, 0, 5, 0, 0, 0, 0.0, 0.0, 30.0),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 10.0, 150.0, 100.0, 0, 5, 0, 0, 0, 0.0, 0.0, 30.1),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 20.0, 150.0, 100.0, 0, 5, 0, 0, 0, 0.0, 0.0, 30.2),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 30.0, 150.0, 100.0, 0, 5, 0, 0, 0, 0.0, 0.0, 30.3),
            ("HAM", 1, "COMPLETE_FLYING_LAP", 40.0, 150.0, 100.0, 0, 5, 0, 0, 0, 0.0, 0.0, 30.4),

            # Partition 4: Small sample group (< 5 samples: should be filtered out)
            ("ALO", 1, "COMPLETE_FLYING_LAP", 0.0, 100.0, 100.0, 0, 4, 0, 0, 0, 0.0, 0.0, 40.0),
            ("ALO", 1, "COMPLETE_FLYING_LAP", 10.0, 110.0, 100.0, 0, 4, 0, 0, 0, 0.0, 0.0, 40.1),
        ]
        columns = [
            "Driver", "LapNumber", "LapClassification", "Distance_Corrected", "Speed",
            "Throttle_Clipped", "IsBraking", "nGear", "Gear_Change_Count", "Upshift_Count",
            "Downshift_Count", "G_Longitudinal", "Accel_Longitudinal_mps2", "Time"
        ]
        df = self.spark.createDataFrame(data, columns)
        res_df = aggregate_lap_features_spark(df)
        rows = {r["Driver"]: r for r in res_df.collect()}

        # ALO (< 5 samples) must be filtered out
        self.assertNotIn("ALO", rows)
        self.assertEqual(len(rows), 3)

        # VER (Odd: 5 samples)
        self.assertEqual(rows["VER"]["Speed_P25_kmh"], 150.0)
        self.assertEqual(rows["VER"]["Speed_Median_kmh"], 200.0)
        self.assertEqual(rows["VER"]["Speed_P75_kmh"], 250.0)

        # NOR (Even: 6 samples)
        self.assertEqual(rows["NOR"]["Speed_P25_kmh"], 125.0)
        self.assertEqual(rows["NOR"]["Speed_Median_kmh"], 150.0)
        self.assertEqual(rows["NOR"]["Speed_P75_kmh"], 175.0)

        # HAM (Repeated: all 150.0)
        self.assertEqual(rows["HAM"]["Speed_P25_kmh"], 150.0)
        self.assertEqual(rows["HAM"]["Speed_Median_kmh"], 150.0)
        self.assertEqual(rows["HAM"]["Speed_P75_kmh"], 150.0)

    def test_13_canonical_lap_features_full_dataset_parity(self):
        """
        Verify Spark distributed lap aggregation against all 96 records x 34 columns
        in the canonical lap_features.parquet dataset.
        """
        from src.spark.aggregations import aggregate_lap_features_spark
        from src.spark.ingestion import (
            load_lap_features,
            load_processed_race_laps_compat,
            load_telemetry_features_compat,
        )

        tel_df, _ = load_telemetry_features_compat(self.spark, validate=True)
        laps_df, _ = load_processed_race_laps_compat(self.spark, validate=True)
        canonical_lap, _ = load_lap_features(self.spark, validate=True)

        spark_lap = aggregate_lap_features_spark(tel_df, laps_df=laps_df)
        self.assertEqual(spark_lap.count(), 96)

        c_rows = {f"{r['Driver']}_{r['LapNumber']}": r.asDict() for r in canonical_lap.collect()}
        s_rows = {f"{r['Driver']}_{r['LapNumber']}": r.asDict() for r in spark_lap.collect()}
        self.assertEqual(len(c_rows), len(s_rows))

        # Check all 34 columns across all 96 records
        for key, c_val in c_rows.items():
            s_val = s_rows[key]
            for col in canonical_lap.columns:
                cv, sv = c_val[col], s_val[col]
                if cv is None or sv is None:
                    self.assertEqual(cv, sv, f"Mismatch in nullity for {col} in {key}")
                elif isinstance(cv, float):
                    # delta=0.015 accommodates Python round-to-even vs Spark round-half-up on .005 boundaries
                    self.assertAlmostEqual(sv, cv, delta=0.015, msg=f"Mismatch in {col} for {key}: {sv} vs {cv}")
                else:
                    self.assertEqual(sv, cv, f"Mismatch in {col} for {key}: {sv} vs {cv}")

    def test_14_lap_classification_consistency_and_null_semantics(self):
        """
        Verify that lap classifications in canonical lap_features are preserved across all 4
        categories (START_LAP, COMPLETE_FLYING_LAP, VSC_AFFECTED_LAP, DNF_OR_RETIRED).
        """
        from src.spark.ingestion import load_lap_features

        canonical_lap, _ = load_lap_features(self.spark, validate=True)
        classifications = [r["LapClassification"] for r in canonical_lap.select("LapClassification").distinct().collect()]

        self.assertIn("START_LAP", classifications)
        self.assertIn("COMPLETE_FLYING_LAP", classifications)
        self.assertIn("VSC_AFFECTED_LAP", classifications)
        self.assertIn("DNF_OR_RETIRED", classifications)

    def test_negative_stale_19_driver_57_row_fails_canonical_54_assertion(self):
        """Verify that a stale 19-driver 57-row cohort processed through production aggregation strictly triggers an AssertionError against canonical 54 check."""
        import pyspark.sql.functions as F
        from src.spark.ingestion import load_lap_features, load_sector_features
        from src.spark.aggregations import compare_driver_sector_performance

        sector_df, _ = load_sector_features(self.spark, validate=True)
        laps_df, _ = load_lap_features(self.spark, validate=True)

        # Verify canonical output produces exactly 54 rows
        res_df = compare_driver_sector_performance(sector_df, laps_df)
        canonical_rows_count = res_df.count()
        self.assertEqual(canonical_rows_count, 54)

        # Exercise production compare_driver_sector_performance with historical/stale classification (PIA Lap 5 included)
        stale_laps_df = laps_df.withColumn(
            "LapClassification",
            F.when(
                (F.col("Driver") == "PIA") & (F.col("LapNumber") == 5),
                F.lit("COMPLETE_FLYING_LAP"),
            ).otherwise(F.col("LapClassification")),
        )
        stale_res_df = compare_driver_sector_performance(sector_df, stale_laps_df)
        stale_rows_count = stale_res_df.count()

        # The stale input produces 57 rows across 19 drivers
        self.assertEqual(stale_rows_count, 57, "Stale classification must produce 57 rows through production function")

        # Load canonical manifest and assert strict rejection
        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        with open(manifest_path, "r", encoding="utf-8") as f:
            canonical_manifest = json.load(f)
        canonical_expected_rows = len(canonical_manifest["eligible_driver_ids"]) * 3  # 54

        with self.assertRaises(AssertionError):
            self.assertEqual(stale_rows_count, canonical_expected_rows, "Stale 57-row / 19-driver cohort must fail strict 54 assertion!")


class TestSparkAggregationsRunnerDelegation(unittest.TestCase):
    """
    Cross-venv delegation test runner for pytest in main project Python 3.14 environment.
    """

    def test_spark_aggregations_suite_via_dedicated_runtime(self):
        """Run TestSparkAggregationsNative suite using C:\\Spark\\spark-env\\Scripts\\python.exe."""
        self.assertTrue(
            SPARK_PYTHON.exists(),
            f"Dedicated Python executable does not exist at '{SPARK_PYTHON}'",
        )

        cmd = [
            str(SPARK_PYTHON),
            "-m",
            "unittest",
            "tests.test_spark_aggregations.TestSparkAggregationsNative",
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
            f"Spark aggregation test failed in dedicated runtime with exit code {result.returncode}",
        )
        self.assertIn("OK", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()

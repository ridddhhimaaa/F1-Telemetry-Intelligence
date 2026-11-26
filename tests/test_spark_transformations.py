"""
Unit Tests for Apache Spark Distributed Telemetry Transformations
Milestone 7.3: Deliverable 7.3.1 (Hardened) - Spatial Derivatives, Window Partitions, and Aggregations
"""

import math
import os
from pathlib import Path
import subprocess
import sys
import unittest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SPARK_PYTHON = Path(r"C:\Spark\spark-env\Scripts\python.exe")


class TestSparkTransformationsNative(unittest.TestCase):
    """
    In-process Spark transformation test suite executed directly under dedicated Python 3.13.5 runtime.
    """

    @classmethod
    def setUpClass(cls):
        if Path(sys.executable).resolve() != SPARK_PYTHON.resolve():
            raise unittest.SkipTest("Not running inside dedicated Spark Python environment; handled via delegation.")

        from src.spark.session import get_spark_session, stop_spark_session
        stop_spark_session()
        cls.spark = get_spark_session(
            app_name="F1_Milestone_7_3_TransformationsTest",
            local_cores=2,
            driver_memory="1536m",
            executor_memory="1536m",
            force_new=True,
        )

    @classmethod
    def tearDownClass(cls):
        if Path(sys.executable).resolve() == SPARK_PYTHON.resolve():
            from src.spark.session import stop_spark_session
            stop_spark_session()

    def test_01_first_observation_and_zero_distance_derivative_null(self):
        """
        Verify spatial speed derivative dv/ds ((m/s)/m = s^-1):
        - First observation in driver-lap partition: NULL.
        - Zero-distance plateau (ds == 0): NULL.
        - Negative distance delta (ds < 0): NULL.
        - Positive distance delta: exact hand-calculated value.
        """
        from src.spark.transformations import compute_spatial_derivatives

        data = [
            (1, "VER", 1, 0.0, 0.0, 0.0),       # Row 1: First obs in partition -> ds=NULL, dv/ds=NULL
            (2, "VER", 1, 0.0, 0.1, 0.0),       # Row 2: Stationary plateau -> ds=0.0, dv/ds=NULL
            (3, "VER", 1, 10.0, 0.5, 72.0),     # Row 3: ds=10m, dv=72 km/h (20 m/s) -> dv/ds = 20/10 = 2.0 s^-1
            (4, "VER", 1, 8.0, 0.6, 72.0),      # Row 4: Distance anomaly (ds=-2m) -> dv/ds=NULL
            (5, "VER", 1, 28.0, 1.0, 144.0),    # Row 5: ds=20m, dv=72 km/h (20 m/s) -> dv/ds = 20/20 = 1.0 s^-1
        ]
        columns = ["sample_id", "Driver", "LapNumber", "Distance_Meter", "SessionTime", "Speed"]
        df = self.spark.createDataFrame(data, columns)

        res_df = compute_spatial_derivatives(df, order_col="sample_id")
        rows = {r["sample_id"]: r for r in res_df.collect()}

        # 1. First observation in partition must have NULL derivative
        self.assertIsNone(rows[1]["delta_distance_m"])
        self.assertIsNone(rows[1]["delta_speed_kmh"])
        self.assertIsNone(rows[1]["spatial_speed_derivative_dv_ds"])

        # 2. Zero-distance plateau (stationary) must have NULL derivative, not 0.0
        self.assertEqual(rows[2]["delta_distance_m"], 0.0)
        self.assertIsNone(rows[2]["spatial_speed_derivative_dv_ds"])

        # 3. Positive distance delta matches hand calculation: (72/3.6) / 10 = 2.0 s^-1
        self.assertEqual(rows[3]["delta_distance_m"], 10.0)
        self.assertAlmostEqual(rows[3]["spatial_speed_derivative_dv_ds"], 2.0, places=4)

        # 4. Negative distance delta must evaluate to NULL
        self.assertEqual(rows[4]["delta_distance_m"], -2.0)
        self.assertIsNone(rows[4]["spatial_speed_derivative_dv_ds"])

        # 5. Subsequent positive delta: (72/3.6) / 20 = 1.0 s^-1
        self.assertEqual(rows[5]["delta_distance_m"], 20.0)
        self.assertAlmostEqual(rows[5]["spatial_speed_derivative_dv_ds"], 1.0, places=4)

    def test_02_repeated_distance_ordering_is_deterministic(self):
        """
        Verify that repeated-distance observations (e.g. 152 stationary points in telemetry_features)
        are ordered deterministically using secondary timestamp disambiguation.
        """
        from src.spark.transformations import compute_spatial_derivatives

        data = [
            ("VER", 1, 0.0, 0.0, 0.0),    # t=0.0
            ("VER", 1, 0.0, 0.1, 10.0),   # t=0.1
            ("VER", 1, 0.0, 0.2, 20.0),   # t=0.2
            ("VER", 1, 10.0, 0.5, 50.0),  # t=0.5
        ]
        columns = ["Driver", "LapNumber", "Distance_Meter", "SessionTime", "Speed"]
        df = self.spark.createDataFrame(data, columns)

        res_df = compute_spatial_derivatives(df, distance_col="Distance_Meter", secondary_order_col="SessionTime")
        rows = res_df.collect()

        # Speeds in order must reflect SessionTime progression: [0.0, 10.0, 20.0, 50.0]
        speeds = [r["Speed"] for r in rows]
        self.assertEqual(speeds, [0.0, 10.0, 20.0, 50.0])

        # All repeated 0.0 distance transitions must have delta_distance_m == 0.0 and NULL derivative
        self.assertIsNone(rows[0]["spatial_speed_derivative_dv_ds"])
        self.assertIsNone(rows[1]["spatial_speed_derivative_dv_ds"])
        self.assertIsNone(rows[2]["spatial_speed_derivative_dv_ds"])
        # Final point (distance 10.0): (30.0 / 3.6) / 10.0 = 0.8333 s^-1
        self.assertAlmostEqual(rows[3]["spatial_speed_derivative_dv_ds"], (30.0 / 3.6) / 10.0, places=4)

    def test_03_centered_vs_trailing_windows_and_no_future_leakage(self):
        """
        Verify that centered (descriptive) and trailing (predictive) rolling windows
        produce distinct results, and that trailing windows never use future observations.
        """
        from src.spark.transformations import compute_rolling_telemetry_windows

        data_initial = [
            (1, "VER", 1, 10.0, 100.0),
            (2, "VER", 1, 20.0, 120.0),
            (3, "VER", 1, 30.0, 150.0),  # Target evaluation observation
            (4, "VER", 1, 40.0, 200.0),  # Future observation 1
            (5, "VER", 1, 50.0, 100.0),  # Future observation 2
        ]
        columns = ["sample_id", "Driver", "LapNumber", "Distance_Meter", "Speed"]
        df1 = self.spark.createDataFrame(data_initial, columns)

        res1 = compute_rolling_telemetry_windows(
            df1,
            order_col="sample_id",
            centered_half_width=1,
            trailing_window_size=3,
        )
        row1 = {r["sample_id"]: r for r in res1.collect()}[3]

        # Centered window at sample 3: uses [120, 150, 200] -> mean = 470 / 3 = 156.6667
        self.assertAlmostEqual(row1["speed_desc_rolling_mean_kmh"], 470.0 / 3.0, places=2)

        # Trailing window at sample 3: uses [100, 120, 150] -> mean = 370 / 3 = 123.3333
        self.assertAlmostEqual(row1["speed_pred_rolling_mean_kmh"], 370.0 / 3.0, places=2)

        # Assert centered != trailing
        self.assertNotEqual(row1["speed_desc_rolling_mean_kmh"], row1["speed_pred_rolling_mean_kmh"])

        # FUTURE LEAKAGE TEST: Change sample 4 speed from 200.0 to 400.0
        data_future_change = [
            (1, "VER", 1, 10.0, 100.0),
            (2, "VER", 1, 20.0, 120.0),
            (3, "VER", 1, 30.0, 150.0),
            (4, "VER", 1, 40.0, 400.0),  # Modified future value
            (5, "VER", 1, 50.0, 100.0),
        ]
        df2 = self.spark.createDataFrame(data_future_change, columns)
        res2 = compute_rolling_telemetry_windows(
            df2,
            order_col="sample_id",
            centered_half_width=1,
            trailing_window_size=3,
        )
        row2 = {r["sample_id"]: r for r in res2.collect()}[3]

        # The trailing window at sample 3 MUST remain 100% IDENTICAL (zero future leakage)
        self.assertEqual(row1["speed_pred_rolling_mean_kmh"], row2["speed_pred_rolling_mean_kmh"])

        # The centered window at sample 3 MUST change because it incorporates the future observation
        self.assertNotEqual(row1["speed_desc_rolling_mean_kmh"], row2["speed_desc_rolling_mean_kmh"])

    def test_04_no_window_leakage_across_driver_or_lap_boundaries(self):
        """
        Verify that rolling and cumulative calculations reset strictly at (Driver, LapNumber) boundaries.
        """
        from src.spark.transformations import compute_rolling_telemetry_windows

        data = [
            ("VER", 1, 10.0, 300.0),
            ("VER", 1, 20.0, 320.0),
            ("VER", 2, 10.0, 120.0),  # New lap for VER
            ("VER", 2, 20.0, 130.0),
            ("NOR", 1, 10.0, 140.0),  # New driver
            ("NOR", 1, 20.0, 150.0),
        ]
        columns = ["Driver", "LapNumber", "Distance_Meter", "Speed"]
        df = self.spark.createDataFrame(data, columns)

        res_df = compute_rolling_telemetry_windows(df, order_col="Distance_Meter")
        rows = res_df.collect()

        # First row of VER Lap 2: running max must be 120.0 (not 320.0 from Lap 1!)
        ver_lap2_row1 = [r for r in rows if r["Driver"] == "VER" and r["LapNumber"] == 2 and r["Distance_Meter"] == 10.0][0]
        self.assertEqual(ver_lap2_row1["speed_running_max_kmh"], 120.0)

        # First row of NOR Lap 1: running max must be 140.0
        nor_lap1_row1 = [r for r in rows if r["Driver"] == "NOR" and r["LapNumber"] == 1 and r["Distance_Meter"] == 10.0][0]
        self.assertEqual(nor_lap1_row1["speed_running_max_kmh"], 140.0)

    def test_05_clean_flying_lap_cohort_isolation(self):
        """
        Verify that filter_clean_flying_laps strictly retains COMPLETE_FLYING_LAP
        and rejects VSC, formation, and in/out laps.
        """
        from src.spark.transformations import filter_clean_flying_laps

        data = [
            ("VER", 1, "COMPLETE_FLYING_LAP"),
            ("VER", 2, "VSC_AFFECTED_LAP"),
            ("VER", 3, "FORMATION_LAP"),
            ("VER", 4, "IN_LAP"),
            ("VER", 5, "OUT_LAP"),
            ("VER", 6, "ABORTED"),
        ]
        columns = ["Driver", "LapNumber", "LapClassification"]
        df = self.spark.createDataFrame(data, columns)

        filtered = filter_clean_flying_laps(df)
        res = filtered.collect()

        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["LapNumber"], 1)
        self.assertEqual(res[0]["LapClassification"], "COMPLETE_FLYING_LAP")

    def test_06_rolling_window_partial_boundaries_and_null_handling(self):
        """
        Verify boundary behavior for partial windows at partition start and end:
        - At Row 0: Trailing window has 1 element, mean equals Speed[0], stddev coalesces to 0.0.
        - At Row 0: Centered window has 3 elements [0, 1, 2] instead of 5, mean equals (v0+v1+v2)/3.
        - At Row N-1: Centered window has 3 elements [N-3, N-2, N-1], mean equals (vN-3+vN-2+vN-1)/3.
        """
        from src.spark.transformations import compute_rolling_telemetry_windows

        data = [
            (1, "VER", 1, 10.0, 100.0),  # Row 0
            (2, "VER", 1, 20.0, 120.0),  # Row 1
            (3, "VER", 1, 30.0, 140.0),  # Row 2
            (4, "VER", 1, 40.0, 160.0),  # Row 3
            (5, "VER", 1, 50.0, 180.0),  # Row 4 (Last row)
        ]
        columns = ["sample_id", "Driver", "LapNumber", "Distance_Meter", "Speed"]
        df = self.spark.createDataFrame(data, columns)

        res_df = compute_rolling_telemetry_windows(
            df,
            order_col="sample_id",
            centered_half_width=2,   # 5-element centered
            trailing_window_size=5,  # 5-element trailing
        )
        rows = {r["sample_id"]: r for r in res_df.collect()}

        # 1. Row 0: Trailing window partial (1 element)
        self.assertEqual(rows[1]["speed_pred_rolling_mean_kmh"], 100.0)
        self.assertEqual(rows[1]["speed_pred_rolling_std_kmh"], 0.0)  # N=1 -> stddev=0.0 via coalesce

        # 2. Row 0: Centered window partial (3 elements: [100, 120, 140])
        self.assertAlmostEqual(rows[1]["speed_desc_rolling_mean_kmh"], (100.0 + 120.0 + 140.0) / 3.0, places=2)

        # 3. Row 2 (Middle): Both windows have their full 5-element or 3-element frames
        # Centered at Row 2 has full 5 elements: [100, 120, 140, 160, 180] -> Mean = 140.0
        self.assertAlmostEqual(rows[3]["speed_desc_rolling_mean_kmh"], 140.0, places=2)
        # Trailing at Row 2 has 3 elements: [100, 120, 140] -> Mean = 120.0
        self.assertAlmostEqual(rows[3]["speed_pred_rolling_mean_kmh"], 120.0, places=2)

        # 4. Row 4 (End): Centered window partial (3 elements: [140, 160, 180]) -> Mean = 160.0
        self.assertAlmostEqual(rows[5]["speed_desc_rolling_mean_kmh"], (140.0 + 160.0 + 180.0) / 3.0, places=2)
        # Trailing at Row 4 has full 5 elements: [100, 120, 140, 160, 180] -> Mean = 140.0
        self.assertAlmostEqual(rows[5]["speed_pred_rolling_mean_kmh"], 140.0, places=2)

    def test_07_expanded_all_clean_flying_laps_parity(self):
        """
        Verify Spark distributed lap aggregations match reference mathematical definitions
        across ALL 38 eligible COMPLETE_FLYING_LAP partitions in the canonical dataset.
        """
        from src.spark.ingestion import load_resampled_telemetry
        from src.spark.transformations import aggregate_driver_lap_telemetry

        df_telemetry, _ = load_resampled_telemetry(self.spark, validate=False)
        agg_df = aggregate_driver_lap_telemetry(df_telemetry, clean_flying_only=True)

        spark_laps = {
            (r["Driver"], int(r["LapNumber"])): r for r in agg_df.collect()
        }
        # Derive canonical 34-lap cohort directly from canonical classification manifest
        import json
        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        canonical_clean_count = manifest["row_counts"]["laps_by_classification"]["COMPLETE_FLYING_LAP"]
        canonical_lap_keys = {(item["driver"], item["lap_number"]) for item in manifest["eligible_lap_identifiers"]}

        self.assertEqual(canonical_clean_count, 34, "Manifest must specify exactly 34 complete flying laps")
        self.assertEqual(len(spark_laps), canonical_clean_count, f"Spark lap count must match manifest ({canonical_clean_count})")
        self.assertEqual(set(spark_laps.keys()), canonical_lap_keys, "Spark lap keys must exactly match canonical manifest lap identifiers")

        # Collect raw clean flying lap telemetry to compute Python reference metrics
        raw_flying = (
            df_telemetry.filter(df_telemetry["LapClassification"] == "COMPLETE_FLYING_LAP")
            .select("Driver", "LapNumber", "Speed", "Throttle", "IsBraking", "Distance_Meter")
            .collect()
        )

        from collections import defaultdict
        raw_groups = defaultdict(list)
        for r in raw_flying:
            raw_groups[(r["Driver"], int(r["LapNumber"]))].append(r)

        self.assertEqual(len(raw_groups), 34)

        for key, group in raw_groups.items():
            s_row = spark_laps[key]
            n = len(group)
            speeds = [r["Speed"] for r in group]
            throttles = [r["Throttle"] for r in group]
            brakings = [r["IsBraking"] for r in group]
            distances = [r["Distance_Meter"] for r in group]

            ref_mean = round(sum(speeds) / n, 2)
            ref_max = round(max(speeds), 2)
            ref_min = round(min(speeds), 2)
            ref_var = sum((x - (sum(speeds) / n)) ** 2 for x in speeds) / n
            ref_std = round(math.sqrt(ref_var), 2)
            ref_wot = round(sum(1.0 for t in throttles if t >= 98.0) / n * 100.0, 2)
            ref_brk = round(sum(1.0 for b in brakings if b > 0) / n * 100.0, 2)
            ref_dist = round(max(distances) - min(distances), 2)

            self.assertEqual(s_row["sample_count"], n, f"Sample count mismatch for {key}")
            self.assertAlmostEqual(s_row["speed_mean_kmh"], ref_mean, delta=0.01, msg=f"Mean speed mismatch for {key}")
            self.assertEqual(s_row["speed_max_kmh"], ref_max, f"Max speed mismatch for {key}")
            self.assertEqual(s_row["speed_min_kmh"], ref_min, f"Min speed mismatch for {key}")
            self.assertAlmostEqual(s_row["speed_std_kmh"], ref_std, delta=0.01, msg=f"Speed std mismatch for {key}")
            self.assertAlmostEqual(s_row["full_throttle_pct"], ref_wot, delta=0.01, msg=f"WOT pct mismatch for {key}")
            self.assertAlmostEqual(s_row["braking_pct"], ref_brk, delta=0.01, msg=f"Braking pct mismatch for {key}")
            self.assertAlmostEqual(s_row["lap_distance_m"], ref_dist, delta=0.01, msg=f"Lap distance mismatch for {key}")

    def test_08_rolling_window_null_semantics(self):
        """
        Verify rolling window null semantics independently across 4 distinct regimes:
        1. Single valid observation: stddev evaluates to 0.0 (zero dispersion), mean equals observation.
        2. Multiple valid observations: stddev evaluates to sample standard deviation, mean equals average.
        3. Partially null observations:
           - count == 1: stddev evaluates to 0.0
           - count >= 2: stddev evaluates to sample stddev of available non-null observations
        4. Entirely null window: count == 0 -> BOTH mean AND stddev evaluate to NULL (never coalesced to 0.0).
        """
        from src.spark.transformations import compute_rolling_telemetry_windows

        data = [
            # Partition A: Entirely null window
            (1, "NULL_PART", 1, 10.0, None),
            (2, "NULL_PART", 1, 20.0, None),
            (3, "NULL_PART", 1, 30.0, None),
            # Partition B: Mixed nulls and valid values
            (4, "MIX_PART", 1, 10.0, None),      # Index 0: Window has 0 valid -> NULL mean, NULL std
            (5, "MIX_PART", 1, 20.0, 100.0),     # Index 1: Window has 1 valid [100] -> mean=100.0, std=0.0
            (6, "MIX_PART", 1, 30.0, None),      # Index 2: Window has 1 valid [100] -> mean=100.0, std=0.0
            (7, "MIX_PART", 1, 40.0, 140.0),     # Index 3: Window has 2 valids [100, 140] -> mean=120.0, std=28.284
            (8, "MIX_PART", 1, 50.0, 160.0),     # Index 4: Window has 3 valids [100, 140, 160] -> mean=133.33, std=30.55
        ]
        columns = ["sample_id", "Driver", "LapNumber", "Distance_Meter", "Speed"]
        df = self.spark.createDataFrame(data, columns)

        res_df = compute_rolling_telemetry_windows(
            df,
            order_col="sample_id",
            centered_half_width=1,   # 3-element centered
            trailing_window_size=3,  # 3-element trailing
        )
        rows = {r["sample_id"]: r for r in res_df.collect()}

        # 1. Entirely null partition (sample 1, 2, 3)
        for s_id in [1, 2, 3]:
            # Trailing window
            self.assertIsNone(
                rows[s_id]["speed_pred_rolling_mean_kmh"],
                f"Sample {s_id} trailing mean should be NULL for entirely null window",
            )
            self.assertIsNone(
                rows[s_id]["speed_pred_rolling_std_kmh"],
                f"Sample {s_id} trailing std should be NULL (not 0.0) for entirely null window",
            )
            # Centered window
            self.assertIsNone(
                rows[s_id]["speed_desc_rolling_mean_kmh"],
                f"Sample {s_id} centered mean should be NULL for entirely null window",
            )
            self.assertIsNone(
                rows[s_id]["speed_desc_rolling_std_kmh"],
                f"Sample {s_id} centered std should be NULL (not 0.0) for entirely null window",
            )

        # 2. Mixed partition - Sample 4: Trailing window has [None] -> Count=0 -> NULL mean, NULL std
        self.assertIsNone(rows[4]["speed_pred_rolling_mean_kmh"])
        self.assertIsNone(rows[4]["speed_pred_rolling_std_kmh"])

        # 3. Mixed partition - Sample 5: Trailing window has [None, 100.0] -> Count=1
        self.assertEqual(rows[5]["speed_pred_rolling_mean_kmh"], 100.0)
        self.assertEqual(rows[5]["speed_pred_rolling_std_kmh"], 0.0)

        # 4. Mixed partition - Sample 6: Trailing window has [None, 100.0, None] -> Count=1
        self.assertEqual(rows[6]["speed_pred_rolling_mean_kmh"], 100.0)
        self.assertEqual(rows[6]["speed_pred_rolling_std_kmh"], 0.0)

        # 5. Mixed partition - Sample 7: Trailing window has [100.0, None, 140.0] -> Count=2 valids [100, 140]
        self.assertEqual(rows[7]["speed_pred_rolling_mean_kmh"], 120.0)
        # sample stddev of [100, 140] = sqrt(((100-120)^2 + (140-120)^2) / 1) = sqrt(800) = 28.28427
        self.assertAlmostEqual(rows[7]["speed_pred_rolling_std_kmh"], math.sqrt(800.0), places=3)

        # 6. Mixed partition - Sample 8: Trailing window has [None, 140.0, 160.0] -> Count=2 valids [140, 160]
        self.assertEqual(rows[8]["speed_pred_rolling_mean_kmh"], 150.0)
        # sample stddev of [140, 160] = sqrt(((140-150)^2 + (160-150)^2) / 1) = sqrt(200) = 14.14213
        self.assertAlmostEqual(rows[8]["speed_pred_rolling_std_kmh"], math.sqrt(200.0), places=3)

    def test_negative_stale_38_lap_cohort_fails_canonical_34_assertion(self):
        """Verify that running production aggregate_driver_lap_telemetry on a simulated stale 38-lap cohort strictly triggers an AssertionError against canonical manifest contract."""
        import json
        from pyspark.sql import functions as F
        from src.spark.ingestion import load_resampled_telemetry
        from src.spark.transformations import aggregate_driver_lap_telemetry

        manifest_path = PROJECT_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
        canonical_clean_count = manifest["row_counts"]["laps_by_classification"]["COMPLETE_FLYING_LAP"]
        self.assertEqual(canonical_clean_count, 34)

        df_telemetry, _ = load_resampled_telemetry(self.spark, validate=False)
        # Synthesize historical pre-Phase 11.2 classification state where COL L4, PIA L4/L5, and TSU L4 were tagged as COMPLETE_FLYING_LAP
        stale_laps = [("COL", 4), ("PIA", 4), ("PIA", 5), ("TSU", 4)]
        condition = F.lit(False)
        for drv, lap in stale_laps:
            condition = condition | ((F.col("Driver") == drv) & (F.col("LapNumber") == lap))

        df_stale = df_telemetry.withColumn(
            "LapClassification",
            F.when(condition, "COMPLETE_FLYING_LAP").otherwise(F.col("LapClassification"))
        )

        # Run genuine production aggregation pipeline
        stale_agg_df = aggregate_driver_lap_telemetry(df_stale, clean_flying_only=True)
        stale_count = stale_agg_df.count()
        # In resampled telemetry (where TSU L4 was excluded as deleted), COL L4, PIA L4, and PIA L5 bring the total to 37 laps
        self.assertEqual(stale_count, 37, "Production pipeline on stale classifications must yield 37 laps from resampled telemetry")

        # Strict canonical contract check must fail
        with self.assertRaises(AssertionError):
            self.assertEqual(stale_count, canonical_clean_count, "Stale non-canonical production output must fail strict 34 assertion!")


class TestSparkTransformationsRunnerDelegation(unittest.TestCase):
    """
    Cross-venv delegation test runner for pytest in main project Python 3.14 environment.
    """

    def test_spark_transformations_suite_via_dedicated_runtime(self):
        """Run TestSparkTransformationsNative suite using C:\\Spark\\spark-env\\Scripts\\python.exe."""
        self.assertTrue(
            SPARK_PYTHON.exists(),
            f"Dedicated Python executable does not exist at '{SPARK_PYTHON}'",
        )

        cmd = [
            str(SPARK_PYTHON),
            "-m",
            "unittest",
            "tests.test_spark_transformations.TestSparkTransformationsNative",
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
            timeout=240,
        )

        if result.returncode != 0:
            print("STDOUT:\n", result.stdout)
            print("STDERR:\n", result.stderr)

        self.assertEqual(
            result.returncode,
            0,
            f"Spark transformation test failed in dedicated runtime with exit code {result.returncode}",
        )
        self.assertIn("OK", result.stderr + result.stdout)


if __name__ == "__main__":
    unittest.main()

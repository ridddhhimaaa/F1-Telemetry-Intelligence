"""
Apache Spark Distributed Telemetry Aggregations Engine
Milestone 7.3.2: Distributed Sector and Corner Kinematic Aggregations & Benchmarking
====================================================================================

Implements distributed transformations for:
1. Sector-level telemetry aggregation (matching sector_features.parquet, 288 rows x 15 cols).
2. Corner-level kinematic aggregation (matching corner_features.parquet, 1,469 rows x 15 cols).
3. Driver-level sector comparative performance analysis (clean flying laps only).
4. Driver-level corner comparative performance analysis (clean flying laps only).

Architectural & Domain Integrity Standards:
- Preserves exact analytical definitions from src/features/sector_features.py and corner_features.py.
- Deterministic chronological ordering using resolved time columns (SessionTime -> Time -> Date).
- Exact corner apex selection: first chronological apex flag if present, else first minimum speed sample.
- Deterministic gear mode selection: lowest gear on frequency tie (matching Pandas mode().iloc[0]).
- Deceleration semantics: G_Longitudinal minimum magnitude (null groups remain NULL).
- Strict cohort isolation: comparative analyses enforce COMPLETE_FLYING_LAP without regime mixing.
- Join integrity: validates key uniqueness and ensures 1:1 join cardinality per sector/corner.
"""

from typing import List, Optional

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, LongType, StringType

from src.spark.schemas import CORNER_FEATURES_SCHEMA, SECTOR_FEATURES_SCHEMA, LAP_FEATURES_SCHEMA


def _resolve_chronological_order_column(
    df: DataFrame,
    preferred_order: Optional[List[str]] = None,
) -> str:
    """
    Resolves the best available chronological timestamp column in the DataFrame.
    Preferred sequence: SessionTime -> Time -> Date -> Distance_Corrected -> Distance_Meter.
    """
    candidates = preferred_order or ["SessionTime", "Time", "Date", "Distance_Corrected", "Distance_Meter"]
    for c in candidates:
        if c in df.columns:
            return c
    raise ValueError(f"No valid chronological ordering column found. Available columns: {df.columns}")


def aggregate_sector_telemetry(
    df: DataFrame,
    driver_col: str = "Driver",
    lap_col: str = "LapNumber",
    sector_col: str = "Sector",
    speed_col: str = "Speed",
    throttle_col: Optional[str] = None,
    braking_col: str = "IsBraking",
    gear_col: str = "nGear",
    gear_shift_col: str = "IsGearShift",
    corner_id_col: str = "Corner_ID",
    decel_g_col: str = "G_Longitudinal",
    time_col: Optional[str] = None,
) -> DataFrame:
    """
    Aggregates instantaneous telemetry into sector-level summary statistics.
    Produces 15 canonical columns matching SECTOR_FEATURES_SCHEMA and sector_features.parquet.

    Grouping Keys: (Driver, LapNumber, Sector).
    """
    t_col = time_col or _resolve_chronological_order_column(df)
    th_c = throttle_col or ("Throttle_Clipped" if "Throttle_Clipped" in df.columns else "Throttle")

    # 1. Base group aggregation for metrics
    # Duration: t_end - t_start within sector
    t_span = F.max(F.col(t_col)) - F.min(F.col(t_col))
    duration_expr = F.when(t_span > 0.0, t_span).otherwise(0.0)

    # Deceleration G: exact np.abs(grp[decel_g_col].min()).
    # If the group is entirely null, F.min evaluates to NULL, and F.abs(NULL) is NULL (not 0.0).
    decel_expr = (
        F.round(F.abs(F.min(F.col(decel_g_col))), 2)
        if decel_g_col in df.columns
        else F.lit(None).cast(DoubleType())
    )

    gear_shift_expr = (
        F.coalesce(F.sum(F.when(F.col(gear_shift_col).cast("int") > 0, 1).otherwise(0)), F.lit(0)).cast(LongType())
        if gear_shift_col in df.columns
        else F.lit(0).cast(LongType())
    )

    corner_count_expr = (
        F.countDistinct(F.when(F.col(corner_id_col) > 0, F.col(corner_id_col))).cast(LongType())
        if corner_id_col in df.columns
        else F.lit(0).cast(LongType())
    )

    # Braking duration: (sum(IsBraking > 0) / N) * duration_s
    n_samples = F.count(F.lit(1))
    brk_samples = F.sum(F.when(F.col(braking_col).cast("int") > 0, 1.0).otherwise(0.0))
    brk_duration_expr = F.when(
        n_samples > 0,
        brk_samples * (duration_expr / n_samples.cast(DoubleType()))
    ).otherwise(0.0)

    base_agg = df.groupBy(driver_col, lap_col, sector_col).agg(
        F.round(duration_expr, 3).alias("SectorDuration_s"),
        F.round(F.avg(F.col(speed_col)), 2).alias("Speed_Mean_kmh"),
        F.round(F.max(F.col(speed_col)), 2).alias("Speed_Max_kmh"),
        F.round(F.min(F.col(speed_col)), 2).alias("Speed_Min_kmh"),
        F.round(F.avg(F.when(F.col(th_c) >= 98.0, 1.0).otherwise(0.0)) * 100.0, 1).alias("FullThrottle_Pct"),
        F.round(F.avg(F.col(th_c)), 1).alias("Throttle_Mean_Pct"),
        F.round(brk_duration_expr, 3).alias("Braking_Duration_s"),
        decel_expr.alias("Peak_Decel_G"),
        gear_shift_expr.alias("Gear_Shifts_Count"),
        corner_count_expr.alias("Corners_Count"),
        n_samples.cast(LongType()).alias("Samples_Count"),
    )

    # 2. Deterministic Most_Used_Gear: mode with smallest gear tie-break (Pandas mode().iloc[0])
    if gear_col in df.columns:
        gear_counts = (
            df.filter(F.col(gear_col).isNotNull())
            .groupBy(driver_col, lap_col, sector_col, gear_col)
            .agg(F.count(F.lit(1)).alias("_gear_freq"))
        )
        w_gear = Window.partitionBy(driver_col, lap_col, sector_col).orderBy(
            F.col("_gear_freq").desc(),
            F.col(gear_col).asc(),  # Strictly breaks ties by lowest gear
        )
        top_gear = (
            gear_counts.withColumn("_gear_rk", F.row_number().over(w_gear))
            .filter(F.col("_gear_rk") == 1)
            .select(
                F.col(driver_col),
                F.col(lap_col),
                F.col(sector_col),
                F.col(gear_col).cast(LongType()).alias("Most_Used_Gear"),
            )
        )
        final_df = base_agg.join(top_gear, on=[driver_col, lap_col, sector_col], how="left")
    else:
        final_df = base_agg.withColumn("Most_Used_Gear", F.lit(0).cast(LongType()))

    # Select columns matching SECTOR_FEATURES_SCHEMA order
    return final_df.select(
        F.col(driver_col).cast(StringType()).alias("Driver"),
        F.col(lap_col).cast(LongType()).alias("LapNumber"),
        F.col(sector_col).cast(LongType()).alias("Sector"),
        F.col("SectorDuration_s").cast(DoubleType()),
        F.col("Speed_Mean_kmh").cast(DoubleType()),
        F.col("Speed_Max_kmh").cast(DoubleType()),
        F.col("Speed_Min_kmh").cast(DoubleType()),
        F.col("FullThrottle_Pct").cast(DoubleType()),
        F.col("Throttle_Mean_Pct").cast(DoubleType()),
        F.col("Braking_Duration_s").cast(DoubleType()),
        F.col("Peak_Decel_G").cast(DoubleType()),
        F.col("Most_Used_Gear").cast(LongType()),
        F.col("Gear_Shifts_Count").cast(LongType()),
        F.col("Corners_Count").cast(LongType()),
        F.col("Samples_Count").cast(LongType()),
    )


def aggregate_corner_telemetry(
    df: DataFrame,
    driver_col: str = "Driver",
    lap_col: str = "LapNumber",
    corner_id_col: str = "Corner_ID",
    apex_col: str = "IsCornerApex",
    speed_col: str = "Speed",
    distance_col: str = "Distance_Corrected",
    radius_col: str = "Radius_of_Curvature_m",
    turn_dir_col: str = "TurnDirection",
    time_col: Optional[str] = None,
) -> DataFrame:
    """
    Aggregates instantaneous telemetry into corner kinematic performance features.
    Produces 15 canonical columns matching CORNER_FEATURES_SCHEMA and corner_features.parquet.

    Grouping Keys: (Driver, LapNumber, Corner_ID) for Corner_ID > 0.
    """
    t_col = time_col or _resolve_chronological_order_column(df)
    dist_c = distance_col if distance_col in df.columns else "Distance_Meter"

    # Filter strictly to detected corners (Corner_ID > 0)
    corner_samples = df.filter(F.col(corner_id_col) > 0)

    # 1. Full corner window ordered chronologically
    # TurnDirection: first chronological sample in corner (tdir[c_start] in corner_features.py)
    w_corner = (
        Window.partitionBy(driver_col, lap_col, corner_id_col)
        .orderBy(F.col(t_col).asc())
        .rowsBetween(Window.unboundedPreceding, Window.unboundedFollowing)
    )

    t_dir_expr = (
        F.first(F.col(turn_dir_col)).over(w_corner)
        if turn_dir_col in corner_samples.columns
        else F.lit("CORNER")
    )
    r_expr = (
        F.min(F.col(radius_col)).over(w_corner)
        if radius_col in corner_samples.columns
        else F.lit(1000.0)
    )

    annotated = corner_samples.select(
        F.col(driver_col),
        F.col(lap_col),
        F.col(corner_id_col),
        F.col(speed_col).alias("_spd"),
        F.col(dist_c).alias("_dist"),
        F.col(t_col).alias("_t"),
        F.col(apex_col).alias("_is_apex"),
        t_dir_expr.alias("TurnDirection"),
        F.first(F.col(dist_c)).over(w_corner).alias("_start_dist"),
        F.last(F.col(dist_c)).over(w_corner).alias("_end_dist"),
        F.first(F.col(speed_col)).over(w_corner).alias("_v_entry"),
        F.last(F.col(speed_col)).over(w_corner).alias("_v_exit"),
        (F.last(F.col(t_col)).over(w_corner) - F.first(F.col(t_col)).over(w_corner)).alias("_c_dur"),
        r_expr.alias("_min_rad"),
        # Chronological index within the corner
        F.row_number().over(
            Window.partitionBy(driver_col, lap_col, corner_id_col).orderBy(F.col(t_col).asc())
        ).alias("_chrono_idx"),
        # Flag indicating whether this corner has any flagged apex
        F.max(F.when(F.col(apex_col) == 1, 1).otherwise(0)).over(w_corner).alias("_has_flagged_apex"),
    )

    # 2. Apex identification window:
    # Rule A: If _has_flagged_apex == 1: order by when(_is_apex == 1, 0).otherwise(1) asc, _chrono_idx asc
    #         -> strictly selects the FIRST chronological apex flag (apex_sub[0] in corner_features.py).
    # Rule B: If _has_flagged_apex == 0: order by _spd asc, _chrono_idx asc
    #         -> strictly selects the minimum speed sample, breaking ties by earliest sample (np.argmin).
    w_apex = Window.partitionBy(driver_col, lap_col, corner_id_col).orderBy(
        F.when(F.col("_has_flagged_apex") == 1, F.when(F.col("_is_apex") == 1, 0).otherwise(1)).otherwise(0).asc(),
        F.when(F.col("_has_flagged_apex") == 0, F.col("_spd")).otherwise(0.0).asc(),
        F.col("_chrono_idx").asc(),
    )

    apex_df = annotated.withColumn("_apex_rk", F.row_number().over(w_apex)).filter(F.col("_apex_rk") == 1)

    # 3. Compute kinematic deltas
    spd_loss = F.greatest(F.col("_v_entry") - F.col("_spd"), F.lit(0.0))
    exit_accel = F.greatest(F.col("_v_exit") - F.col("_spd"), F.lit(0.0))
    c_length = F.col("_end_dist") - F.col("_start_dist")

    return apex_df.select(
        F.col(driver_col).cast(StringType()).alias("Driver"),
        F.col(lap_col).cast(LongType()).alias("LapNumber"),
        F.col(corner_id_col).cast(LongType()).alias("Corner_ID"),
        F.col("TurnDirection").cast(StringType()),
        F.round(F.col("_start_dist"), 1).cast(DoubleType()).alias("StartDistance_m"),
        F.round(F.col("_dist"), 1).cast(DoubleType()).alias("ApexDistance_m"),
        F.round(F.col("_end_dist"), 1).cast(DoubleType()).alias("EndDistance_m"),
        F.round(c_length, 1).cast(DoubleType()).alias("CornerLength_m"),
        F.round(F.col("_v_entry"), 2).cast(DoubleType()).alias("EntrySpeed_kmh"),
        F.round(F.col("_spd"), 2).cast(DoubleType()).alias("ApexSpeed_kmh"),
        F.round(F.col("_v_exit"), 2).cast(DoubleType()).alias("ExitSpeed_kmh"),
        F.round(spd_loss, 2).cast(DoubleType()).alias("SpeedLoss_kmh"),
        F.round(exit_accel, 2).cast(DoubleType()).alias("ExitAccel_kmh"),
        F.round(F.col("_c_dur"), 3).cast(DoubleType()).alias("CornerDuration_s"),
        F.round(F.col("_min_rad"), 1).cast(DoubleType()).alias("MinRadius_m"),
    )


def compare_driver_sector_performance(
    sector_df: DataFrame,
    laps_df: DataFrame,
    classification_col: str = "LapClassification",
    target_classification: str = "COMPLETE_FLYING_LAP",
) -> DataFrame:
    """
    Computes driver timing sector performance benchmarks across clean flying laps.
    Enforces strict cohort isolation without regime mixing.

    Grouping Keys: (Sector, Driver).
    """
    # 1. Join integrity: validate uniqueness of (Driver, LapNumber) in laps_df
    dup_laps = laps_df.groupBy("Driver", "LapNumber").agg(F.count(F.lit(1)).alias("_cnt")).filter(F.col("_cnt") > 1)
    if dup_laps.count() > 0:
        raise ValueError("Join integrity violation: laps_df contains duplicate (Driver, LapNumber) keys.")

    # 2. Filter strictly to target classification (COMPLETE_FLYING_LAP)
    clean_laps = laps_df.filter(F.col(classification_col) == target_classification).select("Driver", "LapNumber")

    # 3. 1:1 join per sector (prevents row multiplication)
    cohort_sectors = sector_df.join(clean_laps, on=["Driver", "LapNumber"], how="inner")

    # 4. Driver sector performance summary
    driver_pb = cohort_sectors.groupBy("Sector", "Driver").agg(
        F.round(F.min("SectorDuration_s"), 3).alias("personal_best_sector_s"),
        F.round(F.avg("SectorDuration_s"), 3).alias("avg_sector_duration_s"),
        F.round(F.avg("Speed_Mean_kmh"), 2).alias("avg_speed_kmh"),
        F.round(F.max("Speed_Max_kmh"), 2).alias("max_speed_kmh"),
        F.round(F.avg("FullThrottle_Pct"), 1).alias("avg_wot_pct"),
        F.count(F.lit(1)).cast(LongType()).alias("clean_flying_laps_count"),
    )

    # 5. Sector benchmark and deficit comparison
    w_sec = Window.partitionBy("Sector")
    benchmark_time = F.min("personal_best_sector_s").over(w_sec)

    w_rank = Window.partitionBy("Sector").orderBy(F.col("personal_best_sector_s").asc())

    return (
        driver_pb.withColumn("benchmark_sector_time_s", benchmark_time)
        .withColumn(
            "sector_deficit_s",
            F.round(F.col("personal_best_sector_s") - F.col("benchmark_sector_time_s"), 3),
        )
        .withColumn("sector_pace_rank", F.dense_rank().over(w_rank))
        .orderBy("Sector", "sector_pace_rank", "Driver")
    )


def compare_driver_corner_performance(
    corner_df: DataFrame,
    laps_df: DataFrame,
    classification_col: str = "LapClassification",
    target_classification: str = "COMPLETE_FLYING_LAP",
) -> DataFrame:
    """
    Computes driver corner apex speed and kinematics benchmarks across clean flying laps.
    Enforces strict cohort isolation without regime mixing.

    Grouping Keys: (Corner_ID, Driver).
    """
    # 1. Join integrity: validate uniqueness of (Driver, LapNumber) in laps_df
    dup_laps = laps_df.groupBy("Driver", "LapNumber").agg(F.count(F.lit(1)).alias("_cnt")).filter(F.col("_cnt") > 1)
    if dup_laps.count() > 0:
        raise ValueError("Join integrity violation: laps_df contains duplicate (Driver, LapNumber) keys.")

    # 2. Filter strictly to target classification (COMPLETE_FLYING_LAP)
    clean_laps = laps_df.filter(F.col(classification_col) == target_classification).select("Driver", "LapNumber")

    # 3. Join with corner dataset
    cohort_corners = corner_df.join(clean_laps, on=["Driver", "LapNumber"], how="inner")

    # 4. Driver corner performance summary
    driver_corners = cohort_corners.groupBy("Corner_ID", "Driver").agg(
        F.round(F.max("ApexSpeed_kmh"), 2).alias("driver_max_apex_speed_kmh"),
        F.round(F.avg("ApexSpeed_kmh"), 2).alias("driver_avg_apex_speed_kmh"),
        F.round(F.min("SpeedLoss_kmh"), 2).alias("driver_min_speed_loss_kmh"),
        F.round(F.avg("EntrySpeed_kmh"), 2).alias("driver_avg_entry_speed_kmh"),
        F.round(F.avg("ExitSpeed_kmh"), 2).alias("driver_avg_exit_speed_kmh"),
        F.count(F.lit(1)).cast(LongType()).alias("valid_corner_laps_count"),
    )

    # 5. Corner benchmark and deltas
    w_corner = Window.partitionBy("Corner_ID")
    benchmark_apex = F.max("driver_max_apex_speed_kmh").over(w_corner)
    field_avg_apex = F.round(F.avg("driver_avg_apex_speed_kmh").over(w_corner), 2)

    w_rank = Window.partitionBy("Corner_ID").orderBy(F.col("driver_max_apex_speed_kmh").desc())

    return (
        driver_corners.withColumn("benchmark_apex_speed_kmh", benchmark_apex)
        .withColumn("field_avg_apex_speed_kmh", field_avg_apex)
        .withColumn(
            "apex_delta_to_benchmark",
            F.round(F.col("driver_max_apex_speed_kmh") - F.col("benchmark_apex_speed_kmh"), 2),
        )
        .withColumn(
            "apex_delta_to_average",
            F.round(F.col("driver_max_apex_speed_kmh") - F.col("field_avg_apex_speed_kmh"), 2),
        )
        .withColumn("corner_apex_rank", F.dense_rank().over(w_rank))
        .orderBy("Corner_ID", "corner_apex_rank", "Driver")
    )


def aggregate_lap_features_spark(
    tel_df: DataFrame,
    laps_df: Optional[DataFrame] = None,
    time_col: Optional[str] = None,
    distance_col: Optional[str] = None,
    speed_col: str = "Speed",
    throttle_col: Optional[str] = None,
    braking_col: Optional[str] = None,
    min_samples: int = 5,
) -> DataFrame:
    """
    Computes distributed lap-level aggregate features for every driver-lap sequence.
    Produces exactly 34 canonical columns matching LAP_FEATURES_SCHEMA and lap_features.parquet.

    Distributed & Mathematical Standards:
    -------------------------------------
    - Exact NumPy linear interpolation for P25, Median (P50), and P75 percentiles.
    - Population standard deviation (ddof=0) matching np.std(spd).
    - Preserves all canonical lap classifications without suppression or regime mixing.
    - Deterministic mode calculation for Most_Used_Gear with ascending tie-break.
    - Sampling_Frequency_Hz derived from median consecutive sample dt (1.0 / median_dt).
    - Official LapTime_s merged from laps_df when available; falls back to TelemetryDuration_s.
    - Full 34-column output matching LAP_FEATURES_SCHEMA order and data types.
    """
    t_col = time_col or _resolve_chronological_order_column(tel_df)
    d_col = distance_col or ("Distance_Corrected" if "Distance_Corrected" in tel_df.columns else "Distance_Meter")
    th_c = throttle_col or ("Throttle_Clipped" if "Throttle_Clipped" in tel_df.columns else "Throttle")
    brk_c = braking_col or ("IsBraking" if "IsBraking" in tel_df.columns else "Brake")

    # 1. Compute consecutive time delta (_dt) for sampling frequency calculation
    w_time = Window.partitionBy("Driver", "LapNumber").orderBy(F.col(t_col).asc())
    tel_with_dt = tel_df.withColumn("_dt", F.col(t_col) - F.lag(F.col(t_col), 1).over(w_time))

    # Helper expressions for optional columns
    th_trans_expr = (
        F.coalesce(F.max("Throttle_Transition_Count"), F.lit(0)).cast(LongType())
        if "Throttle_Transition_Count" in tel_df.columns
        else F.lit(0).cast(LongType())
    )
    brk_event_expr = (
        F.coalesce(F.max("Braking_Event_ID"), F.lit(0)).cast(LongType())
        if "Braking_Event_ID" in tel_df.columns
        else F.lit(0).cast(LongType())
    )
    decel_g_expr = (
        F.round(F.abs(F.least(F.min("G_Longitudinal"), F.lit(0.0))), 2)
        if "G_Longitudinal" in tel_df.columns
        else F.lit(0.0).cast(DoubleType())
    )
    accel_g_expr = (
        F.round(F.greatest(F.max("G_Longitudinal"), F.lit(0.0)), 2)
        if "G_Longitudinal" in tel_df.columns
        else F.lit(0.0).cast(DoubleType())
    )
    mean_accel_expr = (
        F.round(F.avg("Accel_Longitudinal_mps2"), 3)
        if "Accel_Longitudinal_mps2" in tel_df.columns
        else F.lit(0.0).cast(DoubleType())
    )
    gear_change_expr = (
        F.coalesce(F.max("Gear_Change_Count"), F.lit(0)).cast(LongType())
        if "Gear_Change_Count" in tel_df.columns
        else F.lit(0).cast(LongType())
    )
    upshift_expr = (
        F.coalesce(F.max("Upshift_Count"), F.lit(0)).cast(LongType())
        if "Upshift_Count" in tel_df.columns
        else F.lit(0).cast(LongType())
    )
    downshift_expr = (
        F.coalesce(F.max("Downshift_Count"), F.lit(0)).cast(LongType())
        if "Downshift_Count" in tel_df.columns
        else F.lit(0).cast(LongType())
    )
    corner_count_expr = (
        F.coalesce(F.max("Corner_ID"), F.lit(0)).cast(LongType())
        if "Corner_ID" in tel_df.columns
        else F.lit(0).cast(LongType())
    )
    mean_apex_expr = (
        F.bround(F.avg(F.when(F.col("IsCornerApex") == 1, F.col(speed_col))), 2)
        if "IsCornerApex" in tel_df.columns
        else F.lit(None).cast(DoubleType())
    )
    min_apex_expr = (
        F.bround(F.min(F.when(F.col("IsCornerApex") == 1, F.col(speed_col))), 2)
        if "IsCornerApex" in tel_df.columns
        else F.lit(None).cast(DoubleType())
    )

    s1_expr = (
        F.when(
            F.count(F.when(F.col("Sector") == 1, 1)) > 1,
            F.round(
                F.max(F.when(F.col("Sector") == 1, F.col(t_col))) - F.min(F.when(F.col("Sector") == 1, F.col(t_col))),
                3,
            ),
        ).otherwise(F.lit(None).cast(DoubleType()))
        if "Sector" in tel_df.columns
        else F.lit(None).cast(DoubleType())
    )
    s2_expr = (
        F.when(
            F.count(F.when(F.col("Sector") == 2, 1)) > 1,
            F.round(
                F.max(F.when(F.col("Sector") == 2, F.col(t_col))) - F.min(F.when(F.col("Sector") == 2, F.col(t_col))),
                3,
            ),
        ).otherwise(F.lit(None).cast(DoubleType()))
        if "Sector" in tel_df.columns
        else F.lit(None).cast(DoubleType())
    )
    s3_expr = (
        F.when(
            F.count(F.when(F.col("Sector") == 3, 1)) > 1,
            F.round(
                F.max(F.when(F.col("Sector") == 3, F.col(t_col))) - F.min(F.when(F.col("Sector") == 3, F.col(t_col))),
                3,
            ),
        ).otherwise(F.lit(None).cast(DoubleType()))
        if "Sector" in tel_df.columns
        else F.lit(None).cast(DoubleType())
    )

    # 2. Base Group Aggregation
    base_agg = (
        tel_with_dt.groupBy("Driver", "LapNumber")
        .agg(
            F.first("LapClassification").alias("LapClassification"),
            F.round(F.max(t_col) - F.min(t_col), 3).alias("TelemetryDuration_s"),
            F.round(F.max(d_col) - F.min(d_col), 2).alias("LapDistance_m"),
            F.round(F.avg(speed_col), 2).alias("Speed_Mean_kmh"),
            F.round(F.max(speed_col), 2).alias("Speed_Max_kmh"),
            F.round(F.min(speed_col), 2).alias("Speed_Min_kmh"),
            F.round(F.coalesce(F.stddev_pop(speed_col), F.lit(0.0)), 2).alias("Speed_Std_kmh"),
            F.array_sort(F.collect_list(speed_col)).alias("_speed_arr"),
            F.round(F.avg(F.when(F.col(th_c) >= 98.0, 1.0).otherwise(0.0)) * 100.0, 2).alias("FullThrottle_Pct"),
            F.round(F.avg(th_c), 2).alias("Throttle_Mean_Pct"),
            th_trans_expr.alias("Throttle_Transitions"),
            F.sum(F.when(F.col(brk_c).cast("int") > 0, 1.0).otherwise(0.0)).alias("_brk_cnt"),
            brk_event_expr.alias("Braking_Events_Count"),
            decel_g_expr.alias("Peak_Decel_G"),
            accel_g_expr.alias("Peak_Accel_G"),
            mean_accel_expr.alias("Mean_Accel_mps2"),
            gear_change_expr.alias("Gear_Changes_Count"),
            upshift_expr.alias("Upshifts_Count"),
            downshift_expr.alias("Downshifts_Count"),
            corner_count_expr.alias("Corners_Count"),
            mean_apex_expr.alias("Mean_Apex_Speed_kmh"),
            min_apex_expr.alias("Min_Apex_Speed_kmh"),
            s1_expr.alias("Sector1_Duration_s"),
            s2_expr.alias("Sector2_Duration_s"),
            s3_expr.alias("Sector3_Duration_s"),
            F.count(F.lit(1)).cast(LongType()).alias("Sample_Count"),
            F.array_sort(F.collect_list("_dt")).alias("_dt_arr"),
        )
        .filter(F.col("Sample_Count") >= min_samples)
    )

    # 3. Exact Percentile Calculations matching NumPy linear interpolation
    def _interpolate_percentile(arr_col, n_col, q_val: float):
        idx = (n_col - 1.0) * q_val
        k = F.floor(idx)
        f = idx - k
        val_k = F.element_at(arr_col, (k + 1).cast("int"))
        val_k_next = F.element_at(arr_col, F.least(k + 2, n_col).cast("int"))
        return F.bround(val_k + f * (val_k_next - val_k), 2)

    with_percentiles = (
        base_agg.withColumn("Speed_P25_kmh", _interpolate_percentile(F.col("_speed_arr"), F.col("Sample_Count"), 0.25))
        .withColumn("Speed_Median_kmh", _interpolate_percentile(F.col("_speed_arr"), F.col("Sample_Count"), 0.50))
        .withColumn("Speed_P75_kmh", _interpolate_percentile(F.col("_speed_arr"), F.col("Sample_Count"), 0.75))
        .withColumn(
            "Braking_Duration_s",
            F.round(F.col("_brk_cnt") * (F.col("TelemetryDuration_s") / F.col("Sample_Count")), 3),
        )
        .withColumn(
            "Braking_Pct",
            F.round((F.col("_brk_cnt") / F.col("Sample_Count")) * 100.0, 2),
        )
    )

    # 4. Sampling Frequency from median dt
    n_dt = F.size("_dt_arr")
    idx_dt = (n_dt - 1.0) * 0.5
    k_dt = F.floor(idx_dt)
    f_dt = idx_dt - k_dt
    val_k_dt = F.element_at("_dt_arr", (k_dt + 1).cast("int"))
    val_k_next_dt = F.element_at("_dt_arr", F.least(k_dt + 2, n_dt).cast("int"))
    med_dt = val_k_dt + f_dt * (val_k_next_dt - val_k_dt)

    with_freq = with_percentiles.withColumn(
        "Sampling_Frequency_Hz",
        F.when(med_dt > 0.0, F.round(1.0 / med_dt, 1)).otherwise(0.0),
    )

    # 5. Modal Gear Selection (smallest gear on frequency tie)
    if "nGear" in tel_df.columns:
        gear_counts = (
            tel_df.filter(F.col("nGear").isNotNull())
            .groupBy("Driver", "LapNumber", "nGear")
            .agg(F.count(F.lit(1)).alias("_gear_freq"))
        )
        w_gear = Window.partitionBy("Driver", "LapNumber").orderBy(
            F.col("_gear_freq").desc(),
            F.col("nGear").asc(),
        )
        top_gear = (
            gear_counts.withColumn("_gear_rk", F.row_number().over(w_gear))
            .filter(F.col("_gear_rk") == 1)
            .select("Driver", "LapNumber", F.col("nGear").cast(LongType()).alias("Most_Used_Gear"))
        )
        with_gear = with_freq.join(top_gear, on=["Driver", "LapNumber"], how="left")
    else:
        with_gear = with_freq.withColumn("Most_Used_Gear", F.lit(0).cast(LongType()))

    # 6. Official LapTime Integration
    if laps_df is not None:
        lt_col = (
            "LapTimeSeconds"
            if "LapTimeSeconds" in laps_df.columns
            else ("LapTime" if "LapTime" in laps_df.columns else None)
        )
        if lt_col:
            clean_laps = laps_df.select(
                F.col("Driver").cast(StringType()),
                F.col("LapNumber").cast(LongType()),
                F.round(F.col(lt_col).cast(DoubleType()), 3).alias("_official_lap_time"),
            ).filter(F.col("_official_lap_time").isNotNull())

            with_laptime = (
                with_gear.join(clean_laps, on=["Driver", "LapNumber"], how="left")
                .withColumn("LapTime_s", F.coalesce(F.col("_official_lap_time"), F.col("TelemetryDuration_s")))
                .drop("_official_lap_time")
            )
        else:
            with_laptime = with_gear.withColumn("LapTime_s", F.col("TelemetryDuration_s"))
    else:
        with_laptime = with_gear.withColumn("LapTime_s", F.col("TelemetryDuration_s"))

    # Drop internal arrays and sort deterministically
    cleaned = with_laptime.drop("_speed_arr", "_dt_arr", "_brk_cnt")

    # Select all 34 canonical columns in the exact order of LAP_FEATURES_SCHEMA
    return cleaned.select([F.col(f.name).cast(f.dataType).alias(f.name) for f in LAP_FEATURES_SCHEMA]).orderBy(
        "Driver", "LapNumber"
    )

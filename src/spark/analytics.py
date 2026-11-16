"""
F1 Telemetry Intelligence - Apache Spark Advanced Telemetry Analytics
Milestone 7.3.3: Speed-Trap Extraction, Head-to-Head Spatial Comparison & Lap Performance Rankings
===================================================================================================

Provides distributed analytics algorithms matching Phase 6 SQL specifications:
1. extract_speed_traps: Peak speed telemetry point per driver on clean flying laps (Query 1).
2. compare_driver_head_to_head_spatial: High-resolution distance-binned telemetry comparison (Query 4).
3. rank_clean_flying_laps: Multi-tier window-function lap rankings and pace deficits (Query 1).
"""

from typing import List, Optional
import logging

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType, LongType, StringType

from src.spark.schemas import (
    HEAD_TO_HEAD_SPATIAL_SCHEMA,
    LAP_RANKING_SCHEMA,
    SPEED_TRAP_SCHEMA,
)

logger = logging.getLogger(__name__)


def extract_speed_traps(
    tel_df: DataFrame,
    laps_df: Optional[DataFrame] = None,
    drivers_df: Optional[DataFrame] = None,
    speed_col: str = "Speed",
    distance_col: Optional[str] = None,
    clean_flying_only: bool = True,
    target_classification: str = "COMPLETE_FLYING_LAP",
) -> DataFrame:
    """
    Identifies the maximum-speed telemetry point and associated vehicle state per driver.
    Matches SQL specification in sql/09_advanced_telemetry_analysis.sql (Query 1).

    Semantics:
    ----------
    - Filters to clean flying laps by default to avoid slipstreaming behind safety cars or pit entry deltas.
    - Joins with team metadata from laps_df or drivers_df.
    - Uses deterministic tie-breaking: highest Speed, then lowest LapNumber, then lowest Distance.
    - Produces exactly 1 row per driver matching SPEED_TRAP_SCHEMA.
    """
    d_col = distance_col or (
        "Distance_Corrected" if "Distance_Corrected" in tel_df.columns
        else ("Distance_Meter" if "Distance_Meter" in tel_df.columns
              else ("Distance" if "Distance" in tel_df.columns else "distance_m"))
    )
    th_col = (
        "Throttle_Clipped" if "Throttle_Clipped" in tel_df.columns
        else ("Throttle_Pct" if "Throttle_Pct" in tel_df.columns
              else ("Throttle" if "Throttle" in tel_df.columns else "throttle_pct"))
    )
    gear_col = "nGear" if "nGear" in tel_df.columns else ("Gear" if "Gear" in tel_df.columns else "gear")
    drs_col = "DRS" if "DRS" in tel_df.columns else ("drs" if "drs" in tel_df.columns else None)

    # 1. Filter cohort
    if clean_flying_only and "LapClassification" in tel_df.columns:
        filtered_tel = tel_df.filter(F.col("LapClassification") == target_classification)
    else:
        filtered_tel = tel_df

    # 2. Team resolution
    team_df = None
    if laps_df is not None and "Team" in laps_df.columns:
        team_df = laps_df.select(
            F.col("Driver").cast(StringType()),
            F.col("LapNumber").cast(LongType()),
            F.col("Team").cast(StringType()),
        ).dropDuplicates(["Driver", "LapNumber"])
        with_team = filtered_tel.join(team_df, on=["Driver", "LapNumber"], how="left")
    elif drivers_df is not None and ("team" in drivers_df.columns or "Team" in drivers_df.columns):
        t_col_name = "Team" if "Team" in drivers_df.columns else "team"
        d_col_name = "Driver" if "Driver" in drivers_df.columns else "driver_id"
        team_df = drivers_df.select(
            F.col(d_col_name).cast(StringType()).alias("Driver"),
            F.col(t_col_name).cast(StringType()).alias("Team"),
        ).dropDuplicates(["Driver"])
        with_team = filtered_tel.join(team_df, on="Driver", how="left")
    elif "Team" in filtered_tel.columns:
        with_team = filtered_tel
    else:
        with_team = filtered_tel.withColumn("Team", F.lit("Unknown"))

    # 3. Deterministic ranking per driver
    w_speed = Window.partitionBy("Driver").orderBy(
        F.col(speed_col).desc(),
        F.col("LapNumber").asc(),
        F.col(d_col).asc(),
    )

    ranked = with_team.withColumn("_speed_rk", F.row_number().over(w_speed)).filter(F.col("_speed_rk") == 1)

    # 4. Format output columns matching SPEED_TRAP_SCHEMA
    return (
        ranked.select(
            F.col("Driver").cast(StringType()),
            F.coalesce(F.col("Team"), F.lit("Unknown")).cast(StringType()).alias("Team"),
            F.col("LapNumber").cast(LongType()),
            F.round(F.col(d_col), 1).cast(DoubleType()).alias("TrapDistance_m"),
            F.round(F.col(speed_col), 2).cast(DoubleType()).alias("MaxSpeed_kmh"),
            F.coalesce(F.col(gear_col), F.lit(0)).cast(LongType()).alias("Gear"),
            F.coalesce(F.col(drs_col), F.lit(0)).cast(LongType()).alias("DRS"),
            F.round(F.col(th_col), 1).cast(DoubleType()).alias("Throttle_Pct"),
        )
        .orderBy(F.col("MaxSpeed_kmh").desc(), F.col("Driver").asc())
    )


def compare_driver_head_to_head_spatial(
    tel_df: DataFrame,
    laps_df: Optional[DataFrame] = None,
    driver1: str = "VER",
    driver2: str = "HAM",
    lap1: Optional[int] = None,
    lap2: Optional[int] = None,
    bin_size_m: float = 100.0,
    fastest_lap_only: bool = True,
    clean_flying_only: bool = True,
    target_classification: str = "COMPLETE_FLYING_LAP",
    distance_col: Optional[str] = None,
    limit: Optional[int] = None,
) -> DataFrame:
    """
    Computes spatial head-to-head telemetry comparison between two drivers.
    Matches SQL specification in sql/09_advanced_telemetry_analysis.sql (Query 4).

    Parameters:
    -----------
    tel_df: DataFrame containing continuous telemetry features.
    laps_df: Optional DataFrame with lap times and classifications.
    driver1, driver2: Driver three-letter acronyms (e.g. 'VER', 'HAM').
    lap1, lap2: Optional explicit lap numbers. If None and fastest_lap_only=True,
                automatically resolves to each driver's fastest clean flying lap.
    bin_size_m: Spatial slice width in meters (default: 100.0m).
    fastest_lap_only: Whether to restrict to each driver's single fastest lap.
                      If False, averages across all matching clean flying laps.
    clean_flying_only: Whether to filter strictly for clean flying laps.
    limit: Optional row limit (e.g. 40 to match SQL Query 4 limit).
    """
    if not driver1 or not driver2:
        raise ValueError("Both driver1 and driver2 must be non-empty strings.")

    d_col = distance_col or (
        "Distance_Corrected" if "Distance_Corrected" in tel_df.columns
        else ("Distance_Meter" if "Distance_Meter" in tel_df.columns
              else ("Distance" if "Distance" in tel_df.columns else "distance_m"))
    )
    th_col = (
        "Throttle_Clipped" if "Throttle_Clipped" in tel_df.columns
        else ("Throttle_Pct" if "Throttle_Pct" in tel_df.columns
              else ("Throttle" if "Throttle" in tel_df.columns
                    else ("throttle_pct" if "throttle_pct" in tel_df.columns else None)))
    )
    accel_col = (
        "Accel_Longitudinal_mps2" if "Accel_Longitudinal_mps2" in tel_df.columns
        else ("AccelerationX" if "AccelerationX" in tel_df.columns
              else ("Accel_Longitudinal" if "Accel_Longitudinal" in tel_df.columns
                    else ("accel_longitudinal_mps2" if "accel_longitudinal_mps2" in tel_df.columns else None)))
    )

    # Filter to requested drivers
    d_df = tel_df.filter(F.col("Driver").isin([driver1, driver2]))

    # Filter clean flying laps
    if clean_flying_only:
        if "LapClassification" in d_df.columns:
            d_df = d_df.filter(F.col("LapClassification") == target_classification)
        elif laps_df is not None and "LapClassification" in laps_df.columns:
            clean_laps = laps_df.filter(F.col("LapClassification") == target_classification).select(
                F.col("Driver").cast(StringType()),
                F.col("LapNumber").cast(LongType()),
            ).distinct()
            d_df = d_df.join(clean_laps, on=["Driver", "LapNumber"], how="inner")

    # Resolve lap for driver 1
    d1_df = d_df.filter(F.col("Driver") == driver1)
    if lap1 is not None:
        d1_df = d1_df.filter(F.col("LapNumber") == lap1)
    elif fastest_lap_only and laps_df is not None:
        # Determine fastest clean flying lap for driver1
        lt_col = "LapTimeSeconds" if "LapTimeSeconds" in laps_df.columns else "LapTime_s"
        if lt_col in laps_df.columns:
            fastest_l1 = (
                laps_df.filter((F.col("Driver") == driver1) & (F.col("LapClassification") == target_classification))
                .orderBy(F.col(lt_col).asc())
                .select("LapNumber")
                .first()
            )
            if fastest_l1:
                d1_df = d1_df.filter(F.col("LapNumber") == int(fastest_l1["LapNumber"]))

    # Resolve lap for driver 2
    d2_df = d_df.filter(F.col("Driver") == driver2)
    if lap2 is not None:
        d2_df = d2_df.filter(F.col("LapNumber") == lap2)
    elif fastest_lap_only and laps_df is not None:
        lt_col = "LapTimeSeconds" if "LapTimeSeconds" in laps_df.columns else "LapTime_s"
        if lt_col in laps_df.columns:
            fastest_l2 = (
                laps_df.filter((F.col("Driver") == driver2) & (F.col("LapClassification") == target_classification))
                .orderBy(F.col(lt_col).asc())
                .select("LapNumber")
                .first()
            )
            if fastest_l2:
                d2_df = d2_df.filter(F.col("LapNumber") == int(fastest_l2["LapNumber"]))

    # Spatial binning
    slice_expr = (F.floor(F.col(d_col) / bin_size_m) * bin_size_m).cast(DoubleType()).alias("DistanceSlice_m")

    # Aggregations
    th1_expr = F.avg(th_col).alias("_th1") if th_col else F.lit(0.0).alias("_th1")
    a1_expr = F.avg(accel_col).alias("_a1") if accel_col else F.lit(0.0).alias("_a1")

    th2_expr = F.avg(th_col).alias("_th2") if th_col else F.lit(0.0).alias("_th2")
    a2_expr = F.avg(accel_col).alias("_a2") if accel_col else F.lit(0.0).alias("_a2")

    # Aggregate Driver 1 by spatial bin
    d1_bins = (
        d1_df.groupBy(slice_expr)
        .agg(
            F.avg("Speed").alias("_v1"),
            th1_expr,
            a1_expr,
        )
    )

    # Aggregate Driver 2 by spatial bin
    d2_bins = (
        d2_df.groupBy(slice_expr)
        .agg(
            F.avg("Speed").alias("_v2"),
            th2_expr,
            a2_expr,
        )
    )

    # Join on DistanceSlice_m (inner join avoids joining unmatched distances)
    joined = d1_bins.join(d2_bins, on="DistanceSlice_m", how="inner")

    res = (
        joined.select(
            F.col("DistanceSlice_m"),
            F.round(F.col("_v1"), 2).cast(DoubleType()).alias("Driver1_Speed_kmh"),
            F.round(F.col("_v2"), 2).cast(DoubleType()).alias("Driver2_Speed_kmh"),
            F.round(F.col("_v1") - F.col("_v2"), 2).cast(DoubleType()).alias("Delta_Speed_kmh"),
            F.round(F.col("_th1"), 1).cast(DoubleType()).alias("Driver1_Throttle_Pct"),
            F.round(F.col("_th2"), 1).cast(DoubleType()).alias("Driver2_Throttle_Pct"),
            F.round(F.col("_th1") - F.col("_th2"), 1).cast(DoubleType()).alias("Delta_Throttle_Pct"),
            F.round(F.col("_a1"), 2).cast(DoubleType()).alias("Driver1_Accel_Long"),
            F.round(F.col("_a2"), 2).cast(DoubleType()).alias("Driver2_Accel_Long"),
            F.round(F.col("_a1") - F.col("_a2"), 2).cast(DoubleType()).alias("Delta_Accel_Long"),
        )
        .orderBy(F.col("DistanceSlice_m").asc())
    )

    if limit is not None:
        res = res.limit(limit)

    return res


def rank_clean_flying_laps(
    laps_df: DataFrame,
    drivers_df: Optional[DataFrame] = None,
    target_classification: str = "COMPLETE_FLYING_LAP",
) -> DataFrame:
    """
    Ranks clean flying laps using exact SQL window-function semantics.
    Matches SQL specification in sql/08_window_functions.sql (Query 1).

    Calculates:
    - session_lap_rank: RANK() OVER (ORDER BY lap_time_s ASC)
    - team_lap_rank: DENSE_RANK() OVER (PARTITION BY team ORDER BY lap_time_s ASC)
    - driver_personal_best_order: ROW_NUMBER() OVER (PARTITION BY driver_id ORDER BY lap_time_s ASC)
    - Deficit_to_Fastest_s: lap_time_s - session_best_lap_time
    - Pct_Deficit_to_Fastest: ((lap_time_s - session_best_lap_time) / session_best_lap_time) * 100.0
    """
    lt_col = "LapTimeSeconds" if "LapTimeSeconds" in laps_df.columns else "LapTime_s"

    # 1. Cohort Filtering
    cohort = laps_df.filter(F.col(lt_col).isNotNull() & (F.col(lt_col) > 0.0))
    if target_classification and "LapClassification" in cohort.columns:
        cohort = cohort.filter(F.col("LapClassification") == target_classification)

    # 2. Team resolution
    if "Team" in cohort.columns:
        with_team = cohort
    elif drivers_df is not None and ("team" in drivers_df.columns or "Team" in drivers_df.columns):
        t_col = "Team" if "Team" in drivers_df.columns else "team"
        d_col = "Driver" if "Driver" in drivers_df.columns else "driver_id"
        d_info = drivers_df.select(
            F.col(d_col).cast(StringType()).alias("Driver"),
            F.col(t_col).cast(StringType()).alias("Team"),
        ).dropDuplicates(["Driver"])
        with_team = cohort.join(d_info, on="Driver", how="left")
    else:
        with_team = cohort.withColumn("Team", F.lit("Unknown"))

    time_val = F.round(F.col(lt_col).cast(DoubleType()), 3).alias("LapTime_s")
    base = with_team.select(
        F.col("Driver").cast(StringType()),
        F.coalesce(F.col("Team"), F.lit("Unknown")).cast(StringType()).alias("Team"),
        F.col("LapNumber").cast(LongType()),
        time_val,
        F.col("LapClassification").cast(StringType()),
    )

    # 3. Window Specifications
    w_session = Window.orderBy(F.col("LapTime_s").asc())
    w_team = Window.partitionBy("Team").orderBy(F.col("LapTime_s").asc())
    w_driver = Window.partitionBy("Driver").orderBy(F.col("LapTime_s").asc(), F.col("LapNumber").asc())
    w_global = Window.partitionBy()

    fastest_time = F.min("LapTime_s").over(w_global)

    ranked = (
        base.withColumn("Session_Lap_Rank", F.rank().over(w_session))
        .withColumn("Team_Lap_Rank", F.dense_rank().over(w_team))
        .withColumn("Driver_Personal_Best_Order", F.row_number().over(w_driver))
        .withColumn("Deficit_to_Fastest_s", F.round(F.col("LapTime_s") - fastest_time, 3))
        .withColumn(
            "Pct_Deficit_to_Fastest",
            F.round(((F.col("LapTime_s") - fastest_time) / fastest_time) * 100.0, 3),
        )
    )

    return ranked.select([F.col(f.name).cast(f.dataType).alias(f.name) for f in LAP_RANKING_SCHEMA]).orderBy(
        F.col("Session_Lap_Rank").asc(),
        F.col("Driver").asc(),
        F.col("LapNumber").asc(),
    )

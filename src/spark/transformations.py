"""
F1 Telemetry Intelligence - Distributed Telemetry Transformations
Milestone 7.3: Distributed Telemetry Transformations (Deliverable 7.3.1 - Hardened)

Provides mathematically rigorous, distributed feature transformations and aggregations:
- Sample-to-sample spatial velocity derivative (dv/ds) with strict NULL semantics for
  first observation and zero/negative distance deltas (no arbitrary epsilon injection).
- Deterministic window ordering with secondary disambiguation for stationary distance plateaus.
- Strict separation between descriptive (centered) and predictive (trailing) rolling windows.
- Cumulative running extremes (unbounded preceding to current row).
- Clean lap regime filtering (strictly isolating COMPLETE_FLYING_LAP).
- Distributed lap-level telemetry aggregations with documented parity to Phase 6 definitions.
"""

from typing import Any, List, Optional
import logging

logger = logging.getLogger(__name__)

try:
    from pyspark.sql import DataFrame, Window
    import pyspark.sql.functions as F
    from pyspark.sql.types import (
        StructType,
        StructField,
        StringType,
        LongType,
        DoubleType,
    )
except ImportError:
    DataFrame = Window = F = Any
    StructType = StructField = StringType = LongType = DoubleType = Any


# Expected output schema for aggregate_driver_lap_telemetry
DRIVER_LAP_AGGREGATE_SCHEMA = StructType([
    StructField("Driver", StringType(), True),
    StructField("LapNumber", LongType(), True),
    StructField("LapClassification", StringType(), True),
    StructField("sample_count", LongType(), True),
    StructField("speed_mean_kmh", DoubleType(), True),
    StructField("speed_max_kmh", DoubleType(), True),
    StructField("speed_min_kmh", DoubleType(), True),
    StructField("speed_std_kmh", DoubleType(), True),
    StructField("full_throttle_pct", DoubleType(), True),
    StructField("braking_pct", DoubleType(), True),
    StructField("lap_distance_m", DoubleType(), True),
])


def _resolve_order_columns(
    df: DataFrame,
    distance_col: str = "Distance_Meter",
    order_col: Optional[str] = None,
    secondary_order_col: Optional[str] = None,
) -> List[Any]:
    """
    Build a deterministic ordering column list for window specifications.

    If order_col is provided explicitly, it is used as primary.
    Otherwise distance_col is primary.
    If secondary_order_col is provided (or if canonical timestamp columns SessionTime
    or Time exist in df.columns), it is appended as secondary order to resolve ties
    (such as the 152 stationary zero-distance observations) deterministically without
    inventing artificial indices.
    """
    primary = order_col or distance_col
    order_exprs = [F.col(primary).asc()]

    # Check for secondary ordering disambiguation
    sec = secondary_order_col
    if sec is None:
        if "SessionTime" in df.columns and primary != "SessionTime":
            sec = "SessionTime"
        elif "Time" in df.columns and primary != "Time":
            sec = "Time"
        elif "Date" in df.columns and primary != "Date":
            sec = "Date"

    if sec is not None and sec in df.columns and sec != primary:
        order_exprs.append(F.col(sec).asc())

    return order_exprs


def compute_spatial_derivatives(
    df: DataFrame,
    partition_cols: Optional[List[str]] = None,
    distance_col: str = "Distance_Meter",
    order_col: Optional[str] = None,
    secondary_order_col: Optional[str] = None,
    speed_col: str = "Speed",
) -> DataFrame:
    """
    Computes sample-to-sample distance delta (m), speed delta (km/h), and spatial rate of
    speed change dv/ds ((m/s)/m = s^-1).

    Scientific & Mathematical Specifications:
    -----------------------------------------
    Formula:
        dv_mps = (Speed_current - Speed_previous) / 3.6
        ds_m   = Distance_current - Distance_previous
        dv/ds  = dv_mps / ds_m

    Semantics:
    - First observation in each driver-lap partition: NULL (undefined lag).
    - Zero distance difference (ds == 0, e.g. stationary car on start grid): NULL (undefined derivative).
    - Negative distance difference (ds < 0): NULL (distance reversal).
    - Positive distance difference (ds > 0): evaluated normally as dv_mps / ds_m.
    - NEVER adds arbitrary epsilon values to distance differences.
    - Preserves all 152 known zero-distance plateau observations without deletion or modification.

    Distinction:
    - dv/ds is the spatial rate of speed change with respect to circuit distance (units: s^-1).
    - It is NOT longitudinal acceleration. Physical longitudinal acceleration requires multiplying
      by instantaneous velocity: a_long = v * (dv/ds) = dv/dt (units: m/s^2).
    """
    p_cols = partition_cols or ["Driver", "LapNumber"]
    order_exprs = _resolve_order_columns(
        df=df,
        distance_col=distance_col,
        order_col=order_col,
        secondary_order_col=secondary_order_col,
    )
    w = Window.partitionBy(*[F.col(c) for c in p_cols]).orderBy(*order_exprs)

    lag_dist = F.lag(F.col(distance_col), 1).over(w)
    lag_speed = F.lag(F.col(speed_col), 1).over(w)

    delta_dist = F.col(distance_col) - lag_dist
    delta_speed_kmh = F.col(speed_col) - lag_speed
    delta_speed_mps = delta_speed_kmh / 3.6

    # Strict mathematical NULL semantics
    dv_ds = (
        F.when(lag_dist.isNull(), F.lit(None).cast(DoubleType()))
        .when(delta_dist <= 0.0, F.lit(None).cast(DoubleType()))
        .otherwise(delta_speed_mps / delta_dist)
    )

    return (
        df.withColumn("delta_distance_m", delta_dist)
        .withColumn("delta_speed_kmh", delta_speed_kmh)
        .withColumn("spatial_speed_derivative_dv_ds", dv_ds)
    )


def compute_rolling_telemetry_windows(
    df: DataFrame,
    partition_cols: Optional[List[str]] = None,
    distance_col: str = "Distance_Meter",
    order_col: Optional[str] = None,
    secondary_order_col: Optional[str] = None,
    speed_col: str = "Speed",
    centered_half_width: int = 2,
    trailing_window_size: int = 5,
) -> DataFrame:
    """
    Computes rolling window statistics separated strictly into descriptive and predictive features.

    Architectural & Modeling Distinctions:
    --------------------------------------
    1. Descriptive Features (speed_desc_*):
       - Uses centered window: rowsBetween(-centered_half_width, centered_half_width).
       - Evaluates local trajectory smoothness across past, present, and future observations.
       - Strictly for retrospective post-hoc analysis, visualization, and human inspection.
       - NEVER use in predictive machine learning models due to forward-looking temporal leakage.

    2. Predictive Features (speed_pred_*):
       - Uses trailing window: rowsBetween(-(trailing_window_size - 1), 0).
       - Includes only current and previous observations (e.g. 5 samples total).
       - Contains ZERO future observations; strictly causal for real-time / streaming ML features.

    3. Progressive Lap Extremes (speed_running_*):
       - Uses cumulative window: rowsBetween(Window.unboundedPreceding, Window.currentRow).
       - Running maximum and minimum speed progressive up to current observation.
       - Contains ZERO future observations.

    Partitioning & Ordering:
    - Partitioned strictly by partition_cols (default: ["Driver", "LapNumber"]).
    - Zero boundary contamination between laps or drivers.
    - Deterministic ordering using secondary timestamp disambiguation when available.
    """
    p_cols = partition_cols or ["Driver", "LapNumber"]
    order_exprs = _resolve_order_columns(
        df=df,
        distance_col=distance_col,
        order_col=order_col,
        secondary_order_col=secondary_order_col,
    )

    # 1. Centered Window (Descriptive, -k to +k)
    w_centered = (
        Window.partitionBy(*[F.col(c) for c in p_cols])
        .orderBy(*order_exprs)
        .rowsBetween(-centered_half_width, centered_half_width)
    )

    # 2. Trailing Window (Predictive / Causal, -(N-1) to 0)
    w_trailing = (
        Window.partitionBy(*[F.col(c) for c in p_cols])
        .orderBy(*order_exprs)
        .rowsBetween(-(trailing_window_size - 1), 0)
    )

    # 3. Cumulative Window (Running progressive extremes)
    w_cumulative = (
        Window.partitionBy(*[F.col(c) for c in p_cols])
        .orderBy(*order_exprs)
        .rowsBetween(Window.unboundedPreceding, Window.currentRow)
    )

    # Valid observation count per window to govern null semantics:
    # - Count == 0 (entirely null window): stddev evaluates to NULL (not 0.0)
    # - Count == 1 (single valid value): stddev evaluates to 0.0 (zero dispersion)
    # - Count >= 2 (multiple valid values): stddev evaluates to sample standard deviation
    cnt_centered = F.count(F.col(speed_col)).over(w_centered)
    std_centered = (
        F.when(cnt_centered >= 2, F.stddev(F.col(speed_col)).over(w_centered))
        .when(cnt_centered == 1, F.lit(0.0))
        .otherwise(F.lit(None))
    )

    cnt_trailing = F.count(F.col(speed_col)).over(w_trailing)
    std_trailing = (
        F.when(cnt_trailing >= 2, F.stddev(F.col(speed_col)).over(w_trailing))
        .when(cnt_trailing == 1, F.lit(0.0))
        .otherwise(F.lit(None))
    )

    return (
        df.withColumn("speed_desc_rolling_mean_kmh", F.avg(F.col(speed_col)).over(w_centered))
        .withColumn("speed_desc_rolling_std_kmh", std_centered)
        .withColumn("speed_pred_rolling_mean_kmh", F.avg(F.col(speed_col)).over(w_trailing))
        .withColumn("speed_pred_rolling_std_kmh", std_trailing)
        .withColumn("speed_running_max_kmh", F.max(F.col(speed_col)).over(w_cumulative))
        .withColumn("speed_running_min_kmh", F.min(F.col(speed_col)).over(w_cumulative))
    )


def filter_clean_flying_laps(
    df: DataFrame,
    classification_col: str = "LapClassification",
) -> DataFrame:
    """
    Filters telemetry to include strictly COMPLETE_FLYING_LAP observations.

    Strict F1 Domain Constraints:
    - Comparison cohorts for driver performance benchmark MUST exclude:
      * VSC_AFFECTED_LAP (artificially depressed speeds under delta regimes)
      * FORMATION_LAP (non-racing tire warming)
      * IN_LAP / OUT_LAP (pit entry/exit deltas)
      * ABORTED / RED_FLAG laps
    - Preserves all original columns and the LapClassification field intact.
    """
    return df.filter(F.col(classification_col) == "COMPLETE_FLYING_LAP")


def aggregate_driver_lap_telemetry(
    df: DataFrame,
    clean_flying_only: bool = True,
    classification_col: str = "LapClassification",
    speed_col: str = "Speed",
    throttle_col: str = "Throttle",
    braking_col: str = "IsBraking",
    distance_col: str = "Distance_Meter",
) -> DataFrame:
    """
    Performs distributed lap-level aggregation grouped by (Driver, LapNumber, LapClassification).

    Parity & Specification Alignment with src/features/lap_features.py:
    -------------------------------------------------------------------
    - sample_count: count(1), matching len(grp) in Pandas.
    - speed_mean_kmh: avg(Speed), rounded to 2 decimals, matching np.mean(spd).
    - speed_max_kmh: max(Speed), matching np.max(spd).
    - speed_min_kmh: min(Speed), matching np.min(spd).
    - speed_std_kmh: stddev_pop(Speed), population standard deviation (ddof=0),
      matching np.std(spd, ddof=0) in lap_features.py (rounded to 2 decimals).
    - full_throttle_pct: Percentage of samples where Throttle >= 98.0%,
      matching np.mean(th_vals >= 98.0) * 100.0.
    - braking_pct: Percentage of samples where IsBraking > 0,
      matching np.mean(brk_vals > 0) * 100.0.
    - lap_distance_m: max(distance) - min(distance), matching d_vals[-1] - d_vals[0].
    """
    target_df = filter_clean_flying_laps(df, classification_col) if clean_flying_only else df

    agg_df = (
        target_df.groupBy("Driver", "LapNumber", classification_col)
        .agg(
            F.count(F.lit(1)).alias("sample_count"),
            F.round(F.avg(F.col(speed_col)), 2).alias("speed_mean_kmh"),
            F.round(F.max(F.col(speed_col)), 2).alias("speed_max_kmh"),
            F.round(F.min(F.col(speed_col)), 2).alias("speed_min_kmh"),
            F.round(F.coalesce(F.stddev_pop(F.col(speed_col)), F.lit(0.0)), 2).alias("speed_std_kmh"),
            F.round(F.avg(F.when(F.col(throttle_col) >= 98.0, 1.0).otherwise(0.0)) * 100.0, 2).alias("full_throttle_pct"),
            F.round(F.avg(F.when(F.col(braking_col) > 0, 1.0).otherwise(0.0)) * 100.0, 2).alias("braking_pct"),
            F.round(F.max(F.col(distance_col)) - F.min(F.col(distance_col)), 2).alias("lap_distance_m"),
        )
        .orderBy("Driver", "LapNumber")
    )

    return agg_df

"""
F1 Telemetry Intelligence: Historical Telemetry Replay Engine
Phase 8.2: Deterministic Historical Replay (Accelerated & Time-Based Modes)
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Set, Tuple, Union

import pandas as pd

from src.streaming.config import KafkaSettings
from src.streaming.producer import TelemetryProducer
from src.streaming.schemas import TelemetryEvent

logger = logging.getLogger(__name__)

DEFAULT_SOURCE_PATH = Path("data/processed/features/telemetry_features.parquet")


@dataclass
class ReplayReport:
    """Detailed telemetry replay execution and reconciliation metrics."""
    source_records: int = 0
    records_considered: int = 0
    published_records: int = 0
    rejected_records: int = 0
    failed_deliveries: int = 0
    in_flight_remaining: int = 0
    rejection_reasons: Dict[str, int] = field(default_factory=dict)
    drivers_replayed: List[str] = field(default_factory=list)
    start_time_utc: str = ""
    end_time_utc: str = ""
    duration_seconds: float = 0.0
    throughput_eps: float = 0.0  # Events per second
    replay_mode: str = "accelerated"
    speed_multiplier: float = 1.0

    @property
    def is_reconciled(self) -> bool:
        """Verify that all considered source records are accounted for."""
        accounted = self.published_records + self.rejected_records + self.failed_deliveries + self.in_flight_remaining
        return accounted == self.records_considered

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_records": self.source_records,
            "records_considered": self.records_considered,
            "published_records": self.published_records,
            "rejected_records": self.rejected_records,
            "failed_deliveries": self.failed_deliveries,
            "in_flight_remaining": self.in_flight_remaining,
            "is_reconciled": self.is_reconciled,
            "drivers_count": len(self.drivers_replayed),
            "drivers_replayed": self.drivers_replayed,
            "duration_seconds": round(self.duration_seconds, 3),
            "throughput_eps": round(self.throughput_eps, 1),
            "replay_mode": self.replay_mode,
            "speed_multiplier": self.speed_multiplier,
            "rejection_reasons": self.rejection_reasons,
        }


class HistoricalTelemetryReplay:
    """
    Replays canonical F1 telemetry features from Parquet into Apache Kafka.
    
    Guarantees deterministic event hashing, per-driver chronological ordering,
    and mathematical reconciliation between source rows and published records.
    """

    def __init__(
        self,
        source_path: Union[str, Path] = DEFAULT_SOURCE_PATH,
        producer: Optional[TelemetryProducer] = None,
        settings: Optional[KafkaSettings] = None,
    ) -> None:
        """
        Initialize replay engine with source dataset and producer instance.

        Parameters:
        -----------
        source_path : Union[str, Path]
            Path to verified telemetry_features.parquet.
        producer : Optional[TelemetryProducer]
            Active producer instance (created if None).
        settings : Optional[KafkaSettings]
            Kafka configuration settings.
        """
        self.source_path = Path(source_path)
        if not self.source_path.exists():
            raise FileNotFoundError(f"Canonical telemetry dataset not found at '{self.source_path}'")

        self.settings = settings or KafkaSettings()
        self.producer = producer or TelemetryProducer(settings=self.settings)
        self._stop_requested = False

    def stop(self) -> None:
        """Signal the replay engine to halt gracefully after in-flight records."""
        self._stop_requested = True
        logger.info("Graceful stop requested for HistoricalTelemetryReplay.")

    def load_dataset(
        self,
        drivers: Optional[List[str]] = None,
        max_records: Optional[int] = None,
    ) -> pd.DataFrame:
        """
        Load and chronologically order the canonical Parquet telemetry dataset.

        Parameters:
        -----------
        drivers : Optional[List[str]]
            Optional driver subset filter (e.g. ['VER', 'HAM']).
        max_records : Optional[int]
            Optional cap on loaded records for smoke testing.

        Returns:
        --------
        pd.DataFrame
            Sorted DataFrame ordered by (Driver, Date, LapNumber, Distance).
        """
        logger.info("Loading canonical telemetry dataset from %s...", self.source_path)
        df = pd.read_parquet(self.source_path)
        logger.info("Loaded %d rows and %d columns from source Parquet.", len(df), len(df.columns))

        # Filter by driver if requested
        if drivers:
            drivers_clean = [d.strip().upper() for d in drivers]
            df = df[df["Driver"].isin(drivers_clean)]
            logger.info("Filtered dataset to drivers %s: %d rows remaining.", drivers_clean, len(df))

        # Enforce chronological ordering within each driver
        # Primary sort: Date (UTC timestamp), LapNumber, Distance
        sort_cols = ["Date", "LapNumber", "Distance"]
        present_sort_cols = [c for c in sort_cols if c in df.columns]
        if present_sort_cols:
            df = df.sort_values(by=present_sort_cols, ascending=True)

        if max_records is not None and max_records > 0:
            df = df.iloc[:max_records]
            logger.info("Truncated dataset to max_records=%d.", len(df))

        return df

    def _convert_row_to_event(self, row: pd.Series, race_id: str) -> Tuple[Optional[TelemetryEvent], Optional[str]]:
        """
        Map a single Parquet series row to a validated TelemetryEvent contract.
        Returns (TelemetryEvent, None) on success or (None, rejection_reason) on validation error.
        """
        try:
            # Timestamp conversion (Date column)
            date_val = row["Date"]
            if pd.isna(date_val):
                return None, "missing_timestamp"
            
            if isinstance(date_val, pd.Timestamp):
                ts = date_val.to_pydatetime()
            elif isinstance(date_val, datetime):
                ts = date_val
            else:
                ts = pd.to_datetime(date_val).to_pydatetime()

            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            ts_str = ts.isoformat(timespec="microseconds")

            # Elapsed session time
            time_val = row["Time"]
            if isinstance(time_val, pd.Timedelta):
                time_sec = time_val.total_seconds()
            else:
                time_sec = float(time_val) if not pd.isna(time_val) else 0.0

            # Distance: clamp negligible negative boundary distances (-0.08m) to 0.0
            raw_dist = row["Distance"]
            dist_m = max(0.0, float(raw_dist)) if not pd.isna(raw_dist) else 0.0

            # Speed & Throttle
            speed_kmh = float(row["Speed"]) if not pd.isna(row["Speed"]) else 0.0
            throttle_pct = float(row["Throttle_Pct"]) if "Throttle_Pct" in row and not pd.isna(row["Throttle_Pct"]) else (
                float(row["Throttle"]) if not pd.isna(row["Throttle"]) else 0.0
            )

            # Brake state
            if "Brake_Int" in row and not pd.isna(row["Brake_Int"]):
                is_braking = 1 if int(row["Brake_Int"]) > 0 else 0
            elif "IsBraking" in row and not pd.isna(row["IsBraking"]):
                is_braking = 1 if bool(row["IsBraking"]) else 0
            elif "Brake" in row and not pd.isna(row["Brake"]):
                is_braking = 1 if bool(row["Brake"]) else 0
            else:
                is_braking = 0

            # RPM, Gear, DRS
            rpm = int(round(float(row["RPM"]))) if "RPM" in row and not pd.isna(row["RPM"]) else None
            gear = int(row["nGear"]) if "nGear" in row and not pd.isna(row["nGear"]) else None
            drs = int(row["DRS"]) if "DRS" in row and not pd.isna(row["DRS"]) else None

            # Spatial & Dynamics
            x_m = float(row["X_m"]) if "X_m" in row and not pd.isna(row["X_m"]) else None
            y_m = float(row["Y_m"]) if "Y_m" in row and not pd.isna(row["Y_m"]) else None
            accel_long = float(row["Accel_Longitudinal_mps2"]) if "Accel_Longitudinal_mps2" in row and not pd.isna(row["Accel_Longitudinal_mps2"]) else None
            g_long = float(row["G_Longitudinal"]) if "G_Longitudinal" in row and not pd.isna(row["G_Longitudinal"]) else None
            g_lat = float(row["G_Lateral"]) if "G_Lateral" in row and not pd.isna(row["G_Lateral"]) else None
            g_comb = float(row["G_Combined"]) if "G_Combined" in row and not pd.isna(row["G_Combined"]) else None
            lap_class = str(row["LapClassification"]) if "LapClassification" in row and not pd.isna(row["LapClassification"]) else "COMPLETE_FLYING_LAP"

            # Construct TelemetryEvent with deterministic event_id
            event = TelemetryEvent.create(
                race_id=race_id,
                driver_id=str(row["Driver"]).strip().upper(),
                lap_number=int(row["LapNumber"]),
                time_seconds=time_sec,
                distance_m=dist_m,
                speed_kmh=speed_kmh,
                throttle_pct=throttle_pct,
                timestamp=ts_str,
                rpm=rpm,
                gear=gear,
                is_braking=is_braking,
                drs=drs,
                lap_classification=lap_class,
                x_m=x_m,
                y_m=y_m,
                accel_longitudinal_mps2=accel_long,
                g_longitudinal=g_long,
                g_lateral=g_lat,
                g_combined=g_comb,
            )
            return event, None

        except ValueError as val_err:
            return None, f"value_error: {val_err}"
        except Exception as exc:
            return None, f"unexpected_error: {exc}"

    def run_replay(
        self,
        mode: str = "accelerated",
        speed_multiplier: float = 1.0,
        batch_size: int = 500,
        max_records: Optional[int] = None,
        drivers: Optional[List[str]] = None,
        race_id: str = "2024_abu_dhabi",
        progress_interval: int = 5000,
    ) -> ReplayReport:
        """
        Execute telemetry replay pipeline against Kafka.

        Parameters:
        -----------
        mode : str
            'accelerated' (max throughput) or 'realtime' (relative time spacing).
        speed_multiplier : float
            Simulation speed factor in 'realtime' mode (e.g. 10.0 = 10x faster).
        batch_size : int
            Number of events enqueued before checking buffer poll.
        max_records : Optional[int]
            Cap on total records replayed.
        drivers : Optional[List[str]]
            Optional filter for driver subset.
        race_id : str
            Canonical Grand Prix session ID.
        progress_interval : int
            Log progress every N records.

        Returns:
        --------
        ReplayReport
            Complete delivery and reconciliation audit report.
        """
        self._stop_requested = False
        start_wall_time = time.time()
        start_utc_str = datetime.now(timezone.utc).isoformat()

        df = self.load_dataset(drivers=drivers, max_records=max_records)
        total_source_records = len(df)
        unique_drivers = sorted(df["Driver"].unique().tolist()) if "Driver" in df.columns else []

        report = ReplayReport(
            source_records=total_source_records,
            records_considered=total_source_records,
            drivers_replayed=unique_drivers,
            start_time_utc=start_utc_str,
            replay_mode=mode,
            speed_multiplier=speed_multiplier,
        )

        logger.info(
            "Starting HistoricalTelemetryReplay: mode=%s, speed=%.1fx, records=%d, batch_size=%d, drivers=%d",
            mode,
            speed_multiplier,
            total_source_records,
            batch_size,
            len(unique_drivers),
        )

        batch: List[TelemetryEvent] = []
        last_event_time_by_driver: Dict[str, float] = {}
        last_wall_time_by_driver: Dict[str, float] = {}

        for idx, (_, row) in enumerate(df.iterrows(), start=1):
            if self._stop_requested:
                logger.warning("Replay halted by user interrupt at record %d of %d.", idx, total_source_records)
                break

            event, rejection_reason = self._convert_row_to_event(row, race_id=race_id)
            if rejection_reason is not None:
                report.rejected_records += 1
                report.rejection_reasons[rejection_reason] = report.rejection_reasons.get(rejection_reason, 0) + 1
                continue

            # Time-based replay rate pacing
            if mode == "realtime" and speed_multiplier > 0:
                driver = event.driver_id
                current_event_sec = event.time_seconds
                now_wall = time.time()

                if driver in last_event_time_by_driver:
                    sim_delta = current_event_sec - last_event_time_by_driver[driver]
                    if sim_delta > 0:
                        target_delay = sim_delta / speed_multiplier
                        actual_delay = now_wall - last_wall_time_by_driver[driver]
                        sleep_needed = target_delay - actual_delay
                        if sleep_needed > 0.001:
                            time.sleep(min(sleep_needed, 1.0))  # Cap single sleep to 1s

                last_event_time_by_driver[driver] = current_event_sec
                last_wall_time_by_driver[driver] = time.time()

            # Enqueue event
            batch.append(event)
            if len(batch) >= batch_size:
                self.producer.publish_batch(batch, poll_per_batch=0.01)
                report.published_records += len(batch)
                batch = []

            if idx % progress_interval == 0 or idx == total_source_records:
                elapsed = max(0.001, time.time() - start_wall_time)
                current_eps = report.published_records / elapsed
                logger.info(
                    "Replay Progress: %d/%d (%.1f%%) | Published: %d | Rejected: %d | Throughput: %.1f eps",
                    idx,
                    total_source_records,
                    (idx / total_source_records) * 100.0,
                    report.published_records,
                    report.rejected_records,
                    current_eps,
                )

        # Flush remaining partial batch
        if batch:
            self.producer.publish_batch(batch, poll_per_batch=0.05)
            report.published_records += len(batch)
            batch = []

        # Flush producer queue to ensure all in-flight messages are acknowledged by the broker
        logger.info("Flushing producer buffer for final delivery reconciliation...")
        remaining = self.producer.flush(timeout=60.0)
        report.in_flight_remaining = remaining

        # Final delivery accounting from producer metrics
        producer_metrics = self.producer.get_metrics()
        report.failed_deliveries = producer_metrics.get("messages_failed", 0)

        end_wall_time = time.time()
        report.duration_seconds = max(0.001, end_wall_time - start_wall_time)
        report.end_time_utc = datetime.now(timezone.utc).isoformat()
        report.throughput_eps = report.published_records / report.duration_seconds

        logger.info(
            "Replay Complete: Published=%d, Rejected=%d, Failed=%d, Duration=%.2fs (%.1f eps), Reconciled=%s",
            report.published_records,
            report.rejected_records,
            report.failed_deliveries,
            report.duration_seconds,
            report.throughput_eps,
            report.is_reconciled,
        )

        return report

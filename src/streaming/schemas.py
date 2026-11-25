"""
F1 Telemetry Intelligence: Streaming Telemetry Event Contract
Phase 8: Kafka Event Schemas, Serialization & Type Auditing
"""

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, Optional, Union


@dataclass(frozen=True)
class TelemetryEvent:
    """
    Validated, immutable telemetry event contract representing a single high-frequency
    instantaneous observation emitted into the 'f1-telemetry' Kafka topic.
    
    Fields strictly align with canonical project datasets (telemetry_features.parquet,
    resampled_telemetry.parquet, and PostgreSQL telemetry_features).
    """
    # Deterministic Identity & Context
    event_id: str
    race_id: str
    driver_id: str
    lap_number: int
    time_seconds: float
    distance_m: float
    timestamp: str  # ISO 8601 UTC string (microsecond precision)

    # Core Vehicle Telemetry Channels
    speed_kmh: float
    throttle_pct: float
    rpm: Optional[int] = None
    gear: Optional[int] = None
    is_braking: int = 0
    drs: Optional[int] = None
    lap_classification: Optional[str] = "COMPLETE_FLYING_LAP"

    # Spatial Coordinates (Yas Marina circuit coordinates)
    x_m: Optional[float] = None
    y_m: Optional[float] = None

    # Vehicle Dynamics
    accel_longitudinal_mps2: Optional[float] = None
    g_longitudinal: Optional[float] = None
    g_lateral: Optional[float] = None
    g_combined: Optional[float] = None

    def __post_init__(self):
        """Validate required fields, types, and physical boundaries."""
        if not self.event_id or not self.event_id.strip():
            raise ValueError("TelemetryEvent event_id cannot be empty.")
            
        if not self.race_id or not self.race_id.strip():
            raise ValueError("TelemetryEvent race_id cannot be empty.")
            
        if not self.driver_id or not (2 <= len(self.driver_id.strip()) <= 4):
            raise ValueError(f"Invalid driver_id '{self.driver_id}'. Expected 3-letter code.")
            
        if self.lap_number < 1:
            raise ValueError(f"lap_number must be >= 1, got: {self.lap_number}")
            
        if self.time_seconds < 0.0:
            raise ValueError(f"time_seconds cannot be negative, got: {self.time_seconds}")
            
        if self.distance_m < 0.0:
            raise ValueError(f"distance_m cannot be negative, got: {self.distance_m}")
            
        if self.speed_kmh < 0.0 or self.speed_kmh > 450.0:
            raise ValueError(f"speed_kmh outside physical bounds [0, 450], got: {self.speed_kmh}")
            
        if not (0.0 <= self.throttle_pct <= 100.0):
            raise ValueError(f"throttle_pct outside physical bounds [0, 100], got: {self.throttle_pct}")
            
        if self.is_braking not in (0, 1):
            raise ValueError(f"is_braking must be binary (0 or 1), got: {self.is_braking}")
            
        if self.gear is not None and not (0 <= self.gear <= 8):
            raise ValueError(f"gear must be in range [0, 8], got: {self.gear}")

        if self.rpm is not None and (self.rpm < 0 or self.rpm > 25000):
            raise ValueError(f"rpm outside physical bounds [0, 25000], got: {self.rpm}")

        # Validate timestamp ISO format
        try:
            # Verify string parses cleanly into datetime
            _ = datetime.fromisoformat(self.timestamp.replace("Z", "+00:00"))
        except Exception as exc:
            raise ValueError(f"Invalid ISO 8601 timestamp string '{self.timestamp}': {exc}")

    @staticmethod
    def generate_deterministic_event_id(
        race_id: str,
        driver_id: str,
        lap_number: int,
        distance_m: float,
        time_seconds: float
    ) -> str:
        """
        Generate a unique, deterministic event identifier based on spatial-temporal coordinates.
        Ensures idempotent replay without duplicate event ingestion.
        """
        raw_key = f"{race_id}_{driver_id}_{lap_number}_{distance_m:.1f}_{time_seconds:.3f}"
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:16]

    @classmethod
    def create(
        cls,
        race_id: str,
        driver_id: str,
        lap_number: int,
        time_seconds: float,
        distance_m: float,
        speed_kmh: float,
        throttle_pct: float,
        timestamp: Optional[Union[str, datetime]] = None,
        event_id: Optional[str] = None,
        **kwargs: Any
    ) -> "TelemetryEvent":
        """
        Convenience factory to construct a validated TelemetryEvent, automatically
        generating deterministic event_id and standardized ISO UTC timestamp if omitted.
        """
        driver_id_norm = driver_id.strip().upper()
        if event_id is None:
            event_id = cls.generate_deterministic_event_id(
                race_id=race_id,
                driver_id=driver_id_norm,
                lap_number=lap_number,
                distance_m=distance_m,
                time_seconds=time_seconds
            )

        if timestamp is None:
            ts_str = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        elif isinstance(timestamp, datetime):
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            ts_str = timestamp.isoformat(timespec="microseconds")
        else:
            ts_str = str(timestamp)

        return cls(
            event_id=event_id,
            race_id=race_id,
            driver_id=driver_id_norm,
            lap_number=lap_number,
            time_seconds=float(time_seconds),
            distance_m=float(distance_m),
            timestamp=ts_str,
            speed_kmh=float(speed_kmh),
            throttle_pct=float(throttle_pct),
            **kwargs
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert TelemetryEvent to primitive dictionary suitable for serialization."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize TelemetryEvent to JSON string."""
        return json.dumps(self.to_dict())

    def to_bytes(self) -> bytes:
        """Encode JSON TelemetryEvent to UTF-8 bytes for Kafka message payload."""
        return self.to_json().encode("utf-8")

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TelemetryEvent":
        """Deserialize primitive dictionary into validated TelemetryEvent."""
        required = {"event_id", "race_id", "driver_id", "lap_number", "time_seconds", "distance_m", "timestamp", "speed_kmh", "throttle_pct"}
        missing = required - set(data.keys())
        if missing:
            raise ValueError(f"Missing required fields for TelemetryEvent: {missing}")

        return cls(
            event_id=str(data["event_id"]),
            race_id=str(data["race_id"]),
            driver_id=str(data["driver_id"]),
            lap_number=int(data["lap_number"]),
            time_seconds=float(data["time_seconds"]),
            distance_m=float(data["distance_m"]),
            timestamp=str(data["timestamp"]),
            speed_kmh=float(data["speed_kmh"]),
            throttle_pct=float(data["throttle_pct"]),
            rpm=int(data["rpm"]) if data.get("rpm") is not None else None,
            gear=int(data["gear"]) if data.get("gear") is not None else None,
            is_braking=int(data.get("is_braking", 0)),
            drs=int(data["drs"]) if data.get("drs") is not None else None,
            lap_classification=data.get("lap_classification"),
            x_m=float(data["x_m"]) if data.get("x_m") is not None else None,
            y_m=float(data["y_m"]) if data.get("y_m") is not None else None,
            accel_longitudinal_mps2=float(data["accel_longitudinal_mps2"]) if data.get("accel_longitudinal_mps2") is not None else None,
            g_longitudinal=float(data["g_longitudinal"]) if data.get("g_longitudinal") is not None else None,
            g_lateral=float(data["g_lateral"]) if data.get("g_lateral") is not None else None,
            g_combined=float(data["g_combined"]) if data.get("g_combined") is not None else None,
        )

    @classmethod
    def from_json(cls, json_str: Union[str, bytes]) -> "TelemetryEvent":
        """Deserialize JSON string or bytes into validated TelemetryEvent."""
        if isinstance(json_str, bytes):
            json_str = json_str.decode("utf-8")
        data = json.loads(json_str)
        return cls.from_dict(data)

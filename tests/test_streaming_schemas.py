"""
Unit Tests for Streaming Telemetry Event Schemas
Phase 8: Telemetry Event Contract & Serialization Verification
"""

import json
import unittest
from datetime import datetime, timezone
from src.streaming.schemas import TelemetryEvent


class TestStreamingSchemas(unittest.TestCase):
    """Unit tests validating TelemetryEvent validation, serialization, and roundtrip parity."""

    def setUp(self):
        self.valid_payload = {
            "event_id": "test_evt_001",
            "race_id": "2024_abu_dhabi",
            "driver_id": "VER",
            "lap_number": 4,
            "time_seconds": 89.123,
            "distance_m": 2450.5,
            "timestamp": "2024-12-08T13:45:30.123456Z",
            "speed_kmh": 315.6,
            "throttle_pct": 100.0,
            "rpm": 11500,
            "gear": 7,
            "is_braking": 0,
            "drs": 1,
            "lap_classification": "COMPLETE_FLYING_LAP",
            "x_m": 1250.4,
            "y_m": -840.2,
            "accel_longitudinal_mps2": 2.15,
            "g_longitudinal": 0.22,
            "g_lateral": 1.45,
            "g_combined": 1.47,
        }

    def test_01_valid_event_instantiation(self):
        """Verify TelemetryEvent constructs successfully with valid canonical fields."""
        event = TelemetryEvent.from_dict(self.valid_payload)
        self.assertEqual(event.event_id, "test_evt_001")
        self.assertEqual(event.race_id, "2024_abu_dhabi")
        self.assertEqual(event.driver_id, "VER")
        self.assertEqual(event.lap_number, 4)
        self.assertEqual(event.speed_kmh, 315.6)
        self.assertEqual(event.throttle_pct, 100.0)
        self.assertEqual(event.is_braking, 0)
        self.assertEqual(event.gear, 7)

    def test_02_factory_creation_with_deterministic_id(self):
        """Verify factory method creates deterministic event_id when omitted."""
        event1 = TelemetryEvent.create(
            race_id="2024_abu_dhabi",
            driver_id="ver",
            lap_number=4,
            time_seconds=89.123,
            distance_m=2450.5,
            speed_kmh=315.6,
            throttle_pct=100.0,
        )
        event2 = TelemetryEvent.create(
            race_id="2024_abu_dhabi",
            driver_id="VER",
            lap_number=4,
            time_seconds=89.123,
            distance_m=2450.5,
            speed_kmh=315.6,
            throttle_pct=100.0,
        )
        self.assertEqual(event1.event_id, event2.event_id)
        self.assertEqual(event1.driver_id, "VER")

    def test_03_json_serialization_and_roundtrip(self):
        """Verify complete JSON serialize-deserialize roundtrip retains mathematical equality."""
        original = TelemetryEvent.from_dict(self.valid_payload)
        json_str = original.to_json()
        restored = TelemetryEvent.from_json(json_str)
        self.assertEqual(original, restored)

        # Test UTF-8 bytes representation
        raw_bytes = original.to_bytes()
        self.assertIsInstance(raw_bytes, bytes)
        restored_from_bytes = TelemetryEvent.from_json(raw_bytes)
        self.assertEqual(original, restored_from_bytes)

    def test_04_missing_required_fields_raises_value_error(self):
        """Verify omission of mandatory canonical coordinates triggers ValueError."""
        required_keys = ["event_id", "race_id", "driver_id", "lap_number", "time_seconds", "distance_m", "timestamp", "speed_kmh", "throttle_pct"]
        for key in required_keys:
            bad_data = self.valid_payload.copy()
            del bad_data[key]
            with self.assertRaises(ValueError):
                TelemetryEvent.from_dict(bad_data)

    def test_05_invalid_numeric_bounds(self):
        """Verify out-of-boundary physics telemetry values are rejected."""
        # Negative speed
        bad = self.valid_payload.copy()
        bad["speed_kmh"] = -5.0
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)

        # Extreme speed
        bad = self.valid_payload.copy()
        bad["speed_kmh"] = 550.0
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)

        # Negative throttle
        bad = self.valid_payload.copy()
        bad["throttle_pct"] = -1.0
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)

        # Throttle > 100%
        bad = self.valid_payload.copy()
        bad["throttle_pct"] = 100.5
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)

        # Invalid gear
        bad = self.valid_payload.copy()
        bad["gear"] = 9
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)

        # Non-binary is_braking
        bad = self.valid_payload.copy()
        bad["is_braking"] = 2
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)

    def test_06_invalid_timestamp_string(self):
        """Verify malformed non-ISO timestamp string is rejected."""
        bad = self.valid_payload.copy()
        bad["timestamp"] = "invalid-date-string"
        with self.assertRaises(ValueError):
            TelemetryEvent.from_dict(bad)


if __name__ == "__main__":
    unittest.main()

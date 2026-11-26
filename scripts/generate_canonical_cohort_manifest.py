"""
generate_canonical_cohort_manifest.py
Generates machine-readable canonical cohort manifest for Phase 11.3 audit.
"""

import json
import datetime
import pathlib
import pandas as pd

WORKSPACE_ROOT = pathlib.Path(__file__).resolve().parent.parent
FEATURES_DIR = WORKSPACE_ROOT / "data" / "processed" / "features"
MANIFEST_PATH = WORKSPACE_ROOT / "data" / "processed" / "canonical_cohort_manifest.json"


def generate_manifest():
    lap_path = FEATURES_DIR / "lap_features.parquet"
    sector_path = FEATURES_DIR / "sector_features.parquet"
    telemetry_path = FEATURES_DIR / "telemetry_features.parquet"

    df_lap = pd.read_parquet(lap_path)
    df_sec = pd.read_parquet(sector_path)
    df_tel = pd.read_parquet(telemetry_path)

    clean_laps = df_lap[df_lap["LapClassification"] == "COMPLETE_FLYING_LAP"].copy()
    clean_sectors = df_sec[df_sec["LapClassification"] == "COMPLETE_FLYING_LAP"].copy()
    clean_tel = df_tel[df_tel["LapClassification"] == "COMPLETE_FLYING_LAP"].copy()

    eligible_drivers = sorted(clean_laps["Driver"].unique().tolist())
    eligible_lap_ids = [
        {"driver": row["Driver"], "lap_number": int(row["LapNumber"]), "lap_time_s": float(row["LapTime_s"])}
        for _, row in clean_laps.sort_values(by=["Driver", "LapNumber"]).iterrows()
    ]
    
    eligible_sector_ids = [
        {
            "driver": row["Driver"],
            "lap_number": int(row["LapNumber"]),
            "sector": int(row["Sector"]),
            "duration_s": float(row["SectorDuration_s"])
        }
        for _, row in clean_sectors.sort_values(by=["Driver", "LapNumber", "Sector"]).iterrows()
    ]

    lap_counts = df_lap["LapClassification"].value_counts().to_dict()
    sector_counts = df_sec["LapClassification"].value_counts().to_dict()
    tel_counts = df_tel["LapClassification"].value_counts().to_dict()

    expected_contract = {
        "total_race_laps": 96,
        "complete_flying_laps": 34,
        "unique_eligible_drivers": 18,
        "eligible_sectors": 102,
        "clean_telemetry_features": 23254,
        "dnf_or_retired": 1,
        "start_lap": 19,
        "vsc_affected_lap": 38,
        "pit_in_lap": 1,
        "pit_out_lap": 2,
        "invalid_or_incomplete_lap": 1
    }

    actual_contract = {
        "total_race_laps": len(df_lap),
        "complete_flying_laps": int(lap_counts.get("COMPLETE_FLYING_LAP", 0)),
        "unique_eligible_drivers": len(eligible_drivers),
        "eligible_sectors": int(sector_counts.get("COMPLETE_FLYING_LAP", 0)),
        "clean_telemetry_features": int(tel_counts.get("COMPLETE_FLYING_LAP", 0)),
        "dnf_or_retired": int(lap_counts.get("DNF_OR_RETIRED", 0)),
        "start_lap": int(lap_counts.get("START_LAP", 0)),
        "vsc_affected_lap": int(lap_counts.get("VSC_AFFECTED_LAP", 0)),
        "pit_in_lap": int(lap_counts.get("PIT_IN_LAP", 0)),
        "pit_out_lap": int(lap_counts.get("PIT_OUT_LAP", 0)),
        "invalid_or_incomplete_lap": int(lap_counts.get("INVALID_OR_INCOMPLETE_LAP", 0))
    }

    validation_matches = {k: (actual_contract[k] == expected_contract[k]) for k in expected_contract}
    all_passed = all(validation_matches.values())

    manifest = {
        "contract_title": "F1 Telemetry Intelligence Canonical Lap Cohort Contract",
        "race_id": "2024_abu_dhabi_gp",
        "circuit": "Yas Marina Circuit",
        "dataset_version": "2.0-canonical",
        "classification_policy_version": "2.0-canonical-hierarchical",
        "generation_timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "source_dataset_references": {
            "raw_race_laps": "data/raw/2024_abu_dhabi_race_laps.parquet",
            "lap_features": "data/processed/features/lap_features.parquet",
            "sector_features": "data/processed/features/sector_features.parquet",
            "telemetry_features": "data/processed/features/telemetry_features.parquet",
            "historical_backup_lap_features": "data/processed/features/lap_features_historical_v1.parquet",
            "historical_backup_sector_features": "data/processed/features/sector_features_historical_v1.parquet",
            "historical_backup_telemetry_features": "data/processed/features/telemetry_features_historical_v1.parquet",
            "historical_backup_classification": "data/processed/abu_dhabi_2024/lap_classification_historical_v1.csv"
        },
        "row_counts": {
            "laps_by_classification": {str(k): int(v) for k, v in lap_counts.items()},
            "sectors_by_classification": {str(k): int(v) for k, v in sector_counts.items()},
            "telemetry_by_classification": {str(k): int(v) for k, v in tel_counts.items()},
            "total_rows": {
                "lap_features": len(df_lap),
                "sector_features": len(df_sec),
                "telemetry_features": len(df_tel)
            }
        },
        "cohort_statistical_summary": {
            "clean_lap_time_mean_s": float(clean_laps["LapTime_s"].mean()),
            "clean_lap_time_std_s": float(clean_laps["LapTime_s"].std()),
            "clean_lap_time_min_s": float(clean_laps["LapTime_s"].min()),
            "clean_lap_time_max_s": float(clean_laps["LapTime_s"].max())
        },
        "eligible_driver_ids": eligible_drivers,
        "eligible_lap_identifiers": eligible_lap_ids,
        "eligible_sector_count": len(eligible_sector_ids),
        "validation_results": {
            "all_passed": all_passed,
            "checks": validation_matches,
            "expected_vs_actual": {
                k: {"expected": expected_contract[k], "actual": actual_contract[k]}
                for k in expected_contract
            }
        }
    }

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Canonical cohort manifest successfully written to: {MANIFEST_PATH}")
    print(f"All contract checks passed: {all_passed}")
    return manifest


if __name__ == "__main__":
    generate_manifest()

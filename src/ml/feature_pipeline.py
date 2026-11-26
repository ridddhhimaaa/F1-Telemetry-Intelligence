"""
Dedicated feature engineering and transformation pipeline for F1 Telemetry ML models.
Handles data preparation, scaling, feature selection, and train/test isolation.
"""

from typing import Tuple, List, Dict, Any, Optional
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler, RobustScaler


class TelemetryFeaturePipeline:
    """
    Constructs reproducible feature matrices for Anomaly Detection, Driver Clustering,
    and Lap Performance Prediction with strict leakage prevention.
    """

    def __init__(self):
        self.anomaly_features = [
            'Speed', 'RPM', 'nGear', 'Throttle', 'Brake',
            'AccelerationX', 'AccelerationY', 'AccelerationZ',
            'RelativeDistance', 'Speed_Delta_Rolling', 'Pedal_Overlap'
        ]
        self.clustering_features = [
            'Speed_Mean_kmh', 'Speed_Max_kmh', 'Speed_Std_kmh',
            'FullThrottle_Pct', 'Throttle_Mean_Pct', 'Braking_Pct',
            'Peak_Decel_G', 'Mean_Apex_Speed_kmh', 'Min_Apex_Speed_kmh',
            'Gear_Changes_Count'
        ]
        self.prediction_features = [
            'S1_Duration_s', 'S1_Speed_Mean_kmh', 'S1_Speed_Max_kmh',
            'S1_Speed_Min_kmh', 'S1_FullThrottle_Pct', 'S1_Throttle_Mean_Pct',
            'S1_Braking_Duration_s', 'S1_Peak_Decel_G', 'S1_Gear_Shifts_Count'
        ]

    def prepare_anomaly_features(
        self,
        telemetry_df: pd.DataFrame,
        lap_features_df: Optional[pd.DataFrame] = None,
        clean_only: bool = True
    ) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """
        Extracts high-frequency telemetry observation features and metadata.
        Computes local derivative features (rolling speed delta, pedal overlap).
        """
        df = telemetry_df.copy()

        # Optionally filter to complete flying laps for clean baseline training
        if clean_only and lap_features_df is not None:
            clean_keys = set(zip(
                lap_features_df[lap_features_df['LapClassification'] == 'COMPLETE_FLYING_LAP']['Driver'],
                lap_features_df[lap_features_df['LapClassification'] == 'COMPLETE_FLYING_LAP']['LapNumber'].astype(int)
            ))
            mask = [(d, int(lp)) in clean_keys for d, lp in zip(df['Driver'], df['LapNumber'])]
            df = df[mask].copy()

        # Sort temporally per driver and lap
        df = df.sort_values(by=['Driver', 'LapNumber', 'Distance']).reset_index(drop=True)

        # Derived dynamic features
        # 1. Rolling speed deviation (difference between point speed and local 5-sample rolling mean)
        grouped_speed = df.groupby(['Driver', 'LapNumber'])['Speed']
        rolling_speed = grouped_speed.transform(lambda s: s.rolling(window=5, min_periods=1, center=True).mean())
        df['Speed_Delta_Rolling'] = df['Speed'] - rolling_speed

        # 2. Pedal overlap anomaly indicator (driver applying both throttle and brake simultaneously)
        df['Pedal_Overlap'] = ((df['Throttle'] > 15.0) & (df['Brake'] > 15.0)).astype(float)

        # Feature matrix
        X = df[self.anomaly_features].fillna(0.0).copy()

        # Metadata reference matrix for flagged observation inspection
        metadata_cols = ['Driver', 'LapNumber', 'Distance', 'RelativeDistance', 'Time', 'SessionTime', 'Date']
        available_meta = [c for c in metadata_cols if c in df.columns]
        metadata = df[available_meta].copy()

        return X, metadata

    def prepare_clustering_features(
        self,
        lap_features_df: pd.DataFrame,
        clean_only: bool = True
    ) -> Tuple[pd.DataFrame, List[str]]:
        """
        Aggregates clean flying lap statistics into driver-level behavioral profiles.
        """
        df = lap_features_df.copy()
        if clean_only and 'LapClassification' in df.columns:
            df = df[df['LapClassification'] == 'COMPLETE_FLYING_LAP'].copy()

        # Aggregate driver metrics across clean flying laps
        available_features = [f for f in self.clustering_features if f in df.columns]
        driver_profiles = df.groupby('Driver')[available_features].mean().reset_index()

        # Keep driver ID as index
        driver_profiles = driver_profiles.set_index('Driver')
        return driver_profiles, available_features

    def prepare_prediction_features(
        self,
        sector_features_df: pd.DataFrame,
        lap_features_df: pd.DataFrame,
        clean_only: bool = True
    ) -> Tuple[pd.DataFrame, pd.Series, np.ndarray, pd.DataFrame]:
        """
        Constructs early-lap (Sector 1) feature matrix to predict full lap time.
        Strictly excludes any features from Sector 2, Sector 3, or full-lap totals.
        """
        # Filter to Sector 1 only
        s1 = sector_features_df[sector_features_df['Sector'] == 1].copy()

        # Rename to explicit S1 prefixes
        rename_map = {
            'SectorDuration_s': 'S1_Duration_s',
            'Speed_Mean_kmh': 'S1_Speed_Mean_kmh',
            'Speed_Max_kmh': 'S1_Speed_Max_kmh',
            'Speed_Min_kmh': 'S1_Speed_Min_kmh',
            'FullThrottle_Pct': 'S1_FullThrottle_Pct',
            'Throttle_Mean_Pct': 'S1_Throttle_Mean_Pct',
            'Braking_Duration_s': 'S1_Braking_Duration_s',
            'Peak_Decel_G': 'S1_Peak_Decel_G',
            'Gear_Shifts_Count': 'S1_Gear_Shifts_Count',
        }
        s1 = s1.rename(columns=rename_map)

        # Merge with target from lap_features
        join_keys = ['Driver', 'LapNumber']
        target_cols = ['Driver', 'LapNumber', 'LapTime_s']
        if 'LapClassification' in lap_features_df.columns:
            if 'LapClassification' in s1.columns:
                join_keys.append('LapClassification')
            target_cols.append('LapClassification')

        merged = pd.merge(s1, lap_features_df[target_cols], on=join_keys)

        if clean_only and 'LapClassification' in merged.columns:
            merged = merged[merged['LapClassification'] == 'COMPLETE_FLYING_LAP'].copy()

        merged = merged.dropna(subset=['LapTime_s']).reset_index(drop=True)

        available_features = [f for f in self.prediction_features if f in merged.columns]
        X = merged[available_features].copy()
        y = merged['LapTime_s'].copy()
        groups = merged['Driver'].values

        metadata_cols = ['Driver', 'LapNumber']
        if 'LapClassification' in merged.columns:
            metadata_cols.append('LapClassification')
        if 'S1_Duration_s' in merged.columns:
            metadata_cols.append('S1_Duration_s')
        metadata = merged[metadata_cols].copy()
        return X, y, groups, metadata

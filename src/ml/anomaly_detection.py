"""
Telemetry Anomaly Detection Module.
Implements Isolation Forest, Local Outlier Factor, and Statistical Baseline models.
"""

from typing import Dict, Any, List, Tuple, Optional
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.preprocessing import RobustScaler


class TelemetryAnomalyDetector:
    """
    Unsupervised multi-variate detector identifying atypical vehicle dynamics
    (e.g., sudden speed loss, pedal overlap, severe lockups, gear hesitation).
    """

    def __init__(
        self,
        algorithm: str = "isolation_forest",
        contamination: float = 0.03,
        random_state: int = 42
    ):
        self.algorithm = algorithm
        self.contamination = contamination
        self.random_state = random_state
        self.scaler = RobustScaler()
        self.model: Optional[Any] = None
        self.feature_names: List[str] = []

    def fit(self, X: pd.DataFrame) -> "TelemetryAnomalyDetector":
        self.feature_names = list(X.columns)
        X_scaled = self.scaler.fit_transform(X)

        if self.algorithm == "isolation_forest":
            self.model = IsolationForest(
                contamination=self.contamination,
                random_state=self.random_state,
                n_estimators=100,
                max_samples="auto",
                n_jobs=-1
            )
            self.model.fit(X_scaled)
        elif self.algorithm == "local_outlier_factor":
            self.model = LocalOutlierFactor(
                n_neighbors=20,
                contamination=self.contamination,
                novelty=True,
                n_jobs=-1
            )
            self.model.fit(X_scaled)
        elif self.algorithm == "statistical_baseline":
            # Baseline: Mean absolute deviation per feature
            self.model = {
                "medians": np.median(X_scaled, axis=0),
                "iqr": np.percentile(X_scaled, 75, axis=0) - np.percentile(X_scaled, 25, axis=0) + 1e-6
            }
        else:
            raise ValueError(f"Unknown anomaly detection algorithm: {self.algorithm}")

        return self

    def score_samples(self, X: pd.DataFrame) -> np.ndarray:
        """
        Computes anomaly score: lower values indicate more abnormal observations.
        """
        if self.model is None:
            raise ValueError("Model has not been fitted yet.")

        X_scaled = self.scaler.transform(X[self.feature_names])

        if self.algorithm == "isolation_forest":
            return self.model.decision_function(X_scaled)
        elif self.algorithm == "local_outlier_factor":
            return self.model.decision_function(X_scaled)
        elif self.algorithm == "statistical_baseline":
            # Negative sum of standardized deviations from median
            diffs = np.abs(X_scaled - self.model["medians"]) / self.model["iqr"]
            return -np.mean(diffs, axis=1)

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        """
        Returns -1 for outliers, 1 for inliers.
        """
        scores = self.score_samples(X)
        threshold = np.percentile(scores, self.contamination * 100)
        return np.where(scores <= threshold, -1, 1)

    def get_flagged_anomalies(
        self,
        X: pd.DataFrame,
        metadata: pd.DataFrame,
        top_n: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Extracts and explains the top flagged anomalous events.
        """
        scores = self.score_samples(X)
        preds = self.predict(X)
        X_scaled = self.scaler.transform(X[self.feature_names])

        results_df = metadata.copy()
        results_df['anomaly_score'] = scores
        results_df['is_anomaly'] = preds == -1

        # Sort by most severe anomaly score (most negative)
        anomalies_df = results_df[results_df['is_anomaly']].sort_values(by='anomaly_score').head(top_n)

        flagged_list = []
        for idx in anomalies_df.index:
            row_meta = results_df.loc[idx]
            row_feat = X.loc[idx]
            row_scaled = X_scaled[X.index.get_loc(idx)]

            # Determine top contributing features by absolute standardized distance
            feat_deviations = np.abs(row_scaled)
            top_feat_idx = np.argsort(feat_deviations)[::-1][:3]
            contributions = [
                {
                    "feature": self.feature_names[i],
                    "value": float(row_feat[self.feature_names[i]]),
                    "deviation_z": float(feat_deviations[i])
                }
                for i in top_feat_idx
            ]

            flagged_list.append({
                "driver": str(row_meta.get("Driver", "UNK")),
                "lap_number": int(row_meta.get("LapNumber", 0)),
                "distance_m": float(row_meta.get("Distance", 0.0)),
                "relative_distance": float(row_meta.get("RelativeDistance", 0.0)),
                "session_time": str(row_meta.get("SessionTime", "")),
                "anomaly_score": float(row_meta["anomaly_score"]),
                "speed_kmh": float(row_feat.get("Speed", 0.0)),
                "throttle_pct": float(row_feat.get("Throttle", 0.0)),
                "brake_pct": float(row_feat.get("Brake", 0.0)),
                "top_contributing_factors": contributions,
                "suspected_cause": self._infer_anomaly_cause(row_feat)
            })

        return flagged_list

    def _infer_anomaly_cause(self, feat_row: pd.Series) -> str:
        """Rule-assisted heuristic interpretation of the anomaly vector."""
        if feat_row.get("Pedal_Overlap", 0) > 0.5:
            return "Simultaneous heavy throttle and brake engagement (pedal overlap)"
        if feat_row.get("Speed_Delta_Rolling", 0) < -25.0:
            return "Severe sudden deceleration / lockup / micro-lift"
        if feat_row.get("Speed", 0) < 60.0 and feat_row.get("RelativeDistance", 0) > 0.1:
            return "Atypical low vehicle velocity on circuit section"
        if abs(feat_row.get("AccelerationY", 0)) > 40.0:
            return "Extreme lateral g-load spike / curb strike / snap oversteer"
        return "Multivariate dynamic deviation from racing envelope"

    def evaluate_contamination_sensitivity(
        self,
        X: pd.DataFrame,
        contaminations: Optional[List[float]] = None
    ) -> Dict[str, Any]:
        """
        Evaluates anomaly score cutoff thresholds and flagged event counts
        across varying contamination assumptions (e.g. 1%, 3%, 5%).
        """
        if self.model is None:
            raise ValueError("Model has not been fitted yet.")

        if contaminations is None:
            contaminations = [0.01, 0.02, 0.03, 0.05, 0.10]

        scores = self.score_samples(X)
        results = {}
        for c in contaminations:
            thresh = float(np.percentile(scores, c * 100))
            flagged = int(np.sum(scores <= thresh))
            results[f"{int(c * 100)}%"] = {
                "contamination": c,
                "score_threshold": round(thresh, 4),
                "flagged_count": flagged,
                "percentage_flagged": round((flagged / len(scores)) * 100, 2)
            }
        return results

    def analyze_spatial_distribution(
        self,
        flagged_anomalies: List[Dict[str, Any]],
        circuit_length_m: float = 5281.0
    ) -> Dict[str, Any]:
        """
        Analyzes track spatial clustering of flagged anomalous events.
         Yas Marina Circuit landmark zones:
         - Sector 1: 0m - 1800m (Turns 1-5, hairpin approach)
         - Sector 2: 1800m - 3400m (Long straight, chicane Turns 6-7, back straight, Turn 9)
         - Sector 3: 3400m - 5281m (Hotel section, marina complex Turns 10-16)
        """
        sector_counts = {"Sector 1": 0, "Sector 2": 0, "Sector 3": 0}
        corner_zones = {
            "Turn 1-5 (Sector 1)": 0,
            "Turn 5-7 Chicane & Hairpin": 0,
            "Long Back Straight (Turn 8-9)": 0,
            "Hotel & Marina Complex (Turn 10-16)": 0
        }

        for a in flagged_anomalies:
            dist = a.get("distance_m", 0.0)
            if dist < 1800.0:
                sector_counts["Sector 1"] += 1
                if dist < 1200.0:
                    corner_zones["Turn 1-5 (Sector 1)"] += 1
                else:
                    corner_zones["Turn 5-7 Chicane & Hairpin"] += 1
            elif dist < 3400.0:
                sector_counts["Sector 2"] += 1
                if dist < 2400.0:
                    corner_zones["Turn 5-7 Chicane & Hairpin"] += 1
                else:
                    corner_zones["Long Back Straight (Turn 8-9)"] += 1
            else:
                sector_counts["Sector 3"] += 1
                corner_zones["Hotel & Marina Complex (Turn 10-16)"] += 1

        return {
            "total_analyzed": len(flagged_anomalies),
            "by_sector": sector_counts,
            "by_zone": corner_zones
        }

    def analyze_driver_lap_frequencies(
        self,
        flagged_anomalies: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calculates frequency of flagged events by driver and by lap number."""
        driver_freq: Dict[str, int] = {}
        lap_freq: Dict[int, int] = {}

        for a in flagged_anomalies:
            d = a.get("driver", "UNK")
            lp = a.get("lap_number", 0)
            driver_freq[d] = driver_freq.get(d, 0) + 1
            lap_freq[lp] = lap_freq.get(lp, 0) + 1

        return {
            "driver_frequency": dict(sorted(driver_freq.items(), key=lambda x: x[1], reverse=True)),
            "lap_frequency": dict(sorted(lap_freq.items(), key=lambda x: x[0]))
        }


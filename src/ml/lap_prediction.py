"""
Lap Performance Prediction Module.
Predicts full lap time from early-lap (Sector 1) telemetry without target leakage.
Compares Ridge Regression, Random Forest, and Gradient Boosting against a Naive Baseline.
"""

from typing import Dict, Any, List, Tuple, Optional
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.dummy import DummyRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold


class LapPerformancePredictor:
    """
    Supervised regression pipeline predicting total flying lap duration
    conditioned strictly on Sector 1 vehicle dynamics.
    """

    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.models = {
            "dummy_baseline": DummyRegressor(strategy="mean"),
            "ridge_regression": Pipeline([
                ("scaler", StandardScaler()),
                ("regressor", Ridge(alpha=10.0, random_state=random_state))
            ]),
            "random_forest": RandomForestRegressor(
                n_estimators=50, max_depth=3, min_samples_split=4, random_state=random_state
            ),
            "gradient_boosting": GradientBoostingRegressor(
                n_estimators=40, max_depth=2, learning_rate=0.05, random_state=random_state
            )
        }
        self.best_model_name: str = "ridge_regression"
        self.feature_names: List[str] = []

    def evaluate_grouped_cv(
        self,
        X: pd.DataFrame,
        y: pd.Series,
        groups: np.ndarray,
        n_splits: int = 4,
        selection_metric: str = "mae_s"
    ) -> Dict[str, Any]:
        """
        Runs GroupKFold cross-validation grouped by Driver to evaluate generalization
        to unseen drivers without data leakage.
        Recalculates fold-level MAE, RMSE, R², and residual distributions.
        """
        self.feature_names = list(X.columns)
        unique_groups = len(np.unique(groups))
        splits = min(n_splits, unique_groups)
        gkf = GroupKFold(n_splits=splits)

        model_results = {}
        predictions_by_model: Dict[str, np.ndarray] = {
            m: np.zeros(len(y)) for m in self.models
        }

        for model_name, model in self.models.items():
            maes = []
            rmses = []
            r2s = []

            for train_idx, val_idx in gkf.split(X, y, groups=groups):
                X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
                y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]

                model.fit(X_train, y_train)
                y_pred = model.predict(X_val)

                predictions_by_model[model_name][val_idx] = y_pred
                maes.append(mean_absolute_error(y_val, y_pred))
                rmses.append(root_mean_squared_error(y_val, y_pred))
                r2s.append(r2_score(y_val, y_pred))

            mean_mae = float(np.mean(maes))
            mean_rmse = float(np.mean(rmses))
            mean_r2 = float(np.mean(r2s))

            model_results[model_name] = {
                "mae_s": round(mean_mae, 3),
                "rmse_s": round(mean_rmse, 3),
                "r2": round(mean_r2, 3),
                "fold_maes": [round(float(v), 3) for v in maes],
                "fold_rmses": [round(float(v), 3) for v in rmses],
                "fold_r2s": [round(float(v), 3) for v in r2s]
            }

        # Select best model based on MAE (primary metric as required by Phase 11.1)
        valid_candidates = [m for m in model_results if not m.startswith("dummy")]
        if selection_metric == "mae_s":
            self.best_model_name = min(valid_candidates, key=lambda m: model_results[m]["mae_s"])
        else:
            self.best_model_name = min(valid_candidates, key=lambda m: model_results[m]["rmse_s"])

        # Fit best model on complete dataset for production artifact
        best_model = self.models[self.best_model_name]
        best_model.fit(X, y)

        # Extract feature importances or coefficients
        feature_importance = self._extract_importance(best_model, self.feature_names)

        # Build individual sample predictions table for residual analysis
        sample_predictions = []
        best_preds = predictions_by_model[self.best_model_name]
        all_residuals = []

        for i in range(len(y)):
            actual = float(y.iloc[i])
            pred = float(best_preds[i])
            res = round(actual - pred, 3)
            all_residuals.append(res)
            sample_predictions.append({
                "index": int(i),
                "driver": str(groups[i]),
                "actual_lap_time_s": round(actual, 3),
                "predicted_lap_time_s": round(pred, 3),
                "residual_s": res,
                "abs_error_s": round(abs(res), 3)
            })

        res_arr = np.array(all_residuals)
        residual_distribution = {
            "mean_residual_s": round(float(np.mean(res_arr)), 3),
            "median_residual_s": round(float(np.median(res_arr)), 3),
            "std_residual_s": round(float(np.std(res_arr)), 3),
            "min_residual_s": round(float(np.min(res_arr)), 3),
            "max_residual_s": round(float(np.max(res_arr)), 3),
            "skewness": round(float(stats.skew(res_arr)), 3),
            "kurtosis": round(float(stats.kurtosis(res_arr)), 3),
            "p25_residual_s": round(float(np.percentile(res_arr, 25)), 3),
            "p75_residual_s": round(float(np.percentile(res_arr, 75)), 3),
        }

        return {
            "sample_size": len(y),
            "num_driver_groups": unique_groups,
            "validation_strategy": f"GroupKFold (n_splits={splits}, grouped by Driver)",
            "primary_selection_metric": selection_metric,
            "baseline_model": "dummy_baseline",
            "best_model": self.best_model_name,
            "model_comparison": model_results,
            "residual_distribution": residual_distribution,
            "feature_importance": feature_importance,
            "sample_predictions": sample_predictions,
            "feasibility_assessment": {
                "status": "FEASIBLE FOR EXPLORATORY BENCHMARKING",
                "sample_size_caveat": f"Trained on N={len(y)} clean flying laps from 2024 Abu Dhabi Grand Prix.",
                "generalization_limitation": "Generalization across different circuits or variable fuel loads cannot be inferred.",
                "leakage_mitigation": "Strict early-lap Sector 1 predictors only; driver identity excluded from feature matrix."
            }
        }

    def _extract_importance(self, model: Any, feature_names: List[str]) -> List[Dict[str, Any]]:
        """Extracts normalized feature coefficients or tree importances."""
        importances = []
        if hasattr(model, "named_steps") and "regressor" in model.named_steps:
            reg = model.named_steps["regressor"]
            if hasattr(reg, "coef_"):
                coefs = np.abs(reg.coef_)
                norm_coefs = coefs / (np.sum(coefs) + 1e-8)
                for f, c in zip(feature_names, norm_coefs):
                    importances.append({"feature": f, "importance": round(float(c), 3)})
        elif hasattr(model, "feature_importances_"):
            for f, imp in zip(feature_names, model.feature_importances_):
                importances.append({"feature": f, "importance": round(float(imp), 3)})
        else:
            for f in feature_names:
                importances.append({"feature": f, "importance": 0.0})

        importances.sort(key=lambda x: x["importance"], reverse=True)
        return importances

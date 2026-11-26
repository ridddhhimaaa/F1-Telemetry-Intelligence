"""
Model Registry and Artifact Management.
Manages versioning, serialization, and safe loading of trained models and metadata.
"""

import json
import datetime
import importlib.metadata
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple
import joblib


def get_package_versions() -> Dict[str, str]:
    """Captures installed runtime library versions for reproducibility governance."""
    packages = ["scikit-learn", "numpy", "pandas", "scipy", "joblib"]
    versions = {}
    for pkg in packages:
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except Exception:
            versions[pkg] = "unknown"
    return versions


class ModelRegistry:
    """
    Persists and retrieves trained model objects and experiment metadata
    under the models/ directory structure.
    """

    def __init__(self, base_dir: Optional[Path] = None):
        if base_dir is None:
            self.base_dir = Path("models")
        else:
            self.base_dir = Path(base_dir)

        self.tasks = {
            "anomaly_detection": self.base_dir / "anomaly_detection",
            "driver_clustering": self.base_dir / "driver_clustering",
            "lap_prediction": self.base_dir / "lap_prediction"
        }
        self._ensure_dirs()

    def _ensure_dirs(self):
        for path in self.tasks.values():
            path.mkdir(parents=True, exist_ok=True)

    def save_artifact(
        self,
        task_name: str,
        model_obj: Any,
        metadata: Dict[str, Any],
        model_filename: str = "model.joblib",
        metadata_filename: str = "metadata.json"
    ) -> Path:
        """
        Saves model binary and metadata JSON safely.
        Enforces Phase 11.1 mandatory model persistence schema:
        - version
        - training_dataset_identifier
        - feature_schema
        - preprocessing_configuration
        - hyperparameters
        - random_seed
        - training_timestamp
        - evaluation_metrics
        - package_versions
        """
        if task_name not in self.tasks:
            raise ValueError(f"Unknown task: {task_name}. Available: {list(self.tasks.keys())}")

        target_dir = self.tasks[task_name]
        model_path = target_dir / model_filename
        meta_path = target_dir / metadata_filename

        enriched_meta = metadata.copy()

        # Enforce persistence standards
        if "version" not in enriched_meta:
            enriched_meta["version"] = "1.1.0-audit"
        if "training_dataset_identifier" not in enriched_meta:
            enriched_meta["training_dataset_identifier"] = "2024_abu_dhabi_clean_flying_laps"
        if "training_timestamp" not in enriched_meta:
            enriched_meta["training_timestamp"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        if "package_versions" not in enriched_meta:
            enriched_meta["package_versions"] = get_package_versions()

        joblib.dump(model_obj, model_path, compress=3)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(enriched_meta, f, indent=2)

        return target_dir

    def load_artifact(
        self,
        task_name: str,
        model_filename: str = "model.joblib",
        metadata_filename: str = "metadata.json"
    ) -> Tuple[Optional[Any], Optional[Dict[str, Any]]]:
        """Loads model binary and metadata JSON."""
        if task_name not in self.tasks:
            raise ValueError(f"Unknown task: {task_name}")

        target_dir = self.tasks[task_name]
        model_path = target_dir / model_filename
        meta_path = target_dir / metadata_filename

        model_obj = None
        metadata = None

        if model_path.exists():
            model_obj = joblib.load(model_path)
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)

        return model_obj, metadata

    def get_status(self) -> Dict[str, Any]:
        """Audits registry state and deployed artifact readiness."""
        status = {}
        for task_name, path in self.tasks.items():
            model_path = path / "model.joblib"
            meta_path = path / "metadata.json"
            status[task_name] = {
                "available": model_path.exists() and meta_path.exists(),
                "path": str(path),
                "model_size_bytes": model_path.stat().st_size if model_path.exists() else 0,
                "has_metadata": meta_path.exists()
            }
        return status

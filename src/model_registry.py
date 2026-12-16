"""
Model Registry for AI Inventory Intelligence Platform.
Discovers and loads trained LightGBM models and evaluation artifacts.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
import pickle

try:
    import lightgbm as lgb
except ImportError:
    lgb = None

log = logging.getLogger("model_registry")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
FORECAST_DIR = ROOT / "data" / "processed" / "forecasting"


class ModelRegistry:
    """Registry for discovering, inspecting, and loading forecasting models."""

    def __init__(self, models_dir: Path = MODELS_DIR):
        self.models_dir = models_dir

    def list_models(self) -> List[Dict[str, Any]]:
        """List all available model artifacts and their metadata."""
        models = []
        if not self.models_dir.exists():
            return models

        for path in self.models_dir.glob("*.pkl"):
            stat = path.stat()
            models.append({
                "name": path.stem,
                "path": str(path),
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "modified": stat.st_mtime,
                "type": "lightgbm" if "lightgbm" in path.name else "generic"
            })

        # Also check booster files
        for path in self.models_dir.glob("*.txt"):
            stat = path.stat()
            models.append({
                "name": path.stem,
                "path": str(path),
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "modified": stat.st_mtime,
                "type": "lightgbm_booster"
            })

        return models

    def load_model(self, model_name: str) -> Any:
        """Load a pickled model by name."""
        path = self.models_dir / f"{model_name}.pkl"
        if not path.exists():
            # Try exact path
            path = Path(model_name)
            if not path.exists():
                raise FileNotFoundError(f"Model {model_name} not found in {self.models_dir}")

        with open(path, "rb") as f:
            return pickle.load(f)

    def load_quantile_models(self) -> Optional[Tuple[Any, Any, Any]]:
        """
        Load quantile booster models (P10, P50, P90) directly from .txt files.

        Returns tuple of (q10_booster, q50_booster, q90_booster) or None if not available.
        Loads via lightgbm.Booster (no pickle dependency on custom modules).
        """
        if lgb is None:
            log.warning("lightgbm not installed; cannot load quantile boosters")
            return None

        q10_path = self.models_dir / "quantile_lightgbm_window_2_q10_booster.txt"
        q50_path = self.models_dir / "quantile_lightgbm_window_2_q50_booster.txt"
        q90_path = self.models_dir / "quantile_lightgbm_window_2_q90_booster.txt"

        if not (q10_path.exists() and q50_path.exists() and q90_path.exists()):
            log.warning("One or more quantile booster files not found")
            return None

        try:
            q10 = lgb.Booster(model_file=str(q10_path))
            q50 = lgb.Booster(model_file=str(q50_path))
            q90 = lgb.Booster(model_file=str(q90_path))
            log.info(f"Loaded quantile boosters: Q10={q10.num_trees()} trees, Q50={q50.num_trees()} trees, Q90={q90.num_trees()} trees")
            return (q10, q50, q90)
        except Exception as e:
            log.error(f"Failed to load quantile boosters: {e}")
            return None

    def get_quantile_model_info(self) -> Dict[str, Any]:
        """Get metadata about quantile models without loading them."""
        q10_path = self.models_dir / "quantile_lightgbm_window_2_q10_booster.txt"
        q50_path = self.models_dir / "quantile_lightgbm_window_2_q50_booster.txt"
        q90_path = self.models_dir / "quantile_lightgbm_window_2_q90_booster.txt"

        info = {
            "available": q10_path.exists() and q50_path.exists() and q90_path.exists(),
            "files": {
                "q10": str(q10_path) if q10_path.exists() else None,
                "q50": str(q50_path) if q50_path.exists() else None,
                "q90": str(q90_path) if q90_path.exists() else None,
            },
            "tree_counts": {},
            "feature_names": [],
        }

        if lgb and info["available"]:
            try:
                q10 = lgb.Booster(model_file=str(q10_path))
                q50 = lgb.Booster(model_file=str(q50_path))
                q90 = lgb.Booster(model_file=str(q90_path))
                info["tree_counts"] = {
                    "q10": q10.num_trees(),
                    "q50": q50.num_trees(),
                    "q90": q90.num_trees(),
                }
                info["feature_names"] = q10.feature_name()
                info["n_features"] = len(info["feature_names"])
            except Exception as e:
                log.error(f"Error reading quantile model metadata: {e}")

        return info

    def get_model_metadata(self) -> Dict[str, Any]:
        """Summary of active model suite."""
        models = self.list_models()
        quantile_info = self.get_quantile_model_info()
        return {
            "total_models": len(models),
            "models": models,
            "models_dir": str(self.models_dir),
            "quantile_models": quantile_info
        }


# Global registry helper
_registry_instance: Optional[ModelRegistry] = None
_registry_lock = threading.Lock()

def get_model_registry() -> ModelRegistry:
    global _registry_instance
    if _registry_instance is None:
        with _registry_lock:
            if _registry_instance is None:  # Double-checked locking
                _registry_instance = ModelRegistry()
    return _registry_instance

"""
Centralized Configuration Module for AI Inventory Intelligence Platform.

Provides a single source of truth for all configuration including:
- Policy parameters from config/policy.yaml
- File paths
- Environment-dependent settings
- Application constants
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional
import yaml

log = logging.getLogger("config")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

# Project root
ROOT = Path(__file__).resolve().parent.parent

# Data directories
DATA_DIR = ROOT / "data" / "processed" / "forecasting"
RAW_DIR = ROOT / "data" / "raw"
SUPPLIER_DATA_DIR = ROOT / "data" / "processed" / "supplier_intelligence"
MODELS_DIR = ROOT / "models"
CONFIG_DIR = ROOT / "config"

# Path definitions
PLAN_PARQUET_V2 = DATA_DIR / "stage5_inventory_plan_v2.parquet"
PLAN_PARQUET_V1 = DATA_DIR / "stage5_inventory_plan.parquet"
FORECAST_PARQUET = DATA_DIR / "stage4_forecasts_global_lightgbm_window2.parquet"
SALES_PARQUET = DATA_DIR / "sales_features_rebuilt.parquet"
ANALYTICS_DB = DATA_DIR / "inventory_analytics.duckdb"
SEGMENT_SUMMARY = DATA_DIR / "stage5_segment_summary_v2.csv"

# M5 raw data for historical actuals
M5_SALES_CSV = RAW_DIR / "sales_train_validation.csv.gz"
M5_CALENDAR_CSV = RAW_DIR / "calendar.csv"

# Supplier Intelligence paths
SUPPLIER_MASTER_PARQUET = SUPPLIER_DATA_DIR / "supplier_master.parquet"
SUPPLIER_ASSIGNMENTS_PARQUET = SUPPLIER_DATA_DIR / "supplier_assignments.parquet"
SUPPLIER_PERFORMANCE_PARQUET = SUPPLIER_DATA_DIR / "supplier_performance.parquet"
SUPPLIER_RISK_CLASSIFICATION_PARQUET = SUPPLIER_DATA_DIR / "supplier_risk_classification.parquet"

# Dashboard Summary paths (Candidate Phase 5)
SUMMARY_DIR = DATA_DIR.parent / "dashboard_summaries_candidate"
SUMMARY_ITEM_STORE_PATH = SUMMARY_DIR / "dashboard_item_store_summary.parquet"
SUMMARY_DAILY_FORECAST_PATH = SUMMARY_DIR / "dashboard_daily_forecast.parquet"
SUMMARY_SEGMENT_PATHS = [
    SUMMARY_DIR / "dashboard_segment_totals.parquet",
]


class ConfigError(Exception):
    """Raised when configuration is invalid or missing."""
    pass


class Config:
    """Centralized configuration manager."""

    _instance: Optional["Config"] = None
    _policy_cache: Optional[Dict[str, Any]] = None

    def __new__(cls) -> "Config":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, "_initialized"):
            return
        self._initialized = True
        self._policy_path = CONFIG_DIR / "policy.yaml"
        self._app_constants = {
            "memory_limit": "512MB",
            "threads": 2,
            "history_start_d": 1700,
            "history_end_d": 1913,
            "horizon_days": 28,
        }

    @property
    def policy_path(self) -> Path:
        return self._policy_path

    def load_policy(self, force_reload: bool = False) -> Dict[str, Any]:
        """
        Load policy configuration from YAML file.

        Args:
            force_reload: If True, bypass cache and reload from disk.

        Returns:
            Dictionary of policy parameters.

        Raises:
            ConfigError: If policy file is missing and no defaults available.
        """
        if self._policy_cache is not None and not force_reload:
            return self._policy_cache

        if self._policy_path.exists():
            try:
                with open(self._policy_path, "r") as f:
                    self._policy_cache = yaml.safe_load(f) or {}
                log.info(f"Loaded policy config from {self._policy_path}")
                return self._policy_cache
            except yaml.YAMLError as e:
                log.error(f"Failed to parse policy.yaml: {e}")
                raise ConfigError(f"Invalid YAML in policy config: {e}")
            except Exception as e:
                log.error(f"Failed to load policy config: {e}")
                raise ConfigError(f"Could not load policy config: {e}")

        # Return defaults if file doesn't exist
        log.warning(f"Policy file not found at {self._policy_path}, using defaults")
        self._policy_cache = self._get_default_policy()
        return self._policy_cache

    def _get_default_policy(self) -> Dict[str, Any]:
        """Return default policy configuration."""
        return {
            "critical_ids": [],
            "supplier_availability": 0.95,
            "lead_time_days": 7,
            "review_period_days": 7,
            "service_level_regular": 0.95,
            "service_level_critical": 0.975,
            "intermittent_zero_rate_threshold": 0.5,
            "horizon_degradation_factor": 1.182,
            "ordering_cost": 50.0,
            "holding_cost_rate": 0.2,
            "unit_cost": 1.0,
            "seed": 42,
            "history_start_d": 1700,
            "history_end_d": 1913,
            "horizon_days": 28,
        }

    def get(self, key: str, default: Any = None) -> Any:
        """Get a single policy value with optional default."""
        policy = self.load_policy()
        return policy.get(key, default)

    def get_app_constant(self, key: str, default: Any = None) -> Any:
        """Get an application constant (not from policy.yaml)."""
        return self._app_constants.get(key, default)

    def validate_policy(self) -> Dict[str, Any]:
        """
        Validate policy configuration for required fields and sensible values.

        Returns:
            Dict with 'valid' (bool), 'errors' (list), 'warnings' (list).
        """
        policy = self.load_policy()
        errors = []
        warnings = []

        required_fields = [
            "lead_time_days",
            "review_period_days",
            "service_level_regular",
            "service_level_critical",
            "horizon_days",
        ]

        for field in required_fields:
            if field not in policy:
                errors.append(f"Missing required policy field: {field}")

        # Validate numeric ranges
        if "lead_time_days" in policy:
            lt = policy["lead_time_days"]
            if not isinstance(lt, (int, float)) or lt <= 0:
                errors.append("lead_time_days must be a positive number")

        if "service_level_regular" in policy:
            sl = policy["service_level_regular"]
            if not isinstance(sl, (int, float)) or not (0 < sl < 1):
                errors.append("service_level_regular must be between 0 and 1")

        if "service_level_critical" in policy:
            sl = policy["service_level_critical"]
            if not isinstance(sl, (int, float)) or not (0 < sl < 1):
                errors.append("service_level_critical must be between 0 and 1")

        if "horizon_days" in policy:
            hd = policy["horizon_days"]
            if not isinstance(hd, int) or hd <= 0:
                errors.append("horizon_days must be a positive integer")

        # Warnings for unusual values
        if policy.get("ordering_cost", 0) <= 0:
            warnings.append("ordering_cost is zero or negative - EOQ calculations may be affected")

        if policy.get("holding_cost_rate", 0) <= 0:
            warnings.append("holding_cost_rate is zero or negative - EOQ calculations may be affected")

        return {
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
        }

    def to_policy_config(self) -> "PolicyConfig":
        """Convert loaded policy to inventory_engine.PolicyConfig dataclass."""
        from src.inventory_engine import PolicyConfig
        policy = self.load_policy()
        return PolicyConfig(
            critical_ids=set(policy.get("critical_ids", [])),
            supplier_availability=policy.get("supplier_availability", 0.95),
            lead_time_days=policy.get("lead_time_days", 7),
            review_period_days=policy.get("review_period_days", 7),
            service_level_regular=policy.get("service_level_regular", 0.95),
            service_level_critical=policy.get("service_level_critical", 0.975),
            critical_zero_rate_threshold=policy.get("intermittent_zero_rate_threshold", 0.5),
            ordering_cost=policy.get("ordering_cost", 50.0),
            holding_cost_rate=policy.get("holding_cost_rate", 0.2),
            unit_cost=policy.get("unit_cost", 1.0),
            seed=policy.get("seed", 42),
            history_start_d=policy.get("history_start_d", 1700),
            history_end_d=policy.get("history_end_d", 1913),
            horizon_days=policy.get("horizon_days", 28),
        )


def get_config() -> Config:
    """Get the global Config instance."""
    return Config()


# Backwards compatibility: provide path constants at module level
__all__ = [
    "Config",
    "ConfigError",
    "get_config",
    "ROOT",
    "DATA_DIR",
    "RAW_DIR",
    "SUPPLIER_DATA_DIR",
    "MODELS_DIR",
    "CONFIG_DIR",
    "PLAN_PARQUET_V2",
    "PLAN_PARQUET_V1",
    "FORECAST_PARQUET",
    "SALES_PARQUET",
    "ANALYTICS_DB",
    "SEGMENT_SUMMARY",
    "M5_SALES_CSV",
    "M5_CALENDAR_CSV",
    "SUPPLIER_MASTER_PARQUET",
    "SUPPLIER_ASSIGNMENTS_PARQUET",
    "SUPPLIER_PERFORMANCE_PARQUET",
    "SUPPLIER_RISK_CLASSIFICATION_PARQUET",
    "SUMMARY_DIR",
    "SUMMARY_ITEM_STORE_PATH",
    "SUMMARY_DAILY_FORECAST_PATH",
    "SUMMARY_SEGMENT_PATHS",
]
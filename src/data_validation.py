"""
Data Validation Layer for AI Inventory Intelligence Platform.

Provides validation functions for critical data integrity checks:
- Required columns existence
- Non-null ID columns
- Duplicate detection
- Numeric range validation
- Negative inventory detection
- Data quality reporting
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd

from src.config import get_config, DATA_DIR

log = logging.getLogger("data_validation")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


@dataclass
class ValidationResult:
    """Result of a validation check."""
    check_name: str
    passed: bool
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    severity: str = "error"  # "error", "warning", "info"

    def __bool__(self) -> bool:
        return self.passed


@dataclass
class ValidationReport:
    """Aggregated validation report for a dataset."""
    dataset_name: str
    results: List[ValidationResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(r.passed for r in self.results if r.severity == "error")

    @property
    def errors(self) -> List[ValidationResult]:
        return [r for r in self.results if r.severity == "error" and not r.passed]

    @property
    def warnings(self) -> List[ValidationResult]:
        return [r for r in self.results if r.severity == "warning" and not r.passed]

    @property
    def info(self) -> List[ValidationResult]:
        return [r for r in self.results if r.severity == "info" and not r.passed]

    def add_result(self, result: ValidationResult):
        self.results.append(result)

    def summary(self) -> str:
        n_errors = len(self.errors)
        n_warnings = len(self.warnings)
        n_info = len(self.info)
        status = "PASS" if self.passed else "FAIL"
        return f"{self.dataset_name}: {status} | Errors: {n_errors}, Warnings: {n_warnings}, Info: {n_info}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dataset_name": self.dataset_name,
            "passed": self.passed,
            "summary": self.summary(),
            "errors": [{"check": r.check_name, "message": r.message, "details": r.details} for r in self.errors],
            "warnings": [{"check": r.check_name, "message": r.message, "details": r.details} for r in self.warnings],
            "info": [{"check": r.check_name, "message": r.message, "details": r.details} for r in self.info],
        }


def validate_required_columns(
    df: pd.DataFrame,
    required_columns: List[str],
    dataset_name: str = "dataset"
) -> ValidationResult:
    """Validate that all required columns exist in the DataFrame."""
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        return ValidationResult(
            check_name="required_columns",
            passed=False,
            message=f"{dataset_name}: Missing required columns: {missing}",
            details={"missing_columns": missing, "available_columns": list(df.columns)},
            severity="error"
        )
    return ValidationResult(
        check_name="required_columns",
        passed=True,
        message=f"{dataset_name}: All required columns present",
        details={"columns": required_columns},
        severity="info"
    )


def validate_non_null_ids(
    df: pd.DataFrame,
    id_columns: List[str],
    dataset_name: str = "dataset"
) -> ValidationResult:
    """Validate that ID columns have no null values."""
    null_cols = {}
    for col in id_columns:
        if col in df.columns:
            null_count = int(df[col].isna().sum())
            if null_count > 0:
                null_cols[col] = null_count

    if null_cols:
        return ValidationResult(
            check_name="non_null_ids",
            passed=False,
            message=f"{dataset_name}: Null values in ID columns: {null_cols}",
            details={"null_counts": null_cols},
            severity="error"
        )
    return ValidationResult(
        check_name="non_null_ids",
        passed=True,
        message=f"{dataset_name}: All ID columns non-null",
        details={"id_columns": id_columns},
        severity="info"
    )


def validate_no_duplicates(
    df: pd.DataFrame,
    subset: Optional[List[str]] = None,
    dataset_name: str = "dataset"
) -> ValidationResult:
    """Validate that there are no duplicate rows (or duplicates on subset)."""
    dup_count = int(df.duplicated(subset=subset).sum())
    if dup_count > 0:
        return ValidationResult(
            check_name="no_duplicates",
            passed=False,
            message=f"{dataset_name}: Found {dup_count} duplicate rows",
            details={"duplicate_count": dup_count, "subset": subset},
            severity="error"
        )
    return ValidationResult(
        check_name="no_duplicates",
        passed=True,
        message=f"{dataset_name}: No duplicate rows found",
        details={"subset": subset},
        severity="info"
    )


def validate_numeric_ranges(
    df: pd.DataFrame,
    column_ranges: Dict[str, Tuple[Optional[float], Optional[float]]],
    dataset_name: str = "dataset"
) -> ValidationResult:
    """
    Validate numeric columns are within expected ranges.

    Args:
        df: DataFrame to validate
        column_ranges: Dict mapping column name to (min, max) tuple. Use None for unbounded.
        dataset_name: Name for reporting

    Returns:
        ValidationResult with details of any violations
    """
    violations = []
    checked_columns = []
    for col, (min_val, max_val) in column_ranges.items():
        if col not in df.columns:
            # Missing columns are not violations - they may be optional
            continue

        checked_columns.append(col)
        col_data = pd.to_numeric(df[col], errors='coerce')
        null_count = int(col_data.isna().sum())
        if null_count > 0:
            violations.append(f"Column '{col}' has {null_count} non-numeric/null values")

        if min_val is not None:
            below_min = int((col_data < min_val).sum())
            if below_min > 0:
                violations.append(f"Column '{col}' has {below_min} values below minimum {min_val}")

        if max_val is not None:
            above_max = int((col_data > max_val).sum())
            if above_max > 0:
                violations.append(f"Column '{col}' has {above_max} values above maximum {max_val}")

    if violations:
        return ValidationResult(
            check_name="numeric_ranges",
            passed=False,
            message=f"{dataset_name}: Numeric range violations: {'; '.join(violations)}",
            details={"violations": violations},
            severity="error"
        )

    return ValidationResult(
        check_name="numeric_ranges",
        passed=True,
        message=f"{dataset_name}: All numeric columns within expected ranges",
        details={"checked_columns": checked_columns},
        severity="info"
    )


def validate_no_negative_inventory(
    df: pd.DataFrame,
    inventory_columns: List[str] = None,
    dataset_name: str = "dataset"
) -> ValidationResult:
    """
    Validate that inventory-related columns have no negative values.

    Args:
        df: DataFrame to validate
        inventory_columns: List of column names to check. If None, checks common inventory columns.
        dataset_name: Name for reporting
    """
    if inventory_columns is None:
        inventory_columns = [
            'safety_stock', 'reorder_point', 'recommended_order_qty', 'inventory_position',
            'on_hand', 'on_order', 'available', 'expected_demand_horizon',
            'expected_demand_lead_time', 'replenishment_qty'
        ]

    # Only check columns that exist
    check_cols = [c for c in inventory_columns if c in df.columns]
    violations = []

    for col in check_cols:
        col_data = pd.to_numeric(df[col], errors='coerce')
        neg_count = int((col_data < 0).sum())
        if neg_count > 0:
            violations.append(f"Column '{col}' has {neg_count} negative values")

    if violations:
        return ValidationResult(
            check_name="no_negative_inventory",
            passed=False,
            message=f"{dataset_name}: Negative inventory values detected: {'; '.join(violations)}",
            details={"violations": violations},
            severity="error"
        )

    return ValidationResult(
        check_name="no_negative_inventory",
        passed=True,
        message=f"{dataset_name}: No negative inventory values",
        details={"checked_columns": check_cols},
        severity="info"
    )


def validate_service_levels(
    df: pd.DataFrame,
    sl_column: str = 'service_level',
    dataset_name: str = "dataset"
) -> ValidationResult:
    """Validate service level values are in valid range [0, 1]."""
    if sl_column not in df.columns:
        return ValidationResult(
            check_name="service_levels",
            passed=True,
            message=f"{dataset_name}: Service level column not present, skipping",
            details={},
            severity="info"
        )

    sl_data = pd.to_numeric(df[sl_column], errors='coerce')
    null_count = int(sl_data.isna().sum())
    below_zero = int((sl_data < 0).sum())
    above_one = int((sl_data > 1).sum())

    violations = []
    if null_count > 0:
        violations.append(f"{null_count} null service level values")
    if below_zero > 0:
        violations.append(f"{below_zero} service level values < 0")
    if above_one > 0:
        violations.append(f"{above_one} service level values > 1")

    if violations:
        return ValidationResult(
            check_name="service_levels",
            passed=False,
            message=f"{dataset_name}: Invalid service levels: {'; '.join(violations)}",
            details={"violations": violations},
            severity="error"
        )

    return ValidationResult(
        check_name="service_levels",
        passed=True,
        message=f"{dataset_name}: All service levels valid [0, 1]",
        details={},
        severity="info"
    )


def validate_demand_segments(
    df: pd.DataFrame,
    segment_column: str = 'demand_segment',
    valid_segments: Optional[List[str]] = None,
    dataset_name: str = "dataset"
) -> ValidationResult:
    """Validate demand segment values are from expected set."""
    if valid_segments is None:
        valid_segments = ['regular', 'intermittent', 'lumpy', 'erratic', 'unknown']

    if segment_column not in df.columns:
        return ValidationResult(
            check_name="demand_segments",
            passed=True,
            message=f"{dataset_name}: Demand segment column not present, skipping",
            details={},
            severity="info"
        )

    invalid = df[~df[segment_column].isin(valid_segments)]
    if not invalid.empty:
        unique_invalid = invalid[segment_column].unique().tolist()
        return ValidationResult(
            check_name="demand_segments",
            passed=False,
            message=f"{dataset_name}: Invalid demand segments: {unique_invalid}",
            details={"invalid_values": unique_invalid, "valid_values": valid_segments, "count": len(invalid)},
            severity="warning"
        )

    return ValidationResult(
        check_name="demand_segments",
        passed=True,
        message=f"{dataset_name}: All demand segments valid",
        details={"valid_segments": valid_segments},
        severity="info"
    )


def validate_inventory_plan(df: pd.DataFrame) -> ValidationReport:
    """Comprehensive validation for Stage 5 inventory plan data."""
    report = ValidationReport(dataset_name="inventory_plan")

    # Required columns for inventory plan
    required = ['id', 'd_num', 'safety_stock', 'reorder_point', 'recommended_order_qty',
                'expected_demand_horizon', 'service_level', 'demand_segment']
    report.add_result(validate_required_columns(df, required, "inventory_plan"))

    # Non-null IDs
    report.add_result(validate_non_null_ids(df, ['id', 'd_num'], "inventory_plan"))

    # No duplicates on (id, d_num)
    report.add_result(validate_no_duplicates(df, subset=['id', 'd_num'], dataset_name="inventory_plan"))

    # Numeric ranges
    ranges = {
        'd_num': (1914, 1941),  # Stage 5 horizon days
        'safety_stock': (0, None),
        'reorder_point': (0, None),
        'recommended_order_qty': (0, None),
        'expected_demand_horizon': (0, None),
        'expected_demand_lead_time': (0, None),
        'inventory_position': (None, None),  # Can be negative
        'on_hand': (0, None),
        'on_order': (0, None),
    }
    report.add_result(validate_numeric_ranges(df, ranges, "inventory_plan"))

    # No negative inventory
    report.add_result(validate_no_negative_inventory(df, dataset_name="inventory_plan"))

    # Service levels
    report.add_result(validate_service_levels(df, dataset_name="inventory_plan"))

    # Demand segments
    report.add_result(validate_demand_segments(df, dataset_name="inventory_plan"))

    log.info(report.summary())
    return report


def validate_forecasts(df: pd.DataFrame) -> ValidationReport:
    """Comprehensive validation for Stage 4 forecast data.

    Note: Forecasts use point predictions (sales_pred) with runtime-computed quantile
    approximations in Module 2 (p10/p90 = sales_pred ± 1.28 * std_daily_sales).
    """
    report = ValidationReport(dataset_name="forecasts")

    # Required columns - actual schema uses sales_pred point forecasts
    required = ['id', 'd_num', 'sales_pred']
    report.add_result(validate_required_columns(df, required, "forecasts"))

    # Non-null IDs
    report.add_result(validate_non_null_ids(df, ['id', 'd_num'], "forecasts"))

    # No duplicates
    report.add_result(validate_no_duplicates(df, subset=['id', 'd_num'], dataset_name="forecasts"))

    # Numeric ranges - point forecasts should be non-negative
    report.add_result(validate_numeric_ranges(df, {
        'sales_pred': (0, None),
        'd_num': (1914, 1941),
    }, "forecasts"))

    log.info(report.summary())
    return report


def validate_supplier_master(df: pd.DataFrame) -> ValidationReport:
    """Validate supplier master data."""
    report = ValidationReport(dataset_name="supplier_master")

    required = ['supplier_id', 'supplier_name', 'lead_time_days', 'risk_tier']
    report.add_result(validate_required_columns(df, required, "supplier_master"))
    report.add_result(validate_non_null_ids(df, ['supplier_id'], "supplier_master"))
    report.add_result(validate_no_duplicates(df, subset=['supplier_id'], dataset_name="supplier_master"))

    # Lead time should be positive
    report.add_result(validate_numeric_ranges(df, {
        'lead_time_days': (1, 365),
        'moq': (0, None),
        'unit_cost': (0, None),
    }, "supplier_master"))

    # Risk tier validation
    valid_tiers = ['Critical', 'High', 'Medium', 'Low']
    report.add_result(validate_demand_segments(df, 'risk_tier', valid_tiers, "supplier_master"))

    log.info(report.summary())
    return report


def validate_supplier_assignments(df: pd.DataFrame) -> ValidationReport:
    """Validate supplier assignments data."""
    report = ValidationReport(dataset_name="supplier_assignments")

    required = ['id', 'supplier_id', 'allocation_pct']
    report.add_result(validate_required_columns(df, required, "supplier_assignments"))
    report.add_result(validate_non_null_ids(df, ['id', 'supplier_id'], "supplier_assignments"))

    # Allocation percentage should be 0-100
    report.add_result(validate_numeric_ranges(df, {
        'allocation_pct': (0, 100),
    }, "supplier_assignments"))

    log.info(report.summary())
    return report


def validate_supplier_performance(df: pd.DataFrame) -> ValidationReport:
    """Validate supplier performance data."""
    report = ValidationReport(dataset_name="supplier_performance")

    required = ['supplier_id', 'period_end', 'on_time_delivery_rate', 'fill_rate', 'defect_rate']
    report.add_result(validate_required_columns(df, required, "supplier_performance"))
    report.add_result(validate_non_null_ids(df, ['supplier_id', 'period_end'], "supplier_performance"))

    # Rates should be 0-1
    report.add_result(validate_numeric_ranges(df, {
        'on_time_delivery_rate': (0, 1),
        'fill_rate': (0, 1),
        'defect_rate': (0, 1),
        'lead_time_actual': (0, None),
    }, "supplier_performance"))

    log.info(report.summary())
    return report


def run_all_validations() -> Dict[str, ValidationReport]:
    """Run all validations on available datasets. Returns dict of reports."""
    from src.data_access import get_dal

    dal = get_dal()
    reports = {}

    # Inventory plan
    try:
        df = dal.load_inventory_plan()
        if not df.empty:
            reports['inventory_plan'] = validate_inventory_plan(df)
        else:
            log.warning("Inventory plan empty, skipping validation")
    except Exception as e:
        log.error(f"Failed to validate inventory_plan: {e}")

    # Forecasts
    try:
        df = dal.load_forecasts()
        if not df.empty:
            reports['forecasts'] = validate_forecasts(df)
        else:
            log.warning("Forecasts empty, skipping validation")
    except Exception as e:
        log.error(f"Failed to validate forecasts: {e}")

    # Supplier data
    for name, loader in [
        ('supplier_master', dal.load_supplier_master),
        ('supplier_assignments', dal.load_supplier_assignments),
        ('supplier_performance', dal.load_supplier_performance),
    ]:
        try:
            df = loader()
            if not df.empty:
                validator = globals().get(f'validate_{name}')
                if validator:
                    reports[name] = validator(df)
                else:
                    log.warning(f"No validator for {name}")
            else:
                log.warning(f"{name} empty, skipping validation")
        except Exception as e:
            log.error(f"Failed to validate {name}: {e}")

    return reports


if __name__ == "__main__":
    # Run all validations when executed directly
    logging.basicConfig(level=logging.INFO)
    reports = run_all_validations()

    print("\n" + "="*60)
    print("VALIDATION SUMMARY")
    print("="*60)
    for name, report in reports.items():
        print(report.summary())
        for err in report.errors:
            print(f"  ERROR: {err.check_name} - {err.message}")
        for warn in report.warnings:
            print(f"  WARN:  {warn.check_name} - {warn.message}")
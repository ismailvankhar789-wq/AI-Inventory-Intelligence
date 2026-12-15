"""
Supplier Simulation Module for AI Inventory Intelligence Platform.

Generates deterministic simulated supplier master dataset and assignments
using SHA-256 seeded random generation for full reproducibility.

Specification: Phase 6.4 — Supplier Risk & Intelligence (Sections 1-2)
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

log = logging.getLogger("supplier_simulation")
if not log.handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

ROOT = Path(__file__).resolve().parent.parent
SUPPLIER_DATA_DIR = ROOT / "data" / "processed" / "supplier_intelligence"
SUPPLIER_DATA_DIR.mkdir(parents=True, exist_ok=True)

MASTER_PARQUET = SUPPLIER_DATA_DIR / "supplier_master.parquet"
ASSIGNMENTS_PARQUET = SUPPLIER_DATA_DIR / "supplier_assignments.parquet"
PERFORMANCE_PARQUET = SUPPLIER_DATA_DIR / "supplier_performance.parquet"
RISK_CLASSIFICATION_PARQUET = SUPPLIER_DATA_DIR / "supplier_risk_classification.parquet"

# Deterministic seeds for reproducibility
MASTER_SEED = "AI_INVENTORY_SUPPLIER_MASTER_v1"
ASSIGNMENT_SEED = "AI_INVENTORY_SUPPLIER_ASSIGNMENT_v1"
PERFORMANCE_SEED = "AI_INVENTORY_SUPPLIER_PERFORMANCE_v1"


def _sha256_seed(base_seed: str, *components: str) -> int:
    """Generate deterministic integer seed from base seed and components."""
    combined = base_seed + "|" + "|".join(components)
    return int(hashlib.sha256(combined.encode()).hexdigest()[:16], 16) % (2**32)


def _rng_from_seed(seed: int) -> np.random.Generator:
    """Create a deterministic numpy random generator from seed."""
    return np.random.default_rng(seed)


# ─────────────────────────────────────────────────────────────────────────────
# Supplier Master Generation (Section 1)
# ─────────────────────────────────────────────────────────────────────────────

SUPPLIER_REGIONS = ["North America", "Europe", "Asia Pacific", "Latin America", "Middle East & Africa"]
SUPPLIER_CATEGORIES = ["Raw Materials", "Components", "Packaging", "Logistics", "MRO", "Services"]
FINANCIAL_HEALTH_TIERS = ["Strong", "Stable", "Watch", "Distressed"]


def generate_supplier_master(n_suppliers: int = 20) -> pd.DataFrame:
    """
    Generate deterministic simulated supplier master dataset.

    Args:
        n_suppliers: Number of suppliers to generate (15-25 per spec)

    Returns:
        DataFrame with supplier master data including all required fields
    """
    if not (15 <= n_suppliers <= 25):
        log.warning(f"n_suppliers={n_suppliers} outside recommended range 15-25")

    seed = _sha256_seed(MASTER_SEED, str(n_suppliers))
    rng = _rng_from_seed(seed)

    suppliers = []
    for i in range(n_suppliers):
        supplier_id = f"SUP_{i+1:03d}"
        supplier_name = f"Supplier {chr(65 + (i % 26))}{i//26 + 1} {rng.choice(['Corp', 'Inc', 'Ltd', 'LLC', 'Group'])}"

        # Region and category assignment
        region = rng.choice(SUPPLIER_REGIONS, p=[0.35, 0.25, 0.20, 0.12, 0.08])
        category = rng.choice(SUPPLIER_CATEGORIES, p=[0.25, 0.30, 0.15, 0.10, 0.12, 0.08])

        # Financial health (correlated with region for realism)
        fin_health_probs = {
            "North America": [0.40, 0.35, 0.20, 0.05],
            "Europe": [0.35, 0.40, 0.20, 0.05],
            "Asia Pacific": [0.25, 0.35, 0.30, 0.10],
            "Latin America": [0.15, 0.30, 0.40, 0.15],
            "Middle East & Africa": [0.10, 0.25, 0.45, 0.20],
        }
        financial_health = rng.choice(FINANCIAL_HEALTH_TIERS, p=fin_health_probs[region])

        # Financial metrics
        annual_revenue_usd = float(rng.lognormal(mean=18.0, sigma=1.2))  # ~$65M median
        profit_margin = float(rng.beta(2, 5) * 0.3 - 0.05)  # -5% to 25%
        debt_to_equity = float(rng.gamma(2, 0.8))  # 0 to ~5
        credit_rating_score = float(np.clip(rng.normal(650, 80), 300, 850))

        # Operational metrics
        years_in_business = int(rng.integers(3, 50))
        num_facilities = int(rng.integers(1, 12))
        total_employees = int(rng.lognormal(mean=8.0, sigma=1.0))
        certifications = rng.choice(
            ["ISO 9001", "ISO 14001", "ISO 45001", "IATF 16949", "AS9100", "None"],
            size=rng.integers(0, 4),
            replace=False
        ).tolist()
        if "None" in certifications:
            certifications = [c for c in certifications if c != "None"]

        # Risk factors
        geopolitical_risk_score = float(np.clip(rng.beta(2, 5) * 100, 0, 100))
        supply_concentration_risk = float(np.clip(rng.beta(2, 3) * 100, 0, 100))
        single_source_dependency = bool(rng.random() < 0.25)

        # ESG scores
        environmental_score = float(np.clip(rng.normal(60, 20), 0, 100))
        social_score = float(np.clip(rng.normal(55, 22), 0, 100))
        governance_score = float(np.clip(rng.normal(65, 18), 0, 100))

        suppliers.append({
            "supplier_id": supplier_id,
            "supplier_name": supplier_name,
            "region": region,
            "category": category,
            "financial_health_tier": financial_health,
            "annual_revenue_usd": annual_revenue_usd,
            "profit_margin": profit_margin,
            "debt_to_equity": debt_to_equity,
            "credit_rating_score": credit_rating_score,
            "years_in_business": years_in_business,
            "num_facilities": num_facilities,
            "total_employees": total_employees,
            "certifications": ";".join(certifications) if certifications else "None",
            "geopolitical_risk_score": geopolitical_risk_score,
            "supply_concentration_risk": supply_concentration_risk,
            "single_source_dependency": single_source_dependency,
            "environmental_score": environmental_score,
            "social_score": social_score,
            "governance_score": governance_score,
            "esg_composite_score": (environmental_score + social_score + governance_score) / 3,
            "created_at": pd.Timestamp("2024-01-01"),
            "updated_at": pd.Timestamp("2024-01-01"),
        })

    df = pd.DataFrame(suppliers)
    log.info(f"Generated {len(df)} suppliers in master dataset")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# Supplier Assignment Generation (Section 2)
# ─────────────────────────────────────────────────────────────────────────────

def generate_supplier_assignments(
    supplier_master: pd.DataFrame,
    item_store_combinations: pd.DataFrame,
    max_suppliers_per_item: int = 3,
    single_source_pct: float = 0.15
) -> pd.DataFrame:
    """
    Generate deterministic supplier assignments to item-store combinations.

    Args:
        supplier_master: DataFrame from generate_supplier_master()
        item_store_combinations: DataFrame with 'id' column (item-store keys)
        max_suppliers_per_item: Maximum suppliers per item-store (default 3)
        single_source_pct: Percentage of item-stores with single source (default 15%)

    Returns:
        DataFrame with columns: id (item-store), supplier_id, is_primary, allocation_pct
    """
    n_items = len(item_store_combinations)
    seed = _sha256_seed(ASSIGNMENT_SEED, str(n_items), str(max_suppliers_per_item))
    rng = _rng_from_seed(seed)

    supplier_ids = supplier_master["supplier_id"].tolist()
    supplier_categories = dict(zip(supplier_master["supplier_id"], supplier_master["category"]))

    assignments = []

    for _, row in item_store_combinations.iterrows():
        item_store_id = row["id"]

        # Determine number of suppliers for this item
        if rng.random() < single_source_pct:
            n_suppliers = 1
        else:
            n_suppliers = int(rng.integers(2, max_suppliers_per_item + 1))

        # Select suppliers (prefer category match if possible)
        # For simplicity, random selection from all suppliers
        selected = rng.choice(supplier_ids, size=min(n_suppliers, len(supplier_ids)), replace=False)

        # Allocate percentages (primary gets largest share)
        if n_suppliers == 1:
            allocations = [1.0]
        else:
            # Dirichlet distribution for allocation
            alphas = [3.0] + [1.5] * (n_suppliers - 1)  # Primary gets more
            allocations = rng.dirichlet(alphas)

        for idx, sup_id in enumerate(selected):
            assignments.append({
                "id": item_store_id,
                "supplier_id": sup_id,
                "is_primary": idx == 0,
                "allocation_pct": float(allocations[idx]),
                "assigned_date": pd.Timestamp("2024-01-01"),
            })

    df = pd.DataFrame(assignments)
    log.info(f"Generated {len(df)} supplier assignments for {n_items} item-store combinations")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# Supplier Performance History Generation (Section 4)
# ─────────────────────────────────────────────────────────────────────────────

def generate_supplier_performance(
    supplier_master: pd.DataFrame,
    n_periods: int = 12,  # Monthly periods
    start_date: str = "2023-01-01"
) -> pd.DataFrame:
    """
    Generate deterministic supplier performance history for trend visualizations.

    Args:
        supplier_master: DataFrame from generate_supplier_master()
        n_periods: Number of monthly periods to generate
        start_date: Start date for performance history

    Returns:
        DataFrame with monthly performance metrics per supplier
    """
    supplier_ids = supplier_master["supplier_id"].tolist()
    seed = _sha256_seed(PERFORMANCE_SEED, str(len(supplier_ids)), str(n_periods))
    rng = _rng_from_seed(seed)

    # Base performance profiles per supplier (persistent across periods)
    base_profiles = {}
    for sup_id in supplier_ids:
        base_profiles[sup_id] = {
            "on_time_base": float(np.clip(rng.normal(0.88, 0.08), 0.5, 0.99)),
            "lead_time_base": float(np.clip(rng.gamma(3, 3), 3, 30)),  # days
            "fill_rate_base": float(np.clip(rng.normal(0.92, 0.06), 0.6, 0.99)),
            "defect_rate_base": float(np.clip(rng.beta(1.5, 20) * 0.1, 0, 0.08)),
        }

    periods = pd.date_range(start=start_date, periods=n_periods, freq="ME")
    records = []

    for sup_id in supplier_ids:
        profile = base_profiles[sup_id]
        for period_idx, period_end in enumerate(periods):
            # Add trend and noise
            trend_factor = 1.0 + 0.002 * period_idx  # Slight improvement trend
            noise = rng.normal(1.0, 0.03)

            on_time = np.clip(profile["on_time_base"] * trend_factor * noise, 0.3, 1.0)
            lead_time = np.clip(profile["lead_time_base"] / trend_factor * noise, 1, 60)
            fill_rate = np.clip(profile["fill_rate_base"] * trend_factor * noise, 0.4, 1.0)
            defect_rate = np.clip(profile["defect_rate_base"] / trend_factor * noise, 0, 0.15)

            # Order volume (correlated with supplier size)
            supplier_row = supplier_master[supplier_master["supplier_id"] == sup_id].iloc[0]
            revenue_factor = np.log10(supplier_row["annual_revenue_usd"] / 1e6)  # log10(revenue in millions)
            base_orders = int(50 + revenue_factor * 30)
            orders_placed = int(np.clip(rng.poisson(base_orders), 10, 500))

            records.append({
                "supplier_id": sup_id,
                "period_end": period_end,
                "on_time_delivery_rate": float(on_time),
                "avg_lead_time_days": float(lead_time),
                "fill_rate": float(fill_rate),
                "defect_rate": float(defect_rate),
                "orders_placed": orders_placed,
                "orders_on_time": int(orders_placed * on_time),
                "orders_filled": int(orders_placed * fill_rate),
                "defective_units": int(orders_placed * defect_rate * rng.uniform(0.5, 2.0)),
            })

    df = pd.DataFrame(records)
    log.info(f"Generated {len(df)} performance records for {len(supplier_ids)} suppliers over {n_periods} periods")
    return df


# ─────────────────────────────────────────────────────────────────────────────
# Risk Classification Engine (Section 5)
# ─────────────────────────────────────────────────────────────────────────────

RISK_WEIGHTS = {
    "delivery": 0.40,      # On-time delivery + fill rate
    "lead_time": 0.25,     # Lead time variance + avg lead time
    "financial": 0.20,     # Financial health + credit rating
    "quality": 0.15,       # Defect rate + certifications
}

RISK_TIERS = ["Low", "Medium", "High", "Critical"]
# Adjusted thresholds to make Critical tier mathematically reachable
# With current score distribution (max ~0.5), Critical > 0.45 enables actual Critical classifications
RISK_THRESHOLDS = {
    "Low": 0.15,
    "Medium": 0.30,
    "High": 0.45,
    "Critical": 0.45,  # Critical = High threshold (score > 0.45 is Critical)
}


def calculate_risk_scores(
    supplier_master: pd.DataFrame,
    supplier_performance: pd.DataFrame
) -> pd.DataFrame:
    """
    Calculate weighted risk scores and classify suppliers into 4 risk tiers.

    Args:
        supplier_master: DataFrame from generate_supplier_master()
        supplier_performance: DataFrame from generate_supplier_performance()

    Returns:
        DataFrame with risk scores and tier classifications per supplier
    """
    # Aggregate performance to latest period per supplier
    latest_perf = supplier_performance.sort_values("period_end").groupby("supplier_id").last().reset_index()

    # Merge with master
    df = supplier_master.merge(latest_perf, on="supplier_id", how="left")

    # 1. Delivery Risk (40%): combine on-time delivery and fill rate
    # Lower is worse → invert and normalize
    df["delivery_score"] = 1.0 - ((df["on_time_delivery_rate"].fillna(0.85) + df["fill_rate"].fillna(0.90)) / 2)

    # 2. Lead Time Risk (25%): avg lead time + variance (approximated)
    # Normalize lead time (assume 30 days max reasonable)
    df["lead_time_score"] = np.clip(df["avg_lead_time_days"].fillna(14) / 30.0, 0, 1)

    # 3. Financial Risk (20%): based on financial health tier + credit rating
    fin_tier_map = {"Strong": 0.05, "Stable": 0.25, "Watch": 0.60, "Distressed": 0.95}
    df["fin_tier_score"] = df["financial_health_tier"].map(fin_tier_map).fillna(0.5)
    df["credit_score_norm"] = 1.0 - (df["credit_rating_score"].fillna(650) - 300) / 550  # 300-850 scale
    df["financial_score"] = (df["fin_tier_score"] + df["credit_score_norm"]) / 2

    # 4. Quality Risk (15%): defect rate + certifications
    df["defect_score"] = np.clip(df["defect_rate"].fillna(0.02) * 10, 0, 1)  # 10% defect = max
    cert_map = {"None": 1.0, "ISO 9001": 0.3, "ISO 14001": 0.3, "ISO 45001": 0.3,
                "IATF 16949": 0.1, "AS9100": 0.1}
    df["cert_score"] = df["certifications"].apply(
        lambda x: min([cert_map.get(c.strip(), 0.5) for c in x.split(";")]) if x != "None" else 1.0
    )
    df["quality_score"] = (df["defect_score"] + df["cert_score"]) / 2

    # Weighted composite risk score
    df["risk_score"] = (
        RISK_WEIGHTS["delivery"] * df["delivery_score"] +
        RISK_WEIGHTS["lead_time"] * df["lead_time_score"] +
        RISK_WEIGHTS["financial"] * df["financial_score"] +
        RISK_WEIGHTS["quality"] * df["quality_score"]
    )

    # Classify into tiers
    def classify_tier(score: float) -> str:
        if score <= RISK_THRESHOLDS["Low"]:
            return "Low"
        elif score <= RISK_THRESHOLDS["Medium"]:
            return "Medium"
        elif score <= RISK_THRESHOLDS["High"]:
            return "High"
        else:
            return "Critical"

    df["risk_tier"] = df["risk_score"].apply(classify_tier)
    df["risk_tier_order"] = df["risk_tier"].map({"Low": 0, "Medium": 1, "High": 2, "Critical": 3})

    # Select output columns
    output_cols = [
        "supplier_id", "supplier_name", "region", "category", "financial_health_tier",
        "delivery_score", "lead_time_score", "financial_score", "quality_score",
        "risk_score", "risk_tier", "risk_tier_order",
        "on_time_delivery_rate", "avg_lead_time_days", "fill_rate", "defect_rate",
        "credit_rating_score", "certifications", "esg_composite_score"
    ]

    result = df[output_cols].sort_values(["risk_tier_order", "risk_score"], ascending=[True, False]).reset_index(drop=True)
    log.info(f"Classified {len(result)} suppliers: {result['risk_tier'].value_counts().to_dict()}")
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Persistence Helpers
# ─────────────────────────────────────────────────────────────────────────────

def save_supplier_master(df: pd.DataFrame) -> None:
    """Save supplier master to parquet."""
    df.to_parquet(MASTER_PARQUET, index=False)
    log.info(f"Saved supplier master to {MASTER_PARQUET}")


def load_supplier_master() -> pd.DataFrame:
    """Load supplier master from parquet."""
    if MASTER_PARQUET.exists():
        return pd.read_parquet(MASTER_PARQUET)
    log.warning(f"Supplier master not found at {MASTER_PARQUET}")
    return pd.DataFrame()


def save_supplier_assignments(df: pd.DataFrame) -> None:
    """Save supplier assignments to parquet."""
    df.to_parquet(ASSIGNMENTS_PARQUET, index=False)
    log.info(f"Saved supplier assignments to {ASSIGNMENTS_PARQUET}")


def load_supplier_assignments() -> pd.DataFrame:
    """Load supplier assignments from parquet."""
    if ASSIGNMENTS_PARQUET.exists():
        return pd.read_parquet(ASSIGNMENTS_PARQUET)
    log.warning(f"Supplier assignments not found at {ASSIGNMENTS_PARQUET}")
    return pd.DataFrame()


def save_supplier_performance(df: pd.DataFrame) -> None:
    """Save supplier performance to parquet."""
    df.to_parquet(PERFORMANCE_PARQUET, index=False)
    log.info(f"Saved supplier performance to {PERFORMANCE_PARQUET}")


def load_supplier_performance() -> pd.DataFrame:
    """Load supplier performance from parquet."""
    if PERFORMANCE_PARQUET.exists():
        return pd.read_parquet(PERFORMANCE_PARQUET)
    log.warning(f"Supplier performance not found at {PERFORMANCE_PARQUET}")
    return pd.DataFrame()


def save_risk_classification(df: pd.DataFrame) -> None:
    """Save risk classification to parquet."""
    df.to_parquet(RISK_CLASSIFICATION_PARQUET, index=False)
    log.info(f"Saved risk classification to {RISK_CLASSIFICATION_PARQUET}")


def load_risk_classification() -> pd.DataFrame:
    """Load risk classification from parquet."""
    if RISK_CLASSIFICATION_PARQUET.exists():
        return pd.read_parquet(RISK_CLASSIFICATION_PARQUET)
    log.warning(f"Risk classification not found at {RISK_CLASSIFICATION_PARQUET}")
    return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# Full Pipeline
# ─────────────────────────────────────────────────────────────────────────────

def run_full_supplier_pipeline(item_store_df: Optional[pd.DataFrame] = None) -> Dict[str, pd.DataFrame]:
    """
    Run the complete supplier simulation pipeline.

    Args:
        item_store_df: DataFrame with item-store combinations (must have 'id' column).
                       If None, loads ALL unique item-store combinations from Stage 5 inventory plan.

    Returns:
        Dict with keys: master, assignments, performance, risk_classification
    """
    # Load item-store combinations if not provided
    if item_store_df is None:
        from src.data_access import get_dal
        dal = get_dal()
        plan_df = dal.load_inventory_plan()
        if plan_df.empty:
            raise ValueError("No inventory plan found. Run Stage 5 first.")
        # Get ALL unique item-stores across all d_num periods (full portfolio)
        # This ensures 30,490 item-store combinations are covered, not just d_min
        item_store_df = plan_df[["id"]].drop_duplicates()

    log.info(f"Running supplier pipeline for {len(item_store_df)} item-store combinations (full portfolio)")

    # Generate all datasets
    master = generate_supplier_master()
    save_supplier_master(master)

    assignments = generate_supplier_assignments(master, item_store_df)
    save_supplier_assignments(assignments)

    performance = generate_supplier_performance(master)
    save_supplier_performance(performance)

    risk = calculate_risk_scores(master, performance)
    save_risk_classification(risk)

    return {
        "master": master,
        "assignments": assignments,
        "performance": performance,
        "risk_classification": risk,
    }


if __name__ == "__main__":
    # Test run
    logging.getLogger().setLevel(logging.INFO)
    result = run_full_supplier_pipeline()
    print(f"Master: {len(result['master'])} suppliers")
    print(f"Assignments: {len(result['assignments'])} records")
    print(f"Performance: {len(result['performance'])} records")
    print(f"Risk Classification: {len(result['risk_classification'])} suppliers")
    print(f"\nRisk Distribution:")
    print(result['risk_classification']['risk_tier'].value_counts())
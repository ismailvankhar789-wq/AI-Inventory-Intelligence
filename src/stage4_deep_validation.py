"""
Stage 4 Deep Model Validation & Generalisation Analysis
Phases 1-8 — readiness assessment for Stage 5 (Inventory Optimisation).

Methodology:
  Phase 1: Reproduce sampling, compute seen/unseen overlaps
  Phase 2: Cross-sectional generalisation — seen vs unseen WAPE per backtest window
  Phase 3: Segment performance — by cat_id, dept_id, store state
  Phase 4: Demand-pattern performance — intermittent vs regular
  Phase 5: Horizon performance — recursive error compounding per forecast day
  Phase 6: Held-out combination experiment — 70/30 train/test split on item-stores
  Phase 7: Model comparison — LightGBM vs baselines on held-out set
  Phase 8: Limitations & final verdict (A/B/C)

Outputs:
  reports/stage4_seen_vs_unseen_comparison.csv
  reports/stage4_segment_performance.csv
  reports/stage4_demand_pattern_performance.csv
  reports/stage4_horizon_performance.csv
  reports/stage4_validation_experiment_results.csv
  reports/stage4_deep_validation_report.md

Memory-conscious: DuckDB streaming reads, one window at a time, gc between phases.
"""
import sys
import gc
from pathlib import Path

import numpy as np
import pandas as pd
import duckdb

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

ROOT = SRC_DIR.parent
REPORTS_DIR = ROOT / "reports"
MODELS_DIR = ROOT / "models"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

from forecasting_data import (
    SOURCE_PARQUET, FEATURE_COLS, ID_COLS, TARGET_COL,
    LAST_D_NUM, FORECAST_HORIZON, FORECAST_START_D, FORECAST_END_D,
    get_con, load_training_data, load_calendar_full, load_prices,
    get_price_lookup, sample_ids, SalesBuffer, generate_forecast_feature_row,
    build_forecast_features_df, CATEGORICAL_FEATURES, get_all_ids,
    prepare_backtest_windows,
)
from forecasting_models import LightGBMModel, wape, evaluate_predictions, get_all_models

con = get_con()
np.random.seed(42)

# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def fit_lightgbm(train_df):
    m = LightGBMModel()
    m.fit(train_df, FEATURE_COLS, CATEGORICAL_FEATURES)
    return m

def predict_metrics(model, test_df):
    if len(test_df) == 0:
        return {'MAE': np.nan, 'RMSE': np.nan, 'WAPE': np.nan}
    X = test_df[FEATURE_COLS].copy()
    y_true = test_df[TARGET_COL].values
    y_pred = model.predict(X)
    return evaluate_predictions(y_true, y_pred)

def add_segment_cols(df):
    """Add state (from store_id) to an attributes DataFrame."""
    df = df.copy()
    df['store_state'] = df['store_id'].astype(str).str.split('_').str[0]
    return df

print("Stage 4 Deep Validation & Generalisation Analysis")
print("=" * 70)

# =====================================================================
# PHASE 1: Reproduce sampling & compute overlaps
# =====================================================================
print("\n[PHASE 1] Reproducing sampling & computing overlaps...")
all_ids = get_all_ids(con)
print(f"  Total item-stores: {len(all_ids):,}")

backtest_ids = sample_ids(con, n=3000, seed=42)
train_ids = sample_ids(con, n=4000, seed=42)
print(f"  Backtest sample (n=3000, seed=42): {len(backtest_ids):,}")
print(f"  Final training sample (n=4000, seed=42): {len(train_ids):,}")

backtest_set = set(backtest_ids)
train_set = set(train_ids)
all_set = set(all_ids)

seen_backtest = sorted(backtest_set & train_set)
unseen_backtest = sorted(backtest_set - train_set)
unseen_population = sorted(all_set - train_set)

print(f"  Overlap (backtest ∩ train): {len(seen_backtest):,}  ({100.0*len(seen_backtest)/len(backtest_ids):.1f}% of backtest ids were in training)")
print(f"  Unseen backtest ids: {len(unseen_backtest):,}  ({100.0*len(unseen_backtest)/len(backtest_ids):.1f}% of backtest ids were NOT in training)")
print(f"  Unseen population (all − train): {len(unseen_population):,}  ({100.0*len(unseen_population)/len(all_ids):.1f}% of all item-stores never seen in training)")

# =====================================================================
# PHASE 2: Seen vs unseen cross-sectional generalisation
# =====================================================================
print("\n[PHASE 2] Cross-sectional generalisation: seen vs unseen WAPE per window...")
windows = prepare_backtest_windows()
seen_unseen_rows = []

for window in windows:
    label = window['label']
    print(f"\n  {label}: train d_{window['train_start']}-d_{window['train_end']} | test d_{window['test_start']}-d_{window['test_end']}")
    train_df = load_training_data(con, window['train_start'], window['train_end'], id_batch=list(train_set))
    if len(train_df) > 2_000_000:
        train_df = train_df.sort_values('d_num', ascending=False).head(2_000_000)
        train_df = train_df.sort_values(['id', 'd_num'])
    print(f"    Train rows: {len(train_df):,}")
    test_df = load_training_data(con, window['test_start'], window['test_end'], id_batch=list(backtest_set))
    print(f"    Test rows: {len(test_df):,}")

    test_seen = test_df[test_df['id'].isin(seen_backtest)].copy()
    test_unseen = test_df[test_df['id'].isin(unseen_backtest)].copy()

    model = fit_lightgbm(train_df)

    for gname, gdf in [('seen (in training sample)', test_seen),
                       ('unseen (not in training)', test_unseen)]:
        m = predict_metrics(model, gdf)
        n_ids = int(gdf['id'].nunique()) if len(gdf) > 0 else 0
        seen_unseen_rows.append({
            'window': label, 'group': gname, 'n_ids': n_ids,
            'n_predictions': int(len(gdf)),
            'MAE': m['MAE'], 'RMSE': m['RMSE'], 'WAPE': m['WAPE'],
        })
        print(f"    {gname}: WAPE={m['WAPE']:.4f} MAE={m['MAE']:.4f} RMSE={m['RMSE']:.4f} (n_ids={n_ids}, n_pred={len(gdf)})")

    del train_df, test_df, test_seen, test_unseen, model
    gc.collect()

seen_unseen_df = pd.DataFrame(seen_unseen_rows)
seen_unseen_df.to_csv(REPORTS_DIR / "stage4_seen_vs_unseen_comparison.csv", index=False)
print(f"\n  Saved stage4_seen_vs_unseen_comparison.csv")

# =====================================================================
# PHASE 3 & 4: Segment & demand-pattern performance
#   Re-run per window, save per-id predictions, then group by segment.
# =====================================================================
print("\n[PHASE 3-4] Segment & demand-pattern performance...")

# Load id attributes for all backtest ids (small: 30,490 rows max)
id_attrs_all = con.execute(f"SELECT DISTINCT id, item_id, store_id, cat_id, dept_id FROM read_parquet('{SOURCE_PARQUET}')").fetchdf()
id_attrs_all = add_segment_cols(id_attrs_all)

# Demand pattern: zero rate per id over recent history (d_1700-d_1913)
print("  Computing zero-rate per id for demand-pattern classification...")
zero_df = con.execute(f"""
    SELECT id, AVG(CASE WHEN sales = 0 THEN 1.0 ELSE 0.0 END) AS zero_rate
    FROM read_parquet('{SOURCE_PARQUET}')
    WHERE d_num BETWEEN 1700 AND {LAST_D_NUM}
    GROUP BY id
""").fetchdf()
# Merge zero_rate into id_attrs
id_attrs_all = id_attrs_all.merge(zero_df, on='id', how='left')
id_attrs_all['zero_rate'] = id_attrs_all['zero_rate'].fillna(1.0)
id_attrs_all['demand_pattern'] = np.where(id_attrs_all['zero_rate'] > 0.5, 'intermittent', 'regular')
print(f"  Intermittent (>50% zeros): {(id_attrs_all['demand_pattern']=='intermittent').sum():,} ids")
print(f"   Regular (<=50% zeros):   {(id_attrs_all['demand_pattern']=='regular').sum():,} ids")

segment_rows = []
demand_pattern_rows = []

for window in windows:
    label = window['label']
    print(f"\n  {label}: generating predictions for segment analysis...")
    train_df = load_training_data(con, window['train_start'], window['train_end'], id_batch=list(train_set))
    if len(train_df) > 2_000_000:
        train_df = train_df.sort_values('d_num', ascending=False).head(2_000_000)
        train_df = train_df.sort_values(['id', 'd_num'])
    test_df = load_training_data(con, window['test_start'], window['test_end'], id_batch=list(backtest_set))

    model = fit_lightgbm(train_df)

    X_test = test_df[FEATURE_COLS].copy()
    y_true = test_df[TARGET_COL].values
    y_pred = model.predict(X_test)

    pred_df = test_df[['id', 'd_num', TARGET_COL]].copy()
    pred_df['y_pred'] = y_pred
    pred_df = pred_df.merge(id_attrs_all[['id', 'cat_id', 'dept_id', 'store_state', 'demand_pattern', 'zero_rate']], on='id', how='left')

    def wape_group(g):
        denom = np.abs(g[TARGET_COL]).sum()
        if denom == 0:
            return 0.0 if np.abs(g[TARGET_COL] - g['y_pred']).sum() == 0 else np.inf
        return np.abs(g[TARGET_COL] - g['y_pred']).sum() / denom

    # Segment: cat_id
    for seg_val, g in pred_df.groupby('cat_id'):
        segment_rows.append({
            'window': label, 'segment_type': 'cat_id', 'segment_value': str(seg_val),
            'n_ids': int(g['id'].nunique()), 'n_predictions': int(len(g)),
            'MAE': float(np.abs(g[TARGET_COL] - g['y_pred']).mean()),
            'RMSE': float(np.sqrt(((g[TARGET_COL] - g['y_pred']) ** 2).mean())),
            'WAPE': float(wape_group(g)),
        })
    # Segment: dept_id
    for seg_val, g in pred_df.groupby('dept_id'):
        segment_rows.append({
            'window': label, 'segment_type': 'dept_id', 'segment_value': str(seg_val),
            'n_ids': int(g['id'].nunique()), 'n_predictions': int(len(g)),
            'MAE': float(np.abs(g[TARGET_COL] - g['y_pred']).mean()),
            'RMSE': float(np.sqrt(((g[TARGET_COL] - g['y_pred']) ** 2).mean())),
            'WAPE': float(wape_group(g)),
        })
    # Segment: store state
    for seg_val, g in pred_df.groupby('store_state'):
        segment_rows.append({
            'window': label, 'segment_type': 'store_state', 'segment_value': str(seg_val),
            'n_ids': int(g['id'].nunique()), 'n_predictions': int(len(g)),
            'MAE': float(np.abs(g[TARGET_COL] - g['y_pred']).mean()),
            'RMSE': float(np.sqrt(((g[TARGET_COL] - g['y_pred']) ** 2).mean())),
            'WAPE': float(wape_group(g)),
        })

    # Demand pattern
    for pat, g in pred_df.groupby('demand_pattern'):
        demand_pattern_rows.append({
            'window': label, 'demand_pattern': pat,
            'n_ids': int(g['id'].nunique()), 'n_predictions': int(len(g)),
            'zero_rate_mean': float(g['zero_rate'].mean()),
            'MAE': float(np.abs(g[TARGET_COL] - g['y_pred']).mean()),
            'RMSE': float(np.sqrt(((g[TARGET_COL] - g['y_pred']) ** 2).mean())),
            'WAPE': float(wape_group(g)),
        })

    del train_df, test_df, X_test, y_true, y_pred, pred_df, model
    gc.collect()

segment_df = pd.DataFrame(segment_rows)
segment_df.to_csv(REPORTS_DIR / "stage4_segment_performance.csv", index=False)
print(f"  Saved stage4_segment_performance.csv ({len(segment_df)} rows)")

demand_pattern_df = pd.DataFrame(demand_pattern_rows)
demand_pattern_df.to_csv(REPORTS_DIR / "stage4_demand_pattern_performance.csv", index=False)
print(f"  Saved stage4_demand_pattern_performance.csv ({len(demand_pattern_df)} rows)")

# =====================================================================
# PHASE 5: Horizon performance — recursive error compounding
# =====================================================================
print("\n[PHASE 5] Horizon performance: recursive error compounding...")
# Use window_2: train d_1-d_1885, recursively forecast d_1886-d_1913
window = windows[1]  # window_2
horizon_ids = list(backtest_set)[:600]  # manageable subset for recursion
print(f"  Recursive forecast on {len(horizon_ids)} item-stores, {FORECAST_HORIZON} days")

# Train on window_2 training data
train_df = load_training_data(con, window['train_start'], window['train_end'], id_batch=list(train_set))
if len(train_df) > 2_000_000:
    train_df = train_df.sort_values('d_num', ascending=False).head(2_000_000)
    train_df = train_df.sort_values(['id', 'd_num'])
model = fit_lightgbm(train_df)

# Initial sales: 28 days before test start
init_start = window['test_start'] - FORECAST_HORIZON
init_end = window['test_start'] - 1
initial_sales_df = load_training_data(con, init_start, init_end, id_batch=horizon_ids)
initial_sales = {}
for id_, g in initial_sales_df.sort_values(['id', 'd_num']).groupby('id'):
    initial_sales[id_] = g[TARGET_COL].tolist()
for id_ in horizon_ids:
    if id_ not in initial_sales:
        initial_sales[id_] = []

# Calendar + prices for forecast days
# NOTE: use load_calendar_full() (not load_calendar_future()) because Phase 5
# forecasts historical test dates (d_1886-d_1913), which are NOT in the future-only calendar.
calendar_full = load_calendar_full()
cal_window = calendar_full[(calendar_full['d_num'] >= window['test_start']) &
                           (calendar_full['d_num'] <= window['test_end'])]
prices = load_prices()
price_lookup = get_price_lookup(prices)
del prices
gc.collect()

# Id attributes for horizon ids
horizon_attrs = id_attrs_all[id_attrs_all['id'].isin(horizon_ids)].set_index('id')
id_attr_map = horizon_attrs[['item_id', 'store_id', 'cat_id', 'dept_id']].to_dict('index')

# Actuals for test period
actuals_df = load_training_data(con, window['test_start'], window['test_end'], id_batch=horizon_ids)
actuals_map = {}
for _, r in actuals_df.iterrows():
    actuals_map[(r['id'], int(r['d_num']))] = float(r[TARGET_COL])

# Recursive forecast
buffer = SalesBuffer(horizon_ids, initial_sales)
horizon_rows = []
cal_by_day = {int(r['d_num']): r for _, r in cal_window.iterrows()}

for day_offset in range(FORECAST_HORIZON):
    d_num = window['test_start'] + day_offset
    if d_num not in cal_by_day:
        continue
    cal_row = cal_by_day[d_num]

    feature_rows = []
    for id_ in horizon_ids:
        attrs = id_attr_map.get(id_, {})
        feat_row = generate_forecast_feature_row(
            id_, buffer, cal_row, price_lookup,
            attrs.get('item_id', ''), attrs.get('store_id', ''),
            attrs.get('cat_id', ''), attrs.get('dept_id', ''),
            {},
        )
        feature_rows.append(feat_row)
    feat_df = build_forecast_features_df(feature_rows)
    y_pred = model.predict(feat_df)
    y_pred = np.maximum(y_pred, 0.0)

    # Day-level metrics vs actuals
    day_abs_err = 0.0; day_sq_err = 0.0; day_abs_y = 0.0; n = 0
    for i, id_ in enumerate(horizon_ids):
        actual = actuals_map.get((id_, d_num), np.nan)
        if not np.isnan(actual):
            e = abs(actual - y_pred[i])
            day_abs_err += e
            day_sq_err += e * e
            day_abs_y += abs(actual)
            n += 1

    horizon_rows.append({
        'day_offset': day_offset + 1,
        'd_num': int(d_num),
        'date': str(cal_row['date']),
        'n_predictions': n,
        'MAE': day_abs_err / n if n > 0 else np.nan,
        'RMSE': float(np.sqrt(day_sq_err / n)) if n > 0 else np.nan,
        'WAPE': (day_abs_err / day_abs_y) if (n > 0 and day_abs_y > 0) else np.nan,
    })

    # Push predictions into buffer
    for i, id_ in enumerate(horizon_ids):
        buffer.push(id_, float(y_pred[i]))

horizon_df = pd.DataFrame(horizon_rows)
horizon_df.to_csv(REPORTS_DIR / "stage4_horizon_performance.csv", index=False)
print(f"  Saved stage4_horizon_performance.csv")
print(horizon_df.round(4).to_string(index=False))

# Summary: WAPE first week vs last week
first_week = horizon_df[horizon_df['day_offset'] <= 7]['WAPE'].mean()
last_week = horizon_df[horizon_df['day_offset'] >= 22]['WAPE'].mean()
print(f"\n  Mean WAPE days 1-7:  {first_week:.4f}")
print(f"  Mean WAPE days 22-28: {last_week:.4f}")
print(f"  Horizon degradation: {100.0*(last_week/first_week - 1):.1f}% increase")

del train_df, model, initial_sales_df, calendar_full, cal_window, price_lookup, actuals_df, buffer
gc.collect()

# =====================================================================
# PHASE 6: Held-out combination experiment (70/30 split)
# =====================================================================
print("\n[PHASE 6] Held-out combination experiment (70/30 item-store split)...")

shuffled = np.random.permutation(all_ids)
# Cap total ids used to stay within memory; use ~8,000 train ids (~2M rows cap)
n_train_exp = 8000
n_holdout_exp = min(3000, len(all_ids) - n_train_exp)
train_holdout_ids = set(shuffled[:n_train_exp])
holdout_ids = set(shuffled[n_train_exp:n_train_exp + n_holdout_exp])
print(f"  Train (capped): {len(train_holdout_ids):,} item-stores")
print(f"  Holdout (completely disjoint): {len(holdout_ids):,} item-stores")

# Use window_2 dates: train d_1-d_1885, test d_1886-d_1913
train_holdout_df = load_training_data(con, window['train_start'], window['train_end'], id_batch=list(train_holdout_ids))
if len(train_holdout_df) > 2_000_000:
    train_holdout_df = train_holdout_df.sort_values('d_num', ascending=False).head(2_000_000)
    train_holdout_df = train_holdout_df.sort_values(['id', 'd_num'])
print(f"  Train rows: {len(train_holdout_df):,}")

test_holdout_df = load_training_data(con, window['test_start'], window['test_end'], id_batch=list(holdout_ids))
print(f"  Test rows: {len(test_holdout_df):,}")

model_holdout = fit_lightgbm(train_holdout_df)

X_ho = test_holdout_df[FEATURE_COLS].copy()
y_ho_true = test_holdout_df[TARGET_COL].values
y_ho_pred = model_holdout.predict(X_ho)
m_holdout = evaluate_predictions(y_ho_true, y_ho_pred)
print(f"  Holdout WAPE={m_holdout['WAPE']:.4f} MAE={m_holdout['MAE']:.4f} RMSE={m_holdout['RMSE']:.4f}")

experiment_rows = [{
    'experiment': 'held_out_combination_70_30',
    'window': window['label'],
    'n_train_ids': len(train_holdout_ids),
    'n_holdout_ids': len(holdout_ids),
    'n_train_rows': len(train_holdout_df),
    'n_test_rows': len(test_holdout_df),
    'WAPE': m_holdout['WAPE'], 'MAE': m_holdout['MAE'], 'RMSE': m_holdout['RMSE'],
    'description': 'LightGBM trained on 70% of item-stores, tested on 30% completely unseen item-stores',
}]
experiment_df = pd.DataFrame(experiment_rows)
experiment_df.to_csv(REPORTS_DIR / "stage4_validation_experiment_results.csv", index=False)
print(f"  Saved stage4_validation_experiment_results.csv")

del train_holdout_df, test_holdout_df, X_ho, y_ho_true, y_ho_pred, model_holdout
gc.collect()

# =====================================================================
# PHASE 7: Model comparison — LightGBM vs baselines on held-out set
# =====================================================================
print("\n[PHASE 7] Model comparison on held-out set (LightGBM vs baselines)...")
models = get_all_models()
baseline_rows = []

# LightGBM on holdout (already computed above, but redo cleanly within this phase)
# Re-train LightGBM on train_holdout_ids, predict on holdout test
train_holdout_df2 = load_training_data(con, window['train_start'], window['train_end'], id_batch=list(train_holdout_ids))
if len(train_holdout_df2) > 2_000_000:
    train_holdout_df2 = train_holdout_df2.sort_values('d_num', ascending=False).head(2_000_000)
    train_holdout_df2 = train_holdout_df2.sort_values(['id', 'd_num'])

test_holdout_df2 = load_training_data(con, window['test_start'], window['test_end'], id_batch=list(holdout_ids))

for model_name, model in models.items():
    try:
        if model_name == 'lightgbm':
            model.fit(train_holdout_df2, FEATURE_COLS, CATEGORICAL_FEATURES)
        else:
            model.fit(train_holdout_df2, FEATURE_COLS)
        X_ho2 = test_holdout_df2[FEATURE_COLS].copy()
        y_pred = model.predict(X_ho2)
        y_true = test_holdout_df2[TARGET_COL].values
        m = evaluate_predictions(y_true, y_pred)
        baseline_rows.append({
            'experiment': 'held_out_combination_70_30',
            'window': window['label'],
            'model_name': model_name,
            'n_train_ids': len(train_holdout_ids),
            'n_holdout_ids': len(holdout_ids),
            'n_test_rows': len(test_holdout_df2),
            'MAE': m['MAE'], 'RMSE': m['RMSE'], 'WAPE': m['WAPE'],
        })
        print(f"  {model_name}: WAPE={m['WAPE']:.4f} MAE={m['MAE']:.4f} RMSE={m['RMSE']:.4f}")
    except Exception as exc:
        print(f"  {model_name}: FAILED — {exc}")
        baseline_rows.append({
            'experiment': 'held_out_combination_70_30',
            'window': window['label'],
            'model_name': model_name,
            'n_train_ids': len(train_holdout_ids),
            'n_holdout_ids': len(holdout_ids),
            'n_test_rows': len(test_holdout_df2),
            'MAE': np.nan, 'RMSE': np.nan, 'WAPE': np.nan,
            'error': str(exc),
        })

    del model
    gc.collect()

# Append baseline results to experiment CSV
baseline_df = pd.DataFrame(baseline_rows)
# Combine with experiment_df (experiment_df has lightgbm row too; avoid duplicate)
exp_no_lgbm = experiment_df[experiment_df.get('model_name', 'lightgbm') != 'lightgbm'] if 'model_name' in experiment_df.columns else experiment_df
# Add model_name column to experiment_df for consistency
experiment_df['model_name'] = 'lightgbm'
combined = pd.concat([experiment_df, baseline_df], ignore_index=True, sort=False)
combined.to_csv(REPORTS_DIR / "stage4_validation_experiment_results.csv", index=False)
print(f"  Saved stage4_validation_experiment_results.csv ({len(combined)} rows)")

# =====================================================================
# PHASE 8: Limitations & verdict
# =====================================================================
print("\n[PHASE 8] Computing verdict metrics...")

# Seen vs unseen gap (average across windows)
seen_wapes = seen_unseen_df[seen_unseen_df['group'].str.contains('seen')]['WAPE'].values
unseen_wapes = seen_unseen_df[seen_unseen_df['group'].str.contains('unseen')]['WAPE'].values
seen_unseen_gap = float(np.nanmean(unseen_wapes) - np.nanmean(seen_wapes)) if len(seen_wapes) and len(unseen_wapes) else np.nan
print(f"  Mean seen WAPE:   {np.nanmean(seen_wapes):.4f}")
print(f"  Mean unseen WAPE: {np.nanmean(unseen_wapes):.4f}")
print(f"  Seen→Unseen gap:  {seen_unseen_gap:+.4f} ({100.0*seen_unseen_gap/np.nanmean(seen_wapes):+.1f}% relative)")

# Horizon degradation
horizon_degradation_pct = float(100.0 * (last_week / first_week - 1))

# Holdout vs seen backtest comparison
holdout_wape = float(combined[combined['model_name'] == 'lightgbm']['WAPE'].iloc[0])

con.close()
print("\n" + "=" * 70)
print("Deep validation analysis complete. All CSVs saved to reports/.")
print("=" * 70)

# Phase 6.5 Planning Proposal: Platform Completion Roadmap

**Status:** READ-ONLY Assessment — No Implementation  
**Date:** 2026-12-07  
**Based on:** Architecture Audit (`reports/stage6_phase1_architecture_audit.md`), Phase 6.4 Completion, Current Codebase  

---

## Executive Summary

Phase 6.4 (Supplier Risk & Intelligence) is **COMPLETE** with all acceptance criteria met:
- ✅ 30,490 unique item-store combinations covered (100% portfolio coverage)
- ✅ 69,348 supplier assignments persisted (avg 2.27/item-store)
- ✅ Critical risk tier mathematically reachable (thresholds: Low=0.15, Medium=0.30, High=0.45, Critical=0.45)
- ✅ All 75 tests pass (33 supplier + 42 foundation/inventory/quantile)
- ✅ Stage 4/5 artifacts unchanged (hash-verified)
- ✅ Module 6 UI reflects full portfolio coverage across 6 tabs

**Overall Platform Readiness: ~55%** (up from 35% in architecture audit, driven by Module 6 completion)

This proposal identifies the remaining gaps across the 6-module platform and presents a phased completion roadmap.

---

## Current Module Status Matrix

| Module | Name | Audit Score | Current Status | Key Gaps Remaining |
|--------|------|-------------|----------------|-------------------|
| 1 | Executive Dashboard | 60% | Functional KPIs, basic layout | Drill-down navigation, trend sparklines, alert badges, scenario comparison |
| 2 | Forecast Accuracy | 25% | Basic forecast display | **Backtesting engine**, residual analysis, model comparison, accuracy trends |
| 3 | Inventory Plan | 45% | Full plan rendered (28-day horizon) | Horizon visualization, scenario toggles, export, what-if analysis |
| 4 | Demand Segmentation | 40% | Segment split (regular/intermittent) | Segment transition tracking, zero-demand deep dive, pattern classification |
| 5 | Replenishment Orders | 40% | Orders with supplier availability | Order bundling, supplier capacity constraints, approval workflow, PO generation |
| 6 | Supplier Risk & Intelligence | **~95%** | **COMPLETE** (6 tabs, full data) | Minor: trend annotations, export, supplier scorecards |
| 7 | Data Governance | 20% | Prototype protection, integrity checks | Lineage graph, schema registry, automated validation, audit trail |

---

## Detailed Gap Analysis by Module

### Module 1: Executive Dashboard — Gap Analysis

**Current Implementation (`app.py:139-298`):**
- KPI cards: total item-stores, safety stock (d1/d28), horizon demand, segment counts, avg service level
- Segment breakdown table
- Basic layout with 4-column KPI row

**Missing (from audit + code review):**
1. **Drill-down navigation** — Click KPI → navigate to Module 3/4/5 with context preserved
2. **Trend sparklines** — 28-day safety stock trend, demand trend, service level trend per segment
3. **Alert badges** — Critical risk supplier count, invalid data items, supplier unavailable items
4. **Scenario comparison toggle** — Compare current vs. alternative policy (lead time, service level)
5. **Time-period selector** — Day 1 / Day 28 / Average horizon view
6. **Export capability** — PDF executive summary, CSV KPI snapshot

**Effort:** Medium (2-3 weeks)

---

### Module 2: Forecast Accuracy — Gap Analysis

**Current Implementation (`app.py:300-462`):**
- Forecast vs actuals table (limited)
- Basic accuracy metrics (MAE, RMSE, MAPE)
- Item-store filter

**Missing (Critical — audit score 25%):**
1. **Backtesting infrastructure** — Walk-forward validation across historical windows
   - Rolling origin evaluation (d_1700-1913)
   - Multiple forecast horizons (1, 7, 14, 28 days)
   - Persistence of backtest results
2. **Residual analysis** — 
   - Residual distribution plots (histogram, Q-Q)
   - Autocorrelation of residuals (Ljung-Box)
   - Bias detection (mean residual ≠ 0)
   - Heteroscedasticity checks
3. **Model comparison** —
   - LightGBM vs. baseline (naive, seasonal naive, moving average)
   - Model card with hyperparameters, training window, features
   - Champion/challenger framework
4. **Accuracy trends** —
   - Accuracy by horizon day (degradation curve)
   - Accuracy by segment (regular vs intermittent)
   - Accuracy by category/department/store
   - Week-over-week accuracy drift detection
5. **Forecast explainability** —
   - Feature importance (SHAP values)
   - Prediction intervals / uncertainty bands
   - Counterfactual what-if

**Effort:** High (3-4 weeks) — **Highest priority per audit sequencing**

---

### Module 3: Inventory Plan — Gap Analysis

**Current Implementation (`app.py:464-705`):**
- Full 28-day plan table with pagination
- Day offset, horizon factor, safety stock, reorder point
- Filters: segment, criticality, data quality, actionable
- Supplier availability, deferred quantity display

**Missing:**
1. **Horizon visualization** —
   - Safety stock ramp chart (day 1→28)
   - Coverage days trend
   - Expected demand vs. safety stock stacked area
2. **Scenario toggles** —
   - Lead time slider (5-14 days) → live recalc
   - Service level selector (90%-99%)
   - Supplier availability override
   - Horizon degradation factor adjustment
3. **What-if analysis** —
   - Demand shock simulation (±20%, ±50%)
   - Supplier disruption scenario (single/dual source failure)
   - Critical item prioritization
4. **Export & reporting** —
   - CSV/Parquet download with filters applied
   - Scheduled report generation
   - Comparison view: current plan vs. previous run

**Effort:** Medium (2-3 weeks)

---

### Module 4: Demand Segmentation — Gap Analysis

**Current Implementation (`app.py:707-865`):**
- Segment summary table (regular vs intermittent)
- Zero rate distribution histogram
- Item-store count by segment

**Missing:**
1. **Segment transition tracking** —
   - Historical segment migration (regular ↔ intermittent)
   - Transition matrix across periods
   - New item-store onboarding classification
2. **Zero-demand deep dive** —
   - True zero vs. censored zero detection
   - Intermittency pattern classification (erratic, lumpy, smooth)
   - Croston/SBA method applicability flags
3. **Pattern classification** —
   - ADI (Average Demand Interval) & CV² calculation
   - Syntetos-Boylan classification (smooth, erratic, intermittent, lumpy)
   - Recommended forecasting method per pattern
4. **Segment-level policy linkage** —
   - Service level by segment (currently only critical IDs elevate)
   - Safety stock methodology by segment
   - Reorder policy differentiation

**Effort:** Medium (2-3 weeks)

---

### Module 5: Replenishment Orders — Gap Analysis

**Current Implementation (`app.py:867-1085`):**
- Recommended order quantities (fulfilled + deferred)
- Supplier availability status
- Deferred quantity tracking
- EOQ reference display

**Missing (from audit + Phase 6.4 integration):**
1. **Order bundling / lot sizing** —
   - Multi-item-store PO consolidation by supplier
   - Minimum order quantity (MOQ) enforcement
   - Container/truckload optimization
2. **Supplier capacity constraints** —
   - Supplier max capacity per period (from master data)
   - Allocation when demand > capacity
   - Priority-based fulfillment (critical items first)
3. **Approval workflow** —
   - Order review queue (high value, critical, deferred)
   - Digital approval chain (planner → manager → procurement)
   - Audit trail with timestamps
4. **Purchase Order generation** —
   - PO template with line items, delivery dates, terms
   - EDI/API integration stubs
   - PO tracking (sent, acknowledged, shipped, received)
5. **Integration with Supplier Risk (Module 6)** —
   - Risk-tier-based sourcing rules (avoid Critical for critical items)
   - Dual-sourcing enforcement for High/Critical risk suppliers
   - Performance-based allocation (shift volume to better performers)

**Effort:** High (3-4 weeks)

---

### Module 6: Supplier Risk & Intelligence — Gap Analysis

**Current Implementation (`app.py:1087-1485` + `supplier_simulation.py` + `data_access.py`):**
- **Tab 1: Risk Classification** — Supplier table with tier, scores, filters ✅
- **Tab 2: Performance Analysis** — Time series charts, period-over-period ✅
- **Tab 3: Replenishment Exposure** — Item-store dependency, single-source risk ✅
- **Tab 4: Management Insights** — KPI cards, concentration risk, recommendations ✅
- **Tab 5: Supplier Explorer** — Drill-down per supplier with details ✅
- **Tab 6: Data Governance** — Lineage, integrity, freshness, coverage ✅

**Minor Remaining:**
1. **Trend annotations** — Annotate performance charts with events (capacity changes, quality incidents)
2. **Supplier scorecards** — One-page PDF per supplier (quarterly)
3. **Export** — Risk classification CSV, performance data export
4. **Alerting** — Threshold-based notifications (risk tier degradation, performance drop >10%)

**Effort:** Low (1 week) — **Essentially complete**

---

### Module 7: Data Governance — Gap Analysis

**Current Implementation (`app.py:1487-1670`):**
- Prototype artifact protection (Stage 4/5 hash verification)
- Forecast integrity (mtime + SHA-256)
- Basic freshness indicators

**Missing (Critical — audit score 20%):**
1. **Data lineage graph** —
   - Visual DAG: M5 raw → Sales features → Stage 4 forecasts → Stage 5 plan → Module outputs
   - Column-level lineage for key metrics
   - Impact analysis (what breaks if source changes)
2. **Schema registry** —
   - Versioned schemas for all Parquet outputs
   - Schema evolution tracking (added/removed/changed columns)
   - Compatibility checks (backward/forward)
3. **Automated validation pipeline** —
   - Row count thresholds per dataset
   - Nullability constraints
   - Range checks (safety_stock ≥ 0, service_level ∈ [0,1])
   - Referential integrity (item-store keys across datasets)
   - Freshness SLAs (forecast age < 24h, plan age < 48h)
4. **Audit trail** —
   - Immutable log of all pipeline runs (timestamp, config hash, outputs)
   - Manual override tracking
   - Data quality issue log with resolution status
5. **Access control / governance metadata** —
   - Data classification (PII, confidential, public)
   - Retention policies
   - Owner/steward assignments per dataset

**Effort:** High (3-4 weeks)

---

## Cross-Cutting Concerns

### 1. Configuration Externalization (Partially Done)
- ✅ `config/policy.yaml` exists with key parameters
- ❌ Not all modules read from it (hardcoded in `inventory_engine.py`, `stage5_inventory.py`, `supplier_simulation.py`)
- ❌ No runtime config reload / hot-swap
- ❌ No environment-specific overrides (dev/staging/prod)

### 2. Error Boundaries & Loading States
- ❌ No global error boundary in Streamlit app
- ❌ Per-tab error isolation (one tab crash kills whole app)
- ❌ Skeleton loaders / progressive disclosure for large tables

### 3. Test Infrastructure
- ✅ 75 tests passing (33 supplier + 42 foundation)
- ❌ No integration tests (end-to-end pipeline)
- ❌ No performance benchmarks (query latency, memory)
- ❌ No visual regression tests for charts

### 4. Deployment Readiness
- ❌ No Dockerfile / containerization
- ❌ No requirements pinning / lockfile (only `requirements.txt`)
- ❌ No CI/CD pipeline
- ❌ No health check endpoint
- ❌ No secrets management pattern

---

## Approval Gates Status (from Architecture Audit)

| Gate | Description | Status | Decision Needed |
|------|-------------|--------|-----------------|
| 1 | Lead Time Policy (7 days assumed) | **Documented** in policy.yaml | Confirm or adjust |
| 2 | Service Level Targets (95%/97.5%) | **Documented** in policy.yaml | Confirm or adjust |
| 3 | Uncertainty Quantification Mode | **Not implemented** | Choose: parametric / bootstrap / conformal / none |
| 4 | On-Hand Inventory Source | **Simulated** (SHA-256) | Real data integration plan |
| 5 | Cost Parameters ($50/20%/$1) | **Documented** in policy.yaml | Confirm or calibrate |
| 6 | Supplier Data Strategy | **Simulated** (20 suppliers) | Real master data onboarding |
| 7 | Output Naming Convention | **v2 suffix** (prototype protected) | Finalize production naming |
| 8 | Streamlit Deployment Target | **Local only** | Cloud (Streamlit Cloud, AWS, Azure, GCP) |

**All 8 gates require explicit stakeholder sign-off before production deployment.**

---

## Phased Implementation Roadmap

Based on architecture audit sequencing (8-9 weeks) + Phase 6.4 completion:

### Phase 6.5.1: Foundation Hardening (Weeks 1-2)
**Goal:** Stabilize platform for parallel module development

| Task | Owner | Effort | Dependencies |
|------|-------|--------|--------------|
| DAL hardening: connection pooling, query timeouts, retry logic | Backend | 3 days | — |
| Full config externalization (all modules → policy.yaml) | Backend | 3 days | Gate 1,2,5 |
| Global error boundaries + per-tab isolation | Frontend | 2 days | — |
| Skeleton loaders + progressive table loading | Frontend | 2 days | — |
| CI pipeline: lint, type-check, unit tests, schema validation | DevOps | 3 days | — |
| Integration test harness (pipeline end-to-end) | QA | 3 days | — |

**Deliverable:** Stable, configurable, testable platform foundation

---

### Phase 6.5.2: Module 2 — Forecast Accuracy Engine (Weeks 3-4)
**Goal:** Production-grade forecast validation & model governance

| Task | Owner | Effort | Dependencies |
|------|-------|--------|--------------|
| Backtesting engine: rolling origin, multi-horizon | Data Science | 5 days | Phase 6.5.1 |
| Residual analysis suite (distribution, ACF, bias, hetero) | Data Science | 3 days | Backtesting |
| Model comparison framework (champion/challenger) | Data Science | 3 days | Backtesting |
| Accuracy trend dashboards (by horizon, segment, category) | Frontend | 3 days | Backtesting |
| Forecast explainability (SHAP, prediction intervals) | Data Science | 4 days | Model access |
| Persist backtest results + model cards | Backend | 2 days | — |

**Deliverable:** Module 2 at 85%+ readiness with audit trail

---

### Phase 6.5.3: Module 1 + Module 7 Parallel (Weeks 5-6)
**Goal:** Executive experience + Governance backbone

#### Module 1: Executive Dashboard (Week 5)
| Task | Owner | Effort |
|------|-------|--------|
| Drill-down navigation (KPI → detail modules) | Frontend | 3 days |
| Trend sparklines (28-day mini charts) | Frontend | 2 days |
| Alert badges (critical risk, invalid data, unavailable) | Frontend | 2 days |
| Scenario comparison toggle (policy what-if) | Frontend + Backend | 3 days |
| Export (PDF executive summary, CSV snapshot) | Frontend | 2 days |

#### Module 7: Data Governance (Week 5-6)
| Task | Owner | Effort |
|------|-------|--------|
| Data lineage graph (visual DAG, column-level) | Frontend + Backend | 4 days |
| Schema registry (versioning, compatibility checks) | Backend | 3 days |
| Automated validation pipeline (row counts, ranges, RI, freshness) | Backend | 4 days |
| Audit trail (immutable run log, override tracking) | Backend | 3 days |
| Governance metadata (classification, retention, ownership) | Backend | 2 days |

**Deliverable:** Module 1 at 90%, Module 7 at 80% readiness

---

### Phase 6.5.4: Module 3 + Module 4 Parallel (Weeks 7-8)
**Goal:** Deep inventory & demand intelligence

#### Module 3: Inventory Plan (Week 7)
| Task | Owner | Effort |
|------|-------|--------|
| Horizon visualization (safety stock ramp, coverage trend) | Frontend | 3 days |
| Scenario toggles (lead time, SL, supplier avail, degradation) | Frontend + Backend | 4 days |
| What-if analysis (demand shock, supplier disruption) | Backend | 3 days |
| Export & scheduled reports | Frontend + Backend | 2 days |

#### Module 4: Demand Segmentation (Week 7-8)
| Task | Owner | Effort |
|------|-------|--------|
| Segment transition tracking (migration matrix) | Backend | 3 days |
| Zero-demand deep dive (true/censored, pattern classification) | Data Science | 4 days |
| ADI/CV² + Syntetos-Boylan classification | Data Science | 3 days |
| Segment-level policy linkage | Backend | 2 days |

**Deliverable:** Module 3 at 90%, Module 4 at 85% readiness

---

### Phase 6.5.5: Module 5 + Integration (Weeks 8-9)
**Goal:** Actionable replenishment + end-to-end validation

#### Module 5: Replenishment Orders (Week 8)
| Task | Owner | Effort |
|------|-------|--------|
| Order bundling / PO consolidation by supplier | Backend | 4 days |
| Supplier capacity constraints + priority allocation | Backend | 3 days |
| Approval workflow (review queue, digital chain, audit) | Frontend + Backend | 4 days |
| PO generation (template, EDI stubs, tracking) | Backend | 3 days |
| Module 6 risk integration (risk-based sourcing rules) | Backend | 2 days |

#### Integration Testing & Hardening (Week 9)
| Task | Owner | Effort |
|------|-------|--------|
| End-to-end pipeline test (M5 → forecasts → plan → orders → supplier) | QA | 3 days |
| Performance benchmarks (query latency <2s, memory <6GB) | DevOps | 2 days |
| Visual regression tests (chart snapshots) | QA | 2 days |
| Security review (secrets, injection, access control) | Security | 2 days |
| Documentation & runbooks | All | 2 days |
| Stakeholder demo & sign-off | PM | 1 day |

**Deliverable:** Platform at 85%+ overall readiness, production-deployable

---

## Resource Estimation

| Role | Weeks 1-2 | Weeks 3-4 | Weeks 5-6 | Weeks 7-8 | Weeks 8-9 | Total Person-Weeks |
|------|-----------|-----------|-----------|-----------|-----------|-------------------|
| Backend Engineer | 2 | 1 | 1.5 | 1.5 | 1.5 | 7.5 |
| Frontend Engineer | 1 | 0.5 | 2 | 2 | 1 | 6.5 |
| Data Scientist | 0 | 2.5 | 0 | 1.5 | 0 | 4.0 |
| DevOps/Platform | 1.5 | 0 | 0 | 0 | 1 | 2.5 |
| QA Engineer | 0.5 | 0 | 0 | 0 | 2 | 2.5 |
| **Total** | **5** | **4** | **3.5** | **5** | **5.5** | **23** |

**Estimated Calendar Duration:** 9 weeks (with parallelization)  
**Estimated Cost:** ~23 person-weeks

---

## Risk Register

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Module 2 backtesting requires Stage 4 model artifacts not available | Medium | High | Verify model persistence early; build synthetic backtest if needed |
| Real supplier data onboarding (Gate 6) delayed | High | Medium | Keep simulated provider as fallback; design adapter pattern |
| Uncertainty quantification (Gate 3) scope creep | Medium | Medium | Time-box to 1 week; defer advanced methods to Phase 7 |
| Streamlit deployment target (Gate 8) undecided | High | Low | Default to Streamlit Cloud; containerize for portability |
| Performance degradation at 30K item-stores × 28 days | Low | High | Benchmark early; DuckDB partitioning; batch processing |
| Scope creep from stakeholder feedback | High | Medium | Freeze scope at Phase 6.5 start; park new requests for Phase 7 |

---

## Decision Required: Go/No-Go for Phase 6.5

### Prerequisites for Start:
1. ✅ Phase 6.4 complete and validated (DONE)
2. ⏳ **All 8 approval gates signed off** (PENDING)
3. ⏳ Resource allocation confirmed (23 person-weeks)
4. ⏳ Phase 6.5 scope frozen (this proposal)

### Recommended Next Steps:
1. **Week 0:** Circulate this proposal + approval gates to stakeholders
2. **Week 0:** Schedule gate review meetings (1 per gate, 30 min each)
3. **Week 0:** Confirm team allocation and sprint cadence
4. **Week 1:** Begin Phase 6.5.1 Foundation Hardening

---

## Appendix: File Inventory for Implementation Reference

### Core Engine Files (Read-Only in Phase 6.5)
- `src/inventory_engine.py` — Simulation engine (policy, providers, compute)
- `src/stage5_inventory.py` — Production engine (batched, 30K item-stores)
- `src/supplier_simulation.py` — Supplier master, assignments, performance, risk
- `src/data_access.py` — DAL with supplier intelligence methods

### Configuration
- `config/policy.yaml` — Externalized policy parameters
- `config/` — Add: `schema_registry/`, `validation_rules/`, `governance/`

### Dashboard
- `app.py` — 7-module Streamlit app (3,542 lines)
- Modules: Executive, Forecast Accuracy, Inventory Plan, Demand Segmentation, Replenishment, Supplier Risk, Data Governance

### Tests
- `tests/test_phase6_4_supplier.py` — 33 supplier tests
- `tests/` — 42 foundation/inventory/quantile tests

### Outputs (Persisted)
- `data/processed/forecasting/stage5_inventory_plan_v2.parquet` — 853,720 rows
- `data/processed/supplier_intelligence/` — 4 Parquet files (master, assignments, performance, risk)
- `data/processed/forecasting/stage4_forecasts_*.parquet` — Stage 4 forecasts (read-only)

---

**End of Phase 6.5 Planning Proposal**  
*This is a READ-ONLY assessment. No implementation has occurred.*
# AI Inventory Intelligence

**Enterprise-grade Inventory Optimization & Demand Forecasting Platform**

A Streamlit-based analytics platform for advanced inventory management using LightGBM forecasting models and DuckDB analytics.

---

## Business Problem

Traditional inventory management struggles with:
- Demand variability and forecast uncertainty
- Multi-echelon supply chain complexity
- Supplier concentration risk
- Safety stock optimization across 30,490 item-stores

This platform provides data-driven solutions using machine learning to optimize inventory policies and mitigate supply chain risks.

---

## Seven Application Modules

### 1. Executive Dashboard
Inventory valuation, safety stock buffers, and operational health metrics across 30,490 item-stores. Features:
- Key Risk Indicators (KRIs)
- Inventory health KPIs
- Executive-level summary views

### 2. Demand Forecasting
LightGBM global recursive forecasts with P10/P50/P90 uncertainty bands (28-day horizon). Features:
- Quantile forecasting for risk-aware planning
- Rolling-origin backtest validation (WAPE 0.7487)
- Forecast trajectory visualization

### 3. Inventory Optimization
Safety stock, reorder points, coverage days, and segment-differentiated policies across 30,490 item-stores. Features:
- EOQ-based optimization
- Service level differentiation (95%/97.5%)
- Policy simulation capabilities

### 4. Scenario Simulator
Interactive policy simulation with supplier constraints and demand scenarios. Features:
- Monte Carlo simulation
- Supplier risk integration
- Coverage analysis under disruption scenarios

### 5. Replenishment & Purchase Orders
Reorder point generation and purchase order recommendations. Features:
- Automated ROP calculation
- Lead time integration
- Order quantity recommendations

### 6. Supplier Risk & Intelligence
Supplier concentration analysis, risk KPIs, and portfolio coverage metrics. Features:
- Herfindahl-Hirschman Index (HHI) analysis
- Critical/High risk supplier identification
- Single-source exposure tracking

### 7. Audit & Governance
Model versioning, policy tracking, and forecast lineage. Features:
- Model metadata tracking
- Policy change history
- Audit trail generation

---

## Technology Stack

| Component | Technology |
|-----------|------------|
| **Frontend** | Streamlit 1.68+ |
| **Visualization** | Plotly 5.20+ |
| **Database** | DuckDB 1.2+ |
| **ML Framework** | LightGBM 4.5+ |
| **Data Processing** | Pandas 2.2+, NumPy 2.0+ |
| **Statistics** | SciPy 1.13+ |

---

## Data Setup Required

⚠️ **This repository contains application code only. The application DOES NOT run without external data sources.**

**What is included:**
- Source code (`app.py`, `src/`, `config/`)
- Configuration files (`.streamlit/config.toml`, `requirements.txt`)
- Documentation (`README.md`, `DATA_SETUP.md`)

**What is NOT included (excluded via .gitignore):**
- Raw data files (M5 datasets, CSVs)
- Processed Parquet files and DuckDB database
- Trained LightGBM models
- All checkpoints

**Total data size: ~4.1 GB** — This exceeds GitHub's 1 GB limit and Streamlit Cloud's capacity.

**For deployment:** See [DATA_SETUP.md](./DATA_SETUP.md) for detailed instructions on obtaining and generating the required resources.

---

## Installation

```bash
# Clone the repository
git clone https://github.com/your-org/AI-Inventory-Intelligence.git
cd AI-Inventory-Intelligence

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

---

## Quick Start

```bash
# Run the application (after setting up data - see DATA_SETUP.md)
streamlit run app.py
```

The application will open in your browser at `http://localhost:8501`.

**Note:** Without data files, the app will show warnings and limited functionality. See [DATA_SETUP.md](./DATA_SETUP.md) to set up your data environment.

---

## Configuration

Policy parameters can be configured via `config/policy.yaml`:

```yaml
lead_time_days: 7
review_period_days: 7
service_level_regular: 0.95
service_level_critical: 0.975
horizon_days: 28
ordering_cost: 50.0
holding_cost_rate: 0.2
```

---

## Project Structure

```
AI-Inventory-Intelligence/
├── app.py                      # Main Streamlit application
├── requirements.txt            # Python dependencies
├── .streamlit/
│   └── config.toml            # Streamlit configuration (light theme)
├── config/
│   └── policy.yaml            # Policy parameters
├── data/
│   ├── raw/                     # M5 raw data (4+ files)
│   ├── processed/
│   │   ├── forecasting/         # Processed forecasts and features
│   │   ├── supplier_intelligence/
│   │   └── chunks_rebuild/
│   └── dashboard_summaries_candidate/
├── models/                      # LightGBM models (28+ files)
├── checkpoints/                 # Training checkpoints (2 files)
├── src/
│   ├── config.py                # Central configuration
│   ├── model_registry.py        # Model loading utilities
│   ├── data_access.py           # Data loading layer
│   ├── inventory_engine.py      # Inventory optimization logic
│   └── ...
└── tests/                       # Test suite
```

---

## Development

### Running Tests
```bash
pytest tests/
```

### Data Pipeline
Data processing and model training is handled by scripts in `src/`:
- `run_phase2_training.py` - Model training
- `rebuild_full.py` - End-to-end data processing
- `generate_reports.py` - Report generation

---

## License

This project is for internal enterprise use. Contact the maintainers for licensing Information.

---

## Version History

- **v1.0** - Initial release with full inventory intelligence suite
  - Executive Dashboard
  - Demand Forecasting with LightGBM
  - Inventory Optimization module
  - Scenario Simulator
  - Replenishment & PO generation
  - Supplier Risk analytics
  - Audit & Governance
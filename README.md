# AI Inventory Intelligence

A Streamlit-based inventory analytics and decision-support platform combining demand forecasting, inventory policy optimization, scenario analysis, replenishment planning, and supplier risk intelligence.

> **Repository status:** Public, code-only repository. The application requires external datasets, processed data, and trained model artifacts that are intentionally not stored in GitHub.

## Platform modules

1. **Executive Dashboard** — inventory health indicators, valuation, safety-stock buffers, and operational summaries.
2. **Demand Forecasting** — global LightGBM forecasting with P10/P50/P90 quantile outputs and a 28-day forecast horizon.
3. **Inventory Optimization** — safety stock, reorder points, coverage, and segment-aware inventory policies.
4. **Scenario Simulator** — interactive demand and supplier-constraint scenarios for policy analysis.
5. **Replenishment & Purchase Orders** — reorder recommendations, lead-time inputs, and suggested order quantities.
6. **Supplier Risk & Intelligence** — supplier concentration, delivery and quality indicators, and risk classification.
7. **Audit & Governance** — model registry information, policy configuration, data lineage, and system health.

## Technical architecture

| Layer | Technologies | Responsibility |
|---|---|---|
| User interface | Streamlit | Interactive application and navigation |
| Analytics and visualization | Pandas, NumPy, Plotly, SciPy | Data preparation, metrics, statistical calculations, and charts |
| Forecasting | LightGBM | Global and quantile demand forecasting |
| Data storage and querying | DuckDB, Parquet, CSV | Analytical tables and persisted pipeline outputs |
| Configuration | YAML | Inventory policy parameters |
| Application logic | Python | Data access, forecasting, inventory logic, validation, and reporting |

### High-level data flow

```text
M5 source data
    ↓
Data preparation and feature engineering
    ↓
LightGBM forecasting and quantile outputs
    ↓
Inventory planning and supplier intelligence
    ↓
DuckDB / Parquet analytical outputs
    ↓
Seven Streamlit application modules
```

## Data requirements

This repository contains application code, configuration, and setup documentation. It does **not** contain project datasets or runtime artifacts.

Excluded resources include:
- Raw M5 CSV files
- Processed Parquet datasets and DuckDB database
- Trained LightGBM model files
- Training checkpoints and intermediate artifacts

The full local project data footprint has been estimated at approximately **4.1 GB**. Exact storage requirements depend on generated artifacts and local pipeline state.

The application expects files under paths defined in `src/config.py`, including `data/raw/`, `data/processed/forecasting/`, `data/processed/supplier_intelligence/`, and `models/`.

See **[DATA_SETUP.md](./DATA_SETUP.md)** before attempting to run the application.

**Methodology note:** The application describes supplier master, assignment, performance, and risk data as synthetic/simulated demonstration data. They should not be interpreted as verified real-world supplier records or actual supplier performance.

## Getting started

Clone the repository:

```bash
git clone https://github.com/ismailvankhar789-wq/AI-Inventory-Intelligence.git
cd AI-Inventory-Intelligence
```

Create a virtual environment and install dependencies:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

After obtaining or generating the required data and model artifacts as described in [DATA_SETUP.md](./DATA_SETUP.md), launch the app:

```bash
streamlit run app.py
```

The local Streamlit server normally opens at http://localhost:8501.

> Running without the required data and model artifacts will result in missing-data warnings, empty or fallback displays, and unavailable forecasting or optimization functionality. Installing dependencies alone is not sufficient to reproduce the full application.

## Repository structure

```text
AI-Inventory-Intelligence/
├── app.py
├── requirements.txt
├── README.md
├── DATA_SETUP.md
├── .streamlit/
│   └── config.toml
├── config/
│   └── policy.yaml
└── src/
    ├── config.py
    ├── data_access.py
    ├── data_pipeline.py
    ├── forecasting_models.py
    ├── inventory_engine.py
    ├── model_registry.py
    ├── run_inference.py
    └── sql/
```

## Deployment status

The source repository is public, but a live hosted application is **not yet available**. Hosting requires an environment with sufficient memory, CPU, and access to the excluded data and model artifacts. These resources should remain outside the public source repository.

## Project notes

- Inventory policy defaults are maintained in `config/policy.yaml`.
- Centralized file locations and application constants are maintained in `src/config.py`.
- Forecasting, inventory, data-access, validation, and reporting logic are organized under `src/`.
- The reported WAPE value of 0.7487 is a project backtesting result; interpret it in the context of its evaluation horizon, sampling, and metric definition.

## License

No open-source license is currently included. Unless a license is added, reuse and redistribution are not granted by this repository.

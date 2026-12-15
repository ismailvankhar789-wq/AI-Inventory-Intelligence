# Data Setup Guide

This guide describes the external resources required to run the AI Inventory Intelligence application.

> **Important:** This public repository contains source code and documentation only. It does not include the M5 datasets, processed Parquet files, DuckDB database, trained LightGBM models, or training checkpoints. Installing Python dependencies alone will not produce a fully working application.

## 1. Required resources

### Raw M5 data

The application expects these files under `data/raw/`:

- `sales_train_validation.csv` — historical item-store sales.
- `sell_prices.csv` — item/store price history.
- `calendar.csv` — calendar, event, and promotion information.

Dataset access:
- [M5 Forecasting Accuracy — DrivenData](https://www.drivendata.org/competitions/m5-forecasting-accuracy/data)
- [M5 Forecasting Accuracy — Kaggle](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data)

Access may require registration and acceptance of the dataset or competition terms.

### Processed data

The application expects generated files in the locations configured in `src/config.py`, including:

**Forecasting and inventory outputs**
- `data/processed/forecasting/stage4_forecasts_global_lightgbm_window2.parquet`
- `data/processed/forecasting/sales_features_rebuilt.parquet`
- `data/processed/forecasting/stage5_inventory_plan_v2.parquet`
- `data/processed/forecasting/inventory_analytics.duckdb`
- `data/processed/forecasting/stage5_segment_summary_v2.csv`

**Supplier intelligence outputs**
- `data/processed/supplier_intelligence/supplier_master.parquet`
- `data/processed/supplier_intelligence/supplier_assignments.parquet`
- `data/processed/supplier_intelligence/supplier_performance.parquet`
- `data/processed/supplier_intelligence/supplier_risk_classification.parquet`

These are project-generated artifacts, not files included in this repository.

### Trained models

Forecasting functionality also depends on model artifacts under `models/`, including global and quantile LightGBM models. The precise set of required artifacts depends on the model registry and the selected application functionality.

Training can be computationally expensive. Do not run training or rebuild scripts simply to test the application; first review the relevant script, inputs, expected outputs, and resource requirements.

## 2. Expected directory layout

The following is a conceptual layout of the local runtime resources. The folders and data files are not part of this public repository.

```text
AI-Inventory-Intelligence/
├── data/
│   ├── raw/
│   │   ├── sales_train_validation.csv
│   │   ├── sell_prices.csv
│   │   └── calendar.csv
│   └── processed/
│       ├── forecasting/
│       │   ├── stage4_forecasts_global_lightgbm_window2.parquet
│       │   ├── sales_features_rebuilt.parquet
│       │   ├── stage5_inventory_plan_v2.parquet
│       │   ├── inventory_analytics.duckdb
│       │   └── stage5_segment_summary_v2.csv
│       └── supplier_intelligence/
│           ├── supplier_master.parquet
│           ├── supplier_assignments.parquet
│           ├── supplier_performance.parquet
│           └── supplier_risk_classification.parquet
├── models/
│   └── trained LightGBM model artifacts
├── config/
│   └── policy.yaml
└── src/
    └── application and pipeline code
```

## 3. Install the application dependencies

Use Python in a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

This installs the declared Python packages. It does not download the M5 dataset, create processed data, build the DuckDB database, or train models.

## 4. Run the application

Only after the required data, database, and model artifacts have been supplied in the expected locations:

```powershell
streamlit run app.py
```

The local Streamlit interface normally opens at http://localhost:8501.

Without the required runtime resources, some pages may show missing-data warnings, empty/fallback values, or unavailable forecasting and optimization functionality.

## 5. Data size and hosting considerations

The full local project data footprint has previously been estimated at approximately **4.1 GB**. The exact size depends on the local processed files and model artifacts.

The public GitHub repository intentionally excludes these resources. GitHub is being used to host source code and documentation, not the runtime dataset or model bundle.

A hosted deployment therefore needs a separate plan for:
- Storing and securely accessing the data and model artifacts.
- Providing sufficient memory, CPU, disk, and startup time for the app.
- Configuring the application to find those artifacts without embedding credentials or private storage URLs in source code.

Hosting provider limits and pricing change. Confirm the current plan limits before selecting a provider. No live deployment is configured by this guide.

## 6. Pipeline and model generation

The repository includes pipeline-related Python scripts under `src/`, but this guide does not prescribe a one-command rebuild. The pipeline includes multiple stages and can involve substantial memory, CPU, and disk usage.

Before running any pipeline or training script, establish its required inputs, execution order, expected outputs, and resource requirements. Reuse existing valid artifacts where possible.

## 7. Supplier data methodology

Supplier intelligence outputs are described in the application as synthetic/simulated demonstration data. Supplier risk scores and performance values should not be interpreted as verified real-world supplier records.

## Related documentation

- [README.md](./README.md) — project overview, modules, architecture, and local startup instructions.
- [src/config.py](./src/config.py) — source-defined runtime paths and configuration constants.

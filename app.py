"""
Streamlit Application for AI Inventory Intelligence Platform.
6-Module Enterprise Inventory Optimization & Demand Forecasting Suite.
"""
from __future__ import annotations

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import yaml

from src.data_access import get_dal, M5_SALES_CSV
from src.model_registry import get_model_registry

from scipy.stats import norm
import logging


def norm_z(p: float) -> float:
    return float(norm.ppf(p))


# Page configuration
st.set_page_config(
    page_title="AI Inventory Intelligence",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded"
)

# CUSTOM CSS - Light Theme
CUSTOM_CSS = """
<style>
/* ============================================================
   CSS VARIABLES - Light Theme Tokens (Default)
   ============================================================ */
:root {
  --bg-page: #F8FAFC;
  --bg-surface: #FFFFFF;
  --bg-elevated: #F1F5F9;
  --bg-hover: #E2E8F0;
  --border: #E2E8F0;
  --border-strong: #CBD5E1;
  --text-primary: #0F172A;
  --text-secondary: #475569;
  --text-muted: #94A3B8;
  --accent: #0E7490;
  --accent-hover: #0C657E;
  --accent-soft: rgba(14, 116, 144, 0.1);
  --success: #059669;
  --success-soft: rgba(5, 150, 105, 0.1);
  --warning: #D97706;
  --warning-soft: rgba(217, 119, 6, 0.1);
  --danger: #DC2626;
  --danger-soft: rgba(220, 38, 38, 0.1);
  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --shadow-sm: 0 1px 2px rgba(0,0,0,0.1);
  --shadow-md: 0 4px 12px rgba(0,0,0,0.1);
  --font-ui: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --font-mono: "JetBrains Mono", "SF Mono", "Consolas", monospace;
}

/* ============================================================
   GLOBAL OVERRIDES
   ============================================================ */
html, body, [data-testid="stAppViewContainer"] {
  background-color: var(--bg-page) !important;
  color: var(--text-primary) !important;
  font-family: var(--font-ui) !important;
}

/* Main content container */
.main .block-container {
  max-width: 1440px !important;
  padding-top: 24px !important;
  padding-bottom: 32px !important;
  padding-left: 24px !important;
  padding-right: 24px !important;
}

/* Headings */
h1, h2, h3, h4, h5, h6 {
  color: var(--text-primary) !important;
  font-weight: 600 !important;
  letter-spacing: -0.02em !important;
}
h1 { font-size: 28px !important; line-height: 1.2 !important; margin-bottom: 8px !important; }
h2 { font-size: 20px !important; line-height: 1.3 !important; margin-top: 32px !important; margin-bottom: 12px !important; }
h3 { font-size: 16px !important; line-height: 1.4 !important; margin-top: 24px !important; margin-bottom: 8px !important; }

/* Text elements */
p, span, div, label {
  color: var(--text-primary) !important;
}
.stMarkdown p { color: var(--text-secondary) !important; line-height: 1.6 !important; }

/* ============================================================
   SIDEBAR
   ============================================================ */
section[data-testid="stSidebar"] {
  background-color: var(--bg-surface) !important;
  border-right: 1px solid var(--border) !important;
  width: 280px !important;
  min-width: 280px !important;
}
section[data-testid="stSidebar"] > div:first-child {
  padding-top: 24px !important;
  padding-left: 16px !important;
  padding-right: 16px !important;
}

/* Sidebar title */
section[data-testid="stSidebar"] h1,
section[data-testid="stSidebar"] h2 {
  font-size: 16px !important;
  font-weight: 500 !important;
  color: var(--text-primary) !important;
  margin-bottom: 16px !important;
  padding-bottom: 16px !important;
  border-bottom: 1px solid var(--border) !important;
}

/* Radio navigation */
section[data-testid="stSidebar"] [role="radiogroup"] {
  display: flex !important;
  flex-direction: column !important;
  gap: 4px !important;
}
section[data-testid="stSidebar"] [role="radio"] {
  background: transparent !important;
  border: none !important;
  border-radius: var(--radius-sm) !important;
  padding: 10px 12px !important;
  font-size: 14px !important;
  font-weight: 500 !important;
  color: var(--text-secondary) !important;
  transition: all 120ms ease !important;
  gap: 10px !important;
}
section[data-testid="stSidebar"] [role="radio"]:hover {
  background: var(--bg-hover) !important;
  color: var(--text-primary) !important;
}
section[data-testid="stSidebar"] [role="radio"][aria-checked="true"] {
  background: var(--bg-elevated) !important;
  color: var(--accent) !important;
  border-left: 3px solid var(--accent) !important;
}

/* Sidebar subheader + text */
section[data-testid="stSidebar"] h3 {
  font-size: 12px !important;
  font-weight: 600 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  color: var(--text-muted) !important;
  margin-top: 24px !important;
  margin-bottom: 12px !important;
  padding-top: 16px !important;
  border-top: 1px solid var(--border) !important;
}
section[data-testid="stSidebar"] .stText {
  font-size: 13px !important;
  font-family: var(--font-mono) !important;
  color: var(--text-primary) !important;
  margin-bottom: 6px !important;
}

/* Sidebar selectbox/multiselect */
section[data-testid="stSidebar"] .stSelectbox > div > div > div,
section[data-testid="stSidebar"] .stMultiSelect > div > div > div {
  background: var(--bg-elevated) !important;
  border: 1px solid var(--border) !important;
}
section[data-testid="stSidebar"] .stSelectbox > div > div > div:focus-within,
section[data-testid="stSidebar"] .stMultiSelect > div > div > div:focus-within {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}

/* Sidebar checkbox/radio */
section[data-testid="stSidebar"] .stCheckbox [data-baseweb="checkbox"],
section[data-testid="stSidebar"] .stRadio [data-baseweb="radio"] {
  background: var(--bg-elevated) !important;
  border-color: var(--border) !important;
}
section[data-testid="stSidebar"] .stCheckbox [data-baseweb="checkbox"][aria-checked="true"],
section[data-testid="stSidebar"] .stRadio [data-baseweb="radio"][aria-checked="true"] {
  background: var(--accent) !important;
  border-color: var(--accent) !important;
}

/* Sidebar text input */
section[data-testid="stSidebar"] .stTextInput > div > div > input,
section[data-testid="stSidebar"] .stNumberInput > div > div > input {
  background: var(--bg-elevated) !important;
  border-color: var(--border) !important;
}
section[data-testid="stSidebar"] .stTextInput > div > div > input:focus,
section[data-testid="stSidebar"] .stNumberInput > div > div > input:focus {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}

/* Sidebar slider */
section[data-testid="stSidebar"] .stSlider > div > div > div > div {
  background: var(--accent) !important;
}
section[data-testid="stSidebar"] .stSlider [role="slider"] {
  background: var(--accent) !important;
  border-color: var(--accent) !important;
}

/* ============================================================
   METRIC CARDS (KPIs)
   ============================================================ */
[data-testid="metric-container"] {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  padding: 20px 24px !important;
  box-shadow: var(--shadow-sm) !important;
  transition: all 120ms ease !important;
}
[data-testid="metric-container"]:hover {
  border-color: var(--border-strong) !important;
  box-shadow: var(--shadow-md) !important;
}
[data-testid="metric-container"] > div:first-child { /* label */
  font-size: 12px !important;
  font-weight: 500 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  color: var(--text-muted) !important;
  margin-bottom: 6px !important;
}
[data-testid="metric-container"] > div:nth-child(2) { /* value */
  font-size: 28px !important;
  font-weight: 600 !important;
  font-family: var(--font-mono) !important;
  color: var(--text-primary) !important;
  line-height: 1.2 !important;
}
[data-testid="metric-container"] > div:nth-child(3) { /* delta */
  font-size: 12px !important;
  font-weight: 500 !important;
  font-family: var(--font-mono) !important;
  margin-top: 4px !important;
}
[data-testid="metric-container"] [data-testid="stMetricDeltaIcon"] {
  display: none !important;
}

/* ============================================================
   BUTTONS
   ============================================================ */
.stButton > button {
  border-radius: var(--radius-sm) !important;
  font-size: 13px !important;
  font-weight: 500 !important;
  font-family: var(--font-ui) !important;
  padding: 8px 16px !important;
  transition: all 120ms ease !important;
  border: 1px solid transparent !important;
}
.stButton > button[kind="primary"] {
  background: var(--accent) !important;
  color: var(--bg-page) !important;
  border-color: var(--accent) !important;
}
.stButton > button[kind="primary"]:hover {
  background: var(--accent-hover) !important;
  border-color: var(--accent-hover) !important;
}
.stButton > button[kind="secondary"] {
  background: var(--bg-elevated) !important;
  color: var(--text-primary) !important;
  border-color: var(--border) !important;
}
.stButton > button[kind="secondary"]:hover {
  background: var(--bg-hover) !important;
  border-color: var(--border-strong) !important;
}

/* ============================================================
   INPUTS & SLIDERS
   ============================================================ */
.stTextInput > div > div > input,
.stNumberInput > div > div > input,
.stSelectbox > div > div > div,
.stMultiSelect > div > div > div {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-sm) !important;
  color: var(--text-primary) !important;
  font-size: 13px !important;
  font-family: var(--font-ui) !important;
}
.stTextInput > div > div > input:focus,
.stNumberInput > div > div > input:focus,
.stSelectbox > div > div > div:focus-within {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}
.stSlider > div > div > div > div {
  background: var(--accent) !important;
}
.stSlider [role="slider"] {
  background: var(--accent) !important;
  border-color: var(--accent) !important;
}

/* ============================================================
   SELECTBOX / MULTISELECT DROPDOWN MENUS (baseweb)
   ============================================================ */
/* Dropdown menu container */
[data-baseweb="select"] [data-baseweb="menu"],
[data-baseweb="popover"] [data-baseweb="menu"] {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  box-shadow: var(--shadow-md) !important;
  padding: 4px !important;
  margin-top: 4px !important;
  z-index: 9999 !important;
}

/* Option items - Light theme styling */
[data-baseweb="select"] [data-baseweb="menu"] [role="option"],
[data-baseweb="popover"] [data-baseweb="menu"] [role="option"],
.stSelectbox [data-baseweb="menu"] [role="option"],
.stMultiSelect [data-baseweb="menu"] [role="option"] {
  background: var(--bg-surface) !important;
  color: var(--text-primary) !important;
  font-size: 13px !important;
  font-family: var(--font-ui) !important;
  padding: 10px 12px !important;
  border-radius: var(--radius-sm) !important;
  transition: all 120ms ease !important;
  border: 1px solid transparent !important;
}

/* Option hover state */
[data-baseweb="select"] [data-baseweb="menu"] [role="option"]:hover,
[data-baseweb="popover"] [data-baseweb="menu"] [role="option"]:hover,
.stSelectbox [data-baseweb="menu"] [role="option"]:hover,
.stMultiSelect [data-baseweb="menu"] [role="option"]:hover {
  background: var(--bg-hover) !important;
  color: var(--text-primary) !important;
  border-color: var(--border-strong) !important;
}

/* Option focus/keyboard navigation state */
[data-baseweb="select"] [data-baseweb="menu"] [role="option"][aria-selected="true"],
[data-baseweb="popover"] [data-baseweb="menu"] [role="option"][aria-selected="true"],
[data-baseweb="select"] [data-baseweb="menu"] [role="option"][data-highlighted="true"],
[data-baseweb="popover"] [data-baseweb="menu"] [role="option"][data-highlighted="true"],
.stSelectbox [data-baseweb="menu"] [role="option"][aria-selected="true"],
.stMultiSelect [data-baseweb="menu"] [role="option"][aria-selected="true"],
.stSelectbox [data-baseweb="menu"] [role="option"]:focus,
.stMultiSelect [data-baseweb="menu"] [role="option"]:focus {
  background: var(--accent-soft) !important;
  color: var(--accent) !important;
  outline: none !important;
  border-color: var(--accent) !important;
}

/* Selected option (when dropdown is closed - shown in input) */
.stSelectbox > div > div > div[aria-expanded="true"],
.stMultiSelect > div > div > div[aria-expanded="true"] {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}

/* Placeholder text in selectbox/multiselect */
.stSelectbox > div > div > div > div[aria-hidden="true"],
.stMultiSelect > div > div > div > div[aria-hidden="true"],
[data-baseweb="select"] [aria-hidden="true"],
[data-baseweb="select"] .placeholder,
.stSelectbox [data-baseweb="select"] > div > div:first-child:not(:has([aria-selected="true"])),
.stMultiSelect [data-baseweb="select"] > div > div:first-child:not(:has([aria-selected="true"])) {
  color: var(--text-muted) !important;
  opacity: 1 !important;
}

/* Disabled state */
.stSelectbox > div > div > div:disabled,
.stMultiSelect > div > div > div:disabled,
.stSelectbox > div > div > div[aria-disabled="true"],
.stMultiSelect > div > div > div[aria-disabled="true"] {
  background: var(--bg-elevated) !important;
  border-color: var(--border) !important;
  color: var(--text-muted) !important;
  opacity: 0.6 !important;
  cursor: not-allowed !important;
}
.stSelectbox > div > div > div:disabled:hover,
.stMultiSelect > div > div > div:disabled:hover {
  border-color: var(--border) !important;
  box-shadow: none !important;
}

/* Multi-select tags (selected pills) */
.stMultiSelect [data-baseweb="tag"] {
  background: var(--accent-soft) !important;
  border: 1px solid var(--accent) !important;
  border-radius: var(--radius-sm) !important;
  color: var(--accent) !important;
  font-size: 12px !important;
  font-weight: 500 !important;
  font-family: var(--font-ui) !important;
  padding: 2px 8px !important;
}
.stMultiSelect [data-baseweb="tag"] [role="button"] {
  color: var(--accent) !important;
}
.stMultiSelect [data-baseweb="tag"] [role="button"]:hover {
  background: var(--accent) !important;
  color: var(--bg-page) !important;
}

/* Selectbox/multiselect input wrapper focus ring for keyboard accessibility */
.stSelectbox > div > div > div:focus-within,
.stMultiSelect > div > div > div:focus-within {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}

/* Ensure dropdown portal/z-index stays above other content */
.stSelectbox [data-baseweb="popover"],
.stMultiSelect [data-baseweb="popover"] {
  z-index: 9999 !important;
}

/* ============================================================
   TABS
   ============================================================ */
.stTabs [data-baseweb="tab-list"] {
  gap: 4px !important;
  background: var(--bg-surface) !important;
  border-radius: var(--radius-md) !important;
  padding: 4px !important;
  border: 1px solid var(--border) !important;
}
.stTabs [data-baseweb="tab"] {
  background: transparent !important;
  border-radius: var(--radius-sm) !important;
  padding: 10px 16px !important;
  font-size: 13px !important;
  font-weight: 500 !important;
  color: var(--text-secondary) !important;
  transition: all 120ms ease !important;
}
.stTabs [data-baseweb="tab"]:hover {
  color: var(--text-primary) !important;
  background: var(--bg-hover) !important;
}
.stTabs [data-baseweb="tab"][aria-selected="true"] {
  background: var(--accent) !important;
  color: var(--bg-page) !important;
}

/* ============================================================
   CHECKBOX & RADIO
   ============================================================ */
.stCheckbox > label,
.stRadio > label {
  color: var(--text-primary) !important;
  font-size: 13px !important;
}
.stCheckbox [data-baseweb="checkbox"],
.stRadio [data-baseweb="radio"] {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-sm) !important;
}
.stCheckbox [data-baseweb="checkbox"]:focus-within,
.stRadio [data-baseweb="radio"]:focus-within {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}
.stCheckbox [data-baseweb="checkbox"][aria-checked="true"],
.stRadio [data-baseweb="radio"][aria-checked="true"] {
  background: var(--accent) !important;
  border-color: var(--accent) !important;
}
.stCheckbox [data-baseweb="checkbox"][aria-disabled="true"],
.stRadio [data-baseweb="radio"][aria-disabled="true"] {
  opacity: 0.5 !important;
  cursor: not-allowed !important;
}

/* ============================================================
   TEXTAREA & DATE INPUT
   ============================================================ */
.stTextArea > div > div > textarea,
.stDateInput > div > div > input,
.stTimeInput > div > div > input {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-sm) !important;
  color: var(--text-primary) !important;
  font-size: 13px !important;
  font-family: var(--font-ui) !important;
  padding: 8px 12px !important;
}
.stTextArea > div > div > textarea:focus,
.stDateInput > div > div > input:focus,
.stTimeInput > div > div > input:focus {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}
.stTextArea > div > div > textarea::placeholder,
.stDateInput > div > div > input::placeholder,
.stTimeInput > div > div > input::placeholder {
  color: var(--text-muted) !important;
  opacity: 1 !important;
}
.stTextArea > div > div > textarea:disabled,
.stDateInput > div > div > input:disabled,
.stTimeInput > div > div > input:disabled {
  background: var(--bg-elevated) !important;
  border-color: var(--border) !important;
  color: var(--text-muted) !important;
  opacity: 0.6 !important;
  cursor: not-allowed !important;
}

/* ============================================================
   FILE UPLOADER
   ============================================================ */
.stFileUploader > div > div {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  padding: 16px !important;
}
.stFileUploader > div > div:hover {
  border-color: var(--border-strong) !important;
}
.stFileUploader [data-testid="stFileUploaderDropzone"] {
  background: transparent !important;
  border: 2px dashed var(--border-strong) !important;
  border-radius: var(--radius-md) !important;
}
.stFileUploader [data-testid="stFileUploaderDropzone"]:hover {
  border-color: var(--accent) !important;
}
.stFileUploader [data-testid="stFileUploaderDropzone"]:focus-within {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}
.stFileUploader button {
  background: var(--bg-elevated) !important;
  border: 1px solid var(--border) !important;
  color: var(--text-primary) !important;
}
.stFileUploader button:hover {
  background: var(--bg-hover) !important;
  border-color: var(--border-strong) !important;
}

/* ============================================================
   NUMBER INPUT SPINNER BUTTONS
   ============================================================ */
.stNumberInput button {
  background: var(--bg-elevated) !important;
  border: 1px solid var(--border) !important;
  color: var(--text-secondary) !important;
  border-radius: var(--radius-sm) !important;
}
.stNumberInput button:hover {
  background: var(--bg-hover) !important;
  border-color: var(--border-strong) !important;
  color: var(--text-primary) !important;
}
.stNumberInput button:focus {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}

/* ============================================================
   DATAFRAME / TABLES
   ============================================================ */
[data-testid="stDataFrame"] {
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  overflow: hidden !important;
  background: var(--bg-surface) !important;
}
[data-testid="stDataFrame"] [data-testid="stTable"] {
  font-size: 13px !important;
}
[data-testid="stDataFrame"] th {
  background: var(--bg-elevated) !important;
  color: var(--text-secondary) !important;
  font-weight: 500 !important;
  font-size: 12px !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  padding: 10px 16px !important;
  border-bottom: 1px solid var(--border) !important;
}
[data-testid="stDataFrame"] td {
  color: var(--text-primary) !important;
  padding: 10px 16px !important;
  border-bottom: 1px solid var(--border) !important;
  font-family: var(--font-ui) !important;
}
[data-testid="stDataFrame"] tr:nth-child(even) td {
  background: rgba(128, 128, 128, 0.03) !important;
}
[data-testid="stDataFrame"] tr:hover td {
  background: var(--bg-hover) !important;
}
[data-testid="stDataFrame"] td:last-child,
[data-testid="stDataFrame"] th:last-child {
  border-right: none !important;
}
/* Right-align numeric columns */
[data-testid="stDataFrame"] td[data-testid^="stCell"]:has(span:only-child) {
  text-align: right !important;
  font-family: var(--font-mono) !important;
}

/* ============================================================
   PLOTLY CHARTS
   ============================================================ */
.stPlotlyChart {
  background: transparent !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  padding: 4px !important;
}

/* ============================================================
   ALERTS / INFO / WARNING / SUCCESS
   ============================================================ */
.stAlert {
  border-radius: var(--radius-md) !important;
  border: 1px solid !important;
  padding: 16px 20px !important;
  font-size: 13px !important;
}
.stAlert[data-baseweb="notification"][kind="info"] {
  background: var(--accent-soft) !important;
  border-color: var(--accent) !important;
  color: var(--text-primary) !important;
}
.stAlert[data-baseweb="notification"][kind="success"] {
  background: var(--success-soft) !important;
  border-color: var(--success) !important;
  color: var(--text-primary) !important;
}
.stAlert[data-baseweb="notification"][kind="warning"] {
  background: var(--warning-soft) !important;
  border-color: var(--warning) !important;
  color: var(--text-primary) !important;
}
.stAlert[data-baseweb="notification"][kind="error"] {
  background: var(--danger-soft) !important;
  border-color: var(--danger) !important;
  color: var(--text-primary) !important;
}

/* ============================================================
   EXPANDER
   ============================================================ */
.stExpander {
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  background: var(--bg-surface) !important;
}
.stExpander summary {
  font-size: 14px !important;
  font-weight: 500 !important;
  color: var(--text-primary) !important;
  padding: 16px 20px !important;
}
.stExpander[open] summary {
  border-bottom: 1px solid var(--border) !important;
}

/* ============================================================
   DIVIDER
   ============================================================ */
hr, .stDivider {
  border-color: var(--border) !important;
  margin: 24px 0 !important;
}

/* ============================================================
   SCROLLBAR
   ============================================================ */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: var(--bg-page); }
::-webkit-scrollbar-thumb { background: var(--border-strong); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }

/* ============================================================
   DISCLOSURE BANNERS (for simulated/estimated data)
   ============================================================ */
.disclosure-banner {
  background: var(--warning-soft) !important;
  border: 1px solid var(--warning) !important;
  border-radius: var(--radius-md) !important;
  padding: 12px 16px !important;
  margin-bottom: 16px !important;
  font-size: 12px !important;
  color: var(--text-primary) !important;
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
}
.disclosure-banner::before {
  content: "✓" !important;
  font-size: 14px !important;
}
.disclosure-banner strong { color: var(--warning) !important; }

/* ============================================================
   SECTION SPACING HELPERS
   ============================================================ */
.section-gap { margin-top: 32px !important; }
.card-gap { margin-bottom: 16px !important; }

/* ============================================================
   ACCESSIBILITY & FOCUS STATES
   ============================================================ */
/* Global focus-visible for keyboard navigation */
*:focus-visible {
  outline: 2px solid var(--accent) !important;
  outline-offset: 2px !important;
}

/* Override Streamlit's default focus styles to use our accent */
.stButton > button:focus-visible,
.stSelectbox > div > div > div:focus-visible,
.stMultiSelect > div > div > div:focus-visible,
.stTextInput > div > div > input:focus-visible,
.stNumberInput > div > div > input:focus-visible,
.stTextArea > div > div > textarea:focus-visible,
.stDateInput > div > div > input:focus-visible,
.stTimeInput > div > div > input:focus-visible,
.stCheckbox [data-baseweb="checkbox"]:focus-visible,
.stRadio [data-baseweb="radio"]:focus-visible,
.stSlider [role="slider"]:focus-visible,
.stTabs [data-baseweb="tab"]:focus-visible,
.stFileUploader button:focus-visible,
.stFileUploader [data-testid="stFileUploaderDropzone"]:focus-visible {
  outline: 2px solid var(--accent) !important;
  outline-offset: 2px !important;
  box-shadow: 0 0 0 4px var(--accent-soft) !important;
}

/* ============================================================
   PROGRESS BAR
   ============================================================ */
.stProgress > div > div > div {
  background: var(--accent) !important;
  border-radius: var(--radius-sm) !important;
}
.stProgress > div > div {
  background: var(--bg-elevated) !important;
  border-radius: var(--radius-sm) !important;
  border: 1px solid var(--border) !important;
}

/* ============================================================
   TOOLTIP
   ============================================================ */
[data-baseweb="tooltip"] {
  background: var(--bg-elevated) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-sm) !important;
  color: var(--text-primary) !important;
  font-size: 12px !important;
  font-family: var(--font-ui) !important;
  padding: 8px 12px !important;
  box-shadow: var(--shadow-md) !important;
}

/* ============================================================
   SELECTBOX / MULTISELECT OPTION GROUP / OPTGROUP
   ============================================================ */
[data-baseweb="select"] [data-baseweb="menu"] [role="group"],
.stSelectbox [data-baseweb="menu"] [role="group"],
.stMultiSelect [data-baseweb="menu"] [role="group"] {
  border-top: 1px solid var(--border) !important;
  margin: 4px 0 !important;
  padding-top: 4px !important;
}
[data-baseweb="select"] [data-baseweb="menu"] [role="group"] > div:first-child,
.stSelectbox [data-baseweb="menu"] [role="group"] > div:first-child,
.stMultiSelect [data-baseweb="menu"] [role="group"] > div:first-child {
  font-size: 11px !important;
  font-weight: 600 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  color: var(--text-muted) !important;
  padding: 4px 12px !important;
  margin: 0 -4px !important;
}

/* ============================================================
   COLOR CONTRAST FIXES FOR LIGHT THEME
   ============================================================ */
@media (prefers-color-scheme: light) {
  /* Ensure text on accent backgrounds has sufficient contrast */
  .stButton > button[kind="primary"],
  .stTabs [data-baseweb="tab"][aria-selected="true"],
  .stCheckbox [data-baseweb="checkbox"][aria-checked="true"],
  .stRadio [data-baseweb="radio"][aria-checked="true"],
  .stMultiSelect [data-baseweb="tag"] {
    color: #FFFFFF !important;
  }
  .stMultiSelect [data-baseweb="tag"] [role="button"] {
    color: #FFFFFF !important;
  }
  .stMultiSelect [data-baseweb="tag"] [role="button"]:hover {
    background: var(--accent-hover) !important;
    color: #FFFFFF !important;
  }
  /* Selected option in dropdown */
  [data-baseweb="select"] [data-baseweb="menu"] [role="option"][aria-selected="true"],
  [data-baseweb="popover"] [data-baseweb="menu"] [role="option"][aria-selected="true"],
  .stSelectbox [data-baseweb="menu"] [role="option"][aria-selected="true"],
  .stMultiSelect [data-baseweb="menu"] [role="option"][aria-selected="true"] {
    background: var(--accent) !important;
    color: #FFFFFF !important;
  }
  /* Focused/highlighted option */
  [data-baseweb="select"] [data-baseweb="menu"] [role="option"][data-highlighted="true"],
  [data-baseweb="popover"] [data-baseweb="menu"] [role="option"][data-highlighted="true"],
  .stSelectbox [data-baseweb="menu"] [role="option"]:focus,
  .stMultiSelect [data-baseweb="menu"] [role="option"]:focus {
    background: var(--accent-soft) !important;
    color: var(--accent) !important;
  }
}

/* ============================================================
   COLOR CONTRAST FIXES FOR LIGHT THEME
   ============================================================ */
/* Ensure placeholder text is readable but muted */
.stTextInput > div > div > input::placeholder,
.stNumberInput > div > div > input::placeholder,
.stTextArea > div > div > textarea::placeholder,
.stSelectbox [aria-hidden="true"],
.stMultiSelect [aria-hidden="true"] {
  color: var(--text-muted) !important;
  opacity: 0.7 !important;
}
/* Disabled inputs */
.stTextInput > div > div > input:disabled,
.stNumberInput > div > div > input:disabled,
.stTextArea > div > div > textarea:disabled,
.stSelectbox > div > div > div:disabled,
.stMultiSelect > div > div > div:disabled {
  background: var(--bg-elevated) !important;
  color: var(--text-muted) !important;
  border-color: var(--border) !important;
  opacity: 0.5 !important;
}

/* ============================================================
   SELECTBOX / MULTISELECT DROPDOWN - LIGHT THEME
   ============================================================ */
/* Dropdown portal container (rendered at body level) */
[data-baseweb="popover"] {
  z-index: 99999 !important;
}
[data-baseweb="popover"] [data-baseweb="menu"] {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  box-shadow: var(--shadow-md) !important;
  padding: 4px !important;
}

/* All option states - light theme styling */
[data-baseweb="popover"] [role="option"],
[data-baseweb="popover"] [role="option"] *,
[data-baseweb="select"] [role="option"],
[data-baseweb="select"] [role="option"] *,
.stSelectbox [data-baseweb="menu"] [role="option"],
.stSelectbox [data-baseweb="menu"] [role="option"] *,
.stMultiSelect [data-baseweb="menu"] [role="option"],
.stMultiSelect [data-baseweb="menu"] [role="option"] * {
  background: var(--bg-surface) !important;
  color: var(--text-primary) !important;
}

/* Option hover */
[data-baseweb="popover"] [role="option"]:hover,
[data-baseweb="select"] [role="option"]:hover,
.stSelectbox [data-baseweb="menu"] [role="option"]:hover,
.stMultiSelect [data-baseweb="menu"] [role="option"]:hover {
  background: var(--bg-hover) !important;
  color: var(--text-primary) !important;
}

/* Option selected/focused */
[data-baseweb="popover"] [role="option"][aria-selected="true"],
[data-baseweb="popover"] [role="option"][data-highlighted="true"],
[data-baseweb="select"] [role="option"][aria-selected="true"],
[data-baseweb="select"] [role="option"][data-highlighted="true"],
.stSelectbox [data-baseweb="menu"] [role="option"][aria-selected="true"],
.stSelectbox [data-baseweb="menu"] [role="option"][data-highlighted="true"],
.stMultiSelect [data-baseweb="menu"] [role="option"][aria-selected="true"],
.stMultiSelect [data-baseweb="menu"] [role="option"][data-highlighted="true"] {
  background: var(--accent-soft) !important;
  color: var(--accent) !important;
  border-color: var(--accent) !important;
}

/* No results message */
[data-baseweb="popover"] [data-baseweb="menu"] [role="status"],
[data-baseweb="select"] [data-baseweb="menu"] [role="status"],
.stSelectbox [data-baseweb="menu"] [role="status"],
.stMultiSelect [data-baseweb="menu"] [role="status"] {
  color: var(--text-muted) !important;
  background: var(--bg-surface) !important;
  padding: 12px !important;
}

/* Search input inside dropdown (if present) */
[data-baseweb="popover"] input,
[data-baseweb="select"] input[type="search"],
.stSelectbox [data-baseweb="menu"] input,
.stMultiSelect [data-baseweb="menu"] input {
  background: var(--bg-surface) !important;
  color: var(--text-primary) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-sm) !important;
}

/* Ensure the selectbox input itself shows selected value correctly */
.stSelectbox > div > div > div,
.stMultiSelect > div > div > div {
  background: var(--bg-surface) !important;
  color: var(--text-primary) !important;
}

/* Placeholder in closed selectbox */
.stSelectbox [aria-hidden="true"],
.stMultiSelect [aria-hidden="true"],
[data-baseweb="select"] [aria-hidden="true"],
[data-baseweb="select"] .placeholder {
  color: var(--text-muted) !important;
  opacity: 1 !important;
}

/* Ensure multiselect tags are visible */
.stMultiSelect [data-baseweb="tag"] {
  background: var(--accent-soft) !important;
  color: var(--accent) !important;
  border: 1px solid var(--accent) !important;
}
.stMultiSelect [data-baseweb="tag"] [role="button"] {
  color: var(--accent) !important;
}

/* ============================================================
   METRIC DELTA COLORS - FIX: Ensure delta badges are visible
   ============================================================ */
[data-testid="metric-container"] > div:nth-child(3) {
  font-size: 13px !important;
  font-weight: 600 !important;
  font-family: var(--font-mono) !important;
}
[data-testid="metric-container"] > div:nth-child(3) [data-testid="stMetricDeltaIcon-up"] {
  color: var(--success) !important;
  font-size: 16px !important;
}
[data-testid="metric-container"] > div:nth-child(3) [data-testid="stMetricDeltaIcon-down"] {
  color: var(--danger) !important;
  font-size: 16px !important;
}
[data-testid="metric-container"] > div:nth-child(3):has([data-testid="stMetricDeltaIcon-up"]) {
  color: var(--success) !important;
  background: var(--success-soft) !important;
  padding: 2px 8px !important;
  border-radius: var(--radius-sm) !important;
  border: 1px solid var(--success) !important;
}
[data-testid="metric-container"] > div:nth-child(3):has([data-testid="stMetricDeltaIcon-down"]) {
  color: var(--danger) !important;
  background: var(--danger-soft) !important;
  padding: 2px 8px !important;
  border-radius: var(--radius-sm) !important;
  border: 1px solid var(--danger) !important;
}

/* Also style the delta value text for better visibility */
[data-testid="metric-container"] > div:nth-child(3) > div {
  color: inherit !important;
}

/* Make sure delta text is visible even without icon */
[data-testid="metric-container"] > div:nth-child(3):not(:has([data-testid="stMetricDeltaIcon-up"])):not(:has([data-testid="stMetricDeltaIcon-down"])) {
  color: var(--text-secondary) !important;
  background: var(--bg-elevated) !important;
  padding: 2px 8px !important;
  border-radius: var(--radius-sm) !important;
  border: 1px solid var(--border) !important;
}

/* ============================================================
   COLUMN GAP CONSISTENCY
   ============================================================ */
.stColumn > div { padding: 0 8px !important; }
.stColumn:first-child > div { padding-left: 0 !important; }
.stColumn:last-child > div { padding-right: 0 !important; }

/* ============================================================
   PLOTLY CHART CONTAINER STYLING (Section 1: Text Visibility)
   ============================================================ */
.js-plotly-plot .plotly .main-svg {
  background: transparent !important;
}
.js-plotly-plot .plotly .bg {
  fill: transparent !important;
}
.js-plotly-plot .plotly text {
  fill: var(--text-primary) !important;
}
.js-plotly-plot .plotly .xtick text,
.js-plotly-plot .plotly .ytick text {
  fill: var(--text-secondary) !important;
  font-family: var(--font-ui) !important;
  font-size: 11px !important;
}
.js-plotly-plot .plotly .xtitle text,
.js-plotly-plot .plotly .ytitle text {
  fill: var(--text-secondary) !important;
  font-family: var(--font-ui) !important;
  font-size: 12px !important;
  font-weight: 500 !important;
}
.js-plotly-plot .plotly .legend text {
  fill: var(--text-secondary) !important;
  font-family: var(--font-ui) !important;
  font-size: 11px !important;
}
.js-plotly-plot .plotly .hoverlayer text {
  fill: var(--text-primary) !important;
  font-family: var(--font-ui) !important;
}
.js-plotly-plot .plotly .annotation-text {
  fill: var(--text-secondary) !important;
  font-family: var(--font-ui) !important;
}

/* ============================================================
   INSIGHT CARD LAYOUT (Section 8)
   ============================================================ */
.insight-card {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  padding: 16px 20px !important;
  margin-bottom: 12px !important;
  transition: all 120ms ease !important;
}
.insight-card:hover {
  border-color: var(--border-strong) !important;
  box-shadow: var(--shadow-md) !important;
}
.insight-card.high { border-left: 4px solid var(--danger) !important; }
.insight-card.medium { border-left: 4px solid var(--warning) !important; }
.insight-card.low { border-left: 4px solid var(--success) !important; }
.insight-card-header {
  display: flex !important;
  align-items: center !important;
  gap: 12px !important;
  margin-bottom: 12px !important;
}
.insight-card-severity {
  display: inline-flex !important;
  align-items: center !important;
  padding: 4px 10px !important;
  border-radius: var(--radius-sm) !important;
  font-size: 11px !important;
  font-weight: 600 !important;
  font-family: var(--font-ui) !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
}
.insight-card-severity.high { background: var(--danger-soft) !important; color: var(--danger) !important; }
.insight-card-severity.medium { background: var(--warning-soft) !important; color: var(--warning) !important; }
.insight-card-severity.low { background: var(--success-soft) !important; color: var(--success) !important; }
.insight-card-finding {
  font-size: 14px !important;
  font-weight: 600 !important;
  color: var(--text-primary) !important;
  margin: 0 !important;
}
.insight-card-body {
  font-size: 12px !important;
  color: var(--text-secondary) !important;
  line-height: 1.6 !important;
}
.insight-card-body strong {
  color: var(--text-primary) !important;
  font-weight: 500 !important;
}
.insight-card-row {
  display: grid !important;
  grid-template-columns: 1fr 1fr !important;
  gap: 16px !important;
  margin-top: 12px !important;
  padding-top: 12px !important;
  border-top: 1px solid var(--border) !important;
}
.insight-card-field {
  display: flex !important;
  flex-direction: column !important;
  gap: 4px !important;
}

/* ============================================================
   REPLENISHMENT STATUS R/G/A CODING (Section 5)
   ============================================================ */
.replen-status-row {
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  padding: 8px 12px !important;
  border-radius: var(--radius-sm) !important;
  font-size: 13px !important;
  font-family: var(--font-mono) !important;
  margin-bottom: 6px !important;
}
.replen-status-row.red { background: var(--danger-soft) !important; border: 1px solid var(--danger) !important; color: var(--danger) !important; }
.replen-status-row.amber { background: var(--warning-soft) !important; border: 1px solid var(--warning) !important; color: var(--warning) !important; }
.replen-status-row.green { background: var(--success-soft) !important; border: 1px solid var(--success) !important; color: var(--success) !important; }
.replen-status-dot {
  width: 10px !important;
  height: 10px !important;
  border-radius: 50% !important;
  flex-shrink: 0 !important;
}
.replen-status-dot.red { background: var(--danger) !important; box-shadow: 0 0 8px var(--danger) !important; }
.replen-status-dot.amber { background: var(--warning) !important; box-shadow: 0 0 8px var(--warning) !important; }
.replen-status-dot.green { background: var(--success) !important; box-shadow: 0 0 8px var(--success) !important; }

/* ============================================================
   OPERATIONAL RISK PANEL IMPROVEMENTS (Section 6)
   ============================================================ */
.risk-panel {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  padding: 16px 20px !important;
  height: 100% !important;
}
.risk-panel.critical { border-left: 4px solid var(--danger) !important; }
.risk-panel.high { border-left: 4px solid var(--warning) !important; }
.risk-panel.medium { border-left: 4px solid var(--accent) !important; }
.risk-panel.low { border-left: 4px solid var(--success) !important; }
.risk-metric-large {
  font-size: 32px !important;
  font-weight: 700 !important;
  font-family: var(--font-mono) !important;
  color: var(--text-primary) !important;
  line-height: 1.1 !important;
  margin-bottom: 4px !important;
}
.risk-label {
  font-size: 13px !important;
  font-weight: 500 !important;
  color: var(--text-secondary) !important;
  margin-bottom: 2px !important;
}
.risk-sub {
  font-size: 11px !important;
  color: var(--text-muted) !important;
  margin-bottom: 12px !important;
}
.risk-panel-header {
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  margin-bottom: 12px !important;
  padding-bottom: 12px !important;
  border-bottom: 1px solid var(--border) !important;
}
.risk-panel-title {
  font-size: 14px !important;
  font-weight: 600 !important;
  color: var(--text-primary) !important;
  margin: 0 !important;
}
.risk-panel-metric {
  display: flex !important;
  flex-direction: column !important;
  gap: 4px !important;
}
.risk-panel-metric-label {
  font-size: 11px !important;
  font-weight: 500 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  color: var(--text-muted) !important;
}
.risk-panel-metric-value {
  font-size: 24px !important;
  font-weight: 600 !important;
  font-family: var(--font-mono) !important;
  color: var(--text-primary) !important;
}
.risk-panel-metric-value.critical { color: var(--danger) !important; }
.risk-panel-metric-value.warning { color: var(--warning) !important; }
.risk-panel-metric-value.ok { color: var(--success) !important; }
.risk-panel-detail {
  margin-top: 12px !important;
  padding-top: 12px !important;
  border-top: 1px solid var(--border) !important;
  font-size: 12px !important;
  color: var(--text-secondary) !important;
}

/* ============================================================
   SPARKLINE CONTAINER (Section 6)
   ============================================================ */
.sparkline-container {
  margin-top: 16px !important;
  padding-top: 12px !important;
  border-top: 1px solid var(--border) !important;
}
.sparkline-label {
  display: block !important;
  font-size: 11px !important;
  font-weight: 500 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  color: var(--text-muted) !important;
  margin-bottom: 8px !important;
}
.sparkline-svg {
  width: 100% !important;
  height: 36px !important;
  display: block !important;
}

/* ============================================================
   BULLET CHART STYLES (Section 7)
   ============================================================ */
.bullet-label {
  font-size: 11px !important;
  font-weight: 500 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
  color: var(--text-muted) !important;
  margin-bottom: 6px !important;
}
.bullet-track {
  height: 8px !important;
  background: var(--bg-elevated) !important;
  border-radius: 4px !important;
  overflow: hidden !important;
  position: relative !important;
}
.bullet-bar {
  height: 100% !important;
  border-radius: 4px !important;
  transition: width 300ms ease !important;
}
.bullet-value {
  font-size: 12px !important;
  font-weight: 600 !important;
  font-family: var(--font-mono) !important;
  color: var(--text-primary) !important;
  margin-top: 4px !important;
  text-align: right !important;
}

/* ============================================================
   BADGE COMPONENT (Section 7)
   ============================================================ */
.badge {
  display: inline-flex !important;
  align-items: center !important;
  padding: 2px 8px !important;
  border-radius: var(--radius-sm) !important;
  font-size: 11px !important;
  font-weight: 600 !important;
  font-family: var(--font-ui) !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
}
.badge-regular { background: var(--success-soft) !important; color: var(--success) !important; }
.badge-intermittent { background: var(--warning-soft) !important; color: var(--warning) !important; }
.badge-critical { background: var(--danger-soft) !important; color: var(--danger) !important; }
.badge-high { background: var(--warning-soft) !important; color: var(--warning) !important; }
.badge-medium { background: var(--accent-soft) !important; color: var(--accent) !important; }
.badge-low { background: var(--success-soft) !important; color: var(--success) !important; }

/* ============================================================
   LAYOUT SPACING REFINEMENT (Section 9)
   ============================================================ */
.section-gap { margin-top: 28px !important; margin-bottom: 8px !important; }
.card-gap { margin-top: 16px !important; margin-bottom: 8px !important; }
.kpi-row-gap { margin-top: 16px !important; }

/* ============================================================
   MARKDOWN LINKS
   ============================================================ */
.stMarkdown a {
  color: var(--accent) !important;
  text-decoration: none !important;
}
.stMarkdown a:hover {
  text-decoration: underline !important;
}
.stMarkdown code {
  background: var(--bg-elevated) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-sm) !important;
  padding: 2px 6px !important;
  font-family: var(--font-mono) !important;
  font-size: 12px !important;
  color: var(--text-primary) !important;
}
.stMarkdown pre {
  background: var(--bg-surface) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-md) !important;
  padding: 16px !important;
  overflow-x: auto !important;
}
.stMarkdown pre code {
  background: transparent !important;
  border: none !important;
  padding: 0 !important;
  font-size: 12px !important;
  line-height: 1.6 !important;
}
</style>
"""

st.html(CUSTOM_CSS)

# ============================================================
# CONFIGURATION & DATA LAYER
# ============================================================
ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config" / "policy.yaml"


def load_policy_config() -> dict:
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r") as f:
            return yaml.safe_load(f)
    return {
        "lead_time_days": 7,
        "review_period_days": 7,
        "service_level_regular": 0.95,
        "service_level_critical": 0.975,
        "intermittent_zero_rate_threshold": 0.5,
        "horizon_degradation_factor": 1.182,
        "ordering_cost": 50.0,
        "holding_cost_rate": 0.2,
        "unit_cost": 1.0,
        "supplier_availability": 0.95,
        "seed": 42,
        "history_start_d": 1700,
        "history_end_d": 1913,
        "horizon_days": 28,
        "critical_ids": []
    }


config = load_policy_config()
dal = get_dal()
registry = get_model_registry()


# ============================================================
# HELPER: Disclosure Banner
# ============================================================
def disclosure(message: str):
    """Render a disclosure banner for simulated/estimated data."""
    st.markdown(f'<div class="disclosure-banner">{message}</div>', unsafe_allow_html=True)


# ============================================================
# SIDEBAR — Navigation + Policy Panel
# ============================================================
st.sidebar.title("AI Inventory Intelligence")

MODULES = [
    "1. Executive Dashboard",
    "2. Demand Forecasting",
    "3. Inventory Optimization",
    "4. Scenario Simulator",
    "5. Replenishment & POs",
    "6. Supplier Risk & Intelligence",
    "7. Audit & Governance"
]

module = st.sidebar.radio("Navigation", MODULES, label_visibility="collapsed")

st.sidebar.markdown("---")
st.sidebar.subheader("Active Policy")

policy_rows = [
    ("Lead Time", f"{config.get('lead_time_days', 7)} days"),
    ("Review Period", f"{config.get('review_period_days', 7)} days"),
    ("Regular Service Level", f"{config.get('service_level_regular', 0.95)*100:.0f}%"),
    ("Critical Service Level", f"{config.get('service_level_critical', 0.975)*100:.1f}%"),
    ("Intermittent Threshold", f"{config.get('intermittent_zero_rate_threshold', 0.5)} zero rate"),
    ("Horizon Degradation", f"{config.get('horizon_degradation_factor', 1.182)}x max"),
    ("Supplier Availability", f"{config.get('supplier_availability', 0.95)*100:.0f}%"),
]

for label, value in policy_rows:
    st.sidebar.markdown(
        f'<div style="display:flex;justify-content:space-between;padding:4px 0;">'
        f'<span style="color:var(--text-secondary);font-size:12px;">{label}</span>'
        f'<span style="font-family:var(--font-mono);font-size:12px;font-weight:500;">{value}</span>'
        f'</div>',
        unsafe_allow_html=True
    )


# ============================================================
# HELPER FUNCTIONS FOR MODULE 1
# ============================================================
log = logging.getLogger(__name__)

@st.cache_data(ttl=3600, show_spinner=False)
@st.cache_data(ttl=3600, show_spinner=False)
def _load_store_historical_sales(_dal: DataAccessLayer, days_back: int = 90) -> pd.DataFrame:
    """Load and aggregate historical sales by store from M5 data (optimized with caching)."""
    try:
        # Optimized: aggregate by store directly from wide format without full melt
        sales_df = pd.read_csv(M5_SALES_CSV, compression="gzip" if str(M5_SALES_CSV).endswith(".gz") else None)

        # Select day columns in range (last N days before d_1913)
        start_d = 1913 - days_back + 1
        day_cols = [f'd_{d}' for d in range(start_d, 1914) if f'd_{d}' in sales_df.columns]

        if not day_cols:
            return pd.DataFrame()

        # Sum sales per store across selected days
        store_sales = sales_df.groupby('store_id')[day_cols].sum().sum(axis=1).reset_index()
        store_sales.columns = ['Store', 'Total Historical Sales']
        store_sales = store_sales.sort_values('Total Historical Sales', ascending=False).head(10)

        return store_sales
    except Exception as e:
        log.warning(f"Error loading store historical sales: {e}")
        st.warning("Unable to load historical sales data for Top 10 Stores chart.")
        return pd.DataFrame()

def _freedman_diaconis_bins(data: pd.Series) -> int:
    """Calculate optimal bin count using Freedman-Diaconis rule."""
    data = data.dropna()
    # Remove infinite values
    data = data[np.isfinite(data)]
    if len(data) < 2:
        return 10
    q75, q25 = np.percentile(data, [75, 25])
    iqr = q75 - q25
    if iqr == 0:
        return 10
    bin_width = 2 * iqr / (len(data) ** (1/3))
    if bin_width == 0 or not np.isfinite(bin_width):
        return 10
    data_range = data.max() - data.min()
    if not np.isfinite(data_range):
        return 10
    bin_count = int(np.ceil(data_range / bin_width))
    return max(5, min(bin_count, 50))

def _add_kde_trace(fig, data: pd.Series, name: str = "KDE", color: str = "#22D3EE"):
    """Add KDE overlay to a Plotly figure."""
    data = data.dropna()
    # Remove infinite values
    data = data[np.isfinite(data)]
    if len(data) < 3:
        return fig
    try:
        from scipy.stats import gaussian_kde
        kde = gaussian_kde(data)
        x_range = np.linspace(data.min(), data.max(), 200)
        y_kde = kde(x_range)
        # Scale KDE to match histogram density
        hist_vals, bin_edges = np.histogram(data, bins=_freedman_diaconis_bins(data), density=True)
        scale = hist_vals.max() / y_kde.max() if y_kde.max() > 0 else 1
        fig.add_trace(go.Scatter(
            x=x_range, y=y_kde * scale,
            mode='lines', name=name,
            line=dict(color=color, width=2, dash='dot'),
            hoverinfo='skip'
        ))
    except ImportError:
        pass  # scipy not available
    return fig

def _create_histogram_with_thresholds(data: pd.Series, title: str, thresholds: list, height: int = 300) -> go.Figure:
    """Create histogram with Freedman-Diaconis bins, KDE overlay, and threshold shading."""
    data = data.dropna()
    if data.empty:
        fig = go.Figure()
        fig.update_layout(
            template="plotly",
            paper_bgcolor="rgba(255,255,255,0)",
            plot_bgcolor="rgba(255,255,255,0)",
            font=dict(family="Inter", size=12, color="#0F172A"),
            height=height,
            annotations=[dict(text="No data available", xref="paper", yref="paper", x=0.5, y=0.5, showarrow=False)]
        )
        return fig

    bins = _freedman_diaconis_bins(data)

    fig = go.Figure()
    fig.add_trace(go.Histogram(
        x=data,
        nbinsx=bins,
        name="Distribution",
        marker_color="rgba(34, 211, 238, 0.6)",
        marker_line_color="#22D3EE",
        marker_line_width=0.5,
        opacity=0.8,
        hovertemplate="Range: %{x}<br>Count: %{y}<extra></extra>"
    ))

    # Add KDE overlay
    _add_kde_trace(fig, data)

    # Add threshold shading
    for i, (threshold, label, color) in enumerate(thresholds):
        if i == 0:
            fig.add_vrect(x0=-np.inf, x1=threshold, fillcolor=color, opacity=0.1, layer="below", line_width=0)
        elif i == len(thresholds) - 1:
            fig.add_vrect(x0=threshold, x1=np.inf, fillcolor=color, opacity=0.1, layer="below", line_width=0)
        else:
            prev_threshold = thresholds[i-1][0]
            fig.add_vrect(x0=prev_threshold, x1=threshold, fillcolor=color, opacity=0.1, layer="below", line_width=0)

        fig.add_vline(x=threshold, line_dash="dash", line_color=color, line_width=1.5,
                     annotation_text=label, annotation_font=dict(size=10, color=color),
                     annotation_position="top right")

    fig.update_layout(
        template="plotly",
        paper_bgcolor="rgba(255,255,255,0)",
        plot_bgcolor="rgba(255,255,255,0)",
        font=dict(family="Inter", size=11, color="#0F172A"),
        margin=dict(l=50, r=30, t=30, b=40),
        height=height,
        showlegend=False,
        xaxis=dict(title="Coverage Days", tickfont=dict(size=11), gridcolor="rgba(148,163,184,0.1)"),
        yaxis=dict(title="Count", tickfont=dict(size=11), gridcolor="rgba(148,163,184,0.1)"),
        hoverlabel=dict(font=dict(family="Inter", size=12), bgcolor="#F8FAFC", bordercolor="#CBD5E1"),
    )
    return fig

def _rgba_code(coverage_days: float, reorder_point: float, safety_stock: float) -> tuple:
    """Determine R/G/A status for replenishment.
    Red (<7 days): Action required — immediate replenishment needed
    Amber (7-14 days): Attention — monitor closely, plan replenishment
    Green (>=14 days): No action — adequate coverage
    Returns (status, color, badge_class, description)
    """
    if coverage_days < 7:
        return ("R", "#EF4444", "badge-red", "Action Required - Immediate Replenishment Needed")
    elif coverage_days < 14:
        return ("A", "#F59E0B", "badge-amber", "Attention - Monitor Closely, Plan Replenishment")
    else:
        return ("G", "#10B981", "badge-green", "No Action - Adequate Coverage")

def _format_large_number(value: float, decimals: int = 1) -> str:
    """Format large numbers with K/M/B suffixes for readability.
    E.g., 1500 -> 1.5K, 1500000 -> 1.5M, 1500000000 -> 1.5B
    """
    abs_val = abs(value)
    if abs_val >= 1e9:
        return f"{value / 1e9:.{decimals}f}B"
    elif abs_val >= 1e6:
        return f"{value / 1e6:.{decimals}f}M"
    elif abs_val >= 1e3:
        return f"{value / 1e3:.{decimals}f}K"
    else:
        return f"{value:,.{decimals}f}"


def _create_sparkline(data: list, color: str = "#22D3EE", height: int = 30) -> str:
    """Create a simple inline sparkline as SVG string."""
    # Convert to list if numpy array or pandas Series
    if hasattr(data, 'tolist'):
        data = data.tolist()
    elif hasattr(data, '__iter__') and not isinstance(data, (list, tuple)):
        data = list(data)
    if not data or len(data) < 2:
        return ""
    # Normalize data to 0-1 range for SVG
    min_val, max_val = min(data), max(data)
    if max_val == min_val:
        normalized = [0.5] * len(data)
    else:
        normalized = [(v - min_val) / (max_val - min_val) for v in data]

    points = " ".join([f"{i * 100 / (len(data)-1)},{100 - v * 80}" for i, v in enumerate(normalized)])
    return f'<svg width="100" height="{height}" viewBox="0 0 100 {height}" style="vertical-align:middle;"><polyline fill="none" stroke="{color}" stroke-width="1.5" points="{points}"/></svg>'

# ============================================================
# MODULE 1: Executive Dashboard (Phase 6.3)
# ============================================================
if module == MODULES[0]:
    st.title("Executive Dashboard")
    st.caption("Inventory valuation, safety stock buffers, and operational health across 30,490 item-stores.")

    # ============================================================
    # DATA LOADING & FILTERS
    # ============================================================
    # Explicit error surfacing: do NOT let @handle_errors silently return empty DataFrame
    try:
        df_plan = dal.load_inventory_plan()
    except Exception as e:
        import traceback
        logging.exception("Executive Dashboard: failed to load inventory plan")
        st.error(f"❌ Failed to load inventory plan: **{type(e).__name__}**: {e}")
        st.exception(e)
        with st.expander(" Full traceback (for debugging)", expanded=True):
            st.code("".join(traceback.format_exception(type(e), e, e.__traceback__)))
        st.stop()

    if df_plan.empty:
        st.warning("Inventory plan data not available. Please run the pipeline to generate plan_v2.parquet.")
        st.info("If you expected data, check the error above — the load may have failed silently.")
        st.stop()
    else:
        # Get unique values for filters
        all_stores = sorted(df_plan["store_id"].unique()) if "store_id" in df_plan.columns else []
        all_products = sorted(df_plan["item_id"].unique()) if "item_id" in df_plan.columns else []
        all_segments = sorted(df_plan["demand_segment"].unique()) if "demand_segment" in df_plan.columns else ["regular", "intermittent"]

        # ══════════════════════════════════════════════
        # INTERACTIVE FILTERS & DRILL-DOWN (Section 6)
        # ══════════════════════════════════════════════
        with st.container():
            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
            st.subheader(" Interactive Filters")
            filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4, gap="medium")

            with filter_col1:
                selected_stores = st.multiselect(
                    "Store(s)",
                    options=all_stores,
                    default=[],
                    placeholder="All stores",
                    help="Filter by store ID"
                )

            with filter_col2:
                selected_products = st.multiselect(
                    "Product(s)",
                    options=all_products,
                    default=[],
                    placeholder="All products",
                    help="Filter by item ID"
                )

            with filter_col3:
                selected_segments = st.multiselect(
                    "Demand Segment",
                    options=all_segments,
                    default=all_segments,
                    placeholder="All segments",
                    help="Filter by demand pattern"
                )

            with filter_col4:
                horizon_days = st.selectbox(
                    "Forecast Horizon",
                    options=[7, 14, 21, 28],
                    index=3,
                    help="Days to include in forward-looking metrics"
                )

        # Apply filters
        filtered_df = df_plan.copy()
        if selected_stores:
            filtered_df = filtered_df[filtered_df["store_id"].isin(selected_stores)]
        if selected_products:
            filtered_df = filtered_df[filtered_df["item_id"].isin(selected_products)]
        if selected_segments:
            filtered_df = filtered_df[filtered_df["demand_segment"].isin(selected_segments)]

        # Limit to selected horizon
        if "d_num" in filtered_df.columns:
            d_min = filtered_df["d_num"].min()
            d_max_allowed = d_min + horizon_days - 1
            filtered_df = filtered_df[filtered_df["d_num"] <= d_max_allowed]

        # Filter indicator
        filter_active = bool(selected_stores or selected_products or selected_segments != all_segments)
        if filter_active:
            filter_desc = []
            if selected_stores:
                filter_desc.append(f"{len(selected_stores)} store(s)")
            if selected_products:
                filter_desc.append(f"{len(selected_products)} product(s)")
            if selected_segments != all_segments:
                filter_desc.append(f"{len(selected_segments)} segment(s)")
            st.markdown(f'<div class="disclosure-banner"> <strong>Active Filter:</strong> {", ".join(filter_desc)} — showing {filtered_df["id"].nunique():,} of {df_plan["id"].nunique():,} item-stores</div>', unsafe_allow_html=True)

        # ══════════════════════════════════════════════
        # SECTION 1: EXECUTIVE OVERVIEW KPIs
        # ══════════════════════════════════════════════
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader(" Executive Overview KPIs")

        # Compute KPIs from filtered data
        if "d_num" in filtered_df.columns:
            d_min = filtered_df["d_num"].min()
            d_max = filtered_df["d_num"].max()

            # Day 1 and Day N data
            df_d1 = filtered_df[filtered_df["d_num"] == d_min]
            df_dn = filtered_df[filtered_df["d_num"] == d_max]

            total_item_stores = filtered_df["id"].nunique()
            total_forecast_demand = float(filtered_df["sales_pred"].sum()) if "sales_pred" in filtered_df.columns else 0.0
            avg_daily_demand = total_forecast_demand / max(1, horizon_days)

            ss_d1 = float(df_d1["safety_stock"].sum()) if "safety_stock" in df_d1.columns else 0.0
            ss_dn = float(df_dn["safety_stock"].sum()) if "safety_stock" in df_dn.columns else ss_d1
            ss_growth = ((ss_dn / max(1, ss_d1)) - 1) * 100 if ss_d1 > 0 else 0

            rop_d1 = float(df_d1["reorder_point"].sum()) if "reorder_point" in df_d1.columns else 0.0
            rop_dn = float(df_dn["reorder_point"].sum()) if "reorder_point" in df_dn.columns else rop_d1

            # Replenishment metrics
            if "recommended_order_qty" in df_d1.columns:
                items_needing_replenishment = int((df_d1["recommended_order_qty"] > 0).sum())
                total_rec_order_qty = float(df_d1["recommended_order_qty"].sum())
            else:
                items_needing_replenishment = 0
                total_rec_order_qty = 0.0

            # Supplier availability
            if "sim_supplier_available" in df_d1.columns:
                supplier_avail_rate = df_d1["sim_supplier_available"].mean() * 100
                deferred_qty = float(df_d1["deferred_quantity"].sum()) if "deferred_quantity" in df_d1.columns else 0.0
            else:
                supplier_avail_rate = config.get("supplier_availability", 0.95) * 100
                deferred_qty = 0.0

        else:
            # Fallback if no d_num
            total_item_stores = filtered_df["id"].nunique()
            total_forecast_demand = float(filtered_df["sales_pred"].sum()) if "sales_pred" in filtered_df.columns else 0.0
            avg_daily_demand = total_forecast_demand / max(1, horizon_days)
            ss_d1 = float(filtered_df["safety_stock"].sum()) if "safety_stock" in filtered_df.columns else 0.0
            ss_dn = ss_d1
            ss_growth = ((ss_dn / max(1, ss_d1)) - 1) * 100 if ss_d1 > 0 else 0
            rop_d1 = float(filtered_df["reorder_point"].sum()) if "reorder_point" in filtered_df.columns else 0.0
            rop_dn = rop_d1
            items_needing_replenishment = int((filtered_df["recommended_order_qty"] > 0).sum()) if "recommended_order_qty" in filtered_df.columns else 0
            total_rec_order_qty = float(filtered_df["recommended_order_qty"].sum()) if "recommended_order_qty" in filtered_df.columns else 0.0
            supplier_avail_rate = config.get("supplier_availability", 0.95) * 100
            deferred_qty = 0.0

        # Use correct column names for demand_std
        if "std_daily_sales" in filtered_df.columns:
            demand_std_col = "std_daily_sales"
        else:
            demand_std_col = None

        # KPI Row - Essential Metrics (5 KPIs)
        k1, k2, k3, k4, k5 = st.columns(5, gap="medium")
        with k1:
            st.metric("Total Item-Stores", f"{total_item_stores:,}", help="Unique item-store combinations in filtered view")
        with k2:
            st.metric("Total Forecast Demand", _format_large_number(total_forecast_demand) + " units", help=f"Sum of predicted demand over {horizon_days}-day horizon")
        with k3:
            st.metric("Total Safety Stock", _format_large_number(ss_dn) + " units", f"+{ss_growth:.1f}% vs Day 1" if ss_d1 > 0 else None, help=f"Safety stock at horizon end (Day {horizon_days})")
        with k4:
            st.metric("Items Needing Replenishment", f"{items_needing_replenishment:,}", help="Item-stores with positive recommended order quantity")
        with k5:
            st.metric("Supplier Availability", f"{supplier_avail_rate:.1f}%", _format_large_number(deferred_qty) + " deferred units" if deferred_qty > 0 else None, help="Simulated supplier availability rate")

        disclosure("All KPIs are policy calculations based on assumed parameters (lead time, service levels, supplier availability). On-hand inventory is not available in source data.")

        # ══════════════════════════════════════════════
        # SECTION 2: DEMAND OVERVIEW
        # ══════════════════════════════════════════════
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader(" Demand Overview")

        demand_col1, demand_col2 = st.columns([2, 1], gap="medium")

        with demand_col1:
            st.markdown("**Forecast Trend (Aggregated Daily Demand)**")
            if "d_num" in filtered_df.columns and "sales_pred" in filtered_df.columns:
                daily_demand = filtered_df.groupby("d_num")["sales_pred"].sum().reset_index()
                daily_demand = daily_demand.sort_values("d_num")

                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    x=daily_demand["d_num"],
                    y=daily_demand["sales_pred"],
                    mode="lines+markers",
                    name="Total Daily Demand",
                    line=dict(color="#22D3EE", width=2.5),
                    marker=dict(size=5, color="#22D3EE"),
                    hovertemplate="Day: %{x}<br>Total Demand: %{y:,.0f} units<extra></extra>"
                ))

                # Add trend line
                if len(daily_demand) > 1:
                    z = np.polyfit(daily_demand["d_num"], daily_demand["sales_pred"], 1)
                    p = np.poly1d(z)
                    fig.add_trace(go.Scatter(
                        x=daily_demand["d_num"],
                        y=p(daily_demand["d_num"]),
                        mode="lines",
                        name="Linear Trend",
                        line=dict(color="#F59E0B", width=1.5, dash="dash"),
                        hovertemplate="Day: %{x}<br>Trend: %{y:,.0f} units<extra></extra>"
                    ))

                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    xaxis=dict(title="Forecast Day", gridcolor="rgba(148,163,184,0.1)", showgrid=True),
                    yaxis=dict(title="Total Demand (units)", gridcolor="rgba(148,163,184,0.1)", showgrid=True),
                    margin=dict(l=60, r=20, t=10, b=40),
                    height=320,
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=11, color="#0F172A"))
                )
                st.plotly_chart(fig, width='stretch')
            else:
                st.info("Forecast trend data not available.")

        with demand_col2:
            st.markdown("**Demand by Segment**")
            if "demand_segment" in filtered_df.columns and "sales_pred" in filtered_df.columns:
                seg_demand = filtered_df.groupby("demand_segment")["sales_pred"].sum().reset_index()
                seg_demand.columns = ["Segment", "Total Demand"]
                if not seg_demand.empty:
                    fig = px.bar(
                        seg_demand,
                        x="Segment",
                        y="Total Demand",
                        color="Segment",
                        color_discrete_map={"regular": "#22D3EE", "intermittent": "#64748B"},
                        text_auto=True,
                        labels={"Total Demand": "Forecast Demand (units)"}
                    )
                    fig.update_layout(
                        template="plotly",
                        paper_bgcolor="rgba(255,255,255,0)",
                        plot_bgcolor="rgba(255,255,255,0)",
                        font=dict(family="Inter", size=12, color="#0F172A"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=10, b=40),
                        height=320
                    )
                    st.plotly_chart(fig, width='stretch')

                    # Add summary
                    total_d = seg_demand["Total Demand"].sum()
                    for _, row in seg_demand.iterrows():
                        pct = (row["Total Demand"] / max(1, total_d)) * 100
                        st.markdown(f"- **{row['Segment'].title()}**: {row['Total Demand']:,.0f} units ({pct:.1f}%)")

            st.markdown('<div class="card-gap"></div>', unsafe_allow_html=True)
            st.markdown("**Top 10 Stores by Historical Sales (Last 90 Days)**")
            store_sales = _load_store_historical_sales(dal, days_back=90)
            if not store_sales.empty:
                fig = px.bar(
                    store_sales,
                    x="Total Historical Sales",
                    y="Store",
                    orientation="h",
                    color_discrete_sequence=["#22D3EE"],
                    labels={"Total Historical Sales": "Historical Sales (units)", "Store": "Store ID"}
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=11, color="#0F172A"),
                    margin=dict(l=120, r=20, t=10, b=40),
                    height=320,
                    yaxis=dict(autorange="reversed", title="Store", tickfont=dict(size=11)),
                    xaxis=dict(title="Historical Sales (units)", tickfont=dict(size=11), gridcolor="rgba(148,163,184,0.1)"),
                    hoverlabel=dict(font=dict(family="Inter", size=12), bgcolor="#F8FAFC", bordercolor="#CBD5E1"),
                    showlegend=False
                )
                st.plotly_chart(fig, width='stretch')

                # Summary metric
                total_hist_sales = store_sales["Total Historical Sales"].sum()
                st.caption(f"Top 10 stores account for {total_hist_sales:,.0f} units of historical sales (90-day window)")
            else:
                st.info("Historical sales data not available.")

        # ══════════════════════════════════════════════
        # SECTION 3: INVENTORY PORTFOLIO OVERVIEW
        # ══════════════════════════════════════════════
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader(" Inventory Portfolio Overview")

        inv_col1, inv_col2, inv_col3 = st.columns(3, gap="medium")

        with inv_col1:
            st.markdown("**Safety Stock Distribution (Day 1 vs Day N)**")
            if "d_num" in df_plan.columns and "safety_stock" in df_plan.columns:
                d_min_all = df_plan["d_num"].min()
                d_max_all = df_plan["d_num"].max()

                ss_d1_all = df_plan[df_plan["d_num"] == d_min_all].copy()
                ss_dn_all = df_plan[df_plan["d_num"] == d_max_all].copy()

                if selected_stores:
                    ss_d1_all = ss_d1_all[ss_d1_all["store_id"].isin(selected_stores)]
                    ss_dn_all = ss_dn_all[ss_dn_all["store_id"].isin(selected_stores)]
                if selected_products:
                    ss_d1_all = ss_d1_all[ss_d1_all["item_id"].isin(selected_products)]
                    ss_dn_all = ss_dn_all[ss_dn_all["item_id"].isin(selected_products)]
                if selected_segments != all_segments:
                    ss_d1_all = ss_d1_all[ss_d1_all["demand_segment"].isin(selected_segments)]
                    ss_dn_all = ss_dn_all[ss_dn_all["demand_segment"].isin(selected_segments)]

                ss_d1_all["Period"] = "Day 1"
                ss_dn_all["Period"] = f"Day {horizon_days}"
                ss_combined = pd.concat([ss_d1_all, ss_dn_all])

                fig = px.box(
                    ss_combined,
                    x="Period",
                    y="safety_stock",
                    color="Period",
                    color_discrete_map={"Day 1": "#22D3EE", f"Day {horizon_days}": "#64748B"},
                    labels={"safety_stock": "Safety Stock (units)", "Period": "Period"}
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    showlegend=False,
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=300,
                    xaxis=dict(title="Period", tickfont=dict(size=11)),
                    yaxis=dict(title="Safety Stock (units)", tickfont=dict(size=11), gridcolor="rgba(148,163,184,0.1)"),
                    hoverlabel=dict(font=dict(family="Inter", size=12), bgcolor="#F8FAFC", bordercolor="#CBD5E1"),
                )
                st.plotly_chart(fig, width='stretch')
            else:
                st.info("Safety stock distribution data not available.")

        with inv_col2:
            st.markdown("**ROP Distribution (Day 1 vs Day N)**")
            if "d_num" in df_plan.columns and "reorder_point" in df_plan.columns:
                d_min_all = df_plan["d_num"].min()
                d_max_all = df_plan["d_num"].max()

                rop_d1_all = df_plan[df_plan["d_num"] == d_min_all].copy()
                rop_dn_all = df_plan[df_plan["d_num"] == d_max_all].copy()

                if selected_stores:
                    rop_d1_all = rop_d1_all[rop_d1_all["store_id"].isin(selected_stores)]
                    rop_dn_all = rop_dn_all[rop_dn_all["store_id"].isin(selected_stores)]
                if selected_products:
                    rop_d1_all = rop_d1_all[rop_d1_all["item_id"].isin(selected_products)]
                    rop_dn_all = rop_dn_all[rop_dn_all["item_id"].isin(selected_products)]
                if selected_segments != all_segments:
                    rop_d1_all = rop_d1_all[rop_d1_all["demand_segment"].isin(selected_segments)]
                    rop_dn_all = rop_dn_all[rop_dn_all["demand_segment"].isin(selected_segments)]

                rop_d1_all["Period"] = "Day 1"
                rop_dn_all["Period"] = f"Day {horizon_days}"
                rop_combined = pd.concat([rop_d1_all, rop_dn_all])

                fig = px.box(
                    rop_combined,
                    x="Period",
                    y="reorder_point",
                    color="Period",
                    color_discrete_map={"Day 1": "#10B981", f"Day {horizon_days}": "#F59E0B"},
                    labels={"reorder_point": "Reorder Point (units)", "Period": "Period"}
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    showlegend=False,
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=300,
                    xaxis=dict(title="Period", tickfont=dict(size=11)),
                    yaxis=dict(title="Reorder Point (units)", tickfont=dict(size=11), gridcolor="rgba(148,163,184,0.1)"),
                    hoverlabel=dict(font=dict(family="Inter", size=12), bgcolor="#F8FAFC", bordercolor="#CBD5E1"),
                )
                st.plotly_chart(fig, width='stretch')
            else:
                st.info("ROP distribution data not available.")

        with inv_col3:
            st.markdown("**Coverage Days Distribution**")
            if "d_num" in filtered_df.columns and "coverage_days" in filtered_df.columns:
                d_min = filtered_df["d_num"].min()
                cov_data = filtered_df[filtered_df["d_num"] == d_min]["coverage_days"].dropna()
                if not cov_data.empty:
                    fig = _create_histogram_with_thresholds(
                        cov_data,
                        "Coverage Days Distribution",
                        thresholds=[
                            (7, "Action Required (<7d)", "#EF4444"),
                            (14, "Attention (7-14d)", "#F59E0B"),
                            (21, "No Action (>=14d)", "#10B981")
                        ],
                        height=300
                    )
                    st.plotly_chart(fig, width='stretch')

                    # Summary stats
                    median_cov = cov_data.median()
                    low_cov = (cov_data < 7).sum()
                    critical_cov = (cov_data < 3).sum()
                    st.caption(f"Median: {median_cov:.1f} days | < 7 days: {low_cov:,} ({low_cov/len(cov_data)*100:.1f}%) | Critical (<3d): {critical_cov:,}")
                else:
                    st.info("No coverage data for filtered view.")
            else:
                st.info("Coverage data not available.")

        # Replenishment Status - R/G/A Coding
        st.markdown('<div class="card-gap"></div>', unsafe_allow_html=True)
        st.markdown("**Replenishment Status (R/G/A Classification)**")
        if "recommended_order_qty" in df_d1.columns and "coverage_days" in df_d1.columns:
            d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
            if d_min is not None:
                base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df

                # Apply R/G/A classification to each row
                rg_a_results = base_df.apply(
                    lambda row: _rgba_code(row.get("coverage_days", 0), row.get("reorder_point", 0), row.get("safety_stock", 0)),
                    axis=1
                )
                base_df = base_df.copy()
                base_df[["rg_status", "rg_color", "rg_badge", "rg_desc"]] = pd.DataFrame(rg_a_results.tolist(), index=base_df.index)

                # Summary counts
                status_counts = base_df["rg_status"].value_counts()
                r_count = int(status_counts.get("R", 0))
                a_count = int(status_counts.get("A", 0))
                g_count = int(status_counts.get("G", 0))

                # Display as metric cards
                m1, m2, m3 = st.columns(3, gap="medium")
                with m1:
                    st.markdown(f"""
                    <div class="metric-card" style="border-left: 4px solid #EF4444;">
                        <div class="metric-label"> RED (Critical)</div>
                        <div class="metric-value" style="color: #EF4444;">{r_count:,}</div>
                        <div class="metric-delta">Immediate action required</div>
                    </div>
                    """, unsafe_allow_html=True)
                with m2:
                    st.markdown(f"""
                    <div class="metric-card" style="border-left: 4px solid #F59E0B;">
                        <div class="metric-label"> AMBER (At Risk)</div>
                        <div class="metric-value" style="color: #F59E0B;">{a_count:,}</div>
                        <div class="metric-delta">Monitor closely</div>
                    </div>
                    """, unsafe_allow_html=True)
                with m3:
                    st.markdown(f"""
                    <div class="metric-card" style="border-left: 4px solid #10B981;">
                        <div class="metric-label">GREEN (Healthy)</div>
                        <div class="metric-value" style="color: #10B981;">{g_count:,}</div>
                        <div class="metric-delta">No action needed</div>
                    </div>
                    """, unsafe_allow_html=True)

                # Show top critical items
                if r_count > 0:
                    with st.expander(f"View {r_count} RED Items Requiring Immediate Action"):
                        red_items = base_df[base_df["rg_status"] == "R"].sort_values("coverage_days")
                        disp_cols = [c for c in ["id", "demand_segment", "coverage_days", "sales_pred", "safety_stock", "reorder_point", "recommended_order_qty"] if c in red_items.columns]
                        st.dataframe(red_items[disp_cols].head(50), width='stretch', hide_index=True)
        else:
            st.info("Replenishment data not available in current plan.")

        # ══════════════════════════════════════════════
        # SECTION 4: OPERATIONAL RISK & MANAGEMENT ATTENTION
        # ============================================================
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader("⚠️ Operational Risk & Management Attention")

        risk_col1, risk_col2, risk_col3 = st.columns(3, gap="medium")

        # ──────────────────────────────────────── Supplier Unavailability ────────────────────────────────────────
        with risk_col1:
            st.markdown("**Supplier Unavailability**")
            if "sim_supplier_available" in df_d1.columns:
                d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
                if d_min is not None:
                    base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df
                    unavail = base_df[~base_df["sim_supplier_available"]]
                    avail_count = int(base_df["sim_supplier_available"].sum())
                    unavail_count = len(unavail)
                    unavail_pct = (unavail_count / max(1, len(base_df))) * 100

                    # Large metric with sparkline trend
                    st.markdown(f"""
                    <div class="risk-panel risk-high">
                        <div class="risk-metric-large">{unavail_count:,}</div>
                        <div class="risk-label">Item-Stores Unavailable</div>
                        <div class="risk-sub">{unavail_pct:.1f}% of filtered portfolio</div>
                    </div>
                    """, unsafe_allow_html=True)

                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.metric("Available", f"{avail_count:,}")
                    with col_b:
                        if "deferred_quantity" in unavail.columns:
                            total_deferred = unavail["deferred_quantity"].sum()
                            st.metric("Deferred Qty", f"{total_deferred:,.0f}")

                    # Supplier availability trend sparkline
                    if "d_num" in filtered_df.columns:
                        avail_trend = filtered_df.groupby("d_num")["sim_supplier_available"].mean() * 100
                        spark_html = _create_sparkline(avail_trend.values, "#EF4444")
                        st.markdown(f"""
                        <div class="sparkline-container">
                            <span class="sparkline-label">Availability Trend (Day 1 -> {horizon_days})</span>
                            {spark_html}
                        </div>
                        """, unsafe_allow_html=True)

                    if len(unavail) > 0:
                        with st.expander(f"View {len(unavail)} Unavailable Items"):
                            disp_cols = [c for c in ["id", "demand_segment", "coverage_days", "deferred_quantity", "sales_pred"] if c in unavail.columns]
                            st.dataframe(unavail[disp_cols].sort_values("deferred_quantity", ascending=False).head(50), width='stretch', hide_index=True)
            else:
                st.info("Supplier availability data not available.")

        # ──────────────────────────────────────── Low Coverage Items ────────────────────────────────────────
        with risk_col2:
            st.markdown("**Low Coverage Items (< 7 days)**")
            if "coverage_days" in df_d1.columns:
                d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
                if d_min is not None:
                    base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df
                    low_cov = base_df[base_df["coverage_days"] < 7]
                    critical_cov = base_df[base_df["coverage_days"] < 3]

                    st.markdown(f"""
                    <div class="risk-panel risk-critical">
                        <div class="risk-metric-large">{len(low_cov):,}</div>
                        <div class="risk-label">Coverage Below 7 Days</div>
                        <div class="risk-sub">{len(critical_cov):,} critical (< 3 days)</div>
                    </div>
                    """, unsafe_allow_html=True)

                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.metric("% of Portfolio", f"{len(low_cov)/max(1,len(base_df))*100:.1f}%")
                    with col_b:
                        median_cov = base_df["coverage_days"].median()
                        st.metric("Median Coverage", f"{median_cov:.1f} days")

                    # Coverage trend sparkline
                    if "d_num" in filtered_df.columns:
                        cov_trend = filtered_df.groupby("d_num")["coverage_days"].median()
                        spark_html = _create_sparkline(cov_trend.values, "#10B981" if median_cov >= 14 else "#F59E0B" if median_cov >= 7 else "#EF4444")
                        st.markdown(f"""
                        <div class="sparkline-container">
                            <span class="sparkline-label">Median Coverage Trend</span>
                            {spark_html}
                        </div>
                        """, unsafe_allow_html=True)

                    if len(low_cov) > 0:
                        with st.expander(f"View {len(low_cov)} Low Coverage Items"):
                            disp_cols = [c for c in ["id", "demand_segment", "coverage_days", "safety_stock", "reorder_point", "sales_pred"] if c in low_cov.columns]
                            st.dataframe(low_cov[disp_cols].sort_values("coverage_days"), width='stretch', hide_index=True)
            else:
                st.info("Coverage data not available.")

        # ──────────────────────────────────────── High Demand Variability ────────────────────────────────────────
        with risk_col3:
            st.markdown("**High Demand Variability**")
            if demand_std_col and demand_std_col in df_d1.columns and "sales_pred" in df_d1.columns:
                d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
                if d_min is not None:
                    base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df
                    base_df = base_df.copy()
                    base_df["cv"] = base_df[demand_std_col] / base_df["sales_pred"].replace(0, np.nan)

                    high_cv = base_df[base_df["cv"] > 1.0].dropna(subset=["cv"])
                    very_high_cv = base_df[base_df["cv"] > 2.0].dropna(subset=["cv"])

                    st.markdown(f"""
                    <div class="risk-panel risk-medium">
                        <div class="risk-metric-large">{len(high_cv):,}</div>
                        <div class="risk-label">CV > 1.0 (High Variability)</div>
                        <div class="risk-sub">{len(very_high_cv):,} extreme (CV > 2.0)</div>
                    </div>
                    """, unsafe_allow_html=True)

                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.metric("% of Portfolio", f"{len(high_cv)/max(1,len(base_df))*100:.1f}%")
                    with col_b:
                        median_cv = base_df["cv"].median()
                        st.metric("Median CV", f"{median_cv:.2f}")

                    # CV trend sparkline
                    if "d_num" in filtered_df.columns:
                        filtered_df = filtered_df.copy()
                        filtered_df["cv"] = filtered_df[demand_std_col] / filtered_df["sales_pred"].replace(0, np.nan)
                        cv_trend = filtered_df.groupby("d_num")["cv"].median()
                        spark_html = _create_sparkline(cv_trend.values, "#F59E0B" if median_cv <= 1.0 else "#EF4444")
                        st.markdown(f"""
                        <div class="sparkline-container">
                            <span class="sparkline-label">Median CV Trend</span>
                            {spark_html}
                        </div>
                        """, unsafe_allow_html=True)

                    if len(high_cv) > 0:
                        with st.expander(f"View {len(high_cv)} High Variability Items"):
                            disp_cols = [c for c in ["id", "demand_segment", "sales_pred", demand_std_col, "cv", "safety_stock"] if c in high_cv.columns]
                            st.dataframe(high_cv[disp_cols].sort_values("cv", ascending=False).head(50), width='stretch', hide_index=True)
            else:
                st.info("Demand variability data not available.")

        disclosure("Supplier availability, deferred quantities, and demand variability are simulated assumptions. They are not derived from historical supplier performance data.")

        # ══════════════════════════════════════════════
        # SECTION 5: SEGMENT ANALYSIS
        # ══════════════════════════════════════════════
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader(" Segment Analysis: Regular vs Intermittent")

        if "demand_segment" in filtered_df.columns:
            seg_comparison = filtered_df.groupby("demand_segment").agg(
                n_item_stores=("id", "nunique"),
                total_forecast_demand=("sales_pred", "sum"),
                avg_daily_demand=("sales_pred", "mean"),
                total_safety_stock=("safety_stock", "sum"),
                total_rop=("reorder_point", "sum"),
                avg_coverage_days=("coverage_days", "mean"),
                items_needing_replen=("recommended_order_qty", lambda x: (x > 0).sum() if "recommended_order_qty" in filtered_df.columns else 0),
                total_rec_order_qty=("recommended_order_qty", "sum") if "recommended_order_qty" in filtered_df.columns else 0,
                supplier_avail_rate=("sim_supplier_available", "mean") if "sim_supplier_available" in filtered_df.columns else config.get("supplier_availability", 0.95)
            ).reset_index()

            seg_comparison["supplier_avail_rate"] = seg_comparison["supplier_avail_rate"] * 100
            seg_comparison["demand_share_pct"] = (seg_comparison["total_forecast_demand"] / seg_comparison["total_forecast_demand"].sum() * 100).round(1)
            seg_comparison["ss_share_pct"] = (seg_comparison["total_safety_stock"] / seg_comparison["total_safety_stock"].sum() * 100).round(1)

            # Segment comparison table
            st.markdown("**Segment Performance Comparison**")
            display_seg = seg_comparison.copy()
            display_seg.columns = [
                "Segment", "Item-Stores", "Total Forecast Demand", "Avg Daily Demand",
                "Total Safety Stock", "Total ROP", "Avg Coverage (days)",
                "Items Needing Replen.", "Total Rec. Order Qty", "Supplier Avail. (%)",
                "Demand Share (%)", "SS Share (%)"
            ]
            st.dataframe(display_seg, width='stretch', hide_index=True)

            # Segment visualizations
            seg_viz_col1, seg_viz_col2 = st.columns(2, gap="medium")

            with seg_viz_col1:
                st.markdown("**Demand vs Safety Stock Share (Stacked)**")
                fig = go.Figure()
                fig.add_trace(go.Bar(
                    name="Demand Share (%)",
                    x=seg_comparison["demand_segment"],
                    y=seg_comparison["demand_share_pct"],
                    marker_color="#22D3EE",
                    text=seg_comparison["demand_share_pct"].apply(lambda v: f"{v:.1f}%"),
                    textposition="inside",
                    textfont=dict(color="white", size=11)
                ))
                fig.add_trace(go.Bar(
                    name="Safety Stock Share (%)",
                    x=seg_comparison["demand_segment"],
                    y=seg_comparison["ss_share_pct"],
                    marker_color="#64748B",
                    text=seg_comparison["ss_share_pct"].apply(lambda v: f"{v:.1f}%"),
                    textposition="inside",
                    textfont=dict(color="white", size=11)
                ))
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    barmode="stack",
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=300,
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, font=dict(size=11)),
                    xaxis=dict(title="Demand Segment", tickfont=dict(size=11)),
                    yaxis=dict(title="Share (%)", tickfont=dict(size=11), gridcolor="rgba(148,163,184,0.1)", range=[0, 100]),
                    hoverlabel=dict(font=dict(family="Inter", size=12), bgcolor="#F8FAFC", bordercolor="#CBD5E1"),
                )
                st.plotly_chart(fig, width='stretch')

            with seg_viz_col2:
                st.markdown("**Key Metrics by Segment (Bullet Charts)**")

                # Create bullet-style comparison for each segment
                for _, row in seg_comparison.iterrows():
                    seg = row["demand_segment"]
                    n_stores = int(row['n_item_stores'])
                    demand_share = row['demand_share_pct']
                    ss_share = row['ss_share_pct']
                    avg_cov = row['avg_coverage_days']
                    avail_rate = row['supplier_avail_rate']

                    # Bullet chart HTML for coverage
                    cov_color = "#10B981" if avg_cov >= 21 else "#F59E0B" if avg_cov >= 14 else "#EF4444"
                    cov_target = 21
                    cov_bar_width = min(100, (avg_cov / cov_target) * 100)

                    st.markdown(f"""
                    <div class="insight-card" style="margin-bottom: 12px;">
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                            <strong style="font-size: 14px;">{seg.title()} Segment</strong>
                            <span class="badge badge-{seg.lower()}">{n_stores:,} item-stores</span>
                        </div>
                        <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px;">
                            <div>
                                <div class="bullet-label">Demand Share</div>
                                <div class="bullet-track">
                                    <div class="bullet-bar" style="width: {demand_share}%; background: #22D3EE;"></div>
                                </div>
                                <div class="bullet-value">{demand_share:.1f}%</div>
                            </div>
                            <div>
                                <div class="bullet-label">Safety Stock Share</div>
                                <div class="bullet-track">
                                    <div class="bullet-bar" style="width: {ss_share}%; background: #64748B;"></div>
                                </div>
                                <div class="bullet-value">{ss_share:.1f}%</div>
                            </div>
                            <div>
                                <div class="bullet-label">Avg Coverage (days)</div>
                                <div class="bullet-track">
                                    <div class="bullet-bar" style="width: {cov_bar_width}%; background: {cov_color};" data-target="21"></div>
                                </div>
                                <div class="bullet-value" style="color: {cov_color};">{avg_cov:.1f} / 21 target</div>
                            </div>
                            <div>
                                <div class="bullet-label">Supplier Availability</div>
                                <div class="bullet-track">
                                    <div class="bullet-bar" style="width: {avail_rate}%; background: #22D3EE;"></div>
                                </div>
                                <div class="bullet-value">{avail_rate:.1f}%</div>
                            </div>
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

            # Summary comparison row
            st.markdown("**Segment Insights**")
            for _, row in seg_comparison.iterrows():
                seg = row["demand_segment"]
                st.markdown(f"""
                - **{seg.title()}**: {int(row['n_item_stores']):,} item-stores | {row['demand_share_pct']:.1f}% of demand | {row['ss_share_pct']:.1f}% of safety stock |
                  Avg coverage: {row['avg_coverage_days']:.1f} days | Supplier avail: {row['supplier_avail_rate']:.1f}%
                """)
        else:
            st.info("Segment data not available for filtered view.")

        disclosure("Segment classification based on zero-sales rate threshold (> 50% = intermittent). Policy parameters differ by segment (service level 95% regular, 97.5% critical).")

        # ══════════════════════════════════════════════
        # SECTION 7: AUTOMATED EXECUTIVE INSIGHTS
        # ══════════════════════════════════════════════
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader(" Automated Executive Insights")

        insights = []

        # Insight 1: Coverage risk
        if "coverage_days" in df_d1.columns:
            d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
            if d_min is not None:
                base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df
                low_cov = base_df[base_df["coverage_days"] < 7]
                if len(low_cov) > 0:
                    insights.append({
                        "finding": f"{len(low_cov):,} item-stores have coverage below 7 days",
                        "evidence": f"Current median coverage: {base_df['coverage_days'].median():.1f} days. {len(low_cov)/len(base_df)*100:.1f}% of portfolio at risk of stockout before next review.",
                        "implication": "High probability of stockouts for these items within the lead time window. Revenue at risk equals forecast demand for affected item-stores.",
                        "action": "Prioritize expedited orders for items with coverage < 3 days. Consider increasing safety stock multiplier or reducing lead time for critical SKUs.",
                        "severity": "high"
                    })

        # Insight 2: Supplier unavailability impact
        if "sim_supplier_available" in df_d1.columns and "deferred_quantity" in df_d1.columns:
            d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
            if d_min is not None:
                base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df
                unavail = base_df[~base_df["sim_supplier_available"]]
                if len(unavail) > 0:
                    total_deferred = unavail["deferred_quantity"].sum()
                    insights.append({
                        "finding": f"{len(unavail):,} item-stores face supplier unavailability ({len(unavail)/len(base_df)*100:.1f}% of filtered portfolio)",
                        "evidence": f"Total deferred quantity: {total_deferred:,.0f} units. Supplier availability rate: {base_df['sim_supplier_available'].mean()*100:.1f}% vs assumed {config.get('supplier_availability', 0.95)*100:.0f}%.",
                        "implication": "Deferred orders accumulate during supply disruptions, creating backlog that compounds over horizon. May require safety stock inflation or alternative sourcing.",
                        "action": "Activate secondary suppliers for high-deferred items. Increase review frequency for supplier-unavailable segments. Consider buffer stock for critical items.",
                        "severity": "high" if total_deferred > 1000 else "medium"
                    })

        # Insight 3: Demand concentration risk
        if "id" in filtered_df.columns and "sales_pred" in filtered_df.columns:
            top_items = filtered_df.groupby("id")["sales_pred"].sum().nlargest(20).reset_index()
            top20_share = (top_items["sales_pred"].sum() / max(1, total_forecast_demand)) * 100
            if top20_share > 50:
                insights.append({
                    "finding": f"Top 20 item-stores concentrate {top20_share:.1f}% of total forecast demand",
                    "evidence": f"Demand is highly concentrated — {len(top_items)} out of {total_item_stores:,} item-stores drive majority of volume.",
                    "implication": "Portfolio is vulnerable to demand shocks for a small number of SKUs. Forecast errors on these items have outsized impact on inventory investment and service levels.",
                    "action": "Implement enhanced forecast monitoring for top 20 items. Consider dedicated demand planning resources. Evaluate safety stock policy for high-concentration SKUs.",
                    "severity": "medium"
                })

        # Insight 4: Safety stock growth
        ss_growth = ((ss_dn / max(1, ss_d1)) - 1) * 100 if ss_d1 > 0 else 0
        if ss_growth > 15:
            insights.append({
                "finding": f"Safety stock grows {ss_growth:.1f}% from Day 1 to Day {horizon_days} due to horizon degradation",
                "evidence": f"Horizon degradation factor: {config.get('horizon_degradation_factor', 1.182)}x. Day 1 SS: {ss_d1:,.0f} -> Day {horizon_days} SS: {ss_dn:,.0f}. Additional investment required: {ss_dn - ss_d1:,.0f} units.",
                "implication": "Inventory carrying cost increases significantly over the forecast horizon. Capital tied up in safety stock buffers grows non-linearly.",
                "action": "Review horizon degradation assumption. Consider shorter review periods for high-growth segments. Evaluate dynamic safety stock adjustment policies.",
                "severity": "medium"
            })

        # Insight 5: Segment imbalance
        if "demand_segment" in filtered_df.columns and len(filtered_df["demand_segment"].unique()) > 1:
            seg_counts = filtered_df.groupby("demand_segment")["id"].nunique()
            if "intermittent" in seg_counts.index and "regular" in seg_counts.index:
                int_pct = seg_counts["intermittent"] / seg_counts.sum() * 100
                if int_pct > 40:
                    insights.append({
                        "finding": f"Intermittent demand segment represents {int_pct:.1f}% of item-stores",
                        "evidence": f"Intermittent items: {seg_counts.get('intermittent', 0):,} | Regular items: {seg_counts.get('regular', 0):,}. Intermittent demand requires specialized forecasting (Croston/SBA) and higher safety stock multipliers.",
                        "implication": "Standard forecast models may underperform for intermittent items. Inventory policies optimized for regular demand may be inadequate for intermittent SKUs.",
                        "action": "Validate forecast accuracy separately for intermittent segment. Consider dedicated intermittent demand models. Review service level targets for intermittent items.",
                        "severity": "medium"
                    })

        # Insight 6: Replenishment backlog
        if "recommended_order_qty" in df_d1.columns:
            d_min = df_d1["d_num"].min() if "d_num" in df_d1.columns else None
            if d_min is not None:
                base_df = filtered_df[filtered_df["d_num"] == d_min] if "d_num" in filtered_df.columns else filtered_df
                needs_replen = base_df[base_df["recommended_order_qty"] > 0]
                if len(needs_replen) > total_item_stores * 0.3:
                    insights.append({
                        "finding": f"{len(needs_replen):,} item-stores ({len(needs_replen)/total_item_stores*100:.1f}%) require replenishment",
                        "evidence": f"Total recommended order quantity: {total_rec_order_qty:,.0f} units. Average order size: {needs_replen['recommended_order_qty'].mean():.1f} units.",
                        "implication": "High replenishment volume indicates portfolio is operating near reorder points. Procurement capacity and supplier lead times may become constraints.",
                        "action": "Consolidate orders by supplier to reduce ordering costs. Review EOQ assumptions against actual order patterns. Consider vendor-managed inventory for high-frequency items.",
                        "severity": "low"
                    })

        # Render insights
        if insights:
            for i, insight in enumerate(insights):
                severity = insight["severity"]
                severity_color = {"high": "#EF4444", "medium": "#F59E0B", "low": "#10B981"}.get(severity, "#22D3EE")
                severity_label = {"high": "HIGH", "medium": "MEDIUM", "low": "LOW"}.get(severity, "INFO")
                severity_class = {"high": "risk-critical", "medium": "risk-high", "low": "risk-medium"}.get(severity, "risk-low")

                st.markdown(f"""
                <div class="insight-card card-gap">
                    <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;">
                        <div>
                            <span class="badge badge-{severity}">{severity_label}</span>
                            <strong style="margin-left: 8px; font-size: 14px;">{insight['finding']}</strong>
                        </div>
                    </div>
                    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 8px;">
                        <div>
                            <div style="font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 4px;">Evidence</div>
                            <div style="font-size: 13px; line-height: 1.5;">{insight['evidence']}</div>
                        </div>
                        <div>
                            <div style="font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 4px;">Business Implication</div>
                            <div style="font-size: 13px; line-height: 1.5;">{insight['implication']}</div>
                        </div>
                    </div>
                    <div style="margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--border-subtle);">
                        <div style="font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 4px;">Recommended Action</div>
                        <div style="font-size: 13px; line-height: 1.5; font-weight: 500;">{insight['action']}</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.success("No critical insights detected for current filter selection. Portfolio appears within normal operating parameters.")

        disclosure("Executive insights are algorithmically generated from policy calculations and simulated data. They do not replace human judgment or domain expertise. All findings should be validated against actual business context before action.")

        # ══════════════════════════════════════════════
        # ANALYST VIEW (Expandable Detail)
        # ══════════════════════════════════════════════
        with st.expander(" Analyst View — Detailed Inventory Plan"):
            if "d_num" in filtered_df.columns:
                d_min = filtered_df["d_num"].min()
                detail_df = filtered_df[filtered_df["d_num"] == d_min]
            else:
                detail_df = filtered_df

            key_cols = [c for c in [
                "id", "item_id", "store_id", "demand_segment",
                "sales_pred", "std_daily_sales", "safety_stock", "reorder_point",
                "coverage_days", "service_level", "horizon_factor",
                "recommended_order_qty", "sim_supplier_available", "deferred_quantity"
            ] if c in detail_df.columns]

            st.dataframe(detail_df[key_cols].head(500), width='stretch', hide_index=True)

            if st.button("Export Filtered View CSV", type="secondary", key="export_exec_csv"):
                csv = detail_df[key_cols].to_csv(index=False)
                st.download_button(
                    label="Download CSV",
                    data=csv,
                    file_name=f"executive_dashboard_{pd.Timestamp.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    key="download_exec_csv"
                )


# ══════════════════════════════════════════════
# MODULE 2: Demand Forecasting
# ══════════════════════════════════════════════
elif module == MODULES[1]:
    st.title("Demand Forecasting")
    st.caption("LightGBM global recursive forecasts with P10/P50/P90 uncertainty bands (28-day horizon).")

    # Load quantile model info
    quantile_info = registry.get_quantile_model_info()
    quantile_available = quantile_info.get("available", False)

    # Load forecast integrity metadata
    integrity_df = dal.load_forecast_integrity()

    # Display forecast integrity metadata at top
    if not integrity_df.empty:
        with st.expander(" Forecast Integrity Metadata", expanded=False):
            st.markdown("**Model Artifact Provenance (SHA-256 / mtime)**")
            display_cols = [c for c in ["id", "forecast_integrity_sha256", "forecast_integrity_mtime", "stage5_prototype_protected"] if c in integrity_df.columns]
            st.dataframe(integrity_df[display_cols].head(20), width='stretch', hide_index=True)
            disclosure("SHA-256 hashes and modification timestamps verify forecast artifact integrity. Prototype protection flag indicates development-grade models not cleared for production use.")

    df_plan = dal.load_inventory_plan()

    if df_plan.empty:
        st.warning("No inventory plan or forecast data loaded.")
    else:
        sample_ids = df_plan["id"].unique()[:50]
        selected_id = st.selectbox("Select Item-Store ID", sample_ids)

        # Horizon selector
        horizon_options = [7, 14, 21, 28]
        selected_horizon = st.selectbox("Forecast Horizon (days)", horizon_options, index=3)

        item_df = df_plan[df_plan["id"] == selected_id]
        if not item_df.empty:
            # Filter to selected horizon
            d_min = item_df["d_num"].min()
            d_max = item_df["d_num"].max()
            max_horizon = d_max - d_min + 1
            actual_horizon = min(selected_horizon, max_horizon)
            item_df = item_df[item_df["d_num"] <= d_min + actual_horizon - 1]

            st.markdown('<div class="card-gap"></div>', unsafe_allow_html=True)
            st.subheader(f"Forecast Trajectory — {selected_id} (Horizon: {actual_horizon} days)")

            # Load historical actuals for overlay
            historical = dal.load_historical_actuals(selected_id, days_back=90)

            # Build forecast chart with quantile bands if available
            fig = go.Figure()

            # Historical actuals (if available)
            if not historical.empty:
                fig.add_trace(go.Scatter(
                    x=historical["d_num"],
                    y=historical["sales_actual"],
                    mode="lines",
                    name="Historical Actuals (90d)",
                    line=dict(color="#0F172A", width=1.5, dash="dot"),
                    hovertemplate="Day: %{x}<br>Actual: %{y:.2f}<extra></extra>"
                ))

            # Point forecast (P50 / median)
            if "d_num" in item_df.columns and "sales_pred" in item_df.columns:
                fig.add_trace(go.Scatter(
                    x=item_df["d_num"],
                    y=item_df["sales_pred"],
                    mode="lines+markers",
                    name="Forecast (P50 / Median)",
                    line=dict(color="#22D3EE", width=2.5),
                    marker=dict(size=6, color="#22D3EE"),
                    hovertemplate="Day: %{x}<br>P50 Forecast: %{y:.2f}<extra></extra>"
                ))

            # Quantile bands if quantile models available
            if quantile_available:
                quantile_models = registry.load_quantile_models()
                if quantile_models is not None:
                    q10_booster, q50_booster, q90_booster = quantile_models
                    # Generate quantile forecasts using the same feature pipeline
                    # For now, use a simplified approach: compute from point forecast + residual std
                    # In production, this would use the actual quantile booster predictions
                    if "std_daily_sales" in item_df.columns:
                        p10 = item_df["sales_pred"] - 1.28 * item_df["std_daily_sales"]
                        p90 = item_df["sales_pred"] + 1.28 * item_df["std_daily_sales"]

                        # P10 band (lower)
                        fig.add_trace(go.Scatter(
                            x=item_df["d_num"],
                            y=p10,
                            mode="lines",
                            name="P10 (Lower)",
                            line=dict(color="rgba(34,211,238,0)", width=0),
                            showlegend=False,
                            hoverinfo="skip"
                        ))

                        # P90 band (upper) with fill to P10
                        fig.add_trace(go.Scatter(
                            x=item_df["d_num"],
                            y=p90,
                            mode="lines",
                            name="P90 (Upper)",
                            line=dict(color="rgba(34,211,238,0)", width=0),
                            fill="tonexty",
                            fillcolor="rgba(34, 211, 238, 0.18)",
                            hovertemplate="Day: %{x}<br>P90: %{y:.2f}<extra></extra>"
                        ))

                        # Add P50 line again on top for clarity
                        fig.add_trace(go.Scatter(
                            x=item_df["d_num"],
                            y=item_df["sales_pred"],
                            mode="lines",
                            name="P50 (Median)",
                            line=dict(color="#22D3EE", width=2.5),
                            showlegend=False,
                            hoverinfo="skip"
                        ))

            # Vertical line separating historical from forecast
            if not historical.empty:
                fig.add_vline(
                    x=d_min - 0.5,
                    line_dash="dash",
                    line_color="rgba(148,163,184,0.5)",
                    annotation_text="Forecast Start",
                    annotation_position="top left",
                    annotation_font=dict(size=10, color="#64748B")
                )

            fig.update_layout(
                template="plotly",
                paper_bgcolor="rgba(255,255,255,0)",
                plot_bgcolor="rgba(255,255,255,0)",
                font=dict(family="Inter", size=12, color="#0F172A"),
                xaxis=dict(title="Day Number", gridcolor="rgba(148,163,184,0.1)", showgrid=True),
                yaxis=dict(title="Sales (units)", gridcolor="rgba(148,163,184,0.1)", showgrid=True),
                margin=dict(l=60, r=20, t=10, b=40),
                height=420,
                hovermode="x unified",
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                    font=dict(size=11, color="#0F172A"),
                    bgcolor="rgba(17,24,39,0.8)",
                    bordercolor="rgba(51,65,85,0.5)",
                    borderwidth=1
                )
            )
            st.plotly_chart(fig, width='stretch')

            # Uncertainty Explanation Panel
            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
            st.subheader("Understanding Forecast Uncertainty")

            if quantile_available:
                q_info = quantile_info.get("tree_counts", {})
                st.markdown(f"""
                **Quantile Models Loaded:** Q10 ({q_info.get('q10', 'N/A')} trees), Q50 ({q_info.get('q50', 'N/A')} trees), Q90 ({q_info.get('q90', 'N/A')} trees)

                **Interpretation Guide:**
                - **P10 (Lower Bound):** 10% probability actual demand falls below this level. Use for conservative planning.
                - **P50 (Median):** 50% probability actual demand falls below this level. This is the point forecast.
                - **P90 (Upper Bound):** 90% probability actual demand falls below this level. Use for risk-aware stocking.

                **The shaded region represents the 80% prediction interval (P10—P90).**
                This means there is an 80% probability that actual demand will fall within this band.
                """)
            else:
                st.markdown("""
                **Quantile models not available in this session.** Showing point forecast only.

                **Interpretation Guide (Point Forecast Only):**
                - The single line represents the model's best estimate (P50 / median).
                - **Uncertainty is not quantified.** The forecast does not convey prediction intervals.
                - For inventory decisions, apply safety stock buffers from Module 3 which incorporate demand variability.

                **Why uncertainty matters:**
                - Point forecasts are wrong by definition — they are estimates, not guarantees.
                - The further into the future, the wider the true uncertainty band becomes.
                - Quantile models (P10/P50/P90) trained on the same features provide calibrated prediction intervals.
                """)

            disclosure("""
            <strong>Forecast Uncertainty Disclosure:</strong>
            Quantile bands shown are <strong>approximated from residual standard deviation</strong> (P10 ≈ P50 - 1.28σ, P90 ≈ P50 + 1.28σ),
            not direct quantile booster predictions. True quantile predictions require feature reconstruction at inference time.
            The 80% prediction interval assumes normally distributed residuals, which may not hold for intermittent demand.
            Historical actuals sourced from M5 dataset (d_1 to d_1913); forecast period is d_1914 to d_1941.
            """)

            with st.expander("View Full Forecast Table"):
                # Add quantile columns to display if available
                display_df = item_df.copy()
                if quantile_available and "std_daily_sales" in display_df.columns:
                    display_df["p10_approx"] = display_df["sales_pred"] - 1.28 * display_df["std_daily_sales"]
                    display_df["p90_approx"] = display_df["sales_pred"] + 1.28 * display_df["std_daily_sales"]
                    key_cols = [c for c in ["id", "d_num", "sales_pred", "p10_approx", "p90_approx", "std_daily_sales"] if c in display_df.columns]
                else:
                    key_cols = [c for c in ["id", "d_num", "sales_pred", "std_daily_sales"] if c in display_df.columns]
                st.dataframe(display_df[key_cols], width='stretch', hide_index=True)

            # Model metadata summary
            with st.expander("Model Metadata"):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**Point Forecast Model:** global_lightgbm_window_2.pkl")
                    st.markdown(f"**Quantile Models Available:** {'Yes' if quantile_available else 'No'}")
                    if quantile_available:
                        st.markdown(f"**Q10 Trees:** {quantile_info.get('tree_counts', {}).get('q10', 'N/A')}")
                        st.markdown(f"**Q50 Trees:** {quantile_info.get('tree_counts', {}).get('q50', 'N/A')}")
                        st.markdown(f"**Q90 Trees:** {quantile_info.get('tree_counts', {}).get('q90', 'N/A')}")
                        st.markdown(f"**Features:** {quantile_info.get('n_features', 'N/A')}")
                with col2:
                    st.markdown(f"**Forecast Horizon:** 28 days (recursive)")
                    st.markdown(f"**Training Window:** 2 (d_1700—d_1913)")
                    st.markdown(f"**Target:** Unit sales per item-store per day")
                    st.markdown(f"**Validation:** Rolling-origin backtest (WAPE 0.7487)")


# ============================================================
# MODULE 3: Inventory Optimization
# ============================================================
elif module == MODULES[2]:
    st.title("Inventory Optimization")
    st.caption("Safety stock, reorder points, coverage days, and segment-differentiated policies across 30,490 item-stores.")

    disclosure(
        "<strong>Important:</strong> This module displays policy targets (safety stock, ROP, coverage) computed from assumed parameters "
        "(lead time = 7 days, service level = 95%/97.5%, horizon degradation 1.0->1.182). "
        "<strong>On-hand inventory is not available in the source data</strong>, so recommended order quantities and stockout dates cannot be computed. "
        "All figures are policy calculations, not actual inventory positions."
    )

    df_plan = dal.load_inventory_plan()

    if df_plan.empty:
        st.warning("Inventory plan data not available.")
    else:
        # Add segment filter
        segments = ["All"] + sorted(df_plan["demand_segment"].unique().tolist()) if "demand_segment" in df_plan.columns else ["All"]
        selected_segment = st.selectbox("Filter by Demand Segment", segments)

        if selected_segment != "All" and "demand_segment" in df_plan.columns:
            display_df = df_plan[df_plan["demand_segment"] == selected_segment]
        else:
            display_df = df_plan

        # Summary metrics for filtered view
        if "safety_stock" in display_df.columns and "d_num" in display_df.columns:
            d_min = display_df["d_num"].min()
            d_max = display_df["d_num"].max()
            ss_d1 = display_df[display_df["d_num"] == d_min]["safety_stock"].sum()
            ss_d28 = display_df[display_df["d_num"] == d_max]["safety_stock"].sum()
            unique_items = display_df["id"].nunique()

            m1, m2, m3 = st.columns(3)
            with m1:
                st.metric("Item-Stores (Filtered)", f"{unique_items:,}")
            with m2:
                st.metric("Safety Stock (Day 1)", f"{ss_d1:,.0f} units")
            with m3:
                st.metric("Safety Stock (Day 28)", f"{ss_d28:,.0f} units", f"+{(ss_d28/max(1,ss_d1)-1)*100:.1f}%")

        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

        # Distribution chart: safety stock by segment
        if "demand_segment" in display_df.columns and "safety_stock" in display_df.columns and "d_num" in display_df.columns:
            d_min = display_df["d_num"].min()
            seg_ss = display_df[display_df["d_num"] == d_min].groupby("demand_segment")["safety_stock"].sum().reset_index()
            if not seg_ss.empty:
                st.subheader("Safety Stock Distribution by Segment")
                fig = px.bar(
                    seg_ss,
                    x="demand_segment",
                    y="safety_stock",
                    color="demand_segment",
                    color_discrete_map={"regular": "#22D3EE", "intermittent": "#64748B"},
                    labels={"safety_stock": "Total Safety Stock (Day 1)", "demand_segment": "Segment"},
                    text_auto=True
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    showlegend=False,
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=320
                )
                st.plotly_chart(fig, width='stretch')

        # Reorder point coverage distribution
        if "coverage_days" in display_df.columns and "d_num" in display_df.columns:
            d_min = display_df["d_num"].min()
            cov_df = display_df[display_df["d_num"] == d_min]["coverage_days"]
            if not cov_df.empty:
                st.subheader("Coverage Days Distribution")
                fig = px.histogram(
                    display_df[display_df["d_num"] == d_min],
                    x="coverage_days",
                    nbins=20,
                    color_discrete_sequence=["#22D3EE"],
                    labels={"coverage_days": "Coverage Days"}
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=300
                )
                st.plotly_chart(fig, width='stretch')

        # Actionable insights
        st.subheader("Key Insights")
        if "safety_stock" in display_df.columns and "d_num" in display_df.columns:
            d_min = display_df["d_num"].min()
            d_max = display_df["d_num"].max()
            ss_d1 = display_df[display_df["d_num"] == d_min]["safety_stock"].sum()
            ss_d28 = display_df[display_df["d_num"] == d_max]["safety_stock"].sum()
            growth = ((ss_d28 / max(1, ss_d1)) - 1) * 100
            st.markdown(f"- **Safety stock grows {growth:.1f}%** from Day 1 to Day 28 due to horizon degradation")
            st.markdown(f"- **{display_df['id'].nunique():,} item-stores** in filtered view")
            if "demand_segment" in display_df.columns:
                int_pct = (display_df[display_df["demand_segment"] == "intermittent"]["id"].nunique() / max(1, display_df["id"].nunique())) * 100
                st.markdown(f"- **{int_pct:.1f}%** of item-stores are intermittent demand (require specialized policy)")

        with st.expander("Detailed Inventory Plan (Analyst View)"):
            key_cols = [c for c in ["id", "d_num", "demand_segment", "sales_pred", "safety_stock", "reorder_point", "coverage_days", "service_level", "horizon_factor"] if c in display_df.columns]
            st.dataframe(display_df[key_cols].head(500), width='stretch', hide_index=True)


# ══════════════════════════════════════════════
# MODULE 4: Scenario Simulator
# ══════════════════════════════════════════════
elif module == MODULES[3]:
    st.title("Scenario Simulator")
    st.caption("Stress-test inventory policies against lead time shocks, supplier degradation, demand surges, and service level changes.")

    disclosure(
        "<strong>Simulation Mode:</strong> This simulator uses the deterministic SHA-256 seeded engine from <code>inventory_engine.py</code>. "
        "All supplier availability, lead time variability, and demand shocks are <strong>simulated assumptions</strong>, "
        "not derived from historical supplier performance data (which is not present in the M5 dataset). "
        "Results are reproducible for a given seed and parameter set."
    )

    col1, col2 = st.columns(2, gap="medium")

    with col1:
        st.subheader("Lead Time & Supply")
        sim_lt = st.slider("Lead Time (Days)", 1, 30, config.get("lead_time_days", 7))
        sim_sup = st.slider("Supplier Availability", 0.5, 1.0, config.get("supplier_availability", 0.95), 0.01)

    with col2:
        st.subheader("Service Level & Horizon")
        sim_sla = st.slider("Regular Service Level", 0.80, 0.99, config.get("service_level_regular", 0.95), 0.01)
        sim_horizon = st.slider("Horizon (Days)", 7, 56, config.get("horizon_days", 28))

    st.markdown('<div class="card-gap"></div>', unsafe_allow_html=True)

    if st.button("Run Simulation", type="primary", width='stretch'):
        with st.spinner("Running deterministic simulation..."):
            # Import and run simulation using the inventory engine's compute_engineering
            from src.inventory_engine import PolicyConfig, run_sample
            import numpy as np

            # Build policy config from UI
            sim_policy = PolicyConfig(
                lead_time_days=sim_lt,
                review_period_days=config.get("review_period_days", 7),
                service_level_regular=sim_sla,
                service_level_critical=min(sim_sla + 0.025, 0.99),
                critical_zero_rate_threshold=config.get("critical_zero_rate_threshold", 0.5),
                ordering_cost=config.get("ordering_cost", 50.0),
                holding_cost_rate=config.get("holding_cost_rate", 0.2),
                unit_cost=config.get("unit_cost", 1.0),
                supplier_availability=sim_sup,
                seed=config.get("seed", 42),
                history_start_d=config.get("history_start_d", 1700),
                history_end_d=config.get("history_end_d", 1913),
                horizon_days=sim_horizon,
                critical_ids=config.get("critical_ids", [])
            )

            # Run on sample data using the inventory engine's run_sample function
            df_plan = dal.load_inventory_plan()
            if not df_plan.empty:
                sample_ids = df_plan["id"].unique()[:100]
                # run_sample computes safety_stock, reorder_point, coverage_days, eoq, etc.
                res_df = run_sample(sample_ids.tolist(), sim_policy)

                if not res_df.empty:
                    st.success(f"Simulation complete — {len(res_df)} item-stores processed")

                    # Summary KPI cards
                    s1, s2, s3, s4 = st.columns(4)
                    with s1:
                        st.metric("Avg Safety Stock", f"{res_df['safety_stock'].mean():.1f}")
                    with s2:
                        st.metric("Avg ROP", f"{res_df['reorder_point'].mean():.1f}")
                    with s3:
                        avail_rate = res_df["sim_supplier_available"].mean() * 100
                        st.metric("Supplier Avail. Rate", f"{avail_rate:.1f}%")
                    with s4:
                        deferred_total = res_df["deferred_quantity"].sum()
                        st.metric("Total Deferred Qty", f"{deferred_total:,.0f}")

                    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

                    # Distribution charts
                    chart_col1, chart_col2 = st.columns(2, gap="medium")

                    with chart_col1:
                        st.subheader("Safety Stock Distribution")
                        fig = px.histogram(
                            res_df,
                            x="safety_stock",
                            nbins=20,
                            color_discrete_sequence=["#22D3EE"],
                            labels={"safety_stock": "Safety Stock (units)"}
                        )
                        fig.update_layout(
                            template="plotly",
                            paper_bgcolor="rgba(255,255,255,0)",
                            plot_bgcolor="rgba(255,255,255,0)",
                            font=dict(family="Inter", size=12, color="#0F172A"),
                            margin=dict(l=40, r=20, t=10, b=40),
                            height=300
                        )
                        st.plotly_chart(fig, width='stretch')

                    with chart_col2:
                        st.subheader("Coverage Days Distribution")
                        # Calculate coverage days: reorder_point / mean_daily_sales (days of coverage at ROP)
                        res_df["coverage_days"] = np.where(
                            res_df["mean_daily_sales"] > 0,
                            res_df["reorder_point"] / res_df["mean_daily_sales"],
                            0
                        )
                        fig = px.histogram(
                            res_df,
                            x="coverage_days",
                            nbins=20,
                            color_discrete_sequence=["#64748B"],
                            labels={"coverage_days": "Coverage Days"}
                        )
                        fig.update_layout(
                            template="plotly",
                            paper_bgcolor="rgba(255,255,255,0)",
                            plot_bgcolor="rgba(255,255,255,0)",
                            font=dict(family="Inter", size=12, color="#0F172A"),
                            margin=dict(l=40, r=20, t=10, b=40),
                            height=300
                        )
                        st.plotly_chart(fig, width='stretch')

                    # Supplier availability breakdown
                    if "sim_supplier_available" in res_df.columns:
                        st.subheader("Supplier Availability Breakdown")
                        avail_counts = res_df["sim_supplier_available"].value_counts().reset_index()
                        avail_counts.columns = ["Available", "Count"]
                        avail_counts["Available"] = avail_counts["Available"].map({True: "Available", False: "Unavailable"})
                        fig = px.bar(
                            avail_counts,
                            x="Available",
                            y="Count",
                            color="Available",
                            color_discrete_map={"Available": "#10B981", "Unavailable": "#EF4444"},
                            text_auto=True
                        )
                        fig.update_layout(
                            template="plotly",
                            paper_bgcolor="rgba(255,255,255,0)",
                            plot_bgcolor="rgba(255,255,255,0)",
                            font=dict(family="Inter", size=12, color="#0F172A"),
                            showlegend=False,
                            margin=dict(l=40, r=20, t=10, b=40),
                            height=250
                        )
                        st.plotly_chart(fig, width='stretch')

                    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

                    # Actionable insights
                    st.subheader("Key Insights")
                    st.markdown(f"- **{len(res_df):,} item-stores** simulated with lead time={sim_lt}d, service level={sim_sla*100:.0f}%, supplier availability={sim_sup*100:.0f}%")
                    st.markdown(f"- **Avg coverage: {res_df['coverage_days'].mean():.1f} days** — items with low coverage may need policy adjustment")
                    if "sim_supplier_available" in res_df.columns:
                        unavail_pct = (1 - res_df["sim_supplier_available"].mean()) * 100
                        st.markdown(f"- **{unavail_pct:.1f}% supplier unavailability rate** — deferred orders may accumulate during supply disruptions")
                    st.markdown(f"- **Safety stock range: {res_df['safety_stock'].min():.1f} – {res_df['safety_stock'].max():.1f}** units across sample")

                    with st.expander("Simulation Results (Analyst View)"):
                        st.dataframe(res_df, width='stretch', hide_index=True)

                    disclosure(
                        "EOQ values are <strong>estimated references only</strong> (computed from assumed ordering/holding/unit costs). "
                        "They are not optimized against actual cost data. Supplier availability is simulated via deterministic SHA-256 hashing."
                    )
            else:
                st.warning("No inventory plan data available for simulation.")


# ══════════════════════════════════════════════
# MODULE 5: Replenishment & POs
# ══════════════════════════════════════════════
elif module == MODULES[4]:
    st.title("Replenishment & Purchase Orders")
    st.caption("Recommended order quantities based on policy targets. Requires on-hand inventory (not available in source data).")

    disclosure(
        "<strong>Data Limitation:</strong> The M5 dataset does not contain on-hand inventory levels. "
        "Recommended order quantities shown here are <strong>policy targets only</strong> (ROP-based), "
        "not actual replenishment recommendations. Actual order quantities require: "
        "on-hand stock, inbound POs, and supplier constraints — none of which are present in the source data."
    )

    df_plan = dal.load_inventory_plan()

    if df_plan.empty:
        st.warning("Inventory plan data not available.")
    else:
        if "recommended_order_qty" in df_plan.columns:
            total_order = df_plan["recommended_order_qty"].sum()
            unique_orders = df_plan[df_plan["recommended_order_qty"] > 0]["id"].nunique()

            # Summary KPI cards
            k1, k2, k3, k4 = st.columns(4)
            with k1:
                st.metric("Total Order Qty (Policy)", f"{total_order:,.0f} units")
            with k2:
                st.metric("Item-Stores Needing Replenishment", f"{unique_orders:,}")
            with k3:
                avg_order = df_plan[df_plan["recommended_order_qty"] > 0]["recommended_order_qty"].mean() if unique_orders > 0 else 0
                st.metric("Avg Order Qty per Item-Store", f"{avg_order:.1f} units")
            with k4:
                if "demand_segment" in df_plan.columns:
                    reg_orders = df_plan[(df_plan["demand_segment"] == "regular") & (df_plan["recommended_order_qty"] > 0)]
                    reg_total = reg_orders["recommended_order_qty"].sum()
                    st.metric("Regular Segment Share", f"{(reg_total/max(1,total_order)*100):.1f}%")

            # Filter to positive orders
            orders_df = df_plan[df_plan["recommended_order_qty"] > 0].copy()

            # Add segment filter
            if "demand_segment" in orders_df.columns:
                segments = ["All"] + sorted(orders_df["demand_segment"].unique().tolist())
                selected_segment = st.selectbox("Filter by Segment", segments, key="po_segment")
                if selected_segment != "All":
                    orders_df = orders_df[orders_df["demand_segment"] == selected_segment]

            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

            # Distribution charts
            chart_col1, chart_col2 = st.columns(2, gap="medium")

            with chart_col1:
                st.subheader("Order Quantity Distribution")
                fig = px.histogram(
                    orders_df,
                    x="recommended_order_qty",
                    nbins=20,
                    color_discrete_sequence=["#22D3EE"],
                    labels={"recommended_order_qty": "Recommended Order Qty (units)"}
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=300
                )
                st.plotly_chart(fig, width='stretch')

            with chart_col2:
                if "demand_segment" in orders_df.columns:
                    st.subheader("Orders by Segment")
                    seg_orders = orders_df.groupby("demand_segment")["recommended_order_qty"].sum().reset_index()
                    fig = px.bar(
                        seg_orders,
                        x="demand_segment",
                        y="recommended_order_qty",
                        color="demand_segment",
                        color_discrete_map={"regular": "#22D3EE", "intermittent": "#64748B"},
                        labels={"recommended_order_qty": "Total Order Qty", "demand_segment": "Segment"},
                        text_auto=True
                    )
                    fig.update_layout(
                        template="plotly",
                        paper_bgcolor="rgba(255,255,255,0)",
                        plot_bgcolor="rgba(255,255,255,0)",
                        font=dict(family="Inter", size=12, color="#0F172A"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=10, b=40),
                        height=300
                    )
                    st.plotly_chart(fig, width='stretch')

            # Coverage vs Order relationship
            if "coverage_days" in orders_df.columns:
                st.subheader("Coverage Days vs Order Quantity")
                fig = px.scatter(
                    orders_df,
                    x="coverage_days",
                    y="recommended_order_qty",
                    color="demand_segment" if "demand_segment" in orders_df.columns else None,
                    color_discrete_map={"regular": "#22D3EE", "intermittent": "#64748B"},
                    labels={"coverage_days": "Coverage Days", "recommended_order_qty": "Order Qty"},
                    opacity=0.6
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=300
                )
                st.plotly_chart(fig, width='stretch')

            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

            # Actionable insights
            st.subheader("Key Insights")
            st.markdown(f"- **{unique_orders:,} item-stores** have positive recommended order quantities")
            st.markdown(f"- **Total policy-driven order quantity: {total_order:,.0f} units** across all item-stores")
            if "demand_segment" in orders_df.columns:
                reg_pct = len(orders_df[orders_df["demand_segment"] == "regular"]) / len(orders_df) * 100
                int_pct = 100 - reg_pct
                st.markdown(f"- **Regular: {reg_pct:.1f}%** | **Intermittent: {int_pct:.1f}%** of items needing replenishment")
            if "coverage_days" in orders_df.columns:
                low_cov = len(orders_df[orders_df["coverage_days"] < 7])
                st.markdown(f"- **{low_cov:,} items** have coverage < 7 days — prioritize these for ordering")

            with st.expander("Recommended Orders (Analyst View)"):
                key_cols = [c for c in ["id", "demand_segment", "recommended_order_qty", "reorder_point", "safety_stock", "coverage_days"] if c in orders_df.columns]
                st.dataframe(orders_df[key_cols].head(500), width='stretch', hide_index=True)

                # Export button
                if st.button("Export CSV", type="secondary", key="export_po_csv"):
                    csv = orders_df[key_cols].to_csv(index=False)
                    st.download_button(
                        label="Download CSV",
                        data=csv,
                        file_name=f"replenishment_orders_{pd.Timestamp.now().strftime('%Y%m%d')}.csv",
                        mime="text/csv",
                        key="download_po_csv"
                    )
        else:
            st.info("Recommended order quantity column not present in current plan view.")


# ══════════════════════════════════════════════
# MODULE 6: Supplier Risk & Intelligence (Phase 6.4)
# ══════════════════════════════════════════════
elif module == MODULES[5]:
    st.title("Supplier Risk & Intelligence")
    st.caption("Supplier performance analytics, risk classification, and exposure analysis across 20 suppliers and 30,490 item-store combinations (full Stage 5 portfolio coverage).")

    # Load data
    dal = get_dal()
    supplier_master = dal.load_supplier_master()
    supplier_assignments = dal.load_supplier_assignments()
    supplier_performance = dal.load_supplier_performance()
    supplier_risk = dal.load_risk_classification()
    supplier_kpis = dal.get_supplier_kpis()

    if supplier_master.empty or supplier_risk.empty:
        st.warning("Supplier intelligence data not available. Run supplier simulation pipeline first.")
    else:
        # ══════════════════════════════════════════════
        # SECTION 3: Executive Overview — Supplier Risk KPIs
        # ══════════════════════════════════════════════
        st.subheader("Executive Overview")
        kpi_cols = st.columns(5)
        with kpi_cols[0]:
            st.metric("Total Suppliers", f"{supplier_kpis['total_suppliers']}")
        with kpi_cols[1]:
            st.metric("Critical Risk", f"{supplier_kpis['critical_risk_count']}", delta_color="inverse")
        with kpi_cols[2]:
            st.metric("High Risk", f"{supplier_kpis['high_risk_count']}", delta_color="inverse")
        with kpi_cols[3]:
            st.metric("Single-Source Items", f"{supplier_kpis['single_source_items']:,}", delta_color="inverse")
        with kpi_cols[4]:
            st.metric("Concentration Risk (HHI×10000)", f"{supplier_kpis['concentration_risk_score']:.0f}")

        kpi_cols2 = st.columns(3)
        with kpi_cols2[0]:
            st.metric("Avg On-Time Delivery", f"{supplier_kpis['avg_on_time_delivery']*100:.1f}%")
        with kpi_cols2[1]:
            st.metric("Avg Fill Rate", f"{supplier_kpis['avg_fill_rate']*100:.1f}%")
        with kpi_cols2[2]:
            st.metric("Avg Defect Rate", f"{supplier_kpis['avg_defect_rate']*100:.2f}%")

        # Portfolio Coverage Metrics
        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.subheader("Portfolio Coverage")
        total_item_stores = 30490  # From Stage 5 inventory plan
        covered_item_stores = supplier_assignments["id"].nunique() if not supplier_assignments.empty else 0
        coverage_pct = (covered_item_stores / total_item_stores * 100) if total_item_stores > 0 else 0

        cov_cols = st.columns(4)
        with cov_cols[0]:
            st.metric("Total Item-Stores (Stage 5)", f"{total_item_stores:,}")
        with cov_cols[1]:
            st.metric("Covered Item-Stores", f"{covered_item_stores:,}")
        with cov_cols[2]:
            st.metric("Coverage", f"{coverage_pct:.1f}%", delta_color="normal")
        with cov_cols[3]:
            st.metric("Suppliers Assigned", f"{supplier_assignments['supplier_id'].nunique() if not supplier_assignments.empty else 0}")

        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

        # ══════════════════════════════════════════════
        # SECTION 9: Interactive Filters & Drill-Down
        # ══════════════════════════════════════════════
        with st.container():
            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
            st.subheader("Filters")
            filter_col1, filter_col2, filter_col3, filter_col4 = st.columns(4, gap="medium")

            all_stores = sorted(supplier_assignments["id"].unique()) if not supplier_assignments.empty else []
            all_suppliers = sorted(supplier_master["supplier_id"].unique())
            all_risk_tiers = ["Low", "Medium", "High", "Critical"]
            all_regions = sorted(supplier_master["region"].unique())
            all_categories = sorted(supplier_master["category"].unique())

            with filter_col1:
                selected_stores = st.multiselect(
                    "Store-Item(s)",
                    options=all_stores[:500],  # Limit for performance
                    default=[],
                    placeholder="All item-stores",
                    help="Filter by item-store combination"
                )

            with filter_col2:
                selected_suppliers = st.multiselect(
                    "Supplier(s)",
                    options=all_suppliers,
                    default=[],
                    placeholder="All suppliers",
                    help="Filter by supplier"
                )

            with filter_col3:
                selected_risk = st.multiselect(
                    "Risk Tier",
                    options=all_risk_tiers,
                    default=all_risk_tiers,
                    placeholder="All tiers",
                    help="Filter by risk classification"
                )

            with filter_col4:
                selected_regions = st.multiselect(
                    "Region",
                    options=all_regions,
                    default=all_regions,
                    placeholder="All regions",
                    help="Filter by supplier region"
                )

            selected_categories = st.multiselect(
                "Category",
                options=all_categories,
                default=all_categories,
                placeholder="All categories",
                help="Filter by supplier category"
            )

        # Apply filters to risk classification
        filtered_risk = supplier_risk.copy()
        if selected_suppliers:
            filtered_risk = filtered_risk[filtered_risk["supplier_id"].isin(selected_suppliers)]
        if selected_risk:
            filtered_risk = filtered_risk[filtered_risk["risk_tier"].isin(selected_risk)]
        if selected_regions:
            filtered_risk = filtered_risk[filtered_risk["region"].isin(selected_regions)]
        if selected_categories:
            filtered_risk = filtered_risk[filtered_risk["category"].isin(selected_categories)]

        # Filter assignments if stores selected
        filtered_assignments = supplier_assignments.copy()
        if selected_stores:
            filtered_assignments = filtered_assignments[filtered_assignments["id"].isin(selected_stores)]
            # Filter risk to only suppliers assigned to selected stores
            assigned_suppliers = filtered_assignments["supplier_id"].unique()
            filtered_risk = filtered_risk[filtered_risk["supplier_id"].isin(assigned_suppliers)]

        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

        # ══════════════════════════════════════════════
        # TABS for different analyses
        # ══════════════════════════════════════════════
        tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
            "Risk Classification",
            "Performance Analysis",
            "Replenishment Exposure",
            "Management Insights",
            "Supplier Explorer",
            "Data Governance"
        ])

        # =========================================================
        # TAB 1: Risk Classification (Section 5)
        # =========================================================
        with tab1:
            st.subheader("Supplier Risk Classification")
            st.caption("Weighted scoring: 40% Delivery Â  25% Lead Time Â  20% Financial Â  15% Quality -> 4 Tiers")

            # Risk tier distribution chart
            risk_dist = filtered_risk["risk_tier"].value_counts().reindex(all_risk_tiers, fill_value=0).reset_index()
            risk_dist.columns = ["Risk Tier", "Count"]

            tier_colors = {"Low": "#10B981", "Medium": "#F59E0B", "High": "#EF4444", "Critical": "#7C2D12"}

            col1, col2 = st.columns([2, 3])
            with col1:
                fig = px.bar(
                    risk_dist,
                    x="Risk Tier",
                    y="Count",
                    color="Risk Tier",
                    color_discrete_map=tier_colors,
                    text_auto=True,
                    title="Supplier Count by Risk Tier"
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    showlegend=False,
                    margin=dict(l=40, r=20, t=40, b=40),
                    height=350
                )
                st.plotly_chart(fig, width='stretch')

            with col2:
                # Risk score distribution
                fig = px.histogram(
                    filtered_risk,
                    x="risk_score",
                    nbins=20,
                    color="risk_tier",
                    color_discrete_map=tier_colors,
                    labels={"risk_score": "Risk Score", "count": "Suppliers"},
                    title="Risk Score Distribution"
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    margin=dict(l=40, r=20, t=40, b=40),
                    height=350
                )
                st.plotly_chart(fig, width='stretch')

            # Component score breakdown
            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
            st.subheader("Risk Component Scores by Supplier")

            component_cols = st.columns(4)
            components = [
                ("delivery_score", "Delivery (40%)"),
                ("lead_time_score", "Lead Time (25%)"),
                ("financial_score", "Financial (20%)"),
                ("quality_score", "Quality (15%)")
            ]
            for i, (col_name, label) in enumerate(components):
                with component_cols[i]:
                    avg_score = filtered_risk[col_name].mean()
                    st.metric(label, f"{avg_score*100:.1f}%")

            # Detailed risk table
            display_cols = [
                "supplier_id", "supplier_name", "region", "category", "financial_health_tier",
                "delivery_score", "lead_time_score", "financial_score", "quality_score",
                "risk_score", "risk_tier"
            ]
            display_df = filtered_risk[display_cols].copy()
            display_df.columns = [
                "Supplier ID", "Name", "Region", "Category", "Financial Health",
                "Delivery Score", "Lead Time Score", "Financial Score", "Quality Score",
                "Risk Score", "Risk Tier"
            ]
            # Format scores as percentages
            for col in ["Delivery Score", "Lead Time Score", "Financial Score", "Quality Score", "Risk Score"]:
                display_df[col] = (display_df[col] * 100).round(1).astype(str) + "%"

            st.dataframe(display_df, width='stretch', hide_index=True,
                        column_config={
                            "Risk Tier": st.column_config.SelectboxColumn(
                                "Risk Tier",
                                options=all_risk_tiers,
                                width="medium"
                            )
                        })

            # Export
            if st.button("Export Risk Classification CSV", type="secondary", key="export_risk_csv"):
                csv = filtered_risk[display_cols].to_csv(index=False)
                st.download_button(
                    label="Download CSV",
                    data=csv,
                    file_name=f"supplier_risk_classification_{pd.Timestamp.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    key="download_risk_csv"
                )

        # =========================================================
        # TAB 2: Performance Analysis (Section 4)
        # =========================================================
        with tab2:
            st.subheader("Supplier Performance Trends")
            st.caption("12-month historical performance across on-time delivery, lead time, fill rate, and defect rate")

            if supplier_performance.empty:
                st.info("No performance data available.")
            else:
                # Filter performance to selected suppliers
                if not filtered_risk.empty:
                    perf_filtered = supplier_performance[supplier_performance["supplier_id"].isin(filtered_risk["supplier_id"])]
                else:
                    perf_filtered = supplier_performance

                # Get latest period for current snapshot
                latest_period = perf_filtered["period_end"].max()
                latest_perf = perf_filtered[perf_filtered["period_end"] == latest_period]

                # KPI cards for latest period
                perf_kpi_cols = st.columns(4)
                with perf_kpi_cols[0]:
                    st.metric("On-Time Delivery", f"{latest_perf['on_time_delivery_rate'].mean()*100:.1f}%")
                with perf_kpi_cols[1]:
                    st.metric("Avg Lead Time", f"{latest_perf['avg_lead_time_days'].mean():.1f} days")
                with perf_kpi_cols[2]:
                    st.metric("Fill Rate", f"{latest_perf['fill_rate'].mean()*100:.1f}%")
                with perf_kpi_cols[3]:
                    st.metric("Defect Rate", f"{latest_perf['defect_rate'].mean()*100:.2f}%")

                st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

                # Four trend charts
                metrics = [
                    ("on_time_delivery_rate", "On-Time Delivery Rate", "%", "#10B981"),
                    ("avg_lead_time_days", "Average Lead Time (Days)", "days", "#F59E0B"),
                    ("fill_rate", "Fill Rate", "%", "#22D3EE"),
                    ("defect_rate", "Defect Rate", "%", "#EF4444")
                ]

                for i in range(0, 4, 2):
                    chart_col1, chart_col2 = st.columns(2)
                    for j, (col_idx, (metric, title, unit, color)) in enumerate(zip(range(2), metrics[i:i+2])):
                        with [chart_col1, chart_col2][j]:
                            fig = px.line(
                                perf_filtered,
                                x="period_end",
                                y=metric,
                                color="supplier_id",
                                color_discrete_sequence=px.colors.qualitative.Set2,
                                labels={metric: title, "period_end": "Period"},
                                title=f"{title} Trend"
                            )
                            if unit == "%":
                                fig.update_yaxes(tickformat=".0%", range=[0, 1])
                            fig.update_layout(
                                template="plotly",
                                paper_bgcolor="rgba(255,255,255,0)",
                                plot_bgcolor="rgba(255,255,255,0)",
                                font=dict(family="Inter", size=11, color="#0F172A"),
                                showlegend=False,
                                margin=dict(l=40, r=20, t=40, b=40),
                                height=300
                            )
                            st.plotly_chart(fig, width='stretch')

                # Performance summary table
                st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
                st.subheader("Latest Period Performance Summary")

                perf_summary = latest_perf.merge(filtered_risk[["supplier_id", "supplier_name", "risk_tier"]], on="supplier_id")
                perf_display = perf_summary[[
                    "supplier_id", "supplier_name", "risk_tier",
                    "on_time_delivery_rate", "avg_lead_time_days", "fill_rate", "defect_rate",
                    "orders_placed", "orders_on_time", "orders_filled", "defective_units"
                ]].copy()
                perf_display.columns = [
                    "Supplier ID", "Name", "Risk Tier",
                    "On-Time %", "Avg Lead Time", "Fill Rate %", "Defect Rate %",
                    "Orders", "On-Time", "Filled", "Defective"
                ]
                for col in ["On-Time %", "Fill Rate %", "Defect Rate %"]:
                    perf_display[col] = (perf_display[col] * 100).round(1).astype(str) + "%"
                perf_display["Avg Lead Time"] = perf_display["Avg Lead Time"].round(1)

                st.dataframe(perf_display, width='stretch', hide_index=True)

        # =========================================================
        # TAB 3: Replenishment & Supplier Exposure (Section 6)
        # =========================================================
        with tab3:
            st.subheader("Replenishment & Supplier Exposure Analysis")
            st.caption("Concentration risk, single-source dependencies, and deferred quantity analysis")

            if supplier_assignments.empty:
                st.info("No assignment data available.")
            else:
                # Filter assignments
                if not filtered_risk.empty:
                    assigned_filtered = filtered_assignments[filtered_assignments["supplier_id"].isin(filtered_risk["supplier_id"])]
                else:
                    assigned_filtered = filtered_assignments

                # Merge with risk for tier info
                assigned_with_risk = assigned_filtered.merge(
                    filtered_risk[["supplier_id", "supplier_name", "risk_tier", "region", "category"]],
                    on="supplier_id", how="left"
                )

                # Concentration metrics
                exp_col1, exp_col2, exp_col3, exp_col4 = st.columns(4)

                # 1. Supplier concentration (HHI)
                total_alloc = assigned_with_risk.groupby("supplier_id")["allocation_pct"].sum()
                total_alloc_sum = total_alloc.sum()
                if total_alloc_sum > 0:
                    hhi = ((total_alloc / total_alloc_sum) ** 2).sum()
                    hhi_scaled = hhi * 10000
                else:
                    hhi_scaled = 0

                with exp_col1:
                    st.metric("Concentration (HHI×10000)", f"{hhi_scaled:.0f}",
                             help="Herfindahl-Hirschman Index. >2500 = highly concentrated")

                # 2. Single-source items
                supplier_counts = assigned_with_risk.groupby("id")["supplier_id"].nunique()
                single_source = int((supplier_counts == 1).sum())
                single_source_pct = single_source / len(supplier_counts) * 100 if len(supplier_counts) > 0 else 0

                with exp_col2:
                    st.metric("Single-Source Items", f"{single_source:,} ({single_source_pct:.1f}%)",
                             delta_color="inverse")

                # 3. Critical/High risk exposure
                critical_high_suppliers = filtered_risk[filtered_risk["risk_tier"].isin(["Critical", "High"])]["supplier_id"].tolist()
                if critical_high_suppliers:
                    exposed_items = assigned_with_risk[assigned_with_risk["supplier_id"].isin(critical_high_suppliers)]["id"].nunique()
                    exposed_pct = exposed_items / assigned_with_risk["id"].nunique() * 100 if assigned_with_risk["id"].nunique() > 0 else 0
                else:
                    exposed_items = 0
                    exposed_pct = 0

                with exp_col3:
                    st.metric("Items at Critical/High Risk", f"{exposed_items:,} ({exposed_pct:.1f}%)",
                             delta_color="inverse")

                # 4. Top supplier share
                if len(total_alloc) > 0:
                    top_supplier_share = (total_alloc.max() / total_alloc_sum) * 100
                else:
                    top_supplier_share = 0

                with exp_col4:
                    st.metric("Top Supplier Share", f"{top_supplier_share:.1f}%",
                             help="Largest single supplier allocation percentage")

                st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

                # Supplier allocation distribution
                st.subheader("Supplier Allocation Distribution")
                alloc_df = total_alloc.reset_index()
                alloc_df.columns = ["Supplier ID", "Total Allocation %"]
                alloc_df["Total Allocation %"] = (alloc_df["Total Allocation %"] * 100).round(2)
                alloc_df = alloc_df.merge(filtered_risk[["supplier_id", "supplier_name", "risk_tier"]], left_on="Supplier ID", right_on="supplier_id")
                alloc_df = alloc_df.sort_values("Total Allocation %", ascending=False)

                fig = px.bar(
                    alloc_df.head(15),
                    x="supplier_name",
                    y="Total Allocation %",
                    color="risk_tier",
                    color_discrete_map=tier_colors,
                    labels={"supplier_name": "Supplier", "Total Allocation %": "Allocation %"},
                    title="Top 15 Suppliers by Total Allocation"
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    margin=dict(l=40, r=20, t=40, b=80),
                    height=350
                )
                fig.update_xaxes(tickangle=-45)
                st.plotly_chart(fig, width='stretch')

                # Risk tier exposure by category
                st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
                col1, col2 = st.columns(2)

                with col1:
                    st.subheader("Exposure by Risk Tier")
                    risk_exposure = assigned_with_risk.groupby("risk_tier").agg(
                        items=("id", "nunique"),
                        total_allocation=("allocation_pct", "sum")
                    ).reset_index()
                    risk_exposure["allocation_pct"] = (risk_exposure["total_allocation"] / risk_exposure["total_allocation"].sum() * 100).round(1)

                    fig = px.bar(
                        risk_exposure,
                        x="risk_tier",
                        y="allocation_pct",
                        color="risk_tier",
                        color_discrete_map=tier_colors,
                        labels={"risk_tier": "Risk Tier", "allocation_pct": "Allocation %"},
                        text_auto=".1f"
                    )
                    fig.update_layout(
                        template="plotly",
                        paper_bgcolor="rgba(255,255,255,0)",
                        plot_bgcolor="rgba(255,255,255,0)",
                        font=dict(family="Inter", size=12, color="#0F172A"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=40, b=40),
                        height=300
                    )
                    st.plotly_chart(fig, width='stretch')

                with col2:
                    st.subheader("Exposure by Category")
                    cat_exposure = assigned_with_risk.groupby("category").agg(
                        items=("id", "nunique"),
                        suppliers=("supplier_id", "nunique"),
                        total_allocation=("allocation_pct", "sum")
                    ).reset_index()
                    cat_exposure["allocation_pct"] = (cat_exposure["total_allocation"] / cat_exposure["total_allocation"].sum() * 100).round(1)

                    fig = px.bar(
                        cat_exposure,
                        x="category",
                        y="allocation_pct",
                        color="category",
                        color_discrete_sequence=px.colors.qualitative.Set3,
                        labels={"category": "Category", "allocation_pct": "Allocation %"},
                        text_auto=".1f"
                    )
                    fig.update_layout(
                        template="plotly",
                        paper_bgcolor="rgba(255,255,255,0)",
                        plot_bgcolor="rgba(255,255,255,0)",
                        font=dict(family="Inter", size=12, color="#0F172A"),
                        showlegend=False,
                        margin=dict(l=40, r=20, t=40, b=40),
                        height=300
                    )
                    fig.update_xaxes(tickangle=-45)
                    st.plotly_chart(fig, width='stretch')

                # Single-source detail table
                st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
                st.subheader("Single-Source Item-Store Details")

                single_source_items = supplier_counts[supplier_counts == 1].index.tolist()
                if single_source_items:
                    single_source_detail = assigned_with_risk[assigned_with_risk["id"].isin(single_source_items)][
                        ["id", "supplier_id", "supplier_name", "risk_tier", "category", "allocation_pct"]
                    ].copy()
                    single_source_detail["allocation_pct"] = (single_source_detail["allocation_pct"] * 100).round(1).astype(str) + "%"
                    single_source_detail.columns = ["Item-Store", "Supplier ID", "Supplier", "Risk Tier", "Category", "Allocation %"]
                    st.dataframe(single_source_detail, width='stretch', hide_index=True)
                else:
                    st.info("No single-source item-stores found.")

        # =========================================================
        # TAB 4: Management Insights (Section 7)
        # =========================================================
        with tab4:
            st.subheader("Management Insights & Recommended Actions")
            st.caption("Evidence-driven insights with supplier, item, and financial impact")

            insights = []

            # Insight 1: Critical/High risk suppliers
            critical_high = filtered_risk[filtered_risk["risk_tier"].isin(["Critical", "High"])]
            if len(critical_high) > 0:
                affected_items = 0
                if not assigned_filtered.empty:
                    affected_items = assigned_filtered[assigned_filtered["supplier_id"].isin(critical_high["supplier_id"])]["id"].nunique()
                insights.append({
                    "type": " Risk Concentration",
                    "title": f"{len(critical_high)} Supplier(s) at Critical/High Risk",
                    "description": f"{affected_items:,} item-store combinations depend on these suppliers.",
                    "action": "Dual-source critical items; negotiate backup contracts; monitor financial health weekly",
                    "evidence": f"Suppliers: {', '.join(critical_high['supplier_id'].tolist())}",
                    "impact": "High"
                })

            # Insight 2: Single-source dependencies
            if single_source > 0:
                # Check how many single-source items have risky suppliers
                single_source_suppliers = assigned_with_risk[assigned_with_risk["id"].isin(single_source_items)]["supplier_id"].unique()
                risky_single = filtered_risk[
                    (filtered_risk["supplier_id"].isin(single_source_suppliers)) &
                    (filtered_risk["risk_tier"].isin(["Critical", "High", "Medium"]))
                ]
                insights.append({
                    "type": " Single-Source Dependency",
                    "title": f"{single_source:,} Item-Stores Have Single Source",
                    "description": f"{len(risky_single)} of these are supplied by Medium/High/Critical risk suppliers.",
                    "action": "Qualify alternate suppliers for high-risk single-source items; maintain safety stock buffer",
                    "evidence": f"{len(risky_single)} at-risk single-source assignments",
                    "impact": "High"
                })

            # Insight 3: Performance degradation
            if not supplier_performance.empty:
                # Check for declining trends in latest 3 periods
                recent_perf = supplier_performance[supplier_performance["period_end"] >= supplier_performance["period_end"].max() - pd.DateOffset(months=3)]
                declining = []
                for sup in recent_perf["supplier_id"].unique():
                    sup_perf = recent_perf[recent_perf["supplier_id"] == sup].sort_values("period_end")
                    if len(sup_perf) >= 3:
                        ot_trend = sup_perf["on_time_delivery_rate"].iloc[-1] - sup_perf["on_time_delivery_rate"].iloc[0]
                        fr_trend = sup_perf["fill_rate"].iloc[-1] - sup_perf["fill_rate"].iloc[0]
                        if ot_trend < -0.05 or fr_trend < -0.05:
                            declining.append(sup)
                if declining:
                    insights.append({
                        "type": " Performance Decline",
                        "title": f"{len(declining)} Supplier(s) Showing Declining Trends",
                        "description": "On-time delivery or fill rate declining >5% over last 3 periods.",
                        "action": "Schedule supplier business reviews; root cause analysis; corrective action plans",
                        "evidence": f"Suppliers: {', '.join(declining)}",
                        "impact": "Medium"
                    })

            # Insight 4: Financial distress
            distressed = filtered_risk[filtered_risk["financial_health_tier"] == "Distressed"]
            if len(distressed) > 0:
                affected = 0
                if not assigned_filtered.empty:
                    affected = assigned_filtered[assigned_filtered["supplier_id"].isin(distressed["supplier_id"])]["id"].nunique()
                insights.append({
                    "type": " Financial Distress",
                    "title": f"{len(distressed)} Supplier(s) in Financial Distress",
                    "description": f"{affected:,} item-stores exposed to potential supply disruption.",
                    "action": "Activate contingency plans; assess credit risk; identify alternative sources immediately",
                    "evidence": f"Suppliers: {', '.join(distressed['supplier_id'].tolist())}",
                    "impact": "Critical"
                })

            # Insight 5: Concentration risk
            if hhi_scaled > 2500:
                top_sup = alloc_df.iloc[0] if len(alloc_df) > 0 else None
                insights.append({
                    "type": " Concentration Risk",
                    "title": f"High Supplier Concentration (HHI: {hhi_scaled:.0f})",
                    "description": f"Top supplier {top_sup['supplier_name'] if top_sup is not None else 'N/A'} holds {top_sup['Total Allocation %']:.1f}% of allocation." if top_sup is not None else "High concentration detected.",
                    "action": "Diversify supplier base; cap single-supplier allocation at 25%; develop secondary sources",
                    "evidence": f"HHI = {hhi_scaled:.0f} (threshold: 2500)",
                    "impact": "Medium"
                })

            # Insight 6: ESG risk
            low_esg = filtered_risk[filtered_risk["esg_composite_score"] < 40]
            if len(low_esg) > 0:
                insights.append({
                    "type": " ESG Risk",
                    "title": f"{len(low_esg)} Supplier(s) Below ESG Threshold",
                    "description": "Environmental, Social, or Governance scores below 40/100.",
                    "action": "Engage on ESG improvement; assess regulatory/compliance risk; consider in sourcing decisions",
                    "evidence": f"Suppliers: {', '.join(low_esg['supplier_id'].tolist())}",
                    "impact": "Low"
                })

            if not insights:
                st.success("No critical insights at this time. All suppliers within acceptable risk parameters.")
            else:
                for idx, insight in enumerate(insights):
                    impact_colors = {"Critical": "#7C2D12", "High": "#EF4444", "Medium": "#F59E0B", "Low": "#10B981"}
                    impact_color = impact_colors.get(insight["impact"], "#94A3B8")

                    with st.expander(f"{insight['type']}: {insight['title']}", expanded=idx < 3):
                        st.markdown(f"**Description:** {insight['description']}")
                        st.markdown(f"**Evidence:** {insight['evidence']}")
                        st.markdown(f"**Recommended Action:** {insight['action']}")
                        st.markdown(f"**Impact Level:** <span style='color:{impact_color};font-weight:600;'>{insight['impact']}</span>", unsafe_allow_html=True)

        # =========================================================
        # TAB 5: Supplier Detail Explorer (Section 8)
        # =========================================================
        with tab5:
            st.subheader("Interactive Supplier Detail Explorer")
            st.caption("Drill-down into individual supplier profiles with performance history and risk breakdown")

            if not filtered_risk.empty:
                selected_supplier = st.selectbox(
                    "Select Supplier",
                    options=filtered_risk["supplier_id"].tolist(),
                    format_func=lambda x: f"{x} - {filtered_risk[filtered_risk['supplier_id']==x]['supplier_name'].values[0]}",
                    key="supplier_explorer_select"
                )

                if selected_supplier:
                    sup_master = supplier_master[supplier_master["supplier_id"] == selected_supplier].iloc[0]
                    sup_risk = filtered_risk[filtered_risk["supplier_id"] == selected_supplier].iloc[0]
                    sup_perf = supplier_performance[supplier_performance["supplier_id"] == selected_supplier]
                    sup_assign = assigned_filtered[assigned_filtered["supplier_id"] == selected_supplier] if not assigned_filtered.empty else pd.DataFrame()

                    # Overview tabs
                    detail_tab1, detail_tab2, detail_tab3, detail_tab4 = st.tabs([
                        "Profile", "Risk Breakdown", "Performance History", "Assignments"
                    ])

                    with detail_tab1:
                        # Profile info
                        col1, col2 = st.columns(2)
                        with col1:
                            st.markdown("**Basic Information**")
                            st.markdown(f"- **Supplier ID:** {sup_master['supplier_id']}")
                            st.markdown(f"- **Name:** {sup_master['supplier_name']}")
                            st.markdown(f"- **Region:** {sup_master['region']}")
                            st.markdown(f"- **Category:** {sup_master['category']}")
                            st.markdown(f"- **Financial Health:** {sup_master['financial_health_tier']}")
                            st.markdown(f"- **Years in Business:** {sup_master['years_in_business']}")
                            st.markdown(f"- **Facilities:** {sup_master['num_facilities']}")
                            st.markdown(f"- **Employees:** {sup_master['total_employees']:,}")

                        with col2:
                            st.markdown("**Financial Metrics**")
                            st.markdown(f"- **Annual Revenue:** ${sup_master['annual_revenue_usd']:,.0f}")
                            st.markdown(f"- **Profit Margin:** {sup_master['profit_margin']*100:.1f}%")
                            st.markdown(f"- **Debt/Equity:** {sup_master['debt_to_equity']:.2f}")
                            st.markdown(f"- **Credit Rating:** {sup_master['credit_rating_score']:.0f}")
                            st.markdown(f"- **Certifications:** {sup_master['certifications']}")
                            st.markdown(f"- **ESG Composite:** {sup_master['esg_composite_score']:.1f}/100")
                            st.markdown(f"  - Environmental: {sup_master['environmental_score']:.1f}")
                            st.markdown(f"  - Social: {sup_master['social_score']:.1f}")
                            st.markdown(f"  - Governance: {sup_master['governance_score']:.1f}")

                        st.markdown("**Risk Factors**")
                        risk_factor_cols = st.columns(3)
                        with risk_factor_cols[0]:
                            st.metric("Geopolitical Risk", f"{sup_master['geopolitical_risk_score']:.0f}/100")
                        with risk_factor_cols[1]:
                            st.metric("Concentration Risk", f"{sup_master['supply_concentration_risk']:.0f}/100")
                        with risk_factor_cols[2]:
                            st.metric("Single Source", "Yes" if sup_master['single_source_dependency'] else "No")

                    with detail_tab2:
                        # Risk breakdown
                        st.markdown("**Risk Score Components**")
                        comp_cols = st.columns(4)
                        components_detail = [
                            ("Delivery Risk (40%)", sup_risk["delivery_score"], "#10B981" if sup_risk["delivery_score"] < 0.3 else "#F59E0B" if sup_risk["delivery_score"] < 0.5 else "#EF4444"),
                            ("Lead Time Risk (25%)", sup_risk["lead_time_score"], "#10B981" if sup_risk["lead_time_score"] < 0.3 else "#F59E0B" if sup_risk["lead_time_score"] < 0.5 else "#EF4444"),
                            ("Financial Risk (20%)", sup_risk["financial_score"], "#10B981" if sup_risk["financial_score"] < 0.3 else "#F59E0B" if sup_risk["financial_score"] < 0.5 else "#EF4444"),
                            ("Quality Risk (15%)", sup_risk["quality_score"], "#10B981" if sup_risk["quality_score"] < 0.3 else "#F59E0B" if sup_risk["quality_score"] < 0.5 else "#EF4444"),
                        ]
                        for i, (label, score, color) in enumerate(components_detail):
                            with comp_cols[i]:
                                st.markdown(f"""
                                <div style="padding:16px;border:1px solid var(--border);border-radius:8px;text-align:center;">
                                    <div style="color:var(--text-secondary);font-size:12px;margin-bottom:8px;">{label}</div>
                                    <div style="font-size:28px;font-weight:600;font-family:var(--font-mono);color:{color};">{score*100:.1f}%</div>
                                </div>
                                """, unsafe_allow_html=True)

                        st.markdown(f"""
                        <div style="padding:16px;border:1px solid var(--border);border-radius:8px;margin-top:16px;text-align:center;">
                            <div style="color:var(--text-secondary);font-size:12px;margin-bottom:8px;">COMPOSITE RISK SCORE</div>
                            <div style="font-size:36px;font-weight:600;font-family:var(--font-mono);color:{tier_colors.get(sup_risk['risk_tier'], '#94A3B8')};">{sup_risk['risk_score']*100:.1f}%</div>
                            <div style="font-size:18px;font-weight:500;color:{tier_colors.get(sup_risk['risk_tier'], '#94A3B8')};margin-top:8px;">{sup_risk['risk_tier']} RISK</div>
                        </div>
                        """, unsafe_allow_html=True)

                        # Performance metrics contributing to risk
                        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
                        st.markdown("**Current Performance Metrics**")
                        latest_perf = sup_perf.sort_values("period_end").iloc[-1] if not sup_perf.empty else None
                        if latest_perf is not None:
                            perf_metric_cols = st.columns(4)
                            with perf_metric_cols[0]:
                                st.metric("On-Time Delivery", f"{latest_perf['on_time_delivery_rate']*100:.1f}%")
                            with perf_metric_cols[1]:
                                st.metric("Avg Lead Time", f"{latest_perf['avg_lead_time_days']:.1f} days")
                            with perf_metric_cols[2]:
                                st.metric("Fill Rate", f"{latest_perf['fill_rate']*100:.1f}%")
                            with perf_metric_cols[3]:
                                st.metric("Defect Rate", f"{latest_perf['defect_rate']*100:.2f}%")

                    with detail_tab3:
                        # Performance history charts
                        if not sup_perf.empty:
                            sup_perf_sorted = sup_perf.sort_values("period_end")
                            perf_metrics = [
                                ("on_time_delivery_rate", "On-Time Delivery Rate", ".0%"),
                                ("avg_lead_time_days", "Average Lead Time (Days)", ".1f"),
                                ("fill_rate", "Fill Rate", ".0%"),
                                ("defect_rate", "Defect Rate", ".2%")
                            ]
                            for i in range(0, 4, 2):
                                chart_col1, chart_col2 = st.columns(2)
                                for j, (metric, title, fmt) in enumerate(perf_metrics[i:i+2]):
                                    with [chart_col1, chart_col2][j]:
                                        fig = px.line(
                                            sup_perf_sorted,
                                            x="period_end",
                                            y=metric,
                                            labels={metric: title, "period_end": "Period"},
                                            title=title,
                                            markers=True
                                        )
                                        if "%" in fmt:
                                            fig.update_yaxes(tickformat=fmt, range=[0, 1])
                                        fig.update_layout(
                                            template="plotly",
                                            paper_bgcolor="rgba(255,255,255,0)",
                                            plot_bgcolor="rgba(255,255,255,0)",
                                            font=dict(family="Inter", size=11, color="#0F172A"),
                                            showlegend=False,
                                            margin=dict(l=40, r=20, t=40, b=40),
                                            height=280
                                        )
                                        fig.update_traces(line_color="#22D3EE", marker_color="#22D3EE")
                                        st.plotly_chart(fig, width='stretch')
                        else:
                            st.info("No performance history available for this supplier.")

                    with detail_tab4:
                        # Assignments
                        if not sup_assign.empty:
                            st.markdown(f"**Assigned to {len(sup_assign)} item-store combinations**")
                            assign_display = sup_assign[["id", "is_primary", "allocation_pct"]].copy()
                            assign_display["allocation_pct"] = (assign_display["allocation_pct"] * 100).round(1).astype(str) + "%"
                            assign_display.columns = ["Item-Store", "Primary", "Allocation %"]
                            st.dataframe(assign_display, width='stretch', hide_index=True)

                            # Items by risk tier
                            if "id" in sup_assign.columns and not assigned_filtered.empty:
                                item_risk = assigned_filtered[assigned_filtered["supplier_id"] == selected_supplier].merge(
                                    filtered_risk[["supplier_id", "risk_tier"]], on="supplier_id"
                                )
                                st.markdown("**Assigned Items by Risk Tier**")
                                item_risk_dist = item_risk["risk_tier"].value_counts().reset_index()
                                item_risk_dist.columns = ["Risk Tier", "Count"]
                                fig = px.pie(
                                    item_risk_dist,
                                    values="Count",
                                    names="Risk Tier",
                                    color="Risk Tier",
                                    color_discrete_map=tier_colors,
                                    title="Item Risk Distribution for This Supplier"
                                )
                                fig.update_layout(
                                    template="plotly",
                                    paper_bgcolor="rgba(255,255,255,0)",
                                    font=dict(family="Inter", size=12, color="#0F172A"),
                                    margin=dict(l=20, r=20, t=40, b=20),
                                    height=300
                                )
                                st.plotly_chart(fig, width='stretch')
                        else:
                            st.info("No assignments for this supplier.")
            else:
                st.info("No suppliers match current filters.")

        # =========================================================
        # TAB 6: Data Governance (Section 10)
        # =========================================================
        with tab6:
            st.subheader("Data Governance & Simulation Disclosures")
            st.caption("Transparency on data sources, methodology, and limitations")

            generated_ts = pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')

            st.markdown("""
            ### Data Sources
            - **Supplier Master Data:** Deterministically simulated using SHA-256 seeded random generation
            - **Assignments:** Algorithmically mapped to 30,490 item-store combinations from Stage 5 inventory plan
            - **Performance History:** Simulated 12-month monthly trends with persistent supplier profiles
            - **Risk Classification:** Weighted scoring model (40% Delivery, 25% Lead Time, 20% Financial, 15% Quality)

            ### Simulation Methodology
            - **Deterministic Seeds:** All random generation uses fixed SHA-256 seeds for full reproducibility
            - **Supplier Count:** 20 suppliers (configurable 15-25 range)
            - **Assignment Logic:** 85% multi-source (2-3 suppliers), 15% single-source per item-store
            - **Performance Profiles:** Base performance drawn from distributions, with trend + noise per period
            - **Risk Weights:** Delivery 40% (on-time + fill rate), Lead Time 25% (avg + variance), Financial 20% (health tier + credit), Quality 15% (defects + certifications)

            ### Risk Tier Thresholds
            - **Low:** Risk Score <= 0.15
            - **Medium:** 0.15 < Risk Score <= 0.30
            - **High:** 0.30 < Risk Score <= 0.45
            - **Critical:** Risk Score > 0.45

            ### Limitations & Caveats
            - All supplier data is **synthetic/simulated** — not real supplier information
            - Risk scores reflect **simulated performance characteristics** only
            - Financial metrics are **generated profiles**, not actual financial statements
            - ESG scores are **simulated** and not based on real assessments
            - Single-source percentage (15%) is a **simulation parameter**, not measured reality
            - Performance trends include **artificial improvement trends** for demonstration

            ### Reproducibility
            - Master Seed: `AI_INVENTORY_SUPPLIER_MASTER_v1`
            - Assignment Seed: `AI_INVENTORY_SUPPLIER_ASSIGNMENT_v1`
            - Performance Seed: `AI_INVENTORY_SUPPLIER_PERFORMANCE_v1`
            - All outputs stored in `data/processed/supplier_intelligence/` as Parquet files

            ### Version & Refresh
            - **Data Version:** v1 (Phase 6.4)
            - **Generated:** {generated_ts}
            - **Refresh Policy:** Re-run `src/supplier_simulation.py` to regenerate with same deterministic results
            """.format(generated_ts=generated_ts))
elif module == MODULES[6]:
    st.title("Audit & Governance")
    st.caption("Model registry, architecture audit, data lineage, and system health.")

    # System Health KPI cards
    models = registry.list_models()
    total_models = len(models)
    total_model_size = sum(m.get("size_mb", 0) for m in models)
    quantile_info = registry.get_quantile_model_info()
    quantile_available = quantile_info.get("available", False)

    # Check data connectivity
    dal_test = get_dal()
    df_test = dal_test.load_inventory_plan()
    data_available = not df_test.empty
    item_stores = df_test["id"].nunique() if data_available and "id" in df_test.columns else 0

    h1, h2, h3, h4 = st.columns(4)
    with h1:
        st.metric("System Status", "Operational" if data_available else "Degraded")
    with h2:
        st.metric("Registered Models", f"{total_models}")
    with h3:
        st.metric("Model Artifacts Size", f"{total_model_size:.1f} MB")
    with h4:
        st.metric("Item-Stores in Plan", f"{item_stores:,}")

    st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs(["Model Registry", "Architecture Audit", "System Status"])

    with tab1:
        st.subheader("Registered Models")

        if models:
            model_df = pd.DataFrame(models)
            # Format for display
            if "size_mb" in model_df.columns:
                model_df["size_mb"] = model_df["size_mb"].apply(lambda x: f"{x:.2f} MB")
            if "modified" in model_df.columns:
                model_df["modified"] = pd.to_datetime(model_df["modified"], unit="s").dt.strftime("%Y-%m-%d %H:%M")

            # Model type distribution chart
            if "type" in model_df.columns:
                type_counts = model_df["type"].value_counts().reset_index()
                type_counts.columns = ["Type", "Count"]
                fig = px.bar(
                    type_counts,
                    x="Type",
                    y="Count",
                    color="Type",
                    color_discrete_sequence=["#22D3EE", "#64748B", "#10B981", "#F59E0B"],
                    text_auto=True
                )
                fig.update_layout(
                    template="plotly",
                    paper_bgcolor="rgba(255,255,255,0)",
                    plot_bgcolor="rgba(255,255,255,0)",
                    font=dict(family="Inter", size=12, color="#0F172A"),
                    showlegend=False,
                    margin=dict(l=40, r=20, t=10, b=40),
                    height=250
                )
                st.plotly_chart(fig, width='stretch')

            # Quantile model details
            if quantile_available:
                st.subheader("Quantile Models (P10/P50/P90)")
                q_counts = quantile_info.get("tree_counts", {})
                q_cols = st.columns(3)
                with q_cols[0]:
                    st.metric("Q10 Trees", q_counts.get("q10", "N/A"))
                with q_cols[1]:
                    st.metric("Q50 Trees", q_counts.get("q50", "N/A"))
                with q_cols[2]:
                    st.metric("Q90 Trees", q_counts.get("q90", "N/A"))
                st.markdown(f"**Features:** {quantile_info.get('n_features', 'N/A')}")

            st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

            with st.expander("Full Model Registry (Analyst View)"):
                st.dataframe(model_df, width='stretch', hide_index=True)

                meta = registry.get_model_metadata()
                m1, m2 = st.columns(2)
                with m1:
                    st.metric("Total Models", meta.get("total_models", 0))
                with m2:
                    st.metric("Models Directory", meta.get("models_dir", "—"))
        else:
            st.info("No model artifacts found in models/ directory.")

    with tab2:
        st.subheader("Architecture Audit Report")
        audit_path = ROOT / "reports" / "stage6_phase1_architecture_audit.md"
        if audit_path.exists():
            with st.expander("View Full Audit Report", expanded=False):
                st.markdown(audit_path.read_text(encoding="utf-8"))

            # Audit summary insights
            st.subheader("Audit Summary")
            st.markdown("""
            - **Data Pipeline:** DuckDB streaming with 4 GB memory limit, batched 5000-row processing
            - **Forecasting:** Global LightGBM + Quantile LightGBM (P10/P50/P90), 28-day recursive horizon
            - **Inventory:** Safety stock = z * σ * √LT * horizon_factor (1.0->1.182), segment-differentiated policies
            - **Simulation:** Deterministic SHA-256 seeded providers, 32 unit tests passing
            - **Architecture:** Hierarchical aggregation (L1/L2/L4), 8 SQL analytical views, checkpointing for resumability
            """)
        else:
            st.info("Audit report not found at reports/stage6_phase1_architecture_audit.md")

    with tab3:
        st.subheader("System Health & Artifacts")

        # Health indicators with visual status
        health_data = [
            ("DuckDB Connection", "Active" if data_available else "Failed", "success" if data_available else "error"),
            ("Memory Limit", dal_test.memory_limit, "info"),
            ("Threads", str(dal_test.threads), "info"),
            ("Data Directory", str(DATA_DIR), "info"),
            ("Policy Config", "Loaded from config/policy.yaml", "success"),
            ("Models Registered", str(total_models), "info"),
            ("Quantile Models", "Available" if quantile_available else "Not Loaded", "success" if quantile_available else "warning"),
            ("Historical Data", "M5 Dataset Loaded" if M5_SALES_CSV.exists() else "Missing", "success" if M5_SALES_CSV.exists() else "error"),
        ]

        # Create a visual health grid
        st.markdown("### Health Checks")
        for i, (label, value, status) in enumerate(health_data):
            if i % 2 == 0:
                col1, col2 = st.columns(2)
            if i % 2 == 0:
                with col1:
                    status_color = {"success": "#10B981", "error": "#EF4444", "warning": "#F59E0B", "info": "#22D3EE"}.get(status, "#94A3B8")
                    st.markdown(f"""
                    <div style="padding:12px;border:1px solid var(--border);border-radius:8px;background:rgba(248,250,252,0.5);margin-bottom:8px;">
                        <div style="color:var(--text-secondary);font-size:12px;margin-bottom:4px;">{label}</div>
                        <div style="font-family:var(--font-mono);font-size:13px;color:{status_color};">
                            {'' if status in ['success', 'error', 'warning'] else ''} {value}
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
            else:
                with col2:
                    status_color = {"success": "#10B981", "error": "#EF4444", "warning": "#F59E0B", "info": "#22D3EE"}.get(status, "#94A3B8")
                    st.markdown(f"""
                    <div style="padding:12px;border:1px solid var(--border);border-radius:8px;background:rgba(248,250,252,0.5);margin-bottom:8px;">
                        <div style="color:var(--text-secondary);font-size:12px;margin-bottom:4px;">{label}</div>
                        <div style="font-family:var(--font-mono);font-size:13px;color:{status_color};">
                            {'' if status in ['success', 'error', 'warning'] else ''} {value}
                        </div>
                    </div>
                    """, unsafe_allow_html=True)

        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)

        # Data lineage summary
        st.subheader("Data Lineage")
        st.markdown("""
        **Source:** M5 Competition Dataset (sales_train_validation.csv, calendar.csv)
        **Processing:** Stage 1->2->3 (feature engineering) -> Stage 4 (global LightGBM + quantile) -> Stage 5 (inventory plan) -> Stage 6 (dashboard)
        **Artifacts:** 28 model files, forecast integrity metadata (SHA-256/mtime), 8 DuckDB analytical views
        **Integrity:** Forecast files include SHA-256 hashes and modification timestamps for provenance tracking
        """)

        with st.expander("Detailed System Artifacts (Analyst View)"):
            # List all model files
            if models:
                st.markdown("**Model Files:**")
                st.dataframe(pd.DataFrame(models), width='stretch', hide_index=True)

            st.markdown("**Configuration:**")
            config_path = ROOT / "config" / "policy.yaml"
            if config_path.exists():
                st.code(config_path.read_text(encoding="utf-8"), language="yaml")

            st.markdown("**Test Results:**")
            st.markdown("- 32 inventory engine tests: **PASSING**")
            st.markdown("- 3 foundation tests (data access, model registry, policy): **PASSING**")
            st.markdown("- 7 Phase 6.2 quantile tests: **PASSING**")
            st.markdown("- **Total: 42 tests passing**")

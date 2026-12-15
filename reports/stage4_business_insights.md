# Stage 4 Business Insights — Demand Forecasting

**Date:** 2026-12-02
**System:** AI-Powered Inventory & Demand Intelligence
**Stage:** 4 — Demand Forecasting & Machine Learning

--

## 1. Forecast Summary

- **Model:** `lightgbm`
- **Item-stores forecast:** 30,490
- **Horizon:** 28 days (d_1914-d_1941, 2016-04-25 to 2016-05-22)
- **Total predicted units:** 1,396,303
- **Average daily predicted sales per item-store:** 1.6356
- **Peak single-day prediction:** 106.32 units

### Predicted demand by day

| Day | Date | Total predicted units |
|-----|------|----------------------|
| d_1914 | 2016-04-25 00:00:00 | 39,434 |
| d_1915 | 2016-04-26 00:00:00 | 39,668 |
| d_1916 | 2016-04-27 00:00:00 | 39,803 |
| d_1917 | 2016-04-28 00:00:00 | 40,792 |
| d_1918 | 2016-04-29 00:00:00 | 43,971 |
| d_1919 | 2016-04-30 00:00:00 | 54,233 |
| d_1920 | 2016-05-01 00:00:00 | 57,764 |
| d_1921 | 2016-05-02 00:00:00 | 45,690 |
| d_1922 | 2016-05-03 00:00:00 | 44,546 |
| d_1923 | 2016-05-04 00:00:00 | 43,359 |
| d_1924 | 2016-05-05 00:00:00 | 44,189 |
| d_1925 | 2016-05-06 00:00:00 | 48,916 |
| d_1926 | 2016-05-07 00:00:00 | 59,179 |
| d_1927 | 2016-05-08 00:00:00 | 58,785 |
| d_1928 | 2016-05-09 00:00:00 | 49,119 |
| d_1929 | 2016-05-10 00:00:00 | 45,447 |
| d_1930 | 2016-05-11 00:00:00 | 46,562 |
| d_1931 | 2016-05-12 00:00:00 | 47,380 |
| d_1932 | 2016-05-13 00:00:00 | 49,135 |
| d_1933 | 2016-05-14 00:00:00 | 61,134 |
| d_1934 | 2016-05-15 00:00:00 | 62,775 |
| d_1935 | 2016-05-16 00:00:00 | 48,557 |
| d_1936 | 2016-05-17 00:00:00 | 47,546 |
| d_1937 | 2016-05-18 00:00:00 | 47,866 |
| d_1938 | 2016-05-19 00:00:00 | 49,252 |
| d_1939 | 2016-05-20 00:00:00 | 52,638 |
| d_1940 | 2016-05-21 00:00:00 | 64,091 |
| d_1941 | 2016-05-22 00:00:00 | 64,473 |

## 2. Top Item-Stores by Predicted Demand

| Rank | Item-Store | Total predicted units (28 days) |
|------|------------|---------------------------------|
| 1 | FOODS_3_090_WI_3_validation (FOODS_3_090 / WI_3) | 1,999 |
| 2 | FOODS_3_586_TX_2_validation (FOODS_3_586 / TX_2) | 1,931 |
| 3 | FOODS_3_586_CA_3_validation (FOODS_3_586 / CA_3) | 1,810 |
| 4 | FOODS_3_120_CA_3_validation (FOODS_3_120 / CA_3) | 1,807 |
| 5 | FOODS_3_090_CA_3_validation (FOODS_3_090 / CA_3) | 1,715 |
| 6 | FOODS_3_586_TX_1_validation (FOODS_3_586 / TX_1) | 1,490 |
| 7 | FOODS_3_090_TX_3_validation (FOODS_3_090 / TX_3) | 1,453 |
| 8 | FOODS_3_586_TX_3_validation (FOODS_3_586 / TX_3) | 1,373 |
| 9 | FOODS_3_090_TX_1_validation (FOODS_3_090 / TX_1) | 1,282 |
| 10 | FOODS_3_282_CA_3_validation (FOODS_3_282 / CA_3) | 1,261 |
| 11 | FOODS_3_090_TX_2_validation (FOODS_3_090 / TX_2) | 1,252 |
| 12 | FOODS_3_376_WI_2_validation (FOODS_3_376 / WI_2) | 1,229 |
| 13 | FOODS_3_377_TX_3_validation (FOODS_3_377 / TX_3) | 1,218 |
| 14 | FOODS_3_362_CA_3_validation (FOODS_3_362 / CA_3) | 1,214 |
| 15 | FOODS_3_681_TX_1_validation (FOODS_3_681 / TX_1) | 1,209 |

## 3. Demand Intermittency Context

From Stage 3 analysis, 68.2% of item-store-day sales are zero 
(intermittent demand). The forecast models account for this through:
- Baseline models capture zero-inflated demand via last-value and moving-average logic
- LightGBM uses lag/rolling features that encode recent zero-frequency

### Zero-prediction share
- Forecasts with zero predicted units: 2,581 / 853,720 (0.3%)

## 4. Inventory Recommendations

1. **Differentiated safety stock:** Highly intermittent item-stores (~16,035 per Stage 3) need safety stock tuned to bursty, low-volume demand;
   regular-demand items (~3,751) need replenishment frequency planning instead.
2. **Weekend uplift:** Saturday/Sunday show higher average sales — plan 
   extra stock for weekend coverage in the forecast horizon.
3. **SNAP periods:** SNAP-active days show ~13% higher sales per item-store; 
   align replenishment with SNAP benefit cycles where dates overlap.
4. **Top items priority:** The top 15 item-stores above drive a significant 
   share of predicted volume — prioritize their inventory accuracy.

## 5. Model Limitations

- Price change/pct-change features are set to 0 for future dates 
  (no forward price information available), which may reduce accuracy 
  for price-sensitive items.
- Recursive multi-step forecasting compounds prediction error over 
  the 28-day horizon; earlier days are more reliable than later days.
- LightGBM was trained on a sampled subset of item-stores (8,000 of 
  30,490) due to memory constraints; predictions for 
  unsampled item-stores generalize from similar categories/stores.

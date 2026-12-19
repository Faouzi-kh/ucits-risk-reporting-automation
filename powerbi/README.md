# Power BI report (PBIP)

Open `ucits-risk-reporting.pbip` in Power BI Desktop (PBIP/PBIR/TMDL preview features enabled).

1. Export the gold tables to Parquet with `databricks/notebooks/04b_export_gold_parquet.py` and download the 11 files to a local folder.
2. In Power BI Desktop: **Transform data → Manage parameters → `FolderPath`** — set it to that folder (the shipped value `C:\path\to\export_parquet` is a placeholder).
3. Refresh. Expected demo values: recalculated NAV €258,816,952, gap −0.79 %, 218 valued / 2 excluded positions, 10 exceptions.

The semantic model in this folder is the source of truth for measures; `dax-measures.txt` is a readable reference. Weight columns are stored as fractions (0.4881 = 48.81 %) and formatted as percentages — do not multiply by 100.

`DimDate` is an independent calculated calendar for the demo range (19 Dec 2025 – 17 Dec 2026), deliberately decoupled from the fact tables to avoid cyclic-reference refresh errors. Extend its end date in the semantic model when the data range grows.

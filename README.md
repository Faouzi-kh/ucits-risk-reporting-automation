# UCITS Risk & Regulatory Reporting Automation

**Quality you can audit.**

An end-to-end demonstrator for Luxembourg UCITS risk and reporting automation: governed ingestion, data-quality controls, NAV reconciliation, concentration and liquidity checks, prioritised exceptions, and a four-page Power BI report — built so that every number can be traced back to its source and every anomaly is surfaced, never silently corrected.

> **Transparency first.** This is a demonstration project. The fund, positions, prices, accounting data and anomalies are **simulated and labelled as such**; ECB reference rates are real public data. No client data was used, and this project does not represent a past client engagement. It is designed *in the spirit of* the control principles expected by CSSF/ESMA frameworks — it is **not** a certified regulatory solution, and nothing here submits a regulatory filing.

[![Risk & Exceptions page](docs/images/page4-risk-exceptions.png)](docs/images/page4-risk-exceptions.png)

## The problem

Fund reporting teams reconcile positions, prices, FX and accounting NAVs across systems, often in spreadsheets, under deadline. A missing price, a stale quote, a duplicated position or a negative quantity can flow into a factsheet or a regulatory report unnoticed — or be "fixed" by hand with no audit trail. This project shows a different approach: deterministic rules, exceptions prioritised by severity, no invented prices, and human validation before anything is distributed.

## Architecture

```
ECB public API ──┐
                 ├─► local landing (CSV + SHA-256 manifest)
Simulated fund ──┘            │
                              ▼
                    Databricks / Delta Lake
                    bronze ─► silver ─► gold
                    (raw)    (typed,    (valuation,
                              controlled) risk, exceptions)
                              │
                              ▼
                    Parquet export (typed)
                              │
                              ▼
                    Power BI (PBIP project, 4 pages)
```

- **Bronze** — faithful raw ingestion into Delta tables under Unity Catalog; duplicates and defects are preserved so they can be detected, not hidden.
- **Silver** — typed tables (dates, decimals, booleans), deduplication with traceability, and a data-quality exception register (`audit.data_quality_exceptions`) with rule ID, severity, observed vs expected value and recommended action.
- **Gold** — valuation and risk marts: daily portfolio valuation, allocations, top holdings, issuer/group concentration, liquidity buckets, risk metrics and an exceptions summary.
- **Power BI** — a PBIP/PBIR project (report and semantic model as text files) reading typed Parquet exports, so types defined upstream survive to the dashboard. Transformations happen at the source; Power Query only types and renames.

Orchestration and file integrity are handled with PowerShell manifests (SHA-256) locally; n8n (self-hosted) and Power Automate are documented as optional orchestration/approval layers — the core pipeline depends on neither.

## Controls

| Rule | Check |
|---|---|
| DQ-003 | Duplicate position (same date + fund + instrument) |
| DQ-004 | Invalid / inconsistent ISIN vs reference data |
| DQ-006 | Negative quantity |
| DQ-007 | Invalid currency |
| DQ-008 | Missing price — position excluded, **no price invented** |
| DQ-009 | Stale price (older than 5 business days) |
| DQ-010 | Price move above 20 % |
| REC-001 | Market value vs accounting gap above 0.5 % (critical) |
| Concentration | Issuer / group weights vs simplified 5 % / 10 % flags (demonstrator logic, not a regulatory certification) |
| Liquidity | Buckets 1D / 2–5D / 6–20D / >20D as % of NAV |

Risk metrics are computed on the simulated accounting NAV: daily return, annualised volatility, drawdown and max drawdown, historical VaR 95 % / 99 %.

## The four report pages

1. **NAV & reconciliation** — recalculated vs accounting NAV, gap in € and %, valued/excluded positions with reasons.
2. **Allocations** — asset class, country and currency as % of NAV, allocation history, top 20 holdings.
3. **Concentration & liquidity** — top issuers/groups vs 5 %/10 % flags, liquidity horizons.
4. **Risk & exceptions** — volatility, drawdown, VaR, and the prioritised exception register.

[![NAV & Reconciliation](docs/images/page1-nav-reconciliation.png)](docs/images/page1-nav-reconciliation.png)

[![Allocations](docs/images/page2-allocations.png)](docs/images/page2-allocations.png)

[![Concentration & Liquidity](docs/images/page3-concentration-liquidity.png)](docs/images/page3-concentration-liquidity.png)

[![Risk & Exceptions](docs/images/page4-risk-exceptions.png)](docs/images/page4-risk-exceptions.png)

## Demonstration results (simulated fund, 17 Dec 2026)

- 220 instruments, 260 valuation days, 57,201 positions ingested (1 injected duplicate detected and removed in silver → 57,200).
- 218 / 220 positions valued; 2 excluded with explicit reasons (missing price, negative quantity) — no price invented.
- Recalculated NAV **€258,816,952** vs accounting NAV **€260,883,963** → gap **−€2,067,011 (−0.79 %)**, fully explained by the excluded positions.
- **10 exceptions across 8 rules**, including 1 critical reconciliation break — exactly the anomalies injected into the simulated data.
- Largest issuer 3.47 % of NAV, largest group 6.65 %; no issuer above 5 % or 10 %.
- Annualised volatility ≈ 0.31 %, max drawdown ≈ −0.47 %, historical VaR 95 %/99 % ≈ 0.01 % (simulated NAV — illustrative only).

## Data

- **Simulated** (reproducible, fixed seed): issuers, instruments, positions, prices, accounting, transactions, injected anomalies. Every row carries `is_simulated` and `data_origin`.
- **Real public data**: ECB euro foreign-exchange reference rates and key interest rates, collected from the ECB Data Portal API with source and licence recorded on every row. ECB reference rates are published for information purposes.
- No client, personal or licensed market data is included. See [docs/data-sources-and-licences.md](docs/data-sources-and-licences.md) and [docs/data-contracts.md](docs/data-contracts.md).

## Reproduce it

Prerequisites: Python 3.11+ (standard library only for generation/collection), a Databricks workspace with Unity Catalog (the free edition is enough for the demo — simulated/public data only), Power BI Desktop for the report.

```bash
# 1. Generate the simulated fund (deterministic, seed 20261218)
python src/generate_demo_portfolio.py --output-dir data/generated

# 2. Collect real ECB reference data (no API key)
python src/collect_ecb.py

# 3. Run the tests
python -m unittest discover -s tests
```

Then upload the CSVs to a Unity Catalog volume and run the notebooks in order: `databricks/notebooks/01_ingest_bronze.py` → `02_build_silver.py` → `03_build_gold.py` → `04b_export_gold_parquet.py`. SQL checks live in `databricks/sql/`. On Windows, `powershell/Prepare-Run.ps1` produces a SHA-256 manifest of the run inputs.

Finally, download the exported Parquet files to a local folder, open `powerbi/ucits-risk-reporting.pbip` in Power BI Desktop, set the **`FolderPath`** parameter to that folder (Transform data → Manage parameters), and refresh. The parameter ships with a placeholder path (`C:\path\to\export_parquet`) — no personal path is embedded.

## Designed for client confidentiality

The pattern behind this demonstrator is meant to run **inside the client's own perimeter**: deterministic code, client-owned infrastructure and licences, read-only access first, secrets in the client's vault, outbound network blocked by default, logs without sensitive data, and human validation before distribution. Preparation and testing happen on simulated/public data; client data never needs to leave the client's environment. Anonymisation is not the default answer — by default, no data goes out at all.

## Limitations

- Simulated portfolio: prices, liquidity buckets and risk metrics are illustrative, not market-realistic.
- Concentration flags are simplified demonstrator logic (5/10/40 spirit), not a legal interpretation of UCITS diversification rules; no derivatives/global-exposure, stress-test or liquidity-management-tool modelling yet.
- DQ-004 does not yet verify the full ISIN check digit; DQ-009 uses business days without a holiday calendar.
- Exception history is rebuilt per run; a production deployment would keep run history and resolution status.
- Databricks Free Edition is for learning/non-commercial use; production would run in the client's approved environment.
- Background insight texts in the report reflect the 17 Dec 2026 demo snapshot and should be regenerated if the data changes.

## Repository layout

- `src/` — ECB collection and simulated-fund generator (Python standard library)
- `databricks/` — bronze/silver/gold/export notebooks and SQL checks
- `powerbi/` — PBIP report project, DAX measures reference, Power Query notes
- `powershell/` — run manifest with SHA-256 hashes
- `docs/` — data contracts, sources & licences, design decisions, screenshots
- `tests/` — unit tests for collection and generation
- `sample-data/` — tiny synthetic sample
- `n8n/`, `power-automate/` — optional orchestration notes

## Author & contact

Built by [Faouzi-kh](https://github.com/Faouzi-kh) — Senior Business & Data Analyst working on business process automation, BI and reporting for financial services. Please use GitHub issues on this repository for questions about the demonstrator.

Repository: https://github.com/Faouzi-kh/ucits-risk-reporting-automation

## Licence

No licence has been granted for this repository — all rights reserved by the author. The code and report design are published for demonstration and evaluation; please ask via GitHub before reusing any part of it.

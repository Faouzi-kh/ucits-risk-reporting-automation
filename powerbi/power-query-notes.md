# Power Query — minimal notes

## Guiding principle

**Transform at the source first; Power Query only complements it.**

In this project the source is Databricks: bronze is a faithful raw copy,
silver types and controls the data, gold computes the business indicators.
Power BI must not recompute NAV, allocations, concentration or VaR in
Power Query: those rules live in SQL in gold, where they are testable,
logged and explainable to an auditor.

Power Query is only used to:

1. read the typed Parquet exports through the `FolderPath` parameter;
2. keep the upstream types (date, decimal, text, boolean) intact;
3. hide technical columns (`built_at`) in the model if desired.

No merges, no grouping, no business calculation in Power Query.

## Why Parquet, not CSV

CSV carries no types: Power BI guesses, and under a French locale
decimal points can be read as text, forcing manual column-by-column
conversions. Parquet preserves DATE / DECIMAL / BOOLEAN / INT types
defined upstream, so the model refreshes cleanly in any locale.

## Percentages

Weight columns are stored as fractions (`0.4881` = 48.81 %). Apply the
Percentage display format in Power BI; never multiply by 100.

## Missing prices

Never replace a missing price with 0 or with the previous day's price.
The position is excluded from the recalculated NAV, flagged as an
exception, and explained — no price is invented.

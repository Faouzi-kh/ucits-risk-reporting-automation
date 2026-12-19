-- Phase 3 gold — contrôles de vérification
-- Catalogue Free Edition : workspace
-- À exécuter dans SQL Editor après le notebook 03_build_gold.

-- 1. Volumes attendus
SELECT 'portfolio_valuation_daily' AS table_name, COUNT(*) AS rows_loaded
FROM workspace.gold.portfolio_valuation_daily
UNION ALL SELECT 'position_valuation_daily', COUNT(*)
FROM workspace.gold.position_valuation_daily
UNION ALL SELECT 'position_valuation_latest', COUNT(*)
FROM workspace.gold.position_valuation_latest
UNION ALL SELECT 'allocation_asset_class', COUNT(*)
FROM workspace.gold.allocation_asset_class
UNION ALL SELECT 'allocation_country', COUNT(*)
FROM workspace.gold.allocation_country
UNION ALL SELECT 'allocation_currency', COUNT(*)
FROM workspace.gold.allocation_currency
UNION ALL SELECT 'top_holdings_latest', COUNT(*)
FROM workspace.gold.top_holdings_latest
UNION ALL SELECT 'issuer_concentration_latest', COUNT(*)
FROM workspace.gold.issuer_concentration_latest
UNION ALL SELECT 'liquidity_buckets_latest', COUNT(*)
FROM workspace.gold.liquidity_buckets_latest
UNION ALL SELECT 'risk_metrics_daily', COUNT(*)
FROM workspace.gold.risk_metrics_daily
UNION ALL SELECT 'exceptions_summary', COUNT(*)
FROM workspace.gold.exceptions_summary
ORDER BY table_name;

-- 2. Dernière valorisation : NAV recalculée, NAV comptable et écart
SELECT *
FROM workspace.gold.portfolio_valuation_daily
ORDER BY valuation_date DESC
LIMIT 5;

-- 3. Positions exclues de la valorisation à la dernière date
-- Attendu : prix manquant INS00001 et quantité négative INS00006.
SELECT
  valuation_date,
  instrument_id,
  instrument_name,
  quantity,
  price,
  price_currency,
  exclusion_reason,
  market_value_silver_eur
FROM workspace.gold.position_valuation_latest
WHERE NOT is_valued
ORDER BY instrument_id;

-- 4. Cohérence des allocations à la dernière date
-- weight_invested doit totaliser environ 1 ; weight_nav est inférieur à 1
-- car la trésorerie n'est pas une position investie.
SELECT 'asset_class' AS allocation, SUM(weight_nav) AS weight_nav_total,
       SUM(weight_invested) AS weight_invested_total, SUM(market_value_eur) AS mv_eur
FROM workspace.gold.allocation_asset_class
WHERE valuation_date = (SELECT MAX(valuation_date)
                        FROM workspace.gold.allocation_asset_class)
UNION ALL
SELECT 'country', SUM(weight_nav), SUM(weight_invested), SUM(market_value_eur)
FROM workspace.gold.allocation_country
WHERE valuation_date = (SELECT MAX(valuation_date)
                        FROM workspace.gold.allocation_country)
UNION ALL
SELECT 'currency', SUM(weight_nav), SUM(weight_invested), SUM(market_value_eur)
FROM workspace.gold.allocation_currency
WHERE valuation_date = (SELECT MAX(valuation_date)
                        FROM workspace.gold.allocation_currency)
UNION ALL
SELECT 'liquidity', SUM(weight_nav), SUM(weight_invested), SUM(market_value_eur)
FROM workspace.gold.liquidity_buckets_latest;

-- 5. Top 20 des positions valorisées
SELECT holding_rank, instrument_id, instrument_name, asset_class, country,
       instrument_currency, issuer_name, market_value_eur, weight_nav
FROM workspace.gold.top_holdings_latest
ORDER BY holding_rank;

-- 6. Concentration émetteur/groupe — lecture 5/10/40 simplifiée
SELECT
  MAX(issuer_weight_nav) AS max_issuer_weight_nav,
  MAX(group_weight_nav) AS max_group_weight_nav,
  SUM(CASE WHEN flag_issuer_over_5pct THEN 1 ELSE 0 END) AS issuers_over_5pct,
  SUM(CASE WHEN flag_issuer_over_10pct THEN 1 ELSE 0 END) AS issuers_over_10pct,
  SUM(CASE WHEN flag_group_over_10pct THEN 1 ELSE 0 END) AS issuer_rows_group_over_10pct,
  MAX(weight_issuers_over_10pct_total) AS weight_issuers_over_10pct_total,
  MAX(CAST(flag_simplified_40pct_breach AS INT)) AS simplified_40pct_breach
FROM workspace.gold.issuer_concentration_latest;

SELECT issuer_id, issuer_name, issuer_group, positions_valued,
       market_value_eur, issuer_weight_nav, group_weight_nav,
       flag_issuer_over_5pct, flag_issuer_over_10pct, flag_group_over_10pct
FROM workspace.gold.issuer_concentration_latest
ORDER BY issuer_weight_nav DESC
LIMIT 15;

-- 7. Liquidité à la dernière date
SELECT liquidity_bucket, positions_valued, market_value_eur,
       weight_nav, weight_invested
FROM workspace.gold.liquidity_buckets_latest
ORDER BY CASE liquidity_bucket
  WHEN '1D' THEN 1 WHEN '2-5D' THEN 2 WHEN '6-20D' THEN 3 ELSE 4 END;

-- 8. Dernières métriques de risque
SELECT *
FROM workspace.gold.risk_metrics_daily
ORDER BY valuation_date DESC
LIMIT 5;

-- 9. Exceptions par règle, vue gold
SELECT *
FROM workspace.gold.exceptions_summary
ORDER BY rule_id, severity;

-- 10. Réconciliation positions valorisées vs valorisation quotidienne
SELECT
  v.valuation_date,
  v.positions_valued,
  COUNT(p.instrument_id) AS valued_rows_in_position_table,
  v.invested_market_value_eur,
  SUM(p.market_value_eur) AS sum_position_market_value_eur,
  v.invested_market_value_eur - SUM(p.market_value_eur) AS difference_eur
FROM workspace.gold.portfolio_valuation_daily v
JOIN workspace.gold.position_valuation_daily p
  ON p.valuation_date = v.valuation_date
 AND p.fund_id = v.fund_id
 AND p.is_valued
WHERE v.valuation_date = (SELECT MAX(valuation_date)
                          FROM workspace.gold.portfolio_valuation_daily)
GROUP BY v.valuation_date, v.positions_valued, v.invested_market_value_eur;

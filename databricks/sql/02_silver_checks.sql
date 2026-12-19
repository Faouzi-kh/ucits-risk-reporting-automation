-- Phase 2 silver — contrôles de vérification
-- Catalogue Free Edition : workspace
-- À exécuter dans SQL Editor après le notebook 02_build_silver.

-- 1. Volumes attendus
SELECT 'dim_issuer' AS table_name, COUNT(*) AS rows_loaded FROM workspace.silver.dim_issuer
UNION ALL SELECT 'dim_instrument', COUNT(*) FROM workspace.silver.dim_instrument
UNION ALL SELECT 'fact_positions', COUNT(*) FROM workspace.silver.fact_positions
UNION ALL SELECT 'fact_prices', COUNT(*) FROM workspace.silver.fact_prices
UNION ALL SELECT 'fact_accounting', COUNT(*) FROM workspace.silver.fact_accounting
UNION ALL SELECT 'fact_transactions', COUNT(*) FROM workspace.silver.fact_transactions
UNION ALL SELECT 'ecb_fx', COUNT(*) FROM workspace.silver.ecb_fx
UNION ALL SELECT 'ecb_rates', COUNT(*) FROM workspace.silver.ecb_rates
UNION ALL SELECT 'data_quality_exceptions', COUNT(*) FROM workspace.audit.data_quality_exceptions
ORDER BY table_name;

-- 2. Le dédoublonnage silver doit laisser zéro doublon de clé positions
SELECT valuation_date, fund_id, instrument_id, COUNT(*) AS occurrences
FROM workspace.silver.fact_positions
GROUP BY valuation_date, fund_id, instrument_id
HAVING COUNT(*) > 1
ORDER BY valuation_date DESC;

-- 3. Exceptions par règle
SELECT rule_id, severity, COUNT(*) AS exceptions
FROM workspace.audit.data_quality_exceptions
GROUP BY rule_id, severity
ORDER BY rule_id;

-- 4. Détail des exceptions, plus récentes d'abord
SELECT
  rule_id,
  severity,
  valuation_date,
  instrument_id,
  field,
  observed_value,
  expected,
  action,
  detected_at
FROM workspace.audit.data_quality_exceptions
ORDER BY valuation_date DESC, rule_id, instrument_id;

-- 5. Vérifier que les anomalies ne sont pas corrigées silencieusement en silver
SELECT valuation_date, instrument_id, isin, quantity, price, price_currency,
       market_value_eur, accounting_market_value_eur
FROM workspace.silver.fact_positions
WHERE valuation_date = DATE '2026-12-17'
  AND instrument_id IN ('INS00001', 'INS00002', 'INS00003', 'INS00004', 'INS00005', 'INS00006', 'INS00007')
ORDER BY instrument_id;

-- 6. Types silver des positions
DESCRIBE TABLE workspace.silver.fact_positions;

-- 7. Derniers taux BCE chargés
SELECT observation_date, series_code, value, unit, source_name, is_simulated
FROM workspace.silver.ecb_fx
QUALIFY ROW_NUMBER() OVER (PARTITION BY series_code ORDER BY observation_date DESC) = 1
ORDER BY series_code;

-- 8. Cohérence comptable globale à la dernière date
SELECT
  p.valuation_date,
  COUNT(*) AS positions,
  SUM(p.market_value_eur) AS positions_market_value_eur,
  a.cash_eur,
  a.liabilities_eur,
  a.nav_accounting_eur,
  SUM(p.market_value_eur) + a.cash_eur - a.liabilities_eur - a.nav_accounting_eur AS nav_difference_eur
FROM workspace.silver.fact_positions p
JOIN workspace.silver.fact_accounting a
  ON a.valuation_date = p.valuation_date
 AND a.fund_id = p.fund_id
WHERE p.valuation_date = (SELECT MAX(valuation_date) FROM workspace.silver.fact_positions)
GROUP BY p.valuation_date, a.cash_eur, a.liabilities_eur, a.nav_accounting_eur;

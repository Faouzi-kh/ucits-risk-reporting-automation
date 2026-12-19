-- Remplacer workspace par le catalogue réel. Bronze reste en texte fidèle à la source.
SELECT 'positions' AS dataset, COUNT(*) AS rows_loaded FROM workspace.bronze.bronze_positions
UNION ALL SELECT 'prices', COUNT(*) FROM workspace.bronze.bronze_prices
UNION ALL SELECT 'ecb_fx', COUNT(*) FROM workspace.bronze.bronze_ecb_fx;

-- DQ-003 doublons de clé métier sur la dernière date
SELECT valuation_date, fund_id, instrument_id, COUNT(*) AS occurrences
FROM workspace.bronze.bronze_positions
GROUP BY valuation_date, fund_id, instrument_id
HAVING COUNT(*) > 1
ORDER BY valuation_date DESC;

-- DQ-008 prix manquant / DQ-006 quantité négative
SELECT valuation_date, instrument_id, quantity, price, price_currency
FROM workspace.bronze.bronze_positions
WHERE price IS NULL OR TRIM(price) = '' OR CAST(quantity AS DOUBLE) < 0
ORDER BY valuation_date DESC;

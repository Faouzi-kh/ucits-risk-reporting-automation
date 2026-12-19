# Databricks notebook source
# MAGIC %md
# MAGIC # 02 — Construction silver et exceptions qualité
# MAGIC
# MAGIC Données de démonstration uniquement : fonds simulé et données publiques BCE.
# MAGIC
# MAGIC **Principe simple**
# MAGIC - Bronze = copie fidèle des fichiers reçus, en texte.
# MAGIC - Silver = mêmes données, mais typées proprement : dates en `DATE`, montants et quantités en `DECIMAL`, indicateurs en `BOOLEAN`.
# MAGIC - On ne corrige jamais silencieusement une anomalie métier.
# MAGIC - Le seul nettoyage structurel est le dédoublonnage des positions : une ligne est conservée, l'autre est signalée dans les exceptions.
# MAGIC - Prix manquant, quantité négative, devise invalide, ISIN incohérent, prix périmé, variation anormale et écart comptable restent visibles et sont journalisés dans `audit.data_quality_exceptions`.
# MAGIC
# MAGIC Toutes les requêtes sont idempotentes : relancer le notebook reconstruit les mêmes tables avec `CREATE OR REPLACE TABLE`.

# COMMAND ----------
CATALOG = "workspace"
BRONZE = f"{CATALOG}.bronze"
SILVER = f"{CATALOG}.silver"
AUDIT = f"{CATALOG}.audit"

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SILVER}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {AUDIT}")
print(f"Bronze : {BRONZE}")
print(f"Silver : {SILVER}")
print(f"Audit  : {AUDIT}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Référentiels typés
# MAGIC
# MAGIC `DECIMAL` est utilisé pour les montants, quantités et taux afin d'éviter les arrondis binaires de `DOUBLE`.
# MAGIC Les champs vides deviennent `NULL`, sans inventer de valeur.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {SILVER}.dim_issuer AS
SELECT
  issuer_id,
  issuer_name,
  issuer_group,
  country,
  sector,
  issuer_type,
  CAST(is_simulated AS BOOLEAN) AS is_simulated,
  data_origin,
  _source_file,
  _ingested_at
FROM {BRONZE}.bronze_dim_issuer
QUALIFY ROW_NUMBER() OVER (PARTITION BY issuer_id ORDER BY _ingested_at DESC) = 1
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {SILVER}.dim_instrument AS
SELECT
  instrument_id,
  isin,
  ticker,
  instrument_name,
  asset_class,
  instrument_type,
  issuer_id,
  country,
  currency,
  cfi_code,
  CAST(NULLIF(maturity_date, '') AS DATE) AS maturity_date,
  CAST(NULLIF(coupon_rate, '') AS DECIMAL(9,4)) AS coupon_rate,
  rating_demo,
  liquidity_bucket,
  CAST(eligible_ucits_flag AS BOOLEAN) AS eligible_ucits_flag,
  CAST(is_simulated AS BOOLEAN) AS is_simulated,
  data_origin,
  source_name,
  licence,
  _source_file,
  _ingested_at
FROM {BRONZE}.bronze_dim_instrument
QUALIFY ROW_NUMBER() OVER (PARTITION BY instrument_id ORDER BY _ingested_at DESC) = 1
""")
print("dim_issuer et dim_instrument créées")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Données publiques BCE typées
# MAGIC
# MAGIC Les taux BCE restent des taux de référence informatifs, avec source et licence conservées ligne par ligne.

# COMMAND ----------
for bronze_table, silver_table in [
    ("bronze_ecb_fx", "ecb_fx"),
    ("bronze_ecb_rates", "ecb_rates"),
]:
    spark.sql(f"""
    CREATE OR REPLACE TABLE {SILVER}.{silver_table} AS
    SELECT
      CAST(observation_date AS DATE) AS observation_date,
      series_code,
      series_name,
      CAST(value AS DECIMAL(18,6)) AS value,
      unit,
      source_name,
      source_url,
      licence,
      CAST(extracted_at AS DATE) AS extracted_at,
      CAST(is_simulated AS BOOLEAN) AS is_simulated,
      data_origin,
      _source_file,
      _ingested_at
    FROM {BRONZE}.{bronze_table}
    QUALIFY ROW_NUMBER() OVER (
      PARTITION BY observation_date, series_code
      ORDER BY _ingested_at DESC
    ) = 1
    """)
    print(f"{silver_table} créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Positions typées et dédoublonnées
# MAGIC
# MAGIC Clé métier : `valuation_date + fund_id + instrument_id`.
# MAGIC Si la même clé apparaît plusieurs fois, une seule ligne entre en silver.
# MAGIC Le doublon n'est pas perdu : la règle DQ-003 le journalise plus bas.
# MAGIC
# MAGIC En revanche, un prix manquant reste `NULL`, une quantité négative reste négative,
# MAGIC une devise invalide et un ISIN incohérent restent tels quels. Silver ne maquille pas les problèmes.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {SILVER}.fact_positions AS
SELECT
  CAST(valuation_date AS DATE) AS valuation_date,
  fund_id,
  instrument_id,
  isin,
  CAST(quantity AS DECIMAL(18,4)) AS quantity,
  CAST(NULLIF(price, '') AS DECIMAL(18,4)) AS price,
  price_currency,
  CAST(fx_rate_foreign_per_eur AS DECIMAL(18,6)) AS fx_rate_foreign_per_eur,
  CAST(market_value_eur AS DECIMAL(18,2)) AS market_value_eur,
  CAST(accounting_market_value_eur AS DECIMAL(18,2)) AS accounting_market_value_eur,
  CAST(is_simulated AS BOOLEAN) AS is_simulated,
  data_origin,
  _source_file,
  _ingested_at
FROM {BRONZE}.bronze_positions
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY valuation_date, fund_id, instrument_id
  ORDER BY _ingested_at DESC
) = 1
""")
print("fact_positions créée, doublons structurels retirés et tracés par DQ-003")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 4. Prix, comptabilité et transactions typés

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {SILVER}.fact_prices AS
SELECT
  CAST(price_date AS DATE) AS price_date,
  instrument_id,
  isin,
  ticker,
  CAST(close AS DECIMAL(18,4)) AS close,
  currency,
  source_name,
  CAST(is_simulated AS BOOLEAN) AS is_simulated,
  data_origin,
  _source_file,
  _ingested_at
FROM {BRONZE}.bronze_prices
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY price_date, instrument_id
  ORDER BY _ingested_at DESC
) = 1
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {SILVER}.fact_accounting AS
SELECT
  CAST(valuation_date AS DATE) AS valuation_date,
  fund_id,
  CAST(total_assets_eur AS DECIMAL(18,2)) AS total_assets_eur,
  CAST(cash_eur AS DECIMAL(18,2)) AS cash_eur,
  CAST(liabilities_eur AS DECIMAL(18,2)) AS liabilities_eur,
  CAST(nav_accounting_eur AS DECIMAL(18,2)) AS nav_accounting_eur,
  CAST(shares_outstanding AS DECIMAL(18,4)) AS shares_outstanding,
  CAST(is_simulated AS BOOLEAN) AS is_simulated,
  data_origin,
  _source_file,
  _ingested_at
FROM {BRONZE}.bronze_accounting
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY valuation_date, fund_id
  ORDER BY _ingested_at DESC
) = 1
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {SILVER}.fact_transactions AS
SELECT
  transaction_id,
  CAST(trade_date AS DATE) AS trade_date,
  CAST(settlement_date AS DATE) AS settlement_date,
  fund_id,
  instrument_id,
  side,
  CAST(quantity AS DECIMAL(18,4)) AS quantity,
  CAST(price AS DECIMAL(18,4)) AS price,
  currency,
  counterparty_id,
  status,
  CAST(is_simulated AS BOOLEAN) AS is_simulated,
  data_origin,
  _source_file,
  _ingested_at
FROM {BRONZE}.bronze_transactions
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY transaction_id
  ORDER BY _ingested_at DESC
) = 1
""")
print("fact_prices, fact_accounting et fact_transactions créées")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 5. Exceptions qualité et réconciliation
# MAGIC
# MAGIC Chaque anomalie devient une ligne d'audit explicable :
# MAGIC règle, sévérité, date, instrument, champ, valeur observée, attendu, action et heure de détection.
# MAGIC
# MAGIC Règles implémentées :
# MAGIC - DQ-003 : doublon de position
# MAGIC - DQ-004 : ISIN au format invalide ou incohérent avec le référentiel
# MAGIC - DQ-006 : quantité négative
# MAGIC - DQ-007 : devise hors référentiel du démonstrateur
# MAGIC - DQ-008 : prix manquant
# MAGIC - DQ-009 : dernier prix disponible vieux de plus de 5 jours ouvrés, ou absent
# MAGIC - DQ-010 : variation de prix supérieure à 20 % par rapport à la valorisation précédente
# MAGIC - REC-001 : écart supérieur à 0,5 % entre valeur de marché et valeur comptable

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {AUDIT}.data_quality_exceptions AS

-- DQ-003 : doublon détecté dans bronze, avant dédoublonnage silver
SELECT
  'DQ-003' AS rule_id,
  'MAJOR' AS severity,
  CAST(valuation_date AS DATE) AS valuation_date,
  instrument_id,
  'position_row' AS field,
  CAST(COUNT(*) AS STRING) AS observed_value,
  '1 ligne par date, fonds et instrument' AS expected,
  'Une ligne conservée en silver ; doublon à confirmer à la source' AS action,
  CURRENT_TIMESTAMP() AS detected_at
FROM {BRONZE}.bronze_positions
GROUP BY valuation_date, fund_id, instrument_id
HAVING COUNT(*) > 1

UNION ALL

-- DQ-004 : format ISIN ou cohérence avec le référentiel instrument
SELECT
  'DQ-004', 'MAJOR', p.valuation_date, p.instrument_id, 'isin',
  p.isin,
  CONCAT('ISIN du référentiel : ', COALESCE(i.isin, 'instrument absent')),
  'Ne pas corriger automatiquement ; vérifier le référentiel et la source positions',
  CURRENT_TIMESTAMP()
FROM {SILVER}.fact_positions p
LEFT JOIN {SILVER}.dim_instrument i
  ON i.instrument_id = p.instrument_id
WHERE p.isin IS NULL
   OR NOT p.isin RLIKE '^[A-Z]{{2}}[A-Z0-9]{{9}}[0-9]$'
   OR i.instrument_id IS NULL
   OR p.isin <> i.isin

UNION ALL

-- DQ-006 : quantité négative
SELECT
  'DQ-006', 'MAJOR', valuation_date, instrument_id, 'quantity',
  CAST(quantity AS STRING),
  'Quantité >= 0 pour ce démonstrateur long-only',
  'Ligne conservée telle quelle ; validation métier requise',
  CURRENT_TIMESTAMP()
FROM {SILVER}.fact_positions
WHERE quantity < 0

UNION ALL

-- DQ-007 : devise invalide pour le périmètre du démonstrateur
SELECT
  'DQ-007', 'MAJOR', valuation_date, instrument_id, 'price_currency',
  price_currency,
  'EUR, USD, GBP, CHF ou JPY',
  'Ligne conservée telle quelle ; vérifier la devise de cotation',
  CURRENT_TIMESTAMP()
FROM {SILVER}.fact_positions
WHERE price_currency NOT IN ('EUR', 'USD', 'GBP', 'CHF', 'JPY')

UNION ALL

-- DQ-008 : prix manquant
SELECT
  'DQ-008', 'MAJOR', valuation_date, instrument_id, 'price',
  CAST(price AS STRING),
  'Prix de valorisation présent',
  'Aucun prix inventé ; position à exclure ou à revaloriser après validation',
  CURRENT_TIMESTAMP()
FROM {SILVER}.fact_positions
WHERE price IS NULL

UNION ALL

-- DQ-009 : prix périmé de plus de 5 jours ouvrés ou aucun prix disponible
SELECT
  'DQ-009', 'MAJOR', x.valuation_date, x.instrument_id, 'price_date',
  CAST(x.latest_price_date AS STRING),
  'Dernier prix vieux de 5 jours ouvrés maximum',
  'Vérifier la source prix ; ne pas valoriser silencieusement avec un prix ancien',
  CURRENT_TIMESTAMP()
FROM (
  SELECT
    p.valuation_date,
    p.instrument_id,
    MAX(pr.price_date) AS latest_price_date
  FROM {SILVER}.fact_positions p
  LEFT JOIN {SILVER}.fact_prices pr
    ON pr.instrument_id = p.instrument_id
   AND pr.price_date <= p.valuation_date
  GROUP BY p.valuation_date, p.instrument_id
) x
WHERE x.latest_price_date IS NULL
   OR SIZE(FILTER(
        SEQUENCE(DATE_ADD(x.latest_price_date, 1), x.valuation_date),
        d -> WEEKDAY(d) BETWEEN 0 AND 4
      )) > 5

UNION ALL

-- DQ-010 : variation de prix supérieure à 20 % vs valorisation précédente
SELECT
  'DQ-010', 'MAJOR', valuation_date, instrument_id, 'price',
  CONCAT(CAST(previous_price AS STRING), ' -> ', CAST(price AS STRING)),
  'Variation absolue <= 20 % ou événement documenté',
  'Contrôler corporate action, devise, facteur de prix et source avant diffusion',
  CURRENT_TIMESTAMP()
FROM (
  SELECT
    valuation_date,
    instrument_id,
    price,
    LAG(price) OVER (
      PARTITION BY fund_id, instrument_id
      ORDER BY valuation_date
    ) AS previous_price
  FROM {SILVER}.fact_positions
) x
WHERE price IS NOT NULL
  AND previous_price IS NOT NULL
  AND previous_price <> 0
  AND ABS(price / previous_price - 1) > 0.20

UNION ALL

-- REC-001 : écart valeur de marché vs comptabilité supérieur à 0,5 %
SELECT
  'REC-001', 'CRITICAL', valuation_date, instrument_id,
  'accounting_market_value_eur',
  CONCAT(
    'market=', CAST(market_value_eur AS STRING),
    ' ; accounting=', CAST(accounting_market_value_eur AS STRING)
  ),
  'Écart absolu <= 0,5 %',
  'Bloquer la diffusion du rapport jusqu à explication et validation',
  CURRENT_TIMESTAMP()
FROM {SILVER}.fact_positions
WHERE accounting_market_value_eur <> 0
  AND ABS(market_value_eur - accounting_market_value_eur)
      / ABS(accounting_market_value_eur) > 0.005
""")
print("audit.data_quality_exceptions créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 6. Résumé de contrôle
# MAGIC
# MAGIC Résultats attendus avec le jeu de démonstration actuel :
# MAGIC - positions silver : 57 200, soit 57 201 lignes bronze moins 1 doublon ;
# MAGIC - prix : 57 192 ; comptabilité : 260 ; transactions : 624 ;
# MAGIC - instruments : 220 ; émetteurs : 74 ;
# MAGIC - BCE FX : 1 036 ; BCE taux : 1 113 ;
# MAGIC - exceptions : 10 au total, dont DQ-009 trois fois car le prix périmé dépasse le seuil sur trois dates de valorisation.

# COMMAND ----------
display(spark.sql(f"""
SELECT 'dim_issuer' AS table_name, COUNT(*) AS rows_loaded FROM {SILVER}.dim_issuer
UNION ALL SELECT 'dim_instrument', COUNT(*) FROM {SILVER}.dim_instrument
UNION ALL SELECT 'fact_positions', COUNT(*) FROM {SILVER}.fact_positions
UNION ALL SELECT 'fact_prices', COUNT(*) FROM {SILVER}.fact_prices
UNION ALL SELECT 'fact_accounting', COUNT(*) FROM {SILVER}.fact_accounting
UNION ALL SELECT 'fact_transactions', COUNT(*) FROM {SILVER}.fact_transactions
UNION ALL SELECT 'ecb_fx', COUNT(*) FROM {SILVER}.ecb_fx
UNION ALL SELECT 'ecb_rates', COUNT(*) FROM {SILVER}.ecb_rates
UNION ALL SELECT 'data_quality_exceptions', COUNT(*) FROM {AUDIT}.data_quality_exceptions
ORDER BY table_name
"""))

# COMMAND ----------
display(spark.sql(f"""
SELECT rule_id, severity, COUNT(*) AS exceptions
FROM {AUDIT}.data_quality_exceptions
GROUP BY rule_id, severity
ORDER BY rule_id
"""))

# COMMAND ----------
display(spark.sql(f"""
SELECT *
FROM {AUDIT}.data_quality_exceptions
ORDER BY valuation_date DESC, rule_id, instrument_id
"""))

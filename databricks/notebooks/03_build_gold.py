# Databricks notebook source
# MAGIC %md
# MAGIC # 03 — Construction gold : valorisation, allocations et risque
# MAGIC
# MAGIC Données de démonstration uniquement : fonds simulé et données publiques BCE.
# MAGIC
# MAGIC **Principe simple**
# MAGIC - Silver contient les données typées, anomalies visibles.
# MAGIC - Gold contient les tables prêtes pour Power BI, les rapports et les contrôles de gestion.
# MAGIC - Une position sans prix ou avec une quantité négative n'est jamais valorisée avec un prix inventé.
# MAGIC   Elle est exclue de la valorisation gold et comptée comme non valorisée.
# MAGIC - La valeur de marché silver `market_value_eur` est réutilisée pour les positions valorisables,
# MAGIC   car elle est déjà calculée à la source avec quantité, prix et change. Gold contrôle la cohérence
# MAGIC   globale par l'écart entre NAV recalculée et NAV comptable, au lieu de recalculer silencieusement
# MAGIC   chaque ligne avec une autre convention.
# MAGIC - Les flags 5/10/40 sont une lecture simplifiée de démonstrateur, pas une certification réglementaire.
# MAGIC
# MAGIC Toutes les requêtes sont idempotentes : relancer le notebook reconstruit les mêmes tables
# MAGIC avec `CREATE OR REPLACE TABLE`.

# COMMAND ----------
CATALOG = "workspace"
SILVER = f"{CATALOG}.silver"
GOLD = f"{CATALOG}.gold"
AUDIT = f"{CATALOG}.audit"

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {GOLD}")
print(f"Silver : {SILVER}")
print(f"Gold   : {GOLD}")
print(f"Audit  : {AUDIT}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Valorisation quotidienne du portefeuille
# MAGIC
# MAGIC NAV recalculée = somme des positions valorisables + trésorerie - passifs.
# MAGIC Positions valorisables : prix présent et quantité supérieure ou égale à zéro.
# MAGIC L'écart avec la NAV comptable est conservé : il rend visibles les anomalies
# MAGIC au lieu de les absorber dans un chiffre unique.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.portfolio_valuation_daily AS
WITH position_agg AS (
  SELECT
    valuation_date,
    fund_id,
    COUNT(*) AS positions_total,
    SUM(CASE WHEN price IS NOT NULL AND quantity >= 0 THEN 1 ELSE 0 END)
      AS positions_valued,
    SUM(CASE WHEN price IS NULL OR quantity < 0 THEN 1 ELSE 0 END)
      AS positions_unvalued,
    SUM(CASE WHEN price IS NULL THEN 1 ELSE 0 END) AS positions_missing_price,
    SUM(CASE WHEN quantity < 0 THEN 1 ELSE 0 END) AS positions_negative_quantity,
    SUM(CASE WHEN price IS NOT NULL AND quantity >= 0
             THEN market_value_eur ELSE 0 END) AS invested_market_value_eur,
    SUM(CASE WHEN price IS NOT NULL AND quantity >= 0
             THEN accounting_market_value_eur ELSE 0 END)
      AS invested_accounting_value_eur
  FROM {SILVER}.fact_positions
  GROUP BY valuation_date, fund_id
)
SELECT
  p.valuation_date,
  p.fund_id,
  p.positions_total,
  p.positions_valued,
  p.positions_unvalued,
  p.positions_missing_price,
  p.positions_negative_quantity,
  CAST(p.invested_market_value_eur AS DECIMAL(18,2)) AS invested_market_value_eur,
  CAST(p.invested_accounting_value_eur AS DECIMAL(18,2))
    AS invested_accounting_value_eur,
  a.cash_eur,
  a.liabilities_eur,
  CAST(p.invested_market_value_eur + a.cash_eur - a.liabilities_eur AS DECIMAL(18,2))
    AS nav_recalculated_eur,
  a.nav_accounting_eur,
  CAST(p.invested_market_value_eur + a.cash_eur - a.liabilities_eur
       - a.nav_accounting_eur AS DECIMAL(18,2)) AS nav_gap_eur,
  CAST((p.invested_market_value_eur + a.cash_eur - a.liabilities_eur
        - a.nav_accounting_eur) / NULLIF(a.nav_accounting_eur, 0) AS DOUBLE)
    AS nav_gap_pct,
  CAST(a.cash_eur / NULLIF(
    p.invested_market_value_eur + a.cash_eur - a.liabilities_eur, 0) AS DOUBLE)
    AS cash_weight_nav,
  a.shares_outstanding,
  CAST((p.invested_market_value_eur + a.cash_eur - a.liabilities_eur)
       / NULLIF(a.shares_outstanding, 0) AS DECIMAL(18,4)) AS nav_per_share_recalculated,
  CAST(a.nav_accounting_eur / NULLIF(a.shares_outstanding, 0) AS DECIMAL(18,4))
    AS nav_per_share_accounting,
  CURRENT_TIMESTAMP() AS built_at
FROM position_agg p
JOIN {SILVER}.fact_accounting a
  ON a.valuation_date = p.valuation_date
 AND a.fund_id = p.fund_id
""")
print("portfolio_valuation_daily créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. Positions enrichies, valorisées ou explicitement exclues
# MAGIC
# MAGIC Chaque ligne silver reste présente. `is_valued` dit si elle entre dans la NAV gold.
# MAGIC `exclusion_reason` explique pourquoi une ligne n'y entre pas.
# MAGIC Le poids est calculé par rapport à la NAV recalculée du même jour.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.position_valuation_daily AS
SELECT
  p.valuation_date,
  p.fund_id,
  p.instrument_id,
  p.isin AS position_isin,
  i.isin AS referential_isin,
  i.ticker,
  i.instrument_name,
  i.asset_class,
  i.instrument_type,
  i.country,
  i.currency AS instrument_currency,
  p.price_currency,
  i.issuer_id,
  iss.issuer_name,
  iss.issuer_group,
  iss.sector,
  iss.issuer_type,
  i.rating_demo,
  i.liquidity_bucket,
  i.maturity_date,
  p.quantity,
  p.price,
  p.fx_rate_foreign_per_eur,
  CASE WHEN p.price IS NOT NULL AND p.quantity >= 0 THEN TRUE ELSE FALSE END
    AS is_valued,
  CASE
    WHEN p.price IS NULL THEN 'Prix manquant'
    WHEN p.quantity < 0 THEN 'Quantité négative'
    ELSE NULL
  END AS exclusion_reason,
  CASE WHEN p.price IS NOT NULL AND p.quantity >= 0
       THEN p.market_value_eur ELSE NULL END AS market_value_eur,
  p.market_value_eur AS market_value_silver_eur,
  p.accounting_market_value_eur,
  CAST(CASE WHEN p.price IS NOT NULL AND p.quantity >= 0
            THEN p.market_value_eur / NULLIF(v.nav_recalculated_eur, 0)
            ELSE NULL END AS DOUBLE) AS weight_nav,
  v.nav_recalculated_eur,
  v.nav_accounting_eur,
  CURRENT_TIMESTAMP() AS built_at
FROM {SILVER}.fact_positions p
LEFT JOIN {SILVER}.dim_instrument i
  ON i.instrument_id = p.instrument_id
LEFT JOIN {SILVER}.dim_issuer iss
  ON iss.issuer_id = i.issuer_id
JOIN {GOLD}.portfolio_valuation_daily v
  ON v.valuation_date = p.valuation_date
 AND v.fund_id = p.fund_id
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.position_valuation_latest AS
SELECT *
FROM {GOLD}.position_valuation_daily
WHERE valuation_date = (SELECT MAX(valuation_date)
                        FROM {GOLD}.position_valuation_daily)
""")
print("position_valuation_daily et position_valuation_latest créées")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Allocations quotidiennes
# MAGIC
# MAGIC Trois lectures du même portefeuille valorisable : classe d'actifs, pays et devise
# MAGIC de l'instrument. Deux poids sont fournis : par rapport à la NAV recalculée
# MAGIC (la trésorerie explique l'écart à 100 %) et par rapport au portefeuille investi.

# COMMAND ----------
for table, dimension in [
    ("allocation_asset_class", "asset_class"),
    ("allocation_country", "country"),
    ("allocation_currency", "instrument_currency"),
]:
    spark.sql(f"""
    CREATE OR REPLACE TABLE {GOLD}.{table} AS
    SELECT
      valuation_date,
      fund_id,
      {dimension} AS {dimension},
      COUNT(*) AS positions_valued,
      CAST(SUM(market_value_eur) AS DECIMAL(18,2)) AS market_value_eur,
      CAST(SUM(market_value_eur) / NULLIF(MAX(nav_recalculated_eur), 0) AS DOUBLE)
        AS weight_nav,
      CAST(SUM(market_value_eur) / NULLIF(SUM(SUM(market_value_eur)) OVER (
        PARTITION BY valuation_date, fund_id), 0) AS DOUBLE) AS weight_invested,
      MAX(nav_recalculated_eur) AS nav_recalculated_eur,
      CURRENT_TIMESTAMP() AS built_at
    FROM {GOLD}.position_valuation_daily
    WHERE is_valued
    GROUP BY valuation_date, fund_id, {dimension}
    """)
    print(f"{table} créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 4. Plus grosses lignes à la dernière date
# MAGIC
# MAGIC Top 20 des positions valorisées, avec rang et poids NAV.
# MAGIC Les positions exclues n'y figurent pas : elles sont dans les exceptions.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.top_holdings_latest AS
SELECT
  valuation_date,
  fund_id,
  ROW_NUMBER() OVER (ORDER BY market_value_eur DESC) AS holding_rank,
  instrument_id,
  referential_isin AS isin,
  ticker,
  instrument_name,
  asset_class,
  country,
  instrument_currency,
  issuer_id,
  issuer_name,
  issuer_group,
  quantity,
  price,
  price_currency,
  market_value_eur,
  weight_nav,
  nav_recalculated_eur,
  CURRENT_TIMESTAMP() AS built_at
FROM {GOLD}.position_valuation_latest
WHERE is_valued
QUALIFY ROW_NUMBER() OVER (ORDER BY market_value_eur DESC) <= 20
""")
print("top_holdings_latest créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 5. Concentration émetteur et groupe — lecture 5/10/40 simplifiée
# MAGIC
# MAGIC **Démonstrateur uniquement, pas une certification CSSF/UCITS.**
# MAGIC - `flag_issuer_over_5pct` : émetteur au-dessus de 5 % de la NAV recalculée.
# MAGIC - `flag_issuer_over_10pct` : émetteur au-dessus de 10 %.
# MAGIC - `flag_group_over_10pct` : groupe émetteur au-dessus de 10 %.
# MAGIC - `weight_issuers_over_10pct_total` : somme des poids des émetteurs au-dessus de 10 %,
# MAGIC   à comparer au seuil simplifié de 40 %.
# MAGIC
# MAGIC Un vrai contrôle UCITS exige notamment le périmètre juridique exact, les dérivés,
# MAGIC les dépôts, les expositions indirectes et les règles de regroupement applicables.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.issuer_concentration_latest AS
WITH issuer_agg AS (
  SELECT
    valuation_date,
    fund_id,
    issuer_id,
    MAX(issuer_name) AS issuer_name,
    MAX(issuer_group) AS issuer_group,
    MAX(sector) AS sector,
    MAX(issuer_type) AS issuer_type,
    COUNT(*) AS positions_valued,
    SUM(market_value_eur) AS market_value_eur,
    MAX(nav_recalculated_eur) AS nav_recalculated_eur
  FROM {GOLD}.position_valuation_latest
  WHERE is_valued
  GROUP BY valuation_date, fund_id, issuer_id
),
group_agg AS (
  SELECT
    valuation_date,
    fund_id,
    issuer_group,
    SUM(market_value_eur) AS group_market_value_eur
  FROM issuer_agg
  GROUP BY valuation_date, fund_id, issuer_group
),
weighted AS (
  SELECT
    i.*,
    g.group_market_value_eur,
    CAST(i.market_value_eur / NULLIF(i.nav_recalculated_eur, 0) AS DOUBLE)
      AS issuer_weight_nav,
    CAST(g.group_market_value_eur / NULLIF(i.nav_recalculated_eur, 0) AS DOUBLE)
      AS group_weight_nav
  FROM issuer_agg i
  JOIN group_agg g
    ON g.valuation_date = i.valuation_date
   AND g.fund_id = i.fund_id
   AND g.issuer_group = i.issuer_group
)
SELECT
  valuation_date,
  fund_id,
  issuer_id,
  issuer_name,
  issuer_group,
  sector,
  issuer_type,
  positions_valued,
  CAST(market_value_eur AS DECIMAL(18,2)) AS market_value_eur,
  CAST(group_market_value_eur AS DECIMAL(18,2)) AS group_market_value_eur,
  nav_recalculated_eur,
  issuer_weight_nav,
  group_weight_nav,
  issuer_weight_nav > 0.05 AS flag_issuer_over_5pct,
  issuer_weight_nav > 0.10 AS flag_issuer_over_10pct,
  group_weight_nav > 0.10 AS flag_group_over_10pct,
  CAST(SUM(CASE WHEN issuer_weight_nav > 0.10 THEN issuer_weight_nav ELSE 0 END)
       OVER (PARTITION BY valuation_date, fund_id) AS DOUBLE)
    AS weight_issuers_over_10pct_total,
  SUM(CASE WHEN issuer_weight_nav > 0.10 THEN issuer_weight_nav ELSE 0 END)
    OVER (PARTITION BY valuation_date, fund_id) > 0.40
    AS flag_simplified_40pct_breach,
  'Lecture 5/10/40 simplifiée - démonstrateur, pas une certification réglementaire'
    AS methodology_note,
  CURRENT_TIMESTAMP() AS built_at
FROM weighted
""")
print("issuer_concentration_latest créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 6. Liquidité à la dernière date
# MAGIC
# MAGIC Répartition par horizon de liquidité du référentiel simulé :
# MAGIC `1D`, `2-5D`, `6-20D`, `>20D`. C'est une classification de démonstration,
# MAGIC pas un stress test de liquidité réglementaire.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.liquidity_buckets_latest AS
SELECT
  valuation_date,
  fund_id,
  liquidity_bucket,
  COUNT(*) AS positions_valued,
  CAST(SUM(market_value_eur) AS DECIMAL(18,2)) AS market_value_eur,
  CAST(SUM(market_value_eur) / NULLIF(MAX(nav_recalculated_eur), 0) AS DOUBLE)
    AS weight_nav,
  CAST(SUM(market_value_eur) / NULLIF(SUM(SUM(market_value_eur)) OVER (
    PARTITION BY valuation_date, fund_id), 0) AS DOUBLE) AS weight_invested,
  MAX(nav_recalculated_eur) AS nav_recalculated_eur,
  CURRENT_TIMESTAMP() AS built_at
FROM {GOLD}.position_valuation_latest
WHERE is_valued
GROUP BY valuation_date, fund_id, liquidity_bucket
""")
print("liquidity_buckets_latest créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 7. Métriques de risque quotidiennes
# MAGIC
# MAGIC La série de performance utilisée est la NAV comptable, car c'est la série NAV
# MAGIC de référence du démonstrateur. L'écart de valorisation gold reste suivi séparément
# MAGIC dans `portfolio_valuation_daily` : les anomalies de la dernière date ne doivent pas
# MAGIC être confondues avec une performance de marché.
# MAGIC
# MAGIC - Rendement quotidien : NAV du jour / NAV de la veille - 1.
# MAGIC - Volatilité annualisée : écart-type des rendements disponibles, fenêtre maximale
# MAGIC   de 260 rendements, multiplié par racine de 260.
# MAGIC - Drawdown : NAV / plus haut historique à date - 1 ; max drawdown = minimum à date.
# MAGIC - VaR historique : perte correspondant aux percentiles 5 % et 1 % des rendements
# MAGIC   observés jusqu'à la date. Approximation statistique de démonstration,
# MAGIC   pas un modèle de risque réglementaire validé.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.risk_metrics_daily AS
WITH nav_series AS (
  SELECT
    valuation_date,
    fund_id,
    nav_accounting_eur,
    nav_recalculated_eur,
    nav_gap_eur,
    nav_gap_pct,
    LAG(nav_accounting_eur) OVER (
      PARTITION BY fund_id ORDER BY valuation_date) AS previous_nav_accounting_eur
  FROM {GOLD}.portfolio_valuation_daily
),
returns AS (
  SELECT
    *,
    CAST(nav_accounting_eur / NULLIF(previous_nav_accounting_eur, 0) - 1 AS DOUBLE)
      AS daily_return
  FROM nav_series
),
risk AS (
  SELECT
    *,
    COUNT(daily_return) OVER w AS return_observations,
    CAST(STDDEV_SAMP(daily_return) OVER w * SQRT(260) AS DOUBLE)
      AS volatility_annualised_260d,
    CAST(-PERCENTILE_APPROX(daily_return, 0.05) OVER w AS DOUBLE)
      AS var_historical_95_1d,
    CAST(-PERCENTILE_APPROX(daily_return, 0.01) OVER w AS DOUBLE)
      AS var_historical_99_1d,
    MAX(nav_accounting_eur) OVER (
      PARTITION BY fund_id ORDER BY valuation_date
      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_peak_nav_eur
  FROM returns
  WINDOW w AS (
    PARTITION BY fund_id ORDER BY valuation_date
    ROWS BETWEEN 259 PRECEDING AND CURRENT ROW)
)
SELECT
  valuation_date,
  fund_id,
  nav_accounting_eur,
  nav_recalculated_eur,
  nav_gap_eur,
  nav_gap_pct,
  daily_return,
  return_observations,
  volatility_annualised_260d,
  CAST(nav_accounting_eur / NULLIF(running_peak_nav_eur, 0) - 1 AS DOUBLE)
    AS drawdown,
  CAST(MIN(nav_accounting_eur / NULLIF(running_peak_nav_eur, 0) - 1) OVER (
    PARTITION BY fund_id ORDER BY valuation_date
    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS DOUBLE)
    AS max_drawdown_to_date,
  var_historical_95_1d,
  var_historical_99_1d,
  CAST(var_historical_95_1d * nav_accounting_eur AS DECIMAL(18,2))
    AS var_historical_95_1d_eur,
  CAST(var_historical_99_1d * nav_accounting_eur AS DECIMAL(18,2))
    AS var_historical_99_1d_eur,
  'NAV comptable simulée ; VaR historique de démonstration, pas un modèle réglementaire'
    AS methodology_note,
  CURRENT_TIMESTAMP() AS built_at
FROM risk
""")
print("risk_metrics_daily créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 8. Synthèse des exceptions qualité
# MAGIC
# MAGIC Vue prête pour Power BI : nombre d'exceptions par règle et sévérité,
# MAGIC première et dernière date concernées, instruments touchés.

# COMMAND ----------
spark.sql(f"""
CREATE OR REPLACE TABLE {GOLD}.exceptions_summary AS
SELECT
  rule_id,
  severity,
  COUNT(*) AS exceptions_count,
  COUNT(DISTINCT instrument_id) AS instruments_affected,
  MIN(valuation_date) AS first_valuation_date,
  MAX(valuation_date) AS last_valuation_date,
  CURRENT_TIMESTAMP() AS built_at
FROM {AUDIT}.data_quality_exceptions
GROUP BY rule_id, severity
""")
print("exceptions_summary créée")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 9. Résumé de contrôle
# MAGIC
# MAGIC Vérifier les volumes, la dernière valorisation, la concentration maximale
# MAGIC et les dernières métriques de risque avant de passer à Power BI.

# COMMAND ----------
display(spark.sql(f"""
SELECT 'portfolio_valuation_daily' AS table_name, COUNT(*) AS rows_loaded
FROM {GOLD}.portfolio_valuation_daily
UNION ALL SELECT 'position_valuation_daily', COUNT(*)
FROM {GOLD}.position_valuation_daily
UNION ALL SELECT 'position_valuation_latest', COUNT(*)
FROM {GOLD}.position_valuation_latest
UNION ALL SELECT 'allocation_asset_class', COUNT(*)
FROM {GOLD}.allocation_asset_class
UNION ALL SELECT 'allocation_country', COUNT(*)
FROM {GOLD}.allocation_country
UNION ALL SELECT 'allocation_currency', COUNT(*)
FROM {GOLD}.allocation_currency
UNION ALL SELECT 'top_holdings_latest', COUNT(*)
FROM {GOLD}.top_holdings_latest
UNION ALL SELECT 'issuer_concentration_latest', COUNT(*)
FROM {GOLD}.issuer_concentration_latest
UNION ALL SELECT 'liquidity_buckets_latest', COUNT(*)
FROM {GOLD}.liquidity_buckets_latest
UNION ALL SELECT 'risk_metrics_daily', COUNT(*)
FROM {GOLD}.risk_metrics_daily
UNION ALL SELECT 'exceptions_summary', COUNT(*)
FROM {GOLD}.exceptions_summary
ORDER BY table_name
"""))

display(spark.sql(f"""
SELECT *
FROM {GOLD}.portfolio_valuation_daily
ORDER BY valuation_date DESC
LIMIT 1
"""))

display(spark.sql(f"""
SELECT
  MAX(issuer_weight_nav) AS max_issuer_weight_nav,
  MAX(group_weight_nav) AS max_group_weight_nav,
  SUM(CASE WHEN flag_issuer_over_5pct THEN 1 ELSE 0 END) AS issuers_over_5pct,
  SUM(CASE WHEN flag_issuer_over_10pct THEN 1 ELSE 0 END) AS issuers_over_10pct,
  MAX(weight_issuers_over_10pct_total) AS weight_issuers_over_10pct_total
FROM {GOLD}.issuer_concentration_latest
"""))

display(spark.sql(f"""
SELECT *
FROM {GOLD}.risk_metrics_daily
ORDER BY valuation_date DESC
LIMIT 1
"""))

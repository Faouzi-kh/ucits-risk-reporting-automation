# Databricks notebook source
# MAGIC %md
# MAGIC # 01 — Ingestion bronze (Free Edition)
# MAGIC Données de démonstration uniquement. Remplacer CATALOG par le catalogue affiché dans Catalog.
# MAGIC Déposer d'abord CSV + manifest.json dans le volume landing. Aucun secret ici.

# COMMAND ----------
CATALOG = "workspace"  # <-- à confirmer dans ton workspace
SCHEMA = "bronze"
VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/landing"

# COMMAND ----------
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.bronze")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.silver")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.gold")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.audit")
# Volume à créer via l'interface Catalog si cette commande n'est pas permise en Free Edition.
try:
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.bronze.landing")
except Exception as e:
    print("Crée le volume landing via Catalog > bronze > Create volume, puis relance.", e)

# COMMAND ----------
from pyspark.sql import functions as F

FILES = {
    "bronze_ecb_fx": "ecb/ecb_fx.csv",
    "bronze_ecb_rates": "ecb/ecb_rates.csv",
    "bronze_dim_instrument": "generated/dim_instrument.csv",
    "bronze_dim_issuer": "generated/dim_issuer.csv",
    "bronze_positions": "generated/fact_positions_simulated.csv",
    "bronze_prices": "generated/fact_prices_simulated.csv",
    "bronze_accounting": "generated/fact_accounting_simulated.csv",
    "bronze_transactions": "generated/fact_transactions_simulated.csv",
}

def load_bronze(table: str, relative_path: str) -> None:
    path = f"{VOLUME_PATH}/{relative_path}"
    df = (spark.read.option("header", True).option("inferSchema", False)
          .csv(path)
          .withColumn("_source_file", F.lit(relative_path))
          .withColumn("_ingested_at", F.current_timestamp()))
    # Bronze = copie fidèle, types texte. Le typage se fait en silver.
    # overwrite rend le relancement idempotent pour le démonstrateur.
    (df.write.format("delta").mode("overwrite")
       .option("overwriteSchema", "true")
       .saveAsTable(f"{CATALOG}.bronze.{table}"))
    print(table, df.count(), "rows")

for table, rel in FILES.items():
    load_bronze(table, rel)

# COMMAND ----------
# MAGIC %md
# MAGIC Contrôles rapides : volumes, doublons de clé positions, prix manquants.

# COMMAND ----------
display(spark.sql(f"""
SELECT valuation_date, COUNT(*) AS rows_loaded,
       COUNT(*) - COUNT(DISTINCT CONCAT(fund_id,'|',instrument_id)) AS duplicate_keys
FROM {CATALOG}.bronze.bronze_positions
GROUP BY valuation_date ORDER BY valuation_date DESC LIMIT 5
"""))

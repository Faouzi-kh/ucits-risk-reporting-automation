# Databricks notebook source
# MAGIC %md
# MAGIC # 04 — Export gold vers Power BI Desktop
# MAGIC
# MAGIC Données de démonstration uniquement : fonds simulé et données publiques BCE.
# MAGIC
# MAGIC **But simple** : écrire un seul fichier CSV par table gold dans le volume
# MAGIC `landing/powerbi_export`, puis télécharger ces CSV depuis Catalog et les importer
# MAGIC dans **Power BI Desktop local gratuit**.
# MAGIC
# MAGIC Aucun Power BI Service, aucun Publish to web, aucun connecteur payant.
# MAGIC Les transformations métier restent à la source, dans Databricks silver/gold ;
# MAGIC Power Query ne servira qu'à typer et renommer proprement.

# COMMAND ----------
CATALOG = "workspace"
GOLD = f"{CATALOG}.gold"
EXPORT_ROOT = f"/Volumes/{CATALOG}/bronze/landing/powerbi_export"

# Tables utiles au dashboard. position_valuation_daily est exportée aussi pour
# l'analyse détaillée, mais son import Power BI reste optionnel : les pages
# principales utilisent position_valuation_latest, plus légère.
EXPORTS = {
    "portfolio_valuation_daily": "valuation_date",
    "position_valuation_daily": "valuation_date, instrument_id",
    "position_valuation_latest": "weight_nav DESC",
    "allocation_asset_class": "valuation_date, asset_class",
    "allocation_country": "valuation_date, country",
    "allocation_currency": "valuation_date, instrument_currency",
    "top_holdings_latest": "holding_rank",
    "issuer_concentration_latest": "issuer_weight_nav DESC",
    "liquidity_buckets_latest": "liquidity_bucket",
    "risk_metrics_daily": "valuation_date",
    "exceptions_summary": "rule_id, severity",
}

print(f"Gold        : {GOLD}")
print(f"Export CSV  : {EXPORT_ROOT}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## Export CSV unique par table
# MAGIC
# MAGIC Spark écrit normalement un dossier contenant un fichier `part-...csv`.
# MAGIC Ici, `coalesce(1)` force une seule partition, puis le fichier partiel est
# MAGIC déplacé vers un nom stable et lisible, par exemple
# MAGIC `portfolio_valuation_daily.csv`. Relancer le notebook écrase les exports.

# COMMAND ----------
def export_table_csv(table: str, order_by: str) -> int:
    """Exporte une table gold en un CSV nommé de façon stable dans le volume."""
    df = spark.sql(f"SELECT * FROM {GOLD}.{table} ORDER BY {order_by}")
    row_count = df.count()

    temp_dir = f"{EXPORT_ROOT}/_tmp_{table}"
    final_path = f"{EXPORT_ROOT}/{table}.csv"

    # Nettoyage d'un éventuel export précédent interrompu.
    try:
        dbutils.fs.rm(temp_dir, recurse=True)
    except Exception:
        pass
    try:
        dbutils.fs.rm(final_path)
    except Exception:
        pass

    (
        df.coalesce(1)
        .write.mode("overwrite")
        .option("header", True)
        .option("encoding", "UTF-8")
        .csv(temp_dir)
    )

    part_files = [
        item.path
        for item in dbutils.fs.ls(temp_dir)
        if item.name.startswith("part-") and item.name.endswith(".csv")
    ]
    if len(part_files) != 1:
        raise RuntimeError(
            f"{table}: {len(part_files)} fichiers partiels trouvés, 1 attendu"
        )

    dbutils.fs.mv(part_files[0], final_path)
    dbutils.fs.rm(temp_dir, recurse=True)
    print(f"{table}.csv : {row_count} lignes")
    return row_count


summary = []
for table_name, ordering in EXPORTS.items():
    summary.append((table_name, export_table_csv(table_name, ordering)))

# COMMAND ----------
# MAGIC %md
# MAGIC ## Contrôle des fichiers exportés
# MAGIC
# MAGIC Vérifier les noms et tailles dans Catalog :
# MAGIC `workspace > bronze > landing > powerbi_export`.
# MAGIC Télécharger ensuite les CSV sur le PC, dans
# MAGIC `C:\path\to\ucits-risk-reporting\powerbi\exports\`.

# COMMAND ----------
display(spark.createDataFrame(summary, ["table_name", "rows_exported"]))

print("Fichiers dans le volume :")
for item in sorted(dbutils.fs.ls(EXPORT_ROOT), key=lambda x: x.name):
    print(f"- {item.name} ({item.size} octets)")

# Databricks notebook source
# MAGIC %md
# MAGIC # 04b — Export gold Parquet typé vers Power BI Desktop
# MAGIC
# MAGIC Données de démonstration uniquement : fonds simulé et données publiques BCE.
# MAGIC
# MAGIC ## Pourquoi ce correctif remplace l'export CSV
# MAGIC
# MAGIC Un CSV ne contient que du texte. Il ne dit pas à Power BI qu'une colonne
# MAGIC est une `DATE`, un `DECIMAL`, un entier ou un booléen. Avec Power BI en
# MAGIC français, le point décimal exporté par Databricks peut donc être relu
# MAGIC comme du texte, ce qui oblige à convertir les colonnes une par une.
# MAGIC
# MAGIC **Parquet contient le schéma avec les données.** Les types définis en
# MAGIC silver/gold voyagent donc jusqu'à Power BI : dates, décimaux, entiers,
# MAGIC booléens et textes arrivent déjà typés. Le travail reste en amont, dans
# MAGIC Databricks, conformément au principe « transformer d'abord à la source ».
# MAGIC
# MAGIC Ce notebook exporte **un seul fichier `.parquet` par table gold**, avec un
# MAGIC nom stable, dans le volume `landing/powerbi_export_parquet`.
# MAGIC
# MAGIC Aucun Power BI Service, aucun Publish to web, aucun connecteur payant :
# MAGIC téléchargement local des fichiers, puis import dans Power BI Desktop.

# COMMAND ----------
CATALOG = "workspace"
GOLD = f"{CATALOG}.gold"
EXPORT_ROOT = f"/Volumes/{CATALOG}/bronze/landing/powerbi_export_parquet"

# Mêmes 11 tables et mêmes tris déterministes que l'ancien export CSV.
# position_valuation_daily reste optionnelle dans Power BI : les cinq pages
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

print(f"Gold           : {GOLD}")
print(f"Export Parquet : {EXPORT_ROOT}")
print(f"Tables         : {len(EXPORTS)}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## Contrôle des schémas avant export
# MAGIC
# MAGIC Cette cellule affiche le type Databricks de chaque colonne. C'est la
# MAGIC preuve que le typage est fait à la source : par exemple
# MAGIC `valuation_date` en `date`, `nav_recalculated_eur` en
# MAGIC `decimal(18,2)`, `positions_valued` en `bigint`, `is_valued` en
# MAGIC `boolean`. Aucune conversion de type n'est faite ici : on exporte le
# MAGIC schéma gold tel qu'il a été construit et contrôlé.

# COMMAND ----------
schema_rows = []
for table in EXPORTS:
    for field in spark.table(f"{GOLD}.{table}").schema.fields:
        schema_rows.append((table, field.name, field.dataType.simpleString()))

display(
    spark.createDataFrame(schema_rows, ["table_name", "column_name", "databricks_type"])
)

# COMMAND ----------
# MAGIC %md
# MAGIC ## Export Parquet unique par table
# MAGIC
# MAGIC Spark écrit normalement un dossier contenant un fichier `part-...parquet`.
# MAGIC Ici, `coalesce(1)` force une seule partition, puis le fichier partiel est
# MAGIC déplacé vers un nom stable et lisible, par exemple
# MAGIC `portfolio_valuation_daily.parquet`.
# MAGIC
# MAGIC Relancer le notebook écrase proprement les exports précédents. Les noms
# MAGIC de fichiers et de colonnes ne changent pas : relations, mesures DAX et
# MAGIC pages Power BI déjà préparées restent valables.

# COMMAND ----------
def export_table_parquet(table: str, order_by: str) -> tuple[int, int, int]:
    """Exporte une table gold en un Parquet nommé de façon stable.

    Retourne (lignes, colonnes, octets du fichier final).
    """
    df = spark.sql(f"SELECT * FROM {GOLD}.{table} ORDER BY {order_by}")
    row_count = df.count()
    column_count = len(df.columns)

    temp_dir = f"{EXPORT_ROOT}/_tmp_{table}"
    final_path = f"{EXPORT_ROOT}/{table}.parquet"

    # Nettoyage d'un éventuel export précédent ou interrompu.
    for path, recurse in ((temp_dir, True), (final_path, False)):
        try:
            dbutils.fs.rm(path, recurse=recurse)
        except Exception:
            pass

    (
        df.coalesce(1)
        .write.mode("overwrite")
        .option("compression", "snappy")
        .parquet(temp_dir)
    )

    part_files = [
        item
        for item in dbutils.fs.ls(temp_dir)
        if item.name.startswith("part-") and item.name.endswith(".parquet")
    ]
    if len(part_files) != 1:
        raise RuntimeError(
            f"{table}: {len(part_files)} fichiers partiels trouvés, 1 attendu"
        )

    dbutils.fs.mv(part_files[0].path, final_path)
    dbutils.fs.rm(temp_dir, recurse=True)

    final_item = next(
        item for item in dbutils.fs.ls(EXPORT_ROOT) if item.name == f"{table}.parquet"
    )
    print(
        f"{table}.parquet : {row_count} lignes, "
        f"{column_count} colonnes, {final_item.size} octets"
    )
    return row_count, column_count, final_item.size


summary = []
for table_name, ordering in EXPORTS.items():
    rows_exported, columns_exported, file_bytes = export_table_parquet(
        table_name, ordering
    )
    summary.append(
        (table_name, f"{table_name}.parquet", rows_exported, columns_exported, file_bytes)
    )

# COMMAND ----------
# MAGIC %md
# MAGIC ## Résumé et contrôle des fichiers exportés
# MAGIC
# MAGIC Volumes attendus : `portfolio_valuation_daily` 260 lignes,
# MAGIC `position_valuation_daily` 57 200, `position_valuation_latest` 220,
# MAGIC `allocation_asset_class` 1 040, `allocation_country` 3 120,
# MAGIC `allocation_currency` 1 040, `top_holdings_latest` 20,
# MAGIC `issuer_concentration_latest` 74, `liquidity_buckets_latest` 4,
# MAGIC `risk_metrics_daily` 260, `exceptions_summary` 8.
# MAGIC
# MAGIC Télécharger ensuite les `.parquet` depuis Catalog :
# MAGIC `workspace > bronze > landing > powerbi_export_parquet`, vers
# MAGIC `C:\path\to\ucits-risk-reporting\powerbi\exports_parquet\`.

# COMMAND ----------
display(
    spark.createDataFrame(
        summary,
        ["table_name", "file_name", "rows_exported", "columns_exported", "file_bytes"],
    )
)

print("Fichiers dans le volume :")
for item in sorted(dbutils.fs.ls(EXPORT_ROOT), key=lambda x: x.name):
    print(f"- {item.name} ({item.size} octets)")

# COMMAND ----------
# MAGIC %md
# MAGIC ## Relecture de preuve
# MAGIC
# MAGIC Cette dernière cellule relit deux fichiers Parquet exportés et affiche
# MAGIC leur schéma. Si `valuation_date` est en `date`, les montants en
# MAGIC `decimal(18,2)`, les compteurs en `bigint` et `is_valued` en `boolean`,
# MAGIC le typage a bien voyagé dans le fichier : Power BI n'aura aucune
# MAGIC conversion manuelle à faire.

# COMMAND ----------
for proof_table in ("portfolio_valuation_daily", "position_valuation_latest"):
    proof_df = spark.read.parquet(f"{EXPORT_ROOT}/{proof_table}.parquet")
    print(f"\n{proof_table}.parquet : {proof_df.count()} lignes relues")
    proof_df.printSchema()

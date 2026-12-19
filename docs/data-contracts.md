# Contrats de données — Phase 1

Conventions : CSV UTF-8, séparateur virgule, en-tête obligatoire, dates `YYYY-MM-DD`, nombres décimaux avec point, booléens `true/false`, vide = manquant (jamais `N/A` mélangé). Toute table porte provenance et `is_simulated` quand applicable.

## ecb_fx / ecb_rates
`observation_date, series_code, series_name, value, unit, source_name, source_url, licence, extracted_at, is_simulated, data_origin`
- FX : `value` = unités de devise étrangère pour 1 EUR. Conversion : `EUR = montant_devise / value`.
- Taux : pourcentage annuel.
- Week-ends absents : ne pas inventer ; le report du dernier taux se fera en silver avec drapeau explicite.

## dim_issuer
`issuer_id, issuer_name, issuer_group, country, sector, issuer_type, is_simulated, data_origin`

## dim_instrument
`instrument_id, isin, ticker, instrument_name, asset_class, instrument_type, issuer_id, country, currency, cfi_code, maturity_date, coupon_rate, rating_demo, liquidity_bucket, eligible_ucits_flag, is_simulated, data_origin, source_name, licence`

## fact_positions_simulated
`valuation_date, fund_id, instrument_id, isin, quantity, price, price_currency, fx_rate_foreign_per_eur, market_value_eur, accounting_market_value_eur, is_simulated, data_origin`
Clé métier attendue : `valuation_date + fund_id + instrument_id`. Les doublons injectés doivent être détectés, pas écrasés silencieusement en bronze.

## fact_prices_simulated
`price_date, instrument_id, isin, ticker, close, currency, source_name, is_simulated, data_origin`

## fact_accounting_simulated
`valuation_date, fund_id, total_assets_eur, cash_eur, liabilities_eur, nav_accounting_eur, shares_outstanding, is_simulated, data_origin`

## fact_transactions_simulated
`transaction_id, trade_date, settlement_date, fund_id, instrument_id, side, quantity, price, currency, counterparty_id, status, is_simulated, data_origin`

## anomaly_truth
`rule_id, valuation_date, instrument_id, field, value_before, value_after, severity, is_simulated`
Vérité terrain des anomalies injectées. Ne jamais l'utiliser comme entrée du pipeline de détection ; uniquement pour mesurer la détection.

## manifest.json
Pour chaque fichier : chemin, lignes, SHA-256, source, URL de requête si applicable, dates. Un fichier sans manifeste n'entre pas en bronze.

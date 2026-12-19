#!/usr/bin/env python3
"""Generate a reproducible, clearly simulated UCITS portfolio.

Standard library only. Default: 220 instruments, 260 business days.
Outputs positions/prices/accounting/transactions/referentials/anomaly truth.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, random
from datetime import date, timedelta
from pathlib import Path

COUNTRIES = ["LU","FR","DE","NL","BE","IE","IT","ES","US","GB","CH","JP"]
SECTORS = ["Financials","Industrials","Health Care","Technology","Consumer","Energy","Utilities","Materials"]
ASSETS = [("Equity","EUR"),("Equity","USD"),("Equity","GBP"),("Equity","CHF"),
          ("Government Bond","EUR"),("Corporate Bond","EUR"),("Corporate Bond","USD"),("ETF","EUR")]
ISSUER_WORDS = ["Alpine","Rhine","Moselle","Atlas","Nova","Helios","Orion","Vega","Aster","Cedar","Nordic","Meridian"]

def business_days(end: date, count: int) -> list[date]:
    days=[]; d=end
    while len(days)<count:
        if d.weekday()<5: days.append(d)
        d-=timedelta(days=1)
    return list(reversed(days))

def isin_check_digit(body11: str) -> str:
    digits=""
    for ch in body11:
        digits += ch if ch.isdigit() else str(ord(ch)-55)
    total=0
    # Luhn from rightmost payload digit, doubling alternate positions.
    for i,ch in enumerate(reversed(digits)):
        n=int(ch)
        if i%2==0:
            n*=2
            if n>9:n-=9
        total+=n
    return str((10-total%10)%10)

def make_isin(country: str, serial: int) -> str:
    body=f"{country}{serial:09d}"[:11]
    return body+isin_check_digit(body)

def write_csv(path: Path, rows: list[dict]) -> dict:
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    return {"path":str(path),"rows":len(rows),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}

def main() -> int:
    p=argparse.ArgumentParser()
    p.add_argument("--output-dir",default="data/generated")
    p.add_argument("--seed",type=int,default=20261218)
    p.add_argument("--instruments",type=int,default=220)
    p.add_argument("--days",type=int,default=260)
    p.add_argument("--end-date",default="2026-12-17")
    p.add_argument("--nav-eur",type=float,default=250_000_000)
    args=p.parse_args(); rng=random.Random(args.seed)
    end=date.fromisoformat(args.end_date); days=business_days(end,args.days)
    fx_base={"EUR":1.0,"USD":1.08,"GBP":0.85,"CHF":0.94,"JPY":163.0}  # foreign units per EUR, simulated fallback
    fx_rows=[]; fx_by_day={}
    for di,d in enumerate(days):
        fx_by_day[d]={}
        for ccy,base in fx_base.items():
            rate=1.0 if ccy=="EUR" else base*(1+0.018*math.sin(di/31+len(ccy))+rng.gauss(0,0.0015))
            fx_by_day[d][ccy]=rate
            fx_rows.append({"observation_date":d.isoformat(),"series_code":ccy,"series_name":f"EUR/{ccy} simulated fallback",
                "value":f"{rate:.6f}","unit":f"{ccy} per EUR","source_name":"Simulated fallback - replace with ECB extract",
                "source_url":"","licence":"Project-generated simulated data","extracted_at":end.isoformat(),
                "is_simulated":"true","data_origin":"simulated"})
    issuers=[]; instruments=[]
    for i in range(args.instruments):
        asset,ccy=ASSETS[i%len(ASSETS)]; country=COUNTRIES[i%len(COUNTRIES)]
        issuer_no=i//3
        issuer_id=f"ISS{issuer_no:04d}"
        if i%3==0:
            issuers.append({"issuer_id":issuer_id,"issuer_name":f"{ISSUER_WORDS[issuer_no%len(ISSUER_WORDS)]} Group {issuer_no:03d} (demo)",
                "issuer_group":f"GROUP{issuer_no//4:03d}","country":country,"sector":SECTORS[issuer_no%len(SECTORS)],
                "issuer_type":"Sovereign" if asset=="Government Bond" else "Corporate",
                "is_simulated":"true","data_origin":"simulated"})
        instruments.append({"instrument_id":f"INS{i+1:05d}","isin":make_isin(country,i+1000),
            "ticker":f"DEMO{i+1:04d}","instrument_name":f"Demonstration {asset} {i+1:04d}",
            "asset_class":asset,"instrument_type":asset,"issuer_id":issuer_id,"country":country,
            "currency":ccy,"cfi_code":"ESVUFR" if asset=="Equity" else "DBFUFR",
            "maturity_date":(end+timedelta(days=365*(2+i%9))).isoformat() if "Bond" in asset else "",
            "coupon_rate":f"{1.5+(i%35)/10:.2f}" if "Bond" in asset else "",
            "rating_demo":["AAA","AA","A","BBB"][i%4],"liquidity_bucket":["1D","2-5D","6-20D",">20D"][i%4],
            "eligible_ucits_flag":"true","is_simulated":"true","data_origin":"simulated",
            "source_name":"Project-generated simulated referential","licence":"Project-generated simulated data"})
    # Initial weights: lognormal, normalised to 96% invested.
    raw=[rng.lognormvariate(0,0.75) for _ in instruments]; total=sum(raw)
    weights=[0.96*x/total for x in raw]
    prices=[]; positions=[]; accounting=[]; transactions=[]
    price_state=[rng.uniform(18,420) if "Bond" not in x["asset_class"] else rng.uniform(82,112) for x in instruments]
    quantities=[0.0]*len(instruments)
    for di,d in enumerate(days):
        nav=args.nav_eur*(1+0.00018*di+0.012*math.sin(di/43))
        total_mv=0.0
        for i,inst in enumerate(instruments):
            vol=0.0012 if "Bond" in inst["asset_class"] else 0.009
            if di>0: price_state[i]*=math.exp(rng.gauss(0.00015,vol))
            price=price_state[i]; fx=fx_by_day[d][inst["currency"]]
            if di==0:
                quantities[i]=(nav*weights[i]*fx)/price
            mv=quantities[i]*price/fx; total_mv+=mv
            prices.append({"price_date":d.isoformat(),"instrument_id":inst["instrument_id"],"isin":inst["isin"],
                "ticker":inst["ticker"],"close":f"{price:.4f}","currency":inst["currency"],
                "source_name":"Simulated prices","is_simulated":"true","data_origin":"simulated"})
            positions.append({"valuation_date":d.isoformat(),"fund_id":"LU-DEMO-UCITS-001",
                "instrument_id":inst["instrument_id"],"isin":inst["isin"],"quantity":f"{quantities[i]:.4f}",
                "price":f"{price:.4f}","price_currency":inst["currency"],"fx_rate_foreign_per_eur":f"{fx:.6f}",
                "market_value_eur":f"{mv:.2f}","accounting_market_value_eur":f"{mv:.2f}",
                "is_simulated":"true","data_origin":"simulated"})
        cash=nav-total_mv
        accounting.append({"valuation_date":d.isoformat(),"fund_id":"LU-DEMO-UCITS-001",
            "total_assets_eur":f"{total_mv+cash:.2f}","cash_eur":f"{cash:.2f}","liabilities_eur":"0.00",
            "nav_accounting_eur":f"{nav:.2f}","shares_outstanding":"2500000.0000",
            "is_simulated":"true","data_origin":"simulated"})
        if di%5==0:
            for j in range(12):
                i=rng.randrange(len(instruments)); inst=instruments[i]
                transactions.append({"transaction_id":f"TXN{len(transactions)+1:07d}","trade_date":d.isoformat(),
                    "settlement_date":(d+timedelta(days=2)).isoformat(),"fund_id":"LU-DEMO-UCITS-001",
                    "instrument_id":inst["instrument_id"],"side":rng.choice(["BUY","SELL"]),
                    "quantity":f"{rng.uniform(10,5000):.4f}","price":f"{price_state[i]:.4f}",
                    "currency":inst["currency"],"counterparty_id":f"CP{rng.randint(1,8):03d}",
                    "status":"SETTLED","is_simulated":"true","data_origin":"simulated"})
    # Inject documented anomalies on final date (and one stale-price history).
    truth=[]; final=[r for r in positions if r["valuation_date"]==days[-1].isoformat()]
    def add(rule,idx,field,before,after,severity="MAJOR"):
        truth.append({"rule_id":rule,"valuation_date":days[-1].isoformat(),"instrument_id":final[idx]["instrument_id"],
            "field":field,"value_before":before,"value_after":after,"severity":severity,"is_simulated":"true"})
    for idx,rule in [(0,"DQ-008"),(1,"DQ-010"),(2,"DQ-007"),(3,"DQ-004"),(4,"REC-001"),(5,"DQ-006")]:
        row=final[idx]
        if rule=="DQ-008": add(rule,idx,"price",row["price"],"");row["price"]=""
        elif rule=="DQ-010":
            old=row["price"];row["price"]=f"{float(old)*1.25:.4f}";add(rule,idx,"price",old,row["price"])
        elif rule=="DQ-007": add(rule,idx,"price_currency",row["price_currency"],"ZZZ");row["price_currency"]="ZZZ"
        elif rule=="DQ-004": add(rule,idx,"isin",row["isin"],"XX0000000000");row["isin"]="XX0000000000"
        elif rule=="REC-001":
            old=row["accounting_market_value_eur"];row["accounting_market_value_eur"]=f"{float(old)*1.03:.2f}"
            add(rule,idx,"accounting_market_value_eur",old,row["accounting_market_value_eur"],"CRITICAL")
        elif rule=="DQ-006": add(rule,idx,"quantity",row["quantity"],"-10.0000");row["quantity"]="-10.0000"
    # Duplicate final position and stale price marker in truth (price rows removed last 8 days for instrument 7).
    positions.append(dict(final[6]));add("DQ-003",6,"position_row","1","2")
    stale_id=instruments[6]["instrument_id"]
    prices=[r for r in prices if not(r["instrument_id"]==stale_id and r["price_date"]>days[-9].isoformat())]
    truth.append({"rule_id":"DQ-009","valuation_date":days[-1].isoformat(),"instrument_id":stale_id,
        "field":"price_date","value_before":days[-1].isoformat(),"value_after":days[-9].isoformat(),
        "severity":"MAJOR","is_simulated":"true"})
    out=Path(args.output_dir); files=[]
    datasets={"dim_issuer.csv":issuers,"dim_instrument.csv":instruments,"fact_prices_simulated.csv":prices,
        "fact_positions_simulated.csv":positions,"fact_accounting_simulated.csv":accounting,
        "fact_transactions_simulated.csv":transactions,"fx_simulated_fallback.csv":fx_rows,
        "anomaly_truth.csv":truth}
    for name,rows in datasets.items(): files.append(write_csv(out/name,rows))
    manifest={"seed":args.seed,"end_date":args.end_date,"instruments":args.instruments,"days":args.days,
        "nav_target_eur":args.nav_eur,"warning":"SIMULATED portfolio data - demonstration only","files":files}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print(json.dumps(manifest,indent=2));return 0
if __name__=="__main__":raise SystemExit(main())

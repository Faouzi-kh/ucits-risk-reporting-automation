#!/usr/bin/env python3
"""Collect ECB reference FX and key interest rates. Python standard library only.

ECB rates are reference/information rates, not transaction rates. Cite ECB and
state transformations when reusing. No API key is required.
"""
from __future__ import annotations
import argparse, csv, hashlib, io, json, ssl, sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

try:
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()

BASE = "https://data-api.ecb.europa.eu/service/data"
DATASETS = {
    "fx": ("EXR", "D.{currencies}.EUR.SP00.A"),
    "rates": ("FM", "D.U2.EUR.4F.KR.{rates}.LEV"),
}

def build_url(kind: str, start: str, end: str, currencies: str, rates: str) -> str:
    flow, key = DATASETS[kind]
    key = key.format(currencies=currencies, rates=rates)
    q = urlencode({"startPeriod": start, "endPeriod": end, "format": "csvdata", "detail": "dataonly"})
    return f"{BASE}/{flow}/{key}?{q}"

def fetch_csv(url: str) -> tuple[bytes, list[dict[str, str]]]:
    req = Request(url, headers={"Accept": "text/csv", "User-Agent": "ucits-risk-reporting-demonstrator/0.1"})
    with urlopen(req, timeout=60, context=SSL_CONTEXT) as response:
        raw = response.read()
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    if not rows:
        raise ValueError(f"No ECB observations returned: {url}")
    return raw, rows

def normalise(kind: str, rows: list[dict[str, str]], extracted_at: str) -> list[dict[str, object]]:
    out = []
    for r in rows:
        # ECB csvdata columns vary by flow; KEY and TIME_PERIOD/OBS_VALUE are stable.
        key = r.get("KEY", "")
        parts = key.split(".")
        if kind == "fx":
            code = r.get("CURRENCY") or (parts[1] if len(parts) > 1 else "")
            series = f"EUR/{code} reference rate"
            unit = f"{code} per EUR"
        else:
            code = r.get("FM_ITEM") or (parts[-2] if len(parts) > 1 else "")
            series = f"ECB key interest rate {code}"
            unit = "percent per annum"
        out.append({
            "observation_date": r.get("TIME_PERIOD", ""),
            "series_code": code,
            "series_name": series,
            "value": r.get("OBS_VALUE", ""),
            "unit": unit,
            "source_name": "European Central Bank (ECB Data Portal)",
            "source_url": "https://data.ecb.europa.eu/help/api/data",
            "licence": "ECB reuse terms: cite ECB, reproduce accurately, disclose transformations",
            "extracted_at": extracted_at,
            "is_simulated": "false",
            "data_origin": "public_real",
        })
    return sorted(out, key=lambda x: (str(x["observation_date"]), str(x["series_code"])))

def write_csv(path: Path, rows: list[dict[str, object]]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader(); writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main() -> int:
    today = date.today()
    p = argparse.ArgumentParser()
    p.add_argument("--start", default=(today - timedelta(days=370)).isoformat())
    p.add_argument("--end", default=today.isoformat())
    p.add_argument("--currencies", default="USD+GBP+CHF+JPY")
    p.add_argument("--rates", default="DFR+MRR_FR+MLFR")
    p.add_argument("--output-dir", default="data/landing/ecb")
    p.add_argument("--dry-run", action="store_true", help="Print URLs only; no network call")
    args = p.parse_args()
    urls = {k: build_url(k, args.start, args.end, args.currencies, args.rates) for k in DATASETS}
    if args.dry_run:
        print(json.dumps(urls, indent=2)); return 0
    extracted_at = today.isoformat()
    manifest = {"source": "ECB Data Portal", "start": args.start, "end": args.end, "files": []}
    for kind, url in urls.items():
        raw, rows = fetch_csv(url)
        normalised = normalise(kind, rows, extracted_at)
        # Stable filenames: Databricks/Power BI paths never change between runs.
        path = Path(args.output_dir) / f"ecb_{kind}.csv"
        digest = write_csv(path, normalised)
        manifest["files"].append({"kind": kind, "path": str(path), "rows": len(normalised),
            "sha256": digest, "request_url": url, "raw_bytes": len(raw)})
        print(f"{kind}: {len(normalised)} rows -> {path}")
    mpath = Path(args.output_dir) / "manifest.json"
    mpath.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"manifest -> {mpath}")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr); raise SystemExit(1)

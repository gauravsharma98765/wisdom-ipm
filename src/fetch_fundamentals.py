"""Fetch annual fundamentals from Screener.in public pages (consolidated, fallback standalone).

Usage: python fetch_fundamentals.py <out_dir>
Writes <TICKER>_{pl,bs,cf,ratios,sh,q,top}.csv for each stock. The four companies are fetched in parallel.
"""
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup

CODES = {"AMBER": "AMBER", "DBL": "DBL", "ZEE": "ZEEL", "WELSPUN": "WELSPUNLIV"}
HEADERS = {"User-Agent": "Mozilla/5.0"}
SECTIONS = {"profit-loss": "pl", "balance-sheet": "bs", "cash-flow": "cf",
            "ratios": "ratios", "shareholding": "sh", "quarters": "q"}


def fetch_one(k: str, code: str, out: Path) -> str:
    r = None
    for view in ("consolidated", ""):
        url = f"https://www.screener.in/company/{code}/{view + '/' if view else ''}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code == 200 and 'id="profit-loss"' in r.text:
            break
    soup = BeautifulSoup(r.text, "html.parser")
    got = []
    for sec, tag in SECTIONS.items():
        s = soup.find("section", id=sec)
        t = s.find("table", class_="data-table") if s else None
        if t is None:
            continue
        df = pd.read_html(io.StringIO(str(t)))[0]
        df = df.rename(columns={df.columns[0]: "metric"})
        df["metric"] = df.metric.astype(str).str.replace(r"\s*\+$", "", regex=True).str.strip()
        df.to_csv(out / f"{k}_{tag}.csv", index=False)
        got.append(tag)
    top = {li.find("span", class_="name").get_text(strip=True): li.find("span", class_="number").get_text(strip=True)
           for li in soup.select("#top-ratios li")
           if li.find("span", class_="name") and li.find("span", class_="number")}
    pd.Series(top).to_csv(out / f"{k}_top.csv")
    return f"{k} ({r.status_code}): {', '.join(got) or 'NO TABLES'}"


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=len(CODES)) as ex:
        for line in ex.map(lambda kv: fetch_one(kv[0], kv[1], out), CODES.items()):
            print(line)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

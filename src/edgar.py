"""Stage 1: build the firm sample and download 10-K filings from EDGAR.

Usage: python -m src.edgar [--n 300]
"""
import argparse, json, random, time
import pandas as pd
import requests
from .sections import cut
from .config import SECTIONS, DATA, XBRL, SEC_USER_AGENT, SEC_SLEEP, SAMPLE_SIZE, SEED, FIRST_FY, LAST_FY

S = requests.Session()
S.headers["User-Agent"] = SEC_USER_AGENT


def get(url, **kw):
    for attempt in range(5):
        time.sleep(SEC_SLEEP)
        r = S.get(url, timeout=60, **kw)
        if r.status_code == 200:
            return r
        if r.status_code in (429, 503):
            time.sleep(2 ** attempt)
            continue
        r.raise_for_status()
    r.raise_for_status()


# SIC ranges excluded: finance/insurance/real estate (6000-6999) and utilities (4900-4999),
# whose balance sheets and rate exposure work differently (standard in this literature).
def nonfinancial(sic):
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return False
    return not (6000 <= s <= 6999 or 4900 <= s <= 4999 or s >= 9000)


def build_sample(n):
    """Random sample of NYSE/Nasdaq non-financial firms that filed 10-Ks across the window."""
    out = DATA / "sample.csv"
    if out.exists():
        return pd.read_csv(out, dtype={"cik": str})
    tick = get("https://www.sec.gov/files/company_tickers_exchange.json").json()
    df = pd.DataFrame(tick["data"], columns=tick["fields"])
    df = df[df.exchange.isin(["NYSE", "Nasdaq"])].drop_duplicates("cik")
    rng = random.Random(SEED)
    ciks = df.cik.tolist()
    rng.shuffle(ciks)
    rows = []
    for cik in ciks:
        if len(rows) >= n:
            break
        sub = get(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json").json()
        if not nonfinancial(sub.get("sic")):
            continue
        filings = list_10k(sub)
        fys = {f["fy"] for f in filings}
        # require coverage of most of the window so the panel is usable
        if len([y for y in range(FIRST_FY, LAST_FY + 1) if y in fys]) < 8:
            continue
        rows.append({"cik": f"{int(cik):010d}", "name": sub["name"], "sic": sub["sic"],
                     "ticker": df.loc[df.cik == cik, "ticker"].iloc[0]})
        print(f"[sample] {len(rows)}/{n} {sub['name']}")
    s = pd.DataFrame(rows)
    s.to_csv(out, index=False)
    return s


def list_10k(sub):
    """All original 10-K filings in the submissions JSON, with fiscal year from report date."""
    recs = []
    blocks = [sub["filings"]["recent"]]
    for f in sub["filings"].get("files", []):
        blocks.append(get("https://data.sec.gov/submissions/" + f["name"]).json())
    for b in blocks:
        for form, acc, doc, rdate in zip(b["form"], b["accessionNumber"], b["primaryDocument"], b["reportDate"]):
            if form == "10-K" and rdate:
                y, m = int(rdate[:4]), int(rdate[5:7])
                fy = y if m >= 6 else y - 1  # fiscal years ending Jan-May belong to prior year
                recs.append({"acc": acc, "doc": doc, "report_date": rdate, "fy": fy})
    return recs


def slim(cf):
    """Keep only the us-gaap tags the panel uses (full companyfacts files are ~5 MB)."""
    from .panel import INSTANT, FLOW, DEBT_TOTAL, DEBT_PARTS
    keep = {t for v in list(INSTANT.values()) + list(FLOW.values()) for t in v}
    keep |= set(DEBT_TOTAL) | {t for p in DEBT_PARTS for t in p}
    g = cf.get("facts", {}).get("us-gaap", {})
    return {"facts": {"us-gaap": {k: v for k, v in g.items() if k in keep}}}


def download(sample):
    index = []
    for r in sample.itertuples():
        sub = get(f"https://data.sec.gov/submissions/CIK{r.cik}.json").json()
        for f in list_10k(sub):
            if not FIRST_FY <= f["fy"] <= LAST_FY:
                continue
            fid = f"{r.cik}_{f['fy']}"
            # full 10-Ks are ~2 MB each; keep only the cut sections (see sections.py)
            if not (SECTIONS / f"{fid}.txt").exists():
                url = (f"https://www.sec.gov/Archives/edgar/data/{int(r.cik)}/"
                       f"{f['acc'].replace('-', '')}/{f['doc']}")
                try:
                    cut(fid, get(url).content)
                except Exception as e:
                    print("[download] fail", fid, e)
                    continue
            index.append({"filing_id": fid, "cik": r.cik, "fy": f["fy"],
                          "report_date": f["report_date"], "acc": f["acc"]})
        xp = XBRL / f"{r.cik}.json"
        if not xp.exists():
            try:
                xp.write_text(json.dumps(slim(get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{r.cik}.json").json())))
            except Exception as e:
                print("[xbrl] fail", r.cik, e)
        print(f"[download] {r.name}")
    idx = pd.DataFrame(index).drop_duplicates("filing_id", keep="last")
    idx.to_csv(DATA / "filings.csv", index=False)
    return idx


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=SAMPLE_SIZE)
    a = ap.parse_args()
    download(build_sample(a.n))

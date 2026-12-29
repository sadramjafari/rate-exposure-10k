"""Stage 5: quarterly firm panel from EDGAR XBRL "companyfacts".

Variables (calendar quarter of the period end):
  ppe      net property, plant and equipment (instant)  -> capital stock K
  capex    payments for PP&E in the quarter (YTD figures differenced)
  assets, cash, revenue, debt
Output: data/panel.parquet
Usage: python -m src.panel
"""
import json
from functools import lru_cache
import numpy as np
import pandas as pd
from .config import XBRL, DATA

INSTANT = {
    "ppe": ["PropertyPlantAndEquipmentNet",
            "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"],
    "assets": ["Assets"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
}
DEBT_TOTAL = ["LongTermDebt", "DebtInstrumentCarryingAmount", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"]
DEBT_PARTS = [["LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"],
              ["LongTermDebtCurrent", "DebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
              ["ShortTermBorrowings", "CommercialPaper"]]
FLOW = {
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
}


@lru_cache(maxsize=4)
def facts(cik):
    p = XBRL / f"{cik}.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text()).get("facts", {}).get("us-gaap", {})


def series(f, tags, kind):
    """First tag with data wins per date. Returns DataFrame(start,end,val)."""
    out = []
    for t in tags:
        u = f.get(t, {}).get("units", {}).get("USD")
        if not u:
            continue
        d = pd.DataFrame(u)
        d = d[d.form.isin(["10-K", "10-Q", "10-K/A", "10-Q/A"])]
        if kind == "instant":
            if "start" in d:
                d = d[d.start.isna()]
            d = d.assign(start=None)
        else:
            if "start" not in d:
                continue
            d = d.dropna(subset=["start"])
        d = d.sort_values("filed").drop_duplicates(["start", "end"] if kind == "flow" else ["end"], keep="last")
        d["tag_rank"] = tags.index(t)
        out.append(d)
    if not out:
        return pd.DataFrame(columns=["start", "end", "val"])
    d = pd.concat(out).sort_values("tag_rank")
    d = d.drop_duplicates(["start", "end"] if kind == "flow" else ["end"], keep="first")
    d["end"] = pd.to_datetime(d.end)
    if kind == "flow":
        d["start"] = pd.to_datetime(d.start)
    return d


def quarterly_flow(d):
    """Turn YTD / quarterly duration facts into 3-month flows keyed by period end."""
    if d.empty:
        return pd.Series(dtype=float)
    d = d.copy()
    d["days"] = (d.end - d.start).dt.days
    q = d[d.days.between(80, 100)].sort_values("filed").drop_duplicates("end", keep="last").set_index("end").val
    ytd = d[d.days.between(80, 380)].sort_values(["start", "end"])
    derived = {}
    for _, g in ytd.groupby("start"):
        g = g.sort_values("end")
        prev = None
        for r in g.itertuples():
            if prev is not None and 80 <= (r.end - prev.end).days <= 100:
                derived[r.end] = r.val - prev.val
            prev = r
    s = pd.Series(derived, dtype=float)
    return q.combine_first(s) if len(q) else s


def to_q(s):
    if s.empty:
        return s
    s.index = pd.PeriodIndex(pd.to_datetime(s.index), freq="Q")
    return s[~s.index.duplicated(keep="last")]


def firm_panel(cik):
    f = facts(cik)
    if not f:
        return None
    cols = {}
    for k, tags in INSTANT.items():
        d = series(f, tags, "instant")
        cols[k] = to_q(d.set_index("end").val) if len(d) else pd.Series(dtype=float)
    for k, tags in FLOW.items():
        cols[k] = to_q(quarterly_flow(series(f, tags, "flow")))
    cols["debt"] = to_q(debt_series(f))
    df = pd.DataFrame(cols)
    if df.empty:
        return None
    df.index.name = "q"
    df["cik"] = cik
    return df.reset_index()


def debt_series(f):
    d = series(f, DEBT_TOTAL, "instant")
    tot = d.set_index("end").val if len(d) else pd.Series(dtype=float)
    parts = []
    for tags in DEBT_PARTS:
        p = series(f, tags, "instant")
        parts.append(p.set_index("end").val if len(p) else pd.Series(dtype=float))
    summed = pd.concat(parts, axis=1).sum(axis=1, min_count=1) if any(len(p) for p in parts) else pd.Series(dtype=float)
    return tot.combine_first(summed) if len(tot) else summed


def xbrl_debt_at(cik, date):
    """Total debt (USD millions) on a balance-sheet date, for cross-checking the LLM extraction."""
    f = facts(str(cik).zfill(10))
    if not f:
        return None
    s = debt_series(f)
    if s.empty:
        return None
    s.index = pd.to_datetime(s.index)
    t = pd.Timestamp(date)
    near = s[(s.index >= t - pd.Timedelta(days=10)) & (s.index <= t + pd.Timedelta(days=10))]
    return float(near.iloc[-1]) / 1e6 if len(near) else None


def build():
    sample = pd.read_csv(DATA / "sample.csv", dtype={"cik": str})
    frames = [p for p in (firm_panel(c) for c in sample.cik) if p is not None]
    df = pd.concat(frames, ignore_index=True)
    df = df.merge(sample[["cik", "sic"]], on="cik", how="left")
    df["sic2"] = df.sic.astype(str).str[:2]
    df["q"] = df.q.astype(str)
    df.to_parquet(DATA / "panel.parquet", index=False)
    print(f"[panel] {df.cik.nunique()} firms, {len(df)} firm-quarters, "
          f"ppe coverage {df.ppe.notna().mean():.0%}, capex coverage {df.capex.notna().mean():.0%}")
    return df


if __name__ == "__main__":
    build()

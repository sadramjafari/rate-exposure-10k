"""Collect every number the HTML report shows into outputs/report_data.json (no API calls).
Usage: python -m src.report_data"""
import json, glob
import numpy as np
import pandas as pd
from .config import DATA, OUT, EXTRACT, VALID

d = pd.read_csv(DATA / "exposure.csv")
lp = pd.read_csv(OUT / "lp_results.csv", header=[0, 1], index_col=0)
rb = pd.read_csv(OUT / "robustness.csv")
meta = [json.load(open(f))["_meta"] for f in glob.glob(str(EXTRACT / "*.json"))]
main = [m for m in meta if "3.6" in m["model"]]
strong = [m for m in meta if "3.8" in m["model"]]


def fields(split):
    c = pd.read_csv(VALID / f"comparison_{split}.csv")
    out = []
    for f in ["total_debt", "floating_debt", "debt_due_1y", "sens_100bp"]:
        h, m = pd.to_numeric(c[f"h_{f}"], errors="coerce"), pd.to_numeric(c[f"m_{f}"], errors="coerce")
        hp = h.notna()
        if hp.sum() == 0:
            continue
        ok = ((m - h).abs() <= 0.05 * np.maximum(h.abs(), 1)) & hp
        out.append({"field": f, "stated": int(hp.sum()), "found": int((m.notna() & hp).sum()),
                    "within5": float(ok.sum() / hp.sum())})
    g = c[["h_gross", "m_gross"]].dropna()
    share = {"n": len(g), "within5pp": int(((g.m_gross - g.h_gross).abs() <= 0.05).sum()),
             "mae": float((g.m_gross - g.h_gross).abs().mean())}
    return {"n": len(c), "fields": out, "share": share}


swap = d[d.swap_pay_fixed.fillna(0) > 0][["float_share_gross", "float_share_net"]].dropna()
data = {
    "counts": {"filings": int(len(d)), "firms": int(d.cik.nunique()),
               "usable": int(d.float_share_gross.notna().sum()),
               "usable_firms": int(d[d.float_share_gross.notna()].cik.nunique()),
               "flagged_share": float(d["flags"].fillna("").ne("").mean()),
               "dropped_share": float(d.dropped.mean()), "zero_debt": int((d.total_debt == 0).sum()),
               "hedgers": float((d.uses_rate_hedges == True).mean()),
               "swappers": float(((d.swap_pay_fixed.fillna(0) + d.swap_receive_fixed.fillna(0)) > 0).mean())},
    "tokens": {"main_in": sum(m["in_tokens"] for m in main), "main_out": sum(m["out_tokens"] for m in main),
               "strong_in": sum(m["in_tokens"] for m in strong), "strong_out": sum(m["out_tokens"] for m in strong),
               "n_strong": len(strong)},
    "hist": {k: np.histogram(d[k].dropna(), bins=10, range=(0, 1))[0].tolist()
             for k in ["float_share_gross", "float_share_net"]},
    "swappers": {"n": len(swap), "gross": float(swap.float_share_gross.mean()), "net": float(swap.float_share_net.mean())},
    "by_year": {int(k): float(v) for k, v in d.groupby("fy").float_share_gross.mean().items()},
    "by_year_net": {int(k): float(v) for k, v in d.groupby("fy").float_share_net.mean().items()},
    "irf": {e: [{"h": int(h), "b": float(lp.loc[h, (e, "b")]), "se": float(lp.loc[h, (e, "se")])}
                for h in lp.index] for e in ["float_share_gross", "float_share_net"]},
    "robust": [{"spec": r.spec, "firms": int(r.firms), "b": float(r.b5), "se": float(abs(r.b5 / r.t5)),
                "b4": float(r.b4), "t4": float(r.t4), "t5": float(r.t5), "mean46": float(r.mean_b4_6)}
               for r in rb.itertuples()],
    "valid": {"dev": fields("dev"), "test": fields("test")},
}
(OUT / "report_data.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
print(json.dumps({k: data[k] for k in ["counts", "tokens", "swappers", "valid"]}, indent=1))

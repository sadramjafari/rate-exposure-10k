"""Stage 6: local projections of firm investment on monetary shocks x rate exposure.

  log K(i,t+h) - log K(i,t-1) = a_i + a_{sector x quarter}
        + b_h * z(exposure_i,t-1) * shock_t + sum_c g_c * z(c_i,t-1) * shock_t + d' controls_i,t-1 + e

Shock: Bauer-Swanson (2023) orthogonalised FOMC surprise (MPS_ORTH), summed to quarters,
scaled so 1 unit = 25bp. Sector x quarter fixed effects absorb the shock's average effect, so
b_h is identified only from differences in exposure (Ottonello-Winberry / Cloyne et al. design).
Exposure = latest 10-K value dated before the quarter. SEs clustered by firm and quarter.
Run once with gross and once with net (after swaps) floating-rate share.
Usage: python -m src.lp
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from linearmodels.panel import PanelOLS
from .config import DATA, OUT

H = 8
CONTROLS = ["log_assets", "leverage", "cash_ratio", "sales_growth"]


def shocks():
    m = pd.read_excel(DATA / "shocks.xlsx", sheet_name="Monthly (update 2023)")
    m["q"] = pd.PeriodIndex(pd.to_datetime(dict(year=m.Year, month=m.Month, day=1)), freq="Q").astype(str)
    s = m.groupby("q").MPS_ORTH.sum() / 0.25
    return s.rename("shock")


def build():
    p = pd.read_parquet(DATA / "panel.parquet")
    ex = pd.read_csv(DATA / "exposure.csv", dtype={"cik": str})
    p["qp"] = pd.PeriodIndex(p.q, freq="Q")
    p = p.sort_values(["cik", "qp"])
    g = p.groupby("cik")
    p["logk"] = np.log(p.ppe.where(p.ppe > 0))
    p["log_assets"] = np.log(p.assets.where(p.assets > 0))
    p["leverage"] = p.debt / p.assets
    p["cash_ratio"] = p.cash / p.assets
    p["sales_growth"] = np.log(g.revenue.transform(lambda s: s.rolling(4).sum())).groupby(p.cik).diff(4)
    # lags (t-1) for controls and the base capital stock; require consecutive quarters
    for c in CONTROLS + ["logk"]:
        p[c + "_l1"] = g[c].shift(1).where(g.qp.shift(1) == p.qp - 1)
    for h in range(H + 1):
        lead = g.logk.shift(-h).where(g.qp.shift(-h) == p.qp + h)
        p[f"y{h}"] = 100 * (lead - p.logk_l1)
    # exposure from the latest 10-K before the quarter starts
    ex["avail"] = pd.to_datetime(ex.report_date) + pd.Timedelta(days=60)  # filing lag
    p["qstart"] = p.qp.dt.start_time
    p = pd.merge_asof(p.sort_values("qstart"), ex.sort_values("avail")[
        ["cik", "avail", "float_share_gross", "float_share_net", "st_share", "total_debt", "flags"]],
        left_on="qstart", right_on="avail", by="cik", direction="backward",
        tolerance=pd.Timedelta(days=550))
    p = p.merge(shocks(), left_on="q", right_index=True, how="inner")
    p["sic2q"] = p.sic2.astype(str) + "_" + p.q
    # winsorise outcomes and controls at 1/99
    for c in [f"y{h}" for h in range(H + 1)] + [c + "_l1" for c in CONTROLS]:
        lo, hi = p[c].quantile([0.01, 0.99])
        p[c] = p[c].clip(lo, hi)
    return p


def z(s):
    return (s - s.mean()) / s.std()


def irf(p, expo):
    rows = []
    for h in range(H + 1):
        d = p.dropna(subset=[f"y{h}", expo] + [c + "_l1" for c in CONTROLS]).copy()
        d["x"] = z(d[expo]) * d.shock
        regs = ["x"]
        for c in CONTROLS:
            d[c + "_s"] = z(d[c + "_l1"]) * d.shock
            regs += [c + "_s", c + "_l1"]
        d["qi"] = pd.PeriodIndex(d.q, freq="Q").astype(int)
        d = d.set_index(["cik", "qi"])
        m = PanelOLS(d[f"y{h}"], d[regs], entity_effects=True,
                     other_effects=d[["sic2q"]], drop_absorbed=True, check_rank=False)
        r = m.fit(cov_type="clustered", cluster_entity=True, cluster_time=True)
        rows.append({"h": h, "b": r.params["x"], "se": r.std_errors["x"], "n": r.nobs,
                     "firms": d.index.get_level_values(0).nunique()})
    return pd.DataFrame(rows)


def main():
    p = build()
    res = {e: irf(p, e) for e in ["float_share_gross", "float_share_net"]}
    tab = pd.concat({k: v.set_index("h") for k, v in res.items()}, axis=1)
    tab.to_csv(OUT / "lp_results.csv")
    print(tab.round(3).to_string())
    fig, ax = plt.subplots(figsize=(7, 4))
    for (k, v), c, lab, off in zip(res.items(), ["#c0392b", "#2c3e50"],
                                   ["Gross floating share (before swaps)", "Net floating share (after swaps)"], [-0.08, 0.08]):
        ax.plot(v.h + off, v.b, "o-", color=c, label=lab)
        ax.fill_between(v.h + off, v.b - 1.645 * v.se, v.b + 1.645 * v.se, color=c, alpha=0.15)
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xlabel("Quarters after the shock")
    ax.set_ylabel("Capital stock, % (per 1 SD exposure, 25bp shock)")
    ax.set_title("Differential capital response to a 25bp Fed tightening surprise")
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "irf_gross_vs_net.png", dpi=160)
    print("[lp] saved outputs/irf_gross_vs_net.png")


def robustness():
    """Re-estimate beta_h under alternative samples/exposures; report h=0,4,5,8 and the h=4-6 mean."""
    p = build()
    size_med = p.log_assets_l1.median()
    clean = p["flags"].fillna("").eq("")
    specs = [
        ("Baseline: gross floating share", p, "float_share_gross"),
        ("Net floating share (after swaps)", p, "float_share_net"),
        ("Short-term debt share", p, "st_share"),
        ("Excluding zero-debt firms", p[p.total_debt.fillna(0) > 0], "float_share_gross"),
        ("Unflagged filings only", p[clean], "float_share_gross"),
        ("Small firms (below median assets)", p[p.log_assets_l1 < size_med], "float_share_gross"),
        ("Large firms (above median assets)", p[p.log_assets_l1 >= size_med], "float_share_gross"),
    ]
    rows = []
    for name, d, e in specs:
        r = irf(d, e).set_index("h")
        mid = r.loc[4:6]
        rows.append({"spec": name, "firms": int(r.firms.max()), "n_h4": int(r.loc[4, "n"]),
                     **{f"b{h}": r.loc[h, "b"] for h in (0, 4, 5, 8)},
                     **{f"t{h}": r.loc[h, "b"] / r.loc[h, "se"] for h in (0, 4, 5, 8)},
                     "mean_b4_6": mid.b.mean()})
        print(f"[robust] {name}: b4={r.loc[4,'b']:.2f} (t={r.loc[4,'b']/r.loc[4,'se']:.1f}), "
              f"b5={r.loc[5,'b']:.2f} (t={r.loc[5,'b']/r.loc[5,'se']:.1f})", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(OUT / "robustness.csv", index=False)
    return out


if __name__ == "__main__":
    import sys
    if "robust" in sys.argv:
        robustness()
        sys.exit()
    main()

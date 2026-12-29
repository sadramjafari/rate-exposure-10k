"""Stage 3: automatic checks on every extracted record, a second pass for flagged ones,
and the final exposure table.

Checks:
  quote_missing   a quote is not found verbatim (after whitespace normalisation) in the filing
  floating_gt_tot floating debt exceeds total debt
  swaps_gt_tot    swap notional exceeds total debt by >20%
  xbrl_mismatch   total debt differs from the firm's XBRL-tagged debt by >25%
  sens_mismatch   100bp sensitivity implies floating debt (sens/0.01) far from extracted floating debt
Usage: python -m src.checks [--repass]   (--repass re-extracts flagged records with the strong model)
"""
import argparse, json, re
import numpy as np
import pandas as pd
from .config import SECTIONS, EXTRACT, DATA, MODEL_STRONG
from .extract import FIELDS
from .panel import xbrl_debt_at


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def quote_ok(q, text_norm):
    """Verbatim match, or (for sums stitched from several places) every substantial piece
    between '...', ';' or table bars is found verbatim."""
    if not q:
        return False
    if norm(q) in text_norm:
        return True
    pieces = [norm(p) for p in re.split(r"\.\.\.|…|;|\|", q)]
    pieces = [p for p in pieces if len(p) >= 12]
    return bool(pieces) and all(p in text_norm for p in pieces)


def check(rec, text_norm, xbrl_debt):
    flags = []
    v = {f: (rec.get(f) or {}).get("value") for f in FIELDS}
    for f in FIELDS:
        q = (rec.get(f) or {}).get("quote")
        if v[f] is None or (v[f] is False or v[f] == 0) and not q:
            continue  # absence claims ("no debt", "no hedges", "no swaps") usually have nothing to quote
        if not quote_ok(q, text_norm):
            flags.append(f"quote_missing:{f}")
    tot, fl = v["total_debt"], v["floating_debt"]
    if tot is not None and fl is not None and fl > tot * 1.02:
        flags.append("floating_gt_tot")
    for s in ("swap_pay_fixed", "swap_receive_fixed"):
        if tot and v[s] and v[s] > tot * 1.2:
            flags.append(f"swaps_gt_tot:{s}")
    if tot and xbrl_debt and abs(tot - xbrl_debt) / max(tot, xbrl_debt) > 0.25:
        flags.append("xbrl_mismatch")
    if v["sens_100bp"] and fl is not None and tot:
        implied = v["sens_100bp"] / 0.01
        net = fl - (v["swap_pay_fixed"] or 0) + (v["swap_receive_fixed"] or 0)
        # disclosed sensitivity is usually on net floating exposure; allow either and generous slack
        if min(abs(implied - fl), abs(implied - net)) > 0.5 * max(implied, fl, 1) and abs(implied - net) > 0.1 * tot:
            flags.append("sens_mismatch")
    return v, flags


def table(repass=False):
    idx = pd.read_csv(DATA / "filings.csv", dtype={"cik": str})
    rows = []
    cl = None
    for r in idx.itertuples():
        p = EXTRACT / f"{r.filing_id}.json"
        if not p.exists():
            continue
        rec = json.loads(p.read_text(encoding="utf-8"))
        tn = norm((SECTIONS / f"{r.filing_id}.txt").read_text(encoding="utf-8"))
        xd = xbrl_debt_at(r.cik, r.report_date)
        v, flags = check(rec, tn, xd)
        if repass and flags and rec["_meta"]["model"] != MODEL_STRONG:
            from .extract import client, extract_one
            cl = cl or client()
            rec = extract_one(cl, r.filing_id, MODEL_STRONG, force=True, hint="; ".join(flags))
            v, flags = check(rec, tn, xd)
        # values with an unverifiable quote are dropped
        for f in list(v):
            if f"quote_missing:{f}" in flags:
                v[f] = None
        hard = [f for f in flags if f.startswith(("floating_gt_tot", "swaps_gt_tot"))]
        rows.append({"filing_id": r.filing_id, "cik": r.cik, "fy": r.fy, "report_date": r.report_date,
                     **v, "xbrl_debt": xd, "flags": ";".join(flags), "dropped": bool(hard),
                     "model": rec["_meta"]["model"]})
    df = pd.DataFrame(rows)
    ok = ~df.dropped & df.total_debt.gt(0)
    df["float_share_gross"] = np.where(ok, (df.floating_debt / df.total_debt).clip(0, 1), np.nan)
    net = df.floating_debt - df.swap_pay_fixed.fillna(0) + df.swap_receive_fixed.fillna(0)
    df["float_share_net"] = np.where(ok, (net / df.total_debt).clip(0, 1), np.nan)
    df["st_share"] = np.where(ok, (df.debt_due_1y / df.total_debt).clip(0, 1), np.nan)
    # firms with zero debt: no exposure by construction
    zero = df.total_debt.eq(0)
    df.loc[zero, ["float_share_gross", "float_share_net", "st_share"]] = 0.0
    df.to_csv(DATA / "exposure.csv", index=False)
    print(f"[checks] {len(df)} records; flagged {df['flags'].ne('').mean():.1%}; dropped {df.dropped.mean():.1%}")
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repass", action="store_true")
    table(ap.parse_args().repass)

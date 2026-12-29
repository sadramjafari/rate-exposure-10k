"""Stage 4: validate the LLM extraction against reference labels.

  python -m src.validate sample    draw 100 filings (stratified by sector and year), split 30 dev / 70 test
  python -m src.validate code      label filings by hand in the terminal (resumable)
  python -m src.validate score dev|test   compare extraction with the labels, write validation/report_<split>.md

The labelling tool never shows the model's output. The test set is scored once, after the prompt is
fixed. The labels now in validation/labels.csv were produced by a language model, not by a person;
the note column says so for each row.
"""
import json, os, random, sys, subprocess
import numpy as np
import pandas as pd
from .config import DATA, VALID, SECTIONS, EXTRACT, SEED
from .extract import FIELDS, PROMPT_VERSION

HAND = VALID / "labels.csv"
NUM = [f for f in FIELDS if f != "uses_rate_hedges"]


def sample():
    idx = pd.read_csv(DATA / "filings.csv", dtype={"cik": str})
    s = pd.read_csv(DATA / "sample.csv", dtype={"cik": str})
    idx = idx.merge(s[["cik", "sic"]], on="cik")
    idx = idx[idx.filing_id.map(lambda f: (SECTIONS / f"{f}.txt").exists())]
    idx["stratum"] = idx.sic.astype(str).str[:1] + "_" + (idx.fy >= 2018).astype(str)
    rng = np.random.default_rng(SEED)
    # one filing per firm at most, proportional allocation across strata
    idx = idx.sample(frac=1, random_state=SEED).drop_duplicates("cik")
    picked = idx.groupby("stratum", group_keys=False).apply(
        lambda g: g.head(max(1, round(100 * len(g) / len(idx)))))
    picked = picked.sample(n=min(100, len(picked)), random_state=SEED)
    ids = picked.filing_id.tolist()
    random.Random(SEED).shuffle(ids)
    (VALID / "dev_ids.txt").write_text("\n".join(ids[:30]))
    (VALID / "test_ids.txt").write_text("\n".join(ids[30:]))
    print(f"[validate] {len(ids)} filings: 30 dev, {len(ids) - 30} test")


def ask(prompt, boolean=False):
    while True:
        a = input(prompt).strip().lower()
        if a in ("", "na", "null", "-"):
            return None
        if boolean:
            if a in ("y", "yes", "t", "1"):
                return True
            if a in ("n", "no", "f", "0"):
                return False
        else:
            try:
                return float(a.replace(",", ""))
            except ValueError:
                pass
        print("  ? enter a number in $ millions (or y/n), blank if not stated")


def code():
    ids = (VALID / "dev_ids.txt").read_text().split() + (VALID / "test_ids.txt").read_text().split()
    done = pd.read_csv(HAND) if HAND.exists() else pd.DataFrame(columns=["filing_id"])
    todo = [i for i in ids if i not in set(done.filing_id)]
    print(f"{len(done)} coded, {len(todo)} to go. Values in $ millions as of fiscal year-end.\n"
          "Blank = not stated / can't tell. Ctrl+C to stop; progress is saved after each filing.\n")
    for fid in todo:
        path = SECTIONS / f"{fid}.txt"
        print(f"=== {fid} === opening {path}")
        if os.name == "nt":
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", str(path)])
        row = {"filing_id": fid}
        for f in NUM:
            row[f] = ask(f"  {f}: ")
        row["uses_rate_hedges"] = ask("  uses_rate_hedges (y/n): ", boolean=True)
        row["minutes"] = ask("  minutes spent: ")
        row["note"] = input("  note (optional): ")
        done = pd.concat([done, pd.DataFrame([row])], ignore_index=True)
        done.to_csv(HAND, index=False)
        print()


def close(a, b, tol=0.05, zero_is_null=False):
    if zero_is_null:  # for swaps, "0 outstanding" and "not reported" both mean no swaps
        a = None if a is not None and not pd.isna(a) and a == 0 else a
        b = None if b is not None and not pd.isna(b) and b == 0 else b
    if a is None or b is None or pd.isna(a) or pd.isna(b):
        return (a is None or pd.isna(a)) and (b is None or pd.isna(b))
    return abs(a - b) <= tol * max(abs(b), 1.0)


def share(r, num):
    t = r.get("total_debt")
    if t is None or pd.isna(t) or t <= 0 or r.get(num) is None or pd.isna(r.get(num)):
        return np.nan
    if num == "net":
        n = r["floating_debt"] - (0 if pd.isna(r.get("swap_pay_fixed")) else r["swap_pay_fixed"]) \
            + (0 if pd.isna(r.get("swap_receive_fixed")) else r["swap_receive_fixed"])
        return min(max(n / t, 0), 1)
    return min(max(r[num] / t, 0), 1)


def score(split):
    ids = (VALID / f"{split}_ids.txt").read_text().split()
    hand = pd.read_csv(HAND).set_index("filing_id")
    exposure = pd.read_csv(DATA / "exposure.csv").set_index("filing_id") if (DATA / "exposure.csv").exists() else None
    rows = []
    for fid in ids:
        if fid not in hand.index or not (EXTRACT / f"{fid}.json").exists():
            continue
        h = hand.loc[fid].to_dict()
        if exposure is not None and fid in exposure.index:   # post-check values (bad quotes dropped)
            m = {f: exposure.loc[fid, f] for f in FIELDS}
        else:
            rec = json.loads((EXTRACT / f"{fid}.json").read_text())
            m = {f: rec[f]["value"] for f in FIELDS}
        h["net"] = h["floating_debt"]
        m["net"] = m["floating_debt"]
        rows.append({"filing_id": fid, **{f"h_{k}": v for k, v in h.items()}, **{f"m_{k}": v for k, v in m.items()},
                     "h_gross": share(h, "floating_debt"), "m_gross": share(m, "floating_debt"),
                     "h_netshare": share(h, "net"), "m_netshare": share(m, "net")})
    d = pd.DataFrame(rows)
    for c in ["h_swap_pay_fixed", "m_swap_pay_fixed", "h_swap_receive_fixed", "m_swap_receive_fixed"]:
        d[c] = pd.to_numeric(d[c], errors="coerce").replace(0, np.nan)  # 0 swaps == none reported
    out = [f"# Validation report: {split} set ({len(d)} filings, prompt {PROMPT_VERSION})\n",
           "| Field | Stated in filing (label) | Model found it | Exact within 5% | Wrongly reported when absent |",
           "|---|---|---|---|---|"]
    for f in NUM:
        hp, mp = d[f"h_{f}"].notna(), d[f"m_{f}"].notna()
        ok = [close(a, b) for a, b in zip(d[f"m_{f}"], d[f"h_{f}"])]
        out.append(f"| {f} | {hp.mean():.0%} | {(mp & hp).sum()}/{hp.sum()} | "
                   f"{np.mean(np.array(ok)[hp.values]) if hp.any() else float('nan'):.0%} | {(mp & ~hp).sum()} |")
    hb, mb = d.h_uses_rate_hedges, d.m_uses_rate_hedges
    both = hb.notna() & mb.notna()
    tp = ((hb == True) & (mb == True) & both).sum()
    prec = tp / max(((mb == True) & both).sum(), 1)
    rec = tp / max(((hb == True) & both).sum(), 1)
    out += ["", f"**Uses rate hedges:** precision {prec:.0%}, recall {rec:.0%} ({both.sum()} filings where both coded)", ""]
    for s, lab in [("gross", "Gross floating share"), ("netshare", "Net floating share")]:
        ok = d[f"h_{s}"].notna() & d[f"m_{s}"].notna()
        err = (d.loc[ok, f"m_{s}"] - d.loc[ok, f"h_{s}"]).abs()
        out.append(f"**{lab}:** {ok.sum()} filings, mean abs error {err.mean():.3f}, "
                   f"within 5pp {(err <= 0.05).mean():.0%}")
    out += ["", "## Disagreements", "",
            "| filing | field | label | model |", "|---|---|---|---|"]
    for r in d.itertuples():
        for f in NUM:
            a, b = getattr(r, f"m_{f}"), getattr(r, f"h_{f}")
            if not close(a, b):
                out.append(f"| {r.filing_id} | {f} | {b} | {a} |")
    (VALID / f"report_{split}.md").write_text("\n".join(out), encoding="utf-8")
    d.to_csv(VALID / f"comparison_{split}.csv", index=False)
    print("\n".join(out[:15]))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "score"
    {"sample": sample, "code": code}.get(cmd, lambda: score(sys.argv[2] if len(sys.argv) > 2 else "dev"))()

"""Stage 2: LLM extraction of interest-rate exposure, with a quoted source for every number.

Needs GEMINI_API_KEY (in .env). Outputs data/extracted/<filing_id>.json (committed, so results
can be reproduced without paying for the API again).
Usage: python -m src.extract [--ids validation/dev_ids.txt] [--model fast|strong] [--force]
"""
import argparse, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
from .config import SECTIONS, EXTRACT, DATA, MODEL_FAST, MODEL_STRONG

PROMPT_VERSION = "v3"  # v3: trimmed input + minimal thinking

SYSTEM = """You extract interest-rate exposure data from a US company's 10-K (annual report).
You receive Item 7A and the debt, derivatives and other rate-related passages of ONE filing.
Report values as of the fiscal year-end balance sheet date of THIS filing (not the prior year column).
Ignore amounts that describe the position after year-end (subsequent events, refinancings, pro forma
"after the amendment" balances); if a sensitivity is only given for post-year-end balances, use null.
If the company has no swaps of a type, report 0 for that swap field.

Rules:
- All amounts in millions of US dollars. Convert thousands (divide by 1000) and billions.
- Only report a number the text states or that follows by simple addition of stated items
  (e.g. term loan + drawn revolver = floating debt). Never guess. If not determinable, use null.
- total_debt: principal of all borrowings (short- and long-term, incl. current portion; exclude
  operating leases; finance leases may be included). Prefer face/principal over carrying value.
- floating_debt: principal outstanding at variable/floating rates (term loans, drawn revolvers,
  commercial paper, floating-rate notes) BEFORE any swaps. Undrawn facilities count as 0.
- swap_pay_fixed: notional of swaps that convert floating debt to fixed (company pays fixed).
- swap_receive_fixed: notional of swaps that convert fixed debt to floating (company receives fixed).
- debt_due_1y: principal maturing within 12 months (current portion of LT debt + short-term debt).
- sens_100bp: change in annual pre-tax interest expense (or earnings) for a 100 basis point rate
  change, as disclosed. If they disclose another size (e.g. 50bp, 10%), report it in sens_raw and
  scale to 100bp only if the scaling is linear and unambiguous.
- uses_rate_hedges: true if the company has interest-rate derivatives outstanding at year-end,
  false if it states it has none or describes only fixed-rate debt with no derivatives, null if unclear.
- For each non-null value give `quote`: an EXACT, verbatim snippet (10-40 words) copied from the text
  that supports it. Copy characters exactly; do not paraphrase or fix typos.
Return ONLY a JSON object matching the schema."""

FIELDS = ["total_debt", "floating_debt", "swap_pay_fixed", "swap_receive_fixed",
          "debt_due_1y", "sens_100bp", "uses_rate_hedges"]

SCHEMA = {
    "type": "object",
    "properties": {
        **{f: {"type": "object",
               "properties": {"value": {"type": ["number", "boolean", "null"] if f == "uses_rate_hedges" else ["number", "null"]},
                              "quote": {"type": ["string", "null"]}},
               "required": ["value", "quote"], "additionalProperties": False}
           for f in FIELDS},
        "sens_raw": {"type": ["string", "null"]},
        "fiscal_year_end": {"type": ["string", "null"]},
        "notes": {"type": ["string", "null"]},
    },
    "required": FIELDS + ["sens_raw", "fiscal_year_end", "notes"],
    "additionalProperties": False,
}


KEEP = re.compile(r"interest rate|variable|floating|libor|sofr|prime|base rate|swap|hedg|derivative|"
                  r"debt|notes? (payable|due)|senior notes|debenture|borrow|loan|credit (facility|agreement)|"
                  r"revolv|commercial paper|matur|principal|hypothetical|basis point|fixed[- ]rate|"
                  r"current portion|indebtedness", re.I)
DROP = re.compile(r"gross margin|percentage of (net )?(sales|revenue)|effective (income )?tax rate|"
                  r"exhibit|incorporated by reference|foreign currency|exchange rate", re.I)


def trim(text):
    """Keep only rate/debt-relevant paragraphs and tables (cuts input tokens roughly in half).
    Paragraphs are blank-line separated; a [TABLE] block is kept whole if any line matches."""
    out, blocks = [], re.split(r"\n\s*\n", text)
    for b in blocks:
        s = b.strip()
        if not s:
            continue
        if s.startswith("==="):
            out.append(s)
        elif KEEP.search(s) and not (DROP.search(s) and not re.search(r"interest rate|swap|debt|borrow", s, re.I)):
            out.append(s)
    return "\n\n".join(out)


def thinking(model):
    """Hidden reasoning is billed as output and was ~3,900 tokens/filing at the default level.
    'minimal' for the main pass; 3.8 Flash has no 'minimal', so the second look uses 'low'."""
    from google.genai import types
    return types.ThinkingConfig(thinking_level="low" if "3.8" in model else "minimal")


def client():
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY is not set: put it in .env. See README > Setup.")
    from google import genai
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def extract_one(cl, fid, model, force=False, hint=None):
    out = EXTRACT / f"{fid}.json"
    if out.exists() and not force:
        return json.loads(out.read_text(encoding="utf-8"))
    text = trim((SECTIONS / f"{fid}.txt").read_text(encoding="utf-8"))
    user = f"<filing id='{fid}'>\n{text}\n</filing>"
    if hint:
        user += f"\n\nA first pass failed these automatic checks; re-read carefully:\n{hint}"
    import time
    from google.genai import types, errors
    for attempt in range(6):  # Gemini returns 503 "high demand" at busy times; back off and retry
        try:
            resp = cl.models.generate_content(
                model=model, contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM, temperature=0, thinking_config=thinking(model),
                    response_mime_type="application/json", response_json_schema=SCHEMA),
            )
            break
        except errors.ServerError:
            if attempt == 5:
                raise
            time.sleep(30 * 2 ** attempt)
    rec = json.loads(resp.text)
    u = resp.usage_metadata
    rec["_meta"] = {"filing_id": fid, "model": model, "prompt": PROMPT_VERSION,
                    "in_tokens": u.prompt_token_count, "out_tokens": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)}
    out.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids")
    ap.add_argument("--model", default="fast", choices=["fast", "strong"])
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    ids = (open(a.ids).read().split() if a.ids
           else pd.read_csv(DATA / "filings.csv").filing_id.tolist())
    ids = [i for i in ids if (SECTIONS / f"{i}.txt").exists()]
    model = MODEL_FAST if a.model == "fast" else MODEL_STRONG
    cl = client()

    def run(fid):
        try:
            extract_one(cl, fid, model, a.force)
        except Exception as e:
            print("[extract] fail", fid, e)

    with ThreadPoolExecutor(a.workers) as ex:
        for k, _ in enumerate(ex.map(run, ids)):
            if k % 100 == 0:
                print(f"[extract] {k}/{len(ids)}")

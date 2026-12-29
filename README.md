# Floating, fixed or hedged? Measuring firms' interest-rate exposure from 10-K filings

By Sadra Mashhadijafari.

**Question.** When the Fed surprises markets with a tightening, do firms whose debt floats cut
investment more than firms on fixed rates, and does hedging with interest-rate swaps remove the
difference?

Standard firm databases don't record how much of a firm's debt is floating, or whether swaps turn
it into fixed-rate debt. That information sits in the text and tables of annual reports. This
project:

1. **Builds** the measure from about 3,000 10-K filings with an LLM extraction pipeline that must
   quote its source for every number.
2. **Verifies** it, first with automatic checks (quotes must exist in the filing, numbers must be
   consistent with each other and with XBRL balance-sheet data), then against reference labels for
   a development set and a separate test set.
3. **Uses** it in firm-level local projections with high-frequency monetary policy shocks,
   comparing exposure **before** and **after** swaps.

> **Data built:** 3,429 10-Ks from 300 randomly drawn firms (FY2012–2023), and a quarterly panel of
> 19,747 firm-quarters (PP&E coverage 89%, capex 84%). Item 7A is present in 67% of filings
> (smaller reporting companies may omit it), and debt passages are found in 92%. The validation
> sample is 98 filings (30 dev / 68 test; proportional stratified rounding gave 98, not 100).
>
> **Extraction done:** all 3,429 filings, Gemini 3.6 Flash in batch mode, plus a second look by
> Gemini 3.8 Flash on the 16.8% the checks flagged. Total API cost about $10. After checks, 8.7% of
> filings stay flagged and 0.1% are dropped; 2,471 filings (293 firms) have a usable exposure share.
>
> **Status:** the extraction is checked against labels for 41 filings (10 dev, 31 test). A language
> model made those labels, not a person. The capital-response estimate does **not** survive
> robustness checks (see below), so there is no robust result yet.

## Pipeline

```
EDGAR submissions API ──► 300 random non-financial NYSE/Nasdaq firms, FY2012–2023
        │
        ├─► 10-K HTML ──► section finder (Item 7A + debt/derivative notes, ~5% of the filing)
        │                       │
        │                       ▼
        │              LLM extraction (JSON schema; every value needs a verbatim quote)
        │                       │
        │                       ▼
        │              automatic checks ──flagged──► re-extract with a stronger model
        │                       │                     (still failing → set to missing)
        │                       ▼
        │              exposure.csv: gross & net floating share, short-term debt share
        │
        └─► XBRL companyfacts ──► quarterly panel (PP&E, capex, assets, cash, debt, sales)
                                        │
Bauer–Swanson (2023) FOMC surprises ────┴──► local projections ──► IRF: gross vs net exposure
```

| Stage | Module | What it does |
|---|---|---|
| 1 | `src/edgar.py` | Draws the firm sample (seeded), downloads every 10-K and the XBRL facts. |
| 1b | `src/sections.py` | Converts HTML to text (tables kept as rows) and keeps Item 7A, the debt and derivative footnotes, and any paragraph about floating rates or swaps. |
| 2 | `src/extract.py`, `src/batch.py` | Trims each filing to rate- and debt-relevant paragraphs, then calls Gemini (minimal reasoning, Batch API at half price, ~500-filing chunks to stay under the account's batch quota) with a fixed JSON schema: total debt, floating debt, pay-fixed and receive-fixed swap notionals, debt due within a year, 100bp sensitivity, hedge use. Each value comes with a verbatim quote, and missing values stay null. |
| 3 | `src/checks.py` | Verifies quotes word for word, checks floating ≤ total, swaps ≤ 1.2 × total, total debt vs XBRL (±25%), and the 100bp sensitivity against floating debt. Flagged filings get a second pass with a stronger model. Values with an unverifiable quote are dropped. |
| 4 | `src/validate.py` | Draws a stratified sample of 100 filings, provides a terminal labelling tool (which never shows the model's answer), and scores dev and test sets. |
| 5 | `src/panel.py` | Builds a quarterly panel from XBRL. Year-to-date cash-flow items are differenced into quarters. |
| 6 | `src/lp.py` | Runs local projections with firm and sector×quarter fixed effects; SEs clustered by firm and quarter. |

### Measures

- **Gross floating share** = floating-rate debt ÷ total debt
- **Net floating share** = (floating debt − pay-fixed swaps + receive-fixed swaps) ÷ total debt
- **Short-term share** = debt due within 12 months ÷ total debt

### Specification

For h = 0,…,8 quarters:

    100·[log K(i,t+h) − log K(i,t−1)] = α_i + α_{s,t} + β_h · z(exposure_i,t−1) · shock_t
                                         + Σ_c γ_c · z(c_i,t−1) · shock_t + δ′ c_i,t−1 + ε

- K is net PP&E.
- The shock is Bauer–Swanson's orthogonalised FOMC surprise, summed to quarters and scaled so
  1 = 25bp.
- Controls c are log assets, leverage, cash/assets, and sales growth.
- Sector×quarter fixed effects absorb the average effect of the shock, so β_h is identified only
  from cross-firm differences in exposure, as in Ottonello & Winberry (2020) and Cloyne et al.
  (2023).
- Exposure comes from the latest 10-K available before the quarter, with a 60-day filing lag.

## Results

### Validation

**Development set: 10 filings, LLM-made labels, prompt v3** (`validation/report_dev.md`, scored before
the final extraction run, so scoring it again changes a few entries):

| Field | Found when stated | Within 5% of label |
|---|---|---|
| Total debt | 8/8 | 100% |
| Floating debt | 9/9 | 89% |
| Debt due within 1 year | 6/6 | 67% |
| 100bp sensitivity | 4/4 | 100% |
| Uses rate hedges | 5/5 correct | |

The gross floating share is within 5 percentage points of the label in 6 of 7 filings (mean
absolute error 0.01). Most disagreements are debatable labelling choices (e.g. whether finance
leases count as debt due within a year), not clear model errors. Ten filings is a small sample,
and the labels are not independent of an LLM.

**Test set: 31 filings, coded once, blind to the model's answers, scored once**
(`validation/report_test.md`). Only the three fields the regression uses were coded (total
debt, floating debt, hedge use), so the other rows of the report are not meaningful:

| Field | Found when stated | Within 5% of label |
|---|---|---|
| Total debt | 17/19 | 84% |
| Floating debt | 17/19 | 89% |
| **Gross floating share** | 13 filings | **13/13 within 5pp** (mean abs error 0.001) |

Hedge use was coded in only 2 filings, too few to score. Most "reported when absent" cases are
filings where the coder's excerpt was cut short and the model, which saw more text, reported a
value. They are not clear model errors. The labels come from a language model, so this
check is not independent. Labels made by a person are the next step.

**Token cost per filing** went from ~7,000 in / 3,900 out (full text, default reasoning) to
~4,550 in / 430 out (trimmed text, minimal reasoning), with no loss on the dev set.

### Exposure in the sample

- 452 filings report no debt at all (exposure set to 0).
- 21.8% of filings report rate hedges, and 16.8% report swaps. Among pay-fixed swappers, swaps
  cut the floating share by 35 percentage points on average, so gross and net exposure differ a
  lot for hedgers. But hedgers are a minority, so the two measures are close in the full sample.

### Differential response of capital

![IRF](outputs/irf_gross_vs_net.png)

β_h, percentage-point difference in capital growth per 1 SD of exposure after a 25bp tightening
surprise (`outputs/lp_results.csv`; ~5,000 firm-quarters, ~220 firms):

| h (quarters) | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| Gross share | 0.76 | 1.34 | 1.65 | 1.44 | **4.01** | **4.57** | 3.85 | 0.54 | 2.81 |
| (s.e.) | 0.78 | 1.62 | 1.80 | 2.16 | 1.83 | 1.87 | 2.47 | 2.88 | 3.01 |
| Net share | 0.86 | 1.30 | 1.45 | 1.13 | **3.48** | **3.83** | 2.95 | 0.52 | 3.12 |
| (s.e.) | 0.80 | 1.53 | 1.81 | 2.00 | 1.62 | 1.71 | 2.57 | 2.77 | 2.87 |

Bold: |t| > 2.

**Reading (baseline only; see robustness below):** the sign is the opposite of the simple
cash-flow story. Firms with more
floating-rate debt do not cut capital more after a tightening; if anything their capital grows
relatively faster 4–5 quarters out, and the net (after-swap) estimate is a little smaller than
the gross one. This should not be read as a causal finding yet:

- Floating-rate borrowers are mostly bank-financed firms with credit lines. Their exposure may
  proxy for access to bank credit, which can cushion a tightening, rather than for rate risk.
- The bands are wide (few independent shocks, ~220 firms), and only two horizons clear |t| > 2.
- The exposure measure is validated only on a small, LLM-coded set.

### Robustness: the baseline result does not hold

`python -m src.lp robust` → `outputs/robustness.csv`. β at h = 4 and 5 (t-statistics in brackets):

| Specification | Firms | β₄ | β₅ | Mean β₄–₆ |
|---|---|---|---|---|
| Baseline: gross floating share | 221 | 4.01 [2.2] | 4.57 [2.4] | 4.14 |
| Net floating share (after swaps) | 221 | 3.48 [2.2] | 3.83 [2.2] | 3.42 |
| Short-term debt share | 223 | −0.17 [−0.1] | −2.05 [−0.4] | −1.23 |
| Excluding zero-debt firms | 212 | 3.27 [1.8] | 3.86 [2.3] | 3.47 |
| **Unflagged filings only** | 212 | **−0.27 [−0.2]** | **−0.41 [−0.2]** | −0.65 |
| Small firms (below median assets) | 102 | −0.83 [−0.1] | 1.15 [0.1] | −2.65 |
| Large firms (above median assets) | 150 | 1.10 [0.6] | 0.69 [0.4] | 0.81 |

**Conclusion:** the positive baseline estimate is not robust.

- It vanishes when the ~9% of filings that failed an automatic check are dropped. That points
  to extraction noise in a small set of records, not an economic effect.
- It also vanishes within each firm-size half, so part of it is a composition effect between
  small and large firms.
- The short-term debt share, an alternative refinancing-risk exposure, shows nothing either.

This sample therefore shows **no robust differential capital response to
floating-rate exposure**. The project's contribution is the measurement pipeline and its
validation. Closing the gap to a finding needs more firms (power), a human-checked look at the
flagged filings, and a control for access to bank credit (e.g. undrawn revolver capacity,
which would need one more extracted field).

## Limitations

- About 12 years of quarterly shocks gives few independent events, so the bands are wide.
- The sample is US-listed firms only. Extending to ECB shocks (Jarociński & Karadi 2020) and
  European filings is a natural next step.
- 10-K values are annual snapshots, so exposure changes within the year are not observed.
- Disclosure quality varies: smaller firms often describe debt only qualitatively, and those
  values stay missing rather than imputed.

## Setup and reproduction

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
set SEC_USER_AGENT=Your Name your@email      # SEC asks automated clients to identify themselves
rem Gemini key: put GEMINI_API_KEY=... in a .env file in the project root (gitignored);
rem only needed for the extraction steps
python -m src.batch run                      # full extraction via the Batch API (~$9 at 2026 prices)
python -m src.batch run --ids data\flagged_ids.txt --model strong --force   # second look

python run.py data          # download & build (about 1–2 hours, rate-limited by SEC)
python run.py sample        # validation sample
python run.py code          # label filings by hand
python run.py extract-dev   # iterate on the prompt using dev only
python run.py score-dev
python run.py extract       # full run + checks + re-pass
python run.py score-test    # once, after prompts are frozen
python run.py estimate
```

LLM outputs are committed in `data/extracted/`, so `checks`, `score` and `estimate` run
without API calls. `estimate` also needs `data/panel.parquet`, which `python run.py data` builds.

## References

- Bauer, M. D., & Swanson, E. T. (2023). A reassessment of monetary policy surprises and high-frequency identification. *NBER Macroeconomics Annual*, 37.
- Cloyne, J., Ferreira, C., Froemel, M., & Surico, P. (2023). Monetary policy, corporate finance, and investment. *JEEA*, 21(6).
- Ottonello, P., & Winberry, T. (2020). Financial heterogeneity and the investment channel of monetary policy. *Econometrica*, 88(6).
- Ippolito, F., Ozdagli, A. K., & Perez-Orive, A. (2018). The transmission of monetary policy through bank lending: The floating rate channel. *JME*, 95.

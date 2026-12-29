"""One entry point for the whole pipeline.

  python run.py data        sample firms, download 10-Ks + XBRL, cut sections, build panel, get shocks
  python run.py sample      draw the 100-filing validation set (30 dev / 70 test)
  python run.py code        label the validation filings by hand (interactive)
  python run.py extract-dev LLM extraction on the dev set only (for prompt iteration)
  python run.py score-dev   score dev-set extraction against the labels
  python run.py extract     LLM extraction on all filings, then checks + strong-model re-pass
  python run.py score-test  final, one-time test-set score
  python run.py estimate    local projections + chart
"""
import subprocess, sys, requests
PY = sys.executable


def m(mod, *args):
    subprocess.run([PY, "-u", "-m", mod, *args], check=True)


def shocks():
    from src.config import DATA, SHOCK_URL
    p = DATA / "shocks.xlsx"
    if not p.exists():
        p.write_bytes(requests.get(SHOCK_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=60).content)


STEPS = {
    "data": lambda: (m("src.edgar"), m("src.sections"), m("src.panel"), shocks()),
    "sample": lambda: m("src.validate", "sample"),
    "code": lambda: m("src.validate", "code"),
    "extract-dev": lambda: (m("src.extract", "--ids", "validation/dev_ids.txt"), m("src.checks")),
    "score-dev": lambda: m("src.validate", "score", "dev"),
    "extract": lambda: (m("src.extract"), m("src.checks", "--repass")),
    "score-test": lambda: m("src.validate", "score", "test"),
    "estimate": lambda: m("src.lp"),
}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in STEPS:
        sys.exit(__doc__)
    STEPS[sys.argv[1]]()

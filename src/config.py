"""Project-wide settings."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"            # downloaded filings (gitignored)
SECTIONS = DATA / "sections"  # extracted 10-K sections (gitignored)
XBRL = DATA / "xbrl"          # companyfacts JSON (gitignored)
EXTRACT = DATA / "extracted"  # LLM outputs, one JSON per filing (committed)
VALID = ROOT / "validation"
OUT = ROOT / "outputs"
for p in (RAW, SECTIONS, XBRL, EXTRACT, VALID, OUT):
    p.mkdir(parents=True, exist_ok=True)

# SEC asks automated clients to identify themselves. Set SEC_USER_AGENT to
# "Your Name your@email" before running; the default is a generic label.
SEC_USER_AGENT = os.environ.get("SEC_USER_AGENT", "rate-exposure research script admin@example.org")
SEC_SLEEP = 0.12  # stay under SEC's 10 requests/second limit

SAMPLE_SIZE = 300
SEED = 20270115
FIRST_FY, LAST_FY = 2012, 2023

# Extraction models: a cheap model for every filing, a stronger one for flagged records.
# Keys live in a gitignored .env file (KEY=value lines); real environment variables win.
_env = ROOT / ".env"
if _env.exists():
    for _l in _env.read_text(encoding="utf-8").splitlines():
        if "=" in _l and not _l.lstrip().startswith("#"):
            _k, _v = _l.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"'))

# Gemini Pro models aren't offered to new API accounts, so the "strong" pass uses the newest Flash.
MODEL_FAST = os.environ.get("MODEL_FAST", "gemini-3.6-flash")
MODEL_STRONG = os.environ.get("MODEL_STRONG", "gemini-3.8-flash")
MAX_SECTION_CHARS = 60_000

SHOCK_URL = "https://www.frbsf.org/wp-content/uploads/monetary-policy-surprises-data.xlsx"

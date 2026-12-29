"""Stage 1b: cut each 10-K down to the passages that describe debt and interest-rate risk.

Keeps (a) Item 7A, (b) the debt / borrowings footnote, (c) the derivatives / hedging
footnote, and (d) any other paragraph that mentions floating rates or interest-rate swaps.
Output: data/sections/<filing_id>.txt
Usage: python -m src.sections
"""
import re, warnings
import pandas as pd
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
from .config import RAW, SECTIONS, DATA, MAX_SECTION_CHARS

KEY = re.compile(
    r"(variable[- ]rate|floating[- ]rate|interest rate swap|LIBOR|SOFR|prime rate|"
    r"term loan|revolving credit|basis points|hypothetical (?:\d+|one|ten)|"
    r"fixed[- ]rate (?:debt|notes|borrowings)|maturities of (?:long-term )?debt|cash flow hedge)",
    re.I)
ITEM7A = re.compile(r"item\s*7a\.?\s*[\-–—:.]?\s*quantitative\s+and\s+qualitative", re.I)
ITEM8 = re.compile(r"item\s*8\.?\s*[\-–—:.]?\s*financial\s+statements", re.I)
DEBT_HEAD = re.compile(r"^\s*(?:note\s+)?\d{0,2}[.:\s\-–—]*\s*(long[- ]term\s+debt|debt|borrowings|"
                       r"credit\s+(?:facilities|agreement)|notes\s+payable|financing\s+arrangements|"
                       r"derivative|financial\s+instruments)", re.I)


def html_to_text(raw: bytes) -> str:
    soup = BeautifulSoup(raw, "lxml")
    for t in soup(["script", "style", "ix:header"]):
        t.decompose()
    for t in soup.select('[style*="display:none"], [style*="display: none"]'):
        t.decompose()
    # tables -> pipe-separated rows so numbers stay attached to their labels
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            cells = [c for c in cells if c and c not in ("$", ")", "%")]
            if cells:
                rows.append(" | ".join(cells))
        table.replace_with("\n[TABLE]\n" + "\n".join(rows) + "\n[/TABLE]\n")
    text = soup.get_text("\n")
    text = re.sub(r"\xa0", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text)


def item7a(text):
    hits = [m.start() for m in ITEM7A.finditer(text)]
    if not hits:
        return ""
    # the last occurrence is usually the body (first is the table of contents)
    for start in reversed(hits):
        end_m = ITEM8.search(text, start + 200)
        chunk = text[start:end_m.start() if end_m else start + 15000]
        if len(chunk) > 400:
            return chunk[:15000]
    return ""


def footnotes(text):
    paras = [p for p in re.split(r"\n\s*\n|\n(?=[A-Z(])", text) if len(p.strip()) > 2]
    keep, take = [], 0
    for p in paras:
        if len(p) > 6000:  # giant blobs are boilerplate or metadata
            continue
        if DEBT_HEAD.match(p[:120]) and len(p) < 200:
            take = 12  # header line -> take the following paragraphs
            keep.append(p)
            continue
        if take > 0:
            keep.append(p)
            take -= 1
        elif KEY.search(p):
            keep.append(p)
    return "\n\n".join(keep)


def cut(fid, raw_bytes=None):
    out = SECTIONS / f"{fid}.txt"
    if out.exists():
        return
    text = html_to_text(raw_bytes if raw_bytes is not None else (RAW / f"{fid}.html").read_bytes())
    a = item7a(text)
    b = footnotes(text)
    body = f"=== ITEM 7A ===\n{a}\n\n=== DEBT, DERIVATIVES AND RATE-RELATED PASSAGES ===\n{b}"
    out.write_text(body[:MAX_SECTION_CHARS], encoding="utf-8")


def cut_and_delete():
    """Cut every downloaded filing, then delete the raw HTML (full 10-Ks take ~2 MB each;
    the sections are ~5% of that). Raw files can be re-downloaded if ever needed."""
    files = sorted(RAW.glob("*.html"))
    for i, p in enumerate(files):
        b = p.read_bytes()
        if len(b) == 0:
            p.unlink()
            continue
        try:
            cut(p.stem, b)
            p.unlink()
        except Exception as e:
            print("[sections] fail", p.stem, e)
        if i % 200 == 0:
            print(f"[sections] {i}/{len(files)}")


if __name__ == "__main__":
    cut_and_delete()

"""Build reports/report.html: inject outputs/report_data.json into the template.
Usage: python -m src.report_data && python -m src.build_report"""
from .config import ROOT, OUT

tpl = (ROOT / "reports" / "report_template.html").read_text(encoding="utf-8")
data = (OUT / "report_data.json").read_text(encoding="utf-8")
(ROOT / "reports" / "report.html").write_text(tpl.replace("__DATA__", data), encoding="utf-8")
print("[report] wrote reports/report.html")

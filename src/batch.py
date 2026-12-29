"""Batch extraction through the Gemini Batch API (half the price of normal calls; results
usually within hours, guaranteed within 24h). Writes the same data/extracted/<id>.json files
as extract.py, so checks/scoring/regression are unchanged.

Usage:
  python -m src.batch run [--ids FILE] [--model fast|strong] [--force]      # all, in ~500-filing chunks
  python -m src.batch submit [--ids FILE] [--model fast|strong] [--force]   # uploads + starts one job
  python -m src.batch collect                                              # waits, then saves results
The job name is kept in data/batch_job.txt so `collect` can be re-run after a restart.
"""
import argparse, json, sys, time
import pandas as pd
from .config import SECTIONS, EXTRACT, DATA, MODEL_FAST, MODEL_STRONG
from .extract import SYSTEM, SCHEMA, PROMPT_VERSION, trim, client

JOB = DATA / "batch_job.txt"
JSONL = DATA / "batch_requests.jsonl"


def request(fid, model):
    text = trim((SECTIONS / f"{fid}.txt").read_text(encoding="utf-8"))
    level = "low" if "3.8" in model else "minimal"
    return {"key": fid, "request": {
        "contents": [{"role": "user", "parts": [{"text": f"<filing id='{fid}'>\n{text}\n</filing>"}]}],
        "system_instruction": {"parts": [{"text": SYSTEM}]},
        "generation_config": {"temperature": 0, "response_mime_type": "application/json",
                              "response_json_schema": SCHEMA,
                              "thinking_config": {"thinking_level": level}}}}


def submit(ids, model):
    with open(JSONL, "w", encoding="utf-8") as f:
        for fid in ids:
            f.write(json.dumps(request(fid, model)) + "\n")
    cl = client()
    up = cl.files.upload(file=str(JSONL), config={"display_name": "rate-exposure-batch", "mime_type": "jsonl"})
    job = cl.batches.create(model=model, src=up.name, config={"display_name": f"rate-exposure-{len(ids)}"})
    JOB.write_text(f"{job.name}\n{model}\n", encoding="utf-8")
    print(f"[batch] submitted {len(ids)} requests as {job.name} on {model}")


def run(ids, model, chunk=500):
    """New paid accounts may only have ~3M batch tokens in flight per model, so submit
    chunks of ~500 filings (~2.3M tokens) one at a time, collecting each before the next."""
    for k in range(0, len(ids), chunk):
        part = ids[k:k + chunk]
        print(f"[batch] chunk {k // chunk + 1}/{(len(ids) + chunk - 1) // chunk}: {len(part)} filings", flush=True)
        submit(part, model)
        collect()


def collect(poll=60):
    name, model = JOB.read_text(encoding="utf-8").split()[:2]
    cl = client()
    while True:
        job = cl.batches.get(name=name)
        state = job.state.name if hasattr(job.state, "name") else str(job.state)
        print(f"[batch] {name}: {state}", flush=True)
        if state in ("JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"):
            break
        time.sleep(poll)
    if state != "JOB_STATE_SUCCEEDED":
        print(f"[batch] job ended as {state}; rerun `run` to retry the missing filings", flush=True)
        return
    raw = cl.files.download(file=job.dest.file_name).decode("utf-8")
    ok = bad = 0
    for line in raw.splitlines():
        r = json.loads(line)
        fid = r.get("key")
        try:
            resp = r["response"]
            txt = "".join(p.get("text", "") for p in resp["candidates"][0]["content"]["parts"]
                          if not p.get("thought"))
            rec = json.loads(txt)
            u = resp.get("usageMetadata", resp.get("usage_metadata", {}))
            g = lambda k1, k2: u.get(k1, u.get(k2, 0)) or 0
            rec["_meta"] = {"filing_id": fid, "model": model, "prompt": PROMPT_VERSION, "batch": True,
                            "in_tokens": g("promptTokenCount", "prompt_token_count"),
                            "out_tokens": g("candidatesTokenCount", "candidates_token_count")
                            + g("thoughtsTokenCount", "thoughts_token_count")}
            (EXTRACT / f"{fid}.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
            ok += 1
        except Exception as e:
            bad += 1
            print("[batch] fail", fid, str(e)[:120], str(r.get("error", ""))[:200])
    print(f"[batch] saved {ok}, failed {bad}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "submit", "collect"])
    ap.add_argument("--ids")
    ap.add_argument("--model", default="fast", choices=["fast", "strong"])
    ap.add_argument("--force", action="store_true", help="redo filings that already have results")
    a = ap.parse_args()
    if a.cmd == "collect":
        collect()
    else:
        ids = (open(a.ids).read().split() if a.ids
               else pd.read_csv(DATA / "filings.csv").filing_id.tolist())
        ids = [i for i in ids if (SECTIONS / f"{i}.txt").exists()]
        if not a.force:
            ids = [i for i in ids if not (EXTRACT / f"{i}.json").exists()
                   or json.loads((EXTRACT / f"{i}.json").read_text())["_meta"]["prompt"] != PROMPT_VERSION]
        m = MODEL_FAST if a.model == "fast" else MODEL_STRONG
        (run if a.cmd == "run" else submit)(ids, m)

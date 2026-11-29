"""Check one main-question output file: python labels/reference/v3main/validate.py K"""
import json, sys
k = sys.argv[1]
base = "/Users/dhruv/PROJECTS/dodge-index/labels/reference"
ids = [json.loads(l)["id"] for l in open(f"{base}/chunks/chunk_{k}.jsonl")]
out = [json.loads(l) for l in open(f"{base}/v3main/out_{k}.jsonl") if l.strip()]
errs = []
if [r["id"] for r in out] != ids:
    errs.append("ids must match the chunk exactly, once each, same order")
for r in out:
    if r.get("main") not in ("yes", "no", ""):
        errs.append(f"{r.get('id')}: main must be yes, no, or empty (unreadable only)")
    if r.get("confidence") not in ("high", "medium", "low"):
        errs.append(f"{r.get('id')}: bad confidence")
    if not r.get("core"):
        errs.append(f"{r.get('id')}: core (what the central ask is) is required")
print("\n".join(errs) if errs else f"OK: {len(out)} items")
sys.exit(1 if errs else 0)

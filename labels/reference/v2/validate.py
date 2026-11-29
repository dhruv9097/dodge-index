"""Check one v2 output file: python labels/reference/v2/validate.py K"""
import json, re, sys
k = sys.argv[1]
base = "/Users/dhruv/PROJECTS/dodge-index/labels/reference"
ids = [json.loads(l)["id"] for l in open(f"{base}/chunks/chunk_{k}.jsonl")]
out = [json.loads(l) for l in open(f"{base}/v2/out_{k}.jsonl") if l.strip()]
errs = []
if [r["id"] for r in out] != ids:
    errs.append("ids must match the chunk exactly, once each, same order")
for r in out:
    lab, parts = r.get("label"), r.get("parts", "")
    if lab not in ("full", "partial", "deflect", "dodge", "unreadable"):
        errs.append(f"{r['id']}: bad label {lab}"); continue
    if r.get("confidence") not in ("high", "medium", "low"):
        errs.append(f"{r['id']}: bad confidence")
    if lab == "unreadable":
        continue
    v = re.findall(r"\b[a-z]{1,5}\s*:\s*([YND])\b", parts)
    if not v:
        errs.append(f"{r['id']}: parts missing or malformed: {parts!r}"); continue
    want = ("full" if all(x == "Y" for x in v) else "partial" if "Y" in v
            else "deflect" if "D" in v else "dodge")
    if want != lab:
        errs.append(f"{r['id']}: parts {parts!r} imply {want}, label is {lab}")
print("\n".join(errs) if errs else f"OK: {len(out)} items")
sys.exit(1 if errs else 0)

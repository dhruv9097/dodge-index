"""M2: label Lok Sabha answers with Gemini, following labels/CODEBOOK.md.

    python -m dodge.llm run   [--prompt v1] [--model gemini-3.5-flash-lite] [--limit N]
    python -m dodge.llm score [--prompt v1] [--model gemini-3.5-flash-lite]
    python -m dodge.llm compare --against v1 --prompt v2   (paired bootstrap of the kappa change)

    python -m dodge.llm keys     (check every GEMINI_API_KEY_n in .env)

Several keys (GEMINI_API_KEY_1, _2, ... in .env) run in parallel, one worker each; a key whose
daily quota runs out stops and the rest carry on.

`--model name@level` turns on thinking, e.g. gemini-3.5-flash-lite@high (outputs go to their own file).

Final setup (frozen after dev iteration): prompt v3 with gemini-3.5-flash-lite@high. Training labels:
    python -m dodge.llm run --prompt v3 --model gemini-3.5-flash-lite@high --split distill --limit 450

Outputs: labels/llm/<prompt>/<model>.jsonl, append-only and resumable (ids already done are skipped).
Prompt iteration happens on the 150 dev items only. The 100 test items are held out:
labelling or scoring them needs `--split test --final`.
"""

import argparse
import itertools
import json
import os
import queue
import random
import re
import sys
import threading
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from dodge.agreement import SCORED, cohen_kappa
from dodge.label import latest, read_jsonl
from dodge.reference import REF_DIR, print_population
from dodge.sample import DISTILL, SAMPLE

ROOT = SAMPLE.parent.parent
PROMPTS = ROOT / "prompts"
CODEBOOK = SAMPLE.parent / "CODEBOOK.md"
LLM_DIR = SAMPLE.parent / "llm"
REFERENCE = REF_DIR / "v3" / "merged.jsonl"
RUNS_LOG = LLM_DIR / "runs.jsonl"


def _transport_errors() -> tuple[type[Exception], ...]:
    """Network-level errors (DNS, dropped connection, timeout). google-genai raises them from its
    own vendored httpx2, so catch both that and plain httpx."""
    out = []
    for mod in ("httpx2", "httpx"):
        try:
            out.append(__import__(mod).TransportError)
        except (ImportError, AttributeError):
            pass
    return tuple(out)


TRANSPORT_ERRORS = _transport_errors()
# gemini-3.5-flash allows only 20 requests/day on the free tier; Flash-Lite allows far more
DEFAULT_MODEL = "gemini-3.5-flash-lite"


class Part(BaseModel):
    part: str
    why: str
    verdict: Literal["Y", "N", "D"]


class Verdict(BaseModel):
    parts: list[Part]
    unreadable: bool
    core: str
    main_why: str
    main: Literal["yes", "no"]
    notes: list[str]


class PartV2(BaseModel):
    """v2: spell out each request and what was given before the verdict (structured reasoning)."""
    part: str
    asks: list[str]
    given: str
    depends_on: str
    why: str
    verdict: Literal["Y", "N", "D"]


class VerdictV2(BaseModel):
    core: str
    parts: list[PartV2]
    unreadable: bool
    main_why: str
    main: Literal["yes", "no"]
    notes: list[str]


SCHEMAS: dict[str, type[BaseModel]] = {"v1": Verdict, "v2": VerdictV2, "v3": VerdictV2}


def codebook_text() -> str:
    """The codebook without its changelog (history doesn't help the labeller)."""
    return CODEBOOK.read_text().split("\n## Changelog")[0].strip()


def system_prompt(version: str) -> str:
    return (PROMPTS / f"{version}.md").read_text().replace("{codebook}", codebook_text())


def item_prompt(item: dict) -> str:
    return (f"Ministry: {item.get('ministry') or ''}\nSubject: {item.get('subject') or ''}\n"
            f"Type: {item.get('type') or ''}\n\nQUESTION:\n{item['question_text']}\n\n"
            f"ANSWER:\n{item['answer_text']}")


def derive_label(verdicts: list[str], unreadable: bool) -> str:
    """Codebook Step 2: the item label follows mechanically from the part verdicts."""
    if unreadable or not verdicts:
        return "unreadable"
    if all(v == "Y" for v in verdicts):
        return "full"
    if "Y" in verdicts:
        return "partial"
    return "deflect" if "D" in verdicts else "dodge"


def parts_str(parts: list[dict]) -> str:
    """[{'part': '(a)', 'verdict': 'Y'}, ...] -> 'a:Y ...' (same format as the reference labels)."""
    out = []
    for p in parts:
        letter = re.sub(r"[^a-z]", "", p["part"].lower())[:5] or "a"
        out.append(f"{letter}:{p['verdict']}")
    return " ".join(out)


def retry_delay(err: str, default: float) -> float:
    """Pull the server's suggested wait ('retryDelay': '37s' or 'retry in 12.5s') out of an error."""
    m = re.search(r"retry(?:Delay['\"]?:\s*['\"]|\s+in\s+)(\d+(?:\.\d+)?)s", err, re.IGNORECASE)
    return float(m.group(1)) + 1 if m else default


def out_path(prompt: str, model: str, split: str = "dev") -> Path:
    if split == "distill":
        return LLM_DIR / "distill" / prompt / f"{model}.jsonl"
    return LLM_DIR / prompt / f"{model}.jsonl"


def distill_items() -> list[dict]:
    """The distillation set (labels/distill_ids.jsonl) with text from the processed parquet, in file order."""
    import polars as pl

    from dodge.prepare import OUT

    ids = [r["id"] for r in read_jsonl(DISTILL)]
    df = pl.read_parquet(OUT, columns=["id", "ministry", "subject", "type", "question_text", "answer_text"])
    rows = {r["id"]: r for r in df.filter(pl.col("id").is_in(ids)).iter_rows(named=True)}
    return [rows[i] for i in ids]


class KeyDown(Exception):
    """This key can't be used any more today (daily quota spent, or the key is invalid)."""


def load_keys() -> list[tuple[str, str]]:
    """Every Gemini key in .env or the environment: GEMINI_API_KEY and GEMINI_API_KEY_1, _2, ...
    Returns (label, key) pairs; the label is the number in the variable name, so logs match .env."""
    pat = re.compile(r"GEMINI_API_KEY(?:_(\d+))?$")
    found: dict[str, str] = {}
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            name, sep, val = line.partition("=")
            if sep and pat.match(name.strip()) and val.strip():
                found[name.strip()] = val.strip()
    for name, val in os.environ.items():
        if pat.match(name) and val.strip():
            found.setdefault(name, val.strip())
    order = sorted(found, key=lambda n: int(pat.match(n).group(1) or 0))
    keys: dict[str, str] = {}  # key -> first variable that holds it
    for n in order:
        if found[n] in keys:
            print(f"{n} is the same key as {keys[found[n]]}; using it once", file=sys.stderr)
        else:
            keys[found[n]] = n
    if not keys:
        raise SystemExit("put GEMINI_API_KEY=... (or GEMINI_API_KEY_1=..., _2=...) in .env")
    return [(pat.match(n).group(1) or "main", k) for k, n in keys.items()]


def make_client(key: str):
    from google import genai
    from google.genai import types

    # without a timeout a stuck request can hang the run forever
    return genai.Client(api_key=key, http_options=types.HttpOptions(timeout=180_000))


def check_keys(model: str) -> None:
    """Say which keys work, without spending generation quota (a model lookup is free)."""
    model = model.partition("@")[0]
    for n, key in load_keys():
        try:
            client = make_client(key)
            client.models.get(model=model)
            print(f"key {n}: ok")
        except Exception as e:  # noqa: BLE001
            print(f"key {n}: FAILED {str(e)[:150]}")


def call(client, model: str, system: str, item: dict, schema: type[BaseModel],
         tries: int = 8) -> tuple:
    from google.genai import errors, types

    model, _, thinking = model.partition("@")  # "gemini-3.5-flash-lite@high" -> thinking level "high"
    config = types.GenerateContentConfig(
        system_instruction=system, response_mime_type="application/json", response_schema=schema,
        thinking_config=types.ThinkingConfig(thinking_level=thinking) if thinking else None)
    wait, day_hits = 20.0, 0
    for attempt in range(tries):
        try:
            r = client.models.generate_content(model=model, contents=item_prompt(item), config=config)
            u = r.usage_metadata
            usage = {"in": u.prompt_token_count, "out": u.candidates_token_count,
                     "think": getattr(u, "thoughts_token_count", None)}
            return schema.model_validate_json(r.text), usage
        except errors.APIError as e:
            msg = str(e)
            if e.code == 429 and "PerDay" in msg:
                # seen once at startup on keys that then worked fine: only give up on the second one
                if day_hits:
                    raise KeyDown("daily quota used up") from e
                day_hits += 1
                print("  429 per-day quota, checking again in 60s", file=sys.stderr)
                time.sleep(60)
                continue
            if e.code in (401, 403) or (e.code == 400 and "API key" in msg):
                raise KeyDown(f"key rejected ({e.code})") from e
            if e.code not in (429, 500, 503, 504) or attempt == tries - 1:
                raise
            delay = retry_delay(msg, wait)
            quota = re.search(r"quotaId['\"]?:\s*['\"]([\w-]+)", msg)
            print(f"  {e.code} {quota.group(1) if quota else ''}, waiting {delay:.0f}s", file=sys.stderr)
            time.sleep(delay)
            wait = min(wait * 2, 300)
        except TRANSPORT_ERRORS as e:  # dropped connection, SSL EOF: same backoff as a 503
            if attempt == tries - 1:
                raise
            print(f"  network error ({type(e).__name__}), waiting {wait:.0f}s", file=sys.stderr)
            time.sleep(wait)
            wait = min(wait * 2, 300)
        except ValueError as e:  # malformed JSON: retry once or twice, then give up on the item
            if attempt >= 2:
                raise
            print(f"  bad JSON ({e}), retrying", file=sys.stderr)
    raise RuntimeError("unreachable")


def run(prompt: str, model: str, split: str, limit: int | None, rpm: float) -> None:
    keys = load_keys()
    system = system_prompt(prompt)
    if split == "distill":
        items = distill_items()
    else:
        ref = {r["id"] for r in read_jsonl(REFERENCE) if r["split"] == split}
        items = [r for r in read_jsonl(SAMPLE) if r["id"] in ref]
    path = out_path(prompt, model, split)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set(latest(read_jsonl(path)))
    todo = [r for r in items if r["id"] not in done][:limit]
    n_done = sum(r["id"] in done for r in items)
    print(f"{prompt} / {model} / {split}: {n_done} of {len(items)} done, {len(todo)} to go now")

    print(f"{len(keys)} API key(s) in parallel, {rpm:g} requests/min per key")
    # One worker per key, all pulling from one queue: a slow request or a 503 backoff only holds
    # up its own key. A key that runs out of daily quota hands its item back and stops.
    todo_q: queue.Queue = queue.Queue()
    for item in todo:
        todo_q.put(item)
    lock, count = threading.Lock(), itertools.count(1)
    schema = SCHEMAS.get(prompt, Verdict)

    def worker(n: str, client) -> None:
        last = 0.0
        while True:
            try:
                item = todo_q.get_nowait()
            except queue.Empty:
                return
            time.sleep(max(0.0, last + 60.0 / rpm - time.time()))
            last = time.time()
            try:
                v, usage = call(client, model, system, item, schema)
            except KeyDown as e:
                todo_q.put(item)
                print(f"  key {n}: {e}; stopping this key", file=sys.stderr)
                return
            except Exception as e:  # noqa: BLE001  one bad item shouldn't stop the run; retried next time
                print(f"  {item['id']} FAILED (key {n}): {str(e)[:200]}", file=sys.stderr)
                continue
            parts = [p.model_dump() for p in v.parts]
            rec = {"id": item["id"], "label": derive_label([p["verdict"] for p in parts], v.unreadable),
                   "parts": parts_str(parts), "main": v.main, "core": v.core, "main_why": v.main_why,
                   "notes": v.notes, "part_detail": parts, "unreadable": v.unreadable,
                   "model": model, "prompt": prompt, "usage": usage, "ts": time.time()}
            with lock:
                with path.open("a") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"[{next(count)}/{len(todo)}] key {n} {item['id']}: {rec['label']:<10} "
                      f"main {v.main:<3}  {rec['parts']}")

    threads = [threading.Thread(target=worker, args=(n, make_client(k)), daemon=True)
               for n, k in keys]
    for t in threads:
        t.start()
    while any(t.is_alive() for t in threads):  # join with a timeout so Ctrl-C still works
        time.sleep(1)
    if not todo_q.empty():
        raise SystemExit(f"every key has used up today's quota ({todo_q.qsize()} items left); rerun "
                         "after the reset (midnight Pacific, 1:30 pm IST) to resume.")


def align_parts(ref: str, llm: str) -> tuple[list[tuple[str, str]], int]:
    """Pair part verdicts by letter. Returns (pairs, number of letters only one side listed)."""
    def as_dict(s: str) -> dict[str, str]:
        return {k: v for k, v in re.findall(r"\b([a-z]{1,5})\s*:\s*([YND])\b", s or "")}
    a, b = as_dict(ref), as_dict(llm)
    pairs = [(a[k], b[k]) for k in a if k in b]
    return pairs, len(set(a) ^ set(b))


def bootstrap_ci(items: list, stat, reps: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% percentile interval of stat(sample), resampling items with replacement.

    Parts are resampled by item (cluster bootstrap), since parts of one answer aren't independent.
    """
    rng, vals = random.Random(seed), []
    for _ in range(reps):
        sample = [items[rng.randrange(len(items))] for _ in items]
        try:
            vals.append(stat(sample))
        except (ValueError, ZeroDivisionError):
            continue
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def _kappas(ref: dict, out: dict, ids: list[str]) -> tuple:
    """Per-item pieces for the three agreement stats, so a bootstrap can resample items."""
    lab = {i: (ref[i]["label"], out[i]["label"]) for i in ids}
    main = {i: (ref[i]["main"], out[i]["main"]) for i in ids if ref[i]["main"] in ("yes", "no")}
    parts = {i: align_parts(ref[i]["parts"], out[i]["parts"])[0] for i in ids}

    def k_label(s): return cohen_kappa(*zip(*[lab[i] for i in s]))
    def k_main(s): return cohen_kappa(*zip(*[main[i] for i in s if i in main]))
    def k_parts(s): return cohen_kappa(*zip(*[p for i in s for p in parts[i]]))
    return k_label, k_main, k_parts


def compare(prompt_a: str, prompt_b: str, model: str, split: str = "dev", model_a: str | None = None) -> None:
    """Paired bootstrap of the kappa difference (b minus a) on the items both runs labelled."""
    ref = {r["id"]: r for r in read_jsonl(REFERENCE) if r["split"] == split}
    model_a = model_a or model
    oa, ob = latest(read_jsonl(out_path(prompt_a, model_a))), latest(read_jsonl(out_path(prompt_b, model)))
    ids = sorted(i for i in ref if i in oa and i in ob and ref[i]["label"] in SCORED
                 and oa[i]["label"] in SCORED and ob[i]["label"] in SCORED)
    fa, fb = _kappas(ref, oa, ids), _kappas(ref, ob, ids)
    print(f"{prompt_b}/{model} minus {prompt_a}/{model_a} ({split}, {len(ids)} items), 95% paired bootstrap CI:")
    for name, ka, kb in zip(("label", "main", "parts"), fa, fb):
        lo, hi = bootstrap_ci(ids, lambda s, ka=ka, kb=kb: kb(s) - ka(s))
        print(f"  {name:>5} kappa: {ka(ids):.3f} -> {kb(ids):.3f}  diff {kb(ids) - ka(ids):+.3f}  "
              f"[{lo:+.3f}, {hi:+.3f}]")


def score(prompt: str, model: str, split: str, log: bool = True) -> dict:
    ref = {r["id"]: r for r in read_jsonl(REFERENCE) if r["split"] == split}
    out = latest(read_jsonl(out_path(prompt, model)))
    ids = sorted(i for i in out if i in ref)
    if not ids:
        raise SystemExit("nothing to score yet")
    both = [i for i in ids if ref[i]["label"] in SCORED and out[i]["label"] in SCORED]
    print(f"{prompt} / {model} / {split}: {len(ids)} labelled, {len(both)} scored by both "
          f"(of {len(ref)} reference items)")

    a, b = [ref[i]["label"] for i in both], [out[i]["label"] for i in both]
    lab_acc, lab_k = sum(x == y for x, y in zip(a, b)) / len(a), cohen_kappa(a, b)
    print(f"\nlabel: agreement {lab_acc:.1%}  kappa {lab_k:.3f}")
    print(" " * 12 + "".join(f"{c:>9}" for c in SCORED) + "   (rows = reference, cols = LLM)")
    for r in SCORED:
        print(f"{r:>12}" + "".join(f"{sum(x == r and y == c for x, y in zip(a, b)):>9}" for c in SCORED))

    mains = [i for i in both if ref[i]["main"] in ("yes", "no")]
    ma, mb = [ref[i]["main"] for i in mains], [out[i]["main"] for i in mains]
    main_acc, main_k = sum(x == y for x, y in zip(ma, mb)) / len(ma), cohen_kappa(ma, mb)
    print(f"\nmain: agreement {main_acc:.1%}  kappa {main_k:.3f}  "
          f"(ref yes→LLM no {sum(x == 'yes' and y == 'no' for x, y in zip(ma, mb))}, "
          f"ref no→LLM yes {sum(x == 'no' and y == 'yes' for x, y in zip(ma, mb))})")

    pairs, mismatched = [], 0
    for i in both:
        p, m = align_parts(ref[i]["parts"], out[i]["parts"])
        pairs += p
        mismatched += m
    pa, pb = [x for x, _ in pairs], [y for _, y in pairs]
    part_acc, part_k = sum(x == y for x, y in pairs) / len(pairs), cohen_kappa(pa, pb)
    print(f"\nparts: {len(pairs)} paired, {mismatched} letters listed by only one side")
    print(f"parts: agreement {part_acc:.1%}  kappa {part_k:.3f}")
    print("        " + "".join(f"{c:>6}" for c in "YND") + "   (rows = reference, cols = LLM)")
    for r in "YND":
        print(f"{r:>8}" + "".join(f"{sum(x == r and y == c for x, y in pairs):>6}" for c in "YND"))

    weights = {r["id"]: r["weight"] for r in read_jsonl(SAMPLE)}
    print("\nreference, same items:", end="")
    print_population([ref[i] for i in both], weights)
    print("LLM:", end="")
    print_population([out[i] for i in both], weights)

    k_label, k_main, k_parts = _kappas(ref, out, both)
    cis = {name: bootstrap_ci(both, f) for name, f in
           (("label", k_label), ("main", k_main), ("part", k_parts))}
    print("\n95% bootstrap CI: " + "  ".join(f"{n} kappa [{lo:.2f}, {hi:.2f}]" for n, (lo, hi) in cis.items()))

    usage = [out[i].get("usage") or {} for i in ids]
    tok_in = sum(u.get("in") or 0 for u in usage) / len(usage)
    tok_out = sum((u.get("out") or 0) + (u.get("think") or 0) for u in usage) / len(usage)
    print(f"\ntokens per item: {tok_in:.0f} in, {tok_out:.0f} out (incl. thinking)")

    result = {"prompt": prompt, "model": model, "split": split, "n": len(both),
              "label_acc": round(lab_acc, 4), "label_kappa": round(lab_k, 4),
              "main_acc": round(main_acc, 4), "main_kappa": round(main_k, 4),
              "part_acc": round(part_acc, 4), "part_kappa": round(part_k, 4),
              **{f"{n}_kappa_ci": [round(lo, 3), round(hi, 3)] for n, (lo, hi) in cis.items()},
              "parts_mismatched": mismatched, "ts": time.strftime("%Y-%m-%d %H:%M")}
    if log:
        RUNS_LOG.parent.mkdir(parents=True, exist_ok=True)
        with RUNS_LOG.open("a") as f:
            f.write(json.dumps(result) + "\n")
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "score", "compare", "keys"])
    ap.add_argument("--prompt", default="v1")
    ap.add_argument("--against", help="compare: the baseline prompt version")
    ap.add_argument("--against-model", help="compare: the baseline model (default: --model)")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--split", default="dev", choices=["dev", "test", "distill"],
                    help="distill = the 6,000-item training set for the small model (labels/distill_ids.jsonl)")
    ap.add_argument("--final", action="store_true", help="required to touch the held-out test split")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--rpm", type=float, default=8, help="max requests per minute per key (free tier is low)")
    args = ap.parse_args()
    if args.split == "test" and not args.final:
        raise SystemExit("test split is held out; pass --final once the prompt is frozen")
    if args.split == "distill" and args.cmd != "run":
        raise SystemExit("the distill set has no reference labels to score against")
    if args.cmd == "keys":
        check_keys(args.model)
    elif args.cmd == "run":
        run(args.prompt, args.model, args.split, args.limit, args.rpm)
    elif args.cmd == "compare":
        compare(args.against or "v1", args.prompt, args.model, args.split, args.against_model)
    else:
        score(args.prompt, args.model, args.split)


if __name__ == "__main__":
    main()

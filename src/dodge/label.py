"""Local labelling tool. Standard library only.

    python -m dodge.label             # label the gold sample  -> labels/gold.jsonl
    python -m dodge.label --relabel   # blind re-label of 100 done items -> labels/relabel.jsonl

Then open http://localhost:8765. Labels are appended as JSON lines; the latest line per id wins,
so changing your mind is safe.
"""

import argparse
import json
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dodge.sample import SAMPLE

LABELS = ("full", "partial", "deflect", "dodge", "unreadable")
HERE = Path(__file__).parent
GOLD = SAMPLE.parent / "gold.jsonl"
RELABEL = SAMPLE.parent / "relabel.jsonl"
RELABEL_N = 100


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def latest(records: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in records:
        out[r["id"]] = r
    return out


class Store:
    def __init__(self, relabel: bool):
        sample = read_jsonl(SAMPLE)
        # dev first, so the LLM work in M2 can start before all 500 are done
        sample.sort(key=lambda r: r["split"] != "dev")
        self.relabel = relabel
        self.out = RELABEL if relabel else GOLD
        if relabel:
            done = [i for i in latest(read_jsonl(GOLD)) if i]
            if len(done) < RELABEL_N:
                raise SystemExit(f"Need {RELABEL_N} gold labels before re-labelling; have {len(done)}.")
            keep = set(random.Random(7).sample(sorted(done), RELABEL_N))
            sample = [r for r in sample if r["id"] in keep]
            random.Random(11).shuffle(sample)
        self.items = sample
        self.labels = latest(read_jsonl(self.out))

    def state(self) -> dict:
        return {
            "mode": "relabel" if self.relabel else "gold",
            "labels": LABELS,
            "items": [{"id": r["id"], "split": r["split"]} for r in self.items],
            "done": {k: {"label": v["label"], "main": v.get("main", ""), "note": v.get("note", "")}
                     for k, v in self.labels.items()},
        }

    def save(self, rec: dict) -> None:
        if rec.get("label") not in LABELS:
            raise ValueError("bad label")
        if rec.get("main", "") not in ("yes", "no", ""):
            raise ValueError("main must be yes, no or empty")
        rec = {
            "id": str(rec["id"]),
            "label": rec["label"],
            "main": rec.get("main", ""),
            "note": str(rec.get("note", ""))[:500],
            "secs": round(float(rec.get("secs", 0)), 1),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "codebook": "v3",
        }
        with self.out.open("a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.labels[rec["id"]] = rec


def make_handler(store: Store):
    page = (HERE / "label.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode())

        def do_GET(self):
            if self.path == "/":
                return self._send(200, page, "text/html; charset=utf-8")
            if self.path == "/api/state":
                return self._json(store.state())
            if self.path.startswith("/api/item/"):
                try:
                    item = store.items[int(self.path.rsplit("/", 1)[1])]
                except (ValueError, IndexError):
                    return self._json({"error": "not found"}, 404)
                hide = ("stratum", "weight")  # keep the labeller blind to the regex stratum
                return self._json({k: v for k, v in item.items() if k not in hide})
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            if self.path != "/api/label":
                return self._json({"error": "not found"}, 404)
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                store.save(body)
            except (ValueError, KeyError, json.JSONDecodeError) as e:
                return self._json({"error": str(e)}, 400)
            self._json({"ok": True, "done": len(store.labels)})

        def log_message(self, *args):  # keep the terminal quiet
            pass

    return Handler


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--relabel", action="store_true")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    store = Store(args.relabel)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store))
    print(f"{store.state()['mode']}: {len(store.labels)}/{len(store.items)} labelled -> {store.out.name}")
    print(f"open http://localhost:{args.port}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

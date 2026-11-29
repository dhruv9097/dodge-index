import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import dodge.label as L


@pytest.fixture
def server(tmp_path, monkeypatch):
    sample = tmp_path / "gold_sample.jsonl"
    rows = [
        {"id": f"X{i}", "split": "test" if i % 2 else "dev", "stratum": "flagged", "weight": 0.3,
         "question_text": "(a) whether?", "answer_text": "(a) No."}
        for i in range(4)
    ]
    sample.write_text("\n".join(json.dumps(r) for r in rows))
    monkeypatch.setattr(L, "SAMPLE", sample)
    monkeypatch.setattr(L, "GOLD", tmp_path / "gold.jsonl")
    store = L.Store(relabel=False)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), L.make_handler(store))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", tmp_path
    srv.shutdown()


def get(url):
    with urllib.request.urlopen(url) as r:
        return json.loads(r.read())


def post(url, body):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def test_dev_items_come_first(server):
    base, _ = server
    splits = [i["split"] for i in get(base + "/api/state")["items"]]
    assert splits == ["dev", "dev", "test", "test"]


def test_item_hides_stratum(server):
    base, _ = server
    item = get(base + "/api/item/0")
    assert "stratum" not in item and "weight" not in item
    assert item["answer_text"] == "(a) No."


def test_label_roundtrip_latest_wins(server):
    base, tmp = server
    post(base + "/api/label", {"id": "X0", "label": "partial", "secs": 3})
    post(base + "/api/label", {"id": "X0", "label": "full", "main": "yes", "note": "yes/no", "secs": 5})
    assert get(base + "/api/state")["done"]["X0"] == {"label": "full", "main": "yes", "note": "yes/no"}
    lines = (tmp / "gold.jsonl").read_text().splitlines()
    assert len(lines) == 2  # append-only log
    assert L.latest([json.loads(x) for x in lines])["X0"]["label"] == "full"


def test_bad_label_rejected(server):
    base, _ = server
    with pytest.raises(urllib.error.HTTPError) as e:
        post(base + "/api/label", {"id": "X0", "label": "maybe"})
    assert e.value.code == 400


def test_page_served(server):
    base, _ = server
    with urllib.request.urlopen(base + "/") as r:
        assert b"Dodge Index" in r.read()


def test_bad_main_rejected(server):
    base, _ = server
    with pytest.raises(urllib.error.HTTPError) as e:
        post(base + "/api/label", {"id": "X0", "label": "full", "main": "maybe"})
    assert e.value.code == 400

"""M0: party and alliance of the MPs who asked each question (the dataset has names only).

    python -m dodge.parties fetch    # Wikipedia member lists of the 16th-18th Lok Sabha -> data/parties/wiki_*.json
    python -m dodge.parties build    # parse, match names -> data/parties/members.csv, data/parties/askers.csv

Source: Wikipedia, "List of members of the {16th,17th,18th} Lok Sabha" (CC BY-SA 4.0), one row per seat
with the party it was won by. Each list is pinned to a fixed revision (REVISIONS), late in the term: the
live pages are edited often, and in Dec 2026 the 18th list showed the West Bengal Trinamool MPs under other
party names. Limits: MPs elected in by-elections and party switches during a term are not
in these lists, so each MP gets the party they were elected for.

Alliance is fixed at the start of each Lok Sabha, from the NDA member parties below. (The 18th list has an
Alliance column, but it is not reliable: it marks the DMK, an INDIA party, as "None".) Allies that left mid-term (TDP in 2018, Shiv Sena in 2019, SAD in 2020)
count as NDA for the whole term: a known simplification, so 'ruling vs opposition' results are reported
with and without them.

Names in the dataset ('NAGARAJAN P.', 'Shrirang Appa Barne') are matched to Wikipedia names ('P. Nagarajan',
'Shrirang Barne') within the same Lok Sabha: titles dropped, then a token score where full words count and
initials only need to agree with a word's first letter.
"""

import argparse
import csv
import json
import re
import urllib.request

from dodge.distill import ROOT

DIR = ROOT / "data" / "parties"
LOKS = {16: "16th", 17: "17th", 18: "18th"}
API = "https://en.wikipedia.org/w/api.php?action=parse&format=json&formatversion=2&prop=text&oldid="
REVISIONS = {16: 884091547, 17: 1211052196, 18: 1293056108}  # 19 Feb 2019, 29 Feb 2024, 30 May 2025
HEADERS = {"User-Agent": "dodge-index-research/0.1 (academic project)"}

NDA = {  # at the start of the term; the 18th list has an Alliance column instead
    16: {"Bharatiya Janata Party", "Shiv Sena", "Telugu Desam Party", "Lok Janshakti Party", "Shiromani Akali Dal",
         "Rashtriya Lok Samta Party", "Apna Dal", "Apna Dal (Sonelal)", "All India N.R. Congress",
         "National People's Party", "Naga People's Front", "Pattali Makkal Katchi", "Swabhimani Paksha"},
    17: {"Bharatiya Janata Party", "Shiv Sena", "Janata Dal (United)", "Lok Janshakti Party", "Shiromani Akali Dal",
         "Apna Dal (Sonelal)", "AJSU Party", "All Jharkhand Students Union", "Nationalist Democratic Progressive Party",
         "National People's Party", "Mizo National Front", "Naga People's Front", "Sikkim Krantikari Morcha",
         "All India Anna Dravida Munnetra Kazhagam", "Rashtriya Loktantrik Party"},
    18: {"Bharatiya Janata Party", "Telugu Desam Party", "Janata Dal (United)", "Shiv Sena", "Shiv Sena (Shinde)",
         "Lok Janshakti Party (Ram Vilas)", "Janata Dal (Secular)", "Rashtriya Lok Dal", "Jana Sena Party",
         "Apna Dal (Sonelal)", "AJSU Party", "All Jharkhand Students Union", "Hindustani Awam Morcha",
         "Hindustani Awam Morcha (Secular)", "Asom Gana Parishad", "United People's Party Liberal",
         "Nationalist Congress Party", "Sikkim Krantikari Morcha"},
}
LEFT_MIDTERM = {16: {"Telugu Desam Party", "Rashtriya Lok Samta Party", "Swabhimani Paksha"},
                17: {"Shiv Sena", "Shiromani Akali Dal", "Rashtriya Loktantrik Party"}, 18: set()}
NAME_HEADERS = ("member of parliament", "name of elected m.p.", "elected member", "member", "name")
TITLES = {"DR", "SHRI", "SMT", "KUMARI", "ADV", "ADVOCATE", "PROF", "SHRIMATI", "SUSHRI", "CAPT", "COL", "GEN",
          "MAJ", "RETD", "LT", "SADHVI", "SWAMI", "MAHANT", "YOGI", "PT", "PANDIT", "ER", "MR", "MRS", "MS", "SIR"}


def fetch() -> None:
    DIR.mkdir(parents=True, exist_ok=True)
    for lok in LOKS:
        url = API + str(REVISIONS[lok])
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=60) as r:
            (DIR / f"wiki_{lok}.json").write_bytes(r.read())
        print(f"Lok Sabha {lok}: {(DIR / f'wiki_{lok}.json').stat().st_size / 1e3:.0f} KB")


def table_rows(table) -> list[list[str]]:
    """Cell texts of an HTML table with rowspan and colspan expanded."""
    grid, pending = [], {}  # pending: column -> (text, rows left)
    for tr in table.find_all("tr"):
        row, col = [], 0
        cells = tr.find_all(["th", "td"])
        it = iter(cells)
        while True:
            if col in pending:
                text, left = pending[col]
                row.append(text)
                pending[col] = (text, left - 1) if left > 1 else None
                if pending[col] is None:
                    del pending[col]
                col += 1
                continue
            cell = next(it, None)
            if cell is None:
                break
            text = cell.get_text(" ", strip=True)
            span, down = int(cell.get("colspan", 1) or 1), int(cell.get("rowspan", 1) or 1)
            for _ in range(span):
                row.append(text)
                if down > 1:
                    pending[col] = (text, down - 1)
                col += 1
        while col in pending:  # spans that reach past the last cell of this row
            text, left = pending[col]
            row.append(text)
            pending[col] = (text, left - 1) if left > 1 else None
            if pending[col] is None:
                del pending[col]
            col += 1
        grid.append(row)
    return grid


def members(lok: int) -> list[dict]:
    from bs4 import BeautifulSoup

    html = json.loads((DIR / f"wiki_{lok}.json").read_text())["parse"]["text"]
    out = []
    for table in BeautifulSoup(html, "html.parser").find_all("table", class_="wikitable"):
        grid = table_rows(table)
        start = next((k for k, r in enumerate(grid[:3])
                      if any(h.lower() in NAME_HEADERS for h in r)), None)
        if start is None:  # some tables have a summary row above the header
            continue
        grid = grid[start:]
        head = [h.lower() for h in grid[0]]
        name_col = next((head.index(h) for h in NAME_HEADERS if h in head), None)  # in order of preference
        party_cols = [i for i, h in enumerate(head) if h.startswith("party") or h == "political party"]
        cons_col = next((i for i, h in enumerate(head) if h.startswith("constituency")), None)
        all_cols = [i for i, h in enumerate(head) if h.startswith("alliance")]
        if name_col is None or not party_cols:
            continue
        for row in grid[1:]:
            if len(row) <= max(party_cols + [name_col]):
                continue
            party = next((row[i] for i in reversed(party_cols) if row[i]), "")
            name = re.sub(r"\[.*?\]|\(.*?\)", "", row[name_col]).strip()  # footnotes, "(elected on ...)"
            if not name or not party or name.lower() in ("vacant", "name"):
                continue
            alliance = next((row[i] for i in reversed(all_cols) if i < len(row) and row[i]), "")
            out.append({"lok_no": lok, "name": name, "party": re.sub(r"\[.*?\]", "", party).strip(),
                        "constituency": row[cons_col] if cons_col is not None else "", "alliance_wiki": alliance})
    return out


def tokens(name: str) -> list[str]:
    name = re.sub(r"[^A-Z ]", " ", name.upper().replace(".", ". "))
    return [t for t in name.split() if t not in TITLES]


def _close(a: str, b: str) -> bool:
    """Same word up to transliteration: SUDHEER/SUDHIR, MAHTO/MAHATO, KUNWAR/KANWAR."""
    from difflib import SequenceMatcher
    return (a[0] == b[0] and min(len(a), len(b)) >= 4 and abs(len(a) - len(b)) <= 2
            and SequenceMatcher(None, a, b).ratio() >= 0.75)


def _variants(ts: list[str]) -> list[list[str]]:
    """The tokens, plus each pair of neighbouring words joined (VIJAY KUMAR -> VIJAYKUMAR+). Joined words
    carry a '+' and must match almost exactly, or 'RAMESH BAIS' would pass for 'RAJESHBHAI'."""
    out = [ts]
    for i in range(len(ts) - 1):
        if len(ts[i]) > 1 and len(ts[i + 1]) > 1:
            out.append(ts[:i] + [ts[i] + ts[i + 1] + "+"] + ts[i + 2:])
    return out


def _same_word(t: str, p: str) -> bool:
    if t.endswith("+") or p.endswith("+"):
        from difflib import SequenceMatcher
        t, p = t.rstrip("+"), p.rstrip("+")
        return t == p or (abs(len(t) - len(p)) <= 1 and SequenceMatcher(None, t, p).ratio() >= 0.9)
    return t == p or _close(t, p)


def _support(short: list[str], long_: list[str]) -> float:
    """Share of `short` supported by distinct tokens of `long_`: a word by the same word (or a close
    spelling) or by its initial; an initial by any token with that first letter. Every word of `short`
    must be supported and at least one by a whole word, otherwise 0."""
    pool, got, whole = list(long_), 0, 0
    for t in sorted(short, key=len, reverse=True):  # words first, initials last
        if len(t) > 1:
            hit = next((p for p in pool if p == t), None) or next((p for p in pool if len(p) > 1 and _same_word(t, p)), None)
            if hit:
                whole += 1
            elif t.endswith("+"):  # a joined word needs a whole-word partner, not an initial
                return 0.0
            else:
                hit = next((p for p in pool if len(p) == 1 and p == t[0]), None)
                if not hit:
                    return 0.0
        else:
            hit = next((p for p in pool if p[0] == t), None)
        if hit:
            pool.remove(hit)
            got += 1
    return got / len(short) if whole else 0.0


def coverage(a: str, b: str) -> float:
    """Tie-break: share of all tokens in both names that have an exact partner in the other."""
    ta, tb = tokens(a), tokens(b)
    return 2 * sum(min(ta.count(t), tb.count(t)) for t in set(ta)) / max(len(ta) + len(tb), 1)


def similarity(a: str, b: str) -> float:
    """How well two spellings of an MP's name agree, 0 to 1. The shorter name is checked against the longer
    one, since the dataset often adds a father's name or initials that Wikipedia leaves out."""
    best = 0.0
    for va in _variants(tokens(a)):
        for vb in _variants(tokens(b)):
            if va and vb:
                short, long_ = (va, vb) if len(va) <= len(vb) else (vb, va)
                best = max(best, _support(short, long_))
    return best


def alliance(m: dict) -> str:
    return "NDA" if m["party"] in NDA[m["lok_no"]] else "opposition"


def build() -> None:
    import polars as pl

    from dodge.prepare import OUT

    mems = [m | {"alliance": alliance(m)} for lok in LOKS for m in members(lok)]
    with (DIR / "members.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(mems[0]))
        w.writeheader()
        w.writerows(mems)
    print(f"members: {len(mems)} seats ({', '.join(f'LS{k} {sum(m['lok_no'] == k for m in mems)}' for k in LOKS)})")

    q = pl.read_parquet(OUT, columns=["id", "lok_no", "members"]).explode("members").drop_nulls("members")
    askers = q.group_by("lok_no", "members").agg(n=pl.len()).sort("n", descending=True)
    rows, by_lok = [], {k: [m for m in mems if m["lok_no"] == k] for k in LOKS}
    for lok, name, n in askers.iter_rows():
        cands = [(similarity(name, m["name"]), coverage(name, m["name"]), m) for m in by_lok.get(lok, [])]
        cands.sort(key=lambda x: (-x[0], -x[1]))
        best, second = (cands + [(0, 0, None), (0, 0, None)])[:2]
        # accept a clear winner; a tie is fine if it is the same name or the same party
        clear = best[0] - second[0] > 0.1 or best[1] - second[1] > 0.15
        same = second[2] is not None and (tokens(best[2]["name"]) == tokens(second[2]["name"])
                                          or best[2]["party"] == second[2]["party"])
        m = best[2] if best[0] >= 0.75 and (clear or same) else None
        rows.append({"lok_no": lok, "member": name, "questions": n, "wiki_name": m["name"] if m else "",
                     "party": m["party"] if m else "", "alliance": m["alliance"] if m else "",
                     "left_midterm": bool(m and m["party"] in LEFT_MIDTERM.get(lok, ())),
                     "score": round(best[0], 2), "runner_up": (second[2] or {}).get("name", "")})
    with (DIR / "askers.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    tot = sum(r["questions"] for r in rows)
    hit = sum(r["questions"] for r in rows if r["party"])
    print(f"askers: {sum(bool(r['party']) for r in rows)} of {len(rows)} names matched, "
          f"covering {hit / tot:.1%} of {tot:,} question-asker pairs")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build"])
    fetch() if ap.parse_args().cmd == "fetch" else build()


if __name__ == "__main__":
    main()

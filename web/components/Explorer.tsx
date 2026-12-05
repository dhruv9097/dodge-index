"use client";

import { useEffect, useRef, useState } from "react";
import { getDb, type Query } from "@/lib/duckdb";

type Filters = {
  q: string;
  ministry: string;
  year: string;
  type: string;
  group: string;
  asker: string;
  sort: "evasive" | "main_no" | "newest" | "oldest";
};

type Answer = {
  id: string;
  date: string;
  ministry: string;
  slug: string;
  type: string;
  subject: string;
  askers: string;
  p_evasive: number;
  p_main_no: number;
  pdf_url: string;
};

type Stats = { n: number; evasive: number | null; main_no: number | null };

const EMPTY: Filters = { q: "", ministry: "", year: "", type: "", group: "", asker: "", sort: "evasive" };
const KEYS = Object.keys(EMPTY) as (keyof Filters)[];
const PAGE = 50;
const ORDER = {
  evasive: "p_evasive DESC, p_main_no DESC, date DESC",
  main_no: "p_main_no DESC, p_evasive DESC, date DESC",
  newest: "date DESC, id",
  oldest: "date ASC, id",
};
const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

/** WHERE clause and parameters for the filters; every user value goes in as a bound parameter. */
function where(f: Filters): [string, unknown[]] {
  const parts: string[] = [];
  const params: unknown[] = [];
  for (const w of f.q.trim().split(/\s+/).filter(Boolean).slice(0, 8)) {
    parts.push("(subject ILIKE ? OR askers ILIKE ? OR id ILIKE ?)");
    const like = `%${w}%`;
    params.push(like, like, like);
  }
  if (f.ministry) (parts.push("slug = ?"), params.push(f.ministry));
  if (f.year) (parts.push("year = ?"), params.push(Number(f.year)));
  if (f.type) (parts.push("type = ?"), params.push(f.type));
  if (f.group) (parts.push("asker = ?"), params.push(f.group));
  if (f.asker) (parts.push("list_contains(string_split(askers, '; '), ?)"), params.push(f.asker));
  return [parts.length ? `WHERE ${parts.join(" AND ")}` : "", params];
}

function readUrl(): Filters {
  const p = new URLSearchParams(window.location.search);
  const f = { ...EMPTY };
  for (const k of KEYS) {
    const v = p.get(k);
    if (v !== null) (f as Record<string, string>)[k] = v;
  }
  if (!(f.sort in ORDER)) f.sort = "evasive";
  return f;
}

function writeUrl(f: Filters) {
  const p = new URLSearchParams();
  for (const k of KEYS) if (f[k] && f[k] !== EMPTY[k]) p.set(k, f[k]);
  const qs = p.toString();
  window.history.replaceState(null, "", qs ? `?${qs}` : window.location.pathname);
}

function Meter({ p, color, label }: { p: number; color: string; label: string }) {
  return (
    <span className="flex items-center gap-2" title={`${label}: ${Math.round(p * 100)}%`}>
      <span className="relative h-1.5 w-14 overflow-hidden rounded-full bg-grid" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${p * 100}%`, background: color }} />
      </span>
      <span className="num w-9 text-right font-semibold">{Math.round(p * 100)}%</span>
    </span>
  );
}

export default function Explorer({ ministries, years }: { ministries: { slug: string; name: string }[]; years: number[] }) {
  const [f, setF] = useState<Filters>(EMPTY);
  const [text, setText] = useState("");
  const [db, setDb] = useState<Query | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [rows, setRows] = useState<Answer[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [busy, setBusy] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const seq = useRef(0);

  useEffect(() => {
    const init = readUrl();
    setF(init);
    setText(init.q);
    getDb()
      .then((q) => (setDb(() => q), setStatus("ready")))
      .catch((e) => (console.error(e), setStatus("error")));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => setF((old) => (old.q === text ? old : (setLimit(PAGE), { ...old, q: text }))), 250);
    return () => clearTimeout(t);
  }, [text]);

  useEffect(() => {
    if (!db) return;
    writeUrl(f);
    const id = ++seq.current;
    const [w, params] = where(f);
    setBusy(true);
    Promise.all([
      db(
        `SELECT id, strftime(date, '%Y-%m-%d') AS date, ministry, slug, type, subject, askers,
                p_evasive::DOUBLE AS p_evasive, p_main_no::DOUBLE AS p_main_no, pdf_url
         FROM answers ${w} ORDER BY ${ORDER[f.sort]} LIMIT ${limit}`,
        params,
      ),
      db(`SELECT count(*)::INTEGER AS n, avg(p_evasive)::DOUBLE AS evasive, avg(p_main_no)::DOUBLE AS main_no FROM answers ${w}`, params),
    ])
      .then(([r, s]) => {
        if (id !== seq.current) return;
        setRows(r as Answer[]);
        setStats(s[0] as Stats);
      })
      .catch((e) => console.error(e))
      .finally(() => id === seq.current && setBusy(false));
  }, [db, f, limit]);

  const set = (k: keyof Filters, v: string) => (setLimit(PAGE), setF((old) => ({ ...old, [k]: v })));
  const active = KEYS.some((k) => k !== "sort" && f[k]);
  const select = "rounded-md border border-line bg-surface px-2 py-1.5 text-sm min-w-0";

  return (
    <section className="rounded-xl border border-line bg-surface p-4 sm:p-6">
      <div className="flex flex-wrap gap-2">
        <input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Search subjects or MP names, e.g. rafale, farmers, Sule"
          aria-label="Search subjects or MP names"
          className="min-w-0 flex-1 basis-full rounded-md border border-line bg-surface px-3 py-2 text-sm sm:basis-72"
        />
        <select className={`${select} max-w-[16rem]`} value={f.ministry} onChange={(e) => set("ministry", e.target.value)} aria-label="Ministry">
          <option value="">All ministries</option>
          {ministries.map((m) => (
            <option key={m.slug} value={m.slug}>
              {m.name}
            </option>
          ))}
        </select>
        <select className={select} value={f.year} onChange={(e) => set("year", e.target.value)} aria-label="Year">
          <option value="">All years</option>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
        <select className={select} value={f.type} onChange={(e) => set("type", e.target.value)} aria-label="Question type">
          <option value="">Starred and unstarred</option>
          <option value="STARRED">Starred (oral)</option>
          <option value="UNSTARRED">Unstarred (written)</option>
        </select>
        <select className={select} value={f.group} onChange={(e) => set("group", e.target.value)} aria-label="Asked by">
          <option value="">Any asker</option>
          <option value="NDA">NDA MPs</option>
          <option value="opposition">Opposition MPs</option>
          <option value="mixed">Both</option>
        </select>
        <select className={select} value={f.sort} onChange={(e) => set("sort", e.target.value)} aria-label="Sort">
          <option value="evasive">Most likely evasive</option>
          <option value="main_no">Most likely unanswered</option>
          <option value="newest">Newest</option>
          <option value="oldest">Oldest</option>
        </select>
      </div>
      {f.asker && (
        <div className="mt-3 flex items-center gap-2 text-sm">
          <span className="text-ink-3">Asked by</span>
          <span className="rounded-full border border-line px-2.5 py-0.5">{f.asker}</span>
          <button className="text-ink-3 hover:text-ink" onClick={() => set("asker", "")} aria-label="Clear MP filter">
            ✕
          </button>
        </div>
      )}

      {status === "loading" && (
        <p className="mt-8 text-sm text-ink-3">Loading the in-browser database (about 10 MB the first time)…</p>
      )}
      {status === "error" && (
        <p className="mt-8 text-sm text-higher">
          The in-browser database could not start. It needs a recent browser with WebAssembly; try reloading.
        </p>
      )}

      {status === "ready" && stats && (
        <div className={busy ? "opacity-60 transition-opacity" : "transition-opacity"}>
          <div className="mt-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b border-line pb-3 text-sm">
            <span className="text-ink-2">
              <span className="num font-semibold text-ink">{stats.n.toLocaleString("en-IN")}</span> answers
              {active && (
                <button className="ml-3 text-ink-3 underline hover:text-ink" onClick={() => (setText(""), setLimit(PAGE), setF({ ...EMPTY, sort: f.sort }))}>
                  clear filters
                </button>
              )}
            </span>
            {stats.n > 0 && stats.main_no !== null && stats.evasive !== null && (
              <span className="num text-ink-2" title="Average calibrated probability over the selection: an estimate of the rate, without its interval">
                Estimated rate: <span className="font-semibold text-ink">{pct(stats.main_no)}</span> not answered ·{" "}
                <span className="font-semibold text-ink">{pct(stats.evasive)}</span> evasive
                {stats.n < 300 && <span className="text-ink-3"> (few answers: rough)</span>}
              </span>
            )}
          </div>
          <div className="hidden grid-cols-[minmax(0,1fr)_auto_auto] gap-x-6 pt-3 pb-1 text-xs text-ink-3 sm:grid">
            <span>Question</span>
            <span className="w-[6.5rem]">Evasive</span>
            <span className="w-[6.5rem]">Not answered</span>
          </div>
          <ol>
            {rows.map((a) => (
              <li key={a.id} className="grid gap-x-6 gap-y-2 border-b border-line py-3 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-center">
                <div className="min-w-0">
                  <a href={a.pdf_url} target="_blank" rel="noopener noreferrer" className="font-medium hover:underline">
                    {a.subject || "(no subject)"}
                  </a>
                  <div className="mt-0.5 text-xs leading-relaxed text-ink-3">
                    <span className="num">{a.date}</span> · {a.ministry} · {a.type === "STARRED" ? "Starred" : "Unstarred"}
                    <span className="block truncate">
                      {a.askers.split("; ").slice(0, 3).map((name, i) => (
                        <span key={name}>
                          {i > 0 && ", "}
                          <button className="hover:text-ink hover:underline" onClick={() => set("asker", name)}>
                            {name}
                          </button>
                        </span>
                      ))}
                      {a.askers.split("; ").length > 3 && ` +${a.askers.split("; ").length - 3} more`}
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
                  <span className="flex items-center gap-2">
                    <span className="text-xs text-ink-3 sm:hidden">Evasive</span>
                    <Meter p={a.p_evasive} color="var(--evasive)" label="Probability the answer is evasive" />
                  </span>
                  <span className="flex items-center gap-2">
                    <span className="text-xs whitespace-nowrap text-ink-3 sm:hidden">Unanswered</span>
                    <Meter p={a.p_main_no} color="var(--main)" label="Probability the main question went unanswered" />
                  </span>
                </div>
              </li>
            ))}
          </ol>
          {rows.length === 0 && <p className="py-8 text-sm text-ink-3">No answers match.</p>}
          {rows.length < stats.n && (
            <button onClick={() => setLimit(limit + PAGE)} className="mt-4 rounded-md border border-line px-3 py-1.5 text-sm hover:bg-grid/40">
              Show {Math.min(PAGE, stats.n - rows.length)} more
            </button>
          )}
        </div>
      )}
    </section>
  );
}

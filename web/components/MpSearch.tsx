"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

type Mp = {
  name: string;
  n: number;
  loks: number[];
  party: string | null;
  alliance: string | null;
  main_no: number;
  lo: number;
  hi: number;
  vs_overall: string;
  evasive: number;
  expected: number; // mean rate of the ministries and years this MP asked about
};

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;
const PAGE = 50;
const fold = (s: string) => s.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();

export default function MpSearch() {
  const [mps, setMps] = useState<Mp[] | null>(null);
  const [error, setError] = useState(false);
  const [q, setQ] = useState("");
  const [alliance, setAlliance] = useState("all");
  const [lok, setLok] = useState("all");
  const [sort, setSort] = useState<"excess" | "main_no" | "n" | "name">("excess");
  const [shown, setShown] = useState(PAGE);

  useEffect(() => {
    fetch("/data/mps.json")
      .then((r) => r.json())
      .then(setMps)
      .catch(() => setError(true));
  }, []);

  const rows = useMemo(() => {
    if (!mps) return [];
    const words = fold(q).split(/\s+/).filter(Boolean);
    const out = mps.filter(
      (m) =>
        (alliance === "all" || (m.alliance ?? "unknown") === alliance) &&
        (lok === "all" || m.loks.includes(Number(lok))) &&
        words.every((w) => fold(`${m.name} ${m.party ?? ""}`).includes(w)),
    );
    const v = (m: Mp) => (sort === "excess" ? m.main_no - m.expected : sort === "name" ? 0 : m[sort]);
    return out.sort((a, b) => (sort === "name" ? a.name.localeCompare(b.name) : v(b) - v(a)));
  }, [mps, q, alliance, lok, sort]);

  useEffect(() => setShown(PAGE), [q, alliance, lok, sort]);

  const select = "rounded-md border border-line bg-surface px-2 py-1.5 text-sm";
  return (
    <section className="rounded-xl border border-line bg-surface p-4 sm:p-6">
      <div className="flex flex-wrap gap-2">
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search an MP or party"
          aria-label="Search an MP or party"
          className="min-w-0 flex-1 basis-56 rounded-md border border-line bg-surface px-3 py-1.5 text-sm"
        />
        <select className={select} value={alliance} onChange={(e) => setAlliance(e.target.value)} aria-label="Alliance">
          <option value="all">All alliances</option>
          <option value="NDA">NDA</option>
          <option value="opposition">Opposition</option>
          <option value="unknown">Party unknown</option>
        </select>
        <select className={select} value={lok} onChange={(e) => setLok(e.target.value)} aria-label="Lok Sabha">
          <option value="all">All Lok Sabhas</option>
          <option value="16">16th (2014–19)</option>
          <option value="17">17th (2019–24)</option>
          <option value="18">18th (2024–)</option>
        </select>
        <select className={select} value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} aria-label="Sort">
          <option value="excess">Sort: most above expected</option>
          <option value="main_no">Sort: most unanswered</option>
          <option value="n">Sort: most questions</option>
          <option value="name">Sort: name</option>
        </select>
      </div>

      {error && <p className="mt-6 text-sm text-higher">Could not load the MP data.</p>}
      {!mps && !error && <p className="mt-6 text-sm text-ink-3">Loading…</p>}
      {mps && (
        <>
          <p className="mt-4 text-xs text-ink-3">{rows.length.toLocaleString("en-IN")} MPs</p>
          <div className="overflow-x-auto">
            <table className="mt-2 w-full min-w-[40rem] text-left text-sm">
              <thead className="text-xs text-ink-3">
                <tr>
                  <th className="py-2 font-medium">MP</th>
                  <th className="py-2 pr-3 text-right font-medium">Questions</th>
                  <th className="py-2 pr-3 font-medium">Main question not answered [95% CI]</th>
                  <th className="py-2 pr-3 text-right font-medium" title="Average rate of the ministries and years this MP asked about">
                    Expected
                  </th>
                  <th className="py-2 text-right font-medium">Evasive</th>
                </tr>
              </thead>
              <tbody>
                {rows.slice(0, shown).map((m) => (
                  <tr key={m.name} className="border-t border-line">
                    <td className="py-2 pr-3">
                      <Link href={`/explore/?asker=${encodeURIComponent(m.name)}`} className="hover:underline">
                        {m.name}
                      </Link>
                      <div className="text-xs text-ink-3">
                        {m.party ?? "Party unknown"}
                        {m.alliance ? ` · ${m.alliance === "NDA" ? "NDA" : "Opposition"}` : ""} · LS{" "}
                        {m.loks.join(", ")}
                      </div>
                    </td>
                    <td className="num py-2 pr-3 text-right text-ink-2">{m.n}</td>
                    <td className="num py-2 pr-3 whitespace-nowrap">
                      <span className="font-semibold">{pct(m.main_no)}</span>{" "}
                      <span className="text-xs text-ink-3">
                        {pct(m.lo).replace("%", "")}–{pct(m.hi)}
                      </span>
                      {m.vs_overall && (
                        <span className={`ml-1 text-xs ${m.vs_overall === "higher" ? "text-higher" : "text-lower"}`}>
                          {m.vs_overall === "higher" ? "▲" : "▼"}
                        </span>
                      )}
                    </td>
                    <td className="num py-2 pr-3 text-right whitespace-nowrap text-ink-2">
                      {pct(m.expected)}
                      <span className="block text-xs text-ink-3">
                        {m.main_no >= m.expected ? "+" : "−"}
                        {Math.abs((m.main_no - m.expected) * 100).toFixed(1)} pts
                      </span>
                    </td>
                    <td className="num py-2 text-right text-ink-2">{pct(m.evasive)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shown < rows.length && (
            <button onClick={() => setShown(shown + PAGE)} className="mt-4 rounded-md border border-line px-3 py-1.5 text-sm hover:bg-grid/40">
              Show more
            </button>
          )}
          <p className="mt-4 text-xs leading-relaxed text-ink-3">
            ▲ / ▼: clearly above or below the average once the model&apos;s calibration uncertainty and answer-level noise
            are counted. Party from Wikipedia member lists, matched by name; about 5% of askers could not be matched.
            &ldquo;Expected&rdquo; is the average rate of the ministries and years this MP asked about: it
            removes the rise over time and the ministry mix, but not differences in what each question asked. Click a
            name to see their questions.
          </p>
        </>
      )}
    </section>
  );
}

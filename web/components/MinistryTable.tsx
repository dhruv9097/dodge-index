"use client";

import Link from "next/link";
import { useState } from "react";

export type MinistryRow = {
  name: string;
  slug: string;
  n: number;
  main_no: { rate: number; lo: number; hi: number; vs_overall: string; rank: number | null };
  evasive: { rate: number; lo: number; hi: number; vs_overall: string; rank: number | null };
  phrase_share: number;
  median_words: number;
};

type Key = "main_no" | "evasive" | "n" | "phrase_share" | "name";
const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

function Flag({ v }: { v: string }) {
  if (!v) return null;
  return (
    <span className={v === "higher" ? "text-higher" : "text-lower"} title={`clearly ${v} than average`}>
      {v === "higher" ? " ▲" : " ▼"}
    </span>
  );
}

function Bar({ rate, lo, hi, max, color }: { rate: number; lo: number; hi: number; max: number; color: string }) {
  const at = (v: number) => `${Math.min(100, (v / max) * 100)}%`;
  return (
    <span className="relative hidden h-3 w-24 sm:inline-block" aria-hidden>
      <span className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded" style={{ left: at(lo), width: `calc(${at(hi)} - ${at(lo)})`, background: color, opacity: 0.45 }} />
      <span className="absolute top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full" style={{ left: at(rate), background: color }} />
    </span>
  );
}

export default function MinistryTable({ rows, small }: { rows: MinistryRow[]; small: MinistryRow[] }) {
  const [key, setKey] = useState<Key>("main_no");
  const [desc, setDesc] = useState(true);
  const val = (r: MinistryRow) =>
    key === "main_no" || key === "evasive" ? r[key].rate : key === "name" ? r.name : r[key];
  const sorted = [...rows].sort((a, b) => {
    const [x, y] = [val(a), val(b)];
    const c = typeof x === "string" ? x.localeCompare(y as string) : (x as number) - (y as number);
    return desc ? -c : c;
  });
  const head = (k: Key, label: string, cls = "") => (
    <th className={`py-2 font-medium ${cls}`} aria-sort={key === k ? (desc ? "descending" : "ascending") : "none"}>
      <button
        className={`hover:text-ink ${key === k ? "text-ink" : ""}`}
        onClick={() => (key === k ? setDesc(!desc) : (setKey(k), setDesc(k !== "name")))}
      >
        {label}
        {key === k ? (desc ? " ↓" : " ↑") : ""}
      </button>
    </th>
  );
  const row = (r: MinistryRow, muted = false) => (
    <tr key={r.slug} className={`border-t border-line ${muted ? "text-ink-3" : ""}`}>
      <td className="py-2 pr-3">
        <Link href={`/ministries/${r.slug}/`} className="hover:underline">
          {r.name}
        </Link>
      </td>
      <td className="num py-2 pr-3 text-right text-ink-2">{r.n.toLocaleString("en-IN")}</td>
      <td className="num py-2 pr-3 whitespace-nowrap">
        <Bar {...r.main_no} max={0.3} color="var(--main)" />{" "}
        <span className="font-semibold">{pct(r.main_no.rate)}</span>
        <Flag v={r.main_no.vs_overall} />
      </td>
      <td className="num py-2 pr-3 whitespace-nowrap">
        <Bar {...r.evasive} max={0.15} color="var(--evasive)" />{" "}
        <span className="font-semibold">{pct(r.evasive.rate)}</span>
        <Flag v={r.evasive.vs_overall} />
      </td>
      <td className="num hidden py-2 text-right text-ink-2 md:table-cell">{pct(r.phrase_share)}</td>
    </tr>
  );
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[34rem] text-left text-sm">
        <thead className="text-xs text-ink-3">
          <tr>
            {head("name", "Ministry")}
            {head("n", "Answers", "text-right pr-3")}
            {head("main_no", "Main question not answered")}
            {head("evasive", "Evasive")}
            {head("phrase_share", "Stock phrase", "hidden text-right md:table-cell")}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => row(r))}
          <tr>
            <td colSpan={5} className="pt-6 pb-1 text-xs text-ink-3">
              Fewer than 300 answers: shown, not ranked
            </td>
          </tr>
          {small.map((r) => row(r, true))}
        </tbody>
      </table>
    </div>
  );
}

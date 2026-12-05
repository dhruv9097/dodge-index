// Build-time data access. The JSON files are written by `python -m dodge.export`.
import fs from "node:fs";
import path from "node:path";

const DIR = path.join(process.cwd(), "public", "data");

function read<T>(name: string): T {
  return JSON.parse(fs.readFileSync(path.join(DIR, name), "utf8")) as T;
}

export type Interval = { rate: number; lo: number; hi: number };
export type Ranked = Interval & {
  vs_overall: "higher" | "lower" | "";
  rank: number | null;
  rank_lo: number | null;
  rank_hi: number | null;
};

export type GroupRow = {
  n: number;
  rate: number;
  lo: number;
  hi: number;
  vs_overall: string | null;
  rate_main_no: number;
  lo_main_no: number;
  hi_main_no: number;
  vs_overall_main_no: string | null;
  [key: string]: string | number | null;
};

export type Summary = {
  generated: string;
  model: string;
  n_answers: number;
  n_ministries: number;
  date_min: string;
  date_max: string;
  overall: { evasive: Interval; main_no: Interval };
  years: (GroupRow & { year: number })[];
  median_words: { year: number; words: number }[];
  lok_sabha: (GroupRow & { lok_no: number })[];
  type: (GroupRow & { type: string })[];
  asker: (GroupRow & { asker: string })[];
  politics: { labels: string; target: string; controls: string; opposition_minus_nda_pp: number; lo: number; hi: number; n: number }[];
  trend: { labels: string; controls: string; slope_pp_per_year: number; lo: number; hi: number; n: number }[];
  n_mps: number;
  min_mp: number;
};

export type TopAnswer = {
  id: string;
  date: string;
  subject: string;
  p_evasive: number;
  p_main_no: number;
  pdf_url: string;
};

export type YearPoint = { year: number; n: number; evasive: Interval; main_no: Interval };

export type Ministry = {
  name: string;
  slug: string;
  n: number;
  evasive: Ranked;
  main_no: Ranked;
  phrase_share: number;
  median_words: number;
  years: YearPoint[];
  top: TopAnswer[];
};

export const summary = (): Summary => read<Summary>("summary.json");
export const ministries = (): Ministry[] => read<Ministry[]>("ministries.json");

/** Ministries big enough to rank (300+ answers), in the order of `key`'s rate. */
export function ranked(key: "evasive" | "main_no"): Ministry[] {
  return ministries()
    .filter((m) => m[key].rank !== null)
    .sort((a, b) => b[key].rate - a[key].rate);
}

export const pct = (x: number, digits = 1) => `${(x * 100).toFixed(digits)}%`;
export const int = (x: number) => x.toLocaleString("en-IN");

/** "2026-04-02" -> "April 2026" */
export const monthYear = (iso: string) =>
  new Date(iso + "T00:00:00Z").toLocaleDateString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" });

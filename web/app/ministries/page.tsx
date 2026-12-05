import type { Metadata } from "next";
import MinistryTable, { type MinistryRow } from "@/components/MinistryTable";
import { ministries, pct, summary } from "@/lib/data";

export const metadata: Metadata = { title: "Ministries" };

export default function Ministries() {
  const s = summary();
  const strip = (m: ReturnType<typeof ministries>[number]): MinistryRow => ({
    name: m.name,
    slug: m.slug,
    n: m.n,
    main_no: { ...m.main_no },
    evasive: { ...m.evasive },
    phrase_share: m.phrase_share,
    median_words: m.median_words,
  });
  const all = ministries();
  const big = all.filter((m) => m.evasive.rank !== null).map(strip);
  const small = all.filter((m) => m.evasive.rank === null).sort((a, b) => b.n - a.n).map(strip);
  const above = big.filter((m) => m.main_no.vs_overall === "higher").length;
  const below = big.filter((m) => m.main_no.vs_overall === "lower").length;
  return (
    <>
      <section className="pt-14 pb-8">
        <h1 className="text-4xl font-semibold tracking-tight">Ministries</h1>
        <p className="mt-4 max-w-3xl leading-relaxed text-ink-2">
          {big.length} ministries gave 300 or more answers between {s.date_min.slice(0, 4)} and {s.date_max.slice(0, 4)}.
          Across all of them, {pct(s.overall.main_no.rate)} of answers left the main question unanswered and{" "}
          {pct(s.overall.evasive.rate)} were evasive. On the first measure {above} ministries are clearly above that
          average (<span className="text-higher">▲</span>) and {below} clearly below (<span className="text-lower">▼</span>
          ); for the rest the difference is within the uncertainty. Ministries are grouped under their current names
          across renames and mergers (Human Resource Development is counted as Education, for example).
        </p>
      </section>
      <section className="rounded-xl border border-line bg-surface p-4 sm:p-6">
        <MinistryTable rows={big} small={small} />
        <p className="mt-4 text-xs leading-relaxed text-ink-3">
          Dots are rates; lines are 95% intervals. &ldquo;Stock phrase&rdquo; is the share of answers containing a
          line such as &ldquo;State subject&rdquo; or &ldquo;not maintained centrally&rdquo;, the naive measure the
          model replaces. Click a column to sort.
        </p>
      </section>
    </>
  );
}

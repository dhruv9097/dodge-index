import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import TrendChart from "@/components/TrendChart";
import { int, ministries, pct, ranked, summary } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return ministries().map((m) => ({ slug: m.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  const m = ministries().find((x) => x.slug === slug);
  return { title: m ? `Ministry of ${m.name}` : "Ministry" };
}

function Verdict({ v, what }: { v: string; what: string }) {
  if (v === "higher") return <span className="text-higher">▲ clearly above average {what}</span>;
  if (v === "lower") return <span className="text-lower">▼ clearly below average {what}</span>;
  return <span className="text-ink-3">not clearly different from average</span>;
}

export default async function MinistryPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const m = ministries().find((x) => x.slug === slug);
  if (!m) notFound();
  const s = summary();
  const n = ranked("evasive").length;
  const overall = Object.fromEntries(s.years.map((y) => [y.year, { main_no: y.rate_main_no, evasive: y.rate }]));
  const points = m.years.filter((y) => y.n >= 30);
  const dropped = m.years.length - points.length;
  const rank = (k: "main_no" | "evasive") =>
    m[k].rank === null ? null : `${m[k].rank}${m[k].rank_lo !== m[k].rank_hi ? ` (95% range ${m[k].rank_lo}–${m[k].rank_hi})` : ""} of ${n}`;

  return (
    <>
      <section className="pt-14 pb-8">
        <Link href="/ministries/" className="text-sm text-ink-3 hover:text-ink">
          ← Ministries
        </Link>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight text-balance">Ministry of {m.name}</h1>
        <p className="mt-3 text-ink-2">
          {int(m.n)} answers scored · median answer {Math.round(m.median_words)} words ·{" "}
          {pct(m.phrase_share)} contain a stock phrase
        </p>
      </section>

      <section className="grid gap-px overflow-hidden rounded-xl border border-line bg-[var(--line)] sm:grid-cols-2">
        {(
          [
            ["main_no", "Main question not answered", s.overall.main_no.rate],
            ["evasive", "Evasive: deflected or dodged", s.overall.evasive.rate],
          ] as const
        ).map(([k, label, avg]) => (
          <div key={k} className="bg-surface p-6">
            <div className="flex items-center gap-2 text-sm text-ink-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: k === "main_no" ? "var(--main)" : "var(--evasive)" }} />
              {label}
            </div>
            <div className="mt-2 text-4xl font-semibold tracking-tight">{pct(m[k].rate)}</div>
            <div className="num mt-1 text-sm text-ink-3">
              95% CI {pct(m[k].lo)}–{pct(m[k].hi)} · all ministries {pct(avg)}
            </div>
            <div className="mt-3 text-sm">
              {m[k].rank === null ? (
                <span className="text-ink-3">Too few answers to rank</span>
              ) : (
                <>
                  <div className="text-ink-2">Rank {rank(k)}</div>
                  <Verdict v={m[k].vs_overall} what="" />
                </>
              )}
            </div>
          </div>
        ))}
      </section>

      {points.length >= 2 && (
        <section className="mt-12">
          <h2 className="text-xl font-semibold tracking-tight">By year</h2>
          <div className="mt-4 rounded-xl border border-line bg-surface p-4 sm:p-6">
            <TrendChart
              points={points}
              overall={overall}
              caption={`Grey lines: all ministries.${dropped ? ` ${dropped} year(s) with fewer than 30 answers left out.` : ""} Bands are 95% intervals; small years are noisy.`}
            />
          </div>
        </section>
      )}

      <section className="mt-12">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-xl font-semibold tracking-tight">Highest-scoring answers</h2>
          <Link href={`/explore/?ministry=${m.slug}`} className="link text-sm text-ink-2">
            Search all {int(m.n)} answers →
          </Link>
        </div>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-ink-3">
          The answers the model is most confident are evasive. Even at the top, it is wrong some of the time: open the
          PDF and judge for yourself.
        </p>
        <ol className="mt-4 divide-y divide-[var(--line)] rounded-xl border border-line bg-surface">
          {m.top.map((a) => (
            <li key={a.id} className="flex flex-col gap-1 p-4 sm:flex-row sm:items-center sm:gap-4">
              <div className="min-w-0 flex-1">
                <a href={a.pdf_url} target="_blank" rel="noopener noreferrer" className="font-medium hover:underline">
                  {a.subject}
                </a>
                <div className="num text-xs text-ink-3">
                  {a.date} · {a.id}
                </div>
              </div>
              <div className="num flex shrink-0 gap-4 text-sm">
                <span title="Probability the answer is evasive">
                  <span className="text-ink-3">evasive </span>
                  <span className="font-semibold">{Math.round(a.p_evasive * 100)}%</span>
                </span>
                <span title="Probability the main question went unanswered">
                  <span className="text-ink-3">not answered </span>
                  <span className="font-semibold">{Math.round(a.p_main_no * 100)}%</span>
                </span>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}

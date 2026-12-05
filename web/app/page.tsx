import Link from "next/link";
import IntervalList from "@/components/IntervalList";
import TrendChart, { type TrendPoint } from "@/components/TrendChart";
import { int, ministries, monthYear, pct, ranked, summary } from "@/lib/data";

function yearPoints(): TrendPoint[] {
  return summary()
    .years.slice()
    .sort((a, b) => a.year - b.year)
    .map((r) => ({
      year: r.year,
      n: r.n,
      main_no: { rate: r.rate_main_no, lo: r.lo_main_no, hi: r.hi_main_no },
      evasive: { rate: r.rate, lo: r.lo, hi: r.hi },
    }));
}

export default function Home() {
  const s = summary();
  const years = yearPoints();
  const first = years[0];
  const last = years[years.length - 1];
  const prev = years[years.length - 2];
  const byMain = ranked("main_no");
  const byEvasive = ranked("evasive");
  const words = s.median_words;
  const slope = s.trend.find((t) => t.labels.startsWith("student") && t.controls.startsWith("with"))!;
  const gemSlope = s.trend.find((t) => t.labels.startsWith("Gemini") && t.controls.startsWith("with"))!;
  const opp = s.asker.find((a) => a.asker === "opposition")!;
  const nda = s.asker.find((a) => a.asker === "NDA")!;
  const gap = s.politics.find((p) => p.labels === "student" && p.target === "p_main_no" && p.controls === "controls")!;
  const gapEv = s.politics.find((p) => p.labels === "student" && p.target === "p_evasive" && p.controls === "controls")!;
  const all = ministries();
  const phraseCases = ["youth-affairs-and-sports", "jal-shakti", "ayush", "information-and-broadcasting", "law-and-justice"]
    .map((slug) => all.find((m) => m.slug === slug)!)
    .filter(Boolean);
  const evasiveRank = (slug: string) => byEvasive.findIndex((m) => m.slug === slug) + 1;
  const phraseRank = (slug: string) =>
    [...byEvasive].sort((a, b) => b.phrase_share - a.phrase_share).findIndex((m) => m.slug === slug) + 1;

  return (
    <>
      <section className="pt-14 pb-10 sm:pt-20">
        <p className="mb-4 text-sm font-medium tracking-wide text-ink-3 uppercase">
          Lok Sabha written answers · {s.date_min.slice(0, 4)}–{s.date_max.slice(0, 4)}
        </p>
        <h1 className="max-w-3xl text-[2.1rem] leading-[1.12] font-semibold tracking-tight text-balance sm:text-5xl">
          Roughly 15% of ministers’ answers leave the MP’s main question unanswered. The share is rising.
        </h1>
        <p className="mt-6 max-w-2xl text-lg leading-relaxed text-ink-2">
          We scored all {int(s.n_answers)} written answers that ministries gave in the 16th, 17th and 18th Lok Sabha
          with a language model trained to read them the way a careful reader would: did the minister answer what was
          asked, or talk around it?
        </p>
      </section>

      <section className="grid gap-px overflow-hidden rounded-xl border border-line bg-[var(--line)] sm:grid-cols-3">
        <div className="bg-surface p-6">
          <div className="text-sm text-ink-2">Main question not answered</div>
          <div className="mt-2 text-5xl font-semibold tracking-tight">{pct(s.overall.main_no.rate)}</div>
          <div className="num mt-2 text-sm text-ink-3">
            95% CI {pct(s.overall.main_no.lo)}–{pct(s.overall.main_no.hi)}
          </div>
        </div>
        <div className="bg-surface p-6">
          <div className="text-sm text-ink-2">Evasive: deflected or dodged</div>
          <div className="mt-2 text-3xl font-semibold tracking-tight">{pct(s.overall.evasive.rate)}</div>
          <div className="num mt-2 text-sm text-ink-3">
            95% CI {pct(s.overall.evasive.lo)}–{pct(s.overall.evasive.hi)}
          </div>
        </div>
        <div className="bg-surface p-6">
          <div className="text-sm text-ink-2">Not answered, {last.year}</div>
          <div className="mt-2 text-3xl font-semibold tracking-tight">{pct(last.main_no.rate)}</div>
          <div className="num mt-2 text-sm text-ink-3">
            up from {pct(first.main_no.rate)} in {first.year}
          </div>
        </div>
      </section>

      <section className="mt-16">
        <h2 className="text-2xl font-semibold tracking-tight">Answers are getting longer, and less often answer the question</h2>
        <p className="mt-3 max-w-3xl leading-relaxed text-ink-2">
          The share of answers that skip the core question rose from {pct(first.main_no.rate)} in {first.year} to{" "}
          {pct(prev.main_no.rate)} in {prev.year} and {pct(last.main_no.rate)} in the first months of {last.year}. Over
          the same years the median answer doubled, from {words[0].words} to {words[words.length - 1].words} words. Length
          doesn&apos;t explain it: the rise shows up among short and long answers alike, and with length, question type
          and ministry held fixed the trend is <strong className="text-ink">+{slope.slope_pp_per_year.toFixed(1)} points a year</strong>{" "}
          (95% CI {slope.lo.toFixed(1)} to {slope.hi.toFixed(1)}). Gemini&apos;s own labels on a 6,000-answer sample give{" "}
          +{gemSlope.slope_pp_per_year.toFixed(1)}. Outright evasion stays flat at around 5%.
        </p>
        <div className="mt-6 rounded-xl border border-line bg-surface p-4 sm:p-6">
          <TrendChart
            points={years}
            caption={`Share of answers per calendar year (${first.year} starts in July; ${last.year} runs to ${monthYear(s.date_max)}). Shaded bands are 95% intervals covering both the model's calibration and answer-level noise.`}
          />
        </div>
      </section>

      <section className="mt-16">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-2xl font-semibold tracking-tight">Which ministries answer least?</h2>
          <Link href="/ministries/" className="link text-sm text-ink-2">
            All {byMain.length} ministries →
          </Link>
        </div>
        <p className="mt-3 max-w-3xl leading-relaxed text-ink-2">
          Law and Justice tops both lists, and on evasion its 95% rank interval is 1st to 1st. Most of the middle of
          the table can&apos;t be told apart, so the lists mark only the ministries whose rate is clearly above or below
          the average.
        </p>
        <div className="mt-6 grid gap-6">
          <div className="rounded-xl border border-line bg-surface p-4 sm:p-6">
            <h3 className="mb-1 font-semibold">Main question not answered</h3>
            <p className="mb-4 text-sm text-ink-3">Highest 10 of {byMain.length}</p>
            <IntervalList
              color="var(--main)"
              overall={s.overall.main_no.rate}
              max={0.3}
              rows={byMain.slice(0, 10).map((m) => ({
                key: m.slug,
                label: m.name,
                href: `/ministries/${m.slug}/`,
                ...m.main_no,
                note: m.main_no.vs_overall || undefined,
              }))}
            />
          </div>
          <div className="rounded-xl border border-line bg-surface p-4 sm:p-6">
            <h3 className="mb-1 font-semibold">Evasive answers</h3>
            <p className="mb-4 text-sm text-ink-3">Highest 10 of {byEvasive.length}</p>
            <IntervalList
              color="var(--evasive)"
              overall={s.overall.evasive.rate}
              max={0.15}
              rows={byEvasive.slice(0, 10).map((m) => ({
                key: m.slug,
                label: m.name,
                href: `/ministries/${m.slug}/`,
                ...m.evasive,
                note: m.evasive.vs_overall || undefined,
              }))}
            />
          </div>
        </div>
      </section>

      <section className="mt-16 grid gap-10 lg:grid-cols-2">
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Stock phrases are a poor guide</h2>
          <p className="mt-3 leading-relaxed text-ink-2">
            Searching answers for lines like &ldquo;this is a State subject&rdquo; or &ldquo;data is not maintained
            centrally&rdquo; ranks ministries very differently. Water and sports really are State subjects, and those
            answers usually go on to give the figures anyway. Reading the whole answer changes the picture.
          </p>
          <table className="num mt-5 w-full text-sm">
            <thead className="text-left text-xs text-ink-3">
              <tr>
                <th className="py-1.5 font-medium">Ministry</th>
                <th className="py-1.5 text-right font-medium">Has a stock phrase</th>
                <th className="py-1.5 text-right font-medium">Evasive (model)</th>
              </tr>
            </thead>
            <tbody>
              {phraseCases.map((m) => (
                <tr key={m.slug} className="border-t border-line">
                  <td className="py-2">
                    <Link className="link" href={`/ministries/${m.slug}/`}>
                      {m.name}
                    </Link>
                  </td>
                  <td className="py-2 text-right">
                    {pct(m.phrase_share)} <span className="text-xs text-ink-3">#{phraseRank(m.slug)}</span>
                  </td>
                  <td className="py-2 text-right">
                    {pct(m.evasive.rate)} <span className="text-xs text-ink-3">#{evasiveRank(m.slug)}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-ink-3">Rank among {byEvasive.length} ministries with 300+ answers.</p>
        </div>
        <div>
          <h2 className="text-2xl font-semibold tracking-tight">Opposition questions go unanswered slightly more</h2>
          <p className="mt-3 leading-relaxed text-ink-2">
            Questions asked only by opposition MPs leave the main question unanswered {pct(opp.rate_main_no)} of the
            time, against {pct(nda.rate_main_no)} for questions from MPs of the ruling NDA. Part of that is where the
            questions go: opposition MPs ask different ministries. With ministry, year, type and length held fixed, the
            gap is <strong className="text-ink">{gap.opposition_minus_nda_pp.toFixed(1)} points</strong> (95% CI{" "}
            {gap.lo.toFixed(1)} to {gap.hi.toFixed(1)}): real, but small. For evasion the gap is{" "}
            {gapEv.opposition_minus_nda_pp.toFixed(2)} points and not distinguishable from zero.
          </p>
          <div className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-line bg-[var(--line)] text-sm">
            {[
              { label: "Opposition askers", r: opp },
              { label: "NDA askers", r: nda },
            ].map(({ label, r }) => (
              <div key={label} className="bg-surface p-4">
                <div className="text-ink-2">{label}</div>
                <div className="mt-1 text-2xl font-semibold">{pct(r.rate_main_no)}</div>
                <div className="num text-xs text-ink-3">
                  not answered · {int(r.n)} questions
                </div>
              </div>
            ))}
          </div>
          <p className="mt-3 text-sm text-ink-3">
            All three Lok Sabhas sat under the same ruling coalition, so this compares askers, not governments.{" "}
            <Link href="/mps/" className="link">
              Look up an MP →
            </Link>
          </p>
        </div>
      </section>

      <section className="mt-16 rounded-xl border border-line bg-surface p-6">
        <h2 className="text-lg font-semibold">How to read these numbers</h2>
        <ul className="mt-3 grid gap-3 text-sm leading-relaxed text-ink-2 sm:grid-cols-3">
          <li>
            <strong className="text-ink">Rates, not verdicts.</strong> The model is right about individual answers only
            about half the time it flags one. Averaged over hundreds of answers, its rates match independent labels
            closely.
          </li>
          <li>
            <strong className="text-ink">Partial answers are normal.</strong> Most answers skip some follow-up part.
            &ldquo;Main question not answered&rdquo; is stricter: the MP didn&apos;t get the central thing they asked for.
          </li>
          <li>
            <strong className="text-ink">Check the source.</strong> Every answer links to the official PDF on
            sansad.in.{" "}
            <Link href="/method/" className="link">
              How this was built →
            </Link>
          </li>
        </ul>
      </section>
    </>
  );
}

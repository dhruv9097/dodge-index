import type { Metadata } from "next";
import MpSearch from "@/components/MpSearch";
import { pct, summary } from "@/lib/data";

export const metadata: Metadata = { title: "MPs" };

export default function Mps() {
  const s = summary();
  return (
    <>
      <section className="pt-14 pb-8">
        <h1 className="text-4xl font-semibold tracking-tight">Whose questions go unanswered?</h1>
        <p className="mt-4 max-w-3xl leading-relaxed text-ink-2">
          For each of the {s.n_mps.toLocaleString("en-IN")} MPs who asked {s.min_mp} or more questions, the share of their
          questions whose main point the ministry did not answer (average {pct(s.overall.main_no.rate)}). This describes
          how ministries answered them, not the MP. Rates rose over time and differ by ministry, so each MP is also shown
          against the rate expected for the ministries and years they asked about. Most MPs are within the uncertainty
          of the average: compare with care.
        </p>
      </section>
      <MpSearch />
    </>
  );
}

import type { Metadata } from "next";
import Explorer from "@/components/Explorer";
import { int, ministries, summary } from "@/lib/data";

export const metadata: Metadata = { title: "Answers" };

export default function Explore() {
  const s = summary();
  const options = ministries()
    .map((m) => ({ slug: m.slug, name: m.name }))
    .sort((a, b) => a.name.localeCompare(b.name));
  const years = s.years.map((y) => y.year).sort();
  return (
    <>
      <section className="pt-14 pb-8">
        <h1 className="text-4xl font-semibold tracking-tight">Search the answers</h1>
        <p className="mt-4 max-w-3xl leading-relaxed text-ink-2">
          All {int(s.n_answers)} scored answers, searchable by subject and MP. Each shows two probabilities from the model:
          that the answer is evasive, and that it left the main question unanswered. Treat them as a pointer to answers
          worth reading, not a verdict. The full text is in the official PDF linked from each subject.
        </p>
      </section>
      <Explorer ministries={options} years={years} />
    </>
  );
}

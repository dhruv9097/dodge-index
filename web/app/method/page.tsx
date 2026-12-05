import type { Metadata } from "next";
import Link from "next/link";
import { int, pct, summary } from "@/lib/data";

export const metadata: Metadata = { title: "Method" };

const REPO = "https://github.com/dhruv9097/dodge-index";

export default function Method() {
  const s = summary();
  return (
    <article className="prose-body max-w-3xl pt-14">
      <h1 className="mb-6 text-4xl font-semibold tracking-tight">How this was built</h1>
      <p>
        <strong>Short version:</strong> a detailed codebook defines what counts as answering a question. A large language
        model labelled 6,000 answers under it, and those labels trained a small model that scored all{" "}
        {int(s.n_answers)} answers. The small model&apos;s probabilities were then corrected so that its rates match the
        large model&apos;s, and every rate on this site carries an interval for that correction. Everything runs on free
        tiers, and the code, labels and numbers are{" "}
        <a className="link" href={REPO}>
          on GitHub
        </a>
        .
      </p>

      <h2>The data</h2>
      <p>
        Questions and answers come from{" "}
        <a className="link" href="https://huggingface.co/datasets/opensansad/lok-sabha-qa">
          OpenSansad&apos;s Lok Sabha dataset
        </a>{" "}
        (CC BY 4.0): 150,808 questions from July 2015 to April 2026, covering the 16th, 17th and 18th Lok Sabha. The{" "}
        {int(s.n_answers)} scored here are those with an answer of 10 to 2,000 words. Ministries are grouped under their
        current names across renames and mergers. MP parties come from Wikipedia&apos;s member lists, pinned to fixed
        revisions and matched by name: 95% of question-asker pairs matched.
      </p>
      <p>
        One limit up front: the same coalition (the NDA) governed throughout, so the data can compare ministries, years
        and askers, but not governments.
      </p>

      <h2>What counts as an answer</h2>
      <p>
        Questions in the Lok Sabha come in parts: &ldquo;(a) whether the Government has&hellip; (b) if so, the details&hellip;
        (c) the steps taken&hellip;&rdquo;. The{" "}
        <a className="link" href={`${REPO}/blob/main/labels/CODEBOOK.md`}>
          codebook
        </a>{" "}
        (adapted from Rasiah&apos;s 2010 framework for evasion in parliament) judges each part: answered, not answered,
        or deflected with a reason (&ldquo;this is a State subject&rdquo;, &ldquo;information is being collected&rdquo;).
        From the parts:
      </p>
      <table>
        <thead>
          <tr>
            <th>Label</th>
            <th>Rule</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>full</td>
            <td>every part answered</td>
          </tr>
          <tr>
            <td>partial</td>
            <td>some parts answered, some not</td>
          </tr>
          <tr>
            <td>deflect</td>
            <td>nothing answered, and a reason given</td>
          </tr>
          <tr>
            <td>dodge</td>
            <td>nothing answered, no reason given</td>
          </tr>
        </tbody>
      </table>
      <p>
        <strong>Evasive</strong> on this site means deflect or dodge. Separately, a reader judges whether the MP got the{" "}
        <strong>main</strong> thing the question was after. That is the headline measure, because partial answers are
        the norm: ministers usually answer the headline and drop follow-ups such as reasons, timelines or state-wise
        figures. &ldquo;Main question not answered&rdquo; catches answers where the core itself was skipped, deflected or
        buried in boilerplate. Rules cover the hard cases: a plain &ldquo;No&rdquo; is an answer; a rejected premise
        with substance is an answer; &ldquo;does not arise&rdquo; is an answer only after a negative reply to the
        condition; a pointer to a website without the figures is not.
      </p>

      <h2>Reference labels and the language model</h2>
      <p>
        250 answers (a 150-item development set and a 100-item test set, drawn so that half contain a stock non-answer
        phrase, and weighted back to the population) were labelled as a reference by Claude (Opus) in five independent
        runs. Those runs agree with each other at Fleiss&apos; κ 0.93 on the item label and 0.73 on the main question:
        the main-question judgment is noisier for every labeller. A first human check of 10 items found the strict
        part-level labels too harsh against a reader&apos;s overall impression (2 of 10 agree), which is why the
        main-question measure exists (8 of 10 agree). A larger human check is still to come.
      </p>
      <p>
        Gemini 3.5 Flash-Lite, prompted with the codebook, then labelled 6,000 answers. Its prompt was tuned on the
        development set only, and it was scored once on the held-out test set:
      </p>
      <table>
        <thead>
          <tr>
            <th>Agreement with the reference (Cohen&apos;s κ)</th>
            <th>Item label</th>
            <th>Main question</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Gemini, test set</td>
            <td className="num">0.75</td>
            <td className="num">0.58</td>
          </tr>
          <tr>
            <td>Small model, test set</td>
            <td className="num">0.41</td>
            <td className="num">0.50</td>
          </tr>
          <tr>
            <td>Stock-phrase search</td>
            <td colSpan={2}>precision 4–6%: almost every answer it flags answers at least part of the question</td>
          </tr>
        </tbody>
      </table>

      <h2>The small model</h2>
      <p>
        Labelling 139,000 answers with an LLM was out of reach on free quotas (about 500 requests a day), so the Gemini
        labels were distilled into ModernBERT-large, fine-tuned on a free Kaggle GPU with 2,048 tokens of context (enough
        for question and answer in 9 of 10 cases). Four training runs were tried and the fourth frozen before the test
        set was scored. It then scored every answer in about 70 minutes.
      </p>
      <p>
        On its own the small model under-detects evasion: it is precise but cautious, calling 2% of answers evasive where
        Gemini calls 5.6%. So its probabilities are recalibrated (Platt scaling, fitted on 593 held-out answers that
        Gemini labelled). After that, its rates match Gemini&apos;s on held-out data (5.5% vs 5.6% evasive, 15.5% vs
        15.6% main question not answered) and are close to the reference labels on the development set.
      </p>

      <h2>Uncertainty</h2>
      <p>Every interval on the site combines two sources of error:</p>
      <ul>
        <li>
          <strong>The correction.</strong> The calibration rests on 593 answers. It is refitted on 300 to 500 bootstrap
          resamples, and every rate is recomputed each time. This error moves all groups together, so it mostly cancels
          when groups are compared, and &ldquo;above average&rdquo; or a rank range is judged within each draw.
        </li>
        <li>
          <strong>Answer-level noise.</strong> A probability of 30% is not 30% of an evasion. Each answer is treated as a
          coin flip with its probability.
        </li>
      </ul>
      <p>
        Groups under 300 answers are shown but not ranked. Trends and the ruling-versus-opposition gap use a linear model
        with year, answer and question length, question type and ministry, with intervals from resampling whole
        parliamentary sessions, and are repeated on Gemini&apos;s own labels as a check that does not depend on the small
        model.
      </p>

      <h2>Known limits</h2>
      <ul>
        <li>
          <strong>Single answers are unreliable.</strong> When the model flags an answer, it agrees with Gemini about half
          the time. Use the per-answer probabilities to find answers worth reading, and the rates to compare.
        </li>
        <li>
          <strong>Errors are mostly full versus partial,</strong> the boundary that matters least here. The model rarely
          confuses a real answer with a complete dodge.
        </li>
        <li>
          <strong>Differences between ministries are partly about topics.</strong> Some questions can&apos;t be answered
          centrally (water and policing are State subjects), and some ministries get harder questions. Ministry rates
          from the small model correlate with Gemini&apos;s own labels at r 0.59 (evasive) and 0.71 (main question);
          ministry-specific model errors are possible.
        </li>
        <li>
          <strong>Text problems.</strong> Some answers are OCR text from PDFs, a few have the wrong answer attached, and
          long answers beyond 2,048 tokens are cut. Answers with tables (&ldquo;statement laid on the Table&rdquo;) are
          judged on the text extracted from them.
        </li>
        <li>
          <strong>MP matching.</strong> About 5% of askers (mostly nominated members and by-election winners) have no
          party. Alliance is fixed at the start of each Lok Sabha; results hold when parties that switched mid-term are
          dropped.
        </li>
      </ul>

      <h2>Reproduce it</h2>
      <p>
        Each step is one command in the repository (<code>dodge.prepare</code>, <code>dodge.llm</code>,{" "}
        <code>dodge.student</code>, <code>dodge.calibrate</code>, <code>dodge.rates</code>, <code>dodge.export</code>).
        This site is a static export reading the same files: the answer search runs DuckDB in your browser against a
        Parquet file, with no server. Data as of {s.generated}, model <code>{s.model}</code>. Overall rates:{" "}
        {pct(s.overall.main_no.rate)} main question not answered, {pct(s.overall.evasive.rate)} evasive.
      </p>
      <p>
        <Link className="link" href="/explore/">
          Search the answers →
        </Link>
      </p>
    </article>
  );
}

# Dodge Index: plan

Goal: measure how directly Indian ministers answer questions in the Lok Sabha,
at the scale of every recorded answer, and publish it as an explorer anyone can check.

Budget: ₹0. Everything runs on free tiers.

## Data

- **Source:** [opensansad/lok-sabha-qa](https://huggingface.co/datasets/opensansad/lok-sabha-qa), CC-BY-4.0.
  150,808 Q&A pairs, 16th-18th Lok Sabha (Jul 2015 to Mar 2026). 788 MB as 5 Parquet shards.
- **Fields we use:** id, lok_no, session_no, type (STARRED/UNSTARRED), date, subject, ministry,
  members, question_text, answer_text, pdf_url.
- **Missing:** MP party. Needs a separate join (sansad.in member pages or Lok Sabha member lists).
- **Not usable:** the TCPD 1999-2019 dataset. Its download site (qh.lokdhaba.ashoka.edu.in) is
  an empty server as of Nov 2026.
- **Caveat for analysis:** all three Lok Sabhas fall under the same ruling coalition, so we compare
  ministries, ruling vs opposition MPs, question types and topics, not governments.

## Free stack

| Job | Tool |
|---|---|
| Data wrangling | Python 3.12, uv, Polars/DuckDB |
| LLM labeling | Gemini API free tier (fallback: Groq free tier) |
| Small-model training | Kaggle / Colab free GPU |
| Hosting data | Hugging Face datasets |
| Web app | Next.js static export on Vercel, DuckDB-WASM reading Parquet in the browser |

## Milestones

### M0: Data in hand
- [x] Download the shards (787 MB), drop `full_text` and save `data/processed/qa.parquet`
  (208 MB, 150,808 rows, 148,783 with answer text).
- [x] Regex baseline (`src/dodge/phrases.py`) and a first pass (`python -m dodge.explore`).
- [x] Normalise ministry names across renames (e.g. WATER RESOURCES... became JAL SHAKTI; stray double spaces).
  `dodge.ministries`: 70 raw names -> 57 current ones (8 renames/spellings, 5 mergers), as `ministry_std`
  in `qa.parquet`. Communications and IT (split in 2016) keeps its own name. Raw `ministry` is unchanged,
  since the student was trained on it.
- [x] Join MP party data (`python -m dodge.parties fetch`, then `build`). Source: Wikipedia member lists
  of the 16th-18th Lok Sabha (CC BY-SA), pinned to revisions from Feb 2019, Feb 2024 and May 2025, since the
  live 18th list showed the Trinamool MPs under other party names in Dec 2026. Names matched within each
  Lok Sabha (titles dropped; every word of the shorter name must match a word, close spelling or initial of
  the other; joined words like VIJAYKUMAR only near-exactly). **1,398 of 1,458 askers matched, 95.4% of
  259,689 question-asker pairs.** The 16 least-similar accepted matches were all checked by hand and are
  right; unmatched are mostly nominated members, "-bhai" name forms and by-election winners. NDA defined
  by party at the start of each term (`dodge.parties.NDA`); `data/parties/members.csv`, `askers.csv`.

**What the first pass showed:**
- 14.4% of answers contain at least one stock non-answer phrase. Starred and unstarred
  questions are nearly identical (14.1% vs 14.4%).
- The ministry ranking from regex alone is misleading. Jal Shakti (36%) and Youth Affairs & Sports (41%)
  are at the top mostly because "water" and "sports" really are State subjects under the
  Constitution. Saying so is often accurate, and many of those answers go on to give the data anyway.
- About half of "does not arise" matches follow a plain "No" ("(a) No. (b) Does not arise."),
  which is a direct answer, not a dodge.
- Takeaway: phrase matching can't tell a legitimate redirect from a dodge, which is why the
  labelling scheme and the LLM step are needed. The codebook must separate
  "redirects but still answers" from "redirects instead of answering".

### M1: Label scheme and gold set
- [x] Codebook v1 (`labels/CODEBOOK.md`): `full` / `partial` / `deflect` / `dodge` / `unreadable`,
  with decision rules and real worked examples.
- [x] Stratified gold sample (`python -m dodge.sample`): 500 items, half with a stock phrase,
  150 dev and 350 held-out test, with weights for re-weighting back to the population.
- [x] Labelling tool (`python -m dodge.label`, http://localhost:8765) and agreement script
  (`python -m dodge.agreement`).
- [x] **Reference labels by Claude (claude-opus-5-5), not a human:** 250 items (all 150 dev + 100 test)
  in 5 independent runs (`labels/reference.jsonl`, `python -m dodge.reference`).
  All 5 runs also labelled the same 10 calibration items: Fleiss' κ = **0.81** on the 5 labels,
  **1.00** on answered vs non-answer, with 8/10 unanimous.
- [x] Codebook v2 from the labellers' notes, then **all 250 items re-labelled** under it
  (`labels/reference/v2/`, with v1 kept in `labels/reference/v1/`).
- [ ] Human check of the reference labels. **This is now the main open question** (see below).

**v2 results (248 scored items):**
- Consistency improved: Fleiss' κ **0.93** on the calibration items (0.81 under v1), with 9/10 unanimous.
- Re-weighted: 44.8% full, 50.9% partial, 1.3% deflect, 3.0% dodge.
  **Parts: 75.6% answered, 20.9% not answered, 3.5% deflected.** About 1 in 4 sub-questions goes unanswered.
- v1 → v2: 42 items moved from full to partial and almost none moved the other way. v1's "pick the generous label" rule was hiding unanswered parts.
- The regex baseline against v2 still does badly: precision 5.6%, recall 58.3%.

**Human check, first 10 items (Dhruv, labelled under codebook v1):** only 2 of 10 agree with v2 (κ 0.00).
- 5 times the human said **full** where v2 said partial: the main question was answered, but one sub-part
  wasn't (e.g. `LS17-S6-UNSTARRED-1427`: gave station counts but not the number of uncovered stations or a timeline).
- 2 times the human said **dodge** where v2 said partial, i.e. the answer *felt* evasive even though some
  parts got real answers (`LS17-S7-UNSTARRED-3908`, `LS16-S6-UNSTARRED-2486`).
- So a person judging the overall impression and a strict part-by-part reading measure different things.

**Decision: measure both (codebook v3).** The part-level answer rate is the headline, and a separate `main` flag records
"did the MP get the central thing?" (`labels/reference/v3/merged.jsonl`, `python -m dodge.reference main`).
- Consistency on `main`: Fleiss' κ **0.73** (lower than the 0.93 for parts, as expected for an overall judgment).
- Re-weighted: **main question answered in 86.0% of answers, against 75.6% of all sub-questions.**
- The gap is the finding: 100 of 122 partial items answered the main question and skipped follow-ups
  (steps taken, reasons, timelines, state-wise splits). Ministers answer the headline and drop the details.
- Against the human labels, the "basically answered?" match goes from 2/10 (strict labels) to **8/10** (`main`).
  The remaining two are human "dodge"/"deflect" calls where the reference says the core was answered.
- [ ] Have Dhruv label 20-30 more items with the v3 tool (main toggle + label) to firm up the human comparison.

**What the reference labels showed (249 scored items, re-weighted to the population):**
- 60.5% full, 37.5% partial, 1.9% deflect, 0.1% dodge. Complete non-answers are rare.
- At the level of individual sub-questions (964 parts): **82.2% answered, 11.9% skipped, 5.9% deflected.**
- The regex baseline is badly wrong as a non-answer detector: **precision 3.9%**. 122 of the 127 answers
  it flagged actually answered at least part of the question.
- **Pivot:** the signal is in *partial* answers, not total dodges. The headline metric should be
  **part-level answer rate** (share of sub-questions answered), and the M2 labeller must output a verdict per part.
- Caveat: rules 7 and 9 lean generous, so the partial share is probably an underestimate.

**Gaps the labellers found in codebook v1** (to fix in v2):
1. "Does not arise" with no preceding "No", or after a "No" to an "if not, reasons" part: count as not answered.
2. "Data is on the website/dashboard at URL": no rule yet (labellers split between Y and D).
3. Rule 7 is being stretched: a coarser breakdown is fine, but a *different* quantity or a *missing sub-request*
   ("details **and reasons**" with no reasons given) should count as not answered.
4. "Steps taken" answered with a list of schemes: need to say when that counts.
5. Premise rejected ("there is no such scheme", "the models are accurate"): treat as an answer, like "No".
6. "Not maintained" when *whether records are kept* is exactly what was asked: that's a direct answer.
7. One incidental fact buried in boilerplate: does it lift dodge to partial?
8. Truncated but partly judgeable answers, and a missing question text: unreadable or not?
9. Vague timing ("shortly") and generic action lines ("appropriate action is taken"): not answered.
- Data bugs: `LS16-S5-UNSTARRED-2029` has text from a different question in its answer field; some questions have OCR-jumbled part letters.

### M2: LLM labeler
- [x] Gemini labeller (`python -m dodge.llm run|score|compare`) with JSON-schema output, the codebook as
  system prompt, a rationale per part, and the item label derived in code from the part verdicts.
  Resumable, append-only outputs in `labels/llm/<prompt>/<model>.jsonl`, scores logged to `labels/llm/runs.jsonl`.
- [x] Prompt iteration on the 150 dev items only. The 100 test items stay held out (`--final` needed).
- [x] Bootstrap 95% CIs (resampled by item) and a paired bootstrap for comparing prompts.
- [x] Final setup, frozen on dev: **prompt v3 + `gemini-3.5-flash-lite@high` (thinking on)**. Scored once
  on the 100 held-out test items (below).
- [x] Label the 6,000-item distillation set (`python -m dodge.sample distill` → `labels/distill_ids.jsonl`,
  1/3 regex-flagged with weights, shuffled so any prefix is a valid sample). Run until every key is
  out of quota: `python -m dodge.llm run --prompt v3 --model gemini-3.5-flash-lite@high --split distill`.
  M3 can start once about 2,000 are done. **Done 2 Dec 2026: 6,000 / 6,000** in 4 days (vs ~2 weeks on one key). Labels: full 2,854,
  partial 2,788, dodge 176, deflect 167, unreadable 15; main question answered 5,049 / not 951.
  - Several keys (`GEMINI_API_KEY_1`, `_2`, ... in `.env`, checked with `python -m dodge.llm keys`) run in
    parallel, one worker per key. With 7 keys that's about 1,650 labels a day (some keys allow ~200/day,
    others ~420); the day 2 run gave 2,135 with all 7 keys, so one more day to finish.
  - Quota is **500 requests/day per Google Cloud project**, not per key: a second key made in the same
    project adds nothing. Some accounts get `403 free tier is not available for this project` (needs
    billing), so those keys are dropped. A per-day 429 can be a one-off, so a key is dropped only after two. One queue was capped near 7 labels/min because each request
    takes ~8s with thinking on; parallel workers got ~10+/min.

**Free-tier limits found (Nov 2026):** quotas are per model per day. `gemini-3.5-flash`: **20 requests/day**,
useless at this scale. `gemini-3.5-flash-lite`: about **500 requests/day**. `gemma-4-31b-it` requests hung.
So 15K labels would take a month on one model. Options: a smaller distillation set (3-5K, 6-10 days),
or spreading over more free models. The Batch API is **not** free in practice: job creation returns
`FAILED_PRECONDITION` without a billing account. Quotas reset at midnight Pacific (1:30 pm IST).

**Results on dev (Flash-Lite, 149 scored items, κ against the Claude reference labels):**

| Prompt | Label κ | Main κ | Parts κ | Parts agreement | What changed |
|---|---|---|---|---|---|
| v1 | 0.50 | 0.61 | 0.59 | 85.9% | codebook only |
| v2 | 0.55 | 0.59 | 0.62 | 85.7% | per part: list the asks, what was given, what it depends on; checklist of common errors |
| v3 | **0.64** | **0.69** | **0.63** | 86.6% | fixed v2's overcorrection: premise rejection, breakdowns aren't extra asks, State-subject = D |

- v3 vs v1: label κ +0.14, 95% CI [+0.01, +0.27]. The other changes are within noise. With only 19 main-"no"
  items in dev, main κ has a wide CI ([0.50, 0.84] for v3), so small prompt gains can't be seen on 150 items.
- v1 was too generous (47 parts N→Y), v2 too strict (44 Y→N). v3 is balanced (30 vs 34), so its
  **population estimates match the reference closely: 77.0% of parts answered vs 78.1%, dodge 2.9% vs 2.7%.**
  Per-item κ is moderate, but the aggregate numbers the analysis needs are nearly unbiased.
- **v3 + thinking** (`gemini-3.5-flash-lite@high`, about 2,000 thinking tokens per item), all 149 dev items:
  label κ 0.67, main κ 0.58, **parts κ 0.71** (89.4% agreement). Parts gain over v3 without thinking:
  +0.09, paired CI [+0.02, +0.15]. The main κ drop (-0.11) is within noise ([-0.30, +0.06]).
  Parts are the headline metric, so this is the final setup.

**Held-out test (100 items, scored once):**

| | Label κ | Main κ | Parts κ | Parts agreement |
|---|---|---|---|---|
| v3 + thinking, test | **0.75** [0.62, 0.86] | 0.58 [0.31, 0.80] | **0.68** [0.58, 0.76] | 86.0% |

- Test parts κ (0.68) is close to dev (0.71), so prompt iteration didn't overfit the dev items.
- Population estimates on test: **73.1% of parts answered (LLM) vs 71.8% (reference)**; deflected 6.0% vs 6.5%.
- The `main` flag is the weakest output for both the LLM and the reference labellers (Fleiss' κ 0.73).
  Report it with its uncertainty, and lead with the part-level rate.
- For reference, the Claude reference labels agree with *themselves* at Fleiss' κ 0.93 (labels)
  and 0.73 (main) on the calibration items, so the main-question flag is noisy for every labeller.

### M3: Distill to a small model
- [x] Setup: `dodge.distill` (data, splits, scoring; no torch) and `dodge.student` (training, prediction;
  GPU), run from `notebooks/m3_kaggle.ipynb` on a free Kaggle T4. Texts for the 6,000 distill + 250 gold
  items are in `data/distill/texts.jsonl.gz` (7 MB) so the notebook only has to clone the repo.
  - Model: **ModernBERT-base at 2,048 tokens**. Question + answer is ~650 tokens at the median and ~1,700
    at p90, so DeBERTa's 512 limit would cut most answers; DeBERTa-v3-small at 512 is kept as a baseline.
  - Two heads on one encoder: item label (4 classes, inverse-sqrt class weights, since deflect + dodge
    are ~5%) and `main`. Best epoch picked on a 10% validation slice of the Gemini labels (hash of id),
    never on gold. Gold dev/test have only ~6 evasive items each, so trust label κ / main κ over per-class F1.
- [x] Fine-tune on the Gemini labels. **Run 1** (1 Dec, Kaggle T4, 29 min): ModernBERT-base, 2,048 tokens,
  4 epochs at lr 3e-5, 3,785 train / 414 val. Dev vs Claude reference: **label κ 0.29** [0.15, 0.43] and
  **main κ 0.32** [0.07, 0.54], against Gemini's 0.67 / 0.58 on the same 149 items. Undertrained: val κ
  rose every epoch (0.18, 0.20, 0.32, 0.40) and loss was still falling. It never predicted deflect/dodge,
  and 49 of 55 errors were full vs partial. Next: 8 epochs at lr 5e-5 on all 6,000 labels.
  **Run 2** `mbert-2048-v2` (2 Dec, Kaggle T4, 85 min): same model, 8 epochs at lr 5e-5, 5,392 train / 593
  val. Dev: **label κ 0.33** [0.18, 0.47], **main κ 0.28** [0.04, 0.51]. That is within noise of run 1, so
  more data and epochs did not help much. It overfits: train loss fell to 0.01, while val κ (student vs
  Gemini) peaked at 0.46 in epoch 5 and then flattened. Errors are still almost all full vs partial
  (47 of 52), and it got 1 of 6 evasive items right.
  **Run 3** `mbert-large` (3 Dec, Kaggle T4, 141 min): ModernBERT-large (395M) with gradient checkpointing,
  5 epochs at lr 2e-5. Learned far too slowly: val κ 0.00, 0.06, 0.21, 0.20, 0.26 (base reached 0.46), and
  train loss was still 1.14. Dev: **label κ 0.21** [0.06, 0.35], **main κ 0.19** [-0.03, 0.42]. It
  answered "yes" on main for 144 of 150 items. Likely cause: at lr 2e-5 the two randomly initialised heads
  barely move. Next: same model with a separate head learning rate (1e-3) and lr 3e-5.
  **Run 4** `mbert-large-v2` (3 Dec, Kaggle T4, 133 min): ModernBERT-large, lr 3e-5 with 1e-3 for the
  heads, 5 epochs. The head learning rate fixed it: val κ 0.37 after epoch 1 (run 3: 0.00), then 0.47,
  0.47, 0.52, 0.52. Dev: **label κ 0.42** [0.27, 0.55], **main κ 0.43** [0.16, 0.65], the best student
  so far (run 2: 0.33 / 0.28; Gemini: 0.67 / 0.58). It caught both deflects in dev but none of the 4
  dodges, and 41 of 46 errors are still full vs partial.
- [x] Compare with Gemini on gold dev (`python -m dodge.distill score --run <name>`), then once on test
  (`--final`). **Frozen 3 Dec: run 4 `mbert-large-v2`.** Val κ had levelled off (0.519, 0.520) and dev
  can't resolve differences of a few hundredths, so no more runs. Held-out test (99 items, scored once):
  **label κ 0.41** [0.23, 0.58], **main κ 0.50** [0.22, 0.73], against Gemini's 0.75 / 0.58. That's in line
  with dev (0.42 / 0.43). It caught 2 of 4 deflects and 0 of 2 dodges; 27 of 31 errors are full vs partial.
  So per-answer labels are rough. Use the probabilities and aggregate (ministry, year), not single verdicts.
- [x] Score all answers: the 138,828 in the sample population (answered, 10 to 2,000 words), with
  `notebooks/m3_score_kaggle.ipynb`. One shard per GPU on Kaggle's T4 x2, reusing the trained weights from
  the training notebook's output. **Done 5 Dec**: all 138,828 in about 70 min, merged into
  `labels/student/mbert-large-v2/corpus.jsonl.gz` (1.2 MB). The dev/test items in it match the earlier
  predictions exactly (250 of 250 same label).
  - **The student under-detects evasion.** On the 593 held-out val items, Gemini calls 5.6% evasive
    (weighted to the population) and the student 1.9%. It is precise (14 of 16 of its evasive calls agree
    with Gemini) but catches only 14 of 35. Main = no: 15.6% for Gemini vs 9.8% for the student. Over the
    whole corpus it calls 2.1% evasive and 10.1% main = no, so raw rates are biased low, roughly 2.5x for
    evasion. M4 has to correct for this (a threshold tuned on val, or a val-based correction of the rates)
    and not report raw argmax rates. Comparisons between groups are less affected than levels.

### M4: Analysis
- [x] Correct the student's bias first (`python -m dodge.calibrate fit`, then `apply`). Platt scaling of
  P(evasive) and P(main no) against Gemini on the 593 held-out val items, population-weighted. Out-of-fold
  on val: evasive 5.5% vs Gemini 5.6% (raw 2.1%), main no 15.5% vs 15.6% (raw 10.7%). Gold dev check against
  the Claude reference: 3.7% vs 3.1% evasive, 13.5% vs 12.2% main no. **All 138,828 answers: 5.4% evasive
  [3.8%, 7.2%], 15.4% main question not answered [12.8%, 18.1%]** (bootstrap over val, refitting each time).
  Output: `labels/student/mbert-large-v2/scores.parquet` with calibrated probabilities, flags (threshold
  set so the flagged share equals the calibrated rate) and the adjusted label. Per-answer flags are rough
  (about 50% precision and recall against Gemini on val), so report rates, and show probabilities on the site.
  - First look by `ministry_std` (43 with 1,000+ answers, no group CIs yet): Law and Justice 11.4% evasive,
    Home Affairs 9.1%, Personnel 8.1%, Science and Technology 8.0%, Information and Broadcasting 7.9%; lowest
    New and Renewable Energy 2.8%, Food Processing 3.0%, Fisheries 3.1%. Unstarred 5.6% vs starred 3.5%.
  - **The model overturns the M0 phrase ranking.** Youth Affairs and Sports has the most stock phrases
    (40.5% of answers) but ranks 19th of 43 on evasion (5.4%); Jal Shakti (30.8% -> 4.3%) and AYUSH
    (31.8% -> 4.3%) are near the bottom. Their "State subject" lines are usually followed by an answer.
    The reverse also happens: Information and Broadcasting (7.1% phrases) is 5th (7.9%), Labour (8.2%) 8th.
- [x] Group rates with uncertainty (`python -m dodge.rates` -> `results/rates_*.csv`): 500 calibration
  refits on resampled val items plus answer-level noise. Differences from the overall rate and ranks are
  computed within each draw, where the shared calibration error cancels. Groups under 300 answers are
  shown but not ranked.
  - Ministries: Law and Justice is clearly 1st on evasion (11.4% [9.4, 13.8], rank 1 in every draw);
    Home Affairs 2nd (9.1%, rank 2-4). 9 ministries are significantly above the overall rate and 15 below
    (lowest: New and Renewable Energy 2.8%, Food Processing 3.0%, Atomic Energy 3.0%). The middle ~30
    can't be told apart. Main question not answered: Law and Justice, Labour, Personnel, Home Affairs and
    I&B top (21-23%).
  - Check against independent labels: ministry rates vs Gemini's own labels on the distill sample (~100
    per ministry, so noisy): Pearson r 0.59 for evasion, 0.71 for main no (Spearman 0.82).
- [x] Ruling vs opposition askers (`python -m dodge.politics` -> `results/rates_asker.csv`, `politics.csv`).
  Questions asked only by opposition MPs (56,030) vs only by NDA MPs (65,135): main question not answered
  16.5% vs 14.5%, evasive 5.9% vs 5.2%. With year, lengths, type and ministry controlled, the gap shrinks to
  **+0.9 points for main no [0.25, 1.54]** and +0.25 for evasion [-0.09, 0.56] (not significant). Unchanged
  without the parties that left the NDA mid-term. Gemini's own labels agree in direction (+3.0 raw, +1.9
  controlled [-0.3, 3.7], n=5,221). So opposition questions are somewhat more likely to go unanswered,
  partly because they go to different ministries; the remaining gap is small (~6% relative).
- [x] Trends over time. **Main question not answered rises steadily: 13.8% in 2015 to 18.4% in 2025 and
  21.4% in 2026 (Jan-Apr);** 16th Lok Sabha 14.1%, 17th 15.0%, 18th 18.7%. Gemini's own labels show the same
  (+0.78 points/year [0.46, 1.07]; 22-23% in 2025-26), so it is not model drift. Evasion (deflect + dodge)
  is flat, 4.8-5.7% a year, with 2026 at 6.5%. At the same time median answer length doubled (227 words
  in 2015 to 476 in 2026): answers got longer and less often answered the core question.
  - **Length is not the explanation** (`python -m dodge.trend`). Short answers skip the main question most
    (19% in the shortest fifth vs 11% in the longest in 2015), and the rise happens inside every length
    fifth (shortest: 18.8% to 30.4%). A linear probability model with log answer and question length,
    type and ministry makes the slope larger, not smaller: student +0.70 points/year [0.52, 0.84] (CI by
    session bootstrap), Gemini's own labels +1.10 [0.78, 1.41]. Longer questions do predict more "main no"
    (+5.8 points per log unit), and questions grew from 97 to 135 words, but that is controlled for.
- Evasiveness rate by ministry, question type, topic and session over time.
- Ruling vs opposition MPs, with controls (logistic regression on ministry, type and topic).
- Report uncertainty and limitations honestly.

### M5: Web explorer
- [x] Data for the site (`python -m dodge.export` -> `web/public/data/`): summary, ministry and MP JSON
  (0.4 MB) and `answers.parquet` (2.9 MB: every scored answer with probabilities and PDF link, no text;
  with question and answer text it would be 116 MB, too big for git and the host). Ministry-year and MP
  intervals use the same calibration draws as `dodge.rates`. MPs (30+ questions) are also shown against an
  expected rate, the mean for the ministries and years they asked about, since rates rose over time.
- [x] Site in `web/` (Next.js 16 static export, Tailwind, hand-built SVG charts; `pnpm build` -> `web/out/`):
  home (headline rates, yearly trend, ministry rankings, stock phrases vs model, ruling vs opposition),
  ministry table and 57 scorecard pages (rates, ranks, trend against all ministries, top-scoring answers),
  MP lookup, answer explorer and a methodology page. Light and dark themes; checked at 390 px and 1280 px.
- [x] Answer explorer: DuckDB-WASM loaded from jsDelivr at runtime (not bundled), querying the Parquet file in
  the browser with bound parameters. Search by subject, MP or id; filter by ministry, year, type and asker
  alliance; sort by either probability or date; shows the estimated rate for the current selection.
- [x] Every answer links to its PDF on sansad.in. Search is over subjects and MP names, not full text.
- [x] Deploy on Vercel (root directory `web`): https://dodge-index.vercel.app
- [ ] Full-text search, if wanted: the text could live on Hugging Face with the labels (M6).

### M6: Ship
- README with results, the labels published on Hugging Face (CC-BY), and a write-up post.

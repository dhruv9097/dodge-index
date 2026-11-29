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
- [ ] Normalise ministry names across renames (e.g. WATER RESOURCES... became JAL SHAKTI; stray double spaces).
- [ ] Join MP party data.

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
- [ ] Human spot-check of about 30 reference labels in the labelling tool, so the README can honestly say "validated by a human".
- [ ] Codebook v2 from the labellers' notes (see below), then re-label the items it affects.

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
- Gemini with JSON-schema output, a prompt containing the codebook, and a rationale with every label.
- Score it against the gold set: κ, per-class F1 and a confusion matrix. Log every prompt version and its score.
- Once it reaches agreement close to the human ceiling, label a stratified sample of about 15K pairs.

### M3: Distill to a small model
- Fine-tune a small encoder (e.g. DeBERTa-v3-small) on the LLM labels using a free GPU.
- Compare it with the LLM on the gold set, and compare cost and time per 10K answers.
- Score all 150K answers.

### M4: Analysis
- Evasiveness rate by ministry, question type, topic and session over time.
- Ruling vs opposition MPs, with controls (logistic regression on ministry, type and topic).
- Report uncertainty and limitations honestly.

### M5: Web explorer
- Ministry scorecards, MP view and full-text search.
- Every score links to the original answer PDF on sansad.in.
- A methodology page covering the codebook, agreement numbers and known failure cases.

### M6: Ship
- README with results, the labels published on Hugging Face (CC-BY), and a write-up post.

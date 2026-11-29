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
- Write a codebook adapted from Rasiah's (2010) evasion levels for Q&A:
  `full_reply`, `partial_reply`, `deflection` (redirect to States / another body / "being collected"),
  `non_reply`. Each label gets a definition and three real examples.
- Build a small local labeling page and label about 500 stratified pairs by hand.
- Re-label 100 of them a week later to measure self-agreement (Cohen's κ). That figure caps how
  well any model can do.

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

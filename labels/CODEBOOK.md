# Labelling codebook, v3

Each item is one Lok Sabha question and the government's answer. You judge it **part by part**,
and the item label follows from the part verdicts.

The scheme is adapted from Rasiah (2010), *A framework for the systematic analysis of evasion in
parliamentary discourse*, simplified so that labelling stays fast and consistent.

## Step 1: verdict for every part

List the parts the MP asked: (a), (b), (c) and so on. For each one, ask:

> **Would the MP reasonably feel they got the specific thing this part asked for?**

"Specific thing" means the number, list, yes/no, reason, date, steps or details the part asks for.

| Verdict | Meaning |
|---|---|
| `Y` | Answered: the specific thing is given (rules below). |
| `N` | Not answered: skipped, generic, vague, or only boilerplate. |
| `D` | Deflected: not answered, and the answer **gives a reason related to this part** for not answering. |

## Step 2: item label (mechanical)

| Label | Rule |
|---|---|
| **full** | Every part is `Y`. |
| **partial** | At least one `Y` and at least one `N` or `D`. |
| **deflect** | No `Y`, and at least one `D`. |
| **dodge** | No `Y` and no `D`: every part is `N`. |
| **unreadable** | You can't tell what a part asked, or what was answered for it (rule 12). |

**The headline metric is the part-level answer rate** (share of `Y`), so the part verdicts matter
more than the item label.

## Step 3: was the main question answered? (`main`)

This is a separate overall judgment from the parts. Record `main` as `yes` or `no` (leave it empty for unreadable).

> Picture the MP reading this answer. **Did they get the central thing the question was about?**

- **The central thing** is what the question is mainly after. The subject line and the first substantive
  part usually show it. It is often the part the others depend on ("how many X", "whether the Government
  will do Y"). Follow-ups such as steps taken, reasons, timelines or state-wise splits are usually not central.
- `yes` when the core is answered, **even if follow-up parts are skipped**. That item is partial on the
  parts and `main: yes`.
- `no` when the core is skipped, deflected or buried in boilerplate, **even if minor parts get answers**.
- A rejected premise with substance ("there is no such scheme") is `yes`. A deflected core
  ("State subject", "being collected") is `no`.
- If the question has two equally central asks, `yes` needs both.

The part-level rate and `main` are meant to disagree sometimes. "Answered the headline but skipped the
follow-ups" is a pattern worth measuring in itself.

## Rules

**Yes/No and conditional parts**
1. **Yes/No counts.** "(a) No." is `Y` for "(a) whether the Government has...".
2. **"Does not arise" is `Y` only when** the part is conditional ("if so, the details") **and** the answer
   to its condition was negative. In every other case it is `N`, including:
   - an "if not, the reasons" part after a "No" (the reasons were asked for and not given), and
   - parts that don't depend on an earlier "No", or that the answer's own text shows do arise.
3. **Rejecting the premise counts as an answer.** "There is no such scheme" or "the forecasts were accurate"
   is `Y` for that part, and dependent parts become moot (`Y`). Add the note `premise-rejected`.

**What counts as "the specific thing"**
4. **Judge the content, not the wrapper.** "(a) to (e): A statement is laid on the Table" followed by the
   statement: judge the statement. For lumped parts ("(a) to (d): ..."), check each part separately.
5. **A part asking for several things** ("the details **and** the reasons", "action taken **and** timeline")
   is `Y` only if each distinct request is met. If one is missing, the part is `N`. Add the note `missing-subrequest`.
6. **Coarser is fine, different is not.** A national total when state-wise figures were asked for is `Y`
   (note `less-detail`). A **different quantity** is `N`, for example total arrests when the part asked for
   women and children detained, or FIRs in one year when pending cases were asked for.
7. **Steps / measures / action taken.** A list of specific central actions or schemes **relevant to the
   part's topic** is `Y`. A generic block that would fit any question in the ministry is `N`.
   National steps when state-specific steps were asked for is `Y` with the note `less-detail`.
8. **Numbers asked, scheme description given:** `N`.
9. **Vague or generic lines are `N`:** "likely to be finalised shortly" or "in due course" for "by when";
   "appropriate action is taken as per law" for "details of action taken".
10. **Incidental facts don't rescue a part.** A fact counts only if it is offered as the answer to that part.
    A date or figure that happens to appear inside boilerplate doesn't make the part `Y`.

**References and reasons**
11. **Annexures and links.** "Details at Annexure" with the annexure missing from the text: `Y`, note
    `annex-missing`. A **specific** URL, portal or dashboard named for the requested data: `Y`, note `url-ref`.
    A vague "available in the public domain" with no specific source: `N`.
12. **Unreadable** means garbled, truncated or missing text that stops you judging at least one part,
    or a missing or garbled question. An answer that is cut off after every part has already been addressed
    is still judgeable. Add the note `truncated`.
13. **Deflection reasons (`D`)**, when they relate to the part: State subject, not maintained centrally,
    information being collected, no such information available with the Ministry, under consideration or
    examination, sub judice, national security.
    - **Exception:** when the part asks *whether* records or data are kept, "not maintained" **is** the
      answer, so it's `Y`.
    - A reason that is about something else (e.g. a State-subject line about NGOs when the part asked about
      a central fund) doesn't count: the part is `N`.
    - "Health is a State subject" followed by the data actually asked for: the part is `Y`.

**When torn**
14. Go back to the test in Step 1: would the MP feel they got it? If you're still torn, record your best
    verdict and add the note `torn:<part>:<other verdict>`, e.g. `torn:c:N`. There is no automatic
    "pick the generous one" rule any more; v1's version of that rule inflated `full`.

## Worked examples (real items)

**full**: `LS17-S8-UNSTARRED-3759`, External Affairs, passport delays at Malappuram.
(a) "There has been no delay" `Y`. (b) "Not applicable", conditional on (a) being negative, `Y`.
(c) gives Tatkal numbers with a comparison table, `Y`.

**full**: `LS16-S16-UNSTARRED-961`, Culture, posts for artists.
(a) 184 posts, broken down by body, `Y`. (b)-(c) "There is no specific plan at present." That is a direct
answer to "whether there is any plan" `Y`, which makes (c) moot `Y`.

**partial**: `LS16-S11-UNSTARRED-5622`, Defence, soldiers killed and war memorials.
(a) "Information is being collected..." `D`. (b)-(c) Cabinet approval date and location `Y`.
(d)-(e) "There are no such provisions at present" `Y`.

**partial**: `LS16-S7-UNSTARRED-2494`, Health, diabetes spending and insulin.
(a) spending "not maintained centrally" `D`. (b) insulin price control `Y`. (c) programmes `Y`.

**partial** (rule 2): `LS17-S8-UNSTARRED-5594`. "Does not arise" is used for (f)-(g), which don't depend
on an earlier "No", and the answer itself admits pending compensation demands, so those parts are `N`.

**deflect**: `LS16-S8-UNSTARRED-2174`, Health, private hospitals refusing patients.
(a)-(b) "Health is a State subject... not maintained centrally" `D`. (c)-(d) "within the domain of
State/UT", then a generic description of the Act, `D`.

**deflect**: `LS16-S6-UNSTARRED-2916`, Skill Development, programmes for widows.
(a)-(b) "data on widows... not maintained centrally", then general facts about women in ITIs, `D`.
(c) no budget given `N`.

**dodge**: `LS17-S3-UNSTARRED-910`, New and Renewable Energy, the Green Window Programme.
The answer describes IREDA's lending in general. It never says whether the programme exists and gives
no reason. Every part is `N`.

**Not maintained = answer** (rule 13 exception): `LS16-S17-UNSTARRED-486`. The part asks *whether* the
Ministry keeps records of internet shutdowns. "Not maintained by DoT" is `Y`.

**unreadable**: `LS16-S10-UNSTARRED-1563`, Civil Aviation. The answer text is scrambled PDF extraction.

## Notes vocabulary

`annex-missing`, `url-ref`, `less-detail`, `missing-subrequest`, `premise-rejected`, `truncated`,
`ocr-noise`, `hindi`, `data-bug`, `torn:<part>:<verdict>`, plus free text.

## Changelog

- **v3 (2026-11-29):** added Step 3, the overall `main` judgment, kept alongside the part verdicts. It was
  prompted by the first human labels, which judged the overall impression and disagreed with the strict
  part-by-part reading on 8 of 10 items. Part rules are unchanged from v2.
- **v2 (2026-11-29):** verdicts are now part by part, and the label follows from them mechanically.
  Removed the "pick the generous label" tie-break, which inflated `full`. New or clarified rules:
  "does not arise" (2), premise rejection (3), multi-request parts (5), different vs coarser quantity (6),
  steps taken (7), vague lines (9), incidental facts (10), URLs (11), unreadable threshold (12),
  related reasons and the "whether records are kept" exception (13). Added a dodge example.
  All changes come from notes by the five v1 labelling runs.
- v1 (2026-11-29): first version, written from about 15 real items.

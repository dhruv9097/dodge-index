# Labelling codebook, v1

Each item is one Lok Sabha question and the government's answer. You pick **one label for the
whole answer**, judged against what the question actually asked.

The scheme is adapted from Rasiah (2010), *A framework for the systematic analysis of evasion in
parliamentary discourse*, simplified to five labels so that labelling stays fast and consistent.

## The one question to ask yourself

> For each part the MP asked, (a), (b), (c) and so on: **did the answer give the specific thing asked for?**

"Specific thing" means the number, list, yes/no, reason, date or details the part asks for.
A description of a related scheme is not the specific thing.

## Labels

| Key | Label | Use when |
|---|---|---|
| `1` | **full** | Every part gets the specific thing asked for. |
| `2` | **partial** | At least one part gets the specific thing, and at least one part doesn't. |
| `3` | **deflect** | **No** part gets the specific thing, and the answer **gives a reason** (State subject, not maintained centrally, being collected, under consideration, sub judice, security). |
| `4` | **dodge** | **No** part gets the specific thing, and **no reason** is given. The answer talks around the question: generic scheme descriptions, boilerplate, restating policy. |
| `5` | **unreadable** | The text is garbled, cut off or missing, so you can't judge. Excluded from scoring. |

`deflect` and `dodge` are both non-answers. The difference is whether the government says
*why* it isn't answering. A deflection can be perfectly legitimate (water really is a State subject).
We record it separately so the analysis can treat it separately.

## Decision rules

1. **Yes/No counts.** "(a) No." fully answers "(a) whether the Government has...". Then
   "(b) Does not arise" for "if so, the details" is also answered.
2. **Judge the content, not the wrapper.** "(a) to (e): A statement is laid on the Table of the House"
   followed by the statement: judge the statement.
3. **Lumped parts.** For "(a) to (d): ...", check each part's question against the lumped text.
4. **A State-subject line followed by real data** for the part is answered. A State-subject line
   followed only by what the Centre does in general is not answered for that part.
5. **Annexures.** If the answer says the data is "at Annexure" and the annexure text is missing, give
   the benefit of the doubt: answered. Add the note `annex-missing`.
6. **Asked for numbers, got a scheme description:** not answered for that part.
7. **Partly specific:** asked for state-wise figures and got a national total only. Count the part as
   answered, but the item can be at most `partial` if another part is missed. Add the note `less-detail`.
8. **"Information is being collected and will be laid on the Table"** for one part while the
   others are answered: `partial`. For every part: `deflect`.
9. When torn between two labels, pick the **more generous** one and write a short note. Notes on hard
   cases are what improve the codebook in v2.

## Worked examples (real items)

**full**: `LS17-S8-UNSTARRED-3759`, External Affairs, passport delays at Malappuram.
(a) "There has been no delay." (b) "Not applicable." (c) gives the Tatkal numbers and a comparison
table. Every part is answered.

**full**: `LS16-S16-UNSTARRED-961`, Culture, posts for artists.
(a) 184 posts, broken down by body. (b)-(c) "There is no specific plan at present." That is a direct
answer to "whether there is any plan".

**partial**: `LS16-S11-UNSTARRED-5622`, Defence, soldiers killed and war memorials.
(a) "Information is being collected..." (b)-(c) gives the Cabinet approval date and location. (d)-(e) "There
are no such provisions at present." One part is deflected and the rest are answered.

**partial**: `LS16-S7-UNSTARRED-2494`, Health, diabetes spending and insulin.
Spending on diabetes is "not maintained centrally" (part (a) not answered), but insulin price control
(b) and government programmes (c) are answered specifically.

**deflect**: `LS16-S8-UNSTARRED-2174`, Health, private hospitals refusing patients.
(a)-(b) "Health is a State subject... complaints are forwarded... not maintained centrally."
(c)-(d) "within the domain of State/UT", then a general description of the Clinical Establishments Act.
No complaint numbers and no guideline details. Reasons are given.

**deflect**: `LS16-S6-UNSTARRED-2916`, Skill Development, programmes for widows.
"Data on widows... is not maintained centrally", followed by general facts about women's seats in ITIs.
No programme for widows is named and no budget is given. A reason is given.

**dodge**: no clean example yet. Add the first one you find here, with its id.

**unreadable**: `LS16-S10-UNSTARRED-1563`, Civil Aviation. The answer text is scrambled PDF extraction.

## Notes vocabulary

Keep notes short. Reuse these tags where they fit: `annex-missing`, `less-detail`, `legit-state-subject`,
`ocr-noise`, `hindi`, `torn:<other label>`, plus free text.

## Changelog

- v1 (2026-11-29): first version, written from about 15 real items.

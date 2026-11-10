# Source Coherence Evaluator: foundation (v0.1)

Compares quotes in a news item with the primary source they come from and reports, in neutral language, how closely each one matches. Design: *Source Coherence Evaluator: Design* (claude.ai artifact). This folder is phase 1, quotes checked against a transcript the user supplies.

No third-party packages: Python 3.8+ standard library only.

```
python make_cases.py            # build the synthetic test set (data/cases.jsonl)
python evaluate.py              # score the pipeline against it; writes results/eval_<time>.json
python tests/test_coherence.py  # unit tests
python demo.py                  # what a reader sees for a sample article, with the reader checklist
python demo.py --how            # the same, with how each quote was matched (a word count)
python check_page.py page.html [source.json] [--how] [--text]   # a saved web page: claims, quotes, checklist
```

## What is here

| Piece | File | Role |
|---|---|---|
| Data model | `coherence/model.py` | Unit, Source (person, place, time, event), Alignment, Difference. Every layer reads and writes these |
| Neutrality check | `coherence/neutrality.py` | Rejects verdict and motive words in anything shown to a reader. `evaluate.py` fails on any hit |
| Baseline pipeline | `coherence/pipeline.py` | The four layers: extract quotes and attribution, align to the source, classify differences, write observations and reader questions |
| Test set | `make_cases.py`, `data/` | A fictional county budget transcript, and news items quoting it with one known edit each |
| Meaning comparison | `coherence/meaning.py` | Optional NLI model for quotes the rules could not settle; its confidence figures appear only under "How this was matched" |
| Saved pages | `coherence/page.py`, `check_page.py` | Reads a saved page (HTML): article text with links, byline, dates, address, structured data, correction notices |
| Reader checklist | `coherence/checklist.py`, `docs/reader_checklist.json` | Marks 20 published standards for public information (met, partly met, not met, can't check, doesn't apply) with the passages behind each; no scores |
| Evaluation | `evaluate.py` | Status accuracy, material-change recall, false-flag rate, share deferred, neutrality violations |

## Primary-source rule

A passage is primary when it can be traced to **a named person or an identifiable official body** (for example an agency's own published statement, with no named author), ideally with place, time and event. `Source.attribution_completeness()` reports how many of the four are known (0-4). A source is primary **only for what that person or body said**, not for the events it describes: an agency's account of an attack is the primary record of the agency's statement and remains a claim about the attack. Anything not traceable this way is secondary or hearsay. (Official bodies added Nov 8, 2026.)

## Quote kinds: attribution, not length

Adopted Nov 8, 2026. Quote marks inside a reporter's own sentence are either **mixed quotation** (the words are credited to someone) or **scare quotes** (a word marked as someone else's, or disputed, without saying whose) (Davidson, 1979; Cappelen & Lepore). So the test is whether the sentence says whose words they are, by name, pronoun, role, or a verb such as "accused" or "claims by":

- **Yes:** a **fragment**, credited to that person, however short ("he liked 'parts' of the latter" is Hamilton's).
- **No:** a **term**, with no speaker, never traced to a source ("any scrutiny is suddenly labeled 'Islamophobia'").

The extractor's fallback (one or two quoted words with no speaker found are a term) matches the rule; where it misses a speaker introduced by a non-speech verb, that is an attribution gap, not a different rule.

## Credit levels

Adopted Nov 8, 2026, so the reader can decide how much weight a credit carries. Every credited quote shows one of three levels:

- **quoted**: the article presents the words as the person's own ("Murphy said '...'", a pronoun or continuation resolved by position, a role linked by the article).
- **attributed**: the article credits the words in its own wording, without a speech verb ("Murphy's claim is that ...", "false claims by Trump that ...", "accused his opponent of a ..."). The reader is told it is not presented as a direct quotation.
- **inferred**: the article names no speaker for the words in their sentence, and the credit comes from position: a subheading from its own section, or (narrowly) a quote whose own sentence has no agent and only labels ("is suddenly labeled", "By labeling any scrutiny") taking the one person named in the preceding sentence of the same paragraph, if that person is already credited in the article. The sentence the inference rests on is shown. If the preceding sentence names more than one person, or only a generic group, there is no credit.

## Inference rule

The tool may infer **position**: who is speaking from the structure of a transcript or article (a question followed by an answer, a quote paragraph continuing the previous speaker, a pronoun pointing back to the last named speaker). Every such inference is labeled as inferred, so the reader can see it. **Roles** count as position (approved Nov 8, 2026): "the Republican" or "Democrat responds" is linked to a name only when the article itself puts the role and the name together ("Republican Mike Rogers"), using the nearest such link before the quote and only if no other name is linked to that role in between (a role mentioned before any link is resolved only if the article links it to exactly one name). The linking words are shown with the credit. Outside knowledge is never used: if the article never states the link, the role stays as written. The tool never infers **meaning, interpretation or intent**: what a speaker meant, why they said it, or what a passage implies beyond its words.

## Reader-benefit rule

Matching is a gradient, not a yes/no. Every result has a **match strength**: the share of the quote's words found in the passage, in order. It decides the outcome below. Readers see the outcome and both passages; the count itself is shown only on request ("How this was matched: 10 of 11 words found in the source, in order"), never as a percentage and never called accuracy, since a quote that reverses the meaning can still score high (decided Nov 10, 2026).

| Match strength | Outcome | Counted as traced |
|---|---|---|
| 85% or more | Matched to the passage; differences compared and reported | Yes |
| 60-85%, with at least half the meaningful words shared | "No matching passage; closest related passage shown" | No |
| Below that | "No source found" | No |

Close calls go to the option that gives the reader more to check. The related-passage outcome shows the nearest passage without claiming the quote came from it, which answers the main objections in the literature (implied provenance, the implied truth effect, automation bias). The cut-offs are starting values: synonym-heavy rewording (77%) and contrary restatements (up to 80%) overlap, so no single line separates them, and the reader can open the count behind each outcome.

## Baseline results (95 synthetic cases)

| Measure | Result |
|---|---|
| Material-change recall (dropped condition, negation, scope; truncated contrast; changed figure; wrong speaker) | 41 of 41 |
| False flags on benign edits (exact, trimmed filler, contraction) | 0 of 33 |
| Quotes whose wording is not in the source but resembles a passage: related passage shown, not counted as traced | 2 of 2 |
| Quotes not in the source identified as such | 5 of 5 |
| Neutrality violations | 0 |
| Synonym swaps (meaning kept), never seen by the rules | 4 "partly matches", 2 "related passage": none flagged as differing |
| Reversed words (meaning flipped), never seen by the rules | 7 "partly matches", 1 "related passage": none passed as matching |

**Read the first rows with care.** The rules and the test edits were written together, so near-perfect scores show the harness works, not that the checker generalizes. The last two rows are the honest test: the baseline never makes the wrong call on edits it was not built for, but it cannot tell a kept meaning from a reversed one. That is the job of the next step, a meaning-comparison (entailment) model measured on this same harness.

## Meaning comparison (optional layer)

For quotes the rules leave at "partly matches", a natural-language inference model (default `cross-encoder/nli-deberta-v3-small`, runs on CPU) estimates whether the quote follows from the source passage or contradicts it. At 85% confidence or more it settles the call ("closely matches" or "differs"); below that the quote stays with the reader. Readers see its reading in words; its confidence figures appear only under "How this was matched", labeled as the model's confidence in its own reading, not accuracy (Nov 10, 2026). It never changes a call the rules already made, and never turns a related passage into a source.

```
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-nli.txt
python evaluate.py --nli
```

The first run downloads the model (a few hundred MB). Compare its synonym and reversed-word rows with the rules-only run: synonyms should move to "closely matches", reversed words to "differs", and no other row should change.

**Result (Nov 6, 2026, `cross-encoder/nli-deberta-v3-small`, CPU, 85% thresholds):**

| Edits the rules were not written for | Rules only | Rules + meaning comparison |
|---|---|---|
| Synonym swaps, meaning kept (6) | 4 partly matches, 2 related | 4 closely matches, 2 related |
| Reversed words, meaning flipped (8) | 7 partly matches, 1 related | 7 differs, 1 related |

Every other row was unchanged (41 of 41 material changes caught, 0 of 33 false flags). Synthetic, single-sentence edits only: real reporting (paraphrase, reported speech, partial quotes) will leave more cases with the reader.

## Real articles: extraction test

`evaluate_extraction.py` scores Layer 1 (finding quotes and crediting speakers) against hand-checked labels for real articles kept in `data/real/` (never committed: `<name>.txt` with the headline on line 1 and one paragraph per line, plus `<name>.gold.json`).

| Article | Extractor | Found exactly | Spurious | Right speaker |
|---|---|---|---|---|
| BBC, Jul 22 2026, "Documentary shows man's descent into Covid conspiracies" (18 quotes) | original | 8 of 18 | 9 | 2 of 9 |
| same | rebuilt (`coherence/extract.py`) | 18 of 18 | 0 | 17 of 18 |

The original extractor broke on newspaper conventions: quotes running across paragraphs, "he said" attribution, quotes with no attribution that continue the previous speaker, fragment quotes inside the reporter's sentence, quoted subheadings, and picture captions pasted in with the text. The rebuilt extractor handles each; the one remaining "miss" is a quoted subheading the article never attributes, which the extractor deliberately leaves uncredited.

**This article is now the development article**, so these numbers are not an honest test. The next labeled article is.

| Article | Found exactly | Spurious | Right speaker | Notes |
|---|---|---|---|---|
| Al Jazeera, Nov 6 2026, Russia's land gains / unsold diesel (2 quotes), first honest test | 2 of 2 | 0 | 0 of 2 | Page clutter (56% of pasted lines) caused no false quotes; attribution missed an organization speaker ("Ukraine's military intelligence service (GUR) said") and "Blumenthal had written" |
| Connecticut Centinal (opinion), Oct 22 2026 (10 quotes), honest test | 10 of 10 | 0 | 2 of 10 | Mostly short fragments and one-word labels; speakers named with non-speech verbs ("Murphy's claim is that", "calling the posts") |
| MLive, Oct 21 2026 (3 visible quotes; paywall) | 2 of 3 | 0 | 1 of 2 | Missed a headline quote in single marks; a second quote in the same paragraph left without a speaker |
| CNN, Oct 21 2026 (33 quotes), honest test | 32 of 33 | 1 | 12 of 32 | **6 quotes credited to the wrong person**: "he said" went to the last speaker with a "said" verb, while CNN introduced the other candidate with "accused" or "countered" |

**Attribution rebuilt (Nov 7, 2026)** from these three articles, so they are now development articles too. Rules, all inferring position only (see the inference rule):

- "he said" goes to the last known speaker who is the subject of a clause before the quote (sentence opening, followed by a speech verb, or opening a clause after a comma; possessives do not count). With no such subject the speaker is left undetermined: a wrong name is worse than none.
- A second quote in the same paragraph with no attribution of its own continues the previous quote's speaker.
- Quotes in single marks (headline style) and quote-captions ("'It's quite beneath you': El-Sayed response ...") are found. A role ("Democrat responds") is kept as written, never mapped to a person.
- One or two words in quote marks with no speaker named are a **term**, and are not traced to any source.
- A fragment is compared only for the words it quotes: source words outside the quote marks are reported neutrally, and a dropped negation or condition is flagged only if the reporter's own words next to the quote do not carry it.

| Article | Found exactly | Spurious | Right speaker | Wrong person credited |
|---|---|---|---|---|
| CNN | 33 of 33 | 1 | 28 of 33 | 0 (was 6) |
| Connecticut Centinal | 10 of 10 | 1 | 4 of 10 | 0 |
| MLive | 3 of 3 | 0 | 2 of 3 (the third is "the democrat", as written) | 0 |
| BBC | 18 of 18 | 0 | 17 of 18 | 0 |

Remaining misses are all "speaker not determined", mostly speakers introduced with non-speech verbs ("accused", "admitting", "Trump's argument that"). Spurious: a subheading holding two quoted phrases, a clutter line ("'NO AD' subscription"), a related-link headline.

**After the full label review (Nov 8, 2026).** All 68 labels were reviewed by Anthony Fantasia, which made these the first independent scores. Fixes made from the review, all position inference: subheadings with several quotes are split and credited from their own section (the quote below with the same words, or the section's only speaker); attribution stated without a speech verb is read ("claims by Trump that", "Murphy's claim is that", "El-Sayed ... accused his opponent of a"); organizations ("Ukraine's military intelligence service (GUR) said") and "had written" are recognized; a quote is never continued to the previous speaker when an unread attribution follows it; generic groups ("Critics called ...") are not treated as names.

| Article (reviewed labels) | Found | Right speaker | Wrong person |
|---|---|---|---|
| CNN | 35 of 35 | 34 of 35 | 0 |
| BBC | 18 of 18 | 18 of 18 | 0 |
| MLive | 3 of 3 | 3 of 3 | 0 |
| Al Jazeera | 2 of 2 | 2 of 2 | 0 |
| Connecticut Centinal | 10 of 10 | 6 of 10 (with credit levels) | 0 |

The Connecticut misses are left blank: credits the reviewer drew from a paragraph's subject (two "Islamophobia" labels), a document as speaker (the 2012 letter), and "the family 'has long been MB'" after "His half-sister later posted that". All five articles are now development data; the held-out test set starts with the next article.

**First end-to-end test on a real source:** Rogers speaking to reporters after the Oct 21 debate (MLive video; person, place, time and event all known, 4 of 4). The Connecticut column's two Rogers fragments, "the way you pray" and "the way you think", both closely match, with the source's "This is not about" reported as outside the quote marks and carried by the reporter's "not". By hand: the column's two unquoted paraphrases of the same clip are close, and it does not include the question Rogers was answering (whether any Islamophobia had taken place in this race).

**Finding from sampling: primary sources are scarce and hard to reach.** For this one event, a search returns dozens of secondary accounts (one wire story on 11 and 14 station sites, one story under two outlets' names, opinion in both directions, commentary video), while the debate recording (2 million views) has its transcript hidden, and caption download was refused (HTTP 429). Phase 2 will need audio transcription for video sources, not captions.

**First full check against a primary recording: Rogers in the Oct 21 debate (WXYZ broadcast, 16:58).** MLive's and CNN's quotes of his two sentences both closely match the recording (100%), with person, place, time and event all known (4 of 4). The only words left out are a "Huh?" between the two sentences. Every difference seen along the way came from the by-ear transcript, which took five listens to settle ("we need to know" was missed twice; "tell you what" was typed three ways).

**Finding: the source has a reliability level too.** Checking the debate by ear, the reader typed "a risk to our national economy" for what the audio says is "national security", a natural, unintended substitution, caught only on re-listening. People retain the gist of speech far better than its exact words (Sachs, 1967), so the same slip is open to reporters, which is one more reason the tool reports differences and never infers why they exist. Design consequences: every source records how it was transcribed (official transcript, captions, by ear) and how many independent listens agree; by-ear transcripts need a second listen or a second listener before they are used; and when two outlets print identical wording that differs from the recording, the tool notes they may share one transcript rather than counting them as independent.

**Held-out test set** (`data/real/test/`, never used to adjust the code; labels written before the extractor is run).

| Held-out article | Labeled quotes | Extracted | Spurious | Wrong-person credits |
|---|---|---|---|---|
| BBC, "How America voted in maps and charts" (Nov 2026) | 0 | 0 | 0 | 0 |
| The Texan, "Texas Rejected Use of Dominion Voting System Software Due to Efficiency Issues" (Nov 19 2020) | 4 | 4 | 0 | 0 |
| CBS News, "Dominion Voting Systems acquired by St. Louis-based Liberty Vote" (Oct 9 2025) | 5 | 5 | 0 | 0 |
| PBS News, "5 expert takeaways on 2026 midterm election security" (Oct 29 2026) | 20 | 20 | 1 | 1 ("Those"; fixed Nov 9, re-measure not clean: 0) |

The first held-out article has no quotation marks at all: every claim is in the reporters' own words. Six claims are credited to a source without quotes (CBS News "projected"; a linked but unnamed poll "suggests"), and the seat results are stated without a source. Correctly, the tool extracted nothing. Two gaps it shows, to be fixed against development articles only: the reader output should say plainly that the article contains no direct quotes to check, rather than returning nothing; and claims credited to a source without quote marks (paraphrase attribution) are outside the tool's current scope.

## Claim sorting and the claim ledger

Quotes are only part of what a reader meets: much reporting is claims in the reporter's own words, some credited to a source and some not. `coherence/claims.py` sorts every sentence by one question, **can the reader check where this came from?**

| Group | Meaning | Examples |
|---|---|---|
| identified | the sentence credits a findable source: a named person or an identifiable body | "according to the Institute for the Study of War", "CBS News projected", "Novak said" |
| unidentified | something is credited, but not findably | "a huge poll of voters suggests", "the data suggests", "officials said", "reportedly" |
| none | a claim with no source in the sentence: the reporter's own voice | "the estimated 50%", "at least 50 people were killed" |

Not claims: narration (no signal and no source), quoted (the quote layer checks it), question, note (what the outlet could not verify), clutter (newsletter, follow and comment prompts, run-together menu text).

**What makes a sentence a claim:** a figure (not a date or year), a comparison, an expectation, a cause, or a hedge, or a credited source. Plain narration is not itemized. Idioms are excluded ("grew up", "fell ill"), and so are numbers inside names ("Covid-19").

**Rules carried over from quotes.** Position may be inferred, never meaning. "It suggests" and "the data suggests" take the source of the sentence before (credit level inferred). "He said" takes the most recent clause-subject name in this or the previous paragraph, but only someone the article credits elsewhere (as a source or a quoted speaker); otherwise it stays unidentified, with the basis "no one it can be linked to". "Reportedly" and "allegedly" credit an unnamed report (unidentified). "Estimated" with no estimator named is no source (none), matching reviewed test label C07. **Continuation (reviewed Nov 8).** A sentence with no source that opens with a continuation marker ("By comparison", "Similarly", "Also", "In addition") directly after a credited sentence is not credited, but carries a note: "no source in this sentence; it may continue what the sentence before credits to X". News convention often lets one credit cover the sentences after it, but the article does not say where that coverage stops (Al Jazeera's "By comparison" sentence is followed by the author's own arithmetic, "That means..."), so the link is offered to the reader, not made for them. Page clutter between two sentences (menus, recommended-story lines) does not separate them. **Forward note (reviewed Nov 8).** The same offer in the other direction: a sentence with no source, directly followed by one that credits a source and is tied back to it by a word near its start ("however", "by comparison", "also", "meanwhile"), gets "no source in this sentence; the next sentence, tied to it by \"however\", credits X". The tie word is what separates a likely link (Al Jazeera's April-May sentence, followed by "In September and October, however, ... ISW assessments show") from a mere neighbour (the casualty sentence before the General Staff figure, which the reviewer read as not linked). Neither note is a credit. A claim with no source is not thereby doubtful; the sorting describes the article, never the claim's truth.

**The claim ledger** (`claim_ledger.py`) keeps the unidentified and no-source claims for later, outside the article, in `data/real/ledger/claims.json` (never committed). For each claim it records the exact words, where and when it was first seen, what would identify the source ("the name of the source credited (a huge poll of voters)", "who made the estimate"), every later sighting in other articles (similar wording at 0.6 or above), figures that differ between sightings, identical wording across outlets (possibly one origin), a source once found and whether its wording matched, and the reader's own dated notes. An entry is never marked true or false. Commands: `sort`, `add`, `list`, `show`, `source`, `note`, `trace`.

**"No source" and "not traced" are kept apart.** "None" describes the article (this sentence names no source) and never changes. "Not traced" describes a search: where someone looked beyond the article, when, and that the source was not there. A later look can still find it. The literature sets no standard number of steps after which a source counts as absent: provenance models (W3C PROV) record an unfinished chain as incomplete, not empty; verification practice (lateral reading, Wineburg and McGrew; Caulfield's SIFT, "trace claims to the original context") reports tracing as effort spent; and rumour research (Allport and Postman; Shibutani) shows real origins are often lost in transmission.

**Intent (reviewed Nov 8).** A stated purpose ("designed to", "aimed at", "intended to", "sought to", "in hopes of", "to help") is its own signal. The tool never infers intent, so when an article states one with no source, the reader is told: "states a purpose ("designed to"), with no source for it". When the purpose is credited to someone, no note is added. First case: Al Jazeera D24, "The strikes were designed to deprive Russia of energy and export revenue and scupper a deal...", Ukraine's aims stated in the author's voice with no Ukrainian source. Reported speech without quote marks ("Novak said three refineries were hit") is checkable only by this claim layer, not by the quote layer.

**Links: the author's citation (rule set Nov 9 2026; replaces the Nov 8 rule that a link is never a credit).** A link in the author's sentence is taken as the author's intended citation for that sentence, and for the sentences after it in the same paragraph that have no source of their own. The run stops at a sentence that credits someone else, at a quotation, or at the next subheading. (**Widened Nov 9 from the paragraph to the section**, on the reviewer's reading of NPR N16-N19, where a related-story box separates the CIRCLE link from the sentences it covers. It changed exactly four labels across all articles: NPR N17, N18, N19 and Al Jazeera D25, which had been reviewed as the author's own statement before the link rule existed. **Flagged as a point to revisit** if later articles show the section is too wide.) Related-link lines, sponsor lines and other page furniture do not end a section. Such sentences are **identified** (the linked article is findable), with the credit level **linked** or **linked (inferred)**, so the reader can tell a link from a named source: "the author cites https://... by link". The basis is that online, hyperlinks work as citations (studied by De Maeyer and by Coddington, among others). What the linked article itself rests on is a separate one-step finding, shown beside it: NPR's "the American Dream is out of reach" links to an article whose source is a reader call-out NPR says is not representative, and Al Jazeera's "Brokered by US First Lady Melania Trump" links to an article that credits the White House and notes diverging accounts. Labels changed by the rule are recorded as such, with the previous label kept (NPR N03, N04, N05, N12, N23; Al Jazeera D16, D18, D24); none is a correction. The three Al Jazeera links, confirmed on the page by the reviewer, were written back into that article's text, which had been pasted as plain text. **"He said" after "according to NAME" (Nov 9).** A person credited with "according to NAME" counts as the subject of that sentence for a following "he said" (reviewed NPR Q02). NPR quotes now 6 of 7 right speaker, none wrong; the remaining blank is "no new wars" (credited by "vowing"). Other articles unchanged.

**Respondents' figures (Nov 9).** A sentence that credits a share of respondents ("half of Democrats said", "eight in 10 said") directly after a sentence crediting a named source's account of a survey continues that account (credit level inferred). First case: NPR N22, after "Della Volpe, who runs the Harvard Youth Poll, notes that in the latest survey..."; the reviewer read it as the author's statement of what Della Volpe noted. After an unnamed source ("exit polling") nothing is linked, so NPR N15 stays unidentified.

**Broken links (Nov 9).** A link that no longer opens still counts as the author's intended citation: the label stays identified (linked) and carries a note, "link broken when opened by the reviewer, Nov 9 2026". Findings drawn from a copy the reader cannot open are marked unconfirmed. First case: The Texan's link to Michigan's Antrim County fact check (2020), dead six years later (link rot). An archived copy (for example in the Internet Archive) can be saved to the sources folder.

**Link dates (Nov 9).** Many outlets put the date in the web address (/2026/10/16/). The tool shows it beside each link, and says when it is earlier than the article: "linked article dated 2026-10-16, before this article (2026-11-08)". It decides nothing; it lets the reader see whether a link could be the source of a fresh result or can only be background. Research on news hyperlinks distinguishes links to a claim's source from links to background; the first case was NPR N12, whose link (Oct 16) predates the election results the paragraphs around it describe, read by the reviewer as background reinforcing the account. When pasting, keep links: paste short passages directly (highlight, right-click, Copy), or save the page as HTML.

**Working limit: one step** (set Nov 8 2026). The tool looks no more than one step beyond the article. The reasoning is the reviewer's hypothesis, recorded as such: the average reader does not follow more than one link to find more information. It is consistent with evidence that most shared news links are never clicked (Gabielkov et al., 2016). Steps beyond the limit can still be recorded, as the reader's own search. First case: Al Jazeera D14 (the Nov 3 drone and missile counts), not traced in the related Al Jazeera article on the Komyshuvakha strike.

**Results.** Development (Al Jazeera, every sentence labeled by hand before the code was written, then reviewed in full by Anthony Fantasia on Nov 8 with no group changed): 31 of 31 claims logged, in the right group, with the right source. A perfect score on the article it was built against shows fit, not accuracy, so the other four development articles were checked by eye; that found and fixed pronoun speakers, coordinated verbs ("tested positive ... and told"), an inverted-credit misread, "claims by Trump", idioms and abbreviations.

**Held-out links restored (Nov 9).** The held-out article's links had been removed at intake; they were written back from the reviewer's original paste, and two labels changed under the linked-citation rule (C02 and C06 became identified, linked). Re-scored separately: right group 8 of 9, unchanged; the one miss is still the C06 scoring artifact (the label holds part of a sentence), and the tool sorts that sentence as identified, linked. The original held-out score stands as the official one.

**Second development outlet (NPR, "How Gen Z voters helped fuel a blue wave for Democrats", Nov 8 2026; every sentence labeled before any run).** First run: claims 12 of 23 in the right group, against 31 of 31 on the article the sorter was built from; that gap is the measure of how far it had been fitted to one article. The quote layer found all 7 quotes but made **two wrong-person credits**: it credited two of Della Volpe's quotes to "Independents" (from "...less than a quarter of Independents said the same"). Fixed on this development article: group words and sentence-initial quantities ("Independents", "More than eight in 10") are not names; "according to NAME" makes NAME a known speaker; present-tense and gerund reporting ("argue", "notes", "indicates", "with some arguing"); "reflected in exit polling"; a belief credited to a group ("many of them feel"); more cause and comparison words ("motivating factor", "narrowed"); and a chart title glued onto the end of a paragraph no longer hides the paragraph. After: claims 23 of 23 in the right group (22 of 23 right source; 23 of 23 after the reviewed respondents rule), quotes 4 of 7 right speaker with **no wrong-person credits**; the three blanks are "he said" after "according to John Della Volpe" (the clause subject there is "the midterm results") and "no new wars" (credited by "vowing"). Al Jazeera stays 31 of 31; all other articles unchanged.

Held-out (BBC midterm results, labels reviewed before the code existed), scored once:

| Logged as a claim | Right group | Right source | Unlabeled sentences logged |
|---|---|---|---|
| 8 of 9 | 8 of 9 | 7 of 9 | 14 |

The two misses, left as scored: C06 is a scoring artifact (the label holds only the end of a sentence, so the match fell below threshold; the tool sorted the full sentence correctly as unidentified, credited to the poll). C05 is a real gap: "It suggests" follows "The poll also asked...", which names the poll without a reporting verb, so there was no credited sentence for "It" to take; the group is right but the source shows as "It". **Test 2: The Texan (Nov 19 2020), scored once on Nov 9 2026, labels written before the run.** Quotes: 4 of 4 found, 0 spurious, right kind 3 of 4, right speaker 1 of 4 (the term), **no wrong-person credits**; the three blanks share one pattern the development articles rarely had: the speaker and the quote are separated by an appositive or relative clause ("Ken Paxton, whose office was involved in the decision..., said on a radio show this week, "...""; "Ryan Vassar, general counsel with the Office of the Attorney General (OAG), wrote, "...""), or the speaker is a document ("The report of review... by Deputy Secretary of State Jose Esparza states, "...""). Claims: 16 of 20 logged, 13 of 20 right group and source. Misses: passive credits ("come under fire, most notably by President Donald Trump"; "was accused" with no agent), "filed an affidavit alleging", "alleged" read as "allegedly", a cause marked only by "after", a comparison without a listed word ("vary greatly"), and one **false credit**: "...amounted to the vast majority of spilled ink in the evaluation reports" was credited to a source ("the vast majority...") where the sentence names none. Gaps noted; to be fixed on development articles only.

**Test 2 after review (Nov 9).** The reviewer checked every label and found the page carried eight body links that the pasted attachment had lost; they were restored to the text, and labels set under the rules (two claims added, T03b and T05b; T02 and T10 became the author's statements; Q01 became a fragment credited to Esparza's report). Against the reviewed labels: claims 13 of 22 right group on the text as first pasted, 16 of 22 with the links restored (15 of 22 right source); quotes 0 of 4 right speaker (the three clause-separated speakers plus Q01), none wrong. The official first-run score stands. Found at review: **a linked sentence with no signal word is still treated as narration** (T03, T03b, T05b, T19), although under the rules a credit, including a link, makes a sentence a claim. To be fixed on development articles.

**Test 3 after review (Nov 9).** Quotes: 5 of 5 right speaker (the reviewer reads "exclusively in America" as Leiendecker's; recorded as an annotation, since the article credits a company spokesperson). Claims against the reviewed labels: 8 of 15 right group and source (first run 9 of 14). The review moved four sentences to the author's own statements, and three of those were sentences the tool had credited: "Liberty Vote announced the purchase", "Dominion's lawsuit highlighted 20 such statements" (a verb that reports what someone did is the author's statement; only a verb that passes on someone's claim, "said that", "alleged that", "according to", is a credit), and "fending off claims from President Trump and his allies, who alleged that..." (the author's statement, with the allegation noted as theirs). A company describing itself ("describes itself as the largest provider") was read as an uncited claim. Two links were followed one step: the Fox settlement video ("more than $787 million") and the CBS/AP Newsmax article ("$787.5 million"; "$67 million" from court documents and an SEC filing), against the article's "nearly $800 million".

**Held-out set after review (three articles):** 32 of 46 claims right group (70%); quotes 6 of 9 right speaker across the two articles with quotes, none wrong. Development articles: 54 of 54.

**Fixes from the three held-out tests (Nov 9), built on synthetic cases written as tests.** Quote layer: a speaker separated from the quote by a clause ("Ken Paxton, whose office was involved..., said on a radio show this week, "...""); a document with a named author as the speaker ("The report of review... by Deputy Secretary of State Jose Esparza states, "..."", credit level attributed), including version numbers ("5.5-A") and titles with "of" before the name. Claim layer: a verb that reports what someone did is the author's statement ("announced the purchase"), while "announced that" passes on a claim; a self-description ("which describes itself as") is an uncited claim by its subject; a credit inside a relative clause ("allies, who alleged that...") leaves the sentence the author's, with the allegation noted; nouns that look like verbs are no longer credits ("those claims led", "claims from rivals", "in the evaluation reports."); "alleged" as a verb is a credit, as an adjective ("the alleged abuse") an unnamed source; "accused" is a reporting verb; and a linked sentence counts as a claim even without a signal word.

Results: development unchanged (Al Jazeera 31 of 31, NPR 23 of 23; quotes unchanged on all six development articles), no wrong-person credits anywhere. Held-out, re-measured after fixes derived from those same articles, so **not clean** and reported only beside the official scores: claims BBC 8 of 9, CBS 11 of 15 (official reviewed 8 of 15), The Texan 20 of 22 (16 of 22); quotes The Texan 3 of 4 (0 of 4), CBS 5 of 5. Known disagreement left in place: a general definition after a linked sentence ("Canvassing is essentially an audit...") is now linked (inferred), where the reviewer labeled it narration; the rule cannot tell a definition from a claim about the event. Remaining misses include "Liberty Vote announced the purchase..." (a claim by the reviewer's reading, narration under the signal rule) and "The company alleged" (the company not yet linked to Dominion by position).

**Test 4: PBS News (Oct 29 2026), the first held-out article after the Nov 9 fixes; scored once, labels written before the run.** Quotes: 20 of 20 found, 15 of 20 right speaker, 1 spurious ("purges", from a subheading), and **one wrong credit**: "unprecedented environment now" credited to "Those", the sentence-initial word of the sentence before ("Those actions include..."), read as a name. Claims: 23 of 29 logged, **11 of 29 right group** (10 of 29 right source), including **one wrong-person credit**: "He said no at the time" (Trump) credited to Landers, the last named speaker, although the article refers to Landers as "she". Other misses: ", she said." after a sentence not resolved; "who has continued to falsely claim that" (an adverb inside the relative clause); "alleged" as an adjective without a determiner ("tamp down alleged noncitizen voting") read as a verb; "50 states, more than double" read as the verb "states"; "A senior DOJ official" read as identified because of the acronym; "heard from lawyers and voting experts", "One suggestion from a former career lawyer... is that" and "As laid out in the country's founding document" not read as credits; "The outlets found" not linked to the outlets named before it; and claims without a listed signal word ("vanishingly rare", "What is different this year", "Many ... jurisdictions"). This is the clean measure of the Nov 9 fixes on unseen text: they did not carry over to this article's style (an interview write-up with two speakers referred to mostly by pronoun).

**Test 4 with links restored (Nov 9).** The reviewer saved the full page as HTML, which keeps links (a long paste arrives as an attachment and loses them). Its 15 body links were written back into the text and the draft labels updated under the link rule (five sentences became linked; three narration lines that carry links became claims). Re-scored separately from the official run: claims 21 of 32 right group (17 of 32 right source); quotes 20 of 20 found, 15 of 20 right speaker. The saved page also gives the byline (Liz Landers, Dan Cooney, Joshua Barajas, Steff Staples, Kelsey Paul): Landers is both an author and one of the two quoted sources. One link reached the article through a Google Docs redirect. A gap found and fixed on a synthetic case: link markup inside quote marks ("[rampant](url)") was read as part of the quoted words; the quote layer now removes it, as the claim layer already did.

**Pronoun safety (Nov 9), after the two wrong-person credits in test 4.** Two rules, built on synthetic cases: (1) words that open sentences but never name a person ("Those", "These", "Both", "Each", "Such", "Here", "There", "Nowhere", "We", "What" and similar) are never read as a speaker; (2) a "he" or "she" can be linked only to a person the article itself does not call by the other pronoun. The article's own usage is read from position alone: a sentence naming exactly one known source followed by a sentence opening "She ..." or "He ..." ("...Landers said." then "She also asked Trump..."). Nothing is inferred from a name. When the nearest named source is called by the other pronoun, the speaker is left blank, never moved to someone else. Applied in both the quote layer and the claim layer. Development articles unchanged on every measure. PBS re-measured, **not clean**: quotes 16 of 20 right speaker ("unprecedented environment now" now credited to Huseman), and **no wrong-person credits**; the four misses are blanks. Claims 20 of 32 right group: "He said no at the time" is no longer credited to Landers but is now left unidentified rather than credited to Trump (Trump is the object of the sentence before, not a source), so the group count drops by one while the wrong credit is gone. A blank in place of a wrong name is the intended trade.

**Related-story lists (Nov 10).** A related-stories box pasted in with the page ("list 3 of 4Claims of a Ukrainian 'torture chamber' went viral...") is another article's headline, so the quote layer now skips lines that open "list N of M", as the claim layer already did. Built on a synthetic case; Al Jazeera spurious 1 to 0, every other development and held-out score unchanged.

**Mixed credit (reviewed Nov 10).** When one credit joins an identifiable source and an unnamed one ("according to the latest figures from independent observers and Kyiv's military"), the identifiable source takes the primary credit (identified, Kyiv's military) and the unnamed part is recorded beside it: "also credits 'the latest figures from independent observers', not named or identifiable from the article". A role tied to a named person ("Zelenskyy and his prime minister") is not treated as unnamed. Built on synthetic cases; no development or held-out score changed (Al Jazeera D01 was already identified).

**MLive full article (Nov 10).** The saved page holds the whole article, where the paste was cut by the paywall; reading it by eye found two attribution errors, fixed on synthetic cases. (1) **A wrong-person credit**: "And The Muslim Brotherhood, he said, is 'not accepted in the Muslim community'" was credited to the Muslim Brotherhood, the subject before a parenthetical "he said"; such a name is now the subject of the reported words, never a candidate for "he", which takes the speaker from the sentences before (Rogers). (2) "voters who might have supported Democrats ... who he said were supporting him" gave a garbled source ("have supported Democrats in a different election who he"); a pronoun in an embedded "who he said" is now the speaker, resolved by position (Rogers, inferred). A5 now writes an unresolved pronoun as 'Credited to "he", which the article does not link to anyone'. Development scores unchanged; held-out PBS claims on the pasted text 9 to 10 of 32 (not derived from the held-out set).

**Source chain for test 2.** The article's sources were saved and checked: the Secretary of State's January 2020 review (Q02 matches word for word; the "three times" count is not in it but matches the three denials on the SOS index page), and all six October 2019 examiner reports (Q04, Vassar, matches word for word). All six reports recommend against certification; three of them (Mechler, Pinney, Hurley) name failure of the fraud-or-manipulation standard as a ground, which T06 ("security issues were, at most, a secondary concern") does not reflect for those three; the two Attorney General examiners did not cite that standard. Of the article's eight links, the Michigan fact check and the Gwinnett County page were dead six years on.

**Test 3: CBS News (Oct 9 2025), scored once on Nov 9 2026, labels written before the run.** Quotes: 5 of 5 found, 5 of 5 right speaker, 0 spurious, no wrong-person credits. Claims: 14 of 14 logged, 9 of 14 right group and source; all three links were read as the author's citations, including the run from the Giuliani link to the next sentence. Misses: "describes itself as" not read as a credit; "according to a company spokesperson" read as an unnamed source where the company is named; "Dominion's lawsuit highlighted" not read as a credit; "The company alleged" read as "allegedly" (the same miss as test 2); and a second **false credit**: in "The fallout from those claims led to...", the noun "claims" was read as a verb and "The fallout from those" became a source. Both false credits so far come from a word that can be a noun or a verb. Gaps noted; to be fixed on development articles only.

**Fix after test 1 (Nov 8).** A pronoun ("It") now takes only the sentence directly before it: the source that sentence credits, or its subject when the subject is a source ("The poll also asked..."). If the sentence before names no source, "It" stays unlinked. A credit passed along never ends at a bare pronoun. The fix was built on synthetic development cases (development score unchanged, 31 of 31), but the gap was found on the held-out article, so its re-measure there is reported separately and is no longer a clean held-out number: right source 8 of 9 (C05 now credits "The poll", the subject of the sentence before; the poll's first naming is two paragraphs back, beyond the one-paragraph reach). The 14 unlabeled sentences are the seat results, swings and turnout, claims under the rule that the test labels did not itemize. They are not scored. From the next held-out article on, every sentence is labeled before the run, as on the development article.

## Reader checklist (Nov 10, 2026)

`coherence/checklist.py`, spec in `docs/reader_checklist.json` (project doc: *Reader checklist*). Shows which basic, published standards for public information a document meets, item by item, and leaves the conclusion to the reader. Qualitative only: each of 20 items gets one mark (met, partly met, not met, can't check, doesn't apply) and the passages it rests on. **No score, count, percentage or tally** is computed across items, and "not met" never means false. Three things are always listed as the reader's to weigh: the accuracy of claims in the author's own voice, the believability and reputation of the outlet, and usefulness for the reader's purpose.

Sources of the standards: SPJ Code of Ethics (2014), IPSO Editors' Code Clause 1, Wang & Strong (1996), the FAIR principles (Wilkinson et al., 2016), the OMB Information Quality Guidelines (2002) as a reference model, and the Trust Project indicators. Factual and contextual differences are kept apart, following the accuracy-research split between objective and subjective error (Charnley, 1936; Berry, 1967): wording, negation and figures are factual (B1, B2); dropped conditions, scope limits and truncated contrasts are contextual (C1); who said it is attribution (A4).

Marked now from what the engine observes: A1 sources identified (claims and quotes), A3 original sources used, A4 words credited to the speaker, A5 access to source material (links), B1 quoted words match, B2 figures match, C1 context kept, D1 dated; and from a saved page, D2, E1, E2 and E4 (see Saved pages). The other eight show as "can't check: the tool does not check this yet", so the reader always sees the full list.

Two rules found while building it: (1) standards are cited by name and section in neutral words; code wording that names a verdict or motive ("never deliberately distort", "misleading", "inaccurate") is not shown beside a mark, because next to "partly met" it would suggest intent (the neutrality check caught this); (2) a quote with no speaker the tool could find counts as a gap under A1 and says so ("the tool found no speaker named for these words"), so a tool miss is never presented as the article's.

## Saved pages (Nov 10, 2026)

`coherence/page.py` reads a page saved as HTML, standard library only. Pasted text loses the body links, byline, dates and the page's own structured description, and picks up page furniture; a saved page keeps all of it. The body is found without site-specific rules: the deepest part of the page holding 75% of its paragraph text. Inside it, paragraphs, subheadings and list items are kept in order, with links as `[words](url)` (site-relative links completed with the page's address). Images, photo credits, asides, navigation and related-story, newsletter, share and author boxes are left out. **Captions are read as marked lines** (decided Nov 10, 2026, to revisit if they cause trouble): photo captions, a video's title in the article, and the lead image's caption between the headline and the body; `check_page.py` marks them `[caption]`. The standfirst is read when it sits in the same `<header>` as the headline. Byline, dates, address and type come from the page's schema.org data, then its meta tags. Nothing is inferred.

The checklist now marks four more items from a saved page: D2 update and correction notices (CNN: "This story has been updated with additional details." is partly met, since it does not say what changed), E1 author, E2 address and date, E4 structured data. For pasted text these say "save the page as HTML".

`check_page.py` prints the article's sentences sorted by where they come from (credited to a findable source, credited to an unnamed one, the author's own voice), with the notes behind each, then the direct quotes, then the checklist. A5's evidence is grouped by the source each sentence credits ("Credited to the Institute for the Study of War (ISW), with no link to source material"), with no counts; two namings of one source share a heading when the article itself gives the abbreviation. The tool's own words beside the marks are checked for verdict and motive words on every run; the article's words are shown as written, in quote marks ("The Kremlin dismissed the FT's report as fake news" is the article's wording, not the tool's).

**Development pages** (Al Jazeera, BBC, CNN, Connecticut Centinal, MLive; built on these and on synthetic pages): with captions read as marked lines, quotes and claims equal the pasted text on every article, and Al Jazeera's caption no longer carries the photo-agency code that made it two extra claims. CNN Q33 (the video title) is found. A quote in a headline now takes a role the article links to one name ("It's 'beneath you,' Democrat responds"): a saved page does not repeat the headline in the body, where the pasted text had let the body rule credit MLive Q01. MLive's saved page holds the full article, where the paste was cut by the paywall: 33 quotes the labels do not cover, to be labeled.

**Held-out pages, first run (official):** CBS identical to the pasted text (quotes 5 of 5 right speaker; claims 11 of 15). PBS quotes 19 of 20 found ("Ask Me Anything", a promo, not read), 16 of 19 right speaker, the misses blanks; claims 18 of 32 right group against 9 of 32 on the laptop's pasted text, because the links are kept. The Texan: **nothing read**. Two gaps, fixed on a synthetic page and re-measured, so **not clean**: the article body's paywall class "subscriber-premium" was read as a "subscribe" box, and its wrapper's modifier class "has-fixed-share" as a share bar. Furniture words now match whole words only, and modifier names (has-, with-, no-, is-) are ignored; author boxes are furniture, and a standfirst is read only from a `<header>`. Re-measured: The Texan quotes 4 of 4 found, 3 of 4 right speaker (as pasted); claims 13 of 22 right group, against 20 of 22 pasted, because the saved page carries **15 body links where the reviewed paste restored 8**: T08, T09 and T13 to T18 now take a link under the linked-citation rule, and T20's first link is a post on X rather than the court filing. These are label questions for the reviewer, not code changes. Development scores unchanged by the fixes.

## Sampling real articles

Articles are gathered the way an ordinary reader meets them (feeds, searches, shared links), not picked to suit the tool. For each one, save in `data/real/`:

- `<name>.txt`: the page as copied, headline on line 1 (clutter included: it is part of the test)
- `<name>.encounter.json`: where and how it was found and the first-glance conclusion, from `docs/encounter_template.json`, filled in **before** reading the full article
- `<name>.gold.json`: quote labels, written **before** running the extractor

`python corpus_profile.py` then summarizes what the corpus is made of: page-clutter share, direct quotes by kind, attribution cues, reported speech without quote marks, sentences with figures, hedges, and whether headline hedges survive in the body.

## Next steps

1. Tune the 85% meaning-comparison thresholds on real, hand-labeled pairs (synthetic cases are all clear-cut).
2. **Headline check:** compare each headline (and the social post that carried it) with the article body and its sources, since most readers stop at the headline.
3. Hand-label real excerpt–source pairs from public-domain transcripts (US federal hearings and speeches) for a test set the rules have never seen.
4. Phase 2 of the design: find the source automatically instead of taking it from the user.
5. **Desktop application with an easy installation** (direction set Nov 8 2026). Most readers will not use a terminal, and the habits the tool is meant to build only form if people use it. Plan: keep the engine as it is (standard-library Python, tested), add a simple window around it, and package it as one installer for Windows first (the developer's laptop), then Mac. Running on the reader's own machine also reaches sites a cloud service cannot, gives exact links from the page itself, and keeps each reader's articles, ledger, notes and intake answers private on their device. Reader features, in order: paste text or a web address; see each claim sorted with its neutral notes and links; add claims to the ledger; record a first reading and revisit it over time (the time-series habit); the six intake questions. To be built after the claim-label review and a few more held-out articles, so it rests on settled rules.

**Link finding for now: a quick look.** Body links are found with a web fetch and confirmed by the reviewer before they count (first use: Al Jazeera, three body links, two matching the reviewer's own, one new on D24). A laptop script that saves the raw page and lists links exactly is deferred to the desktop application.

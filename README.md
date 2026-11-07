# Source Coherence Evaluator: foundation (v0.1)

Compares quotes in a news item with the primary source they come from and reports, in neutral language, how closely each one matches. Design: *Source Coherence Evaluator: Design* (claude.ai artifact). This folder is phase 1, quotes checked against a transcript the user supplies.

No third-party packages: Python 3.8+ standard library only.

```
python make_cases.py            # build the synthetic test set (data/cases.jsonl)
python evaluate.py              # score the pipeline against it; writes results/eval_<time>.json
python tests/test_coherence.py  # unit tests
python demo.py                  # what a reader sees for a sample article
```

## What is here

| Piece | File | Role |
|---|---|---|
| Data model | `coherence/model.py` | Unit, Source (person, place, time, event), Alignment, Difference. Every layer reads and writes these |
| Neutrality check | `coherence/neutrality.py` | Rejects verdict and motive words in anything shown to a reader. `evaluate.py` fails on any hit |
| Baseline pipeline | `coherence/pipeline.py` | The four layers: extract quotes and attribution, align to the source, classify differences, write observations and reader questions |
| Test set | `make_cases.py`, `data/` | A fictional county budget transcript, and news items quoting it with one known edit each |
| Meaning comparison | `coherence/meaning.py` | Optional NLI model for quotes the rules could not settle |
| Evaluation | `evaluate.py` | Status accuracy, material-change recall, false-flag rate, share deferred, neutrality violations |

## Primary-source rule

A passage is primary when it can be traced to a person, ideally with place, time and event. `Source.attribution_completeness()` reports how many of the four are known (0-4). Anything without a person is secondary or hearsay.

## Inference rule

The tool may infer **position**: who is speaking from the structure of a transcript or article (a question followed by an answer, a quote paragraph continuing the previous speaker, a pronoun pointing back to the last named speaker). Every such inference is labeled as inferred, so the reader can see it. The tool never infers **meaning, interpretation or intent**: what a speaker meant, why they said it, or what a passage implies beyond its words.

## Reader-benefit rule

Matching is a gradient, not a yes/no. Every result shows its **match strength**: the share of the quote's words found in the passage, in order.

| Match strength | Outcome | Counted as traced |
|---|---|---|
| 85% or more | Matched to the passage; differences compared and reported | Yes |
| 60-85%, with at least half the meaningful words shared | "No matching passage; closest related passage shown" | No |
| Below that | "No source found" | No |

Close calls go to the option that gives the reader more to check. The related-passage outcome shows the nearest passage without claiming the quote came from it, which answers the main objections in the literature (implied provenance, the implied truth effect, automation bias). The cut-offs are starting values: synonym-heavy rewording (77%) and contrary restatements (up to 80%) overlap, so no single line separates them, and the reader sees the strength itself.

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

For quotes the rules leave at "partly matches", a natural-language inference model (default `cross-encoder/nli-deberta-v3-small`, runs on CPU) estimates whether the quote follows from the source passage or contradicts it. At 85% confidence or more it settles the call ("closely matches" or "differs"); below that the quote stays with the reader. The model's percentages are shown either way. It never changes a call the rules already made, and never turns a related passage into a source.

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

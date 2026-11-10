"""Baseline quote pipeline (phase 1: quotes against a transcript the user supplies).

Layer 1  extract_units   quotes in headline and body, who each is credited to, where it sits
Layer 2  align           best-matching passage in the source, or none
Layer 3  compare         word-level differences, each classified and tested for material change
Layer 4  result          neutral status, observations, and reader-guided questions

Deliberately simple and rule-based: it is the yardstick later models must beat, and every decision it makes
can be explained in one sentence.
"""
import re
from difflib import SequenceMatcher
from .model import Unit, Alignment, Difference, Piece, Source, MATERIAL_TYPES, STATUS_TEXT, TRACED

QUOTE = re.compile(r'[“"]([^”"]{3,}?)[”"]')
NEGATION = {'not', 'never', 'no', 'none', 'nobody', 'nothing', 'neither', 'nor', 'without'}
CONDITION = {'if', 'unless', 'provided', 'until', 'except', 'assuming'}
CONTRAST = {'but', 'although', 'though', 'however', 'yet', 'while'}
SCOPE = {'most', 'some', 'many', 'few', 'several', 'for now', 'in some cases', 'overall', 'usually', 'often',
         'may', 'might', 'about', 'nearly', 'almost', 'partly', 'area', 'district'}
LEAD_IN = {'well', 'so', 'to sum up', 'good evening', 'and', 'thank you', 'let me', 'i think'}
CONTRACTIONS = [(r"\bwon't\b", 'will not'), (r"\bcan't\b", 'cannot'), (r"n't\b", ' not'), (r"'re\b", ' are'),
                (r"'s\b", ' is'), (r"'ll\b", ' will'), (r"'ve\b", ' have'), (r"'d\b", ' would'), (r"'m\b", ' am')]


# ---------- text helpers
def norm_tokens(text):
    t = text.lower().replace('’', "'")
    for a, b in CONTRACTIONS:
        t = re.sub(a, b, t)
    return re.findall(r"[a-z0-9]+(?:[.,][0-9]+)?|[,;]", t)


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]


def has_phrase(tokens, phrases):
    s = ' ' + ' '.join(tokens) + ' '
    return [p for p in phrases if f' {p} ' in s]


def resolve_speaker(name, source):
    """Match a credited name ('Chen', 'Commissioner Brooks') to a full speaker name in the source."""
    if not name:
        return None
    speakers = {seg.speaker for seg in source.segments}
    last = name.strip().split()[-1].lower()
    hits = [s for s in speakers if s.lower().split()[-1] == last or s.lower() == name.lower()]
    return hits[0] if len(hits) == 1 else None


# ---------- layer 1 (see coherence/extract.py)
from .extract import extract_units  # noqa: E402  (kept here so callers can import it from the pipeline)


# ---------- layer 2
STOP = {'the', 'a', 'an', 'and', 'or', 'of', 'to', 'in', 'on', 'at', 'for', 'by', 'with', 'is', 'are', 'was', 'were', 'be',
        'will', 'we', 'i', 'it', 'this', 'that', 'year', 'our', 'us', 'they', 'has', 'have', 'do', 'does', 'can', 'which'}


def content(tokens):
    return [t for t in tokens if t not in STOP and t not in ',;']


def align(unit: Unit, source: Source, matched=0.85, related=0.6, min_content=0.5):
    """Find the closest source sentence and say how close it is, on a gradient.

    match strength = share of the quote's words found in the passage, in order.
      >= matched (85%)          the passage is treated as the quote's source; differences are compared
      >= related (60%), with at least half the meaningful words shared
                                 no passage has this wording; the closest related passage is shown, not counted as traced
      below                      no source found
    Close calls go to the option that gives the reader more to check (reader-benefit rule).
    """
    ut = [t for t in norm_tokens(unit.text) if t not in ',;']
    uc = set(content(ut))
    best = (-1.0, None, None, 0.0)
    for si, seg in enumerate(source.segments):
        sents = sentences(seg.text)
        # one sentence, or two or three in a row: a quote can span the source's sentence breaks, and a spoken
        # source's punctuation is the transcriber's, not the speaker's
        windows = [' '.join(sents[i:i + n]) for n in (1, 2, 3) for i in range(len(sents) - n + 1)]
        for sent in windows:
            st = [t for t in norm_tokens(sent) if t not in ',;']
            sm = SequenceMatcher(None, ut, st, autojunk=False)
            cover = sum(b.size for b in sm.get_matching_blocks()) / max(len(ut), 1)
            rank = cover + sm.ratio() * .01          # ratio only breaks ties
            ccover = len(uc & set(content(st))) / max(len(uc), 1)
            if rank > best[0]:
                best = (rank, si, sent, ccover, cover)
    if best[1] is None:
        return Alignment(unit.unit_id, source.source_id, None, None, '', 0.0, 'no_source_found')
    _, si, sent, ccover, cover = best
    seg = source.segments[si]
    start = seg.text.find(sent)
    span = (start, start + len(sent))
    n = dict(matched_words=round(cover * len(ut)), quote_words=len(ut))
    if cover >= matched and ccover >= min_content:
        return Alignment(unit.unit_id, source.source_id, si, span, sent, round(cover, 3), 'closely_matches', **n)
    if cover >= related and ccover >= min_content:
        return Alignment(unit.unit_id, source.source_id, si, span, sent, round(cover, 3), 'related_passage', **n)
    return Alignment(unit.unit_id, source.source_id, None, None, '', round(cover, 3), 'no_source_found', **n)


# ---------- layer 3
def _span_words(tokens):
    return ' '.join(t for t in tokens).replace(' ,', ',')


def compare(unit: Unit, al: Alignment, source: Source):
    if al.status in ('no_source_found', 'related_passage'):
        return al
    ut, st = norm_tokens(unit.text), norm_tokens(al.source_passage)
    diffs = []
    sm = SequenceMatcher(None, ut, st, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            continue
        u_w, s_w = [t for t in ut[i1:i2] if t not in ',;'], [t for t in st[j1:j2] if t not in ',;']
        if not u_w and not s_w:
            continue
        at_end, at_start = j2 == len(st), j1 == 0
        if unit.kind == 'fragment' and not u_w and (i1 == 0 or i1 == len(ut)):
            # source words before or after a quoted fragment: the reporter chose to quote only part of the sentence.
            # A negation or condition out there is checked against the reporter's own words around the quote.
            cats = [c for c in (NEGATION, CONDITION) if set(s_w) & c]
            b_ctx, _, a_ctx = unit.context.partition(' … ')
            ctx = set(norm_tokens(b_ctx)[-6:] + norm_tokens(a_ctx)[:6])   # the reporter's words next to the quote
            carried = [w for c in cats for w in sorted(ctx & c)]
            if not cats or len(carried) >= len(cats):
                diffs.append(Difference('outside_fragment', False, ' '.join(carried), _span_words(s_w)))
                continue
        nums_u, nums_s = [t for t in u_w if t[0].isdigit()], [t for t in s_w if t[0].isdigit()]
        if nums_u and nums_s and nums_u != nums_s:
            diffs.append(Difference('number_change', True, ' '.join(nums_u), ' '.join(nums_s)))
        elif op == 'delete' or not s_w:
            diffs.append(Difference('other_wording', None, _span_words(u_w), ''))
        elif set(s_w) & NEGATION and not set(u_w) & NEGATION:
            diffs.append(Difference('dropped_negation', True, _span_words(u_w), _span_words(s_w)))
        elif set(s_w) & CONDITION and not set(u_w) & CONDITION:
            diffs.append(Difference('dropped_condition', True, _span_words(u_w), _span_words(s_w)))
        elif at_end and s_w and s_w[0] in CONTRAST:
            diffs.append(Difference('truncated_contrast', True, '', _span_words(s_w)))
        elif s_w[:2] == ['which', 'is'] or (at_start and has_phrase(s_w, LEAD_IN)):
            diffs.append(Difference('trimmed', False, _span_words(u_w), _span_words(s_w)))
        elif has_phrase(s_w, SCOPE) and not has_phrase(u_w, SCOPE):
            diffs.append(Difference('dropped_scope', True, _span_words(u_w), _span_words(s_w)))
        else:
            diffs.append(Difference('other_wording', None, _span_words(u_w), _span_words(s_w)))
    credited = resolve_speaker(unit.attributed_to, source)
    actual = source.segments[al.segment_index].speaker
    if credited and credited != actual:
        diffs.append(Difference('speaker_mismatch', True, credited, actual))
    al.differences = diffs
    if any(d.material for d in diffs):
        al.status = 'differs'
    elif any(d.material is None for d in diffs):
        al.status = 'partly_matches'
    else:
        al.status = 'closely_matches'
    return al


# ---------- layer 4
def observation(d: Difference, source: Source):
    q = lambda s: f'“{s}”'
    return {
        'dropped_condition': f'The source passage includes a condition not present in this quote: {q(d.source_words)}.',
        'dropped_negation': f'The source passage reads {q(d.source_words)} at this point; this quote does not include it.',
        'dropped_scope': f'The source passage limits the statement with {q(d.source_words)}, which is not present in this quote.',
        'truncated_contrast': f'The source passage continues: {q(d.source_words)}. This quote ends before that point.',
        'number_change': f'This quote gives {d.unit_words}; the source passage gives {d.source_words}.',
        'speaker_mismatch': f'In the source, this passage is spoken by {d.source_words}. The quote is credited to {d.unit_words}.',
        'contraction': f'Spelling differs from the source passage ({q(d.unit_words)} for {q(d.source_words)}). It does not change the statement.',
        'reworded': f'Wording differs from the source passage ({q(d.unit_words) if d.unit_words else "(no words)"} in place of '
                    f'{q(d.source_words) if d.source_words else "(no words)"}); read as saying the same thing.',
        'meaning_differs': 'Read as saying something different from the source passage.',
        'outside_fragment': (f'This quote is part of a longer source sentence; {q(d.source_words)} is outside the quote marks'
                             + (f', and the reporter’s sentence around the quote includes {q(d.unit_words)}.' if d.unit_words else '.')),
        'trimmed': f'Words in the source not included here: {q(d.source_words)}. They do not change the statement.',
        'other_wording': f'Wording differs from the source passage: {q(d.unit_words) if d.unit_words else "(no words)"} '
                         f'in place of {q(d.source_words) if d.source_words else "(no words)"}. Interpretation uncertain.',
    }[d.type]


QUESTIONS = {
    'any': ('After reading both, is the statement saying the same thing?', ['Same', 'Somewhat different', 'Different', 'Not sure']),
    'number_change': ('Is the figure needed exactly as the source gives it for what you are deciding?', ['Yes', 'Somewhat', 'No', 'Not sure']),
    'speaker_mismatch': ('Does it matter to you who said this, and when?', ['Yes', 'Somewhat', 'No', 'Not sure']),
    'related': ('Does the related passage say the same thing as this quote?', ['Same', 'Somewhat different', 'Different', 'Not sure']),
    'use': ('Would the source’s wording change how you use this information?', ['Not at all', 'A little', 'Somewhat', 'Quite a bit', 'A great deal']),
}


def reader_questions(al: Alignment, limit=2):
    if al.status in ('closely_matches', 'no_source_found', 'not_traced'):
        return []
    if al.status == 'related_passage':
        return [{'question': a, 'answers': b} for a, b in (QUESTIONS['related'], QUESTIONS['use'])][:limit]
    qs = [QUESTIONS['any']]
    types = {d.type for d in al.differences}
    for t in ('number_change', 'speaker_mismatch'):
        if t in types:
            qs.append(QUESTIONS[t])
    if len(qs) < limit:
        qs.append(QUESTIONS['use'])
    return [{'question': a, 'answers': b} for a, b in qs[:limit]]


def credit_observation(u):
    """How the article credits the words, so readers can weigh it: quoted, attributed by the author, or inferred."""
    if not u.attributed_to:
        return ''
    if u.credit_level == 'attributed':
        return (f'The article credits these words to {u.attributed_to} in its own wording, without a speech verb; '
                f'it does not present them as a direct quotation.')
    if u.credit_level == 'inferred':
        return (f'The article names no speaker for these words in their sentence; the credit to {u.attributed_to} is '
                f'inferred ({u.attribution_basis}).')
    return ''


def how_matched(al: Alignment):
    """The count behind an outcome, shown only when the reader asks how a quote was matched (decided Nov 10 2026).
    A word count, never a percentage and never called accuracy: a quote that reverses the meaning can still score high."""
    if not al.quote_words:
        return ''
    return f'{al.matched_words} of {al.quote_words} words found in the source, in order'


def analyze(piece: Piece, source: Source, meaning=None, **meaning_kw):
    """Run all four layers on one piece against one source. Returns a list of per-unit results.

    meaning: optional MeaningComparer (coherence.meaning) that refines units the rules could not settle.
    """
    out = []
    for u in extract_units(piece):
        if u.kind == 'term' and not u.attributed_to:
            al = Alignment(u.unit_id, source.source_id, None, None, '', 0.0, 'not_traced')
            out.append({'unit': u, 'alignment': al, 'label': STATUS_TEXT['not_traced'], 'match_strength': 0, 'how_matched': '',
                        'observations': ['A word or short phrase in quote marks with no speaker named in the sentence; '
                                         'it is not traced to the source.'],
                        'questions': [], 'credit': {'level': '', 'basis': '', 'note': ''},
                        'traced': False, 'attribution_completeness': 0})
            continue
        al = compare(u, align(u, source), source)
        credited = resolve_speaker(u.attributed_to, source) or u.attributed_to
        credit_note = credit_observation(u)
        out.append({
            'unit': u, 'alignment': al, 'label': STATUS_TEXT[al.status],
            'match_strength': round(al.match_score * 100),       # internal (evaluation); never shown to readers
            'how_matched': how_matched(al),                       # the reader's view, on request only
            'observations': ([f'No passage matching this quote was found in the source ({source.event}, {source.time}).']
                             if al.status == 'no_source_found' else
                             [f'The source contains no passage with this wording. The closest related passage '
                              f'is shown for comparison.']
                             if al.status == 'related_passage' else [observation(d, source) for d in al.differences]),
            'questions': reader_questions(al),
            'credit': {'level': u.credit_level, 'basis': u.attribution_basis, 'note': credit_note},
            'traced': al.status in TRACED,
            'attribution_completeness': source.attribution_completeness(credited) if al.status in TRACED else 0,
        })
    if meaning is not None:
        from .meaning import apply
        apply(out, meaning, **meaning_kw)
        for r in out:
            r['traced'] = r['alignment'].status in TRACED
    return out

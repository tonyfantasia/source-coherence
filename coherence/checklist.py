"""Reader checklist: basic, published standards for public information, and whether a document shows them.

Spec: docs/reader_checklist.json (Reader checklist, Nov 10 2026). Rules:
  - Qualitative only. Each item gets one mark (met, partly met, not met, can't check, doesn't apply) and the passages
    the mark rests on. No score, count, percentage or tally is computed across items.
  - Marks describe how the document handles its information. "Not met" never means false.
  - Items the tool does not observe yet are shown as "can't check", so the reader always sees the full list.

Factual and contextual differences are kept apart (Berry 1967): wording, negation and figures are factual (B1, B2);
dropped conditions, scope limits and truncated contrasts are contextual (C1); who said it is attribution (A4).
"""
import json
import re
from pathlib import Path

from .claims import link_date

SPEC = Path(__file__).resolve().parents[1] / 'docs' / 'reader_checklist.json'
MARK_TEXT = {'met': 'Met', 'partly_met': 'Partly met', 'not_met': 'Not met', 'cant_check': "Can't check",
             'doesnt_apply': "Doesn't apply"}
NOT_YET = 'The tool does not check this yet.'

FACTUAL = {'dropped_negation', 'number_change', 'other_wording', 'meaning_differs'}
CONTEXT = {'dropped_condition', 'dropped_scope', 'truncated_contrast'}
TRACED = ('closely_matches', 'partly_matches', 'differs')
CREDITED = ('identified', 'unidentified')
FIGURE = re.compile(r'\d')


def load_spec(path=SPEC):
    return json.loads(Path(path).read_text(encoding='utf-8'))


# ---------- evidence records (what a mark rests on)
def _quote_ev(r, kinds=None):
    al = r['alignment']
    diffs = [d for d in al.differences if kinds is None or d.type in kinds]
    return {'kind': 'quote', 'text': r['unit'].text, 'credited_to': r['unit'].attributed_to or '',
            'source_passage': al.source_passage, 'outcome': r['label'],
            'notes': [o for o, d in zip(r['observations'], al.differences) if d in diffs] if kinds else r['observations'],
            'how_matched': r.get('how_matched', '')}


def _claim_ev(row, note=''):
    return {'kind': 'sentence', 'text': row['text'], 'notes': [n for n in (note or row.get('basis', ''),) if n]}


def _mark(some, total):
    """Met when every case shows the standard, not met when none does, partly met otherwise."""
    if not total:
        return None
    return 'met' if some == total else 'not_met' if some == 0 else 'partly_met'


# ---------- one function per item the engine observes now
def _quotes(results):
    return [r for r in results if not (r['unit'].kind == 'term' and not r['unit'].attributed_to)]


def a1(claims, units, **_):
    """Claims credited to someone, and direct quotes. A quote with no speaker the tool could find counts as a gap and
    says so: the reader sees the words and can look for the speaker themselves."""
    credited = [r for r in claims if r['group'] in CREDITED]
    quotes = [u for u in units if not (u.kind == 'term' and not u.attributed_to)]
    if not credited and not quotes:
        return 'doesnt_apply', []
    gaps = [_claim_ev(r) for r in credited if r['group'] == 'unidentified']
    gaps += [{'kind': 'quote', 'text': u.text, 'notes': ['the tool found no speaker named for these words']}
             for u in quotes if not u.attributed_to]
    total = len(credited) + len(quotes)
    return _mark(total - len(gaps), total), gaps


def a3(results, source_supplied, **_):
    quotes = _quotes(results)
    if not quotes and results is not None and source_supplied:
        return 'doesnt_apply', []
    if not source_supplied:
        return 'cant_check', []
    primary = [r for r in quotes if r['alignment'].status in TRACED and r['attribution_completeness'] >= 1]
    gaps = [r for r in quotes if r not in primary]
    return _mark(len(primary), len(quotes)), [_quote_ev(r) for r in gaps]


def a4(results, source_supplied, **_):
    quotes = _quotes(results)
    if not quotes and source_supplied:
        return 'doesnt_apply', []
    traced = [r for r in quotes if r['alignment'].status in TRACED and r['unit'].attributed_to]
    if not source_supplied or not traced:
        return 'cant_check', []
    other = [r for r in traced if any(d.type == 'speaker_mismatch' for d in r['alignment'].differences)]
    return _mark(len(traced) - len(other), len(traced)), [_quote_ev(r, {'speaker_mismatch'}) for r in other]


def _source_key(who):
    """One key for the ways an article names the same source: "the Institute for the Study of War (ISW)" and
    "ISW assessments" share the abbreviation the article itself gives. Nothing outside the article is used."""
    m = re.search(r'\(([A-Z]{2,})\)', who)
    if m:
        return m.group(1)
    first = re.sub(r'^(?:the|a|an)\s+', '', who.strip(), flags=re.I).split()
    if first and re.fullmatch(r'[A-Z]{2,}', first[0]):
        return first[0]
    return re.sub(r'^(?:the|a|an)\s+', '', who.strip().lower())


def a5(claims, **_):
    """Credited claims with no link, grouped by the source each credits, so the pattern shows ("ISW, no link") with
    the sentences under it. No counts are shown."""
    credited = [r for r in claims if r['group'] in CREDITED]
    if not credited:
        return 'doesnt_apply', []
    gaps = [r for r in credited if not (r.get('links') or str(r.get('credit_level', '')).startswith('linked'))]
    groups, names = {}, {}
    for r in gaps:
        who = r.get('credited_to') or 'no source named'
        k = _source_key(who)
        names.setdefault(k, who)
        if len(who) > len(names[k]):
            names[k] = who                                # show the fullest naming the article gives
        groups.setdefault(k, []).append(r)
    groups = {names[k]: v for k, v in groups.items()}
    label = lambda who: (f'Credited to a source the article does not name {who[len("not named "):]}'
                         if who.startswith('not named') else
                         f'Credited to "{who}", which the article does not link to anyone'
                         if who.lower() in ('he', 'she', 'they', 'it', 'we', 'i') else f'Credited to {who}')
    ev = [{'kind': 'group', 'text': f'{label(who)}, with no link to source material',
           'notes': [], 'items': [x['text'] for x in rows]} for who, rows in groups.items()]
    return _mark(len(credited) - len(gaps), len(credited)), ev


def _by_kinds(results, source_supplied, kinds, need=None):
    quotes = _quotes(results)
    if not quotes and source_supplied:
        return 'doesnt_apply', []
    traced = [r for r in quotes if r['alignment'].status in TRACED and (need is None or need(r))]
    if not source_supplied or not traced:
        return 'cant_check', []
    hit = [r for r in traced if any(d.type in kinds for d in r['alignment'].differences)]
    return _mark(len(traced) - len(hit), len(traced)), [_quote_ev(r, kinds) for r in hit]


def b1(results, source_supplied, **_):
    return _by_kinds(results, source_supplied, FACTUAL)


def b2(results, source_supplied, **_):
    has_fig = lambda r: bool(FIGURE.search(r['unit'].text) or FIGURE.search(r['alignment'].source_passage))
    return _by_kinds(results, source_supplied, {'number_change'}, need=has_fig)


def c1(results, source_supplied, **_):
    return _by_kinds(results, source_supplied, CONTEXT)


def d1(claims, published, **_):
    if not published:
        return 'cant_check', []
    links = {}
    for r in claims:
        for l in r.get('links') or []:
            links.setdefault(l['url'], r)
    undated = [(u, r) for u, r in links.items() if not link_date(u)]
    if undated:
        return 'partly_met', [_claim_ev(r, f'linked material with no date in its address: {u}') for u, r in undated]
    return 'met', []


def _page_ev(text):
    return [{'kind': 'page', 'text': text, 'notes': []}]


def d2(page, **_):
    """Update and correction notices the saved page shows in the article."""
    if page is None:
        return 'cant_check', []
    notes = page.get('corrections') or []
    if not notes:
        return 'not_met', []
    said = [n for n in notes if not re.match(r'^(?:this (?:story|article) (?:has been|was) updated\b[^.]*\.?\s*$)', n, re.I)
            or re.search(r'\bwith (?!additional details)', n, re.I)]
    return ('met' if said else 'partly_met'), [e for n in notes for e in _page_ev(n)]


def e1(page, **_):
    if page is None:
        return 'cant_check', []
    if page.get('authors'):
        return 'met', _page_ev('Byline: ' + ', '.join(page['authors']))
    return 'not_met', []


def e2(page, **_):
    if page is None:
        return 'cant_check', []
    have = [x for x in (page.get('url'), page.get('published')) if x]
    ev = _page_ev(f'Address: {page.get("url") or "(none shown)"}; published: {page.get("published") or "(no date shown)"}')
    return ('met' if len(have) == 2 else 'partly_met' if have else 'not_met'), ev


def e4(page, **_):
    if page is None:
        return 'cant_check', []
    if page.get('structured_metadata'):
        return 'met', _page_ev(f'Structured article data present (schema.org {page.get("type") or "Article"})')
    return 'not_met', []


CHECKS = {'A1': a1, 'A3': a3, 'A4': a4, 'A5': a5, 'B1': b1, 'B2': b2, 'C1': c1, 'D1': d1,
          'D2': d2, 'E1': e1, 'E2': e2, 'E4': e4}
PAGE_ITEMS = {'D2', 'E1', 'E2', 'E4'}
NEEDS_PAGE = 'Not shown in pasted text; save the page as HTML so the tool can read it.'


def evaluate(quote_results=None, claim_rows=None, published='', spec=None, units=None, page=None):
    """Mark every checklist item for one document.

    quote_results: output of coherence.pipeline.analyze (None when no source was supplied)
    claim_rows:    output of coherence.claims.sort_article
    published:     the article's date (YYYY-MM-DD), '' if not known
    units:         quotes from coherence.extract.extract_units, when no source was supplied (otherwise taken from
                   quote_results)
    page:          what coherence.page.read_html found on a saved page (byline, dates, address, structured data,
                   correction notices); None for pasted text
    Returns the items in checklist order, plus the always-shown list of what the tool cannot check.
    """
    spec = spec or load_spec()
    kw = {'results': quote_results or [], 'source_supplied': quote_results is not None,
          'claims': claim_rows or [], 'published': published or ((page or {}).get('published') or '')[:10],
          'page': page,
          'units': units if units is not None else [r['unit'] for r in quote_results or []]}
    items = []
    for it in spec['items']:
        fn = CHECKS.get(it['id'])
        if fn is None:
            mark, evidence, why = 'cant_check', [], NOT_YET
        else:
            mark, evidence = fn(**kw)
            why = it['marks'].get(mark, '')
            if mark == 'cant_check' and it['id'] in PAGE_ITEMS:
                why = NEEDS_PAGE
        items.append({'id': it['id'], 'section': it['section'], 'standard': it['standard'], 'source': it['source'],
                      'mark': mark, 'mark_text': MARK_TEXT[mark], 'why': why, 'note': it.get('note', ''),
                      'evidence': evidence})
    return {'items': items, 'always_cant_check': spec['always_cant_check']}


QUOTED = re.compile(r'["\u201c\u2018][^"\u201d\u2019]*["\u201d\u2019]')


def tool_text(panel):
    """The words the tool itself shows beside the marks: the reason for each mark, notes and standards, with any words
    quoted from the article removed. Article text is shown as written, in quote marks, and is the article's wording,
    not the tool's; the neutrality check applies to the tool's own words."""
    parts = []
    for it in panel['items']:
        parts += [it['why'], it['note'], it['source'], it['standard']]
        for ev in it['evidence']:
            if ev.get('kind') == 'group':
                parts.append(ev['text'])
            parts += ev.get('notes', [])
    return QUOTED.sub(' ', '\n'.join(p for p in parts if p))


def render(panel, show_how_matched=False):
    """Plain-text view of the panel, grouped by section. The match count appears only on request."""
    lines, section = [], None
    for it in panel['items']:
        if it['section'] != section:
            section = it['section']
            lines.append(f'\n{section}')
        lines.append(f'  [{it["mark_text"]}] {it["id"]} {it["standard"]}')
        lines.append(f'      {it["why"]}' + (f' ({it["note"]})' if it['note'] else ''))
        lines.append(f'      Standard: {it["source"]}')
        for ev in it['evidence']:
            if ev.get('kind') == 'group':
                lines.append(f'      - {ev["text"]}:')
                lines += [f'          "{t}"' for t in ev['items']]
                continue
            lines.append(f'      - "{ev["text"]}"')
            if ev.get('source_passage'):
                lines.append(f'        Source: "{ev["source_passage"]}"')
            for n in ev['notes']:
                lines.append(f'        {n}')
            if show_how_matched and ev.get('how_matched'):
                lines.append(f'        How this was matched: {ev["how_matched"]}')
    lines.append('\nThe tool cannot check these; they are yours to weigh:')
    lines += [f'  - {x["text"]}' for x in panel['always_cant_check']]
    return '\n'.join(lines)

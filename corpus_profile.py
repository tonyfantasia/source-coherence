"""Profile the real-article corpus: what each article is made of, and how noisy the pasted text is.

For every data/real/*.txt (headline taken from the matching .gold.json when present, else line 1) it reports:
    noise        share of pasted lines that are not article body (menus, captions, credits, playlists)
    quotes       direct quotes found, split into full / fragment / subheading, multi-paragraph, with ellipsis
    attribution  how speakers are signalled: name, pronoun, continuation, none
    reported     sentences that attribute a statement without quote marks ("Novak said three refineries...")
    figures      sentences carrying numbers other than bare years or dates
    hedges       reportedly / allegedly / according to / cannot independently verify ...
    headline     hedge words in the headline, and whether the body keeps them

Also shows the encounter log (data/real/<name>.encounter.json) when there is one: where it was found, first seen as.

Usage:  python corpus_profile.py            (prints a table per article and corpus totals)
"""
import json, re, sys
from collections import Counter
from pathlib import Path
from coherence.model import Piece
from coherence.extract import extract_units, _paragraphs, _is_body, _is_subheading, SPEECH

ROOT = Path(__file__).parent
REAL = ROOT / 'data/real'
HEDGES = ['reportedly', 'allegedly', 'according to', 'claimed', 'claims', 'cannot independently verify', 'could not independently verify',
          'is said to', 'are said to', 'sources say', 'it is understood', 'appears to', 'unconfirmed', 'purportedly']
QUOTE_SPAN = re.compile(r'[“"][^”"]*[”"]?')
YEARISH = re.compile(r'^(19|20)\d\d$')


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]


def profile(txt):
    stem = txt.name[:-4]
    lines = [l.strip() for l in txt.read_text(encoding='utf-8').splitlines() if l.strip()]
    gold_p, enc_p = REAL / f'{stem}.gold.json', REAL / f'{stem}.encounter.json'
    gold = json.loads(gold_p.read_text(encoding='utf-8')) if gold_p.exists() else {}
    enc = json.loads(enc_p.read_text(encoding='utf-8')) if enc_p.exists() else {}
    headline = gold.get('headline') or lines[0]
    body_lines = lines[1:]
    kept = [p for p in _paragraphs('\n'.join(body_lines)) if _is_body(p) or _is_subheading(p)]
    units = extract_units(Piece(stem, '', '\n'.join(body_lines)))

    outside = [QUOTE_SPAN.sub(' ', p) for p in kept]
    sents = [s for p in outside for s in sentences(p)]
    reported = [s for s in sents if re.search(r'\b' + SPEECH + r'\b|\baccording to\b|\bhad written\b|\btold\b', s, re.I)
                and not re.search(r'\b(he|she|they)\s+' + SPEECH + r'\.?$', s, re.I) and len(s.split()) > 5]
    figures = [s for s in sents if any(not YEARISH.match(n) for n in re.findall(r'\d[\d,.]*', s) if len(n.strip(',.')) and not re.fullmatch(r'\d{1,2}', n.strip(',.')))]
    body_text = ' '.join(kept).lower()
    hedges = Counter(h for h in HEDGES for _ in re.finditer(r'\b' + re.escape(h) + r'\b', body_text))
    head_hedges = [h for h in HEDGES if re.search(r'\b' + re.escape(h) + r'\b', headline.lower())]

    return {
        'name': stem, 'outlet': gold.get('outlet', '?'), 'headline': headline,
        'found_on': enc.get('found_on'), 'first_seen_as': enc.get('first_seen_as'),
        'lines': len(lines), 'body_paras': len(kept), 'noise_share': 1 - len(kept) / max(len(lines) - 1, 1),
        'quotes': len(units), 'kinds': Counter(u.kind for u in units), 'multi_para': sum(u.paragraphs > 1 for u in units),
        'ellipsis': sum(u.has_ellipsis for u in units), 'cues': Counter(u.attribution_cue or 'none' for u in units),
        'reported': len(reported), 'figures': len(figures), 'hedges': hedges,
        'head_hedges': head_hedges, 'head_hedges_in_body': [h for h in head_hedges if hedges.get(h)],
        'sentences': len(sents),
    }


def main():
    files = sorted(REAL.glob('*.txt'))
    if not files:
        print('No articles in data/real/.')
        return 0
    rows = [profile(f) for f in files]
    for r in rows:
        print(f"\n{r['outlet']}: {r['headline']}")
        if r['found_on'] or r['first_seen_as']:
            print(f"  found on {r['found_on']}, first seen as {r['first_seen_as']}")
        print(f"  pasted lines {r['lines']}, article paragraphs {r['body_paras']}, noise {r['noise_share']:.0%}")
        print(f"  direct quotes {r['quotes']}  ({dict(r['kinds'])}; multi-paragraph {r['multi_para']}; with ellipsis {r['ellipsis']})")
        print(f"  attribution  {dict(r['cues'])}")
        print(f"  reported speech without quote marks: {r['reported']} sentences")
        print(f"  sentences with figures: {r['figures']} of {r['sentences']}")
        print(f"  hedges in body: {dict(r['hedges']) or 'none'}")
        if r['head_hedges']:
            print(f"  headline hedges: {r['head_hedges']} (kept in body: {r['head_hedges_in_body'] or 'no'})")
    print(f"\nCorpus: {len(rows)} articles, {sum(r['quotes'] for r in rows)} direct quotes, "
          f"{sum(r['reported'] for r in rows)} reported-speech sentences, {sum(r['figures'] for r in rows)} figure sentences, "
          f"average noise {sum(r['noise_share'] for r in rows) / len(rows):.0%}")
    return 0


if __name__ == '__main__':
    sys.exit(main())

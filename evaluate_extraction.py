"""Layer 1 evaluation on real articles: does the extractor find every quote, and credit it to the right speaker?

Each real article lives in data/real/ (never committed) as two files:
    <name>.txt         the article as copied from the page: headline on line 1, one paragraph per line
    <name>.gold.json   hand-checked labels for every quote (see the BBC example for the fields)

Usage:  python evaluate_extraction.py                  -> every *.gold.json in data/real/ (development articles)
        python evaluate_extraction.py data/real/test       -> every held-out test article
        python evaluate_extraction.py FILE.gold.json       -> one article

Scores per article:
    found        quotes whose text matches a label exactly (after normalizing quote marks and spacing)
    partial      quotes found with most but not all of their words (wrong boundaries)
    missed       labels with no matching quote
    spurious     extracted "quotes" that match no label (captions, narration, mispaired marks)
    speaker      found quotes credited to the labeled speaker
    kind         full / fragment / subheading correct
    ellipsis     words-marked-as-removed flag correct
"""
import json, re, sys
from pathlib import Path
from difflib import SequenceMatcher
from coherence.model import Piece
from coherence.pipeline import extract_units

ROOT = Path(__file__).parent


def norm(t):
    t = (t or '').replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"').replace('…', '...')
    t = re.sub(r'\s+', ' ', t).strip().strip('"\'').rstrip(',.;: ').lower()
    return t


def load_article(path):
    lines = Path(path).read_text(encoding='utf-8').splitlines()
    return lines[0].strip(), '\n'.join(l.strip() for l in lines[1:] if l.strip())


def surname(name):
    return (name or '').strip().split()[-1].lower() if name else None


def evaluate(gold_path):
    gold = json.loads(Path(gold_path).read_text(encoding='utf-8'))
    headline, body = load_article(Path(gold_path).parent / gold['article'])
    units = extract_units(Piece(Path(gold['article']).stem, headline, body))
    labels = gold['quotes']
    used, rows, last = set(), [], -1
    for g in labels:
        gn = norm(g['text'])
        exact = [i for i, u in enumerate(units) if i not in used and norm(u.text) == gn]
        if exact:                                   # identical text more than once: take the next one in reading order
            best, best_i = 1.0, next((i for i in exact if i > last), exact[0])
        else:
            best, best_i = 0.0, None
            for i, u in enumerate(units):
                if i in used:
                    continue
                r = SequenceMatcher(None, norm(u.text).split(), gn.split()).ratio()
                if r > best:
                    best, best_i = r, i
        status = 'found' if best >= 1.0 else 'partial' if best >= .6 else 'missed'
        u = units[best_i] if status != 'missed' else None
        if u is not None:
            used.add(best_i)
            last = max(last, best_i)
        rows.append({'id': g['id'], 'status': status, 'gold': g, 'unit': u})
    spurious = [u for i, u in enumerate(units) if i not in used]

    hit = [r for r in rows if r['status'] != 'missed']
    def ok(f):
        return sum(f(r) for r in hit)
    speaker_ok = ok(lambda r: surname(r['unit'].attributed_to) == surname(r['gold']['speaker']))
    kind_ok = ok(lambda r: getattr(r['unit'], 'kind', 'full') == r['gold']['kind'])
    ell_ok = ok(lambda r: bool(getattr(r['unit'], 'has_ellipsis', False)) == r['gold']['ellipsis'])
    n = len(labels)
    cnt = {s: sum(r['status'] == s for r in rows) for s in ('found', 'partial', 'missed')}

    print(f'\n{gold["outlet"]}: {gold["headline"]}  ({n} labeled quotes)')
    print(f'  found exactly ... {cnt["found"]} of {n}')
    print(f'  found partly .... {cnt["partial"]}')
    print(f'  missed .......... {cnt["missed"]}')
    print(f'  spurious ........ {len(spurious)}   (extracted text that is not a labeled quote)')
    print(f'  right speaker ... {speaker_ok} of {len(hit)} found')
    print(f'  right kind ...... {kind_ok} of {len(hit)} found')
    print(f'  ellipsis flag ... {ell_ok} of {len(hit)} found')
    print('\n  Per quote:')
    for r in rows:
        u, g = r['unit'], r['gold']
        who = u.attributed_to if u else '-'
        mark = '' if r['status'] == 'missed' else ('' if surname(who) == surname(g['speaker']) else '  <- speaker')
        lvl = getattr(u, 'credit_level', '') if u else ''
        print(f"    {r['id']} {r['status']:<8} {g['kind']:<10} credited to {str(who):<12}{(' [' + lvl + ']') if lvl and lvl != 'quoted' else ''}{mark}  \"{g['text'][:50]}\"")
    if spurious:
        print('\n  Spurious:')
        for u in spurious:
            print(f'    "{u.text[:70]}"')
    return {'labels': n, **cnt, 'spurious': len(spurious), 'speaker_ok': speaker_ok, 'kind_ok': kind_ok, 'ellipsis_ok': ell_ok}


def main(argv):
    files = []
    for a in argv or [str(ROOT / 'data/real')]:
        p = Path(a)
        if p.is_dir():
            found = sorted(p.glob('*.gold.json'))
            if not found:
                print(f'No labeled articles (*.gold.json) in {p}.')
            files += found
        elif p.exists():
            files.append(p)
        else:
            print(f'No such file: {p}')
    for f in files:
        evaluate(f)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

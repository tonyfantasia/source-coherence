"""Score claim sorting against hand labels.

    python evaluate_claims.py                     -> development articles with claim labels (data/real/*.gold.json)
    python evaluate_claims.py data/real/test      -> held-out test articles

Labels: "claims" (development) or "claims_without_quotes" (test), each with text, group and credited_to.
Development labels sort every sentence; test labels list the claims only, so sentences the tool logs that are not
labeled are shown for review rather than counted as wrong.
"""
import json, re, sys
from difflib import SequenceMatcher
from pathlib import Path
from evaluate_extraction import load_article
from coherence.claims import sort_article, CLAIM_GROUPS

ROOT = Path(__file__).parent


def norm(s):
    return re.sub(r'\W+', ' ', s.lower().replace('’', "'")).split()


def surname_match(a, b):
    a, b = (a or '').lower(), (b or '').lower()
    if not a or not b:
        return not a and not b
    ta = set(re.findall(r'[a-z]{3,}', a)) - {'the', 'and', 'not', 'named'}
    tb = set(re.findall(r'[a-z]{3,}', b)) - {'the', 'and', 'not', 'named'}
    return bool(ta & tb)


def evaluate(gold_path):
    gold = json.loads(Path(gold_path).read_text(encoding='utf-8'))
    labels = gold.get('claims') or gold.get('claims_without_quotes')
    if not labels:
        return None
    full = 'claims' in gold
    _, body = load_article(Path(gold_path).parent / gold['article'])
    rows = sort_article(body)
    used, res = set(), []
    for g in labels:
        gn, best, bi = norm(g['text']), 0, None
        for i, r in enumerate(rows):
            if i in used:
                continue
            x = SequenceMatcher(None, norm(r['text']), gn).ratio()
            if x > best:
                best, bi = x, i
        r = rows[bi] if best >= .7 else None
        if r is not None:
            used.add(bi)
        res.append((g, r))
    n = len(labels)
    logged = sum(1 for g, r in res if r and r['group'] in CLAIM_GROUPS)
    group_ok = sum(1 for g, r in res if r and r['group'] == g['group'])
    credit_ok = sum(1 for g, r in res if r and r['group'] == g['group'] and
                    (g['group'] == 'none' or surname_match(r['credited_to'], g['credited_to'])))
    extras = [r for i, r in enumerate(rows) if i not in used and r['group'] in CLAIM_GROUPS]
    print(f"\n{gold['outlet']}: {gold['headline']}  ({n} labeled claims{'; every sentence labeled' if full else ''})")
    print(f'  logged as a claim ... {logged} of {n}')
    print(f'  right group ......... {group_ok} of {n}')
    print(f'  right source ........ {credit_ok} of {n}')
    by = {}
    for g, r in res:
        by.setdefault(g['group'], [0, 0])
        by[g['group']][0] += 1
        by[g['group']][1] += bool(r and r['group'] == g['group'])
    print('  by group ............ ' + ', '.join(f'{k} {v[1]} of {v[0]}' for k, v in by.items()))
    print(f"  {'extra claims' if full else 'unlabeled sentences logged'} .. {len(extras)}")
    print('\n  Per claim:')
    for g, r in res:
        got = (r['group'] + (f" ({r['credited_to']})" if r['credited_to'] else '')) if r else '(sentence not found)'
        mark = '' if r and r['group'] == g['group'] else '   <- group'
        print(f"    {g['id']}  label {g['group']:<12} tool {got[:60]}{mark}")
    if extras:
        print(f"\n  {'Extra claims (labeled as not claims)' if full else 'Logged but not labeled (for review)'}:")
        for r in extras:
            print(f"    {r['sid']} {r['group']:<12} {r['text'][:90]}")
    return logged, group_ok, n


def main(argv):
    for a in argv or [str(ROOT / 'data/real')]:
        p = Path(a)
        files = sorted(p.glob('*.gold.json')) if p.is_dir() else [p]
        for f in files:
            if not f.exists():
                print(f'No file at {f}.')
                continue
            evaluate(f)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

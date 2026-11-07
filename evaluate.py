"""Evaluation harness: run the pipeline on every synthetic case and score it against the known answers.

What it reports (Evaluation plan in the design doc):
  - status accuracy, and the confusion between gold and predicted status
  - recall on material changes, reported separately (missing one hides what the reader needs)
  - false-flag rate on benign edits (flagging what is not there erodes trust)
  - share deferred ("partly matches" = interpretation uncertain)
  - difference-type accuracy on material cases
  - neutrality violations in any generated observation (must be zero)

Usage:  python evaluate.py                 -> rules only; prints the report, writes results/eval_<timestamp>.json
        python evaluate.py --nli           -> rules + meaning comparison (needs: pip install -r requirements-nli.txt)
        python evaluate.py --nli MODEL     -> a different Hugging Face NLI model
"""
import json, re, time, sys
from collections import Counter, defaultdict
from pathlib import Path
from coherence.model import Piece, source_from_dict
from coherence.pipeline import analyze, norm_tokens
from coherence.neutrality import violations

ROOT = Path(__file__).parent


def main(meaning=None, label='rules only'):
    source = source_from_dict(json.loads((ROOT / 'data/sources/ridgeline_budget_session.json').read_text(encoding='utf-8')))
    cases = [json.loads(l) for l in (ROOT / 'data/cases.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
    rows, neutral_hits, missing = [], [], 0
    for c in cases:
        g = c['gold']; p = c['piece']
        res = analyze(Piece(p['piece_id'], p['headline'], p['body'], p['outlet'], p['published']), source, meaning=meaning)
        for r in res:
            for o in r['observations']:
                for v in violations(o):
                    neutral_hits.append((c['case_id'], v, o))
        target = [r for r in res if norm_tokens(r['unit'].text) == norm_tokens(g['quote'])]
        if not target:
            missing += 1
            rows.append({'case': c['case_id'], 'edit': g['edit'], 'gold': g['status'], 'pred': 'NOT_EXTRACTED', 'types': [], 'material': g['material']})
            continue
        r = target[0]; al = r['alignment']
        rows.append({'case': c['case_id'], 'edit': g['edit'], 'gold': g['status'], 'pred': al.status,
                     'types': [d.type for d in al.differences], 'material': g['material'],
                     'observations': r['observations']})

    unseen = [r for r in rows if r['edit'] in ('synonym', 'antonym')]
    rows = [r for r in rows if r['edit'] not in ('synonym', 'antonym')]
    n = len(rows)
    acc = sum(r['gold'] == r['pred'] for r in rows) / n
    mat = [r for r in rows if r['material'] is True]
    ben = [r for r in rows if r['material'] is False]
    recall = sum(r['pred'] == 'differs' for r in mat) / len(mat)
    false_flag = sum(r['pred'] == 'differs' for r in ben) / len(ben)
    deferred = sum(r['pred'] == 'partly_matches' for r in rows) / n
    typed = [r for r in mat if r['pred'] == 'differs' and r['edit'] != 'contradicts_source']   # no single type for a contrary restatement
    type_ok = sum(r['edit'] in r['types'] for r in typed) / max(1, len(typed))
    rel = [r for r in rows if r['gold'] == 'related_passage']
    nosrc = [r for r in rows if r['gold'] == 'no_source_found']
    nosrc_recall = sum(r['pred'] == 'no_source_found' for r in nosrc) / len(nosrc)

    by_edit = defaultdict(Counter)
    for r in rows:
        by_edit[r['edit']][r['pred']] += 1
    print(f'Run: {label}')
    print(f'Cases: {n}   (quote not extracted: {missing})\n')
    print(f'Status accuracy ............ {acc:.1%}')
    print(f'Material-change recall ..... {recall:.1%}   ({sum(r["pred"] == "differs" for r in mat)} of {len(mat)})')
    print(f'False-flag rate (benign) ... {false_flag:.1%}   ({sum(r["pred"] == "differs" for r in ben)} of {len(ben)})')
    print(f'Deferred (partly matches) .. {deferred:.1%}')
    print(f'Right difference type ...... {type_ok:.1%}   (of material cases flagged)')
    print(f'Related passage shown ...... {sum(r["pred"] == "related_passage" for r in rel)} of {len(rel)}')
    print(f'No-source recall ........... {nosrc_recall:.1%}   ({sum(r["pred"] == "no_source_found" for r in nosrc)} of {len(nosrc)})')
    print(f'Neutrality violations ...... {len(neutral_hits)}\n')
    print(f'{"Edit":<20}{"n":>4}  predicted status')
    for e, cnt in sorted(by_edit.items()):
        print(f'{e:<20}{sum(cnt.values()):>4}  ' + ', '.join(f'{k} {v}' for k, v in cnt.most_common()))
    print('\nEdits the rules were NOT written for (the honest test):')
    for e in ('synonym', 'antonym'):
        rr = [r for r in unseen if r['edit'] == e]
        if rr:
            print(f'  {e:<10} n={len(rr):<3} ' + ', '.join(f'{k} {v}' for k, v in Counter(r['pred'] for r in rr).most_common())
                  + ('   (meaning kept: closely/partly/related = acceptable, differs = false flag)' if e == 'synonym' else
                     '   (meaning reversed: differs = caught, partly = deferred to reader, closely = missed)'))
    misses = [r for r in rows if r['gold'] != r['pred']]
    if misses:
        print('\nMisses:')
        for r in misses:
            print(f"  {r['case']} {r['edit']:<18} gold={r['gold']:<16} pred={r['pred']:<16} types={r['types']}")
    out = ROOT / 'results'; out.mkdir(exist_ok=True)
    stamp = time.strftime('%Y%m%d_%H%M%S')
    summary = {'run_at': stamp, 'run': label, 'cases': n, 'status_accuracy': acc, 'material_recall': recall, 'false_flag_rate': false_flag,
               'deferred_share': deferred, 'type_accuracy': type_ok, 'no_source_recall': nosrc_recall,
               'neutrality_violations': len(neutral_hits), 'rows': rows, 'unseen_rows': unseen}
    (out / f'eval_{stamp}.json').write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    return 1 if neutral_hits else 0


if __name__ == '__main__':
    args = sys.argv[1:]
    if args and args[0] == '--nli':
        from coherence.meaning import TransformerNLI, DEFAULT_MODEL
        model = args[1] if len(args) > 1 else DEFAULT_MODEL
        print(f'Loading {model} (first run downloads it)...')
        sys.exit(main(TransformerNLI(model), f'rules + meaning comparison ({model})'))
    sys.exit(main())

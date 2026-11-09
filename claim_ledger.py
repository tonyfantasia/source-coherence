"""Claim ledger: claims whose source a reader cannot check, kept for later, with every later sighting.

    python claim_ledger.py sort data/real/test/bbc_2026-11-04_midterms_results.txt   # sort an article's sentences
    python claim_ledger.py add  data/real/test/bbc_2026-11-04_midterms_results.txt   # add its unidentified and unsourced claims
    python claim_ledger.py list                       # every claim in the ledger, open ones first
    python claim_ledger.py show L0003                 # one claim: sightings, wordings, source, notes
    python claim_ledger.py source L0003 --source "CBS News exit poll, published Nov 4" --wording matches
    python claim_ledger.py note L0003 "My first reading: I accepted this without a source."
    python claim_ledger.py trace L0003 --looked "related Al Jazeera article, Nov 6" --found no

The ledger is a JSON file, data/real/ledger/claims.json by default (never committed; --ledger to use another).
Outlet, date and link come from the article's .gold.json when there is one, or from --outlet --date --url.

What a ledger entry records, and nothing more: the exact words, where and when each was seen, what would identify the
source, whether a source has since been found and whether its wording matched, and the reader's own dated notes.
An entry is never marked true or false. "No source named" describes the article, not the claim.
"""
import argparse, json, re, sys
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path
from evaluate_extraction import load_article
from coherence.claims import sort_article, identify_by

ROOT = Path(__file__).parent
DEFAULT = ROOT / 'data/real/ledger/claims.json'
LOGGED = ('unidentified', 'none')
WORDING = ('matches', 'differs', 'not compared')
# Working limit (set Nov 8 2026 by Anthony Fantasia): the tool looks no more than one step beyond the article for a source.
# Reasoning, recorded as his hypothesis: the average reader does not follow more than one link to find more information.
# Not a standard from the literature. A claim not found within the limit is 'not traced', which describes the search
# (where, how far, when), never the claim: a later look can still find a source.
TRACE_LIMIT = 1
SAME_CLAIM = 0.6          # word-sequence similarity at which a new sentence counts as a sighting of a logged claim
SAME_WORDING = 0.95       # at or above this, two sightings share wording (possibly one origin, e.g. a syndicated story)


def words(s):
    return re.sub(r'[^\w%.]+', ' ', s.lower().replace('’', "'")).split()


def figures(s):
    return re.findall(r'\d[\d,.]*%?', s)


def load_ledger(path):
    p = Path(path)
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'claims': []}


def save_ledger(led, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(led, indent=1, ensure_ascii=False), encoding='utf-8')


def article_meta(txt, a):
    gold = Path(str(txt)[:-4] + '.gold.json')
    g = json.loads(gold.read_text(encoding='utf-8')) if gold.exists() else {}
    return {'article': Path(txt).name, 'outlet': a.outlet or g.get('outlet', ''), 'headline': g.get('headline', ''),
            'date': a.date or g.get('published', ''), 'url': a.url or g.get('url', ''), 'added': date.today().isoformat()}


def article_date(txt):
    """YYYY-MM-DD from the article's .gold.json 'published' field or its file name, or ''."""
    gold = Path(str(txt)[:-4] + '.gold.json')
    pub = json.loads(gold.read_text(encoding='utf-8')).get('published', '') if gold.exists() else ''
    m = re.search(r'(20\d\d)-(\d\d)-(\d\d)', pub) or re.search(r'_(20\d\d)-(\d\d)-(\d\d)_', Path(txt).name)
    return '-'.join(m.groups()) if m else ''


def origins(entry):
    """Distinct wordings among the sightings: identical wording from several outlets may be one origin."""
    groups = []
    for s in entry['sightings']:
        for g in groups:
            if SequenceMatcher(None, words(g[0]['text']), words(s['text'])).ratio() >= SAME_WORDING:
                g.append(s)
                break
        else:
            groups.append([s])
    return groups


def cmd_sort(a):
    _, body = load_article(a.article)
    rows = sort_article(body, article_date(a.article))
    order = ['identified', 'unidentified', 'none', 'narration', 'quoted', 'question', 'note', 'clutter']
    counts = {k: sum(r['group'] == k for r in rows) for k in order}
    print(f"{Path(a.article).name}: {len(rows)} sentences")
    print('  ' + ', '.join(f'{k} {v}' for k, v in counts.items() if v))
    titles = {'identified': 'Source named and identifiable', 'unidentified': 'Source mentioned but not identifiable from the article',
              'none': 'No source named in the sentence'}
    for k in ('identified', 'unidentified', 'none'):
        rs = [r for r in rows if r['group'] == k]
        if not rs:
            continue
        print(f'\n  {titles[k]} ({len(rs)})')
        for r in rs:
            src = f"  [{r['credited_to']}{', inferred' if r['credit_level'] == 'inferred' else ''}]" if r['credited_to'] else ''
            print(f"    {r['sid']} {r['text']}{src}")
            if r['basis']:
                print(f"         {r['basis']}")
            if r.get('continuation'):
                print(f"         {r['continuation']}")
            if r.get('forward'):
                print(f"         {r['forward']}")
            if r.get('intent'):
                print(f"         {r['intent']}")
            if r.get('linked') and r['linked'] != r['basis']:
                print(f"         {r['linked']}")
            elif r['nearby_source'] and not r['basis']:
                print(f"         the sentence before credits {r['nearby_source']}")
    return 0


def cmd_add(a):
    led = load_ledger(a.ledger)
    meta = article_meta(a.article, a)
    _, body = load_article(a.article)
    new = seen = 0
    for r in sort_article(body, article_date(a.article)):
        if r['group'] not in LOGGED:
            continue
        sighting = dict(meta, text=r['text'], group=r['group'], credited_to=r['credited_to'], signals=r['signals'], links=r.get('links', []))
        best, hit = 0, None
        for e in led['claims']:
            x = max(SequenceMatcher(None, words(s['text']), words(r['text'])).ratio() for s in e['sightings'])
            if x > best:
                best, hit = x, e
        if hit and best >= SAME_CLAIM:
            if any(s['article'] == meta['article'] and s['text'] == r['text'] for s in hit['sightings']):
                continue                              # this article was added before
            fa, fb = set(figures(hit['text'])), set(figures(r['text']))
            if fa != fb and fa and fb:
                sighting['figures_differ'] = f"{', '.join(sorted(fa))} first seen; {', '.join(sorted(fb))} here"
            hit['sightings'].append(sighting)
            seen += 1
            print(f"  sighting  {hit['id']}  {r['text'][:90]}")
        else:
            e = {'id': f"L{len(led['claims']) + 1:04d}", 'text': r['text'], 'group': r['group'], 'credited_to': r['credited_to'],
                 'signals': r['signals'], 'identify_by': identify_by(r), 'first_seen': meta, 'sightings': [sighting],
                 'status': 'open', 'source_found': None, 'reader_notes': []}
            led['claims'].append(e)
            new += 1
            print(f"  new       {e['id']}  {r['text'][:90]}")
    save_ledger(led, a.ledger)
    print(f"\n{meta['article']}: {new} new claims, {seen} sightings of claims already in the ledger. Ledger: {a.ledger}")
    return 0


def cmd_list(a):
    led = load_ledger(a.ledger)
    if not led['claims']:
        print(f'The ledger is empty ({a.ledger}).')
        return 0
    rows = sorted(led['claims'], key=lambda e: (e['status'] != 'open', e['id']))
    print(f"{len(rows)} claims ({sum(e['status'] != 'source found' for e in rows)} with no source found yet; "
          f"{sum(e['status'] == 'not traced' for e in rows)} looked for within the one-step limit)\n")
    print('  id     first seen   outlets  wordings  status        claim')
    for e in rows:
        outs = len({s['outlet'] for s in e['sightings']})
        print(f"  {e['id']}  {e['first_seen']['added']}  {outs:>7}  {len(origins(e)):>8}  {e['status']:<12}  {e['text'][:70]}")
    return 0


def cmd_show(a):
    led = load_ledger(a.ledger)
    e = next((x for x in led['claims'] if x['id'] == a.id), None)
    if not e:
        print(f'No claim {a.id} in the ledger.')
        return 0
    print(f"{e['id']}: {e['text']}")
    who = e['credited_to'] or 'no source named in the sentence'
    print(f"  credited to: {who}\n  would be identified by: {e['identify_by']}\n  status: {e['status']}")
    print(f"  seen {len(e['sightings'])} times, {len({s['outlet'] for s in e['sightings']})} outlets, {len(origins(e))} distinct wordings")
    for s in e['sightings']:
        extra = f"  (figures differ: {s['figures_differ']})" if s.get('figures_differ') else ''
        print(f"    {s['added']}  {s['outlet'] or s['article']}: {s['text'][:100]}{extra}")
    for g in origins(e):
        if len(g) > 1:
            print(f"  identical wording in {', '.join(s['outlet'] or s['article'] for s in g)}: they may share one origin")
    if e['source_found']:
        f = e['source_found']
        print(f"  source found {f['date']}: {f['source']}; wording {f['wording']}" + (f"; {f['note']}" if f.get('note') else ''))
    for l in {(l['words'], l['url']) for s in e['sightings'] for l in s.get('links', [])}:
        print(f"  link in the article: \"{l[0]}\" -> {l[1]}")
    for t in e.get('trace_steps', []):
        beyond = '  (beyond the tool\'s one-step limit: the reader\'s own search)' if t['step'] > TRACE_LIMIT else ''
        print(f"  step {t['step']} looked {t['date']}: {t['looked']} -> {'source found' if t['found'] else 'not found'}{beyond}")
    for n in e['reader_notes']:
        print(f"  note {n['date']}: {n['note']}")
    return 0


def cmd_source(a):
    led = load_ledger(a.ledger)
    e = next((x for x in led['claims'] if x['id'] == a.id), None)
    if not e:
        print(f'No claim {a.id} in the ledger.')
        return 0
    e['source_found'] = {'date': date.today().isoformat(), 'source': a.source, 'wording': a.wording, 'note': a.note or ''}
    e['status'] = 'source found'
    save_ledger(led, a.ledger)
    print(f"{e['id']}: source recorded ({a.source}; wording {a.wording}).")
    return 0


def cmd_trace(a):
    """Record one step of looking for a source beyond the article: where, when, and whether it was there."""
    led = load_ledger(a.ledger)
    e = next((x for x in led['claims'] if x['id'] == a.id), None)
    if not e:
        print(f'No claim {a.id} in the ledger.')
        return 0
    steps = e.setdefault('trace_steps', [])
    step = len(steps) + 1
    steps.append({'step': step, 'date': date.today().isoformat(), 'looked': a.looked, 'url': a.url, 'found': a.found == 'yes', 'note': a.note})
    if a.found == 'yes':
        print(f"{e['id']}: step {step} recorded (source found). Record it with: python claim_ledger.py source {e['id']} --source ... --wording ...")
    elif e['status'] == 'open':
        e['status'] = 'not traced'
        print(f"{e['id']}: step {step} recorded; no source found within {min(step, TRACE_LIMIT)} step(s) as of {date.today().isoformat()} (status: not traced).")
    else:
        print(f"{e['id']}: step {step} recorded (not found).")
    if step > TRACE_LIMIT:
        print(f"  Step {step} is beyond the tool's one-step working limit; it is kept as the reader's own search.")
    save_ledger(led, a.ledger)
    return 0


def cmd_note(a):
    led = load_ledger(a.ledger)
    e = next((x for x in led['claims'] if x['id'] == a.id), None)
    if not e:
        print(f'No claim {a.id} in the ledger.')
        return 0
    e['reader_notes'].append({'date': date.today().isoformat(), 'note': a.text})
    save_ledger(led, a.ledger)
    print(f"{e['id']}: note added.")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--ledger', default=str(DEFAULT))
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('sort', 'add'):
        p = sub.add_parser(name)
        p.add_argument('article')
        p.add_argument('--outlet', default='')
        p.add_argument('--date', default='')
        p.add_argument('--url', default='')
    sub.add_parser('list')
    p = sub.add_parser('show'); p.add_argument('id')
    p = sub.add_parser('source'); p.add_argument('id'); p.add_argument('--source', required=True)
    p.add_argument('--wording', choices=WORDING, required=True); p.add_argument('--note', default='')
    p = sub.add_parser('note'); p.add_argument('id'); p.add_argument('text')
    p = sub.add_parser('trace'); p.add_argument('id'); p.add_argument('--looked', required=True)
    p.add_argument('--found', choices=('yes', 'no'), required=True); p.add_argument('--url', default=''); p.add_argument('--note', default='')
    a = ap.parse_args(argv)
    if a.cmd in ('sort', 'add') and not Path(a.article).exists():
        print(f'No article at {a.article}.')
        return 0
    return {'sort': cmd_sort, 'add': cmd_add, 'list': cmd_list, 'show': cmd_show, 'source': cmd_source, 'note': cmd_note, 'trace': cmd_trace}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

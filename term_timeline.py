"""Term timeline: how a phrase is used across a dated collection, shown neutrally.

Works on any JSON file of dated posts: {"posts": [{"drop"|"id": ..., "time_est"|"date": "Mon D YYYY ...", "text": ...}]}.
First data: the Q post archive (data/real/q_archive/q_posts_all.json, never committed).

    python term_timeline.py                      # recurring phrases across the collection
    python term_timeline.py "future proves past" # one phrase: monthly counts, first use, variants, words used with it
    python term_timeline.py --file other.json "some phrase"

What it reports, and nothing more: counts, dates, first appearances, wording variants, and words that appear more often
in posts using the phrase than in the collection as a whole. It does not say what a phrase means or why it was used.
"""
import argparse, json, math, re, sys
from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).parent
DEFAULT = ROOT / 'data/real/q_archive/q_posts_all.json'
STOP = set('''a an the and or but if of to in on at by for with from as is are was were be been being it its this that these
those he she they we you i me my our your their his her them us not no do does did done have has had will would can could
should may might must shall what who whom which when where why how all any some more most other into over under than then
so just also only very s t q re'''.split())
URL = re.compile(r'https?://\S+')
SIGNOFF = re.compile(r'(?:^|\n)\s*Q\s*$')


def load(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    posts = []
    for p in data['posts'] if isinstance(data, dict) else data:
        stamp = p.get('time_est') or p.get('date')
        if not stamp:
            continue
        d = datetime.strptime(' '.join(stamp.split()[:3]), '%b %d %Y')
        text = SIGNOFF.sub('', p.get('text') or '')
        text = '\n'.join(l for l in text.splitlines()
                         if not re.match(r'^(?:>>\d+|Anonymous ID: .*|\w{3} \d+ \d{4} [\d:]+ \(EST\)|\S+\.(?:png|jpg|jpeg|gif|PNG|JPG|JPEG)⬇?)$', l.strip()))
        text = '\n'.join(l for l in text.splitlines() if not re.match(r'^(?:Q )?!?\S+ (?:ID: \S+ )?No\.\d+', l.strip()))
        links = URL.findall(text)
        text = URL.sub(' ', text)
        posts.append({'id': p.get('drop', p.get('id')), 'date': d, 'month': d.strftime('%Y-%m'), 'text': text, 'links': links,
                      'who': p.get('tripcode') or '(none)'})
    return sorted(posts, key=lambda p: (p['date'], p['id']))


def words(text):
    return re.findall(r"[a-z0-9]+(?:['’][a-z]+)?", text.lower().replace('’', "'"))


def recurring(posts, n_min=3, n_max=6, min_posts=8, min_months=4, top=40):
    """Phrases of 3-6 words used in at least `min_posts` posts across at least `min_months` months.
    Longer phrases absorb the shorter ones inside them when they have nearly the same posts."""
    where = defaultdict(set)
    for i, p in enumerate(posts):
        w = words(p['text'])
        seen = set()
        for n in range(n_min, n_max + 1):
            for k in range(len(w) - n + 1):
                g = tuple(w[k:k + n])
                if g[0] in STOP or g[-1] in STOP or g in seen:
                    continue
                seen.add(g)
                where[g].add(i)
    cands = {g: s for g, s in where.items() if len(s) >= min_posts and len({posts[i]['month'] for i in s}) >= min_months}
    keep = {}
    for g, s in sorted(cands.items(), key=lambda kv: -len(kv[0])):
        txt = ' '.join(g)
        if any(txt in ' '.join(h) and len(s) <= len(keep[h]) * 1.25 for h in keep):
            continue
        keep[g] = s
    rows = [(' '.join(g), len(s), len({posts[i]['month'] for i in s}), posts[min(s)]) for g, s in keep.items()]
    return sorted(rows, key=lambda r: -r[1])[:top]


def link_domains(posts, top=15):
    """Which sites the posts link to, how often, and over what span: where the chain of custody leads."""
    seen = defaultdict(list)
    for p in posts:
        for u in p['links']:
            d = re.sub(r'^(?:www\.|mobile\.|m\.)', '', re.sub(r'^https?://', '', u).split('/')[0].lower())
            seen[d].append(p)
    rows = sorted(seen.items(), key=lambda kv: -len(kv[1]))[:top]
    return [(d, len(ps), len({p['id'] for p in ps}), ps[0]['date'], ps[-1]['date']) for d, ps in rows]


def find(posts, phrase):
    pat = re.compile(r'\b' + r'\W+'.join(map(re.escape, phrase.lower().split())) + r'\b')
    return [p for p in posts if pat.search(p['text'].lower().replace('’', "'"))]


def variants(posts, phrase, min_ratio=0.75, top=8):
    """Wordings close to the phrase (same length +-1 word) that are not the phrase itself."""
    target = phrase.lower().split()
    n = len(target)
    found = Counter()
    for p in posts:
        w = words(p['text'])
        for m in (n - 1, n, n + 1):
            for k in range(max(len(w) - m + 1, 0)):
                g = w[k:k + m]
                if not g or g == target or SequenceMatcher(None, g, target).ratio() < min_ratio:
                    continue
                gs, ts = ' ' + ' '.join(g) + ' ', ' ' + ' '.join(target) + ' '
                if gs in ts or ts in gs:          # a piece of the phrase, or the phrase plus a neighbouring word
                    continue
                found[' '.join(g)] += 1
    return found.most_common(top)


def used_with(posts, hits, phrase='', top=12):
    """Words more frequent in posts using the phrase than in the collection (log-odds with a small prior)."""
    def counts(ps):
        c = Counter()
        for p in ps:
            c.update(set(w for w in words(p['text']) if w not in STOP and len(w) > 2 and not w.isdigit()))
        return c
    a, b = counts(hits), counts(posts)
    na, nb = len(hits), len(posts)
    own = set(words(phrase))
    score = {w: math.log((a[w] + .5) / (na - a[w] + .5)) - math.log((b[w] + .5) / (nb - b[w] + .5))
             for w in a if a[w] >= 3 and w not in own}
    return sorted(score.items(), key=lambda kv: -kv[1])[:top]


def timeline(posts, phrase):
    hits = find(posts, phrase)
    if not hits:
        print(f'"{phrase}" does not appear in this collection.')
        return
    months = [p['month'] for p in posts]
    span = sorted(set(months))
    per = Counter(p['month'] for p in hits)
    total = Counter(months)
    print(f'"{phrase}": {len(hits)} posts, {len(per)} of {len(span)} months, {hits[0]["date"]:%b %d %Y} to {hits[-1]["date"]:%b %d %Y}\n')
    print("  Month    uses / posts that month")
    top = max(per.values())
    first, last = datetime.strptime(min(per), '%Y-%m'), datetime.strptime(max(per), '%Y-%m')
    y, m, empty = first.year, first.month, []

    def flush():
        if len(empty) >= 3:
            print(f'  {empty[0]} to {empty[-1]}: no posts in collection ({len(empty)} months)')
        else:
            for e in empty:
                print(f'  {e}       -       no posts in collection')
        empty.clear()

    while (y, m) <= (last.year, last.month):
        key = f'{y}-{m:02d}'
        if key not in total:
            empty.append(key)
        else:
            flush()
            k = per.get(key, 0)
            print(f'  {key}  {k:>4} / {total[key]:<4} {k / total[key]:>4.0%}  ' + '█' * round(20 * k / top))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    flush()
    f = hits[0]
    pat = re.compile(r'\b' + r'\W+'.join(map(re.escape, phrase.lower().split())) + r'\b')
    excerpt = next((l for l in f['text'].splitlines() if pat.search(l.lower().replace('’', "'"))), f['text'][:160])
    print(f'\n  First appearance: #{f["id"]}, {f["date"]:%b %d %Y} ({f["who"]}): "{excerpt.strip()[:160]}"')
    print(f'  Identifiers using it: ' + ', '.join(f'{w} {c}' for w, c in Counter(p['who'] for p in hits).most_common()))
    v = variants(posts, phrase)
    if v:
        print('  Close wordings: ' + '; '.join(f'"{t}" ({c})' for t, c in v))
    else:
        print('  Close wordings: none found')
    print('  Words used more often alongside it than across the collection: ' + ', '.join(w for w, _ in used_with(posts, hits, phrase)))


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument('phrase', nargs='?')
    ap.add_argument('--file', default=str(DEFAULT))
    a = ap.parse_args(argv)
    if not Path(a.file).exists():
        print(f'No collection at {a.file}.')
        return 0
    posts = load(a.file)
    print(f'{len(posts)} dated posts, {posts[0]["date"]:%b %Y} to {posts[-1]["date"]:%b %Y}\n')
    if a.phrase:
        timeline(posts, a.phrase)
    else:
        print('  Recurring phrases (3-6 words, 8+ posts, 4+ months)\n  posts months  first used      phrase')
        for txt, n, m, first in recurring(posts):
            print(f'  {n:>5} {m:>6}  #{first["id"]:<5} {first["date"]:%b %Y}  {txt}')
        print('\n  Linked sites\n  links  posts  first     last      site')
        for d, n, k, f, l in link_domains(posts):
            print(f'  {n:>5} {k:>6}  {f:%b %Y}  {l:%b %Y}  {d}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

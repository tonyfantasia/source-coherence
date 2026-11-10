"""Show what a reader would see for one article checked against the source transcript.

Usage:  python demo.py                 (built-in sample article)
        python demo.py article.txt     (first line = headline, the rest = body)
        add --how to show how each quote was matched (a word count, shown only on request)
"""
import json, sys
from pathlib import Path
from coherence.model import Piece, source_from_dict
from coherence.pipeline import analyze
from coherence.claims import sort_article
from coherence import checklist

ROOT = Path(__file__).parent
SAMPLE = ('Alvarez: “The county will expand the senior transit program next year.”',
          '“We are cutting library hours this year,” Alvarez said at Thursday’s session. '
          'Chen said, “The general fund is projected at 84 million dollars.” '
          'Brooks said, “Response times in the north district averaged 9 minutes last year.” '
          'Chen said, “The county will sell the fairgrounds property next year.”')

source = source_from_dict(json.loads((ROOT / 'data/sources/ridgeline_budget_session.json').read_text(encoding='utf-8')))
args = [a for a in sys.argv[1:] if a != '--how']
show_how = '--how' in sys.argv
if args:
    lines = Path(args[0]).read_text(encoding='utf-8').splitlines()
    headline, body = lines[0], ' '.join(lines[1:])
else:
    headline, body = SAMPLE

results = analyze(Piece('DEMO', headline, body), source)
traced = [r for r in results if r['traced']]
print(f'Source: {source.event}, {source.place}, {source.time}')
print(f'Traced: {len(traced)} of {len(results)} quotes\n')
for r in results:
    u, al = r['unit'], r['alignment']
    print(f'[{r["label"]}]  ({u.position}, credited to {u.attributed_to})')
    print(f'  As it appeared:          “{u.text}”')
    if al.source_passage:
        tag = 'Closest related passage:' if al.status == 'related_passage' else 'What the source says:'
        print(f'  {tag:<25}“{al.source_passage}”')
    for o in r['observations']:
        print(f'  - {o}')
    if show_how and r.get('how_matched'):
        print(f'  How this was matched: {r["how_matched"]}')
    for q in r['questions']:
        print(f'  ? {q["question"]}  [{" / ".join(q["answers"])}]')
    print()

print('Reader checklist: basic standards for public information')
print('(How the document handles its information. A mark never says whether a claim is true.)')
print(checklist.render(checklist.evaluate(results, sort_article(body)), show_how_matched=show_how))

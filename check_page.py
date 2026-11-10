"""Check a saved web page (File > Save as, HTML): claims, quotes and the reader checklist.

Usage:  python check_page.py page.html                 (claims and checklist; quote items need a source)
        python check_page.py page.html source.json     (also checks the quotes against a source transcript)
        add --how to show how each quote was matched (a word count, shown only on request)
        add --text to write the article as plain text next to the page (headline on line 1), for labeling
"""
import json
import sys
from pathlib import Path

from coherence import checklist
from coherence.claims import sort_article
from coherence.extract import extract_units
from coherence.model import Piece, source_from_dict
from coherence.page import read_html, to_text
from coherence.pipeline import analyze

args = [a for a in sys.argv[1:] if not a.startswith('--')]
if not args:
    sys.exit(__doc__)
html_path = Path(args[0])
if args[0].lower().startswith(('http://', 'https://')) or '://' in args[0]:
    sys.exit('check_page.py reads a page saved on this computer, not a web address. In the browser, open the article, '
             'choose Save as (Ctrl+S), "Webpage, HTML only", then run:\n  python check_page.py "path\\to\\saved page.html"')
if not html_path.is_file():
    sys.exit(f'No saved page at "{html_path}". Give the path to a saved .html file, in quotes if the name has spaces, '
             f'for example:\n  python check_page.py "data\\real\\sources\\<saved page>.html"')
page = read_html(html_path.read_text(encoding='utf-8', errors='replace'))
piece = Piece(html_path.stem, page['headline'], page['body'], published=page['published'][:10])

print(page['headline'])
print(f'By {", ".join(page["authors"]) or "(no byline shown)"} | published {page["published"][:10] or "(no date shown)"}'
      f' | {page["url"] or "(no address shown)"}')
if '--text' in sys.argv:
    out = html_path.with_suffix('.txt')
    out.write_text(to_text(page), encoding='utf-8')
    print(f'Article text written to {out}')

results = None
if len(args) > 1:
    source = source_from_dict(json.loads(Path(args[1]).read_text(encoding='utf-8')))
    results = analyze(piece, source)
rows = sort_article(page['body'], page['published'][:10])
panel = checklist.evaluate(results, rows, spec=None, units=None if results else extract_units(piece), page=page)
print('\nReader checklist: basic standards for public information')
print('(How the document handles its information. A mark never says whether a claim is true.)')
print(checklist.render(panel, show_how_matched='--how' in sys.argv))

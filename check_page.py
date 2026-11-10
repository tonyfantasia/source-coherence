r"""Check a saved web page (File > Save as, HTML): claims, quotes and the reader checklist.

Usage:  python check_page.py page.html                 (claims and checklist; quote items need a source)
        python check_page.py "data\real\sources\Murphy*"  (a wildcard picks the one saved page that matches;
                                                       use it when the name has curly quotes)
        python check_page.py page.html source.json     (also checks the quotes against a source transcript)
        add --how to show how each quote was matched (a word count, shown only on request)
        add --text to write the article as plain text next to the page (headline on line 1), for labeling
        add --view to write a readable copy next to the page (<name>.reader.html) and stop; open it in a browser
"""
import json
import sys
from pathlib import Path

from coherence import checklist
from coherence.claims import sort_article
from coherence.extract import extract_units
from coherence.model import Piece, source_from_dict
from coherence.neutrality import violations
from coherence.page import read_html, to_text, to_reader_html
from coherence.pipeline import analyze

args = [a for a in sys.argv[1:] if not a.startswith('--')]
if not args:
    sys.exit(__doc__)
html_path = Path(args[0])
if args[0].lower().startswith(('http://', 'https://')) or '://' in args[0]:
    sys.exit('check_page.py reads a page saved on this computer, not a web address. In the browser, open the article, '
             'choose Save as (Ctrl+S), "Webpage, HTML only", then run:\n  python check_page.py "path\\to\\saved page.html"')
if not html_path.is_file() and any(c in args[0] for c in '*?'):
    found = sorted(p for p in html_path.parent.glob(html_path.name) if p.suffix.lower() in ('.html', '.htm')
                   and not p.name.endswith('.reader.html'))
    if len(found) == 1:
        html_path = found[0]
    elif found:
        sys.exit('More than one saved page matches; make the name more specific:\n' + '\n'.join(f'  {p.name}' for p in found))
if not html_path.is_file():
    if not any(c in args[0] for c in '*?'):
        print('Tip: names with curly quotes (\u201c \u201d \u2019) end the path early in PowerShell. Use a wildcard instead, '
              'for example:\n  python check_page.py "data\\real\\sources\\Murphy*" --view\n')
    sys.exit(f'No saved page at "{html_path}". Give the path to a saved .html file, in quotes if the name has spaces, '
             f'for example:\n  python check_page.py "data\\real\\sources\\<saved page>.html"')
page = read_html(html_path.read_text(encoding='utf-8', errors='replace'))
piece = Piece(html_path.stem, page['headline'], page['body'], published=page['published'][:10])

print(page['headline'])
print(f'By {", ".join(page["authors"]) or "(no byline shown)"} | published {page["published"][:10] or "(no date shown)"}'
      f' | {page["url"] or "(no address shown)"}')
if '--view' in sys.argv:
    out = html_path.with_name(html_path.stem + '.reader.html')
    out.write_text(to_reader_html(page), encoding='utf-8')
    sys.exit(f'Reader view written to {out}\nOpen it in a browser (double-click the file).')
if page['captions']:
    print(f'Captions are read as marked lines ([caption]).')
if '--text' in sys.argv:
    out = html_path.with_suffix('.txt')
    out.write_text(to_text(page), encoding='utf-8')
    print(f'Article text written to {out}')

GROUPS = [('identified', 'Credited to a source a reader can find'),
          ('unidentified', 'Credited, but to a source the article does not name or make findable'),
          ('none', 'Claims in the author\u2019s own voice, with no source in the sentence')]


def from_caption(text):
    return any(text.strip() and text.strip() in c for c in page.get('captions', []))


def show_claims(rows):
    print('\nSentences, sorted by where they come from')
    print('(Sorting describes the article. A claim with no source is not thereby doubtful.)')
    for g, title in GROUPS:
        mine = [r for r in rows if r['group'] == g]
        if not mine:
            continue
        print(f'\n  {title}:')
        for r in mine:
            print(f'    "{r["text"]}"' + ('   [caption]' if from_caption(r['text']) else ''))
            who, level = r.get('credited_to'), r.get('credit_level') or ''
            if who and g == 'identified' and not level.startswith('linked'):   # links explain themselves below
                print(f'        credited to {who}' + (f' (inferred)' if level == 'inferred' else ''))
            for k in ('linked', 'basis', 'continuation', 'forward', 'intent'):
                if r.get(k) and not (k == 'basis' and r.get('linked') and r['basis'] == r['linked']):
                    print(f'        {r[k]}')


def show_quotes(results, units, show_how):
    print('\nDirect quotes')
    if results is None:
        if not units:
            print('  The article contains no direct quotes.')
        for u in units:
            who = u.attributed_to or 'no speaker found'
            print(f'  "{u.text}"  ({u.kind}, {who}' + (f', {u.credit_level}' if u.attributed_to and u.credit_level else '')
                  + ')' + ('   [caption]' if from_caption(u.text) else ''))
        if units:
            print('  (Give a source file to check these words against what was said.)')
        return
    for r in results:
        u, al = r['unit'], r['alignment']
        print(f'  [{r["label"]}]  ({u.position}, credited to {u.attributed_to})' + ('   [caption]' if from_caption(u.text) else ''))
        print(f'    As it appeared:  "{u.text}"')
        if al.source_passage:
            print(f'    Source passage:  "{al.source_passage}"')
        for o in r['observations']:
            print(f'    - {o}')
        if show_how and r.get('how_matched'):
            print(f'    How this was matched: {r["how_matched"]}')


results = None
if len(args) > 1:
    source = source_from_dict(json.loads(Path(args[1]).read_text(encoding='utf-8')))
    results = analyze(piece, source)
rows = sort_article(page['body'], page['published'][:10])
units = extract_units(piece)
show_claims(rows)
show_quotes(results, [u for u in units if not (u.kind == 'term' and not u.attributed_to)], '--how' in sys.argv)
panel = checklist.evaluate(results, rows, spec=None, units=None if results else units, page=page)
print('\nReader checklist: basic standards for public information')
print('(How the document handles its information. A mark never says whether a claim is true.)')
print(checklist.render(panel, show_how_matched='--how' in sys.argv))
hits = violations(checklist.tool_text(panel))
if hits:                                                  # a defect in the tool's own wording, never in the article's
    print(f'\n[tool wording check] verdict or motive words in the tool\u2019s own text: {", ".join(hits)}')

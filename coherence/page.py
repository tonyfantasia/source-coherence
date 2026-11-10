"""Read a saved web page (File > Save as, HTML) into the article and the facts the page states about itself.

Why: pasted text loses the body links, the byline, the dates and the page's own structured description, and picks up
page furniture (menus, related-story boxes, captions). A saved page keeps all of it. Standard library only.

  read_html(text) -> {
      'headline':  the article's headline (structured data, then <h1>, then og:title)
      'body':      article paragraphs and subheadings, one per line, links kept as [words](url)
      'url':       the page's own address (canonical link, then og:url)
      'published', 'modified':  dates the page states (structured data, then article: meta tags)
      'authors':   names in the byline the page states
      'type':      the page's own type (NewsArticle, OpinionNewsArticle, ...), '' if not stated
      'section':   the page's own section, '' if not stated
      'structured_metadata': True when the page carries schema.org article data (JSON-LD)
      'corrections': correction or update notices found in the article
      'captions':  photo and video captions, also in the body as their own lines (marked as captions when shown)
  }

The body is found without site-specific rules: the deepest part of the page that holds most (75%) of the page's
paragraph text. Inside it, paragraphs, subheadings, list items and captions are kept in order (captions marked, Nov 10 2026);
images, photo credits, asides, forms, navigation and related-story or newsletter blocks are left out. Nothing is inferred: every field is what the page says.
"""
import json
import re
from html.parser import HTMLParser
from urllib.parse import urljoin

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
SKIP = {'script', 'style', 'noscript', 'template', 'svg', 'figure', 'aside', 'nav', 'form', 'button',
        'iframe', 'footer', 'header', 'select', 'video', 'audio', 'picture'}
# Furniture words, matched as whole words inside class and id names (with plural or -ed endings), so a paywall
# marker such as "subscriber-premium" on the article body is not read as a "subscribe" box (found Nov 10 2026).
FURNITURE = re.compile(r'(?<![a-z])(?:related|recommend|recommended|recommendations?|more-on|more-stories|also-read|'
                       r'newsletter|promo|advert|advertisement|ad-slot|sponsor|sponsored|signup|sign-up|subscribe|'
                       r'share|sharing|social|recirc|read-more|readmore|most-read|outbrain|taboola|byline|caption|'
                       r'credit|tags?|author|authors|writer|author-bio|author-box|screen-reader|sr-only|visually-hidden)s?(?![a-z])', re.I)
BLOCKS = {'p', 'h2', 'h3', 'h4', 'li', 'blockquote'}
ARTICLE_TYPES = re.compile(r'Article|Report|Posting|Opinion|Review|Analysis', re.I)
CORRECTION = re.compile(r'^(?:correction|clarification|update|editor[’\']?s note|this (?:story|article) (?:has been|was) '
                        r'(?:updated|corrected))\b', re.I)


class _Node:
    __slots__ = ('tag', 'attrs', 'kids', 'parent')

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, dict(attrs), [], parent


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = _Node('root', {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = _Node(tag, attrs, self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(_Node(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        c = self.cur
        while c is not None and c.tag != tag:
            c = c.parent
        if c is not None and c.parent is not None:
            self.cur = c.parent

    def handle_data(self, data):
        self.cur.kids.append(data)


def _walk(n):
    yield n
    for k in n.kids:
        if not isinstance(k, str):
            yield from _walk(k)


def _plain(n):
    if isinstance(n, str):
        return n
    if n.tag in ('script', 'style', 'noscript', 'template', 'svg'):
        return ''
    return ''.join(_plain(k) for k in n.kids)


def _squash(t):
    return re.sub(r'\s+', ' ', t).strip()


def _is_furniture(n):
    if n.tag in SKIP:
        return True
    marks = ' '.join(str(n.attrs.get(k) or '') for k in ('class', 'id', 'data-component', 'role', 'aria-label'))
    # modifier names describe the element, they do not name it: "has-fixed-share" is a body that has a share bar
    marks = ' '.join(t for t in marks.split() if not re.match(r'(?:has|with|no|is)-', t, re.I))
    return bool(marks and FURNITURE.search(marks))


def _tokens(n):
    return [t.lower() for t in re.split(r'[\s_\-]+', str(n.attrs.get('class') or '')) if t]


def _is_caption(n, container=None):
    """A caption is read as a marked line (decided Nov 10 2026): a <figcaption>, an element named as a caption, or a
    video's title inside the article. Photo credits alone ("Robin Buckson/Pool/AP") are not captions."""
    toks = _tokens(n)
    if 'credit' in toks or 'credits' in toks:
        return False
    if n.tag == 'figcaption' or 'caption' in toks:
        return True
    if 'headline' in toks:
        for a in _ancestors(n):
            if a is container:
                break
            if 'video' in _tokens(a):
                return True
    return False


def _caption_text(n, base=''):
    parts = []
    for k in n.kids:
        if isinstance(k, str):
            parts.append(k)
        elif not ({'credit', 'credits'} & set(_tokens(k))) and k.tag not in ('script', 'style', 'button', 'svg'):
            parts.append(_caption_text(k, base) if k.tag != 'a' else _with_links(k, base))
    return ''.join(parts)


def _with_links(n, base=''):
    """Text of a block with each link written as [words](url), the form the claim and quote layers read. Links written
    relative to the site ("/news/2026/11/6/...") are completed with the page's own address."""
    if isinstance(n, str):
        return n
    if n.tag in ('script', 'style', 'noscript', 'template', 'svg') or (n.tag != 'a' and _is_furniture(n)):
        return ''
    inner = ''.join(_with_links(k, base) for k in n.kids)
    href = (n.attrs.get('href') or '').strip()
    if href and base and not href.startswith(('http', '#', 'mailto:', 'javascript:', 'tel:')):
        href = urljoin(base, href)
    if n.tag == 'a' and href.startswith('http') and _squash(inner):
        words = _squash(inner)
        lead, trail = inner[:len(inner) - len(inner.lstrip())], inner[len(inner.rstrip()):]
        return f'{lead}[{words}]({href}){trail}'
    if n.tag == 'br':
        return ' '
    return inner


def _body_root(root):
    paras = [n for n in _walk(root) if n.tag == 'p' and len(_squash(_plain(n))) > 40
             and not any(_is_furniture(a) for a in _ancestors(n))]
    total = sum(len(_squash(_plain(p))) for p in paras)
    if not total:
        return None
    held = {}
    for p in paras:
        size = len(_squash(_plain(p)))
        for a in _ancestors(p):
            held.setdefault(id(a), [a, 0])[1] += size
    best, best_depth = None, -1
    for a, size in held.values():
        if size >= 0.75 * total:
            d = sum(1 for _ in _ancestors(a))
            if d > best_depth:
                best, best_depth = a, d
    return best


def _ancestors(n):
    a = n.parent
    while a is not None:
        yield a
        a = a.parent


def _blocks(container, base=''):
    """Paragraphs, subheadings, list items and captions inside the body, in reading order, furniture left out."""
    out = []

    def visit(n):
        for k in n.kids:
            if isinstance(k, str):
                continue
            if _is_caption(k, container):
                t = _squash(_caption_text(k, base))
                if t:
                    out.append(('caption', t))
                continue
            if k.tag == 'figure':                       # a figure's image is skipped; its caption is read
                visit(k)
                continue
            if _is_furniture(k):
                continue
            if k.tag in BLOCKS and not any(x.tag in BLOCKS for x in _walk(k) if x is not k and x.tag in ('p', 'li')):
                t = _squash(_with_links(k, base))
                if t:
                    out.append((k.tag, t))
            else:
                visit(k)
    visit(container)
    return out


def _lead_captions(root, container, base=''):
    """Captions of the lead image, printed between the headline and the body (MLive: "U.S. Senate candidates Democrat
    Abdul El-Sayed, left, ..."). Read as marked lines, like captions in the body."""
    h1 = next((n for n in _walk(root) if n.tag == 'h1'), None)
    if h1 is None or container is None:
        return []
    order = {id(n): i for i, n in enumerate(_walk(root))}
    start, end = order[id(h1)], order[id(container)]
    out = []
    for n in _walk(root):
        if start < order[id(n)] < end and _is_caption(n) and not any(_is_caption(a) for a in _ancestors(n)):
            t = _squash(_caption_text(n, base))
            if t:
                out.append(t)
    return out


def _standfirst(root, container):
    """The summary line printed under the headline (the standfirst or dek), when it sits outside the body: a paragraph
    inside the same <header> element as the page's <h1>. It is the author's text, so it is read with the article.
    Without a <header> nothing is added: the block around a headline often holds author bios and share links
    (found Nov 10 2026)."""
    h1 = next((n for n in _walk(root) if n.tag == 'h1'), None)
    if h1 is None:
        return []
    block = next((a for a in list(_ancestors(h1))[:3] if a.tag == 'header'), None)
    if block is None or (container is not None and any(x is block for x in _ancestors(container))):
        return []
    inside = set()
    for n in _walk(block):
        if n is not block and _is_furniture(n):
            inside.update(id(x) for x in _walk(n))
    return [_squash(_plain(n)) for n in _walk(block)
            if n.tag == 'p' and id(n) not in inside and len(_squash(_plain(n))) > 40]


def _structured(root):
    """schema.org article data from the page's JSON-LD, if any."""
    for n in _walk(root):
        if n.tag == 'script' and (n.attrs.get('type') or '').lower() == 'application/ld+json':
            try:
                data = json.loads(''.join(k for k in n.kids if isinstance(k, str)))
            except (ValueError, TypeError):
                continue
            items = data if isinstance(data, list) else data.get('@graph', [data]) if isinstance(data, dict) else []
            for it in items:
                if isinstance(it, dict) and ARTICLE_TYPES.search(str(it.get('@type', ''))):
                    return it
    return {}


def _names(author):
    if not author:
        return []
    if isinstance(author, (str, dict)):
        author = [author]
    names = []
    for a in author:
        name = a.get('name', '') if isinstance(a, dict) else str(a)
        name = _squash(name.split('|')[0])                 # "Matthew Miller | mmiller@mlive.com": the name only
        if name and name not in names:
            names.append(name)
    return names


def read_html(text):
    root = _Builder()
    root.feed(text)
    root = root.root
    meta, canonical, h1 = {}, '', ''
    for n in _walk(root):
        if n.tag == 'meta':
            k = n.attrs.get('property') or n.attrs.get('name') or n.attrs.get('itemprop')
            if k and n.attrs.get('content'):
                meta.setdefault(k.lower(), n.attrs['content'])
        elif n.tag == 'link' and 'canonical' in (n.attrs.get('rel') or '').lower():
            canonical = canonical or n.attrs.get('href', '')
        elif n.tag == 'h1' and not h1:
            h1 = _squash(_plain(n))
    ld = _structured(root)
    base = canonical or meta.get('og:url', '')
    container = _body_root(root)
    blocks = [('p', t) for t in _standfirst(root, container)]
    blocks += [('caption', t) for t in _lead_captions(root, container, base)]
    blocks += _blocks(container, base) if container is not None else []
    lines, corrections, captions = [], [], []
    for tag, t in blocks:
        if tag == 'caption':
            if t in captions:
                continue                                 # the same caption repeated (a video title and its overlay)
            captions.append(t)
        elif CORRECTION.match(t):
            corrections.append(t)
        lines.append(t)
    authors = _names(ld.get('author')) or _names(meta.get('article:author') or meta.get('author', '').split(','))
    t = ld.get('@type', '')
    return {
        'headline': _squash(str(ld.get('headline') or '')) or h1 or _squash(meta.get('og:title', '')),
        'body': '\n'.join(lines),
        'url': canonical or meta.get('og:url', ''),
        'published': str(ld.get('datePublished') or meta.get('article:published_time', '')),
        'modified': str(ld.get('dateModified') or meta.get('article:modified_time', '')),
        'authors': authors,
        'type': ' '.join(t) if isinstance(t, list) else str(t),
        'section': str(ld.get('articleSection') or meta.get('article:section', '')),
        'structured_metadata': bool(ld),
        'corrections': corrections,
        'captions': captions,
    }


def to_text(page):
    """The plain-text form the rest of the engine reads: headline on line 1, one paragraph per line."""
    return page['headline'] + '\n' + page['body'] + '\n'


def to_reader_html(page):
    """A plain, readable copy of the article for a person to read or label from: headline, byline, dates, address,
    paragraphs in order, captions marked, links kept. Built only from what read_html found, so it shows exactly the
    text the tool reads."""
    from html import escape

    def para(t):
        out, last = [], 0
        for m in re.finditer(r'\[([^\]]+)\]\((https?://[^)\s]+)\)', t):
            out.append(escape(t[last:m.start()]))
            out.append(f'<a href="{escape(m.group(2))}">{escape(m.group(1))}</a>')
            last = m.end()
        return ''.join(out) + escape(t[last:])

    caps = set(page.get('captions') or [])
    rows = []
    for n, line in enumerate(page['body'].splitlines(), 1):
        if line in caps:
            rows.append(f'<p class="cap"><span class="tag">caption</span> {para(line)}<span class="n">{n}</span></p>')
        elif len(line.split()) <= 8 and not re.search(r'[.!?\u201d"]$', line):
            rows.append(f'<h2>{para(line)}<span class="n">{n}</span></h2>')
        else:
            rows.append(f'<p>{para(line)}<span class="n">{n}</span></p>')
    meta = ' &middot; '.join(escape(x) for x in (', '.join(page.get('authors') or []) or 'no byline shown',
                                                 (page.get('published') or '')[:10] or 'no date shown'))
    url = escape(page.get('url') or '')
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{escape(page['headline'])} (reader view)</title>
<style>
body{{font:17px/1.6 Georgia,serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#222;background:#fdfdfb}}
h1{{font-size:1.7rem;line-height:1.25;margin:.2rem 0 .5rem}} h2{{font:600 1.05rem system-ui,sans-serif;margin:1.8rem 0 .4rem}}
.meta{{font:14px system-ui,sans-serif;color:#555;margin-bottom:1.5rem}} .meta a{{color:#555;word-break:break-all}}
p{{margin:.8rem 0;position:relative}} .cap{{font:italic 15px Georgia,serif;color:#555;border-left:3px solid #ccc;padding-left:.7rem}}
.tag{{font:600 11px system-ui,sans-serif;text-transform:uppercase;letter-spacing:.05em;color:#777;font-style:normal}}
.n{{position:absolute;left:-2.6rem;top:.15rem;font:12px system-ui,sans-serif;color:#aaa}} a{{color:#1a4f8b}}
.note{{font:13px system-ui,sans-serif;color:#777;border-top:1px solid #ddd;margin-top:2.5rem;padding-top:.8rem}}
</style></head><body>
<h1>{escape(page['headline'])}</h1>
<div class="meta">{meta}<br><a href="{url}">{url}</a></div>
{chr(10).join(rows)}
<p class="note">Reader view made by the Source Coherence Evaluator from a saved page: the text the tool reads, with page
furniture left out. Line numbers match the article text file (headline on line 1, so body line n is file line n+1).</p>
</body></html>
"""

"""Layer 1: find the quotes in a news item and who each is credited to.

Handles the conventions of real reporting, not just tidy one-line quotes:
  - paragraph-aware pairing of quote marks, straight (") or curly (“ ”)
  - multi-paragraph quotes: a paragraph that ends inside a quote, followed by a paragraph that opens with a quote
    mark, continues the same quote (the closing mark appears only at the very end)
  - attribution by name ("Copeland said", "said Copeland", "Copeland added"), by pronoun ("he said", resolved to the
    last named speaker), or by continuation (a quote paragraph with no attribution, directly after another quote,
    keeps that speaker, as readers infer)
  - fragment quotes: a few quoted words inside the reporter's own sentence
  - quoted subheadings ('Making the film was cathartic')
  - words marked as removed with an ellipsis (... or …)
  - picture captions and credits pasted in with the text are skipped: body paragraphs end in sentence punctuation
    or a closing quote mark; caption lines usually do not
"""
import re
from .model import Unit, Piece

SPEECH = r'(?:said|says|added|adds|told|tells|explained|recalled|described|wrote|writes|posted|asked|continued|noted|warned|insisted|argued|claimed|stated)'
NAME = r"((?:[A-Z][\w\-’']+)(?:\s+[A-Z][\w\-’']+)*)"
DQ_OPEN, DQ_CLOSE, DQ_BOTH = '“', '”', '"'
ELLIPSIS = re.compile(r'\.\.\.|…')
END_OK = tuple('.!?"”’)') + ("'",)
NOT_NAMES = {'However', 'But', 'And', 'Then', 'Now', 'He', 'She', 'They', 'It', 'This', 'That', 'The', 'A', 'An', 'In', 'At',
             'On', 'As', 'When', 'While', 'Later', 'Earlier', 'Unfortunately', 'Even', 'Although', 'Follow'}


def _clean_name(raw):
    """'Later, Tristan Copeland' -> 'Tristan Copeland'; reject sentence-initial words that are not names."""
    if not raw:
        return None
    words = [w for w in raw.split() if w not in NOT_NAMES]
    return ' '.join(words) if words else None


def _cue_after(text):
    """Attribution in the text right after a quote. Returns (kind, name)."""
    t = text.lstrip(' ,')
    m = re.match(r'(he|she|they)\s+' + SPEECH + r'\b', t, re.I)
    if m:
        return 'pronoun', None
    m = re.match(r'(one|an?|the)\s+([a-z]+(?:\s+[a-z]+)?)\s+' + SPEECH + r'\b', t)
    if m:
        return 'name', f'{m.group(1)} {m.group(2)}'
    m = re.match(SPEECH + r'\s+' + NAME, t)
    if m and _clean_name(m.group(1)):
        return 'name', _clean_name(m.group(1))
    m = re.match(NAME + r'\s+' + SPEECH + r'\b', t)
    if m and _clean_name(m.group(1)):
        return 'name', _clean_name(m.group(1))
    return None, None


def _cue_before(text):
    """Attribution in the reporter's words before a quote in the same sentence: 'Copeland described it as a ...'."""
    sentence = re.split(r'(?<=[.!?])\s+', text.strip())[-1] if text.strip() else ''
    m = re.search(NAME + r'\s+' + SPEECH + r'\b[^.!?]*$', sentence)
    if m and _clean_name(m.group(1)):
        return 'name', _clean_name(m.group(1))
    m = re.search(r'\b(he|she|they)\s+' + SPEECH + r'\b[^.!?]*$', sentence, re.I)
    if m:
        return 'pronoun', None
    return None, None


def _paragraphs(body):
    paras = [p.strip() for p in body.split('\n') if p.strip()]
    return paras


def _is_subheading(p):
    words = p.split()
    return len(words) <= 12 and p[:1] in ("'", '‘') and p[-1:] in ("'", '’') and '"' not in p


def _is_body(p):
    return p.endswith(END_OK) or any(c in p for c in (DQ_BOTH, DQ_OPEN, DQ_CLOSE))


def _scan(paras):
    """Pair double quote marks across paragraphs. Returns quotes as lists of (para_index, start, end) spans."""
    quotes, cur, in_q = [], None, False
    for pi, p in enumerate(paras):
        i0 = 0
        if in_q:                                        # quote left open at the end of the previous paragraph
            if p[:1] in (DQ_BOTH, DQ_OPEN):              # convention: continuation paragraph re-opens with a mark
                i0 = 1
            else:                                       # no re-open mark: the quote ended with that paragraph
                quotes.append(cur); cur, in_q = None, False
        start = i0 if in_q else None
        for i in range(i0, len(p)):
            c = p[i]
            if c not in (DQ_BOTH, DQ_OPEN, DQ_CLOSE):
                continue
            if not in_q and c in (DQ_BOTH, DQ_OPEN):
                in_q, start, cur = True, i + 1, []
            elif in_q and c in (DQ_BOTH, DQ_CLOSE):
                cur.append((pi, start, i)); quotes.append(cur); cur, in_q, start = None, False, None
        if in_q:
            cur.append((pi, start, len(p)))
    if in_q and cur:
        quotes.append(cur)
    return quotes


def extract_units(piece: Piece):
    units, last_speaker, last_quote_para = [], None, None

    def add(text, who, cue, pos, kind, span, nparas):
        text = re.sub(r'\s+', ' ', text).strip().rstrip(',').strip()
        if len(text) < 2:
            return
        units.append(Unit(unit_id=f'{piece.piece_id}-U{len(units) + 1}', piece_id=piece.piece_id, text=text,
                          attributed_to=who, position=pos, char_span=span, kind=kind,
                          has_ellipsis=bool(ELLIPSIS.search(text)), paragraphs=nparas, attribution_cue=cue))

    # headline: 'Name: "quote"' or a quote anywhere in it
    for m in re.finditer(r'[“"‘]([^”"’]{2,}?)[”"’]', piece.headline or ''):
        hm = re.search(NAME + r':\s*$', piece.headline[:m.start()])
        who = _clean_name(hm.group(1)) if hm else None
        add(m.group(1), who, 'name' if who else None, 'headline', 'full', None, 1)
        last_speaker = who or last_speaker

    all_paras = _paragraphs(piece.body or '')
    paras, keep_idx = [], []
    for p in all_paras:
        if _is_subheading(p):
            paras.append(p); keep_idx.append('sub')
        elif _is_body(p):
            paras.append(p); keep_idx.append('body')

    # quoted subheadings are found first so they keep their place in reading order
    quotes = _scan([p if k == 'body' else '' for p, k in zip(paras, keep_idx)])
    items = [('sub', pi) for pi, k in enumerate(keep_idx) if k == 'sub'] + [('q', q) for q in quotes]
    items.sort(key=lambda it: it[1] if it[0] == 'sub' else it[1][0][0] + it[1][0][1] / 1e6)

    for kind_, item in items:
        if kind_ == 'sub':
            p = paras[item]
            add(p.strip("'‘’ "), None, 'implied', 'subheading', 'subheading', None, 1)
            last_quote_para = None                     # a section break ends any run of quotes
            continue
        spans = item
        (p0, s0, _), (p1, _, e1) = spans[0], spans[-1]
        text = ' '.join(paras[pi][s:e] for pi, s, e in spans)
        prev_close = max([u.char_span[1] for u in units if u.char_span and u.char_span[0] == p0] or [-1])
        before = paras[p0][prev_close + 1:max(s0 - 1, 0)] if s0 > 0 else ''
        nm = re.compile('[' + DQ_BOTH + DQ_OPEN + ']').search(paras[p1], e1 + 1)
        after = paras[p1][e1 + 1: nm.start() if nm else len(paras[p1])]

        cue, who = _cue_after(after)
        if not cue:
            cue, who = _cue_before(before)
        if cue == 'pronoun':
            who = last_speaker
        if not cue and not before.strip() and last_quote_para is not None and p0 - last_quote_para <= 1:
            cue, who = 'continuation', last_speaker
        if who and cue in ('name',):
            last_speaker = who

        fragment = bool(before.strip()) and not before.rstrip().endswith((':', '.', '!', '?')) and not text.rstrip().endswith(('.', '!', '?', ','))
        pos = 'lede' if p0 == 0 and s0 <= 1 else 'body'
        add(text, who, cue, pos, 'fragment' if fragment else 'full', (p1, e1), len({pi for pi, _, _ in spans}))
        last_quote_para = p1
    return units

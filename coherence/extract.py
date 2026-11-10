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

SPEECH = (r'(?:said|says|added|adds|told|tells|explained|recalled|described|wrote|writes|posted|asked|asks|continued|noted|'
          r'warned|insisted|argued|claimed|stated|responded|responds|replied|replies|written)')
ADV = r"(?:[a-z]+\s+){0,2}?"                  # up to two words between speaker and verb: 'he also said', 'Rogers has noted'
NAME = r"((?:[A-Z][\w\-’']+)(?:\s+[A-Z][\w\-’']+)*)"
DQ_OPEN, DQ_CLOSE, DQ_BOTH = '“', '”', '"'
DQ_SPAN = re.compile(r'[“"][^”"]*[”"]?')
ELLIPSIS = re.compile(r'\.\.\.|…')
END_OK = tuple('.!?"”’)') + ("'",)
NOT_NAMES = {'However', 'But', 'And', 'Then', 'Now', 'He', 'She', 'They', 'It', 'This', 'That', 'The', 'A', 'An', 'In', 'At',
             'On', 'As', 'When', 'While', 'Later', 'Earlier', 'Unfortunately', 'Even', 'Although', 'Follow', 'If', 'So', 'Yet',
             # generic groups are not named speakers
             'Critics', 'Officials', 'Experts', 'Analysts', 'Observers', 'Residents', 'Supporters', 'Opponents', 'Others',
             'Some', 'Many', 'Several', 'People', 'Republicans', 'Democrats', 'Activists', 'Advocates', 'Sources', 'Reports',
             'Independents', 'Liberals', 'Conservatives', 'Progressives', 'Moderates', 'Americans', 'Voters', 'Respondents',
             'More', 'Most', 'Half', 'Fewer', 'Less', 'Nearly', 'Almost', 'About', 'Just', 'Only', 'All', 'Few',
             # words that open sentences but never name a person (held-out test 4: "Those actions include ...")
             'Those', 'These', 'Both', 'Each', 'Such', 'Every', 'Another', 'Other', 'Much', 'Neither', 'Either', 'Here',
             'There', 'Nowhere', 'Basically', 'Clearly', 'Still', 'Instead', 'Also', 'What', 'Why', 'How', 'Where', 'Who',
             'Which', 'To', 'For', 'From', 'By', 'With', 'Without', 'After', 'Before', 'Since', 'Until', 'We', 'You', 'I',
             'Our', 'Your', 'Their', 'His', 'Her', 'Its', 'One', 'No', 'Not', 'Any', 'Everyone', 'Someone', 'Nobody'}
ROLES = {'Republican', 'Democrat', 'Democratic', 'Senator', 'Sen', 'Rep', 'Representative', 'President', 'Governor',
         'Candidate', 'Mayor', 'Congressman', 'Congresswoman'}
# a quote in single marks, outside any double-quoted span: opening mark at start or after a space, closing mark before
# space/punctuation; an apostrophe followed by a letter (It's) stays inside
SQ = re.compile(r"(?:(?<=^)|(?<=[\s(—–]))[‘']((?:[^‘’'\"“”]|[’'](?=[A-Za-z])){2,80}?)[’'](?=[\s,.;:!?)]|$)")
QUOTE_HEAD = re.compile(r"^[‘']((?:[^‘’'\"“”]|[’'](?=[A-Za-z]))+?)[’']:\s*" + NAME)   # 'It's quite beneath you': El-Sayed ...


def _clean_name(raw):
    """'Later, Tristan Copeland' -> 'Tristan Copeland'; reject sentence-initial words that are not names."""
    if not raw:
        return None
    words = [w for w in raw.split() if w not in NOT_NAMES]
    return ' '.join(words) if words else None


def _named(raw):
    """(cue, who) for a captured name: a person's name, or a role such as 'the Democrat' (kept as written, never mapped
    to a person)."""
    name = _clean_name(raw)
    if not name:
        return None, None
    if all(w.rstrip('.') in ROLES for w in name.split()):
        return 'role', 'the ' + name.lower()
    return 'name', name


def _cue_after(text):
    """Attribution in the text right after a quote. Returns (kind, name)."""
    t = text.lstrip(' ,')
    if re.match(r'(he|she|they)\s+' + ADV + SPEECH + r'\b', t, re.I):
        return 'pronoun', None
    m = re.match(r'(one|an?|the)\s+([a-z]+(?:\s+[a-z]+)?)\s+' + SPEECH + r'\b', t)
    if m:
        return 'name', f'{m.group(1)} {m.group(2)}'
    m = re.match(SPEECH + r'\s+' + NAME, t)
    if m and _named(m.group(1))[0]:
        return _named(m.group(1))
    m = re.match(r"([A-Z][\w\-]+[’']s(?:\s+[a-z]+){1,4}(?:\s+\([A-Z]{2,6}\))?)\s+" + SPEECH + r'\b', t)
    if m:                                                  # an organization: "Ukraine's military intelligence service (GUR) said"
        return 'name', m.group(1)
    m = re.match(r"the\s+([a-z][\w\-]+[’']s(?:\s+[a-z]+){1,4}\s+\([A-Z]{2,6}\))\s+" + SPEECH + r'\b', t)
    if m:                                                  # "the county's emergency management office (EMO) said"
        return 'name', m.group(1)
    m = re.match(r'(?:the\s+)?' + NAME + r'\s+' + ADV + SPEECH + r'\b', t)     # 'Rogers said', 'the Republican said'
    if m and _named(m.group(1))[0]:
        return _named(m.group(1))
    return None, None


DOC_AUTHOR = re.compile(r'\b(?:report|review|letter|memo|memorandum|statement|filing|order|ruling|opinion)\b(?:[^.!?]|(?<=\d)\.(?=\d))*?\bby\s+(?:(?:[A-Z][a-z]+\s+)+of\s+(?:[A-Z][a-z]+\s+(?=[A-Z][\w’\-]+\s+[A-Z]))?)?'
                        + NAME + r'\s+' + ADV + r'(?:states|stated|says|said|reads|read|notes|noted|concludes|concluded|finds|found)\b,?\s*$')


def _document_author(sentence):
    """('document', author) when a document 'by NAME states, "..."' is the speaker; the author named in the sentence."""
    m = DOC_AUTHOR.search(sentence)
    if m and _named(m.group(1))[0]:
        return 'document', _named(m.group(1))[1]
    return None


def pronoun_genders(sentences, known):
    """The pronoun the article itself uses for each known person, read from position alone: a sentence that names
    exactly one known person, followed by a sentence opening "She ..." or "He ...". Returns {surname: 'she' | 'he'},
    only where the article is consistent. Nothing is inferred from a name."""
    seen = {}
    surnames = {w.split()[-1] for w in known if w}
    for a, b in zip(sentences, sentences[1:]):
        m = re.match(r'\s*["“]?\s*(She|He)\b', b)
        hits = [n for n in surnames if re.search(r'\b' + re.escape(n) + r'\b', a)]
        if m and len(hits) == 1:
            seen.setdefault(hits[0], set()).add(m.group(1).lower())
    return {n: g.pop() for n, g in seen.items() if len(g) == 1}


def _cue_before(text):
    """Attribution in the reporter's words before a quote in the same sentence: 'Copeland described it as a ...'."""
    sentence = re.split(r'(?<=[.!?])\s+', text.strip())[-1] if text.strip() else ''
    found = None                                  # last valid 'Name verb' in the sentence ('When asked ...' is not a name)
    for m in re.finditer(NAME + r'\s+' + ADV + SPEECH + r'\b', sentence):
        if _named(m.group(1))[0] and not re.search(r'[.!?]', sentence[m.end():]):
            found = _named(m.group(1))
    if found:
        return found
    if re.search(r'\b(he|she|they)\s+' + ADV + SPEECH + r'\b[^.!?]*$', sentence, re.I):
        return 'pronoun', None
    # a clause between the speaker and the verb (held-out test 2, fixed on synthetic cases):
    #   "Ken Paxton, whose office was involved in the decision, said on a radio show this week, "...""
    #   "Ryan Vassar, general counsel with the Office of the Attorney General (OAG), wrote, "...""
    m = re.search(NAME + r',[^.!?“"]{3,160}?,\s+' + ADV + SPEECH + r'\b(?:\s+[a-z][^.!?,“"]{0,60})?,?\s*$', sentence)
    if m and _named(m.group(1))[0]:
        return _named(m.group(1))
    # a document as the speaker, with its author named: "The report of review ... by Deputy Secretary of State Jose Esparza
    # states, "..."" -> credited to the named author, cue 'document'
    doc = _document_author(sentence)
    if doc:
        return doc
    # attribution without a speech verb, still stated in the sentence (position, not meaning):
    #   "false claims by Trump that the Democrat is a ...", "Murphy's claim is that ...", "Trump's argument that ...",
    #   "El-Sayed, who has repudiated the Brotherhood, accused his opponent of a ...", "El-Sayed has denied ... (calling"
    for pat in (r'\bclaims?\s+by\s+' + NAME + r'\s+that\b[^.!?]*$',
                NAME + r"[’']s\s+(?:claim|argument|assertion|charge|accusation)\s+(?:is\s+)?that\b[^.!?]*$",
                NAME + r'(?:,[^,]{3,80},)?\s+' + ADV + r'(?:accused|accuses|denied|denies|called|calls|calling|labeled|labelled)\b[^.!?]*$'):
        for m in re.finditer(pat, sentence):
            cue, who = _named(m.group(1))
            if cue:
                return ('attributed' if cue == 'name' else cue), who
    return None, None


ROLE_NORM = {'democratic': 'democrat', 'sen': 'senator', 'sen.': 'senator', 'rep': 'representative', 'rep.': 'representative'}
ROLE_FILLER = r"(?:(?:Senate|House|U\.S\.|Sen\.|Rep\.|candidate|nominee|opponent|challenger|incumbent|his|her|their)\s+){0,4}"
BINDING = re.compile(r"\b(?i:(" + '|'.join(sorted({r.lower() for r in ROLES} | {'gop'}, key=len, reverse=True)) + r"))\.?\s+"
                     + ROLE_FILLER + NAME)            # only the role word ignores case; the name must be capitalized


def _norm_role(word):
    w = word.lower().rstrip('.')
    return ROLE_NORM.get(w, w)


def _role_bindings(paras, keep_idx):
    """Places where the article itself puts a role and a name together ('Republican Mike Rogers', 'Democratic nominee
    Abdul El-Sayed'). Returns [(para_index, role, name, the words that state it)]."""
    out = []
    for pi, (p, k) in enumerate(zip(paras, keep_idx)):
        if k != 'body':
            continue
        t = DQ_SPAN.sub(' ', p)
        for m in BINDING.finditer(t):
            name = _clean_name(re.sub(r"[’']s$", '', m.group(2)))
            if name and not all(w.rstrip('.') in ROLES for w in name.split()):
                out.append((pi, _norm_role(m.group(1)), name, m.group(0).strip()))
    return out


def _resolve_role(role_phrase, pi, bindings):
    """Position rule for roles: link 'the Republican' to a name only when the article states the link. Use the nearest
    binding before the quote, provided no other name is bound to that role between it and the quote; with none before,
    use a later binding only if the article binds that role to exactly one name. Otherwise leave the role as written."""
    role = _norm_role(role_phrase.split()[-1])
    hits = [b for b in bindings if b[1] == role]
    before = [b for b in hits if b[0] <= pi]
    if before:
        near = before[-1]
        if all(b[2].split()[-1] == near[2].split()[-1] for b in before if b[0] >= near[0]):
            return near
        return None
    names = {b[2].split()[-1] for b in hits}
    return hits[0] if len(names) == 1 else None


LEVEL = {'name': 'quoted', 'pronoun': 'quoted', 'continuation': 'quoted', 'role': 'quoted',
         'attributed': 'attributed', 'section': 'inferred', 'context': 'inferred', 'document': 'attributed'}
LABEL_PASSIVE = re.compile(r"\b(?:is|are|was|were|be|been|being|gets?|got|getting)\s+(?:[a-z]+ly\s+)?"
                           r"(?:labeled|labelled|called|branded|described\s+as|dubbed|deemed|termed)\s*$")
LABEL_GERUND = re.compile(r"^\s*(?:By\s+)?(?:labeling|labelling|calling|branding|dubbing|terming|describing\b.{0,40}\bas)\b")
CAP = re.compile(r"\b([A-Z][a-z][\w\-]*)(?:[’']s)?\b")


def _known_speakers(paras):
    """People the article credits by name with a speech verb anywhere in its own words. {surname: name as written}."""
    known = {}
    for p in paras:
        t = DQ_SPAN.sub(' ', p)
        for pat in (NAME + r'\s+' + ADV + SPEECH + r'\b', SPEECH + r'\s+' + NAME, r'\baccording to\s+' + NAME):
            for m in re.finditer(pat, t):
                cue, who = _named(m.group(1))
                if cue == 'name' and who.split()[-1] not in known:
                    known[who.split()[-1]] = who
    return known


# "X, he said, is ...": a reporting aside after a name marks that name as what is talked about, and the pronoun as the
# speaker (found Nov 10 2026 on MLive's full page: "And The Muslim Brotherhood, he said, is 'not accepted ...'").
TOPIC_ASIDE = re.compile(r',\s*(?:he|she|they)\s+' + ADV + SPEECH + r'\s*,')


def _last_subject(text, known, any_opening_name=False):
    """The last known speaker who is the subject of a clause in `text` (position, not meaning): first in a sentence,
    followed by a speech verb, opening a clause after a comma, or credited with "according to NAME".
    Possessives ('Rogers’ attack') do not count."""
    last = None
    for sent in re.split(r'(?<=[.!?])\s+', text):
        hits = []
        for sur, full in known.items():
            for m in re.finditer(r'(?<![\w\-])' + re.escape(sur) + r'(?![\w\-’\'])', sent):
                pre = re.sub(r"(?:[A-Z][\w\-’'.]*\s+)*$", '', sent[:m.start()])
                post = sent[m.end():]
                if TOPIC_ASIDE.match(post):
                    continue                           # "The Muslim Brotherhood, he said, is ...": the topic, not the speaker
                if (not pre.strip() or re.match(r'\s+' + ADV + SPEECH + r'\b', post)
                        or re.search(r'\baccording to\s*$', pre)        # the source a sentence credits (reviewed Nov 9)
                        or (pre.rstrip().endswith(',') and re.match(r'\s+[a-z]', post))):
                    hits.append((m.start(), full))
        if any_opening_name:                       # within the quote's own paragraph: a sentence's opening name
            m = re.match(r'(?:(?:And|But|So|Yet|Or)\s+)?' + NAME + r'(?=,|\s+[a-z])', sent)
            if m and _named(m.group(1))[0] == 'name' and not TOPIC_ASIDE.match(sent[m.end():]):
                hits.append((0, _named(m.group(1))[1]))
        if hits:
            last = max(hits)[1]
    return last


def _paragraphs(body):
    paras = [p.strip() for p in body.split('\n') if p.strip()]
    return paras


# A related-stories box pasted in with the page: "list 3 of 4Claims of ... went viral." (Al Jazeera, found Nov 10 2026).
# The item is another article's headline, not this article's text. The claim layer already skips these.
RELATED_ITEM = re.compile(r'^list \d+ of \d+', re.I)


def _is_subheading(p):
    words = p.split()
    return len(words) <= 12 and p[:1] in ("'", '‘') and p[-1:] in ("'", '’') and '"' not in p


def _is_body(p):
    return p.endswith(END_OK) or any(c in p for c in (DQ_BOTH, DQ_OPEN, DQ_CLOSE))


def _is_quote_head(p):
    return bool(QUOTE_HEAD.match(p))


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

    def add(text, who, cue, pos, kind, span, nparas, context='', basis=''):
        text = re.sub(r'\s+', ' ', text).strip().rstrip(',').strip()
        if len(text) < 2:
            return
        if who is None and kind in ('full', 'fragment') and len(text.rstrip('.!?').split()) <= 2:
            kind = 'term'                               # a word or two in quote marks with no speaker in the sentence
        units.append(Unit(unit_id=f'{piece.piece_id}-U{len(units) + 1}', piece_id=piece.piece_id, text=text,
                          attributed_to=who, position=pos, char_span=span, kind=kind,
                          has_ellipsis=bool(ELLIPSIS.search(text)), paragraphs=nparas, attribution_cue=cue,
                          context=re.sub(r'\s+', ' ', context).strip(), attribution_basis=basis,
                          credit_level=LEVEL.get(cue, '') if who else ''))

    # headline: 'Name: "quote"' or a quote anywhere in it. A role after the quote ("It's 'beneath you,' Democrat
    # responds") is resolved below, once the article's own role-name links are known (Nov 10 2026: a saved page does
    # not repeat the headline in the body, where the pasted text had let the body rule credit it).
    head_roles = []
    for m in re.finditer(r'[“"‘]([^”"’]{2,}?)[”"’]', piece.headline or ''):
        hm = re.search(NAME + r':\s*$', piece.headline[:m.start()])
        who = _clean_name(hm.group(1)) if hm else None
        cue = 'name' if who else None
        if not who:
            c, w = _cue_after(piece.headline[m.end():])
            if c == 'role' and w:
                head_roles.append((len(units), w))
        add(m.group(1), who, cue, 'headline', 'full', None, 1)
        last_speaker = who or last_speaker

    all_paras = _paragraphs(re.sub(r'\[([^\]]*)\]\([^)\s]*\)', r'\1', piece.body or ''))   # link markup is not part of the words
    paras, keep_idx = [], []
    for p in all_paras:
        if RELATED_ITEM.match(p):
            continue                                    # page furniture: another article's headline
        if _is_subheading(p):
            paras.append(p); keep_idx.append('sub')
        elif _is_quote_head(p):
            paras.append(p); keep_idx.append('qhead')
        elif _is_body(p):
            paras.append(p); keep_idx.append('body')
    known = _known_speakers([p for p, k in zip(paras, keep_idx) if k == 'body'])
    genders = pronoun_genders(re.split(r'(?:(?<=[.!?])|(?<=[.!?]["”]))\s+', ' '.join(p for p, k in zip(paras, keep_idx) if k == 'body')), known)
    bindings = _role_bindings(paras, keep_idx)

    def link_role(cue, who, pi):
        if cue != 'role':
            return who, ''
        b = _resolve_role(who, pi, bindings)
        if not b:
            return who, ''
        return b[2], f'{who} = {b[2]}, from "{b[3]}" (paragraph {b[0] + 1})'

    for i, role in head_roles:
        if i < len(units):
            name, basis = link_role('role', role, -1)
            if name != role:
                u = units[i]
                u.attributed_to, u.attribution_cue, u.attribution_basis = name, 'role', basis
                u.credit_level = LEVEL['role']
                if u.kind == 'term':
                    u.kind = 'fragment'                 # credited words are a fragment, however short

    quotes = _scan([p if k == 'body' else '' for p, k in zip(paras, keep_idx)])
    items = [('sub', pi) for pi, k in enumerate(keep_idx) if k == 'sub']
    items += [('qhead', pi) for pi, k in enumerate(keep_idx) if k == 'qhead']
    items += [('q', q) for q in quotes]
    # single-mark quotes, outside double-quoted spans (headline-style lines: It's ‘beneath you,’ Democrat responds.)
    for pi, (p, k) in enumerate(zip(paras, keep_idx)):
        if k != 'body':
            continue
        masked = list(p)
        for q in quotes:
            for qpi, s0, e0 in q:
                if qpi == pi:
                    masked[max(s0 - 1, 0):min(e0 + 1, len(p))] = [' '] * (min(e0 + 1, len(p)) - max(s0 - 1, 0))
        for m in SQ.finditer(''.join(masked)):
            items.append(('q', [(pi, m.start(1), m.end(1))]))
    order = lambda it: (it[1], 0) if it[0] in ('sub', 'qhead') else (it[1][0][0], it[1][0][1])
    items.sort(key=order)

    def reporter_text(pi, upto=None):
        return DQ_SPAN.sub(' ', paras[pi][:upto] if upto is not None else paras[pi]) if keep_idx[pi] == 'body' else ''

    def infer_from_context(pi, s0):
        """Topic continuity, narrowly (approved Nov 8): quoted words whose own sentence has no agent and only labels
        ('is suddenly labeled', 'By labeling any scrutiny') take the one person named in the preceding sentence of the
        same paragraph, if that person is already credited elsewhere in the article. Shown as inferred, with that sentence."""
        sents = [x for x in re.split(r'(?<=[.!?])\s+', reporter_text(pi, max(s0 - 1, 0)).strip()) if x]
        if len(sents) < 2:
            return None
        cur, prev = sents[-1], sents[-2]
        if not (LABEL_PASSIVE.search(cur) or LABEL_GERUND.match(cur)):
            return None
        credited = {u.attributed_to.split()[-1]: u.attributed_to for u in units if u.attributed_to}
        credited.update(known)
        if any(t in credited for t in CAP.findall(cur)):
            return None                                # the quote's own sentence names someone: not this rule
        caps = [(m.start(), m.group(1)) for m in CAP.finditer(prev)]
        people = {credited[t] if t in credited else t for pos, t in caps
                  if t not in NOT_NAMES and t not in ROLES and (t in credited or pos > 0)}   # sentence-initial words count only if credited
        if len(people) != 1 or not any(t in credited for _, t in caps):
            return None                                # exactly one person named, and already credited in the article
        name = people.pop()
        return name, f'inferred from the preceding sentence: "{prev.strip()}"'

    def resolve_pronoun(pi, s0, pron=None):
        """Position rule: the last named speaker who is the subject of a clause before the quote, in this paragraph
        or the three before it. With no such subject the speaker is left undetermined (None): a wrong name is worse
        than none."""
        for j, upto in [(pi, max(s0 - 1, 0))] + [(j, None) for j in range(pi - 1, max(pi - 4, -1), -1)]:
            text = reporter_text(j, upto)
            if j == pi:
                # "And The Muslim Brotherhood, he said, is ...": a name directly before a parenthetical "he said" is the
                # subject of the words reported, not the speaker; only the sentences before it can supply "he"
                # (MLive, found Nov 10 2026)
                text = re.sub(r"[^.!?]*,\s*(?:he|she|they)\s+" + ADV + SPEECH + r"\b,[^.!?]*$", '', text, flags=re.I)
            who = _last_subject(text, known, any_opening_name=(j == pi))
            if who and pron and genders.get(who.split()[-1], pron) != pron:
                return None                            # the article calls this person by the other pronoun: blank, not a guess
            if who:
                return who
        return None

    for kind_, item in items:
        if kind_ == 'sub':
            parts = re.findall(r"[‘']((?:[^‘’']|[’'](?=[A-Za-z]))+)[’']", paras[item]) or [paras[item].strip("'‘’ ")]
            for part in parts:                         # "‘Pattern of deception’ vs. ‘MAGA bingo’" holds two quotes
                add(part, None, 'implied', 'subheading', 'subheading', None, 1)
            last_quote_para = None                     # a section break ends any run of quotes
            continue
        if kind_ == 'qhead':
            m = QUOTE_HEAD.match(paras[item])
            cue, who = _named(m.group(2))
            who, basis = link_role(cue, who, item)
            add(m.group(1), who, cue, 'caption', 'caption', None, 1, paras[item][m.end(1):], basis)
            last_quote_para = None
            continue
        spans = item
        (p0, s0, _), (p1, _, e1) = spans[0], spans[-1]
        text = ' '.join(paras[pi][s:e] for pi, s, e in spans)
        prev_close = max([u.char_span[1] for u in units if u.char_span and u.char_span[0] == p0] or [-1])
        before = paras[p0][prev_close + 1:max(s0 - 1, 0)] if s0 > 0 else ''
        nm = re.compile('[' + DQ_BOTH + DQ_OPEN + '‘]').search(paras[p1], e1 + 1)
        after = paras[p1][e1 + 1: nm.start() if nm else len(paras[p1])]

        cue, who = _cue_after(after)
        if not cue:
            cue, who = _cue_before(before)
        if not cue and prev_close >= 0 and s0 > 0:
            # only the document-author check looks back across an earlier quote in the same sentence
            # ("The review of "Plan 2.1," by Inspector Ana Ruiz states, "...""); other checks keep their scope
            whole = re.split(r'(?<=[.!?])\s+(?=[A-Z"“])', paras[p0][:max(s0 - 1, 0)].strip())[-1]
            cue, who = _document_author(whole) or (None, None)
        who, basis = link_role(cue, who, p0)
        if cue == 'pronoun':
            pm = re.search(r'\b(she|he)\b', after + ' ' + before[-60:], re.I)
            who = resolve_pronoun(p0, s0, pm.group(1).lower() if pm else None)
        prev = units[-1] if units else None
        unread = bool(re.search(r'\b' + SPEECH + r'\b', after))   # an attribution is there but was not read: never continue
        if (not cue and not unread and last_quote_para is not None and prev is not None
                and (p0 == last_quote_para or (not before.strip() and p0 - last_quote_para <= 1))):
            cue, who = 'continuation', prev.attributed_to   # same paragraph, or the next paragraph opening with a quote
        if not cue and not who:
            inferred = infer_from_context(p0, s0)
            if inferred:
                who, basis = inferred
                cue = 'context'
        if who and cue == 'name':
            last_speaker = who

        fragment = (bool(before.strip()) and not before.rstrip().endswith((':', '.', '!', '?'))
                    and (not text.rstrip().endswith(('.', '!', '?', ',')) or text.lstrip()[:1].islower()))
        pos = 'lede' if p0 == 0 and s0 <= 1 else 'body'
        add(text, who, cue, pos, 'fragment' if fragment else 'full', (p1, e1), len({pi for pi, _, _ in spans}),
            before + ' … ' + after, basis)
        last_quote_para = p1

    # subheadings take their credit from their own section (position): the speaker of a quote below that contains the
    # same words, or else the section's only speaker; otherwise they stay uncredited
    norm = lambda t: re.sub(r'[^a-z0-9 ]', '', t.lower().replace('’', "'")).strip()
    for i, u in enumerate(units):
        if u.kind != 'subheading' or u.attributed_to:
            continue
        j = i + 1
        while j < len(units) and units[j].kind == 'subheading':
            j += 1
        k = j
        while k < len(units) and units[k].kind != 'subheading':
            k += 1
        section = [v for v in units[j:k] if v.attributed_to]
        hit = next((v for v in section if norm(u.text) and norm(u.text) in norm(v.text)), None)
        speakers = {v.attributed_to.split()[-1] for v in section}
        if hit:
            u.attributed_to, u.attribution_cue, u.credit_level = hit.attributed_to, 'section', 'inferred'
            u.attribution_basis = f'same words in a quote credited to {hit.attributed_to} in this section: "{hit.text[:60]}"'
        elif len(speakers) == 1:
            u.attributed_to, u.attribution_cue, u.credit_level = section[0].attributed_to, 'section', 'inferred'
            u.attribution_basis = f'the only speaker quoted in this section is {section[0].attributed_to}'
    return units

"""Claim sorting: every sentence of an article sorted by whether it makes a checkable claim and where the claim is credited.

Groups (the reader's question is "can I check where this came from?"):
    identified    the sentence credits a source the reader can find: a named person or an identifiable body
    unidentified  the sentence credits something, but not findably: "a poll", "the data", "experts", "reportedly"
    none          a claim with no source in the sentence: the reporter's own voice
Not claims:
    narration     plain description with no figure, comparison, expectation, cause or hedge and no credited source
    quoted        a sentence built around a direct quote (the quote layer checks it)
    question      ends in a question mark: asks, does not assert
    note          the outlet stating what it could not verify
    clutter       page furniture: newsletter, follow and comment prompts, update notices, menu lines

A claim is a sentence with at least one signal (figure, comparison, expectation, cause, hedge) or a credited source.

Inference rule, as for quotes: position may be inferred, never meaning or intent. "It suggests" and "the data suggests"
take the source of the sentence just before (credit level 'inferred'); nothing is credited from outside knowledge.
The sorting describes where a claim stands. It never says whether a claim is true, and a claim with no source is not
thereby doubtful: reporters state much that is well founded in their own voice.
"""
import re
from .extract import _paragraphs, _is_body, NOT_NAMES, extract_units
from .model import Piece

MONTHS = r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?'
DATE = re.compile(r'\b' + MONTHS + r'\s+\d{1,2}(?:st|nd|rd|th)?\b|\b\d{1,2}(?:st|nd|rd|th)?\s+' + MONTHS + r'|\b(?:19|20)\d\d\b|\b\d{1,2}:\d\d\b')
NUMWORD = (r'two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|'
           r'hundreds?|thousands?|millions?|billions?|dozens?|half|halves|thirds?|quarters?|majority|minority')
SIGNALS = {
    'figure': None,                                   # handled in _has_figure
    'comparison': re.compile(r'\b(?:more|less|fewer|higher|lower|larger|smaller|bigger|greater|increased?|increases|decreased?|'
                             r'rose|risen|fell(?!\s+(?:ill|asleep|into|in love))|fallen|grew(?!\s+up)|record|records|than|compared|comparison|since|turnaround|beyond|'
                             r'biggest|largest|highest|lowest|deadliest|longest|greatest|worst|best|most|least|unusually|swung|swings?|shift(?:ed|s)?|'
                             r'narrow(?:ed|ing)?|widen(?:ed|ing)?|gains?|flipped)\b', re.I),
    'expectation': re.compile(r'\b(?:expected|expects?|likely|unlikely|would|will|could|may|might|forecasts?|predicted|projected|'
                              r'poised|on track)\b', re.I),
    'cause': re.compile(r'\b(?:because|due to|caused?|causes|reasons?|led to|leading|result of|as a result|'
                        r'blow to|so that|therefore|thanks to|motivat\w*|factors?|drove|driven by|fuel(?:ed|led)?)\b', re.I),
    # intent (reviewed Nov 8): a stated purpose. The tool never infers intent, so a purpose the article states without a
    # source is shown to the reader as such.
    'intent': re.compile(r'\b(?:designed to|aimed (?:at|to)|intended to|meant to|in order to|in hopes? of|in a bid to|'
                         r'seeking to|sought to|with the (?:aim|goal|intention) of|so as to|to help)\b', re.I),
    'allegation': re.compile(r'\b(?:accused|accuses|accusations?|allegations?|alleged(?:ly)?|alleges?)\b', re.I),
    'hedge': re.compile(r'\b(?:suggests?|suggested|appears?|appeared|seems?|seemed|looks? to be|estimated|estimates?|reportedly|'
                        r'allegedly|alleged|apparently|possibly|probably|nearly|roughly|approximately|provisional|unconfirmed)\b', re.I),
}
REPORT = (r'(?:said|says|added|adds|told|tells|explained|wrote|writes|written|posted|noted|warned|insisted|argued|claimed|claims|'
          r'stated|responded|replied|projected|projects|reported|reports|found|finds|showed|shows?|suggests?|suggested|put|puts|'
          r'cited|cites?|dismissed|assessed|announced|confirmed|denied|denies|believes?|predicted|forecast|estimated|estimates|'
          r'argues?|notes|indicates?|warns|insists|states|acknowledged|acknowledges|concluded|concludes|alleged|alleges?|accused|accuses|feel(?:s)? (?=as though|that|like))')
AUX = r'(?:(?:has|have|had|also|since|now|repeatedly|previously|later|earlier|again|already)\s+){0,3}'
UNNAMED = re.compile(r'\b(?:reportedly|allegedly|purportedly|according to (?:reports|sources|media reports)|sources say|'
                     r'is said to|are said to|it is understood|(?:the|an|its|their|his|her)\s+alleged)\b', re.I)
NOTE = re.compile(r'\b(?:cannot|could not|can ?not|has not been able to|was unable to|have not been able to)\s+(?:independently\s+)?verify\b', re.I)
CLUTTER = re.compile(r'^(?:follow|sign up|subscribe|listen|watch|read more|click|please take a moment|comments?\b)|'
                     r'\b(?:sign up here|this story has been updated|community guidelines|be notified when new comments|newsletter)\b', re.I)
RUN_TOGETHER = re.compile(r'\d[A-Z][a-z]')         # '4Claims': text of two page elements run together (case matters)
GENERIC_HEADS = re.compile(r'\b(?:poll|polls|survey|surveys|data|study|studies|report|reports|figures|analysis|research|'
                           r'observers|experts|officials|analysts|sources|critics|residents|people|voters|groups?|estimates?)\b', re.I)
PRONOUN = {'it', 'they', 'this', 'these', 'that'}
PERSONAL = {'he', 'she'}
DEMONYM = re.compile(r'^[A-Z][a-z]+(?:ians|ans|ese|ists)$')
SUBORD = re.compile(r'^(?:when|if|while|as|because|although|though|after|before|since|until|unless|whereas)\b', re.I)
LEADERS = re.compile(r'^(?:and|but|so|yet|however|in addition|meanwhile|still|now|then|also)\b[\s,]*', re.I)
CONTINUES = re.compile(r'^(by comparison|in comparison|by contrast|in contrast|compared with|compared to|similarly|likewise|also|in addition)\b', re.I)
TIE = re.compile(r'\b(however|by comparison|in comparison|by contrast|in contrast|similarly|likewise|also|meanwhile|even so)\b', re.I)
RESPONDENTS = re.compile(r'\b(?:half|a third|a quarter|two-thirds|three-quarters|a majority|most|\d+%|\w+ in (?:10|ten))'
                         r'(?:\s+of\s+[\w\-]+)?\s+said\b', re.I)
ABBREV = re.compile(r'\b(Mr|Mrs|Ms|Dr|Sen|Rep|Gov|St|Jr|Sr|Prof|Gen|Lt|Col|No|vs|U\.S|U\.K|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.')
NAME_RUN = re.compile(r"^((?:[A-Z][\w’'\-]*)(?:\s+[A-Z][\w’'\-]*)*)")
LINK = re.compile(r'\[([^\]]*)\]\(([^)\s]*)\)')


def sentences(paragraph):
    p = ABBREV.sub(lambda m: m.group(1) + '\x00', paragraph)
    parts = [x for x in re.split(r'(?<=[.!?])["”’]?\s+(?=["“‘(]?[A-Z0-9])', p) if x.strip()]
    out = []
    for x in parts:                                   # keep a quotation that runs over several sentences in one piece
        if out and _open_quote(out[-1]):
            out[-1] += ' ' + x
        else:
            out.append(x)
    return [x.replace('\x00', '.').strip() for x in out]


def _open_quote(s):
    return s.count('“') > s.count('”') or (s.count('"') % 2 == 1)


def _has_figure(s):
    t = DATE.sub(' ', re.sub(r'\b[A-Za-z]+-\d+\b', ' ', s))     # Covid-19, F-16: names, not figures
    if re.search(r'\d', t) or '%' in t:
        return True
    return bool(re.search(r'\b(?:' + NUMWORD + r')\b|\b(?:two|three)-(?:thirds|quarters)\b', t, re.I))


def signals(s):
    out = ['figure'] if _has_figure(s) else []
    out += [k for k, rx in SIGNALS.items() if rx is not None and rx.search(s)]
    return out


def _proper(np):
    """True when the phrase names someone findable: a capitalized name or an acronym that is not a generic group or demonym."""
    toks = re.findall(r"[A-Za-z][\w\-]*", np.replace('’s', '').replace("'s", ''))
    for i, t in enumerate(toks):
        if t.isupper() and len(t) >= 2:
            return True
        if t[0].isupper() and t not in NOT_NAMES and not DEMONYM.match(t) and t.lower() not in PRONOUN:
            if i == 0 and t in ('A', 'An', 'The'):
                continue
            if GENERIC_HEADS.fullmatch(t):
                continue
            return True
    return False


def _subject_before(text_before):
    """The noun phrase just before a reporting verb: the last comma segment, skipping a relative clause ('X, who ..., said')."""
    m = re.search(r'\b(?:who|whom|that|which)\s+(he|she|they)\s*$', text_before, re.I)
    if m:
        # "voters who ... who he said were supporting him": the speaker is the pronoun in the embedded clause, resolved
        # by position like any other "he said" (MLive, found Nov 10 2026)
        return m.group(1).lower()
    segs = [x.strip() for x in re.split(r'[,–—;:]', text_before)]
    while segs and (not segs[-1] or re.match(r'^(?:who|which|whose|whom)\b', segs[-1], re.I)):
        segs.pop()
    if not segs:
        return ''
    np = LEADERS.sub('', segs[-1]).strip()
    if SUBORD.match(np):
        return ''
    if re.search(r'\band$', np):                    # 'Matthews tested positive for Covid and told': the clause subject
        m = NAME_RUN.match(np)
        np = m.group(1) if m else ''
    else:
        np = re.split(r'\b(?:after|before|when|while|because|that|if|until|once)\s+', np)[-1].strip()
    if not np or re.match(r'^(?:what|who|which|how|why|where)\b', np, re.I):
        return ''
    words = np.split()
    if words and words[-1].lower() in PRONOUN | PERSONAL:
        return words[-1]                            # "voters who ... who he said": the pronoun is the one credited
    return ' '.join(words[-9:])


def _initial_np(s):
    first = re.split(r'[,–—;:]', s)[0]
    m = re.match(r"^(.*?)\s+(?:was|were|is|are|has|have|had|will|would|did)\b", first)
    return LEADERS.sub('', (m.group(1) if m else ' '.join(first.split()[:5]))).strip()


DETERMINERS = {'those', 'the', 'these', 'such', 'its', 'their', 'his', 'her', 'a', 'an', 'of', 'our', 'your', 'this', 'that',
               'any', 'some', 'many', 'all', 'no', 'whose'}
ACTION_ONLY = {'announced', 'announces'}          # a credit only with a following clause: "announced that ..." (reviewed Nov 9)


def find_source(s):
    """(credited phrase, verb, how) for the source a sentence credits, or (None, None, None).
    how 'self': a self-description ("which describes itself as"), an uncited claim by its subject;
    how 'relative': the credit sits in a relative clause ("allies, who alleged that ..."): the sentence's own claim is the
    author's, with part of it credited (both reviewed Nov 9 on held-out test 3; built on synthetic cases)."""
    m = re.search(r'^(.*?),?\s+(?:which|who)\s+(?:describes|describe|bills|calls|touts)\s+(?:itself|himself|herself|themselves)\s+as\b', s)
    if m:
        segs = [x for x in re.split(r'[,–—;:]', m.group(1)) if x.strip()]
        subj = NAME_RUN.search(segs[-1]) if segs else None
        names = re.findall(r"[A-Z][\w’'\-]*(?:\s+[A-Z][\w’'\-]*)*", segs[-1]) if segs else []
        return (names[-1] if names else (segs[-1].strip() if segs else 'its subject')), 'describes itself as', 'self'
    m = re.search(r'\baccording to\s+(.+?)(?:,|\.$|$)', s)
    if m and not re.match(r'(?:reports|sources|media reports)\b', m.group(1)):
        return m.group(1).strip(), 'according to', 'according to'
    m = re.search(r'\b(?:claims?|statements?|remarks?|allegations?|assessments?|comments?)\s+(?:by|from)\s+'
                  r"((?:the\s+)?[A-Z][\w’'\-]*(?:\s+[A-Z][\w’'\-]*)*)", s)
    if m and _proper(m.group(1)):
        return m.group(1).strip(), re.match(r'\w+', m.group(0)).group(0), 'by'
    m = re.search(r',\s*' + REPORT + r'\s+((?:the\s+)?[A-Z][\w’\'\-]*(?:\s+(?:[A-Z(][\w’\'\-)]*|of|for|the|and))*)(?=\s*[,.;]|\s*$)', s)
    if m:
        return m.group(1).strip(), re.search(REPORT, m.group(0)).group(0), 'inverted'
    m = re.search(r'\b(?:leading|led|prompting|prompted)\s+((?:[A-Z]?\w+\s+){1,3}?)to\s+(?:believe|think|conclude|fear)\b', s)
    if m:
        return m.group(1).strip(), 'believe', 'belief'
    m = re.search(r'\bwith\s+((?:\w+\s+){0,3}?\w+)\s+(arguing|saying|claiming|noting|warning|insisting)\b', s)
    if m:
        return m.group(1).strip(), m.group(2), 'gerund'
    m = re.search(r'\b(?:reflected|shown|seen|captured|borne out)\s+in\s+((?:the\s+)?(?:[\w\-’\']+\s+){0,3}?(?:polls?|polling|surveys?|data|figures|study|research|analysis|results))\b', s)
    if m:
        return m.group(1).strip(), 'reflected in', 'reflected'
    m = re.search(r'\b(?:after|by|while|before)\s+(?:reporting|saying|claiming|writing|posting|announcing|warning)\s+that\b', s)
    if m:
        return _initial_np(s), re.search(r'(?:reporting|saying|claiming|writing|posting|announcing|warning)', m.group(0)).group(0), 'subject'
    for m in re.finditer(r'\b' + AUX + r'(' + REPORT + r')\b', s):
        verb = m.group(1)
        before_words = s[:m.start(1)].split()
        prev_word = before_words[-1].lower().strip(',') if before_words else ''
        rest = s[m.end():]
        if verb.endswith('s') and (prev_word in DETERMINERS or re.match(r'\s*[.,;:)]?\s*$', rest)
                                   or re.match(r'\s+(?:from|of|by|about|against|over|in|on|made|aired)\b', rest)):
            continue                                   # "those claims led to", "in the evaluation reports.": nouns
        if verb in ACTION_ONLY and not re.match(r'\s+(?:that\b|:|“|")', rest):
            continue                                   # "announced the purchase": the author reports an event
        rel = re.search(r'([^,]+),\s+(?:who|which)\s+' + AUX + r'$', s[:m.start(1)])
        if rel and re.match(r'\s+that\b', rest):
            np = re.sub(r'^.*?\b(?:from|by|of|with)\s+', '', rel.group(1)).strip()
            return np, verb, 'relative'
        if verb in ('estimated', 'estimates') and not re.match(r'\s+(?:that|the|at)\b', s[m.end():]):
            continue                                   # 'estimated recruitment capacity': an adjective, not a verb
        if verb.startswith('feel'):
            verb = 'feel'
        if verb in ('found', 'put', 'puts', 'shows', 'show', 'showed', 'finds', 'states', 'notes') and not re.match(r'\s+(?:that|the|\d|it|at)|\s*[.,]', s[m.end():]):
            continue
        np = _subject_before(s[:m.start()])
        if np:
            return np, verb, 'subject'
    return None, None, None


SOURCE_SUBJECT = re.compile(r'^(?:the|this|that|its|their)\s+(?:[\w\-’\']+\s+){0,3}?(?:poll|survey|study|report|data|figures|'
                            r'analysis|research|estimates?|assessments?|census|count)\b', re.I)


def _classify(np, prev, before=None):
    """Group for a credited phrase, with position inference.
    prev:   the most recent source in reach (a credited sentence, or a sentence whose subject is a source such as 'The poll')
    before: the source of the sentence directly before, if it has one; a pronoun ('It') may take only this one."""
    low = np.lower().strip()
    if low in PERSONAL:
        return 'pending', np, 'inferred', ''
    first = low.split()[0] if low.split() else ''
    if low in PRONOUN:
        if before:
            return before['group'], before['credited_to'], 'inferred', f'"{np}" refers back to {before["credited_to"]} in the sentence before'
        return 'unidentified', np, 'attributed', f'"{np}": the sentence before names no source for it to refer to'
    if first == 'the' and GENERIC_HEADS.search(low) and not _proper(np):
        if prev:
            return prev['group'], prev['credited_to'], 'inferred', f'"{np}" refers back to {prev["credited_to"]}, named earlier'
        return 'unidentified', np, 'attributed', f'"{np}" is not named in the article'
    parts = [x.strip() for x in re.split(r',\s*|\s+and\s+', np) if x.strip()]
    if len(parts) > 1:
        named = [x for x in parts if _proper(x)]
        unnamed = [x for x in parts if not _proper(x) and not re.match(r'(?:his|her|their|its)\b', x, re.I)]
        if named and unnamed:
            # mixed credit (reviewed Nov 10): the identifiable source takes the primary credit; the unnamed one is
            # recorded beside it as unidentified ("independent observers and Kyiv's military")
            return ('identified', ' and '.join(named), 'attributed',
                    'also credits ' + ', '.join(f'"{x}"' for x in unnamed) + ', not named or identifiable from the article')
    if _proper(np):
        return 'identified', np, 'attributed', ''
    return 'unidentified', np, 'attributed', f'"{np}" is not named or identifiable from the article'


def _bare(who):
    """A credit that is only a pronoun or a role word is never passed on: a chain must end at a named source."""
    return who.lower().strip() in PRONOUN | PERSONAL


def _strip_quotes(s):
    return re.sub(r'[“"][^”"]*[”"]', ' ', s)


def sort_article(body, article_date=''):
    """Sort every sentence of an article body. Returns a list of dicts in reading order."""
    raw = body
    body = LINK.sub(r'\1', body)
    out, prev, before, n = [], None, None, 0
    bp = 0                                            # article paragraphs only: page clutter does not separate sentences
    sec = 0                                           # sections: a subheading starts a new one
    raw_paras = [p for p in raw.split('\n') if p.strip()]
    for k, para in enumerate(_paragraphs(body)):
        pi, content = bp, False
        para_links = LINK.findall(raw_paras[k]) if k < len(raw_paras) else []
        if para.startswith(('* ', '|', '#')) or re.match(r'^\d+\.\s', para):
            continue
        if not _is_body(para) and not (len(para.split()) > 12 and re.search(r'[.!?]["”’]?\s+[A-Z]', para)):
            raw_p = raw_paras[k] if k < len(raw_paras) else para
            if _is_heading(para, raw_p):
                sec += 1
            continue
        for s in sentences(para):
            n += 1
            row = {'sid': f'S{n:02d}', 'paragraph': pi, 'section': sec, 'text': s, 'signals': [], 'group': '', 'credited_to': '', 'verb': '',
                   'credit_level': '', 'basis': '', 'nearby_source': '', 'continuation': '', 'forward': '', 'intent': '',
                   'links': [{'words': w, 'url': u} for w, u in para_links if w.strip() and w in s and u.startswith('http')]}
            near = before if before and pi - before['paragraph'] <= 1 else None
            kept = before
            before = None                                 # only the sentence directly before can serve a pronoun
            words_in_quotes = sum(len(q.split()) for q in re.findall(r'[“"]([^”"]*)[”"]?', s))
            if CLUTTER.search(s) or RUN_TOGETHER.search(s) or (not re.search(r'[.!?"”’)]$', s) and len(s.split()) < 10):
                row['group'] = 'clutter'
            elif s.rstrip('"”’\'').endswith('?'):
                row['group'] = 'question'
            elif NOTE.search(s):
                row['group'] = 'note'
            elif words_in_quotes >= 4:
                row['group'] = 'quoted'
            else:
                plain = _strip_quotes(s)
                row['signals'] = signals(plain)
                np, verb, how = find_source(plain)
                reach = prev if prev and pi - prev['paragraph'] <= 1 else None
                if np and how == 'self':
                    # a self-description (reviewed Nov 9): the subject vouching for itself, with no source a reader can check
                    row.update(group='none', verb=verb, basis=f'a self-description by {np} ("describes itself as"): '
                                                               f'an uncited claim by its subject')
                elif np and how == 'relative':
                    # a credit inside a relative clause (reviewed Nov 9): the sentence's own claim is the author's
                    row.update(group='none', verb=verb, basis=f'the author\'s statement; the claim after "{verb} that" '
                                                               f'is credited to {np}')
                elif np:
                    g, who, level, basis = _classify(np, reach, near)
                    row.update(group=g, credited_to=who, verb=verb, credit_level=level, basis=basis)
                elif UNNAMED.search(plain):
                    w = UNNAMED.search(plain).group(0)
                    row.update(group='unidentified', credited_to=f'not named ("{w}")', verb=w, credit_level='attributed',
                               basis=f'"{w}" credits a source the article does not name')
                elif row['signals']:
                    row['group'] = 'none'
                    if re.search(r'\bestimated?\b', plain, re.I):
                        row['basis'] = '"estimated": who made the estimate is not named'
                    if 'intent' in row['signals']:
                        w = SIGNALS['intent'].search(plain).group(0)
                        row['intent'] = f'states a purpose ("{w}"), with no source for it'
                    if reach:
                        row['nearby_source'] = reach['credited_to']
                    m = CONTINUES.match(plain.strip())
                    if m and near:
                        # middle option (reviewed Nov 8): not credited, but the reader is told why the two may be linked
                        row['continuation'] = (f'no source in this sentence; it may continue what the sentence before credits to '
                                               f'{near["credited_to"]} ("{m.group(1)}")')
                else:
                    row['group'] = 'narration'
                m = RESPONDENTS.search(plain)
                if m and near and near['group'] == 'identified' and row['group'] in ('unidentified', 'none'):
                    # respondents' figures (reviewed Nov 9): directly after a sentence crediting a named source's account
                    # of a survey, they continue that account
                    row.update(group='identified', credited_to=near['credited_to'], credit_level='inferred',
                               basis=f'respondents\' figures ("{m.group(0)}") directly after a sentence crediting '
                                     f'{near["credited_to"]}; taken as continuing that account')
                if row['group'] in ('identified', 'unidentified') and row['credited_to'] and not _bare(row['credited_to']):
                    prev = before = row
                elif SOURCE_SUBJECT.match(LEADERS.sub('', plain).strip()):
                    # 'The poll also asked ...': no reporting verb, but its subject is a source a following 'It' can refer to
                    subj = SOURCE_SUBJECT.match(LEADERS.sub('', plain).strip()).group(0)
                    src = reach if reach else {'group': 'unidentified', 'credited_to': subj}
                    prev = before = {'group': src['group'], 'credited_to': src['credited_to'], 'paragraph': pi}
            if row['group'] == 'clutter' and _is_heading(s, s):
                sec += 1                                      # a title glued onto a paragraph still ends the section
            if row['group'] in ('clutter', 'question'):
                before = kept                                 # menu lines and questions do not break adjacency
            else:
                content = True
            row['names'] = _subject_names(s)
            out.append(row)
        if content:
            bp += 1
    speakers = {u.attributed_to for u in extract_units(Piece('claims', '', body)) if u.attributed_to}
    _resolve_personal(out, speakers)
    _forward_notes(out)
    _apply_links(out, article_date)
    for r in out:
        r.pop('names', None)
    return out


NOT_HEADINGS = re.compile(r'^(?:advertisement|sponsor(?:ed)? (?:message|content)|recommended stories|related|read more|share|save|'
                          r'listen.*|play video|now playing|next|elections|list of \d+ items|end of list)$', re.I)


def _is_heading(text, raw):
    """A subheading: a short line with no closing punctuation that is not a link line or page furniture."""
    t = text.strip()
    if not t or len(t.split()) > 10 or re.search(r'[.!?"”’)\]:]$', t) or NOT_HEADINGS.match(t):
        return False
    if re.match(r'^\s*\[', raw) or re.search(r'\d{1,2}:\d\d', t) or not re.search(r'[A-Za-z]{3}', t):
        return False
    return True


def _short(url):
    m = re.match(r'https?://(?:www\.)?([^/]+)(.*)$', url)
    if not m:
        return url
    slug = [x for x in m.group(2).split('/') if x]
    return m.group(1) + ('/…/' + slug[-1] if slug else '')


LINK_DATE = re.compile(r'/((?:19|20)\d\d)/(\d{1,2})/(\d{1,2})/')


def link_date(url):
    """The date many outlets put in their web addresses (/2026/10/16/ or /2026/11/6/), as YYYY-MM-DD, or ''."""
    m = LINK_DATE.search(url)
    return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}' if m else ''


def _date_note(url, article_date):
    d = link_date(url)
    if not d:
        return ''
    if article_date and d < article_date:
        return f'; linked article dated {d}, before this article ({article_date})'
    return f'; linked article dated {d}'


def _apply_links(rows, article_date=''):
    """Linked citation (rule set Nov 9 2026 by Anthony Fantasia). A link in the author's sentence is taken as the author's
    intended citation for that sentence, and for the sentences after it in the same section that have no source of their
    own. The run stops at a sentence that credits someone else, at a quotation, or at the next subheading (widened from
    the paragraph on Nov 9 2026 by the reviewer's reading of NPR N16-N19; flagged as a point to revisit).
    Group: identified (the linked article is findable). Credit level: 'linked', or 'linked (inferred)' for the sentences
    after it, so the reader can tell a link from a named source. What the linked article itself rests on is a separate,
    one-step finding."""
    cite, sec = None, None
    for r in rows:
        if r['section'] != sec:
            cite, sec = None, r['section']             # the run ends at the next subheading (rule widened Nov 9; flagged to revisit)
        r['linked'] = ''
        if r['group'] == 'narration' and (r['links'] or cite):
            r['group'] = 'none'                           # a link is a credit, so a linked sentence is a claim (reviewed Nov 9)
        if r['group'] in ('clutter', 'question', 'note', 'narration'):
            continue
        if r['group'] == 'quoted':
            cite = None
            continue
        if r['links']:
            l = r['links'][0]
            if r['group'] in ('none', 'unidentified'):
                own = r['credited_to'] if r['group'] == 'unidentified' else ''
                r.update(group='identified', credited_to=_short(l['url']), credit_level='linked', link_url=l['url'])
                r['linked'] = (f'the author cites {l["url"]} by link ("{l["words"]}")' + (f'; the sentence itself credits {own}' if own else '')
                               + _date_note(l['url'], article_date))
                r['basis'] = r['linked']
            else:
                r['linked'] = f'the sentence also links to {l["url"]} ("{l["words"]}")' + _date_note(l['url'], article_date)
            cite = l
        elif r['group'] == 'none' and cite:
            r.update(group='identified', credited_to=_short(cite['url']), credit_level='linked (inferred)', link_url=cite['url'])
            r['linked'] = (f'no source in this sentence; it follows a sentence in the same section that cites {cite["url"]} '
                           f'by link ("{cite["words"]}")' + _date_note(cite['url'], article_date))
            r['basis'] = r['linked']
        elif r['group'] in ('identified', 'unidentified'):
            cite = None                                   # a sentence that credits someone else ends the run


def _forward_notes(rows):
    """Forward note (reviewed Nov 8): a sentence with no source, directly followed by one that credits a source and is tied
    back to it by a word near its start ("In September and October, however, ... ISW assessments show"). Never a credit."""
    content = [r for r in rows if r['group'] not in ('clutter', 'question')]
    for a, b in zip(content, content[1:]):
        if a['group'] != 'none' or b['group'] not in ('identified', 'unidentified') or not b['credited_to'] or _bare(b['credited_to']):
            continue
        if b['paragraph'] - a['paragraph'] > 1:
            continue
        m = TIE.search(' '.join(b['text'].split()[:8]))
        if m:
            a['forward'] = f'no source in this sentence; the next sentence, tied to it by "{m.group(1)}", credits {b["credited_to"]}'


def _subject_names(s):
    """Names standing as clause subjects: the run of capitalized words opening each comma segment."""
    names = []
    for seg in re.split(r'[,–—;:]', _strip_quotes(s)):
        m = NAME_RUN.match(LEADERS.sub('', seg.strip()))
        if m and _proper(m.group(1)) and m.group(1).split()[0] not in NOT_NAMES:
            names.append(m.group(1))
    return names


def _resolve_personal(rows, speakers=()):
    """'He said' / 'she said': the most recent clause-subject name, in this or the previous paragraph, that the article
    credits elsewhere as a source. Otherwise the claim stays unidentified: no one is credited by guesswork."""
    known = {r['credited_to'].split()[-1] for r in rows if r['group'] == 'identified' and r['credited_to']}
    known |= {w.split()[-1] for w in speakers}
    from .extract import pronoun_genders
    genders = pronoun_genders([r['text'] for r in rows], known)
    for i, r in enumerate(rows):
        if r['group'] != 'pending':
            continue
        pm = re.match(r'(she|he)\b', r['credited_to'].strip(), re.I)
        pron = pm.group(1).lower() if pm else None
        who = None
        pos = re.search(r'\b' + (pron or 'he') + r'\b', r['text'], re.I)
        own = [n for n in r['names'] if n.split()[-1] in known and pos and 0 <= r['text'].find(n.split()[-1]) < pos.start()]
        if own:                                    # "Rogers made a point of ... voters who he said ...": the
            who, src = own[0], r['text']           # sentence's own subject, named before the pronoun (Nov 10 2026)
        for j in range(i - 1, -1, -1):
            if who:
                break
            if r['paragraph'] - rows[j]['paragraph'] > 1:
                break
            hits = [n for n in rows[j]['names'] if n.split()[-1] in known]
            if hits:
                who, src = hits[-1], rows[j]['text']
                break
        if who and pron and genders.get(who.split()[-1], pron) != pron:
            r.update(group='unidentified', credit_level='attributed',
                     basis=f'"{r["credited_to"]}": the nearest named source, {who}, is called by another pronoun in this '
                           f'article, so no one is credited')
            continue
        if who:
            where = 'the subject of this sentence' if src is r['text'] else f'the subject of an earlier sentence: "{src[:80]}"'
            r.update(group='identified', credited_to=who, credit_level='inferred',
                     basis=f'"{r["credited_to"]}" taken as {who}, {where}')
        else:
            r.update(group='unidentified', credit_level='attributed', basis=f'"{r["credited_to"]}": no one it can be linked to')


CLAIM_GROUPS = ('identified', 'unidentified', 'none')
IDENTIFY_BY = {
    'unidentified': 'the name of the source credited ({})',
    'none': 'a source for this statement',
}


def identify_by(row):
    if row['group'] == 'unidentified':
        return IDENTIFY_BY['unidentified'].format(row['credited_to'])
    if row['basis'].startswith('"estimated"'):
        return 'who made the estimate'
    return IDENTIFY_BY['none']

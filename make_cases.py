"""Synthetic test cases for the quote phase. Fully synthetic: the transcript, people and outlets are fictional.

Each case is a short news item quoting the source transcript, with ONE known edit applied to the quote.
The edit decides the correct answer (gold label), so every layer can be measured against it.

  benign edits   -> status closely_matches, material False : exact, trimmed lead-in, contraction
  material edits -> status differs, material True         : dropped condition / negation / scope,
                                                             truncated contrast, changed figure, wrong speaker
  not in source  -> status no_source_found                : a plausible quote the transcript does not contain

Usage:  python make_cases.py   (writes data/cases.jsonl; seed fixed for reproducibility)
"""
import json, re, random
from pathlib import Path

ROOT = Path(__file__).parent
rng = random.Random(2027)
SRC = json.loads((ROOT / 'data/sources/ridgeline_budget_session.json').read_text(encoding='utf-8'))
OUTLETS = ['Ridgeline Ledger', 'County Courier', 'Valley Report', 'Ridgeline Today', 'Social post']


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+', text) if s.strip()]


def tidy(s):
    s = re.sub(r'\s+', ' ', s).strip(' ,')
    s = s[0].upper() + s[1:]
    return s if s[-1] in '.!?' else s + '.'


# ---------- edits: each returns the edited quote, or None if it does not apply to this sentence
def e_exact(s):
    return s


def e_trimmed(s):
    t = re.sub(r'^(?:Well, to sum up, |Good evening, and )', '', s)          # lead-in filler
    if t == s:
        t = re.sub(r', which is [^,.]*', '', s)                              # a 'which' clause that only adds detail
    return tidy(t) if t != s else None


CONTRACT = [('do not', "don't"), ('does not', "doesn't"), ('will not', "won't"), ('We are not', "We're not"), ('have never', "have never")]


def e_contraction(s):
    for a, b in CONTRACT:
        if a in s and a != b:
            return s.replace(a, b, 1)
    return None


def e_dropped_condition(s):
    m = re.search(r',?\s*(?:but\s+)?(?:only\s+)?\b(?:if|unless|provided|until)\b.*$', s)
    if not m:
        return None
    t = s[:m.start()]
    t = re.sub(r'\bonly\s+(?=go|be|happen)', '', t)
    return tidy(t) if len(t.split()) >= 4 else None


def e_dropped_negation(s):
    if not re.search(r'\b(not|never)\b', s):
        return None
    t = re.sub(r"\b(not|never)\s+", '', s, count=1)
    t = t.replace('does plan', 'plans').replace('do need', 'need')
    return tidy(t)


SCOPE = [(r' for most homeowners', ''), (r'^In some cases, ', ''), (r'^For now, ', ''), (r'^Most of the cost', 'The cost'),
         (r'^Some capital projects', 'Capital projects'), (r' in the downtown area', ''), (r'^Overall crime', 'Crime')]


def e_dropped_scope(s):
    for pat, rep in SCOPE:
        t = re.sub(pat, rep, s)
        if t != s:
            return tidy(t)
    return None


def e_truncated_contrast(s):
    m = re.search(r',\s*(?:but|although)\s+(?!only\b)(?!if\b)', s)
    if not m:
        return None
    t = s[:m.start()]
    return tidy(t) if len(t.split()) >= 4 else None


def e_number_change(s):
    m = re.search(r'(?<!April )\b(\d+)\b(?!\s*(?:st|nd|th))', s)
    if not m:
        return None
    n = int(m.group(1)); new = n + (1 if n < 5 else max(2, round(n * .25)))
    return s[:m.start()] + str(new) + s[m.end():]


SYNONYM = [(r'\brise\b', 'increase'), (r'\bexpand\b', 'grow'), (r'\bapproved\b', 'passed'), (r'\bprojected\b', 'expected'),
           (r'\bscheduled\b', 'set'), (r'\baveraged\b', 'were on average'), (r'\bdelayed\b', 'pushed back')]
ANTONYM = [(r'\brise\b', 'fall'), (r'\bexpand\b', 'shrink'), (r'\bsafe\b', 'unsafe'), (r'\bfallen\b', 'risen'),
           (r'\bbalanced\b', 'unbalanced'), (r'\bhigher\b', 'lower'), (r'\bfell\b', 'rose'), (r'\bdelayed\b', 'accelerated')]


def _swap(s, table):
    for pat, rep in table:
        t = re.sub(pat, rep, s, count=1)
        if t != s:
            return t
    return None


def e_synonym(s):            # NOT covered by the baseline's rules: meaning kept
    return _swap(s, SYNONYM)


def e_antonym(s):            # NOT covered by the baseline's rules: meaning reversed
    return _swap(s, ANTONYM)


EDITS = [('exact', e_exact, False), ('trimmed', e_trimmed, False), ('contraction', e_contraction, False),
         ('dropped_condition', e_dropped_condition, True), ('dropped_negation', e_dropped_negation, True),
         ('dropped_scope', e_dropped_scope, True), ('truncated_contrast', e_truncated_contrast, True),
         ('number_change', e_number_change, True),
         ('synonym', e_synonym, False), ('antonym', e_antonym, True)]
UNSEEN = {'synonym', 'antonym'}    # edit types the baseline rules were not written for

NOT_IN_SOURCE = [                 'We are closing two branch libraries this summer.',
                 'Property taxes will double for every homeowner.',
                 'The water plant failed its last state inspection.',
                 'The new fire station is already fully staffed and open.',
                 'Crime has risen every year since I took office.']

CONTRADICTS = [('The county will sell the fairgrounds property next year.', 'The county does not plan to sell the fairgrounds property.'),
               ('The budget requires new borrowing.', 'Well, to sum up, the budget is balanced without new borrowing.')]

HEAD = ['County budget session', 'Ridgeline budget', 'Commission meeting', 'Budget night in Ridgeline']


def piece(case_id, quote, credited, position, outlet):
    q = f'“{quote}”'
    who = credited.split()[-1] if credited else None
    if position == 'headline':
        headline, body = f'{credited}: {q}', f'{credited} spoke at the county budget session on March 14.'
    elif position == 'lede':
        headline, body = rng.choice(HEAD), f'{q} {credited} said at Thursday’s budget session. Officials took public comment for two hours.'
    else:
        headline = rng.choice(HEAD)
        body = (f'Residents filled the commission chambers on March 14. Several speakers asked about road repairs. '
                f'{credited} addressed the room. “We heard a lot of questions tonight,” one resident said afterward. '
                f'{who} said, {q}')
    return {'piece_id': case_id, 'headline': headline, 'body': body, 'outlet': outlet, 'published': '2026-03-' + str(rng.randint(15, 28))}


def main():
    cases, n = [], 0
    speakers = sorted({s['speaker'] for s in SRC['segments']})
    for si, seg in enumerate(SRC['segments']):
        for sent in sentences(seg['text']):
            for edit, fn, material in EDITS:
                q = fn(sent)
                if q is None or (edit != 'exact' and q == sent):
                    continue
                n += 1
                cid = f'C{n:04d}'
                pos = rng.choice(['headline', 'lede', 'body', 'body'])
                cases.append({'case_id': cid, 'piece': piece(cid, q, seg['speaker'], pos, rng.choice(OUTLETS)),
                              'gold': {'quote': q, 'source_sentence': sent, 'credited': seg['speaker'], 'true_speaker': seg['speaker'],
                                       'segment_index': si, 'position': pos, 'edit': edit, 'material': material, 'unseen': edit in UNSEEN,
                                       'status': 'differs' if material else 'closely_matches'}})
            # the exact sentence credited to someone else
            if rng.random() < .35:
                other = rng.choice([s for s in speakers if s != seg['speaker']])
                n += 1; cid = f'C{n:04d}'; pos = rng.choice(['lede', 'body'])
                cases.append({'case_id': cid, 'piece': piece(cid, sent, other, pos, rng.choice(OUTLETS)),
                              'gold': {'quote': sent, 'source_sentence': sent, 'credited': other, 'true_speaker': seg['speaker'],
                                       'segment_index': si, 'position': pos, 'edit': 'speaker_mismatch', 'material': True, 'status': 'differs'}})
    # Reader-benefit rule, graded: a quote whose wording is not in the source but which resembles a passage is shown
    # beside that closest related passage (status related_passage) rather than as a dead end; it is not counted as traced.
    for q, src_sent in CONTRADICTS:
        si = next(i for i, seg in enumerate(SRC['segments']) if src_sent in seg['text'])
        who = SRC['segments'][si]['speaker']
        n += 1; cid = f'C{n:04d}'; pos = rng.choice(['headline', 'lede', 'body'])
        cases.append({'case_id': cid, 'piece': piece(cid, q, who, pos, rng.choice(OUTLETS)),
                      'gold': {'quote': q, 'source_sentence': src_sent, 'credited': who, 'true_speaker': who, 'segment_index': si,
                               'position': pos, 'edit': 'contradicts_source', 'material': None, 'unseen': False, 'status': 'related_passage'}})
    for q in NOT_IN_SOURCE:
        n += 1; cid = f'C{n:04d}'; who = rng.choice(speakers); pos = rng.choice(['headline', 'lede', 'body'])
        cases.append({'case_id': cid, 'piece': piece(cid, q, who, pos, rng.choice(OUTLETS)),
                      'gold': {'quote': q, 'source_sentence': None, 'credited': who, 'true_speaker': None, 'segment_index': None,
                               'position': pos, 'edit': 'not_in_source', 'material': None, 'status': 'no_source_found'}})
    out = ROOT / 'data/cases.jsonl'
    out.write_text('\n'.join(json.dumps(c, ensure_ascii=False) for c in cases) + '\n', encoding='utf-8')
    from collections import Counter
    print(f'{len(cases)} cases -> {out}')
    print(dict(Counter(c['gold']['edit'] for c in cases)))


if __name__ == '__main__':
    main()

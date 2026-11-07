"""Neutral-language check. Every observation the tool shows a reader must pass; a hit is a defect.

Rules (Purpose and principles): observe, never judge; no intent. So no verdict words, and no words that
assign a motive or a choice to the author ("omitted", "cut", "twisted" imply someone decided to).
"""
import re

BANNED = [
    # verdicts
    'misleading', 'mislead', 'false', 'falsely', 'fake', 'untrue', 'lie', 'lies', 'lying', 'liar', 'hoax',
    'debunk', 'debunked', 'inaccurate', 'wrong', 'incorrect', 'bogus', 'fabricated', 'fabrication',
    'misinformation', 'disinformation', 'propaganda', 'conspiracy',
    # motive or deliberate action attributed to the author
    'distort', 'distorted', 'distortion', 'manipulate', 'manipulated', 'manipulation', 'twisted', 'spin',
    'cherry-picked', 'cherry-picking', 'deceptive', 'deceive', 'deliberately', 'intentionally', 'agenda',
    'omitted', 'omits', 'omission', 'hid', 'hides', 'hidden', 'suppressed', 'conveniently', 'out of context',
    # loaded intensifiers
    'blatant', 'egregious', 'outrageous', 'shocking',
]
_PAT = re.compile(r'(?<![\w-])(' + '|'.join(re.escape(w) for w in sorted(BANNED, key=len, reverse=True)) + r')(?![\w-])', re.I)


def violations(text: str) -> list[str]:
    return [m.group(0) for m in _PAT.finditer(text or '')]


def check(text: str) -> bool:
    return not violations(text)

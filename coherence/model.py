"""Shared data model. Every layer reads and writes these records; all are plain JSON when saved.

Vocabulary (kept neutral on purpose; see coherence/neutrality.py):
  Unit        a checkable piece of a media item: here, a direct quote and who it is credited to
  Source      a primary source: something traceable to a person, ideally with place, time and event
  Alignment   a unit matched to the passage of a source it corresponds to (or to nothing)
  Difference  one specific way the unit's wording differs from that passage
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional
import json

POSITIONS = ('headline', 'lede', 'pull_quote', 'caption', 'body', 'subheading')

STATUS = ('closely_matches', 'partly_matches', 'differs', 'related_passage', 'no_source_found', 'not_traced')
STATUS_TEXT = {'closely_matches': 'Closely matches source', 'partly_matches': 'Partly matches source',
               'differs': 'Differs from source',
               'related_passage': 'No matching passage; closest related passage shown', 'no_source_found': 'No source found',
               'not_traced': 'Not traced: words in quote marks with no speaker named'}
TRACED = ('closely_matches', 'partly_matches', 'differs')   # related passages are shown but not counted as traced

# Difference types. `material` = changes what the statement asserts (the material-change test).
DIFF_TYPES = {
    'none':              'identical wording',
    'trimmed':           'words removed that do not change the statement (filler, lead-in)',
    'outside_fragment':  'source words before or after a quoted fragment, outside the quote marks (the reporter\'s sentence may carry them)',
    'contraction':       'contraction or spelling variant',
    'dropped_condition': 'a condition in the source ("only if", "unless", "provided") is not in the unit',
    'dropped_negation':  'a negation in the source ("not", "never", "no") is not in the unit',
    'dropped_scope':     'a scope limit in the source ("some", "most", "for now") is not in the unit',
    'truncated_contrast':'the unit ends before a contrasting clause in the source ("but ...")',
    'number_change':     'a figure in the unit differs from the source',
    'speaker_mismatch':  'the passage belongs to a different speaker than the one credited',
    'other_wording':     'other wording differences',
    'reworded':          'wording differs; a meaning-comparison model reads both as saying the same thing',
    'meaning_differs':   'a meaning-comparison model reads the quote as saying something different from the source',
}
MATERIAL_TYPES = {'dropped_condition', 'dropped_negation', 'dropped_scope', 'truncated_contrast',
                  'number_change', 'speaker_mismatch', 'meaning_differs'}


@dataclass
class Segment:
    """One speaker turn in a source transcript."""
    speaker: str
    text: str
    timestamp: Optional[str] = None      # position in the recording, e.g. '00:14:32'


@dataclass
class Source:
    source_id: str
    kind: str                            # 'transcript', 'document', 'dataset', 'recording'
    segments: list[Segment]
    place: Optional[str] = None
    time: Optional[str] = None           # ISO date or datetime
    event: Optional[str] = None
    url: Optional[str] = None

    def attribution_completeness(self, speaker: Optional[str]) -> int:
        """How many of person, place, time, event are known (0-4). The primary-source rule needs the person."""
        return sum(bool(v) for v in (speaker, self.place, self.time, self.event))


@dataclass
class Unit:
    unit_id: str
    piece_id: str
    text: str                            # the quoted words, without quote marks
    attributed_to: Optional[str]
    position: str = 'body'               # one of POSITIONS (plus 'subheading')
    char_span: Optional[tuple] = None    # (paragraph index, end offset) of the closing quote mark in the body
    kind: str = 'full'                   # full | fragment (a few words inside the reporter's sentence) | subheading
                                         # | term (one or two words, no speaker named) | caption (video or image title)
    has_ellipsis: bool = False           # words marked as removed (... or \u2026) inside the quote
    paragraphs: int = 1                  # how many paragraphs the quote spans
    attribution_cue: Optional[str] = None  # name | role | pronoun | continuation | implied | None
    context: str = ''                    # the reporter's words around the quote in its paragraph
    attribution_basis: str = ''          # for inferred credits: the text that links a role to a name
    credit_level: str = ''               # quoted | attributed (author credits the words, no speech verb) | inferred | '' (none)


@dataclass
class Difference:
    type: str                            # key of DIFF_TYPES
    material: Optional[bool]             # None = interpretation uncertain
    unit_words: str = ''
    source_words: str = ''
    observation: str = ''                # neutral sentence shown to the reader


@dataclass
class Alignment:
    unit_id: str
    source_id: Optional[str]
    segment_index: Optional[int]
    source_span: Optional[tuple]         # character span inside that segment's text
    source_passage: str
    match_score: float                   # share of the quote's words found in the passage, in order (0-1)
    status: str                          # one of STATUS
    differences: list[Difference] = field(default_factory=list)
    matched_words: int = 0               # the count behind match_score: quote words found in the passage, in order
    quote_words: int = 0                 # words in the quote. Readers see only this count, never a percentage (Nov 10 2026)


@dataclass
class Piece:
    piece_id: str
    headline: str
    body: str
    outlet: Optional[str] = None
    published: Optional[str] = None
    units: list[Unit] = field(default_factory=list)


def to_json(obj) -> str:
    return json.dumps(asdict(obj), ensure_ascii=False)


def source_from_dict(d: dict) -> Source:
    d = dict(d); d['segments'] = [Segment(**s) for s in d['segments']]
    return Source(**d)

"""Meaning comparison (natural-language inference) for quotes the rules could not settle.

An NLI model reads two sentences, a premise (the source passage) and a hypothesis (the quote), and estimates three
probabilities: the quote FOLLOWS from the passage (entailment), CONTRADICTS it, or NEITHER (neutral).

It runs only where the rule-based layer left a gap: units whose status is "partly matches" (wording differs in a way
the rules cannot classify) and related passages. The rules stay in charge of everything they already handle.

    follows     >= follow_min       -> closely matches; the wording difference is recorded as non-material rewording
    contradicts >= contradict_min   -> differs; recorded as a material difference in meaning
    otherwise                       -> unchanged: left to the reader, with the model's reading shown

Both thresholds are deliberately high: a confident wrong call costs more than a deferral (design doc, Evaluation plan).

Usage:
    from coherence.meaning import TransformerNLI
    nli = TransformerNLI()                          # downloads the model on first use (CPU is fine)
    analyze(piece, source, meaning=nli)
"""
from __future__ import annotations

DEFAULT_MODEL = 'cross-encoder/nli-deberta-v3-small'
# Label order for models whose config only says LABEL_0..2 (checked against each model card).
KNOWN_ORDERS = {'cross-encoder/nli-deberta-v3-small': ('contradiction', 'entailment', 'neutral'),
                'cross-encoder/nli-deberta-v3-base': ('contradiction', 'entailment', 'neutral'),
                'cross-encoder/nli-roberta-base': ('contradiction', 'entailment', 'neutral')}


def _canon(label: str) -> str | None:
    l = label.lower()
    if l.startswith('entail'):
        return 'entailment'
    if l.startswith('contra'):
        return 'contradiction'
    if l.startswith('neutral'):
        return 'neutral'
    return None


class MeaningComparer:
    """Interface: return {'entailment': p, 'neutral': p, 'contradiction': p} for each (premise, hypothesis) pair."""
    name = 'base'

    def compare(self, pairs: list[tuple[str, str]]) -> list[dict]:
        raise NotImplementedError


class TransformerNLI(MeaningComparer):
    def __init__(self, model: str = DEFAULT_MODEL, batch_size: int = 16, label_order: tuple | None = None):
        import torch
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        self.torch, self.name, self.bs = torch, model, batch_size
        self.tok = AutoTokenizer.from_pretrained(model)
        self.model = AutoModelForSequenceClassification.from_pretrained(model).eval()
        id2label = self.model.config.id2label
        names = [_canon(str(id2label[i])) for i in range(len(id2label))]
        if None in names:                                   # config says LABEL_0..2: use the documented order
            order = label_order or KNOWN_ORDERS.get(model)
            if not order:
                raise ValueError(f'Cannot tell which output of {model} is entailment; pass label_order=(...)')
            names = list(order)
        if set(names) != {'entailment', 'neutral', 'contradiction'}:
            raise ValueError(f'{model} is not a 3-way NLI model (labels: {names})')
        self.names = names

    def compare(self, pairs):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(pairs), self.bs):
                batch = pairs[i:i + self.bs]
                enc = self.tok([p for p, _ in batch], [h for _, h in batch], return_tensors='pt',
                               truncation=True, max_length=256, padding=True)
                probs = self.torch.softmax(self.model(**enc).logits, -1).tolist()
                out += [dict(zip(self.names, p)) for p in probs]
        return out


def apply(results: list[dict], comparer: MeaningComparer, follow_min=0.85, contradict_min=0.85):
    """Refine 'partly matches' and related-passage results in place using the comparer. Returns the results."""
    from .model import Difference, STATUS_TEXT
    todo = [r for r in results if r['alignment'].status in ('partly_matches', 'related_passage')]
    if not todo:
        return results
    probs = comparer.compare([(r['alignment'].source_passage, r['unit'].text) for r in todo])
    for r, p in zip(todo, probs):
        al = r['alignment']
        r['meaning'] = {k: round(v, 3) for k, v in p.items()}
        f, c = p['entailment'], p['contradiction']
        if al.status == 'related_passage':           # never upgraded to a source; the reading is shown, nothing more
            reading = ('reads as consistent with' if f >= follow_min else
                       'reads as saying something different from' if c >= contradict_min else 'is unsure how this quote relates to')
            r['observations'].append(f'A meaning-comparison model {reading} the related passage '
                                     f'(follows {f:.0%}, contradicts {c:.0%}).')
            continue
        others = [d for d in al.differences if d.type == 'other_wording']
        if f >= follow_min and not any(d.material for d in al.differences):
            for d in others:
                d.type, d.material = 'reworded', False
            al.status = 'closely_matches'
        elif c >= contradict_min:
            al.differences.append(Difference('meaning_differs', True, '', '',))
            al.status = 'differs'
        r['label'] = STATUS_TEXT[al.status]
        from .pipeline import observation, reader_questions
        r['observations'] = [observation(d, None) for d in al.differences]
        r['observations'].append(f'Meaning comparison: follows from the source {f:.0%}, contradicts it {c:.0%} '
                                 f'(model: {comparer.name}).')
        r['questions'] = reader_questions(al)
    return results

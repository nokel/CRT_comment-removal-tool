"""Tiny slash classifier. Inference needs only the Python standard library."""
from functools import lru_cache
import json
import math
from pathlib import Path

STATES = ('code', 'quoted', 'raw', 'character')
CLASSES = ('code', 'line', 'block')


def features(state, following):
    """Input is a lexical state and a one-hot lookahead character class."""
    lookahead = {47: 0, 42: 1, 61: 2, 32: 3, 9: 3, 10: 3}.get(following, 4)
    return [int(s == state) for s in STATES] + [int(i == lookahead) for i in range(5)]


@lru_cache(maxsize=1)
def weights():
    return json.loads(Path(__file__).with_name('model.json').read_text())


def dense(x, w, b):
    return [bias + sum(a * v for a, v in zip(x, row)) for row, bias in zip(w, b)]


@lru_cache(maxsize=2048)
def predict(state, following):
    m = weights()
    h = [math.tanh(v) for v in dense(features(state, following), m['w1'], m['b1'])]
    logits = dense(h, m['w2'], m['b2'])
    best = max(logits)
    confidence = 1 / sum(math.exp(z - best) for z in logits)
    return CLASSES[logits.index(best)], confidence

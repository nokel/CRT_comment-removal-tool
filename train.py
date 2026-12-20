"""Rebuild the neural classifier with NumPy. No source files are read."""
import json
from pathlib import Path
import numpy as np
from classifier import CLASSES, STATES, features


def examples():
    # Labels describe the first slash in each snippet, including lookalikes.
    for snippet in ('x / y', 'f()/2', 'x /= 2', 'n/\td', 'n/\nd', 'x/(y+1)', 'a/b'):
        yield 'code', snippet, 'code'
    for text in ('todo', '', ' example', '/ docs', '! inner', 'a/b', ' λ'):
        yield 'code', '//' + text, 'line'
        yield 'code', '/*' + text + '*/', 'block'
    for state in STATES[1:]:
        for text in ('//', '/*', '/=', '/ ', '/a', '/2', '/\t', '/'):
            yield state, text, 'code'


def train():
    rows = list(examples())
    x = np.array([features(s, (t.split('/', 1)[1].encode() or b'\0')[0])
                  for s, t, _ in rows], dtype=float)
    y = np.eye(3)[[CLASSES.index(c) for _, _, c in rows]]
    rng = np.random.default_rng(137)
    a = rng.normal(0, .4, (x.shape[1], 12))
    b = np.zeros(12)
    c = rng.normal(0, .4, (12, 3))
    d = np.zeros(3)
    for _ in range(4000):
        h = np.tanh(x @ a + b)
        logits = h @ c + d
        p = np.exp(logits - logits.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        delta = (p - y) / len(rows)
        hidden = (delta @ c.T) * (1 - h*h)
        a -= .5 * x.T @ hidden
        b -= .5 * hidden.sum(axis=0)
        c -= .5 * h.T @ delta
        d -= .5 * delta.sum(axis=0)
    assert (p * y).sum(axis=1).min() > .99
    model = {'w1': a.T.tolist(), 'b1': b.tolist(), 'w2': c.T.tolist(), 'b2': d.tolist()}
    Path(__file__).with_name('model.json').write_text(json.dumps(model, indent=2) + '\n')
    print(f'Trained on {len(rows)} labeled examples, minimum training score {p.max(axis=1).min():.5f}')


if __name__ == '__main__':
    train()

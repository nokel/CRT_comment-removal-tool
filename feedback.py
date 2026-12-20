"""An editable, local nearest-neighbor model for verified comments."""
import json
import math
import os
from pathlib import Path
import re
import tempfile
import threading
from hashlib import sha256

DATA = Path(__file__).resolve().with_name('training.json')
_lock = threading.Lock()


def validate(rows):
    if not isinstance(rows, list) or len(rows) > 5000:
        raise ValueError('Use up to 5,000 training examples.')
    clean = {}
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Expected a list of training examples.')
        lang, text, label = (row.get(k) for k in ('language', 'text', 'label'))
        if (lang not in ('rust', 'c', 'cpp') or label not in ('keep', 'remove', 'code')
                or not isinstance(text, str) or not text.startswith(('//', '/*'))):
            raise ValueError('Invalid training example.')
        total += len(text.encode())
        if total > 4*1024*1024:
            raise ValueError('Training text exceeds 4 MiB.')
        clean[lang, text] = dict(language=lang, text=text, label=label)
    return list(clean.values())


def load():
    try:
        raw = DATA.read_bytes()
    except FileNotFoundError:
        raw = b'[]'
    return {'rows': validate(json.loads(raw)), 'revision': sha256(raw).hexdigest()}


def save(rows, revision):
    with _lock:
        if revision != load()['revision']:
            raise ValueError('Examples changed in another window. Reload before saving.')
        data = validate(rows)
        with tempfile.NamedTemporaryFile(dir=DATA.parent, mode='w', encoding='utf-8', delete=False) as tmp:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
        os.replace(tmp.name, DATA)
        return load()


def features(text):
    words = re.findall(r'\w+', text[:2048].casefold())
    if not words:
        return {}
    freq = {w: 1 for w in words[:80]}
    freq[words[0]] = 2
    norm = math.sqrt(sum(v*v for v in freq.values()))
    return {k: v/norm for k, v in freq.items()}


class Feedback:
    """One-nearest-neighbor with cosine similarity, partitioned by language and style."""
    def __init__(self, language):
        self.exact = {}
        self.index = {}
        for row in load()['rows']:
            if row['language'] != language:
                continue
            text, label = row['text'], row['label']
            self.exact[text] = label
            for word, weight in features(text).items():
                self.index.setdefault((text[:2], word), []).append((text, weight))

    def predict(self, text):
        if text in self.exact:
            return self.exact[text], 1.0
        if not self.index:
            return None
        scores = {}
        for word, weight in features(text).items():
            for candidate, v in self.index.get((text[:2], word), ()):
                scores[candidate] = scores.get(candidate, 0) + weight*v
        if not scores:
            return None
        top = max(scores.values())
        if top < .79:
            return None
        # Prefer preservation if equally similar examples have conflicting labels.
        best = {self.exact[t] for t, s in scores.items() if s >= top - 1e-8}
        return next(x for x in ('code', 'keep', 'remove') if x in best), round(top, 4)

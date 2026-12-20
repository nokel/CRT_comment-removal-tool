"""Propose comment byte ranges without access to the verification parser."""
import re
from classifier import predict

_SPECIAL = re.compile(rb"""[/'"]|r#{1,255}["]""")
_RAW_CPP = re.compile(rb'R"([^\s()\\]{0,16})\(')
_RAW_RS = re.compile(rb'r(#{0,255})"')
_RS_CHAR = re.compile(rb"'(?:\\(?:u\{[a-fA-F0-9_]+\}|x[\da-fA-F]{2}|.)|[\xc0-\xf7][\x80-\xbf]{1,3}|[^'\\\n])'")
_BLOCK = re.compile(rb'/\*|\*/')
_QUOTE = {q: re.compile(rb'\\(?:\r\n|[\s\S])|' + bytes([q])) for q in (34, 39)}


def _quoted_end(src, start):
    for match in _QUOTE[src[start]].finditer(src, start + 1):
        if match[0][0] != 92:
            return match.end()
    return len(src)


def _block_end(src, pos, rust):
    depth = 1
    for match in _BLOCK.finditer(src, pos + 2):
        if match[0] == b'*/':
            depth -= 1
            if not depth:
                return match.end()
        elif rust:
            depth += 1
        else:
            # In C, the star of an apparent nested opener can close the comment.
            k = src.find(b'*/', match.start() + 1)
            return k + 2 if k >= 0 else None
    return None


def _line_end(src, pos, rust):
    while True:
        k = src.find(b'\n', pos)
        if k < 0:
            return len(src)
        end = k - int(src[k-1:k] == b'\r')
        if rust or src[end-1:end] != b'\\':
            return end
        pos = k + 1


def _classify(src, i, state):
    label, score = predict(state, src[i+1] if i+1 < len(src) else 0)
    if score < .99 or (state != 'code' and label != 'code'):
        raise ValueError('Uncertain classification inside or near a literal.')
    return label


def proposals(src, lang):
    """Run inference at slashes. Consume predicted spans using the language's delimiters."""
    rust = lang == 'rust'
    pos = 0
    while m := _SPECIAL.search(src, pos):
        i = m.start()
        c = src[i]
        pos = i + 1
        if c == 47:
            kind = _classify(src, i, 'code')
            if kind == 'code':
                continue
            end = _line_end(src, i, rust) if kind == 'line' else _block_end(src, i, rust)
            if end is None:
                raise ValueError('Unterminated block comment.')
            yield i, end, kind
            pos = end
            continue

        # Read literal boundaries independently, including Rust lifetimes and C++ separators.
        state = 'quoted'
        if c == 39:
            state = 'character'
            if rust:
                char = _RS_CHAR.match(src, i)
                if not char:
                    continue
                pos = char.end()
            elif i and src[i-1] in b'0123456789ABCDEFabcdef' and src[i+1:i+2].isalnum():
                continue
            else:
                pos = _quoted_end(src, i)
        else:
            raw = None
            if rust and c == 114:
                raw = _RAW_RS.match(src, i)
            elif rust and i and src[i-1] == 114 and (i < 2 or not src[i-2:i-1].isalnum() or
                                                   src[i-2:i-1] in (b'b', b'c')):
                raw = _RAW_RS.match(src, i-1)
            elif lang == 'cpp' and i and src[i-1] == 82:
                raw = _RAW_CPP.match(src, i-1)
            if raw:
                state = 'raw'
                closer = b'"' + raw[1] if rust else b')' + raw[1] + b'"'
                stop = src.find(closer, raw.end())
                if stop < 0:
                    raise ValueError('Unterminated raw string.')
                pos = stop + len(closer)
            elif c == 34:
                pos = _quoted_end(src, i)
            else:
                pos = m.end() - 1
                continue
        slash = src.find(b'/', i, pos)
        while slash >= 0:
            _classify(src, slash, state)
            slash = src.find(b'/', slash + 1, pos)

"""Non-destructive, parser-checked comment removal. All positions are UTF-8 bytes."""
from hashlib import sha256
from pathlib import Path
import platform
import re
import sys
import subprocess

if (sys.implementation.name == 'cpython' and sys.version_info[:2] == (3, 13)
        and sys.platform == 'linux' and platform.machine() == 'x86_64'):
    sys.path.insert(0, str(Path(__file__).resolve().parent / 'vendor'))

import tree_sitter
import tree_sitter_c
import tree_sitter_cpp
import tree_sitter_rust
from detector import proposals
from feedback import Feedback
from exceptions import protections, DOCUMENT
from policy import validate

GRAMMARS = {key: tree_sitter.Language(mod.language()) for key, mod in
            [('c', tree_sitter_c), ('cpp', tree_sitter_cpp), ('rust', tree_sitter_rust)]}
COMMENTS = {'line_comment', 'block_comment', 'comment'}
LIMIT = 2 * 1024 * 1024


def as_bytes(code):
    if not isinstance(code, str):
        raise ValueError('Expected a UTF-8 source string.')
    src = code.encode('utf-8')
    if len(src) > LIMIT:
        raise ValueError('Source exceeds 2 MiB.')
    return src


def digest(data):
    return sha256(data).hexdigest()


def inspect_tree(root, src):
    """Record syntax structure, field names and exact non-comment leaf bytes."""
    spans = {}
    syntax = []
    cursor = root.walk()
    while True:
        n = cursor.node
        t = n.type
        if t in COMMENTS:
            a, b = n.start_byte, n.end_byte
            kind = 'line' if src[a:a+2] == b'//' else 'block'
            if kind == 'line':
                if src[b-1:b] == b'\n':
                    b -= 1
                if src[b-1:b] == b'\r':
                    b -= 1
            prefix = src[a:a+4]
            spans[(a, b, kind)] = (t != 'comment' and (
                prefix.startswith((b'//!', b'/*!')) or
                (prefix.startswith(b'///') and prefix != b'////') or
                (prefix.startswith(b'/**') and prefix not in (b'/***', b'/**/'))))
        else:
            # A file consisting only of comments can become an empty root.
            leaf = not n.child_count and n != root
            syntax.append((cursor.field_name, t, n.is_missing, n.is_error,
                           src[n.start_byte:n.end_byte] if leaf else None))
            if cursor.goto_first_child():
                continue
            syntax.append(None)
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                return syntax, spans
            syntax.append(None)


def protect_c(src, start, end):
    body = src[start:end]
    line = src[src.rfind(b'\n', 0, start)+1:start]
    if re.search(rb'\\[ \t]*$', line) or re.search(rb'\\[ \t]*\r?\n', body):
        return 'A line splice could change preprocessing.'
    if b'\n' in body:
        # Preserving internal newlines must not end or create a directive.
        tail = src[end:].split(b'\n', 1)[0]
        if (b'#' in line or b'%:' in line or b'#' in tail or b'%:' in tail
                or b'\\\n' in src or b'\\\r\n' in src):
            return 'Multiline comment near a preprocessing directive or continuation.'
    return None


def replacement(src, a, b):
    breaks = b''.join(re.findall(rb'\r?\n', src[a:b]))
    if breaks:
        return breaks
    if a and b < len(src) and not src[a-1:a].isspace() and not src[b:b+1].isspace():
        return b' '
    return b''


def apply_edits(src, spans):
    out = bytearray()
    undo = []
    prev = 0
    for a, b, _ in spans:
        gap = replacement(src, a, b)
        # Do not leave trailing spaces before a newline. An include directive
        # with a trailing space can also confuse the C grammar.
        if b == len(src) or src[b:b+1] in (b'\r', b'\n'):
            while a > prev and src[a-1] in (9, 32):
                a -= 1
        out.extend(src[prev:a])
        undo.append([len(out), len(gap), src[a:b].decode()])
        out.extend(gap)
        prev = b
    out.extend(src[prev:])
    return bytes(out), {'original': digest(src), 'cleaned': digest(out), 'edits': undo}


def restore(code, undo):
    data = as_bytes(code)
    if not isinstance(undo, dict) or undo.get('cleaned') != digest(data):
        raise ValueError('Cleaned text has changed or the undo record does not match.')
    edits = undo.get('edits')
    if not isinstance(edits, list):
        raise ValueError('Invalid undo record.')
    out = bytearray()
    prev = 0
    for entry in edits:
        if not isinstance(entry, list) or len(entry) != 3:
            raise ValueError('Invalid undo entry.')
        pos, size, text = entry
        if (type(pos) is not int or type(size) is not int or not isinstance(text, str)
                or not prev <= pos <= len(data) or not 0 <= size <= len(data) - pos):
            raise ValueError('Invalid undo offsets.')
        out.extend(data[prev:pos])
        out.extend(text.encode())
        if len(out) > LIMIT:
            raise ValueError('Restored source exceeds 2 MiB.')
        prev = pos + size
    out.extend(data[prev:])
    if len(out) > LIMIT or digest(out) != undo.get('original'):
        raise ValueError('Undo record failed its integrity check.')
    return out.decode()


def rust_parses(src):
    if sys.platform != 'linux' or platform.machine() != 'x86_64':
        return False
    checker = Path(__file__).resolve().parent / 'rustcheck' / 'verify-linux-x86_64'
    try:
        return subprocess.run([checker], input=src, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=8).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def process(code, language, *, remove_docs=True, detect_only=False, decisions=None, allow=None):
    choices = validate([] if allow is None else allow)
    if not isinstance(language, str) or language not in GRAMMARS:
        raise ValueError('Language must be rust, c or cpp.')
    if type(remove_docs) is not bool:
        raise ValueError('remove_docs must be a boolean.')
    src = as_bytes(code)
    result = {'status': 'unchanged', 'language': language, 'comments': [], 'removed': 0,
              'warnings': []}
    if not detect_only:
        result.update(code=code, undo=None)

    def rollback(reason):
        result['status'] = 'rolled_back'
        result['warnings'].append(reason)
        for comment in result['comments']:
            comment['action'] = 'kept'
        return result

    if b'\0' in src or re.search(rb'\r(?!\n)', src):
        return rollback('NUL bytes or bare carriage returns make comment boundaries ambiguous.')
    if language != 'rust' and (b'??/' in src or re.search(rb'\\[ \t]+\r?\n', src)):
        return rollback('Ambiguous C/C++ line continuation.')
    parser = tree_sitter.Parser(GRAMMARS[language])
    root = parser.parse(src).root_node
    if root.has_error and (language != 'rust' or not rust_parses(src)):
        return rollback('Input has a syntax error or unsupported syntax. Original retained.')
    result['parser'] = 'tree-sitter + syn' if root.has_error else 'tree-sitter'
    before, parsed = inspect_tree(root, src)
    try:
        proposed = set(proposals(src, language))
    except ValueError as error:
        return rollback(str(error))
    if proposed - parsed.keys():
        result['warnings'].append('Parser did not confirm one or more model proposals. Those spans were kept.')
    exceptions = protections(root, src, language, parsed, choices)
    feedback = Feedback(language)
    selected = []
    line, prev = 1, 0
    kept = []
    for key, doc in parsed.items():
        a, b, kind = key
        line += src.count(b'\n', prev, a)
        prev = a
        reason = None
        if key not in proposed:
            reason = 'Model and parser did not agree.'
        elif doc and not remove_docs:
            reason = 'Rust documentation is protected.'
        elif language != 'rust':
            reason = protect_c(src, a, b)
        if not reason and key in exceptions:
            reason = 'Allowed by ' + exceptions[key] + '.'
        item = {'start': a, 'end': b, 'line': line, 'kind': kind, 'doc': doc,
                'locked': bool(reason)}
        if key in exceptions:
            item['exception'] = exceptions[key]
        if not reason:
            strict_doc = 'api_docs' in choices and DOCUMENT.match(src, a, b)
            match = None if strict_doc else feedback.predict(src[a:b].decode())
            decision = match[0] if match else 'remove'
            if match:
                item.update(learned=decision, similarity=match[1])
            if decisions is not None:
                decision = decisions.get(str(a), decision)
            if decision not in ('keep', 'remove', 'code'):
                raise ValueError('Unknown review decision.')
            if decision != 'remove':
                reason = 'Marked as code.' if decision == 'code' else 'Keep preference.'
            item['decision'] = decision
        item['action'] = 'kept' if reason else 'eligible' if detect_only else 'removed'
        if reason:
            item['reason'] = reason
            kept.append(src[a:b])
        else:
            selected.append(key)
        result['comments'].append(item)
    if detect_only:
        result['status'] = 'detected'
        return result
    if not selected:
        return result

    # A candidate is never returned until all checks and a full undo succeed.
    candidate, undo = apply_edits(src, selected)
    new_root = parser.parse(candidate).root_node
    after, left = inspect_tree(new_root, candidate)
    if (new_root.has_error != root.has_error or before != after or
            (root.has_error and not rust_parses(candidate)) or
            [candidate[a:b] for a, b, _ in left] != kept):
        return rollback('Syntax, token text or protected comments changed. All edits reversed.')
    try:
        clean = candidate.decode()
        if restore(clean, undo) != code:
            raise ValueError()
    except ValueError:
        return rollback('Could not restore the exact original. All edits reversed.')
    result.update(status='verified', code=clean, undo=undo, removed=len(selected))
    return result

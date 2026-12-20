"""Conservative exceptions for already verified comment spans."""
import re

DOCUMENT = re.compile(rb"(?:///(?!/)|//!|/\*\*(?![*/])|/\*!)")
FILLER = re.compile(
    r"\b(?:this (?:will|is|helps?|matters|makes?|returns?|provides?)|helpful|helps? (?:the|a|an) "
    r"|for (?:later use|the user|the caller|this (?:function|operation))|it (?:works|fails|succeeds)"
    r"|(?:caller|user) must (?:understand|know|remember|be aware)|this (?:function|method|helper|class|routine|module) (?:is|will|helps?|allows?|provides?)"
    r"|(?:this|it|which) (?:will )?(?:helps?|makes? it|ensures?|allows?|is used)"
    r"|helps? (?:to|you|users|developers)|for (?:better )?(?:clarity|readability|convenience)"
    r"|todo|fixme|tbd|placeholder|lorem ipsum|self.explanatory|as needed|does what it says)\b", re.I)
HEADING = re.compile(r"^#{1,6}\s+(errors?|panics?|safety|returns?|arguments?|parameters?)\s*$", re.I)
PARAM = re.compile(r"^[@\\]param(?:\[[^\]]+\])?\s+(\w+)\b\s*[-:]?", re.I)
BOUND = re.compile(r"\b(?:bytes?|milliseconds?|seconds?|nanoseconds?|microseconds?|kilobytes?|"
                   r"kilometers?|degrees?|radians?|utf-?8|little.endian|big.endian|inclusive|exclusive|"
                   r"zero.based|one.based|nul.terminated|null.terminated|non.null|non.zero|"
                   r"positive|negative|aligned|initialized|non.overlapping)\b", re.I)
OUTCOME = re.compile(r"\b(?:returns?|errors?|fails?|panics?|throws?|raises?|yields?|rejects?|"
                     r"invalidates?|blocks?|expires?|truncates?|overwrites?|skips?)\b", re.I)
CONDITION = re.compile(r"\b(?:if|when|unless|until|after|before|on)\b\s+(.+)", re.I)
OWNERSHIP = re.compile(r"\b(?:takes ownership of|transfers ownership|caller (?:must|owns|retains)|"
                       r"valid (?:until|for)|borrowed from|must (?:outlive|remain|not overlap|be freed)|"
                       r"not thread.safe|thread.safe|holds? the lock|must be called (?:before|after|from))\b", re.I)
RANGE = re.compile(r"(?:\b(?:at least|at most|between|less than|greater than|up to|maximum|minimum)\s+\d|"
                   r"\d\s*(?:\.\.|[-–]|to )\s*\d|[<>]=?\s*\d)")
SPDX = re.compile(r"SPDX-License-Identifier: (?:MIT|Apache-2\.0|BSD-[23]-Clause|MPL-2\.0|ISC|"
                  r"LGPL-[23]\.\d-(?:only|or-later)|GPL-[23]\.0-(?:only|or-later)|"
                  r"MIT OR Apache-2\.0|Apache-2\.0 OR MIT)")
RUST_ITEMS = {"function_item", "function_signature_item", "struct_item", "enum_item", "trait_item",
              "type_item", "const_item", "static_item", "mod_item", "union_item", "field_declaration"}
C_ITEMS = {"declaration", "function_definition", "field_declaration", "type_definition",
           "struct_specifier", "enum_specifier", "class_specifier", "template_declaration"}


def body(raw):
    text = raw.decode()
    if text.startswith("/*"):
        text = text[:-2]
    text = text[3:] if DOCUMENT.match(raw) else text[2:]
    return "\n".join(re.sub(r"^\s*\* ?", "", line).strip() for line in text.splitlines()).strip()


def parameter_names(node):
    target = node
    for _ in range(12):
        params = target.child_by_field_name('parameters')
        if params is not None:
            for param in params.named_children:
                field = param.child_by_field_name('declarator') or param.child_by_field_name('pattern')
                while field is not None:
                    if field.type == 'identifier':
                        yield field.text.decode()
                        break
                    field = field.child_by_field_name('declarator')
            return
        target = target.child_by_field_name('declarator')
        if target is None:
            return


def has_return_value(node, lang):
    if lang == 'rust':
        result = node.child_by_field_name('return_type')
        return result is not None and result.text not in (b'()', b'!')
    result = node.child_by_field_name('type')
    decl = node.child_by_field_name('declarator')
    return (result is not None and (result.text != b'void' or
            decl is not None and decl.type == 'pointer_declarator'))


def concrete(line, params, returns):
    if FILLER.search(line):
        return False
    line = line.replace('`', '').strip()
    if re.match(r'^(?:[@\\])?(?:returns?|retval)\b', line, re.I) and not returns:
        return False
    if re.search(r'\b(?:it is (?:in)?valid|as expected|the (?:count|number) of bytes[.]?$)', line, re.I):
        return False
    tag = PARAM.match(line)
    if tag:
        if tag[1] not in params:
            return False
        line = line[tag.end():].strip()
    prefix = re.match(r'^[@\\](return[s]?|throws?|exception|pre|post|brief|retval)\s+', line, re.I)
    if prefix:
        line = line[1:]
    if not re.search(r'[a-zA-Z]', line):
        return False
    words = re.findall(r"\w+", line)
    if len(words) < (1 if tag else 3):
        return False
    if re.match(r'^(?:returns?|yields?) (?:a |the )?(?:value|data|result|status) (?:when|if|for|on)', line, re.I):
        return False
    if OWNERSHIP.search(line) or RANGE.search(line):
        return True
    if BOUND.search(line):
        unit_detail = re.search(
            r'\d|\b(?:must|requires?|expects?|including|excluding|measured|written|consumed|'
            r'read|remaining|allocated|since|maximum|minimum|duration|timeout|offset|length|'
            r'capacity|size|precision|interval|resolution|indexed|encoded)\b', line, re.I)
        if tag or unit_detail or re.match(r'^returns? .+ in \w+', line, re.I):
            return True
    condition = CONDITION.search(line)
    if OUTCOME.search(line) and condition:
        tail = condition[1].strip(" .,;:")
        if re.fullmatch(r"(?:an? )?(?:error|failure|success|needed|necessary|invalid|"
                        r"something goes wrong|something happens|any reason|unknown reasons)", tail, re.I):
            return bool(re.search(r'\b(?:NULL|nullptr|None|false|true|\d+)\b', line))
        if re.fullmatch(r'(?:EOF|overflow|underflow|timeout|E[A-Z]+)', tail):
            return True
        return bool(re.search(
            r'[<>=]|\d|\b(?:is|are|has|have|does|cannot|fails?|exceeds?|contains?|'
            r'empty|missing|invalid|full|null|zero|exists?|expired|closed|found|exhausted|'
            r'bounds|negative|unavailable|denied|overflows?|underflows?|match|matches|'
            r'complete[s]?|cancelled|canceled|dropped|freed|reallocated)\b', tail, re.I)
            and len(re.findall(r'\w+', tail)) >= 2)
    return False


def declaration(node, lang):
    owner = node.parent
    if lang == "rust":
        if node.type not in RUST_ITEMS:
            return False
        public = any(child.type == "visibility_modifier" and child.text == b"pub" for child in node.children)
        if owner and owner.type == "declaration_list" and owner.parent.type == "trait_item":
            return any(c.text == b"pub" for c in owner.parent.children if c.type == "visibility_modifier")
        return public
    if node.type not in C_ITEMS or owner is None:
        return False
    if owner.type not in {"translation_unit", "declaration_list", "field_declaration_list"}:
        return False
    if any(c.type == "storage_class_specifier" and c.text == b"static" for c in node.children):
        return False
    if owner.type == 'field_declaration_list' and lang == 'cpp':
        access = node.prev_named_sibling
        while access and access.type != 'access_specifier':
            access = access.prev_named_sibling
        return access.text == b'public' if access else owner.parent.type != 'class_specifier'
    return True


def approved_docs(root, src, lang, parsed):
    by_start = {a: (a, b, kind) for a, b, kind in parsed if DOCUMENT.match(src, a, b)}
    if not by_start:
        return set()
    kept = set()
    todo = [root]
    while todo:
        parent = todo.pop()
        group = []
        last = None
        for node in parent.named_children:
            a = node.start_byte
            if last is not None and (src[last:a].strip() or src.count(b'\n', last, a) > 1):
                group.clear()
            key = by_start.get(a)
            if key and node.type in ('comment', 'line_comment', 'block_comment'):
                if src[src.rfind(b'\n', 0, a)+1:a].strip():
                    group.clear()
                    continue
                if lang == 'rust' and src[a+2:a+3] == b'!':
                    group.clear()
                    continue
                group.append(key)
                last = key[1]
                continue
            if group and node.type == 'attribute_item' and lang == 'rust':
                last = node.end_byte
                continue
            if group and declaration(node, lang):
                params = set(parameter_names(node))
                returns = has_return_value(node, lang)
                pending = []
                for item in group:
                    data = body(src[item[0]:item[1]])
                    if HEADING.fullmatch(data) or not data:
                        pending.append(item)
                        continue
                    lines = [s.strip() for s in data.splitlines() if s.strip() and not HEADING.fullmatch(s)]
                    statements = [s for line in lines for s in re.split(r'(?<=[.!?])\s+', line)]
                    if statements and all(concrete(s, params, returns) for s in statements):
                        kept.update(pending)
                        kept.add(item)
                    pending.clear()
            group.clear()
            last = None
            if node.named_child_count and node.type not in ('comment', 'line_comment', 'block_comment'):
                todo.append(node)
    return kept


def protections(root, src, lang, parsed, choices):
    result = {}
    if 'api_docs' in choices:
        for key in approved_docs(root, src, lang, parsed):
            result[key] = 'api_docs'
    if 'spdx' in choices or 'format_directives' in choices:
        for key in parsed:
            a, b, _ = key
            raw = src[a:b]
            if DOCUMENT.match(raw) or len(raw) > 180 or b'\n' in raw:
                continue
            text = body(raw)
            if 'spdx' in choices and SPDX.fullmatch(text):
                result[key] = 'spdx'
            if ('format_directives' in choices and lang in ('c', 'cpp')
                    and text in ('clang-format on', 'clang-format off')):
                result[key] = 'format_directives'
    return result

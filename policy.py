"""Small, source-free instructions and opt-in comment exceptions."""

OPTIONS = {
    "api_docs": (
        "Only document a real public API contract absent from its signature. Use attached "
        "rustdoc or Doxygen for verified failure conditions, units, bounds, ownership or "
        "safety requirements. Omit guesses, summaries, purpose claims and filler."
    ),
    "format_directives": "Allow required clang-format on/off markers only.",
    "spdx": "Allow a required, known SPDX license identifier only. Never invent a license.",
}

BOOTSTRAP = (
    "Before drafting any code, edits or snippets, call crt.get_generation_policy({}) once "
    "per task and follow it. Pass allow only for user-authorized exceptions. Reuse the "
    "result unless permissions change. If unavailable, omit new comments and docstrings. "
    "Preserve existing comments unless asked to remove them."
)


def validate(allow):
    if (not isinstance(allow, list) or len(allow) > len(OPTIONS)
            or any(not isinstance(a, str) or a not in OPTIONS for a in allow)
            or len(set(allow)) != len(allow)):
        raise ValueError("allow must be a list of unique choices from " + ", ".join(OPTIONS))
    return tuple(key for key in OPTIONS if key in allow)


def generation_policy(allow):
    choices = validate(allow)
    rule = ("Generate code directly without new comments or docstrings. "
            "Preserve existing comments unless asked. Never draft then strip.")
    if choices:
        rule += " Exceptions: " + " ".join(OPTIONS[k] for k in choices)
    return rule

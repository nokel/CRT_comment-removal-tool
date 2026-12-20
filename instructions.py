"""Install one reversible instruction in an agent's startup guidance."""
import os
from pathlib import Path
import tempfile

from policy import BOOTSTRAP

START = "<!-- crt:begin -->"
END = "<!-- crt:end -->"
BLOCK = f"{START}\n{BOOTSTRAP}\n{END}"


def destination(client):
    if client == "codex":
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        override = home / "AGENTS.override.md"
        if override.is_file() and override.read_bytes().strip():
            return override
        return home / "AGENTS.md"
    if client == "claude":
        return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "CLAUDE.md"
    raise ValueError("Unknown instruction destination")


def plan(path, remove=False):
    if path.is_symlink():
        raise ValueError(f"Instruction file is a symlink. Review {path} manually.")
    data = path.read_bytes() if path.exists() else b""
    text = data.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    block = BLOCK.replace("\n", nl)
    if START in text or END in text:
        if text.count(START) != 1 or text.count(END) != 1 or block not in text:
            raise ValueError(f"Edited or duplicate crt instructions. Review {path}.")
        start = text.index(block)
        end = start + len(block)
        if start and text[start-1] != "\n" or text[end:] and not text[end:].startswith(nl):
            raise ValueError(f"Unexpected crt markers. Review {path}.")
        if not remove:
            return data, data
        return data, (text[:start] + text[end:].removeprefix(nl)).encode()
    if remove:
        return data, data
    separator = nl if text and not text.endswith("\n") else ""
    return data, (text + separator + block + nl).encode()


def update(path, before, after):
    if before == after:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(after)
        if path.exists():
            tmp.chmod(path.stat().st_mode & 0o777)
        if path.is_symlink() or (path.read_bytes() if path.exists() else b"") != before:
            raise ValueError(f"File changed during installation. Retry after reviewing {path}.")
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)

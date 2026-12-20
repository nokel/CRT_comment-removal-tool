#!/usr/bin/env python3
"""Test crt, generate config fragments, or register it with a local MCP client."""
import argparse
import json
from pathlib import Path
from instructions import BLOCK, destination, plan, update
from policy import BOOTSTRAP, generation_policy
import shutil
import subprocess
import sys

SERVER = Path(__file__).resolve().with_name("crt.py")
COMMAND = sys.executable
ARGS = ["-B", str(SERVER), "mcp"]
EXPECTED = {"get_generation_policy", "detect_comments", "remove_comments", "restore_comments"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def probe():
    source = 'const char *url = "https://example.org"; // crt setup check\n'
    expected = 'const char *url = "https://example.org";\n'

    def call(name, **arguments):
        return "tools/call", {"name": name, "arguments": arguments}

    # Each exchange is independent. A new process must also be able to undo.
    def exchange(*calls):
        messages = [
            {"id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-11-25", "capabilities": {},
                "clientInfo": {"name": "crt-setup", "version": "1"}}},
            {"method": "notifications/initialized", "params": {}},
            {"id": 2, "method": "tools/list", "params": {}},
        ]
        for i, (method, params) in enumerate(calls, 3):
            messages.append({"id": i, "method": method, "params": params})
        payload = "".join(json.dumps(dict(m, jsonrpc="2.0")) + "\n" for m in messages)
        p = subprocess.run([COMMAND, *ARGS], input=payload, capture_output=True,
                           text=True, timeout=20)
        require(p.returncode == 0, f"Server failed. Run {COMMAND} -B {SERVER} --help to diagnose.")
        replies = {r["id"]: r["result"] for r in map(json.loads, p.stdout.splitlines())}
        require(replies[1]["serverInfo"]["name"] == "crt", "Unexpected server identity.")
        require(replies[1].get("instructions") == BOOTSTRAP, "Missing pre-generation instructions.")
        require({t["name"] for t in replies[2]["tools"]} == EXPECTED, "Unexpected tool list.")
        results = [replies[i] for i in range(3, 3+len(calls))]
        require(not any(r.get("isError") for r in results), "An MCP test call failed.")
        return [r["structuredContent"] for r in results]

    preflight, = exchange(call("get_generation_policy"))
    require(preflight["policy"] == generation_policy([]), "Unexpected generation policy.")
    detected, clean = exchange(call("detect_comments", code=source, language="c"),
                               call("remove_comments", code=source, language="c"))
    require(len(detected["comments"]) == 1, "Expected one comment outside the URL.")
    require(clean["status"] == "verified" and clean["code"] == expected,
            "Unexpected removal result. Check personal C labels for '// crt setup check'.")
    restored, = exchange(call("restore_comments", code=clean["code"], undo=clean["undo"]))
    require(restored["code"] == source, "Undo did not return the original.")


def command_for(client):
    path = shutil.which(client)
    require(path, f"{client} is not on PATH. Install its CLI or generate a JSON fragment.")
    return path


def inspect(client, path):
    argv = [path, "mcp", "get", "crt"]
    if client == "codex":
        argv.append("--json")
    result = subprocess.run(argv, text=True, capture_output=True, timeout=50)
    if result.returncode:
        message = result.stderr + result.stdout
        if ('No MCP server named "crt"' in message or "No MCP server named 'crt'" in message):
            return False
        raise RuntimeError(f"Could not inspect registration. Run {client} mcp get crt.")
    if client == "codex":
        obj = json.loads(result.stdout)
        t = obj["transport"]
        same = (obj.get("enabled") and t.get("type") == "stdio"
                and t.get("command") == COMMAND and t.get("args") == ARGS)
    else:
        lines = {s.strip() for s in result.stdout.splitlines()}
        same = (f"Command: {COMMAND}" in lines and "Args: " + " ".join(ARGS) in lines
                and any(s.startswith("Scope: User") for s in lines))
        if same:
            require(any(s.startswith("Status:") and "Connected" in s for s in lines),
                    "Claude entry exists, but connection failed. Inspect claude mcp get crt.")
    require(same, f"Existing crt registration differs or is disabled. Review {client} mcp get crt.")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["check", "instructions", "codex", "claude", "json", "vscode", "opencode"])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Install MCP and the startup instruction")
    mode.add_argument("--remove-instructions", action="store_true", help="Remove only the managed instruction")
    args = parser.parse_args()
    name = args.target
    if (args.apply or args.remove_instructions) and name not in ("codex", "claude"):
        parser.error("Only codex and claude support configuration changes")
    if name == "instructions":
        print(BLOCK)
        return
    if args.remove_instructions:
        path = destination(name)
        update(path, *plan(path, remove=True))
        print(f"Managed instruction absent from {path}. MCP registration unchanged.")
        return
    probe()
    print("PASS: pre-generation policy, detection, removal, URL preservation and cross-process undo.", file=sys.stderr)
    if name == "check":
        return
    entry = {"command": COMMAND, "args": ARGS}
    if name in ("json", "vscode", "opencode"):
        if name == "opencode":
            cfg = {"mcp": {"servers": {"crt": {"type": "local", "command": [COMMAND, *ARGS]}}}}
        else:
            cfg = {"servers" if name == "vscode" else "mcpServers": {"crt": dict(entry, type="stdio")}}
        print(json.dumps(cfg, indent=2))
        return
    client = command_for(name)
    path = destination(name)
    before, after = plan(path)
    present = inspect(name, client)
    if not args.apply:
        print(f"MCP registration: {'matched' if present else 'missing'}")
        print(f"Startup policy: {'installed' if before == after else 'missing'} at {path}")
        if not present or before != after:
            print("Use --apply to install the missing parts.")
            sys.exit(1)
        return
    if not present:
        options = ["--scope", "user", "--transport", "stdio"] if name == "claude" else []
        result = subprocess.run([client, "mcp", "add", *options, "crt", "--", COMMAND, *ARGS], timeout=50)
        require(result.returncode == 0 and inspect(name, client),
                f"Could not confirm the registration. Run {name} mcp get crt.")
    update(path, before, after)
    require(path.read_bytes() == after, "Startup instruction verification failed.")
    print(f"Verified {name} MCP and startup policy in {path}. Start a new session.")


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"crt setup stopped: {error}")

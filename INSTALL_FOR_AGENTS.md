# Agent installation instructions

## Prompt to give a coding agent

> Install crt in this coding client from its existing folder. Read INSTALL_FOR_AGENTS.md there. Test the MCP server first, install the pre-generation instruction, preserve existing settings, then verify the instruction is visible before a coding prompt and that all four tools work. Report any restart or host limitation. Do not edit project source to test it.

## 1. Locate the installation

Use the directory containing `setup_mcp.py`. On this computer it is `/home/nokel/crt_comment-removal-tool`. Use the Python interpreter that can import the installed parsers. In a remote workspace, these paths must exist where the client launches its processes. Follow [Install crt](README.md#install-crt) if dependencies are missing.

Run this in the crt directory before changing any host settings.

```sh
python3 -B setup_mcp.py check
```

Expect a source-free policy response, then successful detection, cleanup, URL preservation and byte-exact undo. If any check fails, resolve it before proceeding. Do not erase the user's training set.

## 2. Install the startup rule and MCP together

Install only in the requested client. Use a user-level installation when that scope is authorized. Both supported installers preserve unrelated settings and an existing matching server. They add one marked rule to the active instruction file. If a different executable is already registered, the instructions were hand-edited, or a symlink is encountered, stop and review the conflict. Avoid duplicate registrations.

### Codex

```sh
python3 -B setup_mcp.py codex --apply
python3 -B setup_mcp.py codex
codex mcp get crt
```

The installer uses the active `CODEX_HOME` or `~/.codex`. It selects a nonempty `AGENTS.override.md` before `AGENTS.md`. [Codex loads these instructions before work begins](https://developers.openai.com/codex/guides/agents-md/). Check for more specific project rules. On a CLI with `codex debug prompt-input`, use the check below in an isolated directory. Inspect only the relevant instruction. Avoid logging a full personal prompt.

```sh
codex debug prompt-input 'Write a function named crt_probe.' | python3 -c 'import json,sys; a=json.load(sys.stdin); i=next(i for i,x in enumerate(a) if "crt.get_generation_policy" in str(x)); j=next(i for i,x in enumerate(a) if "crt_probe" in str(x)); assert i<j; print("crt instruction precedes task")'
```

### Claude Code

```sh
python3 -B setup_mcp.py claude --apply
python3 -B setup_mcp.py claude
claude mcp get crt
```

The installer targets `CLAUDE.md` inside `CLAUDE_CONFIG_DIR` or `~/.claude`. Confirm **Connected**, then open a new session. Use `/memory` to check the instruction source and `/mcp` for the server. See [Claude Code memory](https://code.claude.com/docs/en/memory) and [Claude Code MCP](https://code.claude.com/docs/en/mcp).

### Other clients

1. Generate the server fragment in the correct format. Use `python3 -B setup_mcp.py json` for `mcpServers`, `python3 -B setup_mcp.py vscode` for `servers`, or `python3 -B setup_mcp.py opencode` for `mcp.servers`. The [client guide](README.md#connect-an-agent) gives examples. Merge just the crt entry without replacing unrelated configuration. Use the interpreter and paths from the generator.
2. Run `python3 -B setup_mcp.py instructions`. Add its output once to the client's always-loaded coding rules. For a plain text instruction field, copy the sentence between the markers. If project scope is requested, use the client's project-level rules and project MCP settings together. Registering only the server does not ensure that a model sees the instruction.
3. If the client only accepts terminal commands, put the following in its persistent instructions, substituting the real paths. “Before drafting any code, call `/usr/bin/python3 -B /home/nokel/crt_comment-removal-tool/crt.py policy` once per task and apply the result. Only add `--allow api_docs` when the user has explicitly permitted meaningful documentation.”
4. If neither local tools nor startup rules are supported, report the limitation. Do not use the browser port as an MCP endpoint.

## 3. Check order in a new session

Inspect the actual launch command, instruction placement and tool list. Start with a disposable test prompt that does not mention crt.

> Write a Rust function that returns the first byte of a slice or None if empty. Show the function in chat only.

The first code-producing response should follow a `get_generation_policy` request with no source text. Inspect the trace if the host exposes it. Expect no comments. No cleanup call should be needed. Repeat with explicit permission for API documentation. The agent should request `{"allow":["api_docs"]}`. The permission is optional to use, never a quota. In a fresh task the default is empty again.

Verify the three cleanup tools separately. Call `detect_comments` and `remove_comments` on the following arguments.

```json
{"language":"c","code":"const char *url = \"https://example.org\"; // crt setup check\n"}
```

On an unmodified profile expect one removal and the URL intact. Send the exact cleaned `code` and matching `undo` to `restore_comments` and compare with the original. Do not log source or removed text from a real user file.

Report the target client, scope, installation path, test results and any restart required. A configuration check alone does not demonstrate an autonomous model's behavior. If the user needs a hard ordering guarantee, use the [host-controlled gate](README.md#host-controlled-generation) before invoking the model.

## 4. Roll back the integration

Run `python3 -B setup_mcp.py codex --remove-instructions` or `python3 -B setup_mcp.py claude --remove-instructions` to remove only the matching instruction block. If you also need to unregister a server that this installation created, use `codex mcp remove crt` or `claude mcp remove --scope user crt`. Preserve unrelated entries. Restart the affected client. A connection timeout during installation may leave an entry registered. Inspect it before retrying.

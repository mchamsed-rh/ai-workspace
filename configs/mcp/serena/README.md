# Serena REPL for OpenCode and Codex

[Server inventory and shared installation](../../../docs/mcp.md)

| Property | Configuration |
|---|---|
| Source | `oraios/serena`, locally installed `serena-agent` |
| Runtime checked | Serena 2.1.0 with OpenCode 2.4.3; local startup and exposed tools, not model-driven edits. Codex 0.178.0 recognizes the STDIO entry offline |
| Transport | Local stdio |
| Server ID | `serena` for both OpenCode and Codex |
| Interface | Explicit `--agent-interface repl` |
| Context | `ide`; native client tools handle ordinary files, builds, and shell operations |
| Project | `--project-from-cwd` |
| Credentials | No separate service token; local process access applies |

## Install Serena

Install `uv` separately. For a pinned local installation of the runtime checked with this configuration:

```bash
uv tool install --python 3.13 'serena-agent==2.1.0'
~/.local/bin/serena --version
~/.local/bin/serena init
```

Review an existing installation before upgrading it. If its version or installation method differs, verify `start-mcp-server --help` supports the configured options. This command installs a Python tool; it is not run by the workbench installer. Language servers for the project's languages have separate dependencies and can require downloads during normal Serena use.

## Configure

```bash
python3 scripts/configure.py install --clients opencode --mcp serena
python3 scripts/configure.py install --clients opencode --mcp serena --apply

python3 scripts/configure.py install --clients codex --mcp serena
python3 scripts/configure.py install --clients codex --mcp serena --apply
```

The [OpenCode fragment](opencode.json) and [Codex fragment](codex.toml) resolve the executable to the target home's `~/.local/bin/serena`. To use another installation, supply the same absolute path in both commands:

```bash
python3 scripts/configure.py install --clients opencode --mcp serena \
  --serena-command /opt/tools/serena
python3 scripts/configure.py install --clients opencode --mcp serena \
  --serena-command /opt/tools/serena --apply

python3 scripts/configure.py install --clients codex --mcp serena \
  --serena-command /opt/tools/serena
python3 scripts/configure.py install --clients codex --mcp serena \
  --serena-command /opt/tools/serena --apply
```

No `uvx` download occurs on MCP startup. The configuration selects REPL for this process without changing global Serena preferences. It suppresses automatic dashboard browser opening, but does not disable the dashboard service. OpenCode `codemode: false` exposes Serena's tools directly rather than wrapping its Python REPL in OpenCode's own code-mode layer.

The workbench does not install Serena, initialize project configuration, register language servers, or copy `~/.serena`. Project discovery uses the server's working directory. If that directory is not the intended project, verify and activate the correct project before access; activation may be unavailable once the `ide` context is bound to a single project. Prefer a correctly scoped OpenCode project rather than silently operating on another checkout.

## Agent instructions

Selecting Serena for OpenCode also merges the [reviewed instructions](AGENTS.md) into `~/.config/opencode/AGENTS.md`:

```markdown
<!-- ai-workbench:serena:start -->
## Serena
...
<!-- ai-workbench:serena:end -->
```

Only the marked block is refreshed. Other instructions are preserved. The exact previously installed Serena section is adopted without duplication. Custom unmarked Serena instructions and malformed/duplicate markers require manual review. Original instruction files are included in the same private recovery snapshot as the client configuration; later edits block automatic recovery.

The instructions ask the agent to load Serena's initial guidance once, verify the active project, use `serena_repl` and `s.info(...)`, batch operations, keep intermediate results out of model context, and use native tools when Serena adds no value. They do not require every edit to pass through Serena.

Codex does not receive this OpenCode instruction file. Its Serena entry exposes the same server process and tools, but guidance must come from project instructions or the current prompt.

## Verify

Review active sessions and restart the selected client. Start a new chat in the intended project, inspect MCP status, then ask:

> Use Serena's REPL interface. Read its initial instructions, verify the active project, and inspect a small symbol overview. Do not modify files.

The exposed tools include `serena_repl` and may include initialization/project-activation tools depending on project state. A successful connection proves startup, not language-server readiness or correct behavior for every language. Offline tests verify rendering, merging, and recovery; they do not start Serena or execute its Python REPL.

## Security and recovery

The REPL is not a sandbox. Python can access what the Serena process is permitted to access; API filtering is not an OS security boundary. Use trusted projects, normal client approvals, and suitable OS/network controls. No API key is needed for local semantic code operations, but external project tools and language servers can have their own requirements.

To disable the integration, deliberately disable its entry in the selected client; omitting `--mcp serena` does not uninstall it or remove OpenCode instructions. To undo installation, use the [recovery snapshot](../../../docs/bootstrap.md#backups-and-recovery). Updating the local Serena package and restarting it are separate operations.

Official references: [installation](https://oraios.github.io/serena/02-usage/010_installation.html), [agent interfaces](https://oraios.github.io/serena/02-usage/050_configuration.html#agent-interfaces), [REPL tools](https://oraios.github.io/serena/01-about/035_tools.html#repl-advantages), [OpenCode MCP](https://opencode.ai/docs/mcp-servers/), and [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp).

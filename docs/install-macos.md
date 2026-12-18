# Install on macOS

[Overview](../README.md) · [Linux](install-linux.md) · [Windows](install-windows.md)

## Requirements

Git, Homebrew, an installed [OpenCode V2 client](https://opencode.ai/docs/), and network/VPN access to EnMaaS. The installer requires Python 3.11+; this guide uses Python 3.13. Models and MCP are configured separately. Login automation is opt-in.

## Prepare the installer

Replace `OWNER` with the GitHub organization or account hosting your approved copy of this repository.

```bash
git clone https://github.com/OWNER/ai-workbench.git
cd ai-workbench
brew install python@3.13
python3.13 -m venv .local/venv
source .local/venv/bin/activate
python3 -m pip install --requirement requirements.txt
```

For an existing checkout and environment, activate `.local/venv/bin/activate`. See [Python version recovery](bootstrap.md#python-version-errors) if the interpreter is too old.

## Install model configuration

Already configured? The installer merges existing settings; it does not reset the client. Review the preview before applying; changed originals are backed up automatically. See [merge behavior and optional clean start](bootstrap.md#existing-configuration).

Preview the selected clients; OpenCode is the default example:

```bash
CLIENTS=(opencode)
# CLIENTS=(opencode codex)
python3 scripts/configure.py install --clients "${CLIENTS[@]}"
```

Review the target list, then apply in the same shell:

```bash
python3 scripts/configure.py install --clients "${CLIENTS[@]}" --apply
```

The installer merges existing JSON/JSONC, preserves unrelated settings and security policies, and saves originals before writing. It configures all 39 models and the global policy allowing only the three EnMaaS provider IDs. Conflicts require review. No MCP or login agent is enabled implicitly.

## Configure credentials and launch

The supplied helpers use one macOS Keychain item: service `ENMAAS_API_KEY`, account `enmaas`. Store the key with hidden input; skip `set` if the item already exists:

```bash
python3 scripts/enmaas_keychain.py set
python3 scripts/enmaas_keychain.py check
```

Choose the [OpenCode API key backend](opencode.md#api-key-backends):

- **`env`** — portable default. Supply `ENMAAS_API_KEY` to the server through your approved mechanism. On macOS, the optional [zsh wrapper or GUI-session loader](terminal-usage.md) can bridge Keychain to the environment.
- **`macos-keychain`** — direct Keychain access, verified with OpenCode 2.4.6. No wrapper, environment export, or login agent is needed for OpenCode.

To enable direct Keychain access, preview and apply from the repository root:

```bash
python3 scripts/configure.py install --clients opencode --opencode-key-backend macos-keychain
python3 scripts/configure.py install --clients opencode --opencode-key-backend macos-keychain --apply
```

Start `opencode` or the desktop app normally. Review active sessions before restarting an existing background service once to activate the new configuration. After reboot, the service resolves the key itself. Keychain must be accessible; unlock/authorize it through macOS if a lookup fails.

To use the portable backend explicitly, replace `macos-keychain` with `env` in both commands. Omitting the option during later updates preserves the installed backend. Other clients and existing login automation are unchanged.

## Add MCP to OpenCode or Codex

Choose only the servers you need. This example adds Atlassian Cloud and the internal Red Hat Google Workspace service:

```bash
python3 scripts/configure.py install --clients opencode --mcp atlassian google-workspace
```

For the local Codex runtime, use `codex` as the client:

```bash
python3 scripts/configure.py install --clients codex --mcp atlassian google-workspace
```

Review the plan, including refreshed managed model/provider settings, then apply:

```bash
python3 scripts/configure.py install --clients opencode --mcp atlassian google-workspace --apply
```

Apply the Codex selection with the matching command:

```bash
python3 scripts/configure.py install --clients codex --mcp atlassian google-workspace --apply
```

Open `/mcps` in OpenCode and sign in to each remote server. For Codex, run `codex mcp login <server>` and `codex mcp list`. Existing unselected servers and user policies remain intact. OAuth credentials are managed by the selected client, not the EnMaaS Keychain item; tools can read or change organization data according to their permissions.

Other selections:

- **GitLab:** add `gitlab` and `--gitlab-url https://gitlab.example.com/api/v4/mcp` with your approved instance.
- **Serena:** [install Serena first](../configs/mcp/serena/README.md#install-serena), then add `serena`. Selecting it also merges its global agent instructions.
- **All four:** `--mcp all` requires both the GitLab URL and local Serena installation. `--clients all` alone enables no MCP.

See [MCP setup, verification, and recovery](mcp.md). GitHub uses `gh` CLI rather than MCP.

## Other clients

Use `CLIENTS=(chatgpt)` (`codex` is an alias), `CLIENTS=(claude)`, a combination such as `CLIENTS=(claude opencode)`, or `CLIENTS=(all)` in the model installation block. Only selected clients are changed.

- [Claude Code](claude-code.md) uses its configured Keychain callback; start normally with `claude`.
- The [local ChatGPT / Codex runtime](chatgpt-codex.md) needs `ENMAAS_API_KEY` in its environment. Desktop use requires the [GUI-session setup](terminal-usage.md#option-a-convenience-mode). Its optional MCP setup uses the same `--mcp` server IDs.

## Updates and recovery

Preserve local changes before pulling the intended branch:

```bash
git status
git pull --ff-only
source .local/venv/bin/activate
python3 -m pip install --requirement requirements.txt
CLIENTS=(opencode)
python3 scripts/configure.py install --clients "${CLIENTS[@]}"
```

Review the plan, then apply the same selection:

```bash
python3 scripts/configure.py install --clients "${CLIENTS[@]}" --apply
```

Existing MCP entries remain. To refresh managed MCP settings, repeat the desired MCP selection and required arguments. Git updates alone do not change installed configuration or copied shell helpers. Keep native helper updates explicit.

The installer prints a private recovery snapshot path. Use the [preview-first recovery procedure](bootstrap.md#backups-and-recovery); it refuses to overwrite later user edits. Snapshots can contain private preferences and must stay out of Git. See [key rotation](security.md#rotation-and-incidents) separately.

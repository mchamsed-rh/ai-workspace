# Rendering, installation, and recovery

## Topics

- [Platform support](#platform-support)
- [Requirements](#requirements)
- [Python version errors](#python-version-errors)
- [Choose clients](#choose-clients)
- [Safe preview and installation](#safe-preview-and-installation)
- [Optional OpenCode and Codex MCP servers](#optional-opencode-and-codex-mcp-servers)
- [Installation targets](#installation-targets)
- [Existing configuration](#existing-configuration)
- [Backups and recovery](#backups-and-recovery)
- [Updating an existing installation](#updating-an-existing-installation)
- [Terminal usage](#terminal-usage)
- [Activating the GUI session environment](#activating-the-gui-session-environment)

## Platform support

OpenCode and the local Codex runtime provide macOS, Linux, and Windows builds. EnMaaS provider definitions and remote MCP URLs are not macOS-specific. Network access, account permissions, client versions, and API compatibility still apply on every platform.

Start with the platform-specific procedure:

- [Linux installation](install-linux.md): Unix installer, environment credentials, and an optional Secret Service keyring workflow.
- [macOS installation](install-macos.md): Unix installer and built-in Keychain helpers.
- [Windows installation](install-windows.md): native Python installer, Windows locking, and private ACLs through `pywin32`. WSL uses the Linux procedure for clients inside WSL.

The installer uses fixed paths under the selected home, including `~/.config/opencode`; it does not resolve custom `XDG_CONFIG_HOME`, `CODEX_HOME`, or `CLAUDE_CONFIG_DIR` locations. Use a reviewed manual merge when your client uses different paths. The supplied Claude callback is macOS-specific; Linux and Windows need different authentication. OpenCode defaults to the portable `env` backend; `--opencode-key-backend macos-keychain` explicitly enables direct macOS Keychain access (verified on 2.4.6). Updates without this option preserve the installed choice. See [API key backends](opencode.md#api-key-backends).

References: [OpenCode platform downloads](https://opencode.ai/docs/), [OpenCode configuration locations](https://opencode.ai/docs/config), and [Python `fcntl` availability](https://docs.python.org/3/library/fcntl.html).

## Requirements

Python 3.11+ and the pinned requirements: `tomlkit` on every platform, plus `pywin32` on Windows for ACL protection. Prepare the virtual environment using the [Linux](install-linux.md#prepare-the-installer), [macOS](install-macos.md#prepare-the-installer), or [Windows](install-windows.md#prepare-the-installer) guide. Install applications and network/VPN access separately. The supplied Keychain helpers and zsh wrappers require macOS; Linux can use its own separately configured keyring.

`configure.py` does not start clients, load LaunchAgents, access Keychain, or change the shell environment. See [how configuration is applied](configuration-lifecycle.md) for implementation details. [Manual client configuration](manual-configuration.md) is available without the Python installer, but does not provide its preflight checks, merging, snapshots, or rollback.

## Python version errors

`ModuleNotFoundError: No module named 'tomllib'` means the interpreter does not provide Python 3.11's standard-library TOML parser, usually because an older Python runs the command. The installer and offline checker reject Python versions below 3.11 before importing `tomllib` or reading client configuration. Do not run `pip install tomllib`; `tomlkit` is a separate dependency for preserving TOML formatting, not a replacement parser.

Check the interpreter used by the current shell, including any active virtual environment:

```bash
python3 --version
python3 -c 'import sys; print(sys.executable)'
```

Installing a newer Python does not upgrade an existing virtual environment. From the repository root, create a new environment without replacing the old one:

```bash
brew install python@3.13
python3.13 -m venv .local/venv-py313
source .local/venv-py313/bin/activate
python3 --version
python3 -m pip install --requirement requirements.txt
```

Continue with the usual preview and apply commands in the activated environment. On later shells, activate `.local/venv-py313/bin/activate` instead of the older `.local/venv/bin/activate`; keep the old environment until it is no longer needed. Do not replace Apple's system Python. On other platforms, create the virtual environment with an explicitly selected Python 3.11+ interpreter.

## Choose clients

| Selection | Installed clients |
|---|---|
| `--clients claude` | Claude Code only |
| `--clients chatgpt` | Local ChatGPT/Codex runtime only; `codex` is equivalent |
| `--clients opencode` | OpenCode only |
| `--clients claude opencode` | Any listed combination |
| `--clients all` | All three, without login automation |

`install` requires an explicit selection. Unselected installed files are not inspected or modified. Use the same arguments for preview and apply. Optional `--with-login-agent` adds the `macos` group; `--clients macos` is also available for advanced, login-only setup. Claude Code's callback does not require an agent.

## Safe preview and installation

Choose clients in the command block. The example selects OpenCode only; use the same array for rendering, preview, and apply:

```bash
# Supported clients and CLI selections:
# Claude Code:      --clients claude
# ChatGPT / Codex:  --clients chatgpt  (alias: codex)
# OpenCode:         --clients opencode
# Combination:     --clients claude opencode
# All three:       --clients all
CLIENTS=(opencode)  # Choose one or more IDs, for example: (claude opencode)

python3 scripts/configure.py render --clients "${CLIENTS[@]}"
python3 scripts/configure.py install --clients "${CLIENTS[@]}"
```

After reviewing the plan, apply the same selection in the same shell:

```bash
python3 scripts/configure.py install --clients "${CLIENTS[@]}" --apply
```

`render` writes selected previews to the ignored `.local/rendered` directory, without merging installed preferences. Without `--clients`, `render` previews all groups. `install` renders from source, merges the selected installed files, and displays the plan. It does not read `.local/rendered`.

To test another home directory:

```bash
python3 scripts/configure.py install --clients all --home /tmp/ai-workbench-demo
python3 scripts/configure.py install --clients all --home /tmp/ai-workbench-demo --apply
```

`--home` changes destination paths, not the system account or canonical Keychain account.

## Optional OpenCode and Codex MCP servers

MCP is opt-in, independently of the selected clients. `--clients all` does not enable it:

```bash
python3 scripts/configure.py install --clients opencode --mcp atlassian serena
python3 scripts/configure.py install --clients opencode --mcp atlassian serena --apply
```

For Codex, replace the client selection:

```bash
python3 scripts/configure.py install --clients codex --mcp atlassian serena
python3 scripts/configure.py install --clients codex --mcp atlassian serena --apply
```

Use `--mcp all` or add `gitlab` only with an explicit `--gitlab-url https://gitlab.example.com/api/v4/mcp`, replacing the hostname. Install Serena separately; its default executable is `~/.local/bin/serena`, with an absolute `--serena-command` override available. The installer does not launch servers, open browsers, fetch tokens, or copy OAuth state. For Google Workspace alone, use `--mcp google-workspace` in both preview and apply commands. It connects to the internal Red Hat hosted service and adds no tool filters; the OpenCode fragment includes the explicit DCR callback, while Codex manages its own callback. See the [complete MCP guide](mcp.md).

Selecting Serena for OpenCode also installs its marked instruction block into OpenCode's global `AGENTS.md`. Changed configuration files are backed up before any selected target is written. A custom Serena instruction section or conflicting selected server endpoint/command requires review. Unselected MCP entries and unrelated instructions remain untouched; omitting a selection later does not remove it. Codex receives the Serena server entry but not the OpenCode instruction block.

## Installation targets

| Client / group | Targets |
|---|---|
| `chatgpt` / `codex` | `~/.codex/config.toml`, `~/.codex/models.json` |
| `claude` | `~/.claude/settings.json` |
| `opencode` | Existing `~/.config/opencode/opencode.jsonc`, otherwise `opencode.json` |
| Optional Codex MCP | Selected `[mcp_servers]` entries in `~/.codex/config.toml` |
| Optional `--mcp serena` | Managed block in `~/.config/opencode/AGENTS.md` |
| Optional `macos` | `~/.local/bin/enmaas-keychain`, `~/Library/LaunchAgents/com.enmaas.codex-env.plist` |

The optional Claude picker, zsh functions, and native login helper are not installed by this command. MCP registrations require `--mcp`; server software and OAuth credentials are not installed. An existing recognized native zsh login agent is retained rather than replaced by the Python variant.

## Existing configuration

**Default: merge, not a clean start.** A missing file is created; an existing file is updated only for the selected clients and managed settings. Managed values can change, while unrelated settings remain. Preview makes no target writes. Apply saves all changed originals before its first target write; unchanged files are skipped.

- **Codex TOML:** updates only the managed model/provider values, the EnMaaS provider table, and explicitly selected `[mcp_servers]` entries. Unselected MCP servers, projects, permissions, other providers, and user comments remain.
- **Codex catalog:** updates repository models by slug, appends missing ones, and retains custom model entries and unrelated top-level data. It is not an automatic pruning operation.
- **Claude JSON:** recursively merges template values, retaining unrelated settings, MCP registrations, and permissions.
- **OpenCode JSON/JSONC:** updates the sole existing config in place, preserving unrelated fields and comments outside replaced managed values. Two simultaneous JSON/JSONC files require explicit resolution.
- **OpenCode policy:** preserves tool/MCP restrictions. Conflicting `provider.use` rules or legacy provider filters still require review; merging model settings must not weaken custom security policy.
- **macOS integration:** refreshes recognized installer-owned helpers and managed plist fields, retaining unrelated plist fields. A recognized native agent is left unchanged. Unknown custom helper commands are not silently replaced.

All selected targets are checked before their contents are changed. Malformed configuration, direct target symlinks, incompatible table types, detected inline credentials, or actual provider-policy conflicts stop the plan. Credentials must be moved to secure references before the installer can create another persistent copy. Heuristics are not a comprehensive secret scanner.

### Optional clean start

A clean start is not required and removes custom settings from the active configuration until you merge them back. Use it only as a deliberate alternative:

1. Close affected clients and services after reviewing active sessions, so they do not recreate or change files during the move.
2. Remove inline credentials, then save the selected [configuration files](#installation-targets) in a private backup outside the checkout. Preserve paths and permissions. Include the active OpenCode JSON/JSONC and global `AGENTS.md` if you intend to recreate Serena instructions. Do not copy credential stores, client databases, or history.
3. Move only those configuration files aside, outside the client's configuration directory; do not delete them or reset the whole client directory. Leaving them in place means the installer still merges them.
4. Preview and apply the installation. Before starting the client, manually merge back the required MCP registrations, project settings, permissions, and security policies. Preserve the complete EnMaaS provider policy and keep credentials out of configuration files.

Installer snapshots describe the files present when the installer runs. They cannot restore originals you moved away manually; retain your separate backup for that recovery.

## Backups and recovery

A changing installation first saves all affected originals and a manifest under:

```text
~/.local/state/ai-workbench/backups/<snapshot-id>/
  manifest.json
  0000.before
  0001.before
  ...
```

On Unix, private directories use `0700`; originals and the manifest use `0600`. Windows uses protected current-user-only DACLs instead, refusing filesystems that do not enforce them. Existing Windows client files retain their current DACL and inheritance setting during updates and recovery; historical ACLs are not saved. The manifest records original modes (read-only state on Windows), before/after SHA-256 checksums, the target home, and which files did not exist. No target is changed if snapshot preparation fails. Unchanged installations create no new snapshot.

List snapshots:

```bash
python3 scripts/configure.py backups
```

Use a printed snapshot ID to preview and apply recovery:

```bash
python3 scripts/configure.py restore --backup "$HOME/.local/state/ai-workbench/backups/SNAPSHOT_ID"
python3 scripts/configure.py restore --backup "$HOME/.local/state/ai-workbench/backups/SNAPSHOT_ID" --apply
```

Recovery restores original bytes and permission modes, and removes files that the operation created. It checks checksums and refuses to overwrite later user edits. It also snapshots the current files first, so the recovery itself can be undone using that newer snapshot. Recovery is limited to the recorded managed configuration paths and home directory.

On write errors, automatic rollback attempts the same byte/mode restoration and continues trying other targets if one restoration fails. Snapshots remain available even after a failed rollback. Do not edit target files concurrently with install or recovery. The tool locks out other operations from this installer, but cannot lock out applications or editors that do not cooperate.

Atomic per-file writes and rollback are not a power-loss transaction. Forced termination, filesystem damage, or another process changing a file can require manual review. New directories and snapshot files may remain. ACLs, extended attributes, ownership changes, and a full system restore are outside this mechanism. Snapshots can contain private preferences: keep them out of Git and review their retention separately.

## Updating an existing installation

Review local work before pulling the intended branch. Activate the virtual environment, refresh pinned requirements, and preview the selected configuration:

```bash
git status
git pull --ff-only
source .local/venv/bin/activate
python3 -m pip install --requirement requirements.txt
python3 scripts/configure.py install --clients chatgpt claude
python3 scripts/configure.py install --clients chatgpt claude --apply
```

For an OpenCode-only update, use `--clients opencode`. If built-in free models remain visible, see [OpenCode provider-policy troubleshooting](opencode.md#built-in-free-models-still-appear).

Choose your actual clients instead of the example combination. Routine configuration updates reuse the existing Keychain item. Restart affected clients and services after reviewing active sessions; running processes are not refreshed by a file update.

## Terminal usage

The native functions in `zsh/enmaas.zsh` are loaded separately. See [terminal usage](terminal-usage.md) for convenience and isolated workflows; the installer never edits `.zshrc`.

## Activating the GUI session environment

Login integration is optional. For the installer-managed variant, preview and apply it explicitly:

```bash
python3 scripts/configure.py install --clients chatgpt --with-login-agent
python3 scripts/configure.py install --clients chatgpt --with-login-agent --apply
```

If no agent is already loaded, register it once:

```zsh
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.enmaas.codex-env.plist
```

Do not bootstrap an already loaded agent again. Refresh its session environment explicitly after a key change and restart clients and servers. The installer-managed plist refers to the Python interpreter used during rendering; keep that virtual environment available, or review and reapply after changing it.

The [native zsh alternative](terminal-usage.md#optional-load-the-gui-environment-at-login) uses the same label and is preserved when detected. Do not install competing variants. `RunAtLoad` triggers when the job loads, including at login, not on screen or Keychain unlock. If the initial lookup fails, unlock or authorize Keychain and retry with `enmaas-session-load` (or the Python helper's `load-env`). No automatic retry loop is enabled.

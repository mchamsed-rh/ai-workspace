# Install on Linux

[Overview](../README.md) · [macOS](install-macos.md) · [Windows](install-windows.md)

> **Untested on Linux:** this setup is expected to work, but has not been verified end to end on Linux.

## Requirements

Git, Python 3.11+ with venv support available as `python3`, an installed [OpenCode V2 client](https://opencode.ai/docs/), and network/VPN access to EnMaaS. The installer uses Unix file locking and permissions. Linux CI is configured for offline checks; live inference, desktop behavior, and MCP OAuth on Linux are not established by those checks.

## Prepare the installer

Replace `OWNER` with the GitHub organization or account hosting your approved copy of this repository.

```bash
git clone https://github.com/OWNER/ai-workbench.git
cd ai-workbench
python3 -m venv .local/venv
source .local/venv/bin/activate
python3 -m pip install --requirement requirements.txt
```

For an existing checkout and environment, activate `.local/venv/bin/activate`. The installer uses paths under the selected home, including `~/.config/opencode`; for custom client configuration directories, use a reviewed [manual merge](manual-configuration.md).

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

The installer merges existing JSON/JSONC, preserves unrelated settings and security policies, and saves originals before writing. It configures all 39 models and the global policy allowing only the three EnMaaS provider IDs. Conflicts require review. Do not select `macos` or `--with-login-agent`; the macOS credential helpers and zsh wrappers do not work on Linux.

## Configure credentials and launch

The portable API key backend is `env` (default for new installations, or explicitly `--opencode-key-backend env`). Updates without the option preserve an installed choice; when migrating a configuration from macOS, select `env` explicitly. `macos-keychain` is supported only on macOS. See [backend selection](opencode.md#api-key-backends).

OpenCode needs `ENMAAS_API_KEY` in its process environment. Use your approved secret manager or session mechanism, then start a private process that inherits it:

```bash
opencode --standalone
```

There is no bundled Linux keyring integration, but Linux can use its own secret store, such as **GNOME Keyring** or **KWallet**, with suitable tooling. Do not put the key in configuration files, command arguments, shell history, or a plaintext `.env` file.

### Optional Secret Service keyring

With an unlocked Secret Service provider, such as GNOME Keyring, and `secret-tool` installed separately, store the key interactively:

```bash
secret-tool store --label='EnMaaS API key' service ENMAAS_API_KEY account enmaas
```

This creates or updates the matching keyring item. For an on-demand launch in bash or zsh, capture the lookup without printing it:

```bash
(
  set +x +v
  ENMAAS_API_KEY="$(secret-tool lookup service ENMAAS_API_KEY account enmaas)" || exit 1
  if [[ -z "$ENMAAS_API_KEY" ]]; then
    printf '%s\n' 'EnMaaS key is unavailable. Unlock your keyring.' >&2
    exit 1
  fi
  export ENMAAS_API_KEY
  opencode --standalone
)
```

The subshell leaves the parent environment unchanged. The key remains in the client environment, descendants, and memory. Do not run the lookup bare: it prints the key. Desktop and shared-service environments need separate setup. This is a manual workflow, not installed or managed by `configure.py`; KWallet setups may require different tooling. See [`secret-tool` documentation](https://manpages.debian.org/trixie/libsecret-tools/secret-tool.1.en.html).

## Add MCP to OpenCode or Codex

From the checkout with the installer environment active, preview the servers you need. This example selects Atlassian Cloud and the internal Red Hat Google Workspace service:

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

Open `/mcps` in OpenCode and sign in to each remote server. For Codex, run `codex mcp login <server>` and `codex mcp list`. Existing unselected servers and user policies remain intact. OAuth credentials are managed by the selected client separately from the EnMaaS key; tools can read or change organization data according to their permissions.

For GitLab, add `gitlab` and an explicit approved `--gitlab-url`. For Serena, [install its runtime](../configs/mcp/serena/README.md#install-serena), then select `serena`; use an absolute `--serena-command` if its executable is not `~/.local/bin/serena`. Selecting Serena also merges its global agent instructions. `--mcp all` requires both the GitLab URL and local Serena installation; `--clients all` alone enables no MCP. See the [MCP guide](mcp.md) for details. GitHub uses `gh` CLI rather than MCP.

## Other clients

Use `CLIENTS=(chatgpt)` (`codex` is an alias) for the [local Codex runtime](chatgpt-codex.md), which also needs `ENMAAS_API_KEY`. Confirm that your installed application supports the supplied catalog and MCP configuration.

The [Claude Code template](claude-code.md) contains a macOS-only `apiKeyHelper`. Do not install it unchanged with `CLIENTS=(claude)` or `CLIENTS=(all)`: use a [manual merge](manual-configuration.md#claude-code) and replace that callback with platform-appropriate authentication. The installer does not provide a Linux-specific Claude credential helper.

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

Existing MCP entries remain. To refresh managed MCP settings, repeat the desired MCP selection and required arguments. Git updates alone do not change installed configuration.

Use the installer's printed snapshot path for [preview-first recovery](bootstrap.md#backups-and-recovery). Recovery refuses to overwrite later user edits. Keep snapshots private and out of Git. Keyring storage and rotation remain separate operations; restart credential-bearing processes after rotating the key.

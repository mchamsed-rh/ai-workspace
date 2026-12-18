# Install on Windows

[Overview](../README.md) · [Linux](install-linux.md) · [macOS](install-macos.md)

> **Untested on Windows:** this setup is expected to work, but has not been verified end to end on Windows.

## Requirements and scope

Install [OpenCode V2 for Windows](https://opencode.ai/docs/), Git, and Python 3.11+ separately, with network/VPN access to EnMaaS. This PowerShell guide uses Python 3.13 through the `py` launcher. It calls the virtual environment's interpreter directly; changing PowerShell execution policy is unnecessary.

The installer uses Windows file locking and the pinned `pywin32` dependency for private recovery ACLs. Use a filesystem that enforces Windows ACLs, such as local NTFS, and run as the normal user who owns the configuration. Failure to enforce private permissions stops the operation; there is no insecure fallback. Windows-specific tests use mocks off Windows, and native ACL tests run only on Windows. A native Windows end-to-end run is not established by the recorded macOS/Linux checks.

For WSL, use the [Linux guide](install-linux.md) inside that environment, targeting Linux clients and paths. Configuring WSL does not configure a separately installed Windows desktop app.

## Prepare the installer

Replace `OWNER` with the GitHub organization or account hosting your approved copy of this repository.

```powershell
git clone https://github.com/OWNER/ai-workbench.git
Set-Location ai-workbench
py -3.13 -m venv .local/venv
./.local/venv/Scripts/python.exe -m pip install --requirement requirements.txt
```

For an existing checkout and environment, use the same `./.local/venv/Scripts/python.exe` path. The requirements install `pywin32` on Windows only. The installer uses paths under the selected user home, including `~/.config/opencode`; use a reviewed [manual merge](manual-configuration.md#opencode) for custom configuration locations.

## Install model configuration

Already configured? The installer merges existing settings; it does not reset the client. Review the preview before applying; changed originals are backed up automatically. See [merge behavior and optional clean start](bootstrap.md#existing-configuration).

Preview the selected clients; OpenCode is the default example:

```powershell
$Clients = @('opencode')
# $Clients = @('opencode', 'codex')
./.local/venv/Scripts/python.exe scripts/configure.py install --clients @Clients
```

Review the target list, then apply the same selection in the same PowerShell session:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py install --clients @Clients --apply
```

The installer updates the existing global `~/.config/opencode/opencode.jsonc`, otherwise `opencode.json`. It preserves unrelated settings, MCP registrations, and security policies, and saves all originals before writing. Conflicts require review. It configures all 39 models and the complete global EnMaaS-only provider policy, which is not a network firewall. No MCP or login automation is enabled implicitly.

Existing configuration files retain their current DACL and inheritance setting across replacement; new files and recovery data receive a protected, current-user-only DACL. Files owned by another user, symlinks, and reparse points require review. Windows file modes represent read-only state, not Unix `0600` permissions. Historical ACLs are not part of recovery snapshots; recovery preserves the current file DACL instead. See [write and recovery boundaries](configuration-lifecycle.md#snapshots-and-applying-changes).

## Configure credentials and launch

The portable API key backend is `env` (default for new installations, or explicitly `--opencode-key-backend env`). Updates without the option preserve an installed choice; when migrating a configuration from macOS, select `env` explicitly. `macos-keychain` is supported only on macOS. See [backend selection](opencode.md#api-key-backends).

Supply `ENMAAS_API_KEY` to the OpenCode process using your approved secret manager or session environment. There is **no bundled Windows credential-store integration**; neither OpenCode's environment reference nor this repository automatically reads Windows Credential Manager. Separately managed tooling can bridge a credential store to the process environment.

With the variable already provided, launch a private process:

```powershell
opencode --standalone
```

Do not run the macOS Keychain commands or `enmaas-*` wrappers, and do not select `macos` or `--with-login-agent`. Do not put the key in JSON, command arguments, PowerShell history, or a plaintext `.env` file. Environment-based access keeps the key in the client process, descendants, and memory. Desktop and shared-service environments need separate setup.

## Add MCP to OpenCode or Codex

Preview the servers you need. This example selects Atlassian Cloud and the internal Red Hat Google Workspace service:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py install --clients opencode --mcp atlassian google-workspace
```

For the local Codex runtime, use `codex` as the client:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py install --clients codex --mcp atlassian google-workspace
```

Review the plan, including refreshed managed model/provider settings, then apply:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py install --clients opencode --mcp atlassian google-workspace --apply
```

Apply the Codex selection with the matching command:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py install --clients codex --mcp atlassian google-workspace --apply
```

For GitLab, add `gitlab` and an approved `--gitlab-url`. For Serena, install a compatible runtime separately, then select `serena`; its default executable is `~/.local/bin/serena.exe`. Use the same absolute `--serena-command` in preview and apply if it is installed elsewhere. Selecting Serena also merges its global agent instructions. `--mcp all` requires both the GitLab URL and local Serena installation; `--clients all` alone enables no MCP.

Open `/mcps` in OpenCode and complete browser sign-in for remote servers. For Codex, run `codex mcp login <server>` and `codex mcp list`. Existing unselected servers and user policies remain intact. OAuth credentials are managed by the selected client separately from the EnMaaS key. Test an approved read before requesting writes. See [MCP authentication and security boundaries](mcp.md#authentication-and-verification). GitHub uses `gh` CLI rather than MCP.

## Other clients

Use `$Clients = @('codex')` for the [local Codex runtime](chatgpt-codex.md), provided your installed application supports the supplied catalog and MCP configuration. The installer resolves its catalog path; the client also needs `ENMAAS_API_KEY` in its environment.

The [Claude Code template](claude-code.md) contains a macOS-only `apiKeyHelper`. Do not install it unchanged with `--clients claude` or `--clients all`: use a [manual merge](manual-configuration.md#claude-code) and replace the callback with platform-appropriate authentication. The installer supplies no Windows Claude credential helper.

## Updates and recovery

Preserve local changes before pulling the intended branch:

```powershell
git status
git pull --ff-only
./.local/venv/Scripts/python.exe -m pip install --requirement requirements.txt
$Clients = @('opencode')
./.local/venv/Scripts/python.exe scripts/configure.py install --clients @Clients
```

Review the plan, then apply the same selection:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py install --clients @Clients --apply
```

Existing MCP entries remain. To refresh managed MCP settings, repeat the desired MCP selection and required arguments. Git updates alone do not change installed configuration.

List recovery snapshots:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py backups
```

Use the selected snapshot path to preview recovery, then apply only after reviewing it:

```powershell
./.local/venv/Scripts/python.exe scripts/configure.py restore --backup "$HOME/.local/state/ai-workbench/backups/SNAPSHOT_ID"
./.local/venv/Scripts/python.exe scripts/configure.py restore --backup "$HOME/.local/state/ai-workbench/backups/SNAPSHOT_ID" --apply
```

Replace `SNAPSHOT_ID` with the chosen ID. Recovery refuses to overwrite later content edits and snapshots the current configuration first. Keep backups private and outside Git. Credential rotation and revocation remain separate operations.

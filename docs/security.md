# EnMaaS key: one source and controlled access

## Canonical Keychain item

| Property | Value |
|---|---|
| Storage | Default macOS Keychain, usually the login keychain |
| Service | `ENMAAS_API_KEY` |
| Account | `enmaas` |
| Claude Code helper | `/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w` |

Use this single item across all clients. Do not create per-client duplicates with different service or account names. The bootstrap process does not write keys or delete existing Keychain items.

## First-time storage and verification

```bash
python3 scripts/enmaas_keychain.py set
python3 scripts/enmaas_keychain.py check
```

`set` requires a terminal and uses hidden input through `getpass`. It sends the key to `security -i` over stdin, not through argv or a temporary file. Output from interactive `security` is suppressed because an error could echo the input. The script then verifies the stored value without displaying it. `set` updates only the canonical item and does not grant access to all applications using `-A`.

The `security … -w` command is suitable for a helper, but running it manually **prints the key to stdout**. Use `check` for routine verification instead. Do not use shell `set -x`, subprocess input logging, or terminal recording while handling secrets.

## Three ways to pass the key

### 1. Direct helper — Claude Code and optional OpenCode backend

The key is retrieved when Claude Code requests it. There is no need to put `ANTHROPIC_API_KEY` in `settings.json` or export it persistently in the shell. Configure the helper at the top level of the JSON document, not inside `env`.

OpenCode offers an explicit `--opencode-key-backend macos-keychain` backend on macOS, verified with 2.4.6. All three EnMaaS providers use a native command identity that invokes the same canonical Keychain lookup. It takes precedence over environment and saved provider keys; no shell export, wrapper, or login loader is required. The configuration stores only the command, not its output. OpenCode caches a bare token for five minutes before resolving it again. Locked or inaccessible Keychain items can fail: unlock/authorize through macOS and retry. See [backend selection and migration](opencode.md#api-key-backends).

The portable OpenCode backend is `env`: the user supplies `ENMAAS_API_KEY` through their chosen secret manager or process environment. No Linux or Windows vault integration is bundled. Choosing a backend does not remove existing environment copies or change MCP OAuth storage.

### 2. Isolated launch — native zsh wrapper

For OpenCode using the `env` backend, load the reviewed functions and launch:

```zsh
source zsh/enmaas.zsh
enmaas-opencode
```

The wrapper retrieves the key at invocation time and exports it only inside a subshell, then starts OpenCode with `--standalone`. It does not change the calling shell's environment, store the key in a file, or include it in OpenCode's command arguments. A private server inherits this environment instead of reusing an existing server with different credentials. The client and its child processes can still read the environment. The function disables tracing and automatic variable export in its subshell before reading Keychain; do not use credential-handling functions in untrusted shells with custom debugging hooks.

`enmaas-claude` is only a convenience name for `claude`; its configured callback already supplies credentials on demand. The client may cache callback results. Neither terminal function requires Python. The Python helper's `run -- command` interface remains an alternative for non-zsh use.

### 3. Session environment — convenience mode

```zsh
source zsh/enmaas.zsh
enmaas-session-load
```

The native zsh function reads Keychain and uses `launchctl setenv` for newly started GUI applications. It does not run automatically when the functions file is sourced. An existing login integration may already supply the variable; do not create a duplicate loader. The optional `com.enmaas.codex-env` LaunchAgent automates this at login using either the installer-managed Python helper or the [native zsh alternative](terminal-usage.md#optional-load-the-gui-environment-at-login). Use only one variant. `RunAtLoad` does not rerun it on screen or Keychain unlock; retry manually after unlocking if the initial lookup failed.

`launchctl setenv` has no stdin interface for its value, so this particular call briefly places the key in the `launchctl` process arguments. The key is then available more broadly within the user's session environment. Prefer the callback or isolated wrapper when stricter isolation is required.

Interactive terminals need an explicit lookup in `~/.zshrc`. Run this block **once** to append it without replacing existing settings:

```zsh
cat >> ~/.zshrc <<'EOF'

# EnMaaS: import the GUI-session key into interactive shells.
export ENMAAS_API_KEY="$(launchctl getenv ENMAAS_API_KEY)"
EOF
```

This stores a lookup command on disk, not the key. If the session variable is missing, it exports an empty value. After populating the GUI session, reload the shell configuration and restart affected clients and servers. Do not enable tracing while retrieving credentials. The key remains exported to shell children: avoiding plaintext credential files reduces accidental file-based leakage, but does not make environment variables a secure vault.

The [terminal usage guide](terminal-usage.md) covers both workflows, persistent function loading, and switching back to isolated mode. Clearing an environment variable does not clear copies in processes that already inherited it.

## OpenCode and stored credentials

In the verified version, 2.4.2, keys saved through `/connect` were readable values in the SQLite database at `~/.local/share/opencode/opencode.db`. File permissions of `0600` restrict other users, but do not encrypt values against processes running under your account.

The optional Atlassian, GitLab, and Google Workspace MCP integrations use native browser OAuth. OpenCode manages their credentials in the local application store, not the EnMaaS Keychain item; this setup does not provide a master-password or Keychain-backed MCP token vault. Account SSO authenticates the user but does not eliminate local OAuth credentials. The installer never reads or backs up that database, issued client registrations, browser profiles, or refresh tokens. Recovery snapshots contain only managed configuration files and the selected Serena instruction file. Revoke access through the provider when required, not by deleting the entire database. See [MCP authentication and recovery](mcp.md).

When those remote MCP servers are installed for Codex, Codex manages OAuth credentials in its own local authentication store according to its `mcp_oauth_credentials_store` setting. That store is also separate from the EnMaaS Keychain item. The installer does not read it, copy it, or change its setting. Revoke access through Codex and the provider when required.

Serena runs locally with explicit Python REPL access. Its REPL is not a sandbox and must follow the same approval and scope controls as shell tools. EnMaaS provider restrictions do not restrict MCP traffic, filesystem access, or arbitrary child processes.

During migration, inspect saved credentials and remove redundant EnMaaS entries through OpenCode's native credential management. Stop the service when no sessions are active before performing database maintenance. `VACUUM` and WAL truncation can remove deleted-record residue from current database files; verify the result without printing the key. This repository contains no authentication database.

Deleting a SQLite record alone may leave its original bytes in free pages or the WAL. Do not perform database maintenance during active sessions or bypass native credential management by deleting unfamiliar tables manually.

## Rotation and incidents

1. Obtain a new key according to EnMaaS policy and store it in the same item using `set`.
2. If you use the GUI session environment, run `enmaas-session-load` (or the Python helper's `load-env`) and refresh shell copies from `launchctl`.
3. For environment-based clients, restart clients and their services after refreshing their environment. Direct callbacks can briefly retain a cached value: Claude caches helper results; OpenCode command identities cache a bare token for five minutes. Restart OpenCode after reviewing active sessions if immediate use of the rotated key is required.
4. Revoke the old key through the gateway's supported process.
5. If a key reached Git, logs, backups, or shell history, deleting a file is not enough. Treat it as compromised.

Keychain is protected local storage, not a defense against every process with authorized access or a compromised account. A key may also exist in memory, swap, or older system backups. This repository does not promise physical erasure from an SSD or Time Machine.

## What must stay out of version control

Keys and tokens, `.env`, authentication JSON, client databases, Keychain files, browser profiles, MCP OAuth stores, full logs, and session history. Changed configurations are copied to private recovery snapshots only after checking for obvious embedded keys and known process API-key values. Snapshots live under `~/.local/state/ai-workbench/backups/`, outside the repository, with private file permissions. Checks are heuristics; do not retain plaintext credentials in client files. See [backup and recovery](bootstrap.md#backups-and-recovery).

`python3 scripts/check.py` performs basic structural checks and searches for the current `ENMAAS_API_KEY` value if it is available in the environment. It is not a comprehensive detector for all secret types. Use an approved secret scanner such as gitleaks or GitHub secret scanning as an additional control.

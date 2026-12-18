# OpenCode and Codex MCP servers

## Topics

- [Choose and install servers](#choose-and-install-servers)
- [Authentication and verification](#authentication-and-verification)
- [Updates, conflicts, and recovery](#updates-conflicts-and-recovery)
- [Atlassian Cloud](../configs/mcp/atlassian/README.md)
- [GitLab](../configs/mcp/gitlab/README.md)
- [Google Workspace](../configs/mcp/google-workspace/README.md)
- [Serena REPL and agent instructions](../configs/mcp/serena/README.md)
- [GitHub CLI](#github-cli)
- [Application-owned integrations](#application-owned-integrations)

## Supported integrations

| Integration | OpenCode server ID | Codex server ID | Transport | Credentials | Repository source |
|---|---|---|---|---|---|
| Atlassian Rovo MCP | `atlassian` | `atlassian` | Remote HTTP | Browser OAuth; organization SSO where configured | [Fragment and guide](../configs/mcp/atlassian/README.md) |
| GitLab MCP | `gitlab` | `gitlab` | Remote HTTP to an explicitly selected instance | Browser OAuth, subject to instance availability and policy | [Fragment and guide](../configs/mcp/gitlab/README.md) |
| Google Workspace MCP | `google-workspace` | `google-workspace` | Red Hat-hosted remote Streamable HTTP | Browser OAuth; corporate account/SSO | [Fragment and guide](../configs/mcp/google-workspace/README.md) |
| Serena | `serena` | `serena` | Local stdio | No separate service token; local process permissions apply | [Fragment, instructions, and guide](../configs/mcp/serena/README.md) |
| GitHub | None | None | `gh` CLI, not MCP | GitHub CLI login, managed separately | [GitHub CLI](#github-cli) |

OpenCode fragments target V2's `mcp.servers` format. Codex fragments target `mcp_servers` tables in `~/.codex/config.toml`. Claude Code has no supplied MCP fragment. Client model selection and MCP selection are independent: `--clients all` does not enable MCP servers. Authentication stores, issued client registrations, and tokens are not portable configuration and are never imported by the installer.

## Choose and install servers

Prepare the [installer environment](bootstrap.md#requirements). From the repository root, preview and apply the same explicit selection:

```bash
python3 scripts/configure.py install --clients opencode --mcp atlassian serena
python3 scripts/configure.py install --clients opencode --mcp atlassian serena --apply
```

For Codex, use the same server IDs:

```bash
python3 scripts/configure.py install --clients codex --mcp atlassian serena
python3 scripts/configure.py install --clients codex --mcp atlassian serena --apply
```

To select all supported servers, including the internal Red Hat Google Workspace endpoint, supply your full GitLab MCP endpoint. Replace the example hostname with your instance; there is no default GitLab destination:

```bash
python3 scripts/configure.py install --clients opencode --mcp all \
  --gitlab-url https://gitlab.example.com/api/v4/mcp
python3 scripts/configure.py install --clients opencode --mcp all \
  --gitlab-url https://gitlab.example.com/api/v4/mcp --apply
```

Use `--mcp atlassian`, `--mcp gitlab`, `--mcp google-workspace`, `--mcp serena`, or any combination. Google Workspace uses the corporate hosted server with no client-side tool filters. The OpenCode fragment includes the explicit OAuth callback required by its verified DCR flow; the Codex fragment contains only the endpoint and lets Codex manage its own callback. See [Workspace setup and troubleshooting](../configs/mcp/google-workspace/README.md). `--with-atlassian-mcp` is an alias for `--mcp atlassian`. `--with-login-agent` remains a separate opt-in and is not required for MCP OAuth.

Preview source files without reading installed preferences:

```bash
python3 scripts/configure.py render --clients opencode --mcp all \
  --gitlab-url https://gitlab.example.com/api/v4/mcp
```

The installer updates each selected client's configuration and refreshes its managed EnMaaS model/provider settings; this is not an MCP-only overlay command. For OpenCode, it edits the existing JSON/JSONC file and, when Serena is selected, the managed section in `~/.config/opencode/AGENTS.md`. For Codex, it edits `~/.codex/config.toml`. Review the complete plan. It does not install Serena, download language servers, run `gh`, start MCP servers, open a browser, read Keychain, or authenticate.

Serena defaults to the target home's `~/.local/bin/serena`. If installed elsewhere, add the same absolute `--serena-command /path/to/serena` to preview and apply. The executable is one command-array argument, not a shell expression. See [Serena prerequisites](../configs/mcp/serena/README.md#install-serena).

## Authentication and verification

Review active sessions, then restart each affected client and any separately managed background server. A configuration write does not refresh running processes.

For the terminal CLI, run these commands from the intended project, selecting only servers you installed:

```bash
opencode mcp auth atlassian
opencode mcp auth gitlab
opencode mcp auth google-workspace
opencode mcp list
```

If the desktop installation has no `opencode` on `PATH`, the standard macOS bundle provides the CLI at this location:

```zsh
OPENCODE_CLI="/Applications/OpenCode.app/Contents/Resources/opencode-cli"
"$OPENCODE_CLI" mcp auth atlassian
"$OPENCODE_CLI" mcp auth gitlab
"$OPENCODE_CLI" mcp auth google-workspace
"$OPENCODE_CLI" mcp list
```

For Codex, use its native MCP commands:

```bash
codex mcp login atlassian
codex mcp login gitlab
codex mcp login google-workspace
codex mcp list
```

Serena needs no login command. Codex CLI 0.178.0 recognizes the supplied HTTP and STDIO configuration offline. Repository checks do not prove that each remote provider's OAuth flow or tool set works with Codex; complete the browser login and perform the harmless check in the intended client.

Complete the browser login and grant only approved access. OAuth authorization can require an administrator's approval. An existing SSO session does not by itself grant an MCP client access. Credentials remain local to the selected client and are not EnMaaS keys. See each server's guide for prerequisites and recovery.

A listing can briefly show `pending` while the server initializes. Recheck after initialization. A newly created private server is not proof that an already-running desktop instance loaded the same settings. Verify the intended desktop session as well.

Test with harmless requests: list an approved Jira or GitLab project, read a known approved Google document, or ask Serena to report the active project and inspect symbols without modifying files. Merely rendering or installing configuration is not an authenticated integration test. No live OAuth, API calls, or inference run in the repository's offline checks.

## Updates, conflicts, and recovery

- Only selected MCP entries are managed. Existing unselected servers are retained; omitting a server on the next run does not remove or disable it.
- Existing OpenCode entries with different managed URL, type, command, `codemode`, or OAuth callback values require manual review. Existing Codex entries with different managed URL, command, or argument values require manual review. The installer does not silently replace custom endpoints or launchers.
- Matching entries keep extra settings, including unrelated nested OAuth client settings, tool filters, timeouts, and disabled states. Missing managed values are added; conflicting values require review. Selecting a disabled server does not override that state.
- OpenCode provider, tool, and MCP policies and Codex permissions, tool settings, and sandbox/approval settings are retained. The installer never adds an MCP allow rule to bypass a user denial.
- OpenCode Serena instructions occupy one marked block. Other instructions remain unchanged. The exact legacy Serena section is adopted without duplication; a different unmarked Serena section or malformed markers require review. Codex does not receive this OpenCode instruction file.
- Original Codex TOML, OpenCode JSON/JSONC, and `AGENTS.md` files are saved together before any selected target write. [Recovery](bootstrap.md#backups-and-recovery) restores original bytes or removes files created by installation, and refuses to overwrite later edits.

To disable a server, use the selected client's MCP management or deliberately edit its existing entry. An installer update is not an automatic pruning or logout operation. To revoke service access, use both the client's credential management and the provider's authorization controls as appropriate. Do not delete a client's authentication database: it also contains unrelated state.

**Security boundary:** OpenCode's `provider.use` allowlist restricts model providers, not MCP destinations or arbitrary shell traffic. Codex sandbox and approval settings are separate from MCP registration. MCP tools can expose organization data to the model and can perform writes permitted by the service account. Neither OAuth nor Serena's REPL implies read-only access. Review tool approvals, organization policy, and network controls independently. Client OAuth stores are not the EnMaaS Keychain item; see [credential storage](security.md#opencode-and-stored-credentials).

## GitHub CLI

GitHub uses `gh`, not a GitHub MCP server. Install the CLI separately and authenticate explicitly:

```bash
gh auth login --hostname github.com --web
gh auth status --hostname github.com
```

Use the intended enterprise hostname when applicable. GitHub CLI normally uses a system credential store but can fall back to plaintext if that store is unavailable; inspect `gh auth status` and the CLI's diagnostics. Do not run `gh auth token` in recorded output or copy its value into client configuration. The installer does not authenticate, export GitHub tokens, or modify `gh` settings. See the [official GitHub CLI authentication documentation](https://cli.github.com/manual/gh_auth_login).

## Application-owned integrations

The local Codex runtime provides application-owned integrations such as `node_repl` and computer use. Their commands and paths belong to the installed application/plugin runtime; do not copy version-specific cache paths into portable configuration. Other chat tools can come from applications, connectors, or plugins without being separately managed MCP registrations.

When adding another server, record its source/version, transport, clients, installation requirements, authentication references, permissions, verification scope, and recovery. Keep raw keys, OAuth registrations, browser profiles, databases, full logs, and installation-specific paths out of Git. Internal endpoints can also be sensitive; review repository visibility before documenting them.

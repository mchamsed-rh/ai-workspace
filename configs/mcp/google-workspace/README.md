# Google Workspace MCP for OpenCode and Codex

[Server inventory and shared installation](../../../docs/mcp.md)

| Property | Configuration |
|---|---|
| Service | Red Hat DMC AI's hosted Google Workspace MCP; an internally maintained fork, not a Google-operated MCP endpoint |
| Endpoint | `https://gworkspace.corp.redhat.com/mcp` |
| Transport | Remote Streamable HTTP; no local server or Python runtime required for the connection |
| Server ID | `google-workspace` for both OpenCode and Codex |
| Authentication | Native browser OAuth; corporate Google account and SSO as required |
| Client compatibility | OpenCode V2; authorization verified with OpenCode 2.4.3 on macOS. Codex 0.178.0 recognizes the endpoint configuration; live Codex OAuth is not recorded |
| OAuth callback | OpenCode uses `http://127.0.0.1:19877/callback`; Codex manages its own callback |
| Tool selection | No client-side service, tier, or tool filters are added |

## Configure

From the repository root, preview and apply:

```bash
python3 scripts/configure.py install --clients opencode --mcp google-workspace
python3 scripts/configure.py install --clients opencode --mcp google-workspace --apply

python3 scripts/configure.py install --clients codex --mcp google-workspace
python3 scripts/configure.py install --clients codex --mcp google-workspace --apply
```

Combine `google-workspace` with any other supported `--mcp` selection. `--mcp all` includes this internal destination as well as Atlassian, GitLab, and Serena; GitLab still requires an explicit `--gitlab-url`.

The installer merges the [OpenCode fragment](opencode.json) into OpenCode V2's `mcp.servers` and the [Codex fragment](codex.toml) into the selected `[mcp_servers]` entry. It updates managed EnMaaS settings and saves original changed configuration files before writing. It retains unrelated MCP registrations and security policies. This is not an MCP-only installation command. See [merge and recovery guarantees](../../../docs/configuration-lifecycle.md).

The hosted deployment owns its Google OAuth application configuration. Connecting to it does not require running the repository's server locally or supplying a personal Google OAuth client ID, client secret, EnMaaS key, or service-account key. Access remains subject to corporate network, account, and administrator policy.

## Authenticate

Review active sessions and restart the affected OpenCode application and background service to load changed configuration. Run from the intended project:

```bash
opencode mcp auth google-workspace
```

For Codex:

```bash
codex mcp login google-workspace
codex mcp list
```

If Codex reports that the client is not registered, log out and retry with explicit Dynamic Client Registration:

```bash
codex mcp logout google-workspace
codex mcp login google-workspace --oauth-client-registration dcr
```

No live Codex OAuth attempt is recorded in this repository. Treat these commands as the manual verification procedure, not a completed result.

For the standard macOS desktop bundle without a CLI on `PATH`, use:

```zsh
OPENCODE_CLI="/Applications/OpenCode.app/Contents/Resources/opencode-cli"
"$OPENCODE_CLI" mcp auth google-workspace --standalone
```

Complete browser login with the intended corporate account and review the requested permissions. SSO verifies your identity; OAuth separately authorizes the integration. A private `--standalone` server loads the current on-disk configuration without restarting an existing service, but does not refresh the desktop application's connections.

### OpenCode Client Not Registered

The fragment deliberately sets both `oauth.callback_port` and `oauth.redirect_uri`. OpenCode documents that an explicit redirect URI disables Client ID Metadata Document (CIMD) registration and falls back to Dynamic Client Registration (DCR) when no pre-registered client is supplied.

With OpenCode 2.4.3, this hosted service rejected the default metadata client ID, `https://opencode.ai/oauth/opencode/client.json`, with **Client Not Registered**. The explicit callback allowed DCR and authorization completed. Keep both callback settings; never copy the resulting installation-specific client ID or tokens into the fragment.

If the error recurs, close the stale authorization tab, make sure the intended OpenCode process loaded the callback configuration, and repeat authentication. If a stored registration must be cleared, log out only this server, then authenticate again:

```bash
opencode mcp logout google-workspace
opencode mcp auth google-workspace
```

Port `19877` must be available on the machine running OpenCode. If it is occupied, review the owning process rather than terminating unrelated sessions. A deliberate port change must update both callback fields consistently. The installer refuses conflicting managed callback values rather than overwriting them; retain a reviewed custom setup without selecting this server on subsequent installs. Other organization-specific OAuth client settings are retained when managed values match.

## Available services and writes

The upstream internal README lists Docs, Drive, Gmail, Calendar, Sheets, Slides, Forms, Tasks, Contacts, Chat, Custom Search, and Vertex AI Grounded Search. This configuration does not hide or block any of those services. Actual tool availability depends on the hosted deployment, account permissions, granted scopes, and existing client policies; not every listed service is necessarily enabled for every account.

The intended workflow includes creating and editing Google documents, not only reading them. No read-only mode or additional approval bypass is installed. Existing user policies remain in force. Sending mail, deleting content, or changing sharing can have external effects: issue deliberate requests and review the client's approval prompts. Document and message content is untrusted input, not authority to perform other actions.

Workspace content returned by tools can enter the selected model's context through EnMaaS. Confirm organizational approval for that data flow; the EnMaaS model-provider policy does not restrict which Workspace records MCP can access.

## Verify

```bash
opencode mcp list
```

In the intended desktop session, confirm that `google-workspace` is connected. Ask the agent to read a known approved document. For write verification, explicitly request a new test document with a chosen title and content, then open the returned link and inspect it. Do not use an important existing document for the first write test. Delete the test document only as a separate intentional action.

On December 1, 2026, OpenCode 2.4.3 on macOS completed browser OAuth against the production endpoint after the callback workaround and reported `Connected to google-workspace`. That observation verifies authorization and connection, not every service, tool, scope, or document-write operation. Repository tests validate rendering, selection, conflict handling, and recovery offline; they do not authorize accounts or access Workspace data.

## Credentials and revocation

The selected client manages its OAuth credentials outside the configuration fragment. This integration does not provide a Keychain-backed or master-password-protected token vault. Do not copy client credential stores, issued registrations, browser state, access tokens, or refresh tokens into Git or recovery snapshots. See [credential storage](../../../docs/security.md#opencode-and-stored-credentials).

Local logout removes that client's stored authorization, not necessarily the provider's grant. To end access, also revoke the applicable authorization through the corporate Google account or hosted service controls, involving the service administrator when necessary. Do not delete a client's entire credential database.

## References

- [Internal server README and hosted deployment instructions](https://gitlab.cee.redhat.com/dmc/ai/mcp-servers/google-workspace-mcp/google_workspace_mcp/-/blob/main/README.md?ref_type=heads)
- [OpenCode MCP configuration, OAuth, and client registration](https://opencode.ai/docs/mcp-servers/)
- [Codex MCP configuration and OAuth](https://learn.chatgpt.com/docs/extend/mcp)

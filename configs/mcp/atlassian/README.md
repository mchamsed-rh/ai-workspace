# Atlassian Cloud MCP for OpenCode and Codex

[Server inventory and shared installation](../../../docs/mcp.md)

| Property | Configuration |
|---|---|
| Service | Official Atlassian Rovo MCP, Atlassian Cloud |
| Endpoint | `https://mcp.atlassian.com/v2/mcp` |
| Transport | Remote HTTP; no local bridge |
| Server ID | `atlassian` for both OpenCode and Codex |
| Authentication | Browser OAuth; corporate SSO where required by the account |
| Version | Provider-managed remote service; `/v2/mcp` endpoint |

## Configure

```bash
python3 scripts/configure.py install --clients opencode --mcp atlassian
python3 scripts/configure.py install --clients opencode --mcp atlassian --apply

python3 scripts/configure.py install --clients codex --mcp atlassian
python3 scripts/configure.py install --clients codex --mcp atlassian --apply
```

The [OpenCode fragment](opencode.json) contains only a public endpoint and transport. The [Codex fragment](codex.toml) contains only the public endpoint. OAuth discovery uses the selected client's native flow; no API token, client secret, or Keychain helper is installed.

## Authenticate and verify

Restart affected OpenCode instances after reviewing active sessions, then run from the intended project:

```bash
opencode mcp auth atlassian
opencode mcp list
```

For Codex:

```bash
codex mcp login atlassian
codex mcp list
```

Complete browser login, select the correct account/site, and approve the requested access according to organization policy. An administrator may need to permit the integration. This configuration is for Atlassian Cloud, not a Jira/Confluence Data Center deployment.

In a new chat in the selected client, ask the agent to list an approved Jira project or read a known issue, without creating or modifying anything. Authentication and data access are explicit manual verification steps; repository tests do not perform them. OAuth does not make the server read-only: review available tools and approval policy before allowing writes.

## Storage and recovery

The selected client stores MCP OAuth credentials in its local application credential store, not the EnMaaS Keychain item. This is a deliberate difference from EnMaaS key protection. Do not export that store, include it in configuration snapshots, or promise encrypted token storage. See [security](../../../docs/security.md#opencode-and-stored-credentials).

To remove local authorization:

```bash
opencode mcp logout atlassian
codex mcp logout atlassian
```

Revoke the application through Atlassian's connected-app controls when access must end, then repeat browser authentication when needed. A local logout alone is not a substitute for server-side revocation.

Official references: [Atlassian Rovo MCP](https://developer.atlassian.com/cloud/rovo-mcp/), [OAuth configuration](https://developer.atlassian.com/cloud/rovo-mcp/guides/configuring-oauth-2-1/), [OpenCode MCP](https://opencode.ai/docs/mcp-servers/), and [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp).

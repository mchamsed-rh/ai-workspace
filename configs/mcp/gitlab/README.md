# GitLab MCP for OpenCode and Codex

[Server inventory and shared installation](../../../docs/mcp.md)

| Property | Configuration |
|---|---|
| Service | GitLab's remote MCP endpoint on the selected instance |
| Transport | Remote HTTP; no local bridge |
| Endpoint | Explicit HTTPS URL ending in `/api/v4/mcp` |
| Server ID | `gitlab` for both OpenCode and Codex |
| Authentication | Native browser OAuth, subject to instance configuration and policy |
| Version | Instance-managed; check the instance's GitLab version and enabled features |

## Prerequisites

The instance must expose GitLab's MCP server and permit the required OAuth flow. Availability depends on the deployed GitLab version, enabled features, organization policy, and network/VPN access. A reachable GitLab web UI does not establish that its MCP endpoint is enabled. Ask the instance administrator when discovery or authorization fails.

## Configure

There is no default hostname. Replace `gitlab.example.com` with the approved instance, and use the same URL for preview and apply:

```bash
python3 scripts/configure.py install --clients opencode --mcp gitlab \
  --gitlab-url https://gitlab.example.com/api/v4/mcp
python3 scripts/configure.py install --clients opencode --mcp gitlab \
  --gitlab-url https://gitlab.example.com/api/v4/mcp --apply

python3 scripts/configure.py install --clients codex --mcp gitlab \
  --gitlab-url https://gitlab.example.com/api/v4/mcp
python3 scripts/configure.py install --clients codex --mcp gitlab \
  --gitlab-url https://gitlab.example.com/api/v4/mcp --apply
```

The [OpenCode fragment](opencode.json) and [Codex fragment](codex.toml) are renderer inputs. `@GITLAB_MCP_URL@` is replaced with the validated explicit argument; do not copy an unresolved template into a client configuration. HTTP, embedded username/password, query parameters, and fragments are rejected. Do not pass tokens in the URL. An existing selected `gitlab` entry with a different endpoint requires manual review rather than an automatic change of destination.

## Authenticate and verify

After reviewing sessions and restarting affected OpenCode instances:

```bash
opencode mcp auth gitlab
opencode mcp list
```

For Codex:

```bash
codex mcp login gitlab
codex mcp list
```

Check the browser's hostname, authenticate through the instance's configured login/SSO, and authorize the application. Test by reading one approved project or issue without making changes. API scopes and account permissions still apply; the repository does not impose a read-only server policy or verify organization entitlements. Tests do not connect to the instance or exercise OAuth.

## Storage and recovery

Credentials are managed by the selected client's local OAuth store, not the EnMaaS Keychain item, and are not installed from this repository. Keep client credential stores and issued OAuth client registrations out of Git. See [credential storage](../../../docs/security.md#opencode-and-stored-credentials).

```bash
opencode mcp logout gitlab
codex mcp logout gitlab
```

Use the GitLab user's authorized-application controls to revoke access when required. Reauthenticate after revocation or credential expiry. Resolve endpoint and OAuth-policy changes with the instance administrator; do not replace browser authentication with an inline PAT to make an error disappear.

Official references: [GitLab MCP server](https://docs.gitlab.com/user/gitlab_duo/model_context_protocol/mcp_server/), [OpenCode MCP](https://opencode.ai/docs/mcp-servers/), and [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp).

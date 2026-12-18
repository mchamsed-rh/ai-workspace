# AI Workbench — EnMaaS Client Configuration

## TL;DR

Supported clients for the EnMaaS gateway:

- **OpenCode V2** (`--clients opencode`).
- **ChatGPT / Codex** (`--clients chatgpt`, alias `codex`) — 22 Responses-compatible models in the local coding runtime, not chatgpt.com.
- **Claude Code** (`--clients claude`) — Anthropic gateway discovery; default `sonnet` alias.

**OpenCode is the primary client:** it covers all 39 configured models and all supplied MCP integrations. Codex is an optional alternative with 22 models and the same four opt-in MCP integrations. Claude Code has narrower model coverage and no supplied MCP configuration.

Setup: install model configuration → make the API key available → launch the client → optionally add MCP. This repository supplies configuration, not client applications or model weights. See the [compatibility matrix](docs/model-client-matrix.md) for coverage and recorded verification.

## Installation

Choose your operating system:

**Already configured?** The installer merges existing settings and backs up changed originals; it does not reset the client. See [existing configuration and optional clean start](docs/bootstrap.md#existing-configuration).

| Guide | Installation | Credential storage |
|---|---|---|
| **[Linux](docs/install-linux.md)** | Python installer for models and MCP | No bundled keyring integration; a Linux keyring such as GNOME Keyring or KWallet can be used with separate tooling |
| **[macOS](docs/install-macos.md)** | Python installer for models and MCP | Built-in macOS Keychain integration; optional GUI login setup |
| **[Windows](docs/install-windows.md)** | Python installer for models and MCP; requires Windows ACL support | No bundled Windows credential-store integration |

**OpenCode API key backend:** `--opencode-key-backend env` uses `ENMAAS_API_KEY` on every platform; each user supplies it through their approved secret manager or process environment. This is the default for new installations and the shared JSON template. On macOS, `--opencode-key-backend macos-keychain` enables direct Keychain access without a wrapper or login-environment loader (verified with OpenCode 2.4.6). Updates without this option preserve the installed backend. See [backend selection](docs/opencode.md#api-key-backends).

## Supported MCP servers

Optional integrations for OpenCode and Codex; each server links to its setup guide:

- [Atlassian Cloud](configs/mcp/atlassian/README.md#configure) (`--mcp atlassian`) — Jira and Confluence.
- [GitLab](configs/mcp/gitlab/README.md#configure) (`--mcp gitlab`) — projects and tools on your approved GitLab instance.
- [Google Workspace](configs/mcp/google-workspace/README.md#configure) (`--mcp google-workspace`) — corporate Workspace through the internal Red Hat service.
- [Serena REPL](configs/mcp/serena/README.md#install-serena) (`--mcp serena`) — local semantic code navigation and editing.

Install MCP on [Linux](docs/install-linux.md#add-mcp-to-opencode-or-codex), [macOS](docs/install-macos.md#add-mcp-to-opencode-or-codex), or [Windows](docs/install-windows.md#add-mcp-to-opencode-or-codex). Authentication is a separate step; see the [MCP guide](docs/mcp.md).

## Documentation

- [MCP integrations and authentication](docs/mcp.md)
- [Client configuration: OpenCode](docs/opencode.md) · [ChatGPT / Codex](docs/chatgpt-codex.md) · [Claude Code](docs/claude-code.md)
- [Installer details, updates, and recovery](docs/bootstrap.md)
- [Manual configuration](docs/manual-configuration.md)
- [Security and key rotation](docs/security.md)
- [Model compatibility](docs/model-client-matrix.md) · [Model maintenance](docs/models.md)
- [Configuration lifecycle](docs/configuration-lifecycle.md)
- [Development checks and operations](docs/operations.md)
# ai-workspace

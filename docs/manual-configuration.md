# Manual client configuration

Each client can be configured without running the Python installer. Static JSON files can be copied directly; the Codex TOML needs a machine-specific catalog path. Use this workflow when you prefer to manage individual files or already maintain custom client settings.

For an end-to-end procedure, choose [Linux](install-linux.md), [macOS](install-macos.md), or [Windows](install-windows.md). The shell examples below use POSIX/zsh syntax, and the supplied Claude credential callback requires macOS.

## Topics

- [Prerequisites and safety](#prerequisites-and-safety)
- [ChatGPT / Codex](#chatgpt--codex)
- [Claude Code](#claude-code)
- [OpenCode](#opencode)
- [Shell and GUI credentials](#shell-and-gui-credentials)
- [Validation and updates](#validation-and-updates)

## Prerequisites and safety

Run the commands from the repository root with the clients installed. Credential provisioning is separate: follow the selected platform guide. On macOS, use the canonical Keychain item, service `ENMAAS_API_KEY`, account `enmaas`, described in [key security](security.md).

The creation commands below refuse existing destination files or symlinks. If a command stops because a file exists, follow the existing-configuration instructions for that client instead of forcing a replacement. Do not copy credentials, client databases, or history into the repository. Remove inline keys before creating any configuration backups.

Manual steps do not provide the installer's preflight checks, automatic backups, merge logic, or rollback. They are independent operations: a later failure does not undo earlier changes. Stop on errors and review each file before restarting a client. See [how configuration is applied](configuration-lifecycle.md) for the automated alternative.

## ChatGPT / Codex

This targets the local coding runtime using `~/.codex`, not the regular chatgpt.com web application.

### 1. Install the model catalog

```zsh
mkdir -p ~/.codex &&
[[ ! -e ~/.codex/models.json && ! -L ~/.codex/models.json ]] &&
cp configs/codex/models.json ~/.codex/models.json &&
chmod 600 ~/.codex/models.json
```

An existing catalog is a separate decision: preserve any custom entries in the repository version before deliberately replacing it. The supplied catalog contains only the 22 Responses-compatible models; see the [model/client matrix](model-client-matrix.md).

### 2. Create the provider configuration

For a new `config.toml`:

```zsh
mkdir -p ~/.codex &&
[[ ! -e ~/.codex/config.toml && ! -L ~/.codex/config.toml ]] &&
cat > ~/.codex/config.toml <<EOF &&
model = "gpt-6.1-sol"
model_provider = "enmaas"
model_reasoning_effort = "low"
model_catalog_json = "$HOME/.codex/models.json"

[model_providers.enmaas]
name = "EnMaaS"
base_url = "https://api.enmaas.devshift.net/v1"
env_key = "ENMAAS_API_KEY"
wire_api = "responses"
EOF
chmod 600 ~/.codex/config.toml
```

For an existing configuration, open it locally:

```zsh
vi ~/.codex/config.toml
```

Merge the top-level values and `[model_providers.enmaas]` table from the example. Keep top-level values before table headers, avoid duplicate keys, and preserve projects, MCP servers, plugins, permissions, and unrelated providers. Use an absolute path for `model_catalog_json`; adapt quoting if your home path contains TOML-sensitive characters.

Do not copy `config.toml.template` unchanged: `@MODEL_CATALOG_JSON@` must be replaced. See [ChatGPT / Codex configuration](chatgpt-codex.md).

## Claude Code

### New configuration

```zsh
mkdir -p ~/.claude &&
[[ ! -e ~/.claude/settings.json && ! -L ~/.claude/settings.json ]] &&
cp configs/claude/settings.json ~/.claude/settings.json &&
chmod 600 ~/.claude/settings.json
```

### Existing configuration

```zsh
vi ~/.claude/settings.json
```

Merge the values from [the settings template](../configs/claude/settings.json), preserving unrelated settings and permissions:

- Set `ANTHROPIC_BASE_URL` inside `env` to `https://api.enmaas.devshift.net`, without `/v1`.
- Merge the discovery and telemetry settings from the template into `env`.
- Set `model` and `apiKeyHelper` at the document's top level, not inside `env`.
- Use the helper `/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w`.
- Remove obsolete literal `ANTHROPIC_API_KEY` values from settings and conflicting shell/wrapper authentication when adopting the callback.

The standard template is sufficient; the hosted-model picker is optional and build-dependent. See [Claude Code configuration](claude-code.md).

## OpenCode

The template targets OpenCode V2 2.4.2. Review the schema before applying it to another version.

### New configuration

```zsh
mkdir -p ~/.config/opencode &&
[[ ! -e ~/.config/opencode/opencode.json && ! -L ~/.config/opencode/opencode.json &&
   ! -e ~/.config/opencode/opencode.jsonc && ! -L ~/.config/opencode/opencode.jsonc ]] &&
cp configs/opencode/opencode.json ~/.config/opencode/opencode.json &&
chmod 600 ~/.config/opencode/opencode.json
```

### Existing configuration

Open whichever configuration you already use; do not create a competing JSON file when `opencode.jsonc` exists:

```zsh
vi ~/.config/opencode/opencode.json
```

If you use JSONC, edit that file instead:

```zsh
vi ~/.config/opencode/opencode.jsonc
```

Merge [the OpenCode template](../configs/opencode/opencode.json) deliberately:

- Add the three exact `enmaas-*` provider definitions, including their API adapters, endpoints, environment references, and model definitions.
- Set the default `model` as required.
- Install the complete EnMaaS-only `provider.use` policy; do not replace it with a cosmetic picker filter. Review conflicting existing provider rules and legacy filters rather than appending contradictory rules.
- Preserve unrelated tool/MCP policies, integrations, and other settings.
- The portable template uses the `env` backend: keep `ENMAAS_API_KEY` as an environment reference, not an inline credential. On macOS, the optional [direct Keychain identity](opencode.md#direct-macos-keychain-backend) replaces environment-based authentication; merge its `identities` definition and set `identity` on all three EnMaaS providers. Do not distribute that macOS-specific configuration as the portable template. Do not save the key through OpenCode's credential store for either setup.

The provider policy is an application-level restriction, not an egress firewall. See [OpenCode configuration](opencode.md) for routing and policy details.

## Shell and GUI credentials

Use the native [zsh setup](terminal-usage.md#load-the-functions-once) and choose either session-wide convenience or isolated launch. These helpers require no Python:

- Claude Code uses its configured Keychain callback and starts normally with `claude`.
- OpenCode with `macos-keychain` starts normally and reads Keychain directly. With `env`, it can use the session environment or `enmaas-opencode` for on-demand Keychain access and a private server.
- The configured ChatGPT/Codex desktop runtime receives `ENMAAS_API_KEY` through the GUI-session integration.

For automatic GUI loading at login, use the [native LaunchAgent instructions](terminal-usage.md#optional-load-the-gui-environment-at-login). They create the helper and plist explicitly; do not install a competing agent under the same label. `RunAtLoad` is not an unlock-event trigger.

## Validation and updates

Review the edited files locally. If `jq` is installed, check the syntax of the JSON files you installed:

```zsh
jq empty ~/.codex/models.json
jq empty ~/.claude/settings.json
jq empty ~/.config/opencode/opencode.json
```

Do not run the last command against JSONC. Syntax checks do not validate a client's full schema, policies, or API compatibility.

Restart affected clients and services after reviewing active sessions. Confirm that OpenCode lists only the EnMaaS providers and that model choices match the [compatibility matrix](model-client-matrix.md). A real inference request uses the gateway and consumes tokens; it is not part of these copy steps.

For updates, review repository changes and repeat the relevant manual merge. There is no automatic synchronization between copied files and the checkout. Keep backups private and do not replace custom settings just to match a template byte-for-byte.

## Optional OpenCode and Codex MCP integrations

The [MCP fragments](mcp.md) cover Atlassian Cloud, GitLab, Google Workspace, and Serena REPL. OpenCode fragments belong under V2's `mcp.servers`; do not replace the full client JSON with a fragment. Codex fragments belong under `[mcp_servers]` in `~/.codex/config.toml`. GitLab and Serena templates contain renderer placeholders, not executable settings. Resolve the approved GitLab URL and local executable path before any manual merge. The [OpenCode Workspace fragment](../configs/mcp/google-workspace/opencode.json) targets the internal Red Hat service and keeps both OAuth callback fields to use dynamic registration. The [Codex Workspace fragment](../configs/mcp/google-workspace/codex.toml) contains only the endpoint. Neither adds service or tool filters. Copying a fragment does not authenticate or install server software.

For existing configurations, use the preview-first installer with `--mcp` to preserve unrelated entries, merge OpenCode's Serena instructions, and create recovery snapshots. A manual edit does not provide those guarantees. Do not copy OAuth databases or credentials into this repository.

# ChatGPT / Codex with EnMaaS

For direct file setup without the installer, see [manual client configuration](manual-configuration.md). See the [model/client matrix](model-client-matrix.md) for per-model coverage and verification scope.

## Scope

This configuration captures the local coding runtime that reads `~/.codex/config.toml` and a custom catalog at `~/.codex/models.json`, as used in the desktop application. It does not export a ChatGPT account, cloud connectors, or general model settings for chatgpt.com. Application features and custom-catalog support may vary by version.

Files:

- `configs/codex/config.toml.template` — provider, default model, and catalog path.
- `configs/codex/models.json` — sanitized model catalog.
- `configs/mcp/<server>/codex.toml` — optional, opt-in MCP renderer fragments.

Rendering replaces the catalog path with an absolute path for the selected `--home`. No author-specific home directory is hard-coded.

```bash
python3 scripts/configure.py render
# Review .local/rendered/codex/ before installing.
```

## Provider

EnMaaS uses `https://api.enmaas.devshift.net/v1`, `wire_api = "responses"`, and `env_key = "ENMAAS_API_KEY"`. The key must not be stored in TOML. A wrapper or optional LaunchAgent supplies it through the environment, as described in the [security guide](security.md). `requires_openai_auth` is intentionally unset, and provider `auth` or `gateway_oauth` tables are not installed, because current Codex versions reject combining those authentication modes with `env_key`.

An existing `config.toml` often contains projects, MCP servers, plugins, and permissions. Without `--mcp`, the installer merges only its managed model values and `[model_providers.enmaas]` settings, preserving those unrelated sections and comments. Select it with `--clients chatgpt` or `--clients codex`; original changed files are saved in a recovery snapshot. The manual workflow follows the same ownership boundaries.

## MCP

Codex supports Streamable HTTP and local STDIO MCP servers. Select the same explicit server IDs used by OpenCode:

```bash
python3 scripts/configure.py install --clients codex --mcp atlassian
python3 scripts/configure.py install --clients codex --mcp atlassian --apply
```

The installer adds only the selected `[mcp_servers.<id>]` entries to `~/.codex/config.toml`. It retains unrelated servers, comments, permissions, projects, tool filters, timeouts, and disabled states. A conflicting managed URL, command, or argument list requires review. It does not launch servers, open a browser, or install OAuth credentials.

Authenticate remote servers separately:

```bash
codex mcp login atlassian
codex mcp list
```

Use the matching server name for GitLab and Google Workspace; Serena needs no login. Codex stores MCP OAuth credentials separately from the EnMaaS Keychain item. Codex CLI 0.178.0 recognizes the supplied Streamable HTTP and STDIO entries offline; repository tests do not perform live OAuth or tool calls, and remote-provider compatibility must be verified in the intended client.

The OpenCode-specific Serena instruction block is not installed for Codex. Serena still runs locally with the process permissions of the selected executable and follows Codex's normal tool approval and sandbox controls.

## Catalog and display names

The repository catalog contains only the 22 models that passed SSE text output and function-call generation through Responses API. Gemini definitions are excluded because their `/v1/responses` route returns HTTP 404. Gemini remains available through the appropriate OpenCode adapter; discovery alone is not sufficient to add a model to this catalog.

Installation refreshes these entries by slug and retains user-added slugs. A larger installed catalog does not imply that custom entries have been verified.

Before adding a model, verify Responses API compatibility and record the result. A single transient 429 or 502 error is not evidence of permanent incompatibility. Failed probes remain in verification records rather than in the installed model catalog.

The tested application version stripped the initial `GPT-` from display names. The catalog therefore uses names such as `OpenAI GPT-6.1 Sol (EnMaaS)` without changing model slugs.

## Context, effort, and input modalities

- For models present in the local client cache, declared client capabilities were reused. `context_window` and `max_context_window` are not interchangeable.
- Catalog metadata was added for entries that had previously used estimates. For example, GPT-4o Mini has no reasoning support, and its old 272,000-token estimate was reduced to 128,000.
- Metadata sources and catalog corrections are recorded in `data/catalog-notes.json`. The catalog stores client-compatible definitions; gateway availability is checked separately.
- Image input is declared through `input_modalities`. Model metadata alone does not guarantee that a particular application version and gateway can carry that format end to end.
- `ultra` values found in the client cache are not necessarily universal API effort values. Distinguish UI availability from a successfully tested request.

## Hosted models

GLM 5.3 is text-only. Images anywhere in conversation history may cause HTTP 400; switching models does not remove previous image input. DeepSeek and Muse accept text and images. All three have a maximum context window of 1,048,576 tokens.

Grammar-format Responses custom tools may be rejected, so hosted-model definitions do not declare grammar-based `apply_patch`. `supports_search_tool: false` concerns `tool_search`, not necessarily every kind of web search. Gateway notes state that hosted server-side tools are not executed. This does not imply that client-side shell or MCP tools cannot work.

## Intentionally excluded

`auth.json`, session databases, instruction caches, authentication state, browser connections, project history, and internal plugin paths. The [MCP inventory](mcp.md) is handled separately.

Schema reference: [official Codex configuration reference](https://developers.openai.com/codex/config-reference/). Practical results are recorded in `data/verification-2026-11-27.json` and describe the gateway state at that time.

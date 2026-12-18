# Model and client compatibility matrix

This matrix describes the repository configurations and recorded verification from **November 27, 2026**, with **OpenCode 2.4.2**. It is a dated evidence snapshot, not a live gateway availability check. There are 39 unique configured models across the clients.

“ChatGPT / Codex” means the local coding runtime using `~/.codex`, not chatgpt.com. A successful route probe is not a per-model end-to-end desktop test. Claude Code discovery and configuration are not presented as verified native inference.

## Topics

- [Client coverage](#client-coverage)
- [Status legend](#status-legend)
- [GPT and Codex models](#gpt-and-codex-models)
- [Gemini models](#gemini-models)
- [Hosted models](#hosted-models)
- [Claude models](#claude-models)
- [API routes and feature boundaries](#api-routes-and-feature-boundaries)
- [Evidence and maintenance](#evidence-and-maintenance)

## Client coverage

| Client | Repository coverage | Recorded verification |
|---|---|---|
| ChatGPT / Codex | 22 catalog entries: 19 GPT/Codex and 3 hosted models | Responses text output and JSON function-call generation passed for all 22; not a complete desktop agent test per model. |
| Claude Code | Standard gateway configuration and discovery; default `sonnet` alias; optional picker for 3 hosted models | 9 Claude IDs and 3 hosted IDs appear in the recorded Anthropic discovery inventory. Native Claude Code inference is not established by this evidence. |
| OpenCode | 39 model definitions through 3 API adapters | All 39 passed text requests through OpenCode; 6 also passed a streaming agent/tool round trip. |

MCP capability is tracked separately from model compatibility. OpenCode and Codex both have four opt-in repository registrations. OpenCode's Google Workspace OAuth flow is recorded as working; Codex CLI 0.178.0 recognizes the supplied HTTP and STDIO configuration, but no live Codex OAuth session or remote MCP tool call is recorded.

## Status legend

- **API-tested:** present in the Codex catalog; recorded Responses text and function-call generation passed. This does not claim every application feature works.
- **404:** Responses failed with HTTP 404; excluded from the Codex catalog. The same model can work through another route.
- **Not configured:** not included for that client in this repository. This is not proof that every other integration is impossible.
- **Discovered / untested:** Claude ID exposed through Anthropic discovery; no native Claude Code per-model inference result is recorded.
- **Optional / untested:** present in the build-dependent Claude Code picker example, not installed by default or verified as native Claude Code inference.
- **Text-tested:** passed a text request through OpenCode's runtime; no agent round trip is recorded for that model.
- **Agent-tested:** passed OpenCode text inference plus a streaming model → shell tool → model round trip.

## GPT and Codex models

| Model ID | ChatGPT / Codex | Claude Code | OpenCode |
|---|---|---|---|
| `gpt-5.3-codex` | API-tested | Not configured | Text-tested |
| `gpt-5.4` | API-tested | Not configured | Text-tested |
| `gpt-5.6-luna` | API-tested | Not configured | Text-tested |
| `gpt-6-luna` | API-tested | Not configured | Text-tested |
| `gpt-6.1-sol` | API-tested | Not configured | Agent-tested |
| `gpt-6.1-terra` | API-tested | Not configured | Text-tested |
| `gpt-6-sol` | API-tested | Not configured | Text-tested |
| `gpt-5.6-terra` | API-tested | Not configured | Text-tested |
| `gpt-6-astra` | API-tested | Not configured | Text-tested |
| `gpt-6.2-astra` | API-tested | Not configured | Text-tested |
| `gpt-6.2-sol` | API-tested | Not configured | Text-tested |
| `gpt-5.5` | API-tested | Not configured | Text-tested |
| `gpt-5.6-sol` | API-tested | Not configured | Text-tested |
| `codex-auto-review` | API-tested | Not configured | Text-tested |
| `gpt-4o-mini` | API-tested | Not configured | Text-tested |
| `gpt-5-mini` | API-tested | Not configured | Text-tested |
| `gpt-5.4-nano` | API-tested | Not configured | Text-tested |
| `gpt-5.4-mini` | API-tested | Not configured | Text-tested |
| `gpt-5.2` | API-tested | Not configured | Text-tested |

## Gemini models

| Model ID | ChatGPT / Codex | Claude Code | OpenCode |
|---|---|---|---|
| `gemini-3.6-flash` | 404 | Not configured | Text-tested |
| `gemini-3.7-flash` | 404 | Not configured | Text-tested |
| `gemini-3.8-flash` | 404 | Not configured | Text-tested |
| `gemini-3.1-pro-preview` | 404 | Not configured | Text-tested |
| `gemini-4-carbon` | 404 | Not configured | Text-tested |
| `gemini-4-argon` | 404 | Not configured | Agent-tested |
| `gemini-4-hydrogen` | 404 | Not configured | Text-tested |
| `gemini-4-neon` | 404 | Not configured | Text-tested |

## Hosted models

| Model ID | ChatGPT / Codex | Claude Code | OpenCode |
|---|---|---|---|
| `rits/zai-org/glm-5-3` | API-tested | Optional / untested | Agent-tested |
| `rits/deepseek-ai/DeepSeek-V4.1-Flash-1017` | API-tested | Optional / untested | Agent-tested |
| `rits/meta-models/Muse-Spark-Open-816B-A42B-NVFP4` | API-tested | Optional / untested | Agent-tested |

The optional Claude Code picker does not change model identity or establish native tool compatibility. GLM remains text-only. DeepSeek and Muse declare text/image input; actual attachment handling requires separate testing.

## Claude models

| Model ID | ChatGPT / Codex | Claude Code | OpenCode |
|---|---|---|---|
| `claude-haiku-5-5` | Not configured | Discovered / untested | Text-tested |
| `claude-haiku-4-5` | Not configured | Discovered / untested | Text-tested |
| `claude-opus-4-6` | Not configured | Discovered / untested | Text-tested |
| `claude-sonnet-4-6` | Not configured | Discovered / untested | Text-tested |
| `claude-opus-4-8` | Not configured | Discovered / untested | Text-tested |
| `claude-opus-5` | Not configured | Discovered / untested | Text-tested |
| `claude-opus-5-5` | Not configured | Discovered / untested | Text-tested |
| `claude-sonnet-5` | Not configured | Discovered / untested | Text-tested |
| `claude-sonnet-5-5` | Not configured | Discovered / untested | Agent-tested |

Claude entries are not in the Codex catalog. Their Responses route is not tested in this snapshot; do not interpret “Not configured” as a measured Responses failure. The standard Claude Code configuration uses the `sonnet` alias; its resolved ID can change with gateway discovery.

## API routes and feature boundaries

| Client / provider | API route | Models |
|---|---|---|
| ChatGPT / Codex | `/v1/responses` | 19 GPT/Codex + 3 hosted |
| OpenCode `enmaas-openai` | `/v1/responses` | 19 GPT/Codex |
| OpenCode `enmaas-chat` | `/v1/chat/completions` | 8 Gemini + 3 hosted |
| OpenCode `enmaas-anthropic` | `/v1/messages` | 9 Claude |
| Claude Code | Anthropic Messages via its gateway base URL | Native per-model inference is not verified here. |

The 6 OpenCode agent-tested models are GPT-6.1 Sol, Gemini 4 Argon, Claude Sonnet 5.5, GLM 5.3, DeepSeek V4.1 Flash, and Muse Spark Open. Muse required one retry after a transient HTTP 502.

Text and agent checks do not verify image/PDF/audio/video attachments, every reasoning effort, maximum context, long conversations, or all MCP tools. Input modalities and context limits in the JSON catalogs are declarations derived from metadata, not results of these tests. See [model metadata and limitations](models.md).

Hosted-model Responses probes used JSON functions. Grammar-format tools can fail, gateway-hosted built-in tools are not executed, and GLM rejects image input, including images in history. Passing a client-side shell round trip does not remove those restrictions.

## Evidence and maintenance

- [Recorded verification](../data/verification-2026-11-27.json): Responses probes, OpenCode text requests, and agent smoke tests.
- [Codex catalog](../configs/codex/models.json): installed local-client model definitions.
- [OpenCode catalog](../configs/opencode/opencode.json): provider routes and all 39 model definitions.
- [Optional Claude Code picker](../configs/claude/settings.hosted-models.example.json): 3 build-dependent hosted entries.
- [Metadata provenance](../data/catalog-notes.json): metadata sources and corrections.

Keep this matrix aligned with the catalogs and verification evidence. New availability or feature claims require new evidence; discovery alone is not an inference test. Offline tests check table coverage and statuses without calling the gateway. Use the [verification workflow](models.md) for explicitly requested live checks.

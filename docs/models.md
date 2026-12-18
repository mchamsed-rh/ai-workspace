# Models, API routes, and verification

See the [model/client compatibility matrix](model-client-matrix.md) for all 39 model IDs, per-client configuration coverage, and the distinction between API probes and native client tests.

## Discovery is not an inference test

The same EnMaaS `/v1/models` endpoint returns different inventories depending on authentication:

- `Authorization: Bearer …` — 30 OpenAI-compatible models.
- `x-api-key: …` with `anthropic-version: 2023-06-01` — 12 models: nine additional Claude IDs and three already known hosted models.

The snapshot therefore contains **39 unique models**. An ID appearing in discovery does not establish its supported API routes, context limits, effort levels, or image input capabilities.

## Verified matrix as of November 27, 2026

| Group | Responses API for the local client | Correct OpenCode route |
|---|---|---|
| 19 GPT/Codex IDs | Text and function-call generation passed | Responses |
| 3 hosted models | Text and JSON functions passed; further limitations below | Chat Completions |
| 8 Gemini IDs | HTTP 404 with a Google HTML error page | Chat Completions; text passed |
| 9 Claude IDs | Not tested through Responses in this run | Anthropic Messages; text passed |

Individual results are recorded in `data/verification-2026-11-27.json`. The file contains no credentials, session history, full HTTP responses, or provider thought signatures.

Six representative models also completed OpenCode streaming, actual execution of a shell `printf`, and a subsequent model reply. These historical tests differ from the new `probe_models.py` command, which intentionally makes only small, non-streaming text requests.

## Current discovery

```bash
python3 scripts/discover_models.py       # no network access
python3 scripts/discover_models.py --live
```

The key is read from `ENMAAS_API_KEY` or directly from the canonical Keychain item. It is never printed. `.local/discovery.json` contains the inventories and retrieval time. Nothing is added to version control automatically.

## New short probes

```bash
python3 scripts/probe_models.py                    # count and explanation only
python3 scripts/probe_models.py --protocol chat --live
python3 scripts/probe_models.py --protocol messages --live
python3 scripts/probe_models.py --live              # all 39 correctly routed models
```

`--live` explicitly enables paid inference requests. No files, client history, or real tools are sent. `.local/probe-results.json` records models, protocols, status, and the overall verification timestamp. It does not retain reply text, keys, or error bodies. A failed probe does not automatically hide a model and does not always imply incompatibility.

## Known hosted-model limitations

- GLM 5.3 — text-only. Images anywhere in conversation history cause HTTP 400. Server-side tool injection may fail. SSE can announce `finish_reason` before all content deltas arrive, so clients must not blindly discard the rest of the stream.
- DeepSeek V4.1 Flash and Muse Spark Open — text/image input and text output. Reasoning consumes the output budget; a small limit can return `length` without visible text.
- All three — maximum context of 1,048,576 tokens. Responses custom tools with grammar formats are rejected, and built-in hosted tools are not executed. Client-side JSON tools can work, as demonstrated by the tests.
- The 131,072-token output limits in client examples are practical ceilings. Supplied gateway notes permit output up to the remaining context, but a client should not necessarily reserve that maximum for every request.

## Metadata provenance and updates

The OpenCode configuration uses metadata from [models.dev](https://models.dev/api.json) and known gateway notes. The Codex catalog combines local client declarations with available model metadata for missing entries. Corrections are summarized in `data/catalog-notes.json`.

Do not increase context based solely on a “1M” label. Distinguish total context, input limits, and output reservations. Do not compare Codex's working limit directly with OpenCode's total model context. Likewise, do not add `pdf` or `video` to a client field that does not support them.

When updating, compare IDs, verify the protocol, consult provider metadata, and test the relevant features. Effort levels, attachments, tool controls, and long agent runs require separate verification. Then update the offline-check counts and open a merge request; never commit a raw client-store dump.

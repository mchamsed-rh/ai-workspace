# Claude Code through EnMaaS

For direct file setup without the installer, see [manual client configuration](manual-configuration.md). See the [model/client matrix](model-client-matrix.md) for per-model coverage and verification scope.

The standard template at `configs/claude/settings.json` contains the gateway endpoint, discovery, selected telemetry settings, and this helper at the top level of the JSON document:

```json
{
  "apiKeyHelper": "/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w"
}
```

The Keychain item must exist. `ANTHROPIC_BASE_URL` is `https://api.enmaas.devshift.net`; do not append `/v1` to this Claude Code setting. `CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY` is set to `1`. This flag belongs to the gateway integration in use; verify support when changing client versions.

The gateway settings are not macOS-specific, but the supplied `apiKeyHelper` is. On Linux or Windows, replace that callback with platform-appropriate authentication rather than using the template unchanged. See [platform support](bootstrap.md#platform-support).

```bash
python3 scripts/enmaas_keychain.py check
python3 scripts/configure.py install --clients claude
python3 scripts/configure.py install --clients claude --apply
```

Remove any old `ANTHROPIC_API_KEY` from the `env` section, shell, and wrappers if you want to rely exclusively on the helper. Do not confuse an environment reference with a literal key, or assume that values in `settings.json` support interpolation. This helper does not need the EnMaaS environment variable at all.

The installer rejects an existing configuration with an obvious embedded key and does not create another copy in a backup. First move the key into the canonical Keychain item and remove the sensitive value manually. Consider older backups and Git history as well.

Restart Claude Code after changing the helper. macOS may request permission to access Keychain. The service and account names stay the same during rotation.

## Model selection and APIs

The Anthropic `/v1/models` inventory, fetched with `x-api-key`, contained nine Claude IDs absent from the OpenAI/Bearer inventory. The default client model selection is the `sonnet` alias. Verify current IDs through discovery, especially when an older alias returns 404.

All nine IDs were tested through **OpenCode's Anthropic adapter**, not automatically through every Claude Code mode. This is not the same as verifying every client feature.

## Optional hosted-model picker

`configs/claude/settings.hosted-models.example.json` contains an optional `modelPicker` and `tui` fragment. It is not installed automatically because these fields may depend on a particular build or gateway integration. Merge it only into a client that supports them.

The picker's `behavesAs` field does not change the hosted model's actual identity. GLM remains text-only, and server-side tool injection may fail. Small output budgets for DeepSeek and Muse may be consumed by reasoning without producing visible output. The 131,072-token values in examples are practical client ceilings, not gateway hard limits.

Reference for `apiKeyHelper`: [Claude Code settings reference](https://code.claude.com/docs/en/settings-reference). See the [security guide](security.md) for limitations and rotation procedures.

# OpenCode V2 through EnMaaS

For direct file setup without the installer, see [manual client configuration](manual-configuration.md). See the [model/client matrix](model-client-matrix.md) for per-model coverage and verification scope.

The template uses the V2 configuration format, verified with OpenCode **2.4.2** and **2.4.3**. It uses the V2 fields `providers`, `package`, and `settings`; do not paste it directly into an older V1 configuration using `provider`, `npm`, and `options`.

The installer updates the existing `~/.config/opencode/opencode.jsonc`, otherwise `opencode.json`. The JSON contains no API key. The portable template uses `env: ["ENMAAS_API_KEY"]`; direct macOS Keychain access is an explicit backend choice. The installer supports Unix and Windows file operations. See [platform support](bootstrap.md#platform-support).

| Provider ID | Models | Adapter | Route |
|---|---:|---|---|
| `enmaas-openai` | 19 | `@opencode/ai/providers/openai` | `/v1/responses` |
| `enmaas-chat` | 11 | `@opencode/ai/providers/openai-compatible` | `/v1/chat/completions` |
| `enmaas-anthropic` | 9 | `@opencode/ai/providers/anthropic` | `/v1/messages` |

All three use a `settings.baseURL` ending in `/v1`. The 11 Chat Completions models comprise eight Gemini and three hosted models. Hosted IDs also available through Anthropic are not duplicated in the UI. The default model is `enmaas-openai/gpt-6.1-sol`.

```bash
python3 scripts/configure.py install --clients opencode
python3 scripts/configure.py install --clients opencode --apply
```

## API key backends

| Installer option | Platforms | Credential source |
|---|---|---|
| `--opencode-key-backend env` | Linux, macOS, Windows | `ENMAAS_API_KEY` in the OpenCode **server** process environment; supplied by the user. Default for new installations and the shared template. |
| `--opencode-key-backend macos-keychain` | macOS only | Native command identity reads service `ENMAAS_API_KEY`, account `enmaas`, through `/usr/bin/security`. Verified with OpenCode **2.4.6**. |

Omitting the option preserves the installed backend, including a custom identity. Use an explicit option to switch. Both rendering and installation accept it; rendering can prepare macOS configuration on another OS, but installation rejects `macos-keychain` outside macOS. Do not share a rendered macOS-specific configuration with Linux or Windows users: share the portable template or let each person render their chosen backend.

### Environment backend

```bash
python3 scripts/configure.py install --clients opencode --opencode-key-backend env
python3 scripts/configure.py install --clients opencode --opencode-key-backend env --apply
```

Supply `ENMAAS_API_KEY` using your approved secret manager or session mechanism, then start OpenCode normally. This repository does not populate the variable on Linux or Windows. On macOS, the [optional zsh wrappers and GUI-session loader](terminal-usage.md) can supply it. A running shared server does not inherit a later client's environment; review active sessions before restarting the server with the correct environment, or use `opencode --standalone` for a new private process. Rebooting can recreate this startup-order problem if a shared server starts before its environment loader.

### Direct macOS Keychain backend

Store the key in the [canonical Keychain item](security.md#first-time-storage-and-verification), then preview and apply:

```bash
python3 scripts/configure.py install --clients opencode --opencode-key-backend macos-keychain
python3 scripts/configure.py install --clients opencode --opencode-key-backend macos-keychain --apply
```

Start `opencode` or the desktop app normally. No Python launcher, zsh wrapper, `ENMAAS_API_KEY` export, or GUI login agent is required **for OpenCode**. Existing GUI exports or wrappers for other clients are not removed automatically. A shared service may need a one-time restart to activate the changed configuration; check active sessions first. Future service starts resolve the key themselves rather than depending on a login loader.

The installer adds this identity and sets `"identity": "enmaas-keychain"` on all three EnMaaS providers, retaining their portable `env` declarations. The identity takes precedence over environment or saved provider keys:

```json
"identities": {
  "enmaas-keychain": {
    "type": "command",
    "name": "EnMaaS — macOS Keychain",
    "command": [
      "/usr/bin/security", "find-generic-password",
      "-a", "enmaas", "-s", "ENMAAS_API_KEY", "-w"
    ]
  }
}
```

OpenCode runs the command without a shell and consumes its output as the credential. Without an explicit expiry, OpenCode caches the token for five minutes before resolving it again. The installer neither reads Keychain nor logs or saves the token. Do not run the command bare: it prints the key. A locked Keychain or denied access can fail the lookup; unlock/authorize it through macOS and retry. A permission dialog is not guaranteed on every request. This is not protection against tools or other processes already authorized to read Keychain.

Explicit backend changes refuse custom provider identities or a conflicting `enmaas-keychain` definition rather than overwriting them. Switching to `env` removes the managed identity reference from the three providers. Unused identity definitions remain because other integrations may reference them; they contain no token and are not executed by these providers. JSONC comments inside a provider object being replaced for this explicit removal may be reformatted; unrelated objects and their comments are preserved. All changed originals are [backed up before writing](bootstrap.md#backups-and-recovery).

The native command-identity path was checked on 2.4.6 against a local HTTP stub, with a fake token, no `ENMAAS_API_KEY`, and all three adapters: `/v1/responses`, `/v1/chat/completions`, and `/v1/messages`. No literal test token was found in files under the isolated test homes after the runs; this is not an audit of OS-wide logging, memory, swap, or every OpenCode storage path. This verifies token injection, not live EnMaaS inference or Keychain prompt behavior. See [verification evidence](../data/opencode-key-backends-verification-2026-12-17.json). Backend unit tests and CI use isolated homes and never access Keychain or the gateway.

Look for provider groups beginning with `EnMaaS` in the model picker. Model references use `provider/model`, for example `enmaas-anthropic/claude-sonnet-5-5`. Hosted-model IDs contain additional slashes and must be kept intact.

## Optional MCP servers

[Atlassian Cloud, GitLab, Google Workspace, and Serena REPL](mcp.md) are opt-in integrations selected with `--mcp`. They reuse OpenCode's existing configuration without changing the EnMaaS-only provider policy. Serena includes a managed instruction block in global `AGENTS.md`; browser OAuth is performed separately for remote servers. GitHub uses `gh` CLI rather than a GitHub MCP server. See [setup, prerequisites, and recovery](mcp.md).

## EnMaaS-only provider policy

The global configuration denies every model provider, then allows exactly these three EnMaaS provider IDs:

```json
"policies": [
  { "action": "provider.use", "resource": "*", "effect": "deny" },
  { "action": "provider.use", "resource": "enmaas-openai", "effect": "allow" },
  { "action": "provider.use", "resource": "enmaas-chat", "effect": "allow" },
  { "action": "provider.use", "resource": "enmaas-anthropic", "effect": "allow" }
]
```

This removes built-in/default providers from the picker and blocks their use. Global denials cannot be reopened by a project-level allow policy. Place the policy in the global configuration, not only a project file.

Installed OpenCode 2.4.2 was tested with isolated configuration and a private server: exactly 39 EnMaaS models were visible, a project-level re-enable attempt failed, and an explicit request to the unapproved provider was rejected before inference. See `data/opencode-policy-verification-2026-11-27.json`.

### Built-in free models still appear

EnMaaS models appearing in the picker does not prove that the provider policy is installed. An older configuration can contain all three EnMaaS providers without the top-level `policies` array. Updating this repository alone does not update the installed configuration.

From the repository root, activate the virtual environment and reapply the OpenCode configuration:

```bash
source .local/venv/bin/activate
python3 scripts/configure.py install --clients opencode
python3 scripts/configure.py install --clients opencode --apply
```

Review the preview before applying: this refreshes managed provider/model settings as well as the policy. The installer preserves unrelated MCP settings and tool restrictions, and saves the original configuration in a private [recovery snapshot](bootstrap.md#backups-and-recovery). Conflicting existing provider policies require manual review; they are not silently replaced. Other clients are not changed.

After reviewing active sessions, fully quit the desktop application with **Command-Q** and reopen it. If using a separate background service, restart that service as well; a running server can retain the previous configuration. The picker should contain only the three EnMaaS provider groups, with no built-in free models.

With the CLI on `PATH`, verify the configuration in a private server without submitting an inference request:

```bash
opencode models --standalone
```

Every returned model ID must start with `enmaas-openai/`, `enmaas-chat/`, or `enmaas-anthropic/`. The repository catalog contains 39 models; retained custom models under those providers can increase the count. A private-server check does not prove that an already-running desktop or shared server has reloaded its configuration.

OpenCode **2.4.3** listed exactly 39 EnMaaS models with the repository configuration in an isolated private-server check, without API credentials or inference. No built-in providers appeared. Project-level re-enable and explicit blocked-request checks were not repeated for this version; those results above apply to 2.4.2. See `data/opencode-policy-verification-2026-11-30.json`.

**Compliance boundary:** this is an application-level provider restriction, not a network firewall. It does not pin the endpoint of an allowed provider ID or restrict arbitrary tool/MCP traffic. Use managed configuration and network egress controls where endpoint enforcement is required. Review additional OpenCode policies for tool and integration access separately.

## Verification

All 39 models returned text through OpenCode's own runtime. GPT-6.1 Sol, Gemini 4 Argon, Claude Sonnet 5.5, GLM, DeepSeek, and Muse also completed a streaming agent round trip:

1. The model requested execution of a harmless `printf` command.
2. OpenCode executed the tool and returned its result to the model.
3. The model completed its reply.

Muse encountered one transient HTTP 502; the built-in retry succeeded. This is not a guarantee of long-session stability. Text probes do not verify image attachments, every effort setting, or maximum context windows.

## Metadata and security

Limits and reasoning capabilities come from the model catalog, with supplied gateway notes used for hosted models. The generic Chat Completions adapter declares only text and, where supported by the model, image input. GLM is text-only. A model may support more modalities than this particular API route exposes.

Hosted models do not declare grammar-format freeform tools. Client-side JSON tools and the subsequent tool-result round trip were tested. The 131,072-token output ceiling is a practical setting, not a discovered vLLM hard limit.

**Do not save EnMaaS keys through `/connect`** for either supplied backend. With `env`, review redundant saved provider credentials that could take precedence over the variable; with `macos-keychain`, the identity takes precedence. The template imports nothing into the authentication database. The installer does not remove existing saved credentials; inspect them separately during migration.

Official references: [providers](https://opencode.ai/docs/providers/), [configuration](https://opencode.ai/docs/config/), the [command-identity reference](https://opencode.ai/docs/enterprise/#identities), and the [model catalog](https://models.dev/).

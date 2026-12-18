# How configuration is applied

The [installer](../scripts/configure.py) renders and merges selected client settings, then saves private recovery snapshots before writing. It uses Python 3.11+, the pinned `tomlkit` library for round-trip TOML edits, and a local span-based JSON/JSONC editor. Credential access and runtime activation remain separate operations. For direct file editing, see [manual configuration](manual-configuration.md).

## Topics

- [Client selection and commands](#client-selection-and-commands)
- [Processing pipeline](#processing-pipeline)
- [Inputs and installation targets](#inputs-and-installation-targets)
- [Rendering and preprocessing](#rendering-and-preprocessing)
- [Planning and merge rules](#planning-and-merge-rules)
- [Actual conflicts](#actual-conflicts)
- [Snapshots and applying changes](#snapshots-and-applying-changes)
- [Rollback and explicit recovery](#rollback-and-explicit-recovery)
- [Updates and repeatability](#updates-and-repeatability)
- [Activation and postprocessing](#activation-and-postprocessing)
- [Validation and boundaries](#validation-and-boundaries)

## Client selection and commands

Install into a virtual environment using [the pinned requirements](../requirements.txt). Installation requires `--clients`, or an explicit login-only `--with-login-agent` selection.

| Command | Behavior |
|---|---|
| `python3 scripts/configure.py render --clients claude` | Writes selected source previews to `.local/rendered`. |
| `python3 scripts/configure.py install --clients claude` | Merges the selected installed settings in memory and prints a plan; no target writes. |
| `python3 scripts/configure.py install --clients chatgpt opencode --apply` | Saves a recovery snapshot and applies only those two clients. |
| `python3 scripts/configure.py install --clients all --apply` | Installs all three clients, without login automation. |
| `python3 scripts/configure.py backups` | Lists recovery snapshots and their status without reading their original file contents. |
| `python3 scripts/configure.py restore --backup /path/to/snapshot` | Validates the snapshot and previews recovery. Add `--apply` to execute it. |

Optional `--mcp atlassian gitlab google-workspace serena` (or `--mcp all`) adds only the selected MCP registrations. It requires OpenCode or Codex in `--clients`; the same server IDs are used for both clients. GitLab requires an explicit `--gitlab-url`; `--serena-command` overrides the local executable path. Google Workspace targets the internal Red Hat service. The OpenCode fragment sets an explicit callback for its verified DCR flow without filtering tools; the Codex fragment contains only the endpoint and leaves OAuth callback handling to Codex. The alias `--with-atlassian-mcp` selects Atlassian. Neither `--clients all` nor ordinary source rendering enables MCP implicitly. See [MCP setup](mcp.md).

`chatgpt` and `codex` are equivalent. Any client combination is supported. Optional `--with-login-agent` adds the `macos` group, which can also be selected explicitly with `--clients macos`. Unselected installed clients are not inspected or modified. `render` without a selection previews all groups; `render --clients ...` filters the written previews.

`--opencode-key-backend env|macos-keychain` selects only OpenCode credential resolution. New configurations use portable `env`; omitting the option preserves an installed identity. The macOS backend uses a native command identity, verified on OpenCode 2.4.6. Installation rejects it outside macOS; rendering can prepare a macOS configuration on any platform. Keychain access happens in OpenCode at runtime, never in the installer. Explicit switches refuse custom identity conflicts; switching to `env` removes managed provider identity references but retains definitions that other integrations may share. See [backend selection](opencode.md#api-key-backends).

## Processing pipeline

```text
Repository templates and helper source
                 |
                 v
Render paths for the selected target home
                 |
                 v
Read selected destinations and merge managed settings
                 |
                 v
Validate syntax, credentials, and actual security conflicts
                 |
        +--------+--------+
        |                 |
        v                 v
Preview only          With --apply
No target writes      Lock this installer's operations
                      Recheck selected files
                      Save ALL originals and manifest
                      Apply atomic per-file changes
                      Record completion or attempt rollback
```

**Installation renders from repository sources, not `.local/rendered`.** Editing a preview does not change a later install. Previews contain source configuration, not a full merged copy of private installed preferences.

## Inputs and installation targets

| Group | Repository input | Destination |
|---|---|---|
| `chatgpt` / `codex` | `configs/codex/config.toml.template` | `~/.codex/config.toml` |
| `chatgpt` / `codex` | `configs/codex/models.json` | `~/.codex/models.json` |
| `claude` | `configs/claude/settings.json` | `~/.claude/settings.json` |
| `opencode` | `configs/opencode/opencode.json` | Sole existing `opencode.jsonc`, otherwise `opencode.json`, under `~/.config/opencode` |
| Optional OpenCode MCP | `configs/mcp/<server>/opencode.json` | Selected entries inside the same OpenCode JSON/JSONC file |
| Optional Codex MCP | `configs/mcp/<server>/codex.toml` | Selected `[mcp_servers]` entries in the same Codex TOML file |
| Optional Serena instructions | `configs/mcp/serena/AGENTS.md` | Marked block in `~/.config/opencode/AGENTS.md` |
| Optional `macos` | `scripts/enmaas_keychain.py` | `~/.local/bin/enmaas-keychain` |
| Optional `macos` | `configs/macos/com.enmaas.codex-env.plist` | `~/Library/LaunchAgents/com.enmaas.codex-env.plist` |

`--home` selects another target home; it does not create an account or change the Keychain account. `render --output` changes only the preview directory. Rendering reads the repository templates for all groups; selection controls written previews or installed destinations, not which repository sources are parsed.

The optional Claude picker, zsh functions, native login helper, and MCP server binaries are not installed by this script. MCP registrations are added only when selected; OAuth state is not copied. A recognized, already installed native zsh login agent is retained when login integration is requested; the Python helper is not installed alongside it.

## Rendering and preprocessing

`render()` prepares desired contents in memory:

- Replaces `@MODEL_CATALOG_JSON@` in Codex TOML with the quoted absolute catalog path and parses the result.
- Parses source JSON and rejects obvious embedded credential values.
- Adds the command identity and provider references only when `macos-keychain` is selected; the shared OpenCode template remains environment-based. No command or credential lookup is executed.
- Sets the Python LaunchAgent's `ProgramArguments` to the current Python interpreter (`sys.executable`), installed helper path, and `load-env`.
- Copies Python helper source bytes without transforming code.
- Resolves selected OpenCode and Codex MCP fragments: GitLab's explicit HTTPS endpoint and Serena's absolute local executable path. Values are substituted without shell expansion, then the resulting client documents are parsed.
- Renders a marked Serena instruction block only when Serena is selected.

There is no general-purpose template engine, arbitrary hook, shell interpolation, model discovery, or key substitution. No API key is fetched or embedded. Standalone rendering does not read installed client settings.

## Planning and merge rules

`install_plan()` computes every selected destination before target writes. The merge implementation is in [config_merge.py](../scripts/config_merge.py).

| Destination | Merge behavior |
|---|---|
| Codex TOML | Updates `model`, `model_provider`, `model_reasoning_effort`, `model_catalog_json`, values from `[model_providers.enmaas]`, and selected `[mcp_servers]` entries. Other fields, unselected MCP servers, projects, providers, permissions, and comments are preserved. |
| Codex model catalog | Refreshes repository entries by unique `slug`, retains user entries with other slugs and unrelated top-level data, and appends missing repository entries. |
| Claude JSON | Recursively merges the template's values, retaining unrelated settings and MCP configuration. |
| OpenCode JSON/JSONC | Uses the same recursive merge and special provider-policy handling, editing the sole existing config file in place. |
| Selected MCP entries | Adds missing selected entries. Conflicting managed OpenCode URL/type/command/codemode or nested OAuth callback values require review, as do conflicting Codex URL/command/argument values. Missing managed OAuth fields are filled; unrelated nested settings are preserved. Retains unrelated servers, extra settings, disabled states, tool filters, and tool/MCP policies. |
| OpenCode `AGENTS.md` | Refreshes only the marked Serena block, adopts the exact legacy section, or appends it while preserving other text. Custom unmarked Serena sections and invalid markers require review. |
| Recognized Python helper | Updates the installer-managed source, with the original saved in the snapshot. An unrecognized custom script is not replaced. |
| Managed LaunchAgent plist | Updates the label, arguments, and `RunAtLoad`; unrelated plist fields remain. A recognized native agent is retained unchanged. |

### Structured edits

TOML uses `tomlkit` to retain comments and existing structure. An incompatible existing table type is a real conflict, not an instruction to replace unrelated data.

JSON/JSONC objects are merged recursively; repository scalars and arrays replace their corresponding managed values. The span-based editor changes only differing values and inserts missing properties. Unchanged properties and comments retain their original text. Comments inside a replaced managed array or value are part of that replacement; original bytes remain in the snapshot. JSONC supports line/block comments and trailing commas. Duplicate object keys are rejected rather than interpreted ambiguously.

Removing a key from a repository template does not prune the installed JSON key. Custom providers and model entries remain; OpenCode's EnMaaS-only policy still denies unapproved provider IDs. The catalog refreshes managed slugs but does not automatically delete custom slugs, so the installed catalog can exceed the repository's 22 verified entries.

### Provider security policy

OpenCode policies for tools, MCP, and other non-provider actions are retained. EnMaaS provider rules are added if no `provider.use` rules exist, or retained when they already match. Conflicting rules and legacy provider filters require deliberate migration. Automatic merging does not weaken user security restrictions to make a model work.

## Actual conflicts

MCP configuration or extra settings alone no longer cause a refusal. Planning still stops for:

- Invalid TOML/JSON/JSONC/plist, duplicate JSON keys, incompatible managed table types, or malformed model catalogs.
- Two competing OpenCode JSON and JSONC files.
- Direct destination symlinks or non-regular files.
- Detected inline credentials in parsed configuration, or known process API-key values in raw content, before originals can be copied.
- Conflicting OpenCode provider policy or legacy filters.
- Conflicting selected MCP values, invalid GitLab endpoints, malformed MCP structures, or ambiguous OpenCode Serena instruction sections.
- Unrecognized custom macOS helper commands or a LaunchAgent with a different label.

All selected changes stop together; resolve a genuine conflict or select only unrelated clients. Credential checks are heuristics, not proof that every possible secret is detected. Keep credentials in Keychain or supported references before applying.

## Snapshots and applying changes

The [recovery implementation](../scripts/config_backup.py) uses `~/.local/state/ai-workbench`. A nonblocking advisory lock prevents concurrent operations by this installer on the same target home. It does not lock out editors or applications.

For a changing operation:

1. Recheck all planned files and validate their contents.
2. Create a unique, private snapshot directory under `backups/`.
3. Write every changed existing file as a numbered `.before` file and create `manifest.json` **before modifying any target**. Newly created files are recorded as previously absent.
4. Recheck the plan, record `applying`, and process changed targets. Each is re-read immediately before its write.
5. Protect a temporary file in the target directory before writing contents, flush and sync it, and replace the destination. Unix also syncs the directory; Windows does not perform directory fsync. Recovery can remove a previously created file.
6. Record `complete` when all changes finish.

The manifest records the target home, operation, relative managed paths, before/after SHA-256 checksums, original and installed modes, and recovery status. On Unix, snapshot directories use `0700`; originals, the manifest, and installed configurations use `0600`, while the Python helper uses `0700`. Original modes are recorded separately for recovery. Unchanged files are skipped; this is not a permission-repair operation.

On Windows, `pywin32` applies and verifies protected current-user-only DACLs on new files and recovery directories; `chmod` alone is not an access-control mechanism. Existing client files retain their current DACL and inheritance setting across replacement, including during rollback and recovery. Files owned by another user and reparse points require review. Historical ACLs are not saved or restored; recorded Windows modes cover read-only state only. Operations fail if private ACLs cannot be enforced. Windows uses a nonblocking byte-range lock rather than `fcntl`; open files or read-only targets can prevent replacement and require review. Directory fsync is unavailable, so no power-loss durability equivalent to Unix directory syncing is promised.

Snapshot preparation errors leave client files unchanged. Incomplete snapshot directories can remain. An unchanged operation creates no new snapshot. Snapshots are not automatically deleted and can contain private preferences; keep them out of Git and define retention separately.

## Rollback and explicit recovery

On a write error or handled interruption, automatic rollback attempts previously changed targets in reverse order, restoring their bytes and original modes and removing newly created files. It includes a target whose replacement succeeded just before a later error was raised. Failure to restore one target does not stop attempts on the remaining targets. The manifest records `rolled_back` or `rollback_failed`, including paths needing review when possible; original backups remain available even if updating the status fails.

Explicit `restore`:

- Validates the snapshot location, managed target paths, original checksums, and modes before making a plan.
- Skips files already at their original state.
- Refuses files that differ from both the original and recorded installed contents, so later user edits are not silently overwritten.
- Uses the same lock, preflight, snapshot, and rollback machinery. The pre-recovery state is saved in a new snapshot, allowing recovery to be undone.
- Uses the snapshot's recorded home and selection; it does not restore unrelated clients. Explicit `--home` must match the snapshot.

See [recovery commands](bootstrap.md#backups-and-recovery). There is no force mode that bypasses later-edit protection.

Atomic per-file replacement is not a multi-file power-loss transaction. Forced process termination, filesystem damage, rollback errors, or noncooperating concurrent edits can leave work for manual recovery. Newly created directories remain. ACLs, extended attributes, and ownership changes are not captured; this is configuration recovery, not a complete filesystem backup.

## Updates and repeatability

Initial installation and updates use the same pipeline. Updating Git alone does not modify installed files. Repeated applications skip unchanged bytes; custom catalog entries and unrelated installed settings are retained. Managed fields are refreshed from the repository and backed up before changes.

Models in the matrix describe repository coverage, not arbitrary user-added entries. The installer does not perform runtime compatibility checks, refresh running clients, or authorize extra providers merely because a definition exists.

## Activation and postprocessing

There are no arbitrary pre/post-install hooks. The installer does not access Keychain, export variables, load agents, restart clients, activate MCP servers, modify `.zshrc`, install applications, call EnMaaS, or delete old credentials. Login integration is explicit and remains inactive until the user activates it.

See [key security](security.md), [terminal usage](terminal-usage.md), and [installation](bootstrap.md) for those separate operations.

## Validation and boundaries

Syntax and credential checks are not full client-schema validation, comprehensive secret scanning, or a security audit. Script content is checked for known process API-key values, not interpreted as executable code or exhaustively scanned for arbitrary secrets.

After activating the installer virtual environment, run:

```bash
python3 scripts/check.py
python3 -m unittest discover -s tests -v
```

Tests cover selective installation, TOML/JSONC round trips, OpenCode and Codex MCP preservation, policy preservation, custom models, snapshot preparation, failures before and after target replacement, byte/mode recovery, corrupted backups, and refusal to overwrite later edits. Native shell tests stub credential access and session commands; regular tests do not use Keychain or the gateway.

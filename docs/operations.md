# Operations and governance

## Development checks

Run these checks before submitting repository changes, from the repository root with the installer virtual environment active:

```bash
python3 scripts/check.py
python3 -m unittest discover -s tests -v
```

These checks are for development and CI; they are not required to install client configuration. They do not access Keychain, authenticate MCP servers, or call the gateway. Live model discovery and inference require an explicit `--live` flag; see [model maintenance](models.md).

On native Windows, use the environment from the [Windows guide](install-windows.md#prepare-the-installer):

```powershell
./.local/venv/Scripts/python.exe -X utf8 scripts/check.py
./.local/venv/Scripts/python.exe -X utf8 -m unittest discover -s tests -v
```

Windows ACL integration tests run against isolated temporary homes only on Windows. Other platforms test the Windows branches with fakes; shell-only tests are skipped on native Windows, and symlink tests require suitable privileges or Developer Mode. The Linux CI job does not establish a native Windows runtime result.

## GitHub Actions CI

The `offline-checks` job in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs the offline validator and complete unit test suite on pushes, pull requests, and manual dispatch. It uses an Ubuntu 24.04 hosted runner and Python 3.12, installs `zsh` and the pinned Python requirements, and has a 15-minute timeout. The workflow grants only read access to repository contents and does not persist checkout credentials.

No EnMaaS or MCP credentials are required. The checks do not access Keychain, authenticate to remote services, install client configuration, or perform model inference. Dependency installation requires network access.

Inspect the repository's **Actions** tab for job logs. If checks do not start, inspect repository or organization Actions policies and any approval required for fork contributions. Configure the `Offline checks` status as a required check in the target branch's ruleset separately; the workflow does not change repository settings.

## MCP ownership and permissions

Distinguish user-managed servers from application runtime integrations. Record versions, transports, permissions, authentication procedures, and harmless checks in the [MCP inventory](mcp.md). Treat server activation as a separate operation from installing client configuration.

## Environment profiles

Separate corporate and personal gateways, accounts, directories, and permissions. Use `work`, `personal`, or `readonly` profiles only where these boundaries require different settings. Keep shared configuration minimal and use secret references instead of per-profile key copies.

## Client versions and compatibility

Record client versions and configuration schemas when validating a deployment. The OpenCode baseline is 2.4.2, and the Codex MCP configuration baseline is CLI 0.178.0. Review upgrades with regression checks for streaming, tools, and preservation of Gemini thought signatures across tool results. Keep verification dates attached to evidence rather than treating model availability as permanent.

## Security policy

The OpenCode global provider policy permits only the three exact EnMaaS IDs. Keep that control in place when merging configuration. Review sandbox boundaries, approvals, MCP tool permissions, prompt-injection defenses, and publication/deletion rules independently. Avoid blanket `--auto` and unrestricted Keychain access.

## Secret scanning and incident response

Run the repository's offline checks before review. Apply an approved, version-pinned secret scanner and available GitHub secret scanning as separate safeguards. Treat exposed keys as compromised, rotate and revoke them, and account for Git history, logs, and backups. Basic configuration checks do not replace incident handling.

## Recovery and removal

Validate recovery under a clean account or on a new Mac. Review managed files before removal, preserve unrelated client settings, and keep sanitized backups private. Use [recovery snapshots](bootstrap.md#backups-and-recovery) to restore selected configuration changes, and review later-edit conflicts before recovery. For the optional Python-based login integration, reapply its managed configuration after changing interpreters; native zsh agents are retained separately. Decide how Keychain recovery and device loss are handled independently of repository recovery.

## Model lifecycle

Track metadata sources, context and modality limits, effort settings, rate limits, and costs. Discovery does not authorize new model use. Verify API routes and relevant features before changing a catalog, and keep unsupported definitions out of the installed ChatGPT/Codex catalog.

## Shared working practices

Keep approved global/project instructions, skills, and repeatable workflows under version control. Separate general guidance from client-specific behavior. Define response-language preferences, review structure, GitHub issue/pull request workflows, and safe document handling where they affect the deployment.

## Observability without secrets

Retain only necessary diagnostic information, API failure status, and token-budget data. Sanitize before sharing, define retention limits, and never publish prompts, files, or session history automatically.

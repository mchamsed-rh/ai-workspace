#!/usr/bin/env python3
"""Merge selected client configurations with private recovery snapshots. Preview is the default."""
import argparse
import copy
import json
import os
import plistlib
import re
import sys
import tempfile
from runtime_requirements import require_python

require_python()

import tomllib
from pathlib import Path

import config_backup
import config_mcp
import config_opencode_auth
import config_platform
from config_merge import JsonDocument, merge_catalog, merge_codex

ROOT = Path(__file__).resolve().parents[1]
CLIENTS = ("codex", "claude", "opencode", "macos")
MODEL_CLIENTS = CLIENTS[:3]


class Plan(list):
    def __init__(self, home, entries=(), notices=()):
        super().__init__(entries)
        self.home = home.expanduser().resolve()
        self.notices = list(notices)


def secret_fields(value, path=""):
    """Find obvious embedded secrets, excluding environment references and helpers."""
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            location = f"{path}.{key}" if path else key
            sensitive = bool(re.search(r"(api[_-]?key|token|password|secret)$", key, re.I))
            sensitive = sensitive or key.lower() in ("authorization", "x-api-key")
            symbolic = isinstance(child, str) and (
                child.startswith(("{env:", "{file:", "${"))
                or (key == "env_key" and re.fullmatch(r"[A-Z_][A-Z_0-9]*", child))
            )
            if sensitive and isinstance(child, str) and child and not symbolic:
                found.append(location)
            found.extend(secret_fields(child, location))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(secret_fields(child, f"{path}[{index}]"))
    return found


def validate_contents(raw, target):
    # Prevent additional persistent copies of credentials already known to this process.
    for name in ("ENMAAS_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GITLAB_TOKEN", "GITLAB_API_TOKEN", "GITHUB_TOKEN", "GH_TOKEN"):
        value = os.environ.get(name, "")
        if len(value) >= 8 and value.encode() in raw:
            raise ValueError(f"Configuration contains an embedded key; no backup will be created: {target}")
    try:
        if target.suffix in (".json", ".jsonc"):
            data = JsonDocument(raw.decode(), comments=target.suffix == ".jsonc").root.value
        elif target.suffix == ".toml":
            data = tomllib.loads(raw.decode())
        elif target.suffix == ".plist":
            data = plistlib.loads(raw)
            if not isinstance(data, dict):
                raise ValueError
        else:
            return
    except Exception:
        raise ValueError(f"Cannot parse configuration; no files have been changed: {target}") from None
    if secret_fields(data):
        raise ValueError(f"Configuration contains an embedded key; no backup will be created: {target}")


def merge_json(existing, desired):
    result = copy.deepcopy(existing)
    for key, value in desired.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge_json(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def merge_opencode(existing, desired, *, opencode_key_backend=None):
    if not isinstance(existing, dict):
        raise ValueError("Existing OpenCode configuration must be a JSON object.")
    if any(key in existing for key in ("enabled_providers", "disabled_providers")):
        raise ValueError("Legacy OpenCode provider filters require a manual migration to provider.use policies.")
    policies = existing.get("policies", [])
    if not isinstance(policies, list) or any(not isinstance(rule, dict) for rule in policies):
        raise ValueError("Existing OpenCode policies require a manual review.")
    desired_provider_rules = [rule for rule in desired["policies"] if rule.get("action") == "provider.use"]
    existing_provider_rules = [rule for rule in policies if rule.get("action") == "provider.use"]
    if existing_provider_rules and existing_provider_rules != desired_provider_rules:
        raise ValueError("Existing OpenCode provider.use policies require a manual merge; security rules will not be overwritten.")
    config_opencode_auth.configure_backend(existing, opencode_key_backend)
    merged = merge_json(existing, desired)
    merged["policies"] = [copy.deepcopy(rule) for rule in policies if rule.get("action") != "provider.use"]
    merged["policies"].extend(copy.deepcopy(desired_provider_rules))
    return config_opencode_auth.configure_backend(merged, opencode_key_backend)


def render(home, *, mcp=(), gitlab_url=None, serena_command=None, opencode_key_backend=None):
    home = home.expanduser().resolve()
    files = {}
    template = (ROOT / "configs/codex/config.toml.template").read_text(encoding="utf-8")
    text = template.replace("@MODEL_CATALOG_JSON@", json.dumps(str(home / ".codex/models.json")))
    codex_mcp = config_mcp.codex_fragments_text(home, mcp, gitlab_url, serena_command)
    if codex_mcp:
        text = text.rstrip() + "\n\n" + codex_mcp.rstrip() + "\n"
    tomllib.loads(text)
    files["codex/config.toml"] = text.encode()
    for relative in ("codex/models.json", "claude/settings.json", "opencode/opencode.json"):
        raw = (ROOT / "configs" / relative).read_bytes()
        validate_contents(raw, Path(relative))
        files[relative] = raw
    if opencode_key_backend is not None:
        configured = config_opencode_auth.configure_backend(json.loads(files["opencode/opencode.json"]), opencode_key_backend)
        files["opencode/opencode.json"] = (json.dumps(configured, indent=2, ensure_ascii=False) + "\n").encode()
    extra = config_mcp.fragments(home, mcp, gitlab_url, serena_command)
    if extra:
        opencode = merge_json(json.loads(files["opencode/opencode.json"]), extra)
        files["opencode/opencode.json"] = (json.dumps(opencode, indent=2, ensure_ascii=False) + "\n").encode()
    if "serena" in config_mcp.selection(mcp):
        files["opencode/AGENTS.md"] = config_mcp.merge_instructions("").encode()
    agent = plistlib.loads((ROOT / "configs/macos/com.enmaas.codex-env.plist").read_bytes())
    agent["ProgramArguments"] = [sys.executable, str(home / ".local/bin/enmaas-keychain"), "load-env"]
    files["macos/com.enmaas.codex-env.plist"] = plistlib.dumps(agent)
    files["macos/enmaas-keychain"] = (ROOT / "scripts/enmaas_keychain.py").read_bytes()
    for relative, raw in files.items():
        validate_contents(raw, Path(relative))
    return files


def atomic_write(path, raw, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".ai-workbench-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            config_platform.protect_file(stream.fileno(), Path(name), mode)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        config_platform.prepare_replacement(Path(name), path, mode)
        os.replace(name, path)
        config_platform.sync_directory(path.parent)
    finally:
        if os.path.exists(name):
            config_platform.remove_temporary(Path(name))


def macos_variant(home):
    path = home / "Library/LaunchAgents/com.enmaas.codex-env.plist"
    raw = config_backup.read_target(path)
    if raw is None:
        return "managed"
    validate_contents(raw, path)
    agent = plistlib.loads(raw)
    if agent.get("Label") != "com.enmaas.codex-env":
        raise ValueError("The existing LaunchAgent uses a different label; review it manually.")
    args = agent.get("ProgramArguments", [])
    native = str(home / ".local/bin/set-codex-enmaas-env")
    if args in ([native], ["/bin/zsh", "-f", native], ["/bin/zsh", native]):
        return "native"
    if str(home / ".local/bin/enmaas-keychain") in args and args[-1:] == ["load-env"]:
        return "managed"
    raise ValueError("The existing LaunchAgent runs a custom command; review it manually.")


def install_plan(home, clients, *, mcp=(), gitlab_url=None, serena_command=None, opencode_key_backend=None):
    home = home.expanduser().resolve()
    groups = normalize_clients(clients)
    if opencode_key_backend is not None and "opencode" not in groups:
        raise ValueError("--opencode-key-backend requires OpenCode in --clients.")
    if opencode_key_backend == "macos-keychain" and sys.platform != "darwin":
        raise ValueError("The macos-keychain backend is supported only on macOS; use env on this platform.")
    mcp = config_mcp.selection(mcp)
    if mcp and not set(groups) & {"opencode", "codex"}:
        raise ValueError("--mcp requires OpenCode or Codex in --clients.")
    targets = {
        "codex/config.toml": home / ".codex/config.toml",
        "codex/models.json": home / ".codex/models.json",
        "claude/settings.json": home / ".claude/settings.json",
        "opencode/opencode.json": home / ".config/opencode/opencode.json",
        "macos/enmaas-keychain": home / ".local/bin/enmaas-keychain",
        "macos/com.enmaas.codex-env.plist": home / "Library/LaunchAgents/com.enmaas.codex-env.plist",
    }
    if "opencode" in groups:
        plain = targets["opencode/opencode.json"]
        commented = plain.with_suffix(".jsonc")
        has_plain = plain.exists() or plain.is_symlink()
        has_commented = commented.exists() or commented.is_symlink()
        if has_plain and has_commented:
            raise ValueError("Both opencode.json and opencode.jsonc exist; select one configuration file manually.")
        if has_commented:
            targets["opencode/opencode.json"] = commented
    files = render(home, mcp=mcp, gitlab_url=gitlab_url, serena_command=serena_command,
                   opencode_key_backend=opencode_key_backend)
    if "serena" in mcp:
        targets["opencode/AGENTS.md"] = home / ".config/opencode/AGENTS.md"
    plan = Plan(home)
    if "opencode" in groups:
        plan.notices.append("OpenCode key backend: " + (opencode_key_backend or "preserve installed choice; env for a new configuration") + ".")
    if "serena" in mcp:
        plan.notices.append("Serena must be installed separately; its executable is not downloaded or started.")
    if set(mcp) & {"atlassian", "gitlab", "google-workspace"}:
        plan.notices.append("MCP browser authentication is a separate step; OAuth credentials are not installed.")
    native_agent = "macos" in groups and macos_variant(home) == "native"
    if native_agent:
        plan.notices.append("Keeping the existing native zsh login agent; no Python login helper is installed.")
    for relative, target in targets.items():
        if relative.split("/")[0] not in groups or (native_agent and relative.startswith("macos/")):
            continue
        before = config_backup.read_target(target)
        raw = files[relative]
        if before is not None:
            validate_contents(before, target)
            if relative.endswith(".json"):
                document = JsonDocument(before.decode(), comments=target.suffix == ".jsonc")
                desired = json.loads(raw)
                if relative == "opencode/opencode.json":
                    if mcp:
                        config_mcp.check_conflicts(document.root.value, desired)
                    desired = merge_opencode(document.root.value, desired, opencode_key_backend=opencode_key_backend)
                elif relative == "codex/models.json":
                    desired = merge_catalog(document.root.value, desired)
                else:
                    desired = merge_json(document.root.value, desired)
                replacements = config_opencode_auth.REPLACEMENT_PATHS if relative == "opencode/opencode.json" and opencode_key_backend == "env" else ()
                raw = document.update(desired, replace_paths=replacements).encode()
            elif relative == "opencode/AGENTS.md":
                raw = config_mcp.merge_instructions(before.decode()).encode()
            elif relative == "codex/config.toml":
                desired = tomllib.loads(raw.decode())
                if mcp:
                    config_mcp.check_codex_conflicts(tomllib.loads(before.decode()), desired)
                raw = merge_codex(before.decode(), desired).encode()
            elif relative.endswith(".plist"):
                original = plistlib.loads(before)
                desired = merge_json(original, plistlib.loads(raw))
                raw = before if original == desired else plistlib.dumps(desired)
            elif relative == "macos/enmaas-keychain" and before != raw:
                if b'Manage one EnMaaS entry in macOS Keychain without printing the key.' not in before:
                    raise ValueError("The installed Keychain helper is custom; review it manually before replacing it.")
        validate_contents(raw, target)
        mode = 0o700 if relative == "macos/enmaas-keychain" else 0o600
        plan.append((target, before, raw, mode))
    return plan


def apply_plan(plan, home=None, operation="install", restores=None):
    if home is None:
        home = getattr(plan, "home", None)
    if home is None:
        if not plan:
            return None
        home = Path(os.path.commonpath([str(entry[0].parent) for entry in plan]))
    return config_backup.apply(plan, home, atomic_write, validate_contents, operation, restores)


def normalize_clients(clients):
    groups = set()
    for name in clients:
        if name == "all":
            groups.update(MODEL_CLIENTS)
        else:
            groups.add("codex" if name == "chatgpt" else name)
    if groups - set(CLIENTS):
        raise ValueError("Unknown client selection.")
    return [name for name in CLIENTS if name in groups]


def describe(plan):
    for notice in getattr(plan, "notices", []):
        print(notice)
    for target, before, raw, _ in plan:
        state = "unchanged" if before == raw else (
            "remove" if raw is None else ("merge / update" if before is not None else "create"))
        print(f"{state}: {target}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("render", "install", "backups", "restore"))
    parser.add_argument("--home", type=Path, help="Target home directory (default: current user's home).")
    parser.add_argument("--output", type=Path, default=ROOT / ".local/rendered", help="Render output directory.")
    parser.add_argument("--clients", nargs="+", choices=("chatgpt", *CLIENTS, "all"),
                        help="Choose one or more clients. 'all' selects clients, not the optional login agent.")
    parser.add_argument("--opencode-key-backend", choices=config_opencode_auth.BACKENDS,
                        help="OpenCode credentials: env (portable) or macos-keychain (macOS only, OpenCode 2.4.6 verified). Omit to preserve an installed choice; new configurations use env.")
    parser.add_argument("--with-login-agent", action="store_true", help="Also install the optional GUI login integration.")
    parser.add_argument("--mcp", nargs="+", choices=(*config_mcp.SERVERS, "all"),
                        help="Optional OpenCode or Codex MCP servers. 'all' selects all supported servers, not credentials.")
    parser.add_argument("--gitlab-url", help="Explicit HTTPS GitLab MCP endpoint, ending in /api/v4/mcp.")
    parser.add_argument("--serena-command", type=Path,
                        help=f"Absolute Serena executable path (default: TARGET_HOME/.local/bin/{config_mcp.SERENA_EXECUTABLE}).")
    parser.add_argument("--with-atlassian-mcp", action="store_true", help="Alias for --mcp atlassian.")
    parser.add_argument("--backup", type=Path, help="Recovery snapshot directory for restore.")
    parser.add_argument("--apply", action="store_true", help="Apply installation or recovery. Preview is the default.")
    args = parser.parse_args(argv)
    home = (args.home or Path.home()).expanduser().resolve()
    if args.action in ("backups", "restore") and (args.clients or args.with_login_agent or args.with_atlassian_mcp
                                                or args.mcp or args.gitlab_url or args.serena_command or args.opencode_key_backend):
        parser.error("Recovery commands use the snapshot's file selection, not client or optional integration flags.")
    if args.action == "backups":
        snapshots = config_backup.list_snapshots(home)
        for directory, status in snapshots:
            print(f"{status}: {directory}")
        if not snapshots:
            print("No recovery snapshots found.")
        return
    if args.action == "restore":
        if args.backup is None:
            parser.error("restore requires --backup SNAPSHOT_DIRECTORY.")
        restored_home, entries = config_backup.restore_plan(args.backup, validate_contents, args.home)
        plan = Plan(restored_home, entries)
        describe(plan)
        if args.apply:
            apply_plan(plan, operation="restore", restores=args.backup.resolve())
            print("Recovery complete. Restart affected clients and services separately.")
        else:
            print("Recovery preview only. Add --apply to restore these files.")
        return
    if args.backup is not None:
        parser.error("--backup is only valid with restore.")
    if args.action == "install" and not args.clients and not args.with_login_agent:
        parser.error("Choose --clients claude, chatgpt, opencode, a combination, or all. Login automation is opt-in.")
    groups = normalize_clients(args.clients or (CLIENTS if args.action == "render" else ()))
    if args.with_login_agent and "macos" not in groups:
        groups.append("macos")
    mcp = config_mcp.selection((args.mcp or []) + (["atlassian"] if args.with_atlassian_mcp else []))
    if mcp and not set(groups) & {"opencode", "codex"}:
        parser.error("--mcp requires OpenCode or Codex in --clients.")
    if args.opencode_key_backend is not None and "opencode" not in groups:
        parser.error("--opencode-key-backend requires OpenCode in --clients.")
    options = {"mcp": mcp, "gitlab_url": args.gitlab_url, "serena_command": args.serena_command,
               "opencode_key_backend": args.opencode_key_backend}
    if args.action == "render":
        for relative, raw in render(home, **options).items():
            if relative.split("/")[0] in groups:
                atomic_write(args.output / relative, raw, 0o700 if relative.endswith("enmaas-keychain") else 0o600)
        print(f"Configurations rendered: {args.output.resolve()}")
        print("Target applications have not been changed.")
        return
    plan = install_plan(home, groups, **options)
    describe(plan)
    if args.apply:
        apply_plan(plan)
        print("Installation complete. Keychain entries and running services are not changed automatically.")
    else:
        print("Preview only. Add --apply to write changes.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)

"""Private recovery snapshots and transactional writes for configuration files."""
import contextlib
import datetime
import hashlib
import json
import stat
import uuid
from pathlib import Path
import config_platform

STATE = Path(".local/state/ai-workbench")
TARGETS = {
    ".codex/config.toml", ".codex/models.json", ".claude/settings.json",
    ".config/opencode/opencode.json", ".config/opencode/opencode.jsonc", ".config/opencode/AGENTS.md",
    ".local/bin/enmaas-keychain", "Library/LaunchAgents/com.enmaas.codex-env.plist",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest() if raw is not None else None


def read_target(path):
    if config_platform.is_link(path):
        raise ValueError(f"A configuration target is a symlink or reparse point; review it manually: {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"A configuration target is not a regular file: {path}")
    return path.read_bytes() if path.exists() else None


def private_directory(path):
    config_platform.private_directory(path)


@contextlib.contextmanager
def install_lock(home):
    state = home / STATE
    private_directory(state)
    with config_platform.install_lock(state / "install.lock"):
        yield


def check_plan(plan, validate):
    seen = set()
    for target, before, after, _ in plan:
        if target in seen:
            raise ValueError("An installation plan contains duplicate targets.")
        seen.add(target)
        config_platform.check_target(target)
        if read_target(target) != before:
            raise ValueError(f"The file has changed since planning: {target}")
        if before is not None:
            validate(before, target)
        if after is not None:
            validate(after, target)


def write_manifest(directory, manifest, writer):
    raw = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    writer(directory / "manifest.json", raw, 0o600)


def apply(plan, home, writer, validate, operation="install", restores=None):
    changes = [entry for entry in plan if entry[1] != entry[2]]
    if not changes:
        check_plan(plan, validate)
        return None
    home = home.expanduser().resolve()
    with install_lock(home):
        check_plan(plan, validate)
        root = home / STATE / "backups"
        private_directory(root)
        now = datetime.datetime.now(datetime.timezone.utc)
        directory = root / (now.strftime("%Y%m%dT%H%M%S.%fZ-") + uuid.uuid4().hex[:8])
        private_directory(directory)
        manifest = {"format": 1, "created": now.isoformat(), "home": str(home),
                    "operation": operation, "status": "prepared", "files": []}
        if restores is not None:
            manifest["restores"] = str(restores)
        originals = {}
        # Every original and the recovery manifest are written before the first target write.
        for index, (target, before, after, mode) in enumerate(changes):
            try:
                relative = target.relative_to(home).as_posix()
            except ValueError:
                raise ValueError("A configuration target is outside the selected home directory.") from None
            old_mode = stat.S_IMODE(target.stat().st_mode) if before is not None else None
            if old_mode is not None and old_mode & ~0o777:
                raise ValueError("Special configuration file permission bits require manual review.")
            backup = f"{index:04d}.before" if before is not None else None
            if before is not None:
                writer(directory / backup, before, 0o600)
            originals[target] = (before, old_mode)
            manifest["files"].append({
                "target": relative, "backup": backup, "before_sha256": digest(before),
                "after_sha256": digest(after), "before_mode": old_mode,
                "after_mode": mode if after is not None else None,
            })
        write_manifest(directory, manifest, writer)
        print(f"Recovery snapshot: {directory}")
        attempted = []
        try:
            check_plan(plan, validate)
            manifest["status"] = "applying"
            write_manifest(directory, manifest, writer)
            for target, before, after, mode in changes:
                if read_target(target) != before:
                    raise ValueError(f"The file has changed since planning: {target}")
                attempted.append((target, before, after))
                if after is None:
                    target.unlink()
                else:
                    writer(target, after, mode)
            manifest["status"] = "complete"
            write_manifest(directory, manifest, writer)
        except BaseException:
            failures = []
            for target, before, after in reversed(attempted):
                try:
                    current = read_target(target)
                    if current == before:
                        continue
                    if current != after:
                        raise ValueError("The target changed concurrently during recovery.")
                    if before is None:
                        target.unlink()
                    else:
                        writer(target, before, originals[target][1])
                except Exception:
                    failures.append(target.relative_to(home).as_posix())
            manifest["status"] = "rollback_failed" if failures else "rolled_back"
            if failures:
                manifest["recovery_needed"] = failures
            try:
                write_manifest(directory, manifest, writer)
            except Exception:
                # The initial manifest and all originals already exist independently.
                pass
            if failures:
                raise ValueError(f"Automatic recovery is incomplete. Review the snapshot: {directory}") from None
            raise
        return directory


def restore_plan(directory, validate, requested_home=None):
    directory = directory.expanduser()
    if config_platform.is_link(directory):
        raise ValueError("The recovery snapshot must not be a symlink.")
    directory = directory.resolve()
    manifest_path = directory / "manifest.json"
    if config_platform.is_link(manifest_path):
        raise ValueError("The recovery manifest must not be a symlink.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["format"] != 1 or not isinstance(manifest["files"], list):
            raise ValueError
        home = Path(manifest["home"])
        if not home.is_absolute() or home != home.resolve():
            raise ValueError
        if directory.parent != home / STATE / "backups":
            raise ValueError
    except (OSError, KeyError, TypeError, ValueError):
        raise ValueError("Invalid recovery snapshot or manifest location.") from None
    if requested_home is not None and requested_home.expanduser().resolve() != home:
        raise ValueError("The recovery snapshot belongs to a different target home directory.")
    entries, seen = [], set()
    try:
        for entry in manifest["files"]:
            relative = entry["target"]
            if relative not in TARGETS or relative in seen:
                raise ValueError("The recovery snapshot contains an invalid or duplicate target.")
            seen.add(relative)
            target = home / relative
            backup = entry["backup"]
            if backup is None:
                if entry["before_sha256"] is not None or entry["before_mode"] is not None:
                    raise ValueError("Invalid recovery metadata for a new file.")
                original, mode = None, 0o600
            else:
                if not isinstance(backup, str) or not backup.endswith(".before") or Path(backup).name != backup:
                    raise ValueError("Invalid recovery file name.")
                original = read_target(directory / backup)
                mode = entry["before_mode"]
                if original is None or digest(original) != entry["before_sha256"]:
                    raise ValueError("A recovery file is missing or has an invalid checksum.")
                if type(mode) is not int or not 0 <= mode <= 0o777:
                    raise ValueError("Invalid recovery permissions.")
                validate(original, target)
            current = read_target(target)
            if current == original:
                continue
            if digest(current) != entry["after_sha256"]:
                raise ValueError(f"The file changed after installation; recovery will not overwrite it: {target}")
            entries.append((target, current, original, mode))
    except (KeyError, TypeError):
        raise ValueError("Invalid recovery file metadata.") from None
    return home, entries


def list_snapshots(home):
    root = home.expanduser().resolve() / STATE / "backups"
    if not root.exists():
        return []
    result = []
    for directory in sorted(root.iterdir(), reverse=True):
        if config_platform.is_link(directory) or not directory.is_dir():
            continue
        try:
            manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            status = manifest.get("status")
            if status not in {"prepared", "applying", "complete", "rolled_back", "rollback_failed"}:
                status = "invalid"
        except (OSError, ValueError, TypeError, AttributeError):
            status = "incomplete"
        result.append((directory, status))
    return result

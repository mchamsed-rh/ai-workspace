"""Merging, client selection, and recovery tests using isolated homes only."""
import contextlib
import copy
import hashlib
import io
import json
import os
import plistlib
import random
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch
from platform_helpers import assert_mode, symlink_or_skip

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config_backup
import configure
from config_merge import JsonDocument


class HomeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name).resolve() / "home with spaces"
        self.output = io.StringIO()
        self.capture = contextlib.redirect_stdout(self.output)
        self.capture.__enter__()

    def tearDown(self):
        self.capture.__exit__(None, None, None)
        self.temp.cleanup()

    def write(self, relative, text, mode=0o640):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
        path.chmod(mode)
        return path

    def install(self, clients):
        plan = configure.install_plan(self.home, clients)
        return configure.apply_plan(plan)

    def manifest(self, snapshot):
        return json.loads((snapshot / "manifest.json").read_text())

    def seed_codex_claude(self):
        toml = self.write(".codex/config.toml", '# Keep this comment\nmodel = "custom"\n[mcp_servers.local]\ncommand = "mcp-local"\n')
        claude = self.write(".claude/settings.json", '{"mcpServers":{"local":{"command":"mcp-local"}}}\n')
        return toml, claude


class MergeTests(HomeTest):
    def test_codex_preserves_mcp_projects_permissions_comments_and_other_providers(self):
        original = '''# Personal configuration
model = "old" # selected model
sandbox_mode = "workspace-write"
approval_policy = "on-request"
[projects."/tmp/project"]
trust_level = "trusted"
[mcp_servers.local]
command = "mcp-local"
args = ["--readonly"]
# Keep this server comment.
[model_providers.other]
name = "Other gateway"
base_url = "https://example.invalid/v1"
'''
        path = self.write(".codex/config.toml", original)
        old = tomllib.loads(original)
        snapshot = self.install(["chatgpt"])
        new = tomllib.loads(path.read_text())
        for key in ("sandbox_mode", "approval_policy", "projects", "mcp_servers"):
            self.assertEqual(new[key], old[key])
        self.assertEqual(new["model_providers"]["other"], old["model_providers"]["other"])
        self.assertEqual(new["model"], "gpt-6.1-sol")
        self.assertIn("# Keep this server comment.", path.read_text())
        self.assertIn("# selected model", path.read_text())
        entry = next(e for e in self.manifest(snapshot)["files"] if e["target"] == ".codex/config.toml")
        self.assertEqual((snapshot / entry["backup"]).read_bytes(), original.encode())
        self.assertIsNone(self.install(["codex"]))

    def test_codex_updates_inline_provider_table_without_losing_unmanaged_values(self):
        path = self.write(".codex/config.toml", 'model_providers = {other = {name = "Other"}, enmaas = {name = "Old", custom = true}}\n')
        self.install(["codex"])
        data = tomllib.loads(path.read_text())
        self.assertEqual(data["model_providers"]["other"]["name"], "Other")
        self.assertIs(data["model_providers"]["enmaas"]["custom"], True)
        self.assertEqual(data["model_providers"]["enmaas"]["name"], "EnMaaS")

    def test_codex_removes_legacy_provider_auth_without_losing_custom_fields(self):
        original = '''model = "custom"
[model_providers.enmaas]
name = "Old"
requires_openai_auth = false
request_max_retries = 2
'''
        path = self.write(".codex/config.toml", original)
        self.install(["codex"])
        data = tomllib.loads(path.read_text())
        self.assertNotIn("requires_openai_auth", data["model_providers"]["enmaas"])
        self.assertEqual(data["model_providers"]["enmaas"]["request_max_retries"], 2)
        self.assertEqual(data["model_providers"]["enmaas"]["env_key"], "ENMAAS_API_KEY")

    def test_codex_custom_provider_auth_conflicts_with_managed_env_key(self):
        original = '''model = "custom"
[model_providers.enmaas]
env_key = "ENMAAS_API_KEY"
[model_providers.enmaas.auth]
command = "custom-auth"
'''
        path = self.write(".codex/config.toml", original)
        with self.assertRaisesRegex(ValueError, "choose one authentication mode"):
            self.install(["codex"])
        self.assertEqual(path.read_text(), original)
        self.assertFalse((self.home / config_backup.STATE).exists())

    def test_catalog_keeps_custom_models_and_top_level_settings(self):
        original = {"custom_note": "retain", "models": [
            {"slug": "custom-model", "display_name": "Custom"},
            {"slug": "gpt-6.1-sol", "display_name": "Outdated"},
        ]}
        path = self.write(".codex/models.json", json.dumps(original))
        self.install(["codex"])
        data = json.loads(path.read_text())
        self.assertEqual(data["custom_note"], "retain")
        self.assertIn(original["models"][0], data["models"])
        self.assertEqual(len(data["models"]), 23)
        self.assertNotIn(original["models"][1], data["models"])
        self.assertIsNone(self.install(["codex"]))

    def test_claude_keeps_mcp_permissions_and_nonmanaged_environment(self):
        original = {"mcpServers": {"local": {"command": "mcp-local"}},
                    "permissions": {"deny": ["Shell(rm *)"]}, "env": {"MCP_SETTING": "local"}}
        path = self.write(".claude/settings.json", json.dumps(original, indent=4))
        self.install(["claude"])
        data = json.loads(path.read_text())
        self.assertEqual(data["mcpServers"], original["mcpServers"])
        self.assertEqual(data["permissions"], original["permissions"])
        self.assertEqual(data["env"]["MCP_SETTING"], "local")
        self.assertEqual(data["apiKeyHelper"], "/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w")
        self.assertIsNone(self.install(["claude"]))

    def test_opencode_jsonc_preserves_comments_mcp_and_tool_restrictions(self):
        original = '''// User settings
{
  // Keep MCP separate from model provider policy.
  "mcp": {"local": {"url": "https://example.invalid/a//b", "enabled": true,},},
  "policies": [{"action":"tool.use", "resource":"shell", "effect":"deny"}],
  "notes": "Unicode: žluťoučký /* not a comment */", /* retain this comment */
}
'''
        path = self.write(".config/opencode/opencode.jsonc", original)
        self.install(["opencode"])
        data = JsonDocument(path.read_text(), comments=True).root.value
        self.assertEqual(data["mcp"], {"local": {"url": "https://example.invalid/a//b", "enabled": True}})
        self.assertEqual(data["policies"][0]["action"], "tool.use")
        self.assertIn("// Keep MCP separate", path.read_text())
        self.assertIn("/* retain this comment */", path.read_text())
        self.assertIn("žluťoučký", path.read_text())
        self.assertFalse(path.with_suffix(".json").exists())
        self.assertIsNone(self.install(["opencode"]))

    def test_opencode_existing_providers_without_policy_are_migrated_with_backup(self):
        template = json.loads((ROOT / "configs/opencode/opencode.json").read_text())
        original = copy.deepcopy(template)
        del original["policies"]
        original["mcp"] = {"local": {"command": "mcp-local"}}
        before = json.dumps(original, indent=2) + "\n"
        path = self.write(".config/opencode/opencode.json", before)

        plan = configure.install_plan(self.home, ["opencode"])
        self.assertEqual(path.read_text(), before, "Preview must not write")
        self.assertEqual(len(plan), 1)
        snapshot = configure.apply_plan(plan)
        installed = json.loads(path.read_text())
        self.assertEqual(installed["policies"], template["policies"])
        self.assertEqual({k: v for k, v in installed.items() if k != "policies"}, original)
        entry, = self.manifest(snapshot)["files"]
        self.assertEqual(entry["target"], ".config/opencode/opencode.json")
        self.assertEqual((snapshot / entry["backup"]).read_bytes(), before.encode())
        self.assertIsNone(self.install(["opencode"]))
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.home / ".codex").exists())

    def test_two_opencode_files_are_an_actual_conflict(self):
        self.write(".config/opencode/opencode.json", "{}")
        self.write(".config/opencode/opencode.jsonc", "{}")
        with self.assertRaisesRegex(ValueError, "Both opencode"):
            configure.install_plan(self.home, ["claude", "opencode"])
        self.assertFalse((self.home / ".claude").exists())

    def test_malformed_files_and_inline_credentials_stop_before_backups(self):
        examples = [
            (".codex/config.toml", 'model = "sensitive-example"\nmodel = "duplicate"', "codex"),
            (".codex/config.toml", '[mcp_servers.local.env]\nAPI_KEY="example-only"', "codex"),
            (".claude/settings.json", '{"a":1,"a":2}', "claude"),
            (".config/opencode/opencode.jsonc", '{/* unfinished', "opencode"),
        ]
        for relative, raw, client in examples:
            with self.subTest(relative=relative, client=client):
                path = self.write(relative, raw)
                with self.assertRaises(ValueError) as error:
                    configure.install_plan(self.home, [client])
                self.assertNotIn("sensitive-example", str(error.exception))
                self.assertEqual(path.read_text(), raw)
                self.assertFalse((self.home / config_backup.STATE).exists())
                path.unlink()

    def test_known_key_in_jsonc_comment_is_not_copied_to_backup(self):
        path = self.write(".config/opencode/opencode.jsonc", '// offline-secret-value\n{}')
        with patch.dict(os.environ, {"ENMAAS_API_KEY": "offline-secret-value"}):
            with self.assertRaisesRegex(ValueError, "embedded key"):
                configure.install_plan(self.home, ["opencode"])
        self.assertTrue(path.exists())
        self.assertFalse((self.home / config_backup.STATE).exists())

    def test_managed_login_agent_is_updated_with_custom_fields_preserved(self):
        helper = self.write(".local/bin/enmaas-keychain", b'# Manage one EnMaaS entry in macOS Keychain without printing the key.\n# previous version\n', 0o700)
        original = {"Label": "com.enmaas.codex-env", "RunAtLoad": False,
                    "ProgramArguments": ["/old/python", str(helper), "load-env"],
                    "ProcessType": "Background", "EnvironmentVariables": {"CUSTOM_SETTING": "keep"}}
        path = self.write("Library/LaunchAgents/com.enmaas.codex-env.plist", plistlib.dumps(original))
        self.install(["macos"])
        data = plistlib.loads(path.read_bytes())
        self.assertEqual(data["ProcessType"], "Background")
        self.assertEqual(data["EnvironmentVariables"], {"CUSTOM_SETTING": "keep"})
        self.assertEqual(data["ProgramArguments"][0], sys.executable)
        self.assertTrue(data["RunAtLoad"])
        self.assertEqual(helper.read_bytes(), (ROOT / "scripts/enmaas_keychain.py").read_bytes())

    def test_invalid_plist_does_not_echo_its_contents(self):
        self.write("Library/LaunchAgents/com.enmaas.codex-env.plist", '<plist><dict>sensitive-example')
        with self.assertRaisesRegex(ValueError, "Cannot parse") as error:
            configure.install_plan(self.home, ["macos"])
        self.assertNotIn("sensitive-example", str(error.exception))
        self.assertFalse((self.home / config_backup.STATE).exists())

    def test_existing_native_login_agent_is_retained(self):
        original = {"Label": "com.enmaas.codex-env", "RunAtLoad": True,
                    "ProgramArguments": [str(self.home / ".local/bin/set-codex-enmaas-env")]}
        path = self.write("Library/LaunchAgents/com.enmaas.codex-env.plist", plistlib.dumps(original))
        before = path.read_bytes()
        plan = configure.install_plan(self.home, ["claude", "macos"])
        self.assertTrue(plan.notices)
        self.assertFalse(any("LaunchAgents" in str(entry[0]) for entry in plan))
        configure.apply_plan(plan)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.home / ".local/bin/enmaas-keychain").exists())


class JsonRoundTripTests(unittest.TestCase):
    def test_jsonc_nested_edits_and_insertions_round_trip(self):
        sources = ['{}', '{/*empty*/}', '{"x":1}', '{"x":1,}',
                   '{"x":1 // comment\n}', '{"x": {"a": 2, /* inner */}, // end\n}',
                   '{"x": [true, {"url":"a//b"},],}', '{"x":"escaped \\\" quote"}']
        for text in sources:
            with self.subTest(text=text):
                document = JsonDocument(text, comments=True)
                data = copy.deepcopy(document.root.value)
                data["new"] = {"unicode": "žluťoučký", "array": [None, True, 42]}
                if isinstance(data.get("x"), dict):
                    data["x"]["new"] = False
                result = document.update(data)
                self.assertEqual(JsonDocument(result, comments=True).root.value, data)
                self.assertEqual(JsonDocument(result, comments=True).update(data), result)

    def test_strict_json_rejects_jsonc_and_ambiguous_values(self):
        for text in ('{/*x*/}', '{"a":1,}', '{"a":NaN}', '{"a":Infinity}', '{"a":1,"a":2}', '[]', '{unquoted:1}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                JsonDocument(text)

    def test_round_trip_deterministic_generated_documents(self):
        rng = random.Random(104)
        values = [None, True, False, 1, 1.0, "x//y", "quote \\\"", {"nested": [1, False]}]
        for _ in range(150):
            source = {f"field-{n}": copy.deepcopy(rng.choice(values)) for n in range(rng.randrange(6))}
            desired = copy.deepcopy(source)
            desired["managed"] = copy.deepcopy(rng.choice(values))
            if source:
                key = next(iter(source))
                desired[key] = copy.deepcopy(rng.choice(values))
                if isinstance(source[key], dict) and not isinstance(desired[key], dict):
                    pass
            text = json.dumps(source, indent=rng.choice([None, 2, 4]))
            result = JsonDocument(text).update(desired)
            self.assertEqual(json.loads(result), desired)
            self.assertEqual(JsonDocument(result).update(desired), result)


class SelectionTests(HomeTest):
    def test_aliases_combinations_and_all_exclude_login_agent(self):
        self.assertEqual(configure.normalize_clients(["chatgpt", "codex", "claude"]), ["codex", "claude"])
        self.assertEqual(configure.normalize_clients(["all"]), list(configure.MODEL_CLIENTS))

    def test_install_requires_an_explicit_selection(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            configure.main(["install", "--home", str(self.home), "--apply"])
        self.assertFalse(self.home.exists())

    def test_only_selected_clients_are_installed_without_login_automation(self):
        choices = [("claude",), ("chatgpt",), ("opencode",), ("claude", "opencode"), ("all",)]
        for index, clients in enumerate(choices):
            home = self.home / str(index)
            configure.main(["install", "--home", str(home), "--clients", *clients, "--apply"])
            groups = set(configure.normalize_clients(clients))
            self.assertEqual((home / ".claude/settings.json").exists(), "claude" in groups)
            self.assertEqual((home / ".codex/config.toml").exists(), "codex" in groups)
            self.assertEqual((home / ".config/opencode/opencode.json").exists(), "opencode" in groups)
            self.assertFalse((home / "Library/LaunchAgents").exists())
            self.assertFalse((home / ".local/bin/enmaas-keychain").exists())

    def test_login_agent_is_opt_in(self):
        configure.main(["install", "--home", str(self.home), "--clients", "claude", "--with-login-agent", "--apply"])
        self.assertTrue((self.home / ".claude/settings.json").exists())
        self.assertTrue((self.home / "Library/LaunchAgents/com.enmaas.codex-env.plist").exists())
        self.assertFalse((self.home / ".codex").exists())

    def test_render_selection_and_preview_do_not_touch_the_home(self):
        output = Path(self.temp.name) / "rendered"
        configure.main(["render", "--home", str(self.home), "--output", str(output), "--clients", "claude"])
        self.assertEqual([p.relative_to(output).as_posix() for p in output.rglob("*") if p.is_file()], ["claude/settings.json"])
        configure.main(["install", "--home", str(self.home), "--clients", "claude"])
        configure.main(["backups", "--home", str(self.home)])
        self.assertFalse(self.home.exists())

    def test_unselected_malformed_configuration_does_not_block_installation(self):
        self.write(".codex/config.toml", "invalid: TOML")
        self.write(".config/opencode/opencode.json", "invalid JSON")
        self.install(["claude"])
        self.assertTrue((self.home / ".claude/settings.json").exists())


class BackupTests(HomeTest):
    def test_all_originals_are_saved_before_the_first_configuration_write(self):
        toml, claude = self.seed_codex_claude()
        before = {p: p.read_bytes() for p in (toml, claude)}
        plan = configure.install_plan(self.home, ["codex", "claude"])
        writer = configure.atomic_write
        checked = []

        def inspect_write(path, raw, mode=0o600):
            if path in {entry[0] for entry in plan} and not checked:
                snapshots = config_backup.list_snapshots(self.home)
                self.assertEqual(len(snapshots), 1)
                directory = snapshots[0][0]
                manifest = self.manifest(directory)
                for entry in manifest["files"]:
                    target = self.home / entry["target"]
                    if target in before:
                        self.assertEqual((directory / entry["backup"]).read_bytes(), before[target])
                checked.append(True)
            writer(path, raw, mode)

        with patch.object(configure, "atomic_write", side_effect=inspect_write):
            snapshot = configure.apply_plan(plan)
        self.assertTrue(checked)
        self.assertEqual(self.manifest(snapshot)["status"], "complete")
        for path in [snapshot, snapshot.parent]:
            assert_mode(self, path, 0o700)
        for path in snapshot.iterdir():
            assert_mode(self, path, 0o600)
        for entry in self.manifest(snapshot)["files"]:
            if entry["backup"]:
                raw = (snapshot / entry["backup"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["before_sha256"])
                self.assertEqual(entry["before_mode"], 0o666 if os.name == "nt" else 0o640)

    def test_backup_failure_prevents_all_configuration_writes(self):
        paths = self.seed_codex_claude()
        before = {p: p.read_bytes() for p in paths}
        writer = configure.atomic_write

        def fail_backup(path, raw, mode=0o600):
            if path.name.endswith(".before"):
                raise OSError("simulated backup failure")
            writer(path, raw, mode)

        with patch.object(configure, "atomic_write", side_effect=fail_backup):
            with self.assertRaisesRegex(OSError, "backup failure"):
                self.install(["codex", "claude"])
        self.assertEqual({p: p.read_bytes() for p in paths}, before)
        self.assertFalse((self.home / ".codex/models.json").exists())

    def test_midway_failure_restores_bytes_modes_and_removes_new_files(self):
        paths = self.seed_codex_claude()
        before = {p: p.read_bytes() for p in paths}
        writer = configure.atomic_write

        def fail_last(path, raw, mode=0o600):
            if path == paths[1]:
                raise OSError("simulated target failure")
            writer(path, raw, mode)

        with patch.object(configure, "atomic_write", side_effect=fail_last):
            with self.assertRaisesRegex(OSError, "target failure"):
                self.install(["codex", "claude"])
        self.assertEqual({p: p.read_bytes() for p in paths}, before)
        for path in paths:
            assert_mode(self, path, 0o640)
        self.assertFalse((self.home / ".codex/models.json").exists())
        snapshot = config_backup.list_snapshots(self.home)[0][0]
        self.assertEqual(self.manifest(snapshot)["status"], "rolled_back")

    def test_failure_after_atomic_replace_also_recovers_the_failed_target(self):
        path = self.write(".claude/settings.json", '{"custom": true}\n')
        before = path.read_bytes()
        writer = configure.atomic_write
        failed = []

        def fail_after_replace(target, raw, mode=0o600):
            writer(target, raw, mode)
            if target == path and not failed:
                failed.append(True)
                raise OSError("simulated directory sync failure")

        with patch.object(configure, "atomic_write", side_effect=fail_after_replace):
            with self.assertRaises(OSError):
                self.install(["claude"])
        self.assertEqual(path.read_bytes(), before)
        assert_mode(self, path, 0o640)

    def test_rollback_failure_keeps_snapshots_and_reports_recovery_needed(self):
        toml, claude = self.seed_codex_claude()
        old_toml = toml.read_bytes()
        writer = configure.atomic_write

        def fail_target_and_rollback(path, raw, mode=0o600):
            if path == claude or (path == toml and raw == old_toml):
                raise OSError("simulated write failure")
            writer(path, raw, mode)

        with patch.object(configure, "atomic_write", side_effect=fail_target_and_rollback):
            with self.assertRaisesRegex(ValueError, "recovery is incomplete"):
                self.install(["codex", "claude"])
        snapshot = config_backup.list_snapshots(self.home)[0][0]
        manifest = self.manifest(snapshot)
        self.assertEqual(manifest["status"], "rollback_failed")
        self.assertEqual(manifest["recovery_needed"], [".codex/config.toml"])
        self.assertFalse((self.home / ".codex/models.json").exists())
        home, entries = config_backup.restore_plan(snapshot, configure.validate_contents)
        configure.apply_plan(configure.Plan(home, entries), operation="restore", restores=snapshot)
        self.assertEqual(toml.read_bytes(), old_toml)

    def test_concurrent_edit_aborts_before_writing_any_configuration(self):
        toml, claude = self.seed_codex_claude()
        plan = configure.install_plan(self.home, ["codex", "claude"])
        original = toml.read_bytes()
        claude.write_text('{"user_changed": true}')
        with self.assertRaisesRegex(ValueError, "changed since planning"):
            configure.apply_plan(plan)
        self.assertEqual(toml.read_bytes(), original)
        self.assertEqual(claude.read_text(), '{"user_changed": true}')
        self.assertFalse((self.home / config_backup.STATE / "backups").exists())

    def test_completion_manifest_failure_rolls_back_all_targets(self):
        paths = self.seed_codex_claude()
        before = {p: p.read_bytes() for p in paths}
        writer = configure.atomic_write
        failed = []

        def fail_completion(path, raw, mode=0o600):
            if path.name == "manifest.json" and json.loads(raw)["status"] == "complete" and not failed:
                failed.append(True)
                raise OSError("simulated completion record failure")
            writer(path, raw, mode)

        with patch.object(configure, "atomic_write", side_effect=fail_completion):
            with self.assertRaisesRegex(OSError, "completion record"):
                self.install(["codex", "claude"])
        self.assertTrue(failed)
        self.assertEqual({p: p.read_bytes() for p in paths}, before)
        self.assertFalse((self.home / ".codex/models.json").exists())
        self.assertEqual(config_backup.list_snapshots(self.home)[0][1], "rolled_back")

    def test_rollback_preserves_noncooperating_user_edits_and_restores_other_files(self):
        toml, claude = self.seed_codex_claude()
        before_toml = toml.read_bytes()
        catalog = self.home / ".codex/models.json"
        user_change = '{"models":[{"slug":"user-change"}]}'
        writer = configure.atomic_write

        def interfere(path, raw, mode=0o600):
            if path == claude:
                catalog.write_text(user_change)
                raise OSError("simulated concurrent edit")
            writer(path, raw, mode)

        with patch.object(configure, "atomic_write", side_effect=interfere):
            with self.assertRaisesRegex(ValueError, "recovery is incomplete"):
                self.install(["codex", "claude"])
        self.assertEqual(catalog.read_text(), user_change)
        self.assertEqual(toml.read_bytes(), before_toml)
        snapshot = config_backup.list_snapshots(self.home)[0][0]
        self.assertEqual(self.manifest(snapshot)["recovery_needed"], [".codex/models.json"])

    def test_operations_are_locked_per_target_home(self):
        plan = configure.install_plan(self.home, ["claude"])
        with config_backup.install_lock(self.home):
            with self.assertRaisesRegex(ValueError, "Another configuration operation"):
                configure.apply_plan(plan)
        self.assertFalse((self.home / ".claude/settings.json").exists())

    def test_unchanged_install_does_not_create_another_snapshot(self):
        self.install(["claude"])
        count = len(config_backup.list_snapshots(self.home))
        self.assertIsNone(self.install(["claude"]))
        self.assertEqual(len(config_backup.list_snapshots(self.home)), count)


class RestoreTests(HomeTest):
    def prepare(self):
        paths = self.seed_codex_claude()
        before = {p: p.read_bytes() for p in paths}
        snapshot = self.install(["codex", "claude"])
        return paths, before, snapshot

    def test_restore_preview_apply_and_undo_restore(self):
        paths, before, snapshot = self.prepare()
        after = {p: p.read_bytes() for p in paths}
        catalog = self.home / ".codex/models.json"
        home, entries = config_backup.restore_plan(snapshot, configure.validate_contents)
        self.assertEqual(home, self.home)
        self.assertEqual({p: p.read_bytes() for p in paths}, after)
        restored_snapshot = configure.apply_plan(configure.Plan(home, entries), operation="restore", restores=snapshot)
        self.assertEqual({p: p.read_bytes() for p in paths}, before)
        for path in paths:
            assert_mode(self, path, 0o640)
        self.assertFalse(catalog.exists())
        self.assertEqual(config_backup.restore_plan(snapshot, configure.validate_contents)[1], [])
        home, entries = config_backup.restore_plan(restored_snapshot, configure.validate_contents)
        configure.apply_plan(configure.Plan(home, entries), operation="restore", restores=restored_snapshot)
        self.assertEqual({p: p.read_bytes() for p in paths}, after)
        self.assertTrue(catalog.exists())

    def test_restore_refuses_to_overwrite_later_user_edits(self):
        paths, _, snapshot = self.prepare()
        paths[1].write_text('{"later_user_setting": true}')
        current = {p: p.read_bytes() for p in paths}
        with self.assertRaisesRegex(ValueError, "changed after installation"):
            config_backup.restore_plan(snapshot, configure.validate_contents)
        self.assertEqual({p: p.read_bytes() for p in paths}, current)

    def test_restore_validates_backup_checksums_before_any_write(self):
        paths, _, snapshot = self.prepare()
        entry = next(e for e in self.manifest(snapshot)["files"] if e["backup"])
        (snapshot / entry["backup"]).write_bytes(b"corrupted")
        current = {p: p.read_bytes() for p in paths}
        with self.assertRaisesRegex(ValueError, "checksum"):
            config_backup.restore_plan(snapshot, configure.validate_contents)
        self.assertEqual({p: p.read_bytes() for p in paths}, current)

    def test_restore_rejects_manifest_path_traversal_and_wrong_home(self):
        _, _, snapshot = self.prepare()
        with self.assertRaisesRegex(ValueError, "different target home"):
            config_backup.restore_plan(snapshot, configure.validate_contents, self.home / "other")
        manifest = self.manifest(snapshot)
        manifest["files"][0]["target"] = "../../outside"
        (snapshot / "manifest.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, "invalid or duplicate target"):
            config_backup.restore_plan(snapshot, configure.validate_contents)

    def test_restore_refuses_symlinks(self):
        paths, _, snapshot = self.prepare()
        paths[0].unlink()
        symlink_or_skip(self, paths[0], self.home / "missing-file")
        with self.assertRaisesRegex(ValueError, "symlink"):
            config_backup.restore_plan(snapshot, configure.validate_contents)

    def test_cli_lists_previews_and_restores_only_the_snapshot_home(self):
        paths, before, snapshot = self.prepare()
        after = paths[0].read_bytes()
        configure.main(["backups", "--home", str(self.home)])
        self.assertIn(str(snapshot), self.output.getvalue())
        configure.main(["restore", "--backup", str(snapshot)])
        self.assertEqual(paths[0].read_bytes(), after)
        configure.main(["restore", "--backup", str(snapshot), "--apply"])
        self.assertEqual({p: p.read_bytes() for p in paths}, before)

    def test_incomplete_snapshot_listing_does_not_crash(self):
        directory = self.home / config_backup.STATE / "backups/broken"
        directory.mkdir(parents=True)
        (directory / "manifest.json").write_text("[]")
        self.assertEqual(config_backup.list_snapshots(self.home), [(directory, "incomplete")])

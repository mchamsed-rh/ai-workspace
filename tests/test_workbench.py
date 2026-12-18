import copy
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch
from platform_helpers import assert_mode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check
import configure
import enmaas_keychain
import probe_models


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name).resolve() / "home with spaces"

    def tearDown(self):
        self.temp.cleanup()

    def test_render_paths_are_portable(self):
        files = configure.render(self.home)
        toml = tomllib.loads(files["codex/config.toml"].decode())
        self.assertEqual(toml["model_catalog_json"], str(self.home / ".codex/models.json"))
        agent = plistlib.loads(files["macos/com.enmaas.codex-env.plist"])
        self.assertEqual(agent["ProgramArguments"][1], str(self.home / ".local/bin/enmaas-keychain"))
        self.assertEqual(agent["ProgramArguments"][0], sys.executable)

    def test_home_with_quotes_is_escaped(self):
        home = self.home / ('unicode ž name' if os.name == "nt" else 'quoted "name"')
        files = configure.render(home)
        parsed = tomllib.loads(files["codex/config.toml"].decode())
        self.assertEqual(parsed["model_catalog_json"], str(home / ".codex/models.json"))

    def test_dry_run_never_writes_home(self):
        configure.main(["install", "--clients", "all", "--home", str(self.home)])
        self.assertFalse(self.home.exists())

    def test_install_is_idempotent_and_private(self):
        plan = configure.install_plan(self.home, configure.CLIENTS)
        configure.apply_plan(plan)
        repeated = configure.install_plan(self.home, configure.CLIENTS)
        self.assertTrue(all(before == after for _, before, after, _ in repeated))
        assert_mode(self, self.home / ".claude/settings.json", 0o600)
        assert_mode(self, self.home / ".local/bin/enmaas-keychain", 0o700)

    def test_json_merge_preserves_user_settings(self):
        old = {"env": {"CUSTOM_FLAG": "on"}, "permissions": {"deny": ["example"]}}
        desired = {"env": {"ANTHROPIC_BASE_URL": "https://api.enmaas.devshift.net"}}
        result = configure.merge_json(old, desired)
        self.assertEqual(result["env"]["CUSTOM_FLAG"], "on")
        self.assertEqual(result["permissions"], old["permissions"])
        self.assertNotIn("ANTHROPIC_BASE_URL", old["env"])

    def test_secret_in_existing_config_blocks_backup_and_writes(self):
        p = self.home / ".claude/settings.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"env": {"ANTHROPIC_API_KEY": "example-only"}}))
        with self.assertRaisesRegex(ValueError, "embedded key"):
            configure.install_plan(self.home, ["claude"])
        self.assertEqual(list(p.parent.glob("*.bak-*")), [])
        self.assertEqual(json.loads(p.read_text())["env"]["ANTHROPIC_API_KEY"], "example-only")

    def test_existing_toml_merges_managed_values_without_changing_the_source(self):
        p = self.home / ".codex/config.toml"
        p.parent.mkdir(parents=True)
        p.write_text('model = "my-existing-model"\n[mcp_servers.local]\ncommand = "local-mcp"\n')
        plan = configure.install_plan(self.home, ["codex", "claude"])
        merged = tomllib.loads(next(after for target, _, after, _ in plan if target == p).decode())
        self.assertEqual(merged["model"], "gpt-6.1-sol")
        self.assertEqual(merged["mcp_servers"], {"local": {"command": "local-mcp"}})
        self.assertIn('model = "my-existing-model"', p.read_text())
        self.assertFalse((self.home / ".claude").exists())

    def test_existing_jsonc_is_used_instead_of_creating_another_file(self):
        p = self.home / ".config/opencode/opencode.jsonc"
        p.parent.mkdir(parents=True)
        p.write_text('{// Keep this comment\n"mcp": {"local": {"enabled": true}},}\n')
        plan = configure.install_plan(self.home, ["opencode"])
        self.assertEqual(plan[0][0], p)
        self.assertIn(b"// Keep this comment", plan[0][2])
        self.assertEqual(configure.JsonDocument(plan[0][2].decode(), comments=True).root.value["mcp"],
                         {"local": {"enabled": True}})
        self.assertFalse(p.with_suffix(".json").exists())

    def test_failed_install_rolls_back_prior_writes(self):
        a, b = self.home / "a", self.home / "b"
        real = configure.atomic_write
        count = 0
        def fail_second(path, raw, mode=0o600):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError("simulated failure")
            return real(path, raw, mode)
        with patch.object(configure, "atomic_write", side_effect=fail_second):
            with self.assertRaises(OSError):
                configure.apply_plan([(a, None, b"a", 0o600), (b, None, b"b", 0o600)])
        self.assertFalse(a.exists())
        self.assertFalse(b.exists())

    def test_changed_file_is_not_overwritten(self):
        plan = configure.install_plan(self.home, ["claude"])
        p = self.home / ".claude/settings.json"
        p.parent.mkdir(parents=True)
        p.write_text('{"changed": true}')
        with self.assertRaisesRegex(ValueError, "changed since planning"):
            configure.apply_plan(plan)
        self.assertEqual(json.loads(p.read_text()), {"changed": True})

    def test_secret_references_are_allowed_but_literals_are_not(self):
        self.assertFalse(configure.secret_fields({"apiKey": "{env:ENMAAS_API_KEY}"}))
        self.assertFalse(configure.secret_fields({"env_key": "ENMAAS_API_KEY"}))
        self.assertTrue(configure.secret_fields({"headers": {"Authorization": "Bearer example-only"}}))

    def test_snapshot_checks_are_offline(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/check.py")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class ProviderPolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / "configs/opencode/opencode.json").read_text())

    def test_catalog_contains_only_verified_responses_models(self):
        models = json.loads((ROOT / "configs/codex/models.json").read_text())["models"]
        verification = json.loads((ROOT / "data/verification-2026-11-27.json").read_text())
        supported = {model["model"] for model in verification["responses"] if model["text_ok"] and model["function_call_ok"]}
        self.assertEqual({model["slug"] for model in models}, supported)
        self.assertEqual(len(models), 22)
        self.assertTrue(all(model["visibility"] == "list" for model in models))
        self.assertFalse(any(model["slug"].startswith("gemini-") for model in models))

    def test_allowlist_is_installed(self):
        check.check_opencode_policy(self.config)

    def test_missing_deny_all_is_rejected(self):
        self.config["policies"].pop(0)
        with self.assertRaises(AssertionError):
            check.check_opencode_policy(self.config)

    def test_extra_provider_allow_is_rejected(self):
        self.config["policies"].append({"action": "provider.use", "resource": "openai", "effect": "allow"})
        with self.assertRaises(AssertionError):
            check.check_opencode_policy(self.config)

    def test_other_security_policies_are_preserved(self):
        restrictions = [
            {"action": "tool.use", "resource": "shell", "effect": "deny"},
            {"action": "mcp.use", "resource": "unapproved", "effect": "deny"},
        ]
        existing = {"policies": copy.deepcopy(restrictions)}
        merged = configure.merge_opencode(existing, self.config)
        self.assertEqual(merged["policies"], restrictions + self.config["policies"])
        self.assertEqual(existing["policies"], restrictions)
        check.check_opencode_policy(merged)
        self.assertEqual(configure.merge_opencode(merged, self.config), merged)

    def test_conflicting_provider_rules_require_manual_merge(self):
        existing = {"policies": [{"action": "provider.use", "resource": "enmaas-openai", "effect": "deny"}]}
        with self.assertRaisesRegex(ValueError, "manual merge"):
            configure.merge_opencode(existing, self.config)

    def test_legacy_filters_require_manual_migration(self):
        with self.assertRaisesRegex(ValueError, "manual migration"):
            configure.merge_opencode({"enabled_providers": ["openai"]}, self.config)


class KeychainTests(unittest.TestCase):
    def test_key_is_sent_only_over_stdin(self):
        calls = []
        def fake_run(args, **kwargs):
            calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, 0, "", "")
        key = "example-only-not-a-real-credential"
        with patch.object(enmaas_keychain.subprocess, "run", side_effect=fake_run), patch.object(enmaas_keychain, "read_key", return_value=key):
            enmaas_keychain.store_key(key)
        args, kwargs = calls[0]
        self.assertNotIn(key, args)
        self.assertIn(key, kwargs["input"])
        self.assertNotIn("-A", kwargs["input"].split())

    def test_keychain_error_does_not_echo_secret_output(self):
        result = subprocess.CompletedProcess([], 1, "sensitive-output", "sensitive-error")
        with patch.object(enmaas_keychain.subprocess, "run", return_value=result):
            with self.assertRaises(RuntimeError) as error:
                enmaas_keychain.read_key()
        self.assertNotIn("sensitive", str(error.exception))

    def test_wrapper_passes_key_only_in_child_environment(self):
        key = "example-only-not-a-real-credential"
        with patch.object(enmaas_keychain.sys, "platform", "darwin"), patch.object(enmaas_keychain, "read_key", return_value=key), patch.object(enmaas_keychain.os, "execvpe") as execute:
            enmaas_keychain.main(["run", "--", "echo", "OK"])
        executable, command, environment = execute.call_args.args
        self.assertEqual(executable, "echo")
        self.assertEqual(command, ["echo", "OK"])
        self.assertNotIn(key, command)
        self.assertEqual(environment["ENMAAS_API_KEY"], key)

    def test_empty_run_command_does_not_read_keychain(self):
        with patch.object(enmaas_keychain.sys, "platform", "darwin"), patch.object(enmaas_keychain, "read_key") as read:
            with self.assertRaises(SystemExit):
                enmaas_keychain.main(["run", "--"])
            read.assert_not_called()

    def test_invalid_key_never_reaches_security(self):
        with patch.object(enmaas_keychain.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                enmaas_keychain.store_key("a\nb")
            run.assert_not_called()


class ProtocolTests(unittest.TestCase):
    def test_protocol_routes(self):
        for protocol, route in [("responses", "/responses"), ("chat", "/chat/completions"), ("messages", "/messages")]:
            actual, body = probe_models.payload(protocol, "example-model")
            self.assertEqual(actual, route)
            self.assertEqual(body["model"], "example-model")
            self.assertFalse(body["stream"])


if __name__ == "__main__":
    unittest.main()

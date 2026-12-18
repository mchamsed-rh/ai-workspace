"""Credential backend selection stays offline and preserves portable configurations."""
import copy
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config_backup
import config_opencode_auth as auth
import configure
from config_merge import JsonDocument


class KeyBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home"
        self.target = self.home / ".config/opencode/opencode.jsonc"
        self.template = json.loads((ROOT / "configs/opencode/opencode.json").read_text())

    def install(self, backend=None):
        with patch.object(sys, "platform", "darwin"):
            plan = configure.install_plan(self.home, ["opencode"], opencode_key_backend=backend)
        return configure.apply_plan(plan)

    def read(self):
        path = self.target if self.target.exists() else self.target.with_suffix(".json")
        return JsonDocument(path.read_text(), comments=True).root.value

    def seed(self, config):
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.target.write_text('// User MCP and policy comments stay intact.\n' + json.dumps(config, indent=2) + '\n')
        return self.target.read_bytes()

    def test_default_template_and_fresh_install_are_portable_env(self):
        for config in (self.template, json.loads(configure.render(self.home)["opencode/opencode.json"])):
            self.assertNotIn("identities", config)
            for provider in config["providers"].values():
                self.assertEqual(provider["env"], ["ENMAAS_API_KEY"])
                self.assertNotIn("identity", provider)
        with patch.object(sys, "platform", "linux"):
            configure.apply_plan(configure.install_plan(self.home, ["opencode"]))
        self.assertEqual(self.read(), self.template)

    def test_keychain_install_preserves_settings_and_creates_recoverable_backup(self):
        config = copy.deepcopy(self.template)
        config["mcp"] = {"servers": {"custom": {"type": "remote", "url": "https://example.invalid/mcp"}}}
        config["identities"] = {"custom": {"type": "command", "name": "Custom", "command": ["custom-auth"]}}
        config["policies"].insert(0, {"action": "tool.use", "resource": "shell", "effect": "deny"})
        original = self.seed(config)
        with patch.object(sys, "platform", "darwin"):
            plan = configure.install_plan(self.home, ["opencode"], opencode_key_backend="macos-keychain")
        self.assertEqual(self.target.read_bytes(), original)
        snapshot = configure.apply_plan(plan)
        data = self.read()
        for provider in data["providers"].values():
            self.assertEqual(provider["identity"], auth.IDENTITY)
        self.assertEqual(data["identities"][auth.IDENTITY], auth.KEYCHAIN_IDENTITY)
        self.assertEqual(data["identities"]["custom"], config["identities"]["custom"])
        self.assertEqual(data["mcp"], config["mcp"])
        self.assertEqual(data["policies"], config["policies"])
        self.assertIn("// User MCP", self.target.read_text())
        self.assertIsNone(self.install("macos-keychain"))
        self.assertIsNone(self.install(), "Ordinary updates preserve the installed backend")
        _, entries = config_backup.restore_plan(snapshot, configure.validate_contents, self.home)
        configure.apply_plan(configure.Plan(self.home, entries), operation="restore", restores=snapshot)
        self.assertEqual(self.target.read_bytes(), original)

    def test_explicit_env_switch_removes_managed_identity_reference(self):
        self.install("macos-keychain")
        snapshot = self.install("env")
        self.assertIsNotNone(snapshot)
        data = self.read()
        for provider in data["providers"].values():
            self.assertNotIn("identity", provider)
            self.assertEqual(provider["env"], ["ENMAAS_API_KEY"])
        # Definitions can be shared with MCP or custom providers, so do not delete them.
        self.assertEqual(data["identities"][auth.IDENTITY], auth.KEYCHAIN_IDENTITY)
        self.assertIsNone(self.install("env"))

    def test_jsonc_env_switch_keeps_unrelated_comments(self):
        config = auth.configure_backend(self.template, "macos-keychain")
        config["mcp"] = {"custom": {"command": "keep"}}
        self.seed(config)
        self.install("env")
        self.assertIn("// User MCP", self.target.read_text())
        self.assertEqual(self.read()["mcp"], config["mcp"])

    def test_custom_identity_and_command_collisions_fail_before_writes(self):
        for backend in auth.BACKENDS:
            config = copy.deepcopy(self.template)
            config["providers"][auth.PROVIDERS[0]]["identity"] = "company-sso"
            original = self.seed(config)
            with self.assertRaisesRegex(ValueError, "identity is custom"):
                self.install(backend)
            self.assertEqual(self.target.read_bytes(), original)
        config = copy.deepcopy(self.template)
        config["identities"] = {auth.IDENTITY: dict(auth.KEYCHAIN_IDENTITY, command=["custom-auth"])}
        original = self.seed(config)
        with self.assertRaisesRegex(ValueError, "identity is custom"):
            self.install("macos-keychain")
        self.assertEqual(self.target.read_bytes(), original)

    def test_default_update_preserves_custom_identity(self):
        config = copy.deepcopy(self.template)
        config["providers"][auth.PROVIDERS[0]]["identity"] = "company-sso"
        original = self.seed(config)
        self.assertIsNone(self.install())
        self.assertEqual(self.target.read_bytes(), original)

    def test_keychain_install_rejected_outside_macos_but_render_is_portable(self):
        for platform in ("linux", "win32"):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform):
                with self.assertRaisesRegex(ValueError, "only on macOS"):
                    configure.install_plan(self.home, ["opencode"], opencode_key_backend="macos-keychain")
                config = json.loads(configure.render(self.home, opencode_key_backend="macos-keychain")["opencode/opencode.json"])
                self.assertIn(auth.IDENTITY, config["identities"])
                self.assertFalse(self.home.exists())

    def test_backend_requires_selected_opencode_and_recovery_rejects_flags(self):
        for action in ("install", "render", "backups", "restore"):
            with self.subTest(action=action), contextlib.redirect_stderr(io.StringIO()):
                args = [action, "--home", str(self.home), "--opencode-key-backend", "env"]
                if action in ("install", "render"):
                    args += ["--clients", "claude"]
                with self.assertRaises(SystemExit):
                    configure.main(args)
        with self.assertRaisesRegex(ValueError, "requires OpenCode"):
            configure.install_plan(self.home, ["claude"], opencode_key_backend="env")

    def test_cli_keychain_preview_and_render_without_keychain_access(self):
        with patch.object(sys, "platform", "darwin"), contextlib.redirect_stdout(io.StringIO()) as output:
            configure.main(["install", "--home", str(self.home), "--clients", "opencode", "--opencode-key-backend", "macos-keychain"])
        self.assertIn("macos-keychain", output.getvalue())
        self.assertFalse(self.home.exists())
        destination = Path(self.temp.name) / "rendered"
        with contextlib.redirect_stdout(io.StringIO()):
            configure.main(["render", "--home", str(self.home), "--clients", "opencode", "--opencode-key-backend", "macos-keychain", "--output", str(destination)])
        self.assertIn(auth.IDENTITY, json.loads((destination / "opencode/opencode.json").read_text())["identities"])

    def test_arbitrary_json_deletions_still_require_explicit_replacement(self):
        document = JsonDocument('{"identity":"old", "keep":true}')
        with self.assertRaisesRegex(ValueError, "explicitly managed replacement"):
            document.update({"keep": True})


if __name__ == "__main__":
    unittest.main()

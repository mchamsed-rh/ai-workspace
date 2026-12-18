"""Optional MCP selection, safe merging, and instruction recovery; no live servers."""
import contextlib
import io
import json
import os
import re
import shlex
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch
from platform_helpers import assert_mode, symlink_or_skip

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check
import config_backup
import config_mcp
import configure
from config_merge import JsonDocument

GITLAB = "https://gitlab.example.com/api/v4/mcp"


class MCPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name).resolve() / "home with spaces"
        self.capture = contextlib.redirect_stdout(io.StringIO())
        self.capture.__enter__()

    def tearDown(self):
        self.capture.__exit__(None, None, None)
        self.temp.cleanup()

    def write(self, relative, value):
        path = self.home / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
        return path

    def plan(self, names=("all",), **kwargs):
        if set(names) & {"gitlab", "all"}:
            kwargs.setdefault("gitlab_url", GITLAB)
        return configure.install_plan(self.home, ["opencode"], mcp=names, **kwargs)

    def codex_plan(self, names=("all",), **kwargs):
        if set(names) & {"gitlab", "all"}:
            kwargs.setdefault("gitlab_url", GITLAB)
        return configure.install_plan(self.home, ["codex"], mcp=names, **kwargs)

    def install(self, names=("all",), **kwargs):
        return configure.apply_plan(self.plan(names, **kwargs))

    def config(self):
        path = self.home / ".config/opencode/opencode.json"
        if not path.exists():
            path = path.with_suffix(".jsonc")
        return JsonDocument(path.read_text(), comments=path.suffix == ".jsonc").root.value

    def agents(self):
        return self.home / ".config/opencode/AGENTS.md"

    def codex_config(self):
        return tomllib.loads((self.home / ".codex/config.toml").read_text())

    def test_selection_is_explicit_ordered_and_deduplicated(self):
        self.assertEqual(config_mcp.selection(["serena", "atlassian", "serena"]), ["atlassian", "serena"])
        self.assertEqual(config_mcp.selection(["all", "serena"]), list(config_mcp.SERVERS))
        with self.assertRaises(ValueError):
            config_mcp.selection(["unknown"])
        configure.apply_plan(configure.install_plan(self.home, ["all"]))
        self.assertNotIn("mcp", self.config())
        self.assertFalse(self.agents().exists())

    def test_render_all_has_portable_fragments_and_managed_instructions(self):
        files = configure.render(self.home, mcp=["all"], gitlab_url=GITLAB)
        data = json.loads(files["opencode/opencode.json"])
        check.check_opencode_policy(data)
        servers = data["mcp"]["servers"]
        self.assertEqual(set(servers), set(config_mcp.SERVERS))
        self.assertEqual(servers["gitlab"]["url"], GITLAB)
        self.assertEqual(servers["atlassian"]["url"], "https://mcp.atlassian.com/v2/mcp")
        serena = servers["serena"]
        self.assertEqual(serena["command"][0], str(self.home / ".local/bin" / config_mcp.SERENA_EXECUTABLE))
        self.assertIn("repl", serena["command"])
        self.assertIn("--project-from-cwd", serena["command"])
        self.assertFalse(serena["codemode"])
        self.assertIn(config_mcp.START.encode(), files["opencode/AGENTS.md"])
        for raw in files.values():
            self.assertNotIn(b"@SERENA_COMMAND@", raw)
            self.assertNotIn(b"@GITLAB_MCP_URL@", raw)
        self.assertFalse(self.home.exists())

    def test_codex_render_all_has_portable_toml_fragments(self):
        files = configure.render(self.home, mcp=["all"], gitlab_url=GITLAB)
        data = tomllib.loads(files["codex/config.toml"].decode())
        servers = data["mcp_servers"]
        self.assertEqual(set(servers), set(config_mcp.SERVERS))
        self.assertEqual(servers["atlassian"]["url"], "https://mcp.atlassian.com/v2/mcp")
        self.assertEqual(servers["gitlab"]["url"], GITLAB)
        self.assertEqual(servers["google-workspace"]["url"], "https://gworkspace.corp.redhat.com/mcp")
        serena = servers["serena"]
        self.assertEqual(serena["command"], str(self.home / ".local/bin" / config_mcp.SERENA_EXECUTABLE))
        self.assertEqual(serena["args"], [
            "start-mcp-server", "--context", "ide", "--agent-interface", "repl",
            "--project-from-cwd", "--open-web-dashboard", "false",
        ])
        for raw in files.values():
            self.assertNotIn(b"@SERENA_COMMAND@", raw)
            self.assertNotIn(b"@GITLAB_MCP_URL@", raw)
        self.assertFalse(self.home.exists())

    def test_each_server_can_be_selected_alone(self):
        for server in config_mcp.SERVERS:
            with self.subTest(server=server):
                files = configure.render(self.home, mcp=[server], gitlab_url=GITLAB if server == "gitlab" else None)
                self.assertEqual(set(json.loads(files["opencode/opencode.json"])["mcp"]["servers"]), {server})
                self.assertEqual(set(tomllib.loads(files["codex/config.toml"].decode())["mcp_servers"]), {server})
                self.assertEqual("opencode/AGENTS.md" in files, server == "serena")

    def test_workspace_fragment_uses_hosted_oauth_with_dcr_and_no_tool_filters(self):
        data = json.loads(configure.render(self.home, mcp=["google-workspace"])["opencode/opencode.json"])
        self.assertEqual(data["mcp"]["servers"], {"google-workspace": {
            "type": "remote", "url": "https://gworkspace.corp.redhat.com/mcp",
            "oauth": {"callback_port": 19877, "redirect_uri": "http://127.0.0.1:19877/callback"},
        }})
        self.assertNotIn("policies", data["mcp"]["servers"]["google-workspace"])
        check.check_opencode_policy(data)
        plan = self.plan(["google-workspace"])
        self.assertTrue(any("authentication is a separate step" in text for text in plan.notices))
        self.assertEqual(len(plan), 1)
        self.assertFalse(self.home.exists())

    def test_workspace_matching_entry_retains_nested_oauth_settings_and_disabled_state(self):
        data = json.loads(configure.render(self.home, mcp=["google-workspace"])["opencode/opencode.json"])
        server = data["mcp"]["servers"]["google-workspace"]
        server["oauth"].update(client_id="organization-client", scope="approved-scope")
        server.update(disabled=True, timeout={"execution": 120000})
        path = self.write(".config/opencode/opencode.json", json.dumps(data))
        before = path.read_bytes()
        self.assertIsNone(self.install(["google-workspace"]))
        self.assertEqual(path.read_bytes(), before)

    def test_workspace_fills_missing_callback_without_replacing_other_oauth_settings(self):
        self.write(".config/opencode/opencode.json", json.dumps({"mcp": {"servers": {
            "google-workspace": {"type": "remote", "url": "https://gworkspace.corp.redhat.com/mcp",
                                 "oauth": {"client_id": "organization-client"}},
        }}}))
        self.install(["google-workspace"])
        self.assertEqual(self.config()["mcp"]["servers"]["google-workspace"]["oauth"], {
            "client_id": "organization-client", "callback_port": 19877,
            "redirect_uri": "http://127.0.0.1:19877/callback",
        })
        self.assertIsNone(self.install(["google-workspace"]))

    def test_workspace_conflicting_oauth_requires_review_before_backups(self):
        for oauth in (False, None, [], {"callback_port": 19878}, {"callback_port": True},
                      {"callback_port": 19877.0}, {"callback_port": "19877"},
                      {"redirect_uri": "http://127.0.0.1:19878/callback"}):
            with self.subTest(oauth=oauth):
                path = self.write(".config/opencode/opencode.json", json.dumps({"mcp": {"servers": {
                    "google-workspace": {"type": "remote", "url": "https://gworkspace.corp.redhat.com/mcp",
                                         "oauth": oauth},
                }}}))
                before = path.read_bytes()
                with self.assertRaisesRegex(ValueError, "google-workspace MCP settings conflict"):
                    self.plan(["google-workspace"])
                self.assertEqual(path.read_bytes(), before)
                self.assertFalse((self.home / config_backup.STATE).exists())

    def test_workspace_custom_endpoint_requires_review(self):
        path = self.write(".config/opencode/opencode.json", json.dumps({"mcp": {"servers": {
            "google-workspace": {"type": "remote", "url": "https://other.example.com/mcp"},
        }}}))
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.plan(["google-workspace"])
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse((self.home / config_backup.STATE).exists())

    def test_unselected_workspace_custom_settings_are_preserved(self):
        custom = {"type": "remote", "url": "https://other.example.com/mcp", "oauth": False}
        self.write(".config/opencode/opencode.json", json.dumps({"mcp": {"servers": {"google-workspace": custom}}}))
        self.install(["atlassian"])
        self.assertEqual(self.config()["mcp"]["servers"]["google-workspace"], custom)

    def test_workspace_only_install_restores_original_config_bytes(self):
        path = self.write(".config/opencode/opencode.jsonc", '// Personal settings\n{"custom": true,}\n')
        before = path.read_bytes()
        snapshot = self.install(["google-workspace"])
        self.assertEqual(set(self.config()["mcp"]["servers"]), {"google-workspace"})
        manifest = json.loads((snapshot / "manifest.json").read_text())
        self.assertEqual(len(manifest["files"]), 1)
        home, entries = config_backup.restore_plan(snapshot, configure.validate_contents)
        configure.apply_plan(configure.Plan(home, entries), operation="restore", restores=snapshot)
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(self.agents().exists())
        self.assertFalse((self.home / ".local/share/opencode").exists())

    def test_cli_can_select_workspace_without_other_servers(self):
        configure.main(["install", "--home", str(self.home), "--clients", "opencode",
                        "--mcp", "google-workspace", "--apply"])
        self.assertEqual(set(self.config()["mcp"]["servers"]), {"google-workspace"})
        self.assertFalse(self.agents().exists())

    def test_gitlab_requires_explicit_safe_endpoint_without_echoing_credentials(self):
        bad = [None, "", "http://gitlab.example.com/api/v4/mcp", "https://gitlab.example.com/",
               "https://user:private-value@gitlab.example.com/api/v4/mcp",
               GITLAB + "?token=private-value", GITLAB + "#private-value", GITLAB + "\n",
               "https://gitlab.example.com:bad/api/v4/mcp", "https://[broken/api/v4/mcp",
               "https:///api/v4/mcp", "https://gitlab.example.com:0/api/v4/mcp"]
        for url in bad:
            with self.subTest(url=url), self.assertRaises(ValueError) as caught:
                configure.render(self.home, mcp=["gitlab"], gitlab_url=url)
            self.assertNotIn("private-value", str(caught.exception))
        self.assertEqual(config_mcp.gitlab_endpoint("https://gitlab.example.com/root/api/v4/mcp/"),
                         "https://gitlab.example.com/root/api/v4/mcp/")

    def test_custom_serena_executable_is_a_single_json_argument(self):
        command = self.home / ('Serena local' if os.name == "nt" else 'Serena "local"') / "serena"
        data = json.loads(configure.render(self.home, mcp=["serena"], serena_command=command)["opencode/opencode.json"])
        self.assertEqual(data["mcp"]["servers"]["serena"]["command"][0], str(command))
        for bad in ("relative/serena", "/tmp/serena\ncommand"):
            with self.assertRaises(ValueError):
                configure.render(self.home, mcp=["serena"], serena_command=bad)

    def test_options_must_match_selected_clients_and_servers(self):
        with self.assertRaises(ValueError):
            configure.install_plan(self.home, ["claude"], mcp=["atlassian"])
        self.assertTrue(self.codex_plan(["atlassian"]))
        for opts in ({"gitlab_url": GITLAB}, {"serena_command": "/tmp/serena"}):
            with self.assertRaises(ValueError):
                configure.render(self.home, **opts)
        self.assertFalse(self.home.exists())

    def test_codex_install_preserves_unrelated_servers_comments_and_extra_settings(self):
        original = '''# Personal configuration
model = "custom"
sandbox_mode = "workspace-write"
[mcp_servers.other]
command = "mcp-other"
args = ["--readonly"]
# Keep this server comment.
[mcp_servers.atlassian]
url = "https://mcp.atlassian.com/v2/mcp"
enabled = false
tool_timeout_sec = 99.0
'''
        path = self.write(".codex/config.toml", original)
        snapshot = configure.apply_plan(self.codex_plan(["atlassian"]))
        data = self.codex_config()
        self.assertEqual(data["model"], "gpt-6.1-sol")
        self.assertEqual(data["sandbox_mode"], "workspace-write")
        self.assertEqual(data["mcp_servers"]["other"], {"command": "mcp-other", "args": ["--readonly"]})
        self.assertEqual(data["mcp_servers"]["atlassian"]["url"], "https://mcp.atlassian.com/v2/mcp")
        self.assertIs(data["mcp_servers"]["atlassian"]["enabled"], False)
        self.assertEqual(data["mcp_servers"]["atlassian"]["tool_timeout_sec"], 99.0)
        self.assertIn("# Keep this server comment.", path.read_text())
        entry = next(e for e in json.loads((snapshot / "manifest.json").read_text())["files"]
                     if e["target"] == ".codex/config.toml")
        self.assertEqual((snapshot / entry["backup"]).read_bytes(), original.encode())
        self.assertFalse((self.home / ".config/opencode/opencode.json").exists())

    def test_codex_selected_server_conflicts_fail_before_backups(self):
        cases = [
            ("atlassian", '[mcp_servers.atlassian]\nurl = "https://different.invalid/mcp"\n'),
            ("gitlab", '[mcp_servers.gitlab]\nurl = "https://other.example.com/api/v4/mcp"\n'),
            ("serena", '[mcp_servers.serena]\ncommand = "custom"\n'),
            ("serena", '[mcp_servers.serena]\nargs = ["custom"]\n'),
        ]
        for name, config in cases:
            with self.subTest(name=name, config=config):
                path = self.write(".codex/config.toml", config)
                before = path.read_bytes()
                with self.assertRaisesRegex(ValueError, "conflict"):
                    self.codex_plan([name])
                self.assertEqual(path.read_bytes(), before)
                self.assertFalse((self.home / config_backup.STATE).exists())

    def test_codex_invalid_mcp_structure_requires_review(self):
        for value in ("mcp_servers = []\n", "mcp_servers = {atlassian = false}\n"):
            with self.subTest(value=value):
                path = self.write(".codex/config.toml", value)
                with self.assertRaises(ValueError):
                    self.codex_plan(["atlassian"])
                self.assertEqual(path.read_text(), value)
                self.assertFalse((self.home / config_backup.STATE).exists())

    def test_cli_can_install_codex_mcp_without_opencode(self):
        configure.main(["install", "--home", str(self.home), "--clients", "codex",
                        "--mcp", "atlassian", "--apply"])
        self.assertEqual(set(self.codex_config()["mcp_servers"]), {"atlassian"})
        self.assertFalse((self.home / ".config/opencode").exists())

    def test_preview_has_no_target_writes_or_server_launches(self):
        with patch("subprocess.Popen", side_effect=AssertionError("Must not launch a server")), \
                patch("socket.create_connection", side_effect=AssertionError("Must not use network")):
            plan = self.plan()
            self.assertEqual(len(plan), 2)
            self.assertFalse(self.home.exists())
            configure.apply_plan(plan)
        self.assertTrue(self.agents().exists())
        self.assertFalse((self.home / ".serena").exists())
        self.assertFalse((self.home / ".local/share/opencode").exists())

    def test_preserves_unrelated_servers_policies_comments_and_settings(self):
        original = '''// Personal configuration
{
  "mcp": {"timeout": 12345, "servers": {"other": {"type":"remote", "url":"https://example.invalid/mcp"}}},
  "policies": [{"action":"tool.use", "resource":"shell", "effect":"deny"}],
  "custom": "retain", // retained comment
}
'''
        path = self.write(".config/opencode/opencode.jsonc", original)
        agents = self.write(".config/opencode/AGENTS.md", "# Local rules\n\nNever push without permission.\n")
        snapshot = self.install()
        data = self.config()
        self.assertEqual(data["mcp"]["servers"]["other"]["url"], "https://example.invalid/mcp")
        self.assertEqual(data["mcp"]["timeout"], 12345)
        self.assertEqual(data["policies"][0]["action"], "tool.use")
        self.assertEqual(data["custom"], "retain")
        self.assertIn("// retained comment", path.read_text())
        self.assertTrue(agents.read_text().startswith("# Local rules\n\nNever push without permission.\n"))
        self.assertFalse(path.with_suffix(".json").exists())
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.home / ".codex").exists())
        self.assertIsNotNone(snapshot)
        check.check_opencode_policy(data)
        self.assertIsNone(self.install())

    def test_matching_servers_retain_disabled_oauth_and_extra_fields(self):
        data = json.loads(configure.render(self.home, mcp=["atlassian"])["opencode/opencode.json"])
        data["mcp"]["servers"]["atlassian"].update(disabled=True, timeout=9876, oauth={"client_id": "user-client"})
        before = json.dumps(data)
        path = self.write(".config/opencode/opencode.json", before)
        self.install(["atlassian"])
        self.assertEqual(path.read_text(), before)
        self.assertTrue(self.config()["mcp"]["servers"]["atlassian"]["disabled"])

    def test_selected_server_conflicts_fail_before_any_change(self):
        cases = [("atlassian", {"type": "remote", "url": "https://different.invalid/mcp"}),
                 ("gitlab", {"type": "local", "command": ["custom"]}),
                 ("serena", {"command": ["custom"]}), ("serena", {"codemode": True}),
                 ("serena", False)]
        for name, server in cases:
            with self.subTest(name=name, server=server):
                path = self.write(".config/opencode/opencode.json", json.dumps({"mcp": {"servers": {name: server}}}))
                before = path.read_bytes()
                with self.assertRaisesRegex(ValueError, "conflict"):
                    self.plan([name])
                self.assertEqual(path.read_bytes(), before)
                self.assertFalse(self.agents().exists())
                self.assertFalse((self.home / config_backup.STATE).exists())

    def test_unselected_server_and_instructions_are_not_managed(self):
        self.write(".config/opencode/opencode.json", json.dumps({"mcp": {"servers": {"serena": {"command": ["custom"]}}}}))
        path = self.write(".config/opencode/AGENTS.md", "## Serena\nCustom instructions.\n")
        self.install(["atlassian"])
        self.assertEqual(path.read_text(), "## Serena\nCustom instructions.\n")
        self.assertEqual(self.config()["mcp"]["servers"]["serena"], {"command": ["custom"]})

    def test_invalid_or_legacy_mcp_structures_require_review(self):
        for mcp in (None, [], {"servers": []}, {"old": {"command": ["custom"]}}):
            with self.subTest(mcp=mcp):
                self.write(".config/opencode/opencode.json", json.dumps({"mcp": mcp}))
                with self.assertRaises(ValueError):
                    self.plan(["atlassian"])
                self.assertFalse((self.home / config_backup.STATE).exists())

    def test_instructions_adopt_existing_exact_section_without_duplication(self):
        old = "# OpenCode instructions\n\n" + config_mcp.serena_instructions() + "\n"
        path = self.write(".config/opencode/AGENTS.md", old)
        self.install(["serena"])
        self.assertEqual(path.read_text().count("## Serena"), 1)
        self.assertEqual(path.read_text().count(config_mcp.START), 1)
        self.assertIsNone(self.install(["serena"]))

    def test_instructions_replace_only_the_marked_block(self):
        old = "# Personal\nKeep before.\n\n" + config_mcp.START + "\n## Serena\nOld instructions.\n" + config_mcp.END + "\n\nKeep after.\n"
        path = self.write(".config/opencode/AGENTS.md", old)
        self.install(["serena"])
        self.assertTrue(path.read_text().startswith("# Personal\nKeep before.\n\n"))
        self.assertTrue(path.read_text().endswith("\n\nKeep after.\n"))
        self.assertNotIn("Old instructions.", path.read_text())
        self.assertIsNone(self.install(["serena"]))

    def test_instructions_custom_or_malformed_sections_fail_before_writes(self):
        bad = ["## Serena\nCustom behavior.\n", config_mcp.START,
               config_mcp.END + "\n" + config_mcp.START,
               config_mcp.START + "\n" + config_mcp.START + "\n" + config_mcp.END,
               "inline " + config_mcp.START + "\n" + config_mcp.END,
               config_mcp.START + "\n" + config_mcp.END + " trailing text"]
        for text in bad:
            with self.subTest(text=text):
                path = self.write(".config/opencode/AGENTS.md", text)
                with self.assertRaises(ValueError):
                    self.plan(["serena"])
                self.assertEqual(path.read_text(), text)
                self.assertFalse((self.home / ".config/opencode/opencode.json").exists())
                self.assertFalse((self.home / config_backup.STATE).exists())

    def test_agents_symlink_is_not_followed(self):
        target = self.write("outside.md", "Never replace.\n")
        path = self.home / ".config/opencode/AGENTS.md"
        path.parent.mkdir(parents=True)
        symlink_or_skip(self, path, target)
        with self.assertRaises(ValueError):
            self.plan(["serena"])
        self.assertEqual(target.read_text(), "Never replace.\n")

    def test_snapshot_and_restore_include_both_files(self):
        config = self.write(".config/opencode/opencode.json", '{}\n')
        agents = self.write(".config/opencode/AGENTS.md", '# Personal rules\n')
        original = {p: p.read_bytes() for p in (config, agents)}
        snapshot = self.install()
        manifest = json.loads((snapshot / "manifest.json").read_text())
        self.assertEqual(len(manifest["files"]), 2)
        for entry in manifest["files"]:
            path = self.home / entry["target"]
            self.assertEqual((snapshot / entry["backup"]).read_bytes(), original[path])
            assert_mode(self, path, 0o600)
        home, entries = config_backup.restore_plan(snapshot, configure.validate_contents)
        configure.apply_plan(configure.Plan(home, entries), operation="restore", restores=snapshot)
        self.assertEqual({p: p.read_bytes() for p in original}, original)

    def test_restore_removes_new_agents_and_refuses_later_edits(self):
        snapshot = self.install(["serena"])
        self.agents().write_text(self.agents().read_text() + "\nNew local rule.\n")
        with self.assertRaisesRegex(ValueError, "changed after"):
            config_backup.restore_plan(snapshot, configure.validate_contents)
        # Restore the exact installed bytes before retrying recovery.
        self.agents().write_bytes(config_mcp.merge_instructions("").encode())
        home, entries = config_backup.restore_plan(snapshot, configure.validate_contents)
        configure.apply_plan(configure.Plan(home, entries), operation="restore", restores=snapshot)
        self.assertFalse(self.agents().exists())
        self.assertFalse((self.home / ".config/opencode/opencode.json").exists())

    def test_write_failure_rolls_back_config_and_instructions(self):
        config = self.write(".config/opencode/opencode.json", '{}\n')
        agents = self.write(".config/opencode/AGENTS.md", '# Personal rules\n')
        original = {p: p.read_bytes() for p in (config, agents)}
        writer = configure.atomic_write
        def fail(path, raw, mode=0o600):
            if path == agents and raw != original[agents]:
                raise OSError("Simulated instruction write failure")
            return writer(path, raw, mode)
        with patch.object(configure, "atomic_write", side_effect=fail), self.assertRaises(OSError):
            self.install()
        self.assertEqual({p: p.read_bytes() for p in original}, original)

    def test_known_github_or_gitlab_token_in_instructions_is_not_backed_up(self):
        for variable in ("GH_TOKEN", "GITHUB_TOKEN", "GITLAB_TOKEN", "GITLAB_API_TOKEN"):
            self.write(".config/opencode/AGENTS.md", "# Rules\nprivate-test-value\n")
            with patch.dict(os.environ, {variable: "private-test-value"}), self.assertRaises(ValueError):
                self.plan(["serena"])
            self.assertFalse((self.home / config_backup.STATE).exists())

    def test_generated_fragment_with_inline_secret_is_rejected(self):
        fragment = {"mcp": {"servers": {"atlassian": {"type": "remote", "url": "https://example.invalid/mcp",
                                                     "headers": {"Authorization": "Bearer private-test-value"}}}}}
        with patch.object(config_mcp, "fragments", return_value=fragment), self.assertRaises(ValueError) as caught:
            self.plan(["atlassian"])
        self.assertNotIn("private-test-value", str(caught.exception))
        self.assertFalse(self.home.exists())

    def test_cli_alias_and_explicit_selection(self):
        configure.main(["install", "--home", str(self.home), "--clients", "opencode", "--with-atlassian-mcp", "--apply"])
        self.assertEqual(set(self.config()["mcp"]["servers"]), {"atlassian"})
        self.assertFalse(self.agents().exists())

    def test_cli_rejects_recovery_options_and_missing_client_selection(self):
        bad = [["install", "--mcp", "serena"],
               ["install", "--clients", "claude", "--mcp", "serena"],
               ["render", "--clients", "claude", "--mcp", "serena"],
               ["backups", "--mcp", "serena"], ["restore", "--gitlab-url", GITLAB]]
        for args in bad:
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                configure.main([*args, "--home", str(self.home)])
        self.assertFalse(self.home.exists())

    def test_documented_install_commands_run_in_isolated_homes(self):
        # Exercise platform dispatch on every host, including Linux CI.
        for host_platform in ("linux", "darwin", "win32"):
            with self.subTest(host_platform=host_platform):
                self.run_documented_commands(host_platform)

    def run_documented_commands(self, host_platform):
        paths = [ROOT / "docs/mcp.md", ROOT / "docs/install-linux.md", ROOT / "docs/install-macos.md",
                 *(ROOT / "configs/mcp" / name / "README.md" for name in config_mcp.SERVERS)]
        commands = 0
        for index, path in enumerate(paths):
            home = (Path(self.temp.name) / host_platform / str(index)).resolve()
            # Validate OS-specific instructions on their documented target platform.
            target_platform = {"install-macos.md": "darwin", "install-linux.md": "linux"}.get(path.name, host_platform)
            for block in re.findall(r"```bash\n(.*?)\n```", path.read_text(), flags=re.S):
                for line in block.replace("\\\n", "").splitlines():
                    if not line.startswith("python3 scripts/configure.py ") or '${CLIENTS[@]}' in line:
                        continue
                    args = shlex.split(line)[2:]
                    if "--serena-command" in args:
                        # The path-override example intentionally differs from the default.
                        args[args.index("--serena-command") + 1] = str(home / ".local/bin" / config_mcp.SERENA_EXECUTABLE)
                    with self.subTest(document=path.name, command=args), patch.object(sys, "platform", target_platform):
                        configure.main([*args, "--home", str(home), "--output", str(Path(self.temp.name) / "rendered")])
                    commands += 1
        self.assertGreaterEqual(commands, 10)

    def test_nonobject_opencode_config_is_a_preflight_error(self):
        self.write(".config/opencode/opencode.json", "[]")
        with self.assertRaisesRegex(ValueError, "Cannot parse"):
            self.plan(["serena"])
        self.assertFalse(self.agents().exists())
        self.assertFalse((self.home / config_backup.STATE).exists())

    def test_cli_render_all_does_not_install_or_authenticate(self):
        output = Path(self.temp.name) / "rendered"
        configure.main(["render", "--home", str(self.home), "--clients", "opencode", "--mcp", "all",
                        "--gitlab-url", GITLAB, "--output", str(output)])
        self.assertEqual({p.name for p in (output / "opencode").iterdir()}, {"opencode.json", "AGENTS.md"})
        self.assertFalse(self.home.exists())


if __name__ == "__main__":
    unittest.main()

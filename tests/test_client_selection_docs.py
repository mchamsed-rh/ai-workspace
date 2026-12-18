"""Installation examples default to OpenCode and keep preview/apply selection aligned."""
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHELLS = [] if os.name == "nt" else [path for name in ("bash", "zsh") if (path := shutil.which(name))]


def install_examples():
    bootstrap = (ROOT / "docs/bootstrap.md").read_text()
    sections = {
        "detailed installation": bootstrap.split("## Safe preview and installation\n", 1)[1].split("## Optional OpenCode and Codex MCP servers\n", 1)[0],
    }
    for platform in ("linux", "macos"):
        text = (ROOT / f"docs/install-{platform}.md").read_text()
        sections[f"{platform} installation"] = text.split("## Install model configuration\n", 1)[1].split("## Configure credentials and launch\n", 1)[0]
        sections[f"{platform} update"] = text.split("## Updates and recovery\n", 1)[1]
    return {
        name: "\n".join(block for block in re.findall(r"^[ \t]*```bash\n(.*?)^[ \t]*```", text, re.M | re.S)
                        if '${CLIENTS[@]}' in block)
        for name, text in sections.items()
    }


class ClientSelectionDocumentationTests(unittest.TestCase):
    def test_install_blocks_default_to_opencode_and_reuse_selection(self):
        readme = (ROOT / "README.md").read_text()
        for choice in ("opencode", "claude", "chatgpt"):
            self.assertIn("--clients " + choice, readme)
        self.assertIn("alias `codex`", readme)
        for name, block in install_examples().items():
            with self.subTest(section=name):
                self.assertEqual(block.count("CLIENTS=(opencode)"), 1)
                commands = [line.strip() for line in block.splitlines() if line.strip().startswith("python3 scripts/configure.py ")]
                self.assertTrue(commands)
                for command in commands:
                    self.assertIn('--clients "${CLIENTS[@]}"', command)
                    self.assertNotIn("--clients all", command)
                self.assertEqual(sum("--apply" in command for command in commands), 1)

    def test_readme_routes_to_platform_guides_without_install_commands(self):
        readme = (ROOT / "README.md").read_text()
        self.assertLess(readme.index("## TL;DR\n"), readme.index("## Installation\n"))
        self.assertNotIn("```", readme)
        self.assertNotIn("scripts/check.py", readme)
        self.assertNotIn("unittest discover", readme)
        for platform in ("linux", "macos", "windows"):
            self.assertIn(f"docs/install-{platform}.md", readme)
            text = (ROOT / f"docs/install-{platform}.md").read_text()
            self.assertLess(text.index("## Install model configuration\n"),
                            text.index("## Add MCP to OpenCode or Codex\n"))

    def test_linux_guide_does_not_require_macos_credentials(self):
        text = (ROOT / "docs/install-linux.md").read_text()
        setup = text.split("## Prepare the installer\n", 1)[1].split("## Install model configuration\n", 1)[0]
        self.assertIn("python3 -m venv .local/venv", setup)
        credentials = text.split("## Configure credentials and launch\n", 1)[1].split("## Add MCP to OpenCode or Codex\n", 1)[0]
        self.assertIn("ENMAAS_API_KEY", credentials)
        self.assertIn("opencode --standalone", credentials)
        self.assertIn("secret-tool lookup", credentials)
        self.assertNotIn("enmaas_keychain.py", credentials)
        self.assertNotIn("enmaas-opencode", credentials)

    def test_windows_documented_arguments_install_selected_clients_and_mcp(self):
        text = (ROOT / "docs/install-windows.md").read_text(encoding="utf-8")
        commands = []
        for block in re.findall(r"```powershell\n(.*?)\n```", text, re.S):
            for line in block.splitlines():
                if " scripts/configure.py install " in line:
                    commands.append(shlex.split(line.split(" scripts/configure.py ", 1)[1]))
        self.assertGreaterEqual(len(commands), 6)
        self.assertIn("$Clients = @('opencode')", text)
        self.assertIn("# $Clients = @('opencode', 'codex')", text)
        for clients in (("opencode",), ("opencode", "codex")):
            with self.subTest(clients=clients), tempfile.TemporaryDirectory() as temporary:
                home = Path(temporary) / "home with spaces"
                selected = set(clients)
                runnable = []
                for arguments in commands:
                    if "@Clients" in arguments:
                        expanded = [value for argument in arguments
                                    for value in (clients if argument == "@Clients" else (argument,))]
                    else:
                        client_index = arguments.index("--clients") + 1
                        command_clients = {arguments[client_index]}
                        if not command_clients <= selected:
                            continue
                        expanded = arguments
                    runnable.append(expanded)
                self.assertTrue(runnable)
                for expanded in runnable:
                    result = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts/configure.py"),
                                             *expanded, "--home", str(home)], cwd=ROOT,
                                            capture_output=True, text=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((home / ".codex/config.toml").exists(), "codex" in clients)
                config = (home / ".config/opencode/opencode.json").read_text(encoding="utf-8")
                self.assertIn('"atlassian"', config)
                self.assertIn('"google-workspace"', config)
                self.assertFalse((home / ".claude").exists())
                self.assertFalse((home / "Library/LaunchAgents").exists())

    @unittest.skipUnless(SHELLS, "bash or zsh is required to check the keyring example")
    def test_linux_keyring_launch_is_isolated_and_fails_closed(self):
        text = (ROOT / "docs/install-linux.md").read_text()
        blocks = [block for block in re.findall(r"```bash\n(.*?)\n```", text, re.S)
                  if "secret-tool lookup" in block]
        self.assertEqual(len(blocks), 1)
        for shell in SHELLS:
            for mode, client_exit, expected in (("ok", 0, 0), ("ok", 23, 23), ("empty", 0, 1), ("fail", 0, 1)):
                with self.subTest(shell=shell, mode=mode, client_exit=client_exit), tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    binary = root / "bin"
                    binary.mkdir()
                    stubs = {
                        "secret-tool": '''case "$SECRET_MODE" in
  fail) exit 1 ;;
  empty) exit 0 ;;
esac
[ "$*" = 'lookup service ENMAAS_API_KEY account enmaas' ] || exit 99
printf '%s' 'offline-keyring-fixture'
''',
                        "opencode": '''[ "$ENMAAS_API_KEY" = 'offline-keyring-fixture' ] || exit 98
[ "$*" = '--standalone' ] || exit 97
printf '%s' called > "$CLIENT_LOG"
exit "$CLIENT_EXIT"
''',
                    }
                    for name, body in stubs.items():
                        path = binary / name
                        path.write_text("#!/bin/sh\n" + body)
                        path.chmod(0o700)
                    script = "set -x\n" + blocks[0] + '''
launch_result=$?
[ "$ENMAAS_API_KEY" = parent-sentinel ] || exit 96
exit "$launch_result"
'''
                    env = {"PATH": str(binary) + os.pathsep + os.defpath, "HOME": temporary,
                           "ZDOTDIR": temporary, "ENMAAS_API_KEY": "parent-sentinel",
                           "SECRET_MODE": mode, "CLIENT_EXIT": str(client_exit),
                           "CLIENT_LOG": str(root / "client-log")}
                    result = subprocess.run([shell, "-f"], input=script, env=env,
                                            capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertNotIn("offline-keyring-fixture", result.stdout + result.stderr)
                    self.assertEqual((root / "client-log").exists(), mode == "ok")

    @unittest.skipUnless(SHELLS, "bash or zsh is required to validate shell examples")
    def test_install_blocks_are_valid_in_available_shells(self):
        for shell in SHELLS:
            for name, block in install_examples().items():
                with self.subTest(shell=shell, section=name):
                    result = subprocess.run([shell, "-n"], input=block, capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(SHELLS, "bash or zsh is required to execute shell examples")
    def test_documented_selections_install_only_chosen_clients(self):
        wrapper = '''set -e
python3() {
    "$TEST_PYTHON" "$@" --home "$TEST_HOME" --output "$TEST_OUTPUT"
}
'''
        for shell in SHELLS:
            for platform in ("linux", "macos"):
                block = install_examples()[f"{platform} installation"]
                choices_list = ("chatgpt", "codex", "opencode", "chatgpt opencode") if platform == "linux" else (
                    "claude", "chatgpt", "codex", "opencode", "claude opencode", "all")
                for choices in choices_list:
                    with self.subTest(shell=shell, platform=platform, choices=choices), tempfile.TemporaryDirectory() as temporary:
                        home = Path(temporary) / "home with spaces"
                        env = dict(os.environ, TEST_PYTHON=sys.executable, TEST_HOME=str(home),
                                   TEST_OUTPUT=str(Path(temporary) / "rendered"), HOME=str(home))
                        script = wrapper + block.replace("CLIENTS=(opencode)", f"CLIENTS=({choices})", 1)
                        result = subprocess.run([shell, "-f"], input=script, cwd=ROOT, env=env,
                                                capture_output=True, text=True, timeout=30)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        selected = set(choices.split())
                        self.assertEqual((home / ".claude/settings.json").exists(), bool(selected & {"claude", "all"}))
                        self.assertEqual((home / ".codex/config.toml").exists(), bool(selected & {"chatgpt", "codex", "all"}))
                        self.assertEqual((home / ".config/opencode/opencode.json").exists(), bool(selected & {"opencode", "all"}))
                        self.assertFalse((home / "Library/LaunchAgents").exists())
                        self.assertFalse((home / ".local/share/opencode").exists())

"""Offline zsh tests: macOS security and launchctl are always stubbed before sourcing."""
import os
import plistlib
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZSH = None if os.name == "nt" else shutil.which("zsh")


@unittest.skipUnless(ZSH, "zsh is required for native shell tests")
class ZshTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.env = {
            "PATH": str(self.bin) + os.pathsep + os.defpath,
            "HOME": str(self.root), "ZDOTDIR": str(self.root), "LC_ALL": "C",
            "KEYCHAIN_LOG": str(self.root / "keychain-calls"),
            "ARGUMENT_LOG": str(self.root / "arguments"),
        }
        self.stub_client("opencode", '''[ "$ENMAAS_API_KEY" = "offline-fixture" ] || exit 98
printf '%s\\n' "$@" > "$ARGUMENT_LOG"
printf '%s\\n' 'opencode-ok'
exit "${CLIENT_EXIT:-0}"
''')
        self.stub_client("claude", '''printf '%s\\n' "$@" > "$ARGUMENT_LOG"
printf '%s\\n' 'claude-ok'
''')

    def tearDown(self):
        self.temp.cleanup()

    def stub_client(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o700)

    def run_zsh(self, script, **environment):
        # Absolute-path functions shadow macOS executables: no real credential access.
        prelude = r'''
function /usr/bin/security() {
  print -r -- called >> "$KEYCHAIN_LOG"
  [[ "$*" == 'find-generic-password -a enmaas -s ENMAAS_API_KEY -w' ]] || return 99
  case ${SECURITY_MODE:-ok} in
    fail) print -u2 -- offline-fixture; return 1 ;;
    empty) return 0 ;;
    *) print -r -- offline-fixture ;;
  esac
}
function /bin/launchctl() {
  [[ "$1" == setenv && "$2" == ENMAAS_API_KEY && "$3" == offline-fixture ]] || return 99
  [[ ${SESSION_FAIL:-no} != yes ]]
}
source "$1"
'''
        return subprocess.run(
            [ZSH, "-f", "-c", prelude + script, "zsh-test", str(ROOT / "zsh/enmaas.zsh")],
            env={**self.env, **environment}, capture_output=True, text=True, timeout=10,
        )

    def test_shell_syntax(self):
        result = subprocess.run([ZSH, "-n", str(ROOT / "zsh/enmaas.zsh")],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_source_only_defines_functions(self):
        result = self.run_zsh('(( $+functions[enmaas-opencode] )) && (( $+functions[enmaas-claude] ))')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "keychain-calls").exists())
        self.assertEqual(result.stdout, "")

    def test_wrapper_preserves_arguments_and_parent_environment(self):
        result = self.run_zsh(r'''
enmaas-opencode 'argument with spaces' '' '*'
[[ $ENMAAS_API_KEY == parent-sentinel ]]
''', ENMAAS_API_KEY="parent-sentinel")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "opencode-ok\n")
        self.assertEqual((self.root / "arguments").read_text().splitlines(),
                         ["--standalone", "argument with spaces", "", "*"])
        self.assertEqual((self.root / "keychain-calls").read_text(), "called\n")

    def test_parent_key_remains_unset(self):
        result = self.run_zsh('enmaas-opencode; [[ ${+ENMAAS_API_KEY} == 0 ]]')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_client_exit_status_is_preserved(self):
        result = self.run_zsh('enmaas-opencode', CLIENT_EXIT="23")
        self.assertEqual(result.returncode, 23)

    def test_failed_keychain_read_does_not_launch_or_leak(self):
        result = self.run_zsh('enmaas-opencode', SECURITY_MODE="fail")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.root / "arguments").exists())
        self.assertNotIn("offline-fixture", result.stdout + result.stderr)
        self.assertIn("key is unavailable", result.stderr)

    def test_empty_key_is_rejected(self):
        result = self.run_zsh('enmaas-opencode', SECURITY_MODE="empty")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.root / "arguments").exists())

    def test_missing_client_does_not_read_keychain(self):
        (self.bin / "opencode").unlink()
        self.env["PATH"] = str(self.bin)
        result = self.run_zsh('enmaas-opencode')
        self.assertEqual(result.returncode, 127)
        self.assertFalse((self.root / "keychain-calls").exists())

    def test_claude_uses_its_own_callback(self):
        result = self.run_zsh("enmaas-claude 'argument with spaces'")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "claude-ok\n")
        self.assertFalse((self.root / "keychain-calls").exists())
        self.assertEqual((self.root / "arguments").read_text(), "argument with spaces\n")

    def test_trace_and_allexport_do_not_leak_key(self):
        result = self.run_zsh('setopt xtrace allexport; enmaas-opencode')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("offline-fixture", result.stdout + result.stderr)

    def test_session_loader_uses_native_launchctl_without_exporting_to_parent(self):
        result = self.run_zsh('enmaas-session-load; [[ ${+ENMAAS_API_KEY} == 0 ]]')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("newly started GUI applications", result.stdout)
        self.assertNotIn("offline-fixture", result.stdout + result.stderr)

    def test_session_loader_reports_failure_without_key(self):
        result = self.run_zsh('enmaas-session-load', SESSION_FAIL="yes")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("offline-fixture", result.stdout + result.stderr)
        self.assertIn("Could not update", result.stderr)

    def test_session_loader_rejects_missing_key(self):
        result = self.run_zsh('enmaas-session-load', SECURITY_MODE="fail")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("offline-fixture", result.stdout + result.stderr)

    def test_empty_fragment_directory_is_harmless(self):
        result = self.run_zsh(r'''
for fragment in "${ZDOTDIR:-$HOME}"/.zshrc.d/*.zsh(N); do
  source "$fragment"
done
unset fragment
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "keychain-calls").exists())

    def test_documented_heredocs_preserve_existing_configuration_and_literals(self):
        examples = []
        for relative in ("README.md", "docs/terminal-usage.md", "docs/security.md"):
            text = (ROOT / relative).read_text()
            examples.extend((relative, block) for block in re.findall(
                r"```zsh\n(cat [^\n]*<<'EOF'\n.*?\nEOF)\n```", text, flags=re.S))
        self.assertGreaterEqual(len(examples), 5)
        for index, (relative, block) in enumerate(examples):
            with self.subTest(document=relative, example=index):
                home = self.root / f"example-{index}"
                home.mkdir()
                rc = home / ".zshrc"
                rc.write_text("# Existing user settings\n")
                result = subprocess.run(
                    [ZSH, "-f", "-c", block],
                    env={**self.env, "HOME": str(home), "ZDOTDIR": str(home)},
                    capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(rc.read_text().startswith("# Existing user settings\n"))
                written = "".join(p.read_text() for p in home.iterdir() if p.is_file())
                if "$(launchctl getenv ENMAAS_API_KEY)" in block:
                    self.assertIn('export ENMAAS_API_KEY="$(launchctl getenv ENMAAS_API_KEY)"', written)
                if "source \"$fragment\"" in block:
                    self.assertIn('source "$fragment"', written)

    def test_native_login_helper_syntax(self):
        result = subprocess.run([ZSH, "-n", str(ROOT / "zsh/set-codex-enmaas-env")],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_native_login_helper_requires_installed_functions(self):
        result = subprocess.run([ZSH, "-f", str(ROOT / "zsh/set-codex-enmaas-env")],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("functions are missing", result.stderr)
        self.assertFalse((self.root / "keychain-calls").exists())

    def test_native_login_helper_delegates_without_sourcing_interactive_config(self):
        directory = self.root / ".zshrc.d"
        directory.mkdir()
        (directory / "enmaas.zsh").write_text(
            'enmaas-session-load() { print -- session-loader-called; return 17; }\n')
        (self.root / ".zshrc").write_text('print -u2 -- unexpected-interactive-startup\n')
        result = subprocess.run([ZSH, "-f", str(ROOT / "zsh/set-codex-enmaas-env")],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 17)
        self.assertEqual(result.stdout, "session-loader-called\n")
        self.assertNotIn("unexpected-interactive-startup", result.stderr)
        self.assertFalse((self.root / "keychain-calls").exists())

    def test_documented_native_agent_setup_matches_versioned_helper(self):
        text = (ROOT / "docs/terminal-usage.md").read_text()
        blocks = re.findall(r"```zsh\n(.*?)\n```", text, flags=re.S)
        check_blocks = [b for b in blocks if "Ready to create the EnMaaS login files." in b]
        helper_blocks = [b for b in blocks if "cat > ~/.local/bin/set-codex-enmaas-env" in b]
        agent_blocks = [b for b in blocks if "cat > ~/Library/LaunchAgents/com.enmaas.codex-env.plist" in b]
        self.assertEqual((len(check_blocks), len(helper_blocks), len(agent_blocks)), (1, 1, 1))
        home = self.root / "home with spaces"
        home.mkdir()
        env = {**self.env, "HOME": str(home), "ZDOTDIR": str(home)}

        def run_block(block):
            # Only create files: plist validation is performed below, never by launchctl.
            script = "function plutil() { return 0; };\n" + block
            return subprocess.run([ZSH, "-f", "-c", script], env=env,
                                  capture_output=True, text=True, timeout=10)

        missing = run_block(check_blocks[0])
        self.assertEqual(missing.returncode, 1)
        self.assertIn("install ~/.zshrc.d/enmaas.zsh first", missing.stderr)
        (home / ".zshrc.d").mkdir()
        (home / ".zshrc.d/enmaas.zsh").write_bytes((ROOT / "zsh/enmaas.zsh").read_bytes())
        ready = run_block(check_blocks[0])
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertIn("Ready to create", ready.stdout)

        for block in (helper_blocks[0], agent_blocks[0]):
            result = run_block(block)
            self.assertEqual(result.returncode, 0, result.stderr)

        helper = home / ".local/bin/set-codex-enmaas-env"
        agent = home / "Library/LaunchAgents/com.enmaas.codex-env.plist"
        self.assertEqual(helper.read_bytes(), (ROOT / "zsh/set-codex-enmaas-env").read_bytes())
        parsed = plistlib.loads(agent.read_bytes())
        self.assertEqual(parsed["Label"], "com.enmaas.codex-env")
        self.assertEqual(parsed["ProgramArguments"], [str(helper)])
        self.assertIs(parsed["RunAtLoad"], True)
        self.assertNotIn("KeepAlive", parsed)
        self.assertEqual(helper.stat().st_mode & 0o777, 0o700)
        self.assertEqual(agent.stat().st_mode & 0o777, 0o600)
        before = (helper.read_bytes(), agent.read_bytes())
        repeated_check = run_block(check_blocks[0])
        self.assertEqual(repeated_check.returncode, 1)
        self.assertIn("already exist", repeated_check.stderr)
        for block in (helper_blocks[0], agent_blocks[0]):
            repeated = run_block(block)
            self.assertEqual(repeated.returncode, 1)
        self.assertEqual((helper.read_bytes(), agent.read_bytes()), before)
        self.assertFalse((self.root / "keychain-calls").exists())

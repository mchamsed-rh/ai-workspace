"""Offline checks for documented model coverage and manual configuration examples."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
ZSH = None if os.name == "nt" else shutil.which("zsh")


class DocumentationLinksTests(unittest.TestCase):
    def test_local_links_resolve_to_files_and_headings(self):
        documents = [ROOT / "README.md", *(ROOT / "docs").glob("*.md"),
                     *(ROOT / "configs/mcp").glob("*/README.md")]
        texts = {path: re.sub(r"^[ \t]*```[^\n]*\n.*?^[ \t]*```[^\n]*$", "", path.read_text(),
                              flags=re.M | re.S) for path in documents}
        headings = {}
        for path, text in texts.items():
            anchors = set()
            for title in re.findall(r"^#{1,6}\s+(.+?)\s*#*\s*$", text, flags=re.M):
                base = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                anchor = base
                suffix = 0
                while anchor in anchors:
                    suffix += 1
                    anchor = f"{base}-{suffix}"
                anchors.add(anchor)
            headings[path.resolve()] = anchors
        for path, text in texts.items():
            for href in re.findall(r"\[[^\]\n]+\]\(([^)\s]+)\)", text):
                url = urlsplit(href)
                if url.scheme or url.netloc:
                    continue
                with self.subTest(document=str(path.relative_to(ROOT)), link=href):
                    target = (path.parent / unquote(url.path)).resolve() if url.path else path.resolve()
                    self.assertTrue(target.exists(), f"Missing target: {href}")
                    if url.fragment and target.suffix == ".md":
                        self.assertIn(unquote(url.fragment), headings[target], f"Missing heading: {href}")


class MatrixTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "docs/model-client-matrix.md").read_text()
        rows = re.findall(r"^\| `([^`]+)` \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$",
                          self.text, flags=re.M)
        self.rows = {model: tuple(cell.strip() for cell in cells)
                     for model, *cells in rows}
        self.assertEqual(len(rows), len(self.rows), "Duplicate matrix rows")
        self.opencode = json.loads((ROOT / "configs/opencode/opencode.json").read_text())
        self.codex = {m["slug"] for m in json.loads((ROOT / "configs/codex/models.json").read_text())["models"]}
        self.evidence = json.loads((ROOT / "data/verification-2026-11-27.json").read_text())

    def test_matrix_covers_every_configured_model(self):
        models = {model for provider in self.opencode["providers"].values() for model in provider["models"]}
        self.assertEqual(set(self.rows), models)
        self.assertEqual(len(self.rows), 39)
        self.assertIn("November 27, 2026", self.text)

    def test_codex_status_matches_catalog_and_responses_evidence(self):
        probes = {r["model"]: r for r in self.evidence["responses"]}
        for model, (status, _, _) in self.rows.items():
            with self.subTest(model=model):
                if model in self.codex:
                    self.assertEqual(status, "API-tested")
                    self.assertTrue(probes[model]["text_ok"])
                    self.assertTrue(probes[model]["function_call_ok"])
                elif probes.get(model, {}).get("http_status") == 404:
                    self.assertEqual(status, "404")
                else:
                    self.assertEqual(status, "Not configured")

    def test_opencode_status_distinguishes_text_and_agent_checks(self):
        probes = {r["model"]: r for r in self.evidence["opencode"]}
        agents = {r["model"] for r in self.evidence["agent_smoke"] if r["completed"]}
        for provider_id, provider in self.opencode["providers"].items():
            for model in provider["models"]:
                with self.subTest(model=model):
                    self.assertTrue(probes[model]["text_ok"])
                    self.assertEqual(probes[model]["provider"], provider_id)
                    expected = "Agent-tested" if f"{provider_id}/{model}" in agents else "Text-tested"
                    self.assertEqual(self.rows[model][2], expected)

    def test_claude_status_does_not_claim_untested_native_inference(self):
        picker = json.loads((ROOT / "configs/claude/settings.hosted-models.example.json").read_text())
        optional = {m["model"] for m in picker["modelPicker"]["options"]}
        claude = set(self.opencode["providers"]["enmaas-anthropic"]["models"])
        for model, (_, status, _) in self.rows.items():
            with self.subTest(model=model):
                expected = "Discovered / untested" if model in claude else (
                    "Optional / untested" if model in optional else "Not configured")
                self.assertEqual(status, expected)
        self.assertIn("not a per-model end-to-end desktop test", self.text)


@unittest.skipUnless(ZSH, "zsh is required to check manual installation examples")
class ManualConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name) / "home with spaces"
        self.home.mkdir()
        self.env = {"HOME": str(self.home), "ZDOTDIR": str(self.home),
                    "PATH": os.defpath, "LC_ALL": "C"}
        text = (ROOT / "docs/manual-configuration.md").read_text()
        self.blocks = [block for block in re.findall(r"```zsh\n(.*?)\n```", text, flags=re.S)
                       if "cp configs/" in block or "cat > ~/.codex/config.toml" in block]
        self.assertEqual(len(self.blocks), 4)

    def tearDown(self):
        self.temp.cleanup()

    def run_block(self, block):
        return subprocess.run([ZSH, "-f", "-c", block], cwd=ROOT, env=self.env,
                              capture_output=True, text=True, timeout=10)

    def test_manual_creation_matches_source_configuration_and_preserves_existing_files(self):
        for block in self.blocks:
            result = self.run_block(block)
            self.assertEqual(result.returncode, 0, result.stderr)
        targets = {
            ".codex/models.json": "configs/codex/models.json",
            ".claude/settings.json": "configs/claude/settings.json",
            ".config/opencode/opencode.json": "configs/opencode/opencode.json",
        }
        for relative, source in targets.items():
            self.assertEqual((self.home / relative).read_bytes(), (ROOT / source).read_bytes())
        toml_path = self.home / ".codex/config.toml"
        expected = (ROOT / "configs/codex/config.toml.template").read_text().replace(
            "@MODEL_CATALOG_JSON@", json.dumps(str(self.home / ".codex/models.json")))
        self.assertEqual(tomllib.loads(toml_path.read_text()), tomllib.loads(expected))
        paths = [self.home / relative for relative in targets] + [toml_path]
        before = {p: p.read_bytes() for p in paths}
        for p in paths:
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        for block in self.blocks:
            self.assertNotEqual(self.run_block(block).returncode, 0)
        self.assertEqual({p: p.read_bytes() for p in paths}, before)
        self.assertFalse((self.home / ".zshrc").exists())
        self.assertFalse((self.home / "Library/LaunchAgents").exists())

    def test_manual_opencode_creation_refuses_existing_jsonc(self):
        config = self.home / ".config/opencode/opencode.jsonc"
        config.parent.mkdir(parents=True)
        config.write_text("{}\n")
        block = next(b for b in self.blocks if "cp configs/opencode/" in b)
        self.assertNotEqual(self.run_block(block).returncode, 0)
        self.assertFalse(config.with_suffix(".json").exists())
        self.assertEqual(config.read_text(), "{}\n")

    def test_manual_creation_refuses_dangling_symlink(self):
        config = self.home / ".claude/settings.json"
        config.parent.mkdir()
        destination = self.home / "must-not-be-created"
        config.symlink_to(destination)
        block = next(b for b in self.blocks if "cp configs/claude/" in b)
        self.assertNotEqual(self.run_block(block).returncode, 0)
        self.assertTrue(config.is_symlink())
        self.assertFalse(destination.exists())

#!/usr/bin/env python3
"""Offline checks for syntax, catalog consistency, and common forms of leaked secrets."""
import json
import os
import plistlib
import re
import sys
from runtime_requirements import require_python

require_python()

import tomllib
from pathlib import Path
from configure import ROOT, render, secret_fields
import config_opencode_auth


ENMAAS_PROVIDERS = ("enmaas-openai", "enmaas-chat", "enmaas-anthropic")


def check_opencode_policy(config):
    expected = [{"action": "provider.use", "resource": "*", "effect": "deny"}]
    expected.extend({"action": "provider.use", "resource": provider, "effect": "allow"} for provider in ENMAAS_PROVIDERS)
    rules = [rule for rule in config.get("policies", []) if rule.get("action") == "provider.use"]
    assert rules == expected, "OpenCode must deny all providers and allow exactly the EnMaaS provider IDs."
    assert set(config["providers"]) == set(ENMAAS_PROVIDERS)
    assert not any(key in config for key in ("enabled_providers", "disabled_providers"))
    for provider in config["providers"].values():
        assert provider["settings"]["baseURL"] == "https://api.enmaas.devshift.net/v1"
    assert config["model"].split("/", 1)[0] in ENMAAS_PROVIDERS


def main():
    check_home = Path("/tmp/ai-workbench-check-home").resolve()
    for path in ROOT.rglob("*.json"):
        if any(part in (".git", ".local", "__pycache__") for part in path.relative_to(ROOT).parts):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if path.is_relative_to(ROOT / "configs") and secret_fields(data):
            raise ValueError(f"Embedded sensitive values: {path.relative_to(ROOT)}")
    codex = json.loads((ROOT / "configs/codex/models.json").read_text(encoding="utf-8"))["models"]
    assert len({m["slug"] for m in codex}) == len(codex)
    for model in codex:
        assert 0 < model["context_window"] <= model["max_context_window"]
        assert set(model["input_modalities"]) <= {"text", "image", "audio"}
        if model["slug"].startswith("rits/"):
            assert model["max_context_window"] <= 1048576
            assert model.get("apply_patch_tool_type") is None
            assert model.get("supports_search_tool") is False
        assert model["visibility"] == "list", "Unsupported models must be removed, not hidden."
    claude = json.loads((ROOT / "configs/claude/settings.json").read_text(encoding="utf-8"))
    assert claude["apiKeyHelper"] == "/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w"
    assert "ANTHROPIC_API_KEY" not in claude.get("env", {})
    opencode = json.loads((ROOT / "configs/opencode/opencode.json").read_text(encoding="utf-8"))
    check_opencode_policy(opencode)
    assert "mcp" not in opencode, "MCP must remain opt-in."
    assert "identities" not in opencode, "The shared template must stay platform-neutral."
    base_codex = tomllib.loads(render(check_home)["codex/config.toml"].decode())
    assert "mcp_servers" not in base_codex, "Codex MCP must remain opt-in."
    for provider in opencode["providers"].values():
        assert provider["env"] == ["ENMAAS_API_KEY"] and "identity" not in provider
    keychain = json.loads(render(Path("/tmp/ai-workbench-check-home"),
                                 opencode_key_backend="macos-keychain")["opencode/opencode.json"])
    check_opencode_policy(keychain)
    assert keychain["identities"][config_opencode_auth.IDENTITY] == config_opencode_auth.KEYCHAIN_IDENTITY
    assert all(p["identity"] == config_opencode_auth.IDENTITY for p in keychain["providers"].values())
    optional = render(check_home, mcp=["all"],
                      gitlab_url="https://gitlab.example.com/api/v4/mcp")
    configured = json.loads(optional["opencode/opencode.json"])
    check_opencode_policy(configured)
    assert set(configured["mcp"]["servers"]) == {"atlassian", "gitlab", "google-workspace", "serena"}
    workspace = configured["mcp"]["servers"]["google-workspace"]
    assert workspace == {
        "type": "remote", "url": "https://gworkspace.corp.redhat.com/mcp",
        "oauth": {"callback_port": 19877, "redirect_uri": "http://127.0.0.1:19877/callback"},
    }, "Workspace uses native OAuth and DCR, without credentials or tool filters."
    assert "serena_repl" in optional["opencode/AGENTS.md"].decode()
    assert b"@SERENA_COMMAND@" not in optional["opencode/opencode.json"]
    assert b"@GITLAB_MCP_URL@" not in optional["opencode/opencode.json"]
    codex_optional = tomllib.loads(optional["codex/config.toml"].decode())
    codex_servers = codex_optional["mcp_servers"]
    assert set(codex_servers) == {"atlassian", "gitlab", "google-workspace", "serena"}
    assert codex_servers["atlassian"] == {"url": "https://mcp.atlassian.com/v2/mcp"}
    assert codex_servers["gitlab"] == {"url": "https://gitlab.example.com/api/v4/mcp"}
    assert codex_servers["google-workspace"] == {"url": "https://gworkspace.corp.redhat.com/mcp"}
    assert codex_servers["serena"]["command"] == str(check_home / ".local/bin" / "serena")
    assert codex_servers["serena"]["args"] == [
        "start-mcp-server", "--context", "ide", "--agent-interface", "repl",
        "--project-from-cwd", "--open-web-dashboard", "false",
    ]
    assert b"@SERENA_COMMAND@" not in optional["codex/config.toml"]
    assert b"@GITLAB_MCP_URL@" not in optional["codex/config.toml"]
    available = [model for provider in opencode["providers"].values() for model in provider["models"]]
    assert len(available) == len(set(available)) == 39
    assert len(codex) == 22
    verification = json.loads((ROOT / "data/verification-2026-11-27.json").read_text(encoding="utf-8"))
    assert len(verification["opencode"]) == 39 and all(m["text_ok"] for m in verification["opencode"])
    assert set(available) == {m["model"] for m in verification["opencode"]}
    responses_supported = {m["model"] for m in verification["responses"] if m["text_ok"] and m["function_call_ok"]}
    assert {m["slug"] for m in codex} == responses_supported
    policy_verification = json.loads((ROOT / "data/opencode-policy-verification-2026-11-27.json").read_text(encoding="utf-8"))
    assert policy_verification["visible_models"] == len(available)
    assert policy_verification["default_providers_visible"] is False
    assert policy_verification["project_reenable_blocked"] is True
    assert policy_verification["explicit_unapproved_request_blocked"] is True
    for relative, raw in render(Path("/tmp/ai-workbench-check-home")).items():
        if relative.endswith(".toml"):
            tomllib.loads(raw.decode())
        elif relative.endswith(".plist"):
            plistlib.loads(raw)
    key = os.environ.get("ENMAAS_API_KEY", "").encode()
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in (".git", ".local", "__pycache__") for part in path.relative_to(ROOT).parts):
            continue
        raw = path.read_bytes()
        if key and key in raw:
            raise ValueError(f"File contains the current EnMaaS key: {path.relative_to(ROOT)}")
        if re.search(rb"/Users/(?!Shared/)[A-Za-z0-9_.-]+/", raw):
            raise ValueError(f"Non-portable personal path: {path.relative_to(ROOT)}")
        if re.search(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", raw):
            raise ValueError(f"Possible private key: {path.relative_to(ROOT)}")
    print("Offline checks: OK (no network requests or Keychain access).")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AssertionError) as error:
        print(f"Check failed: {error}", file=sys.stderr)
        raise SystemExit(1)

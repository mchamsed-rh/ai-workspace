"""Optional OpenCode and Codex MCP fragments with non-destructive Serena instructions."""
import json
import re
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SERVERS = ("atlassian", "gitlab", "google-workspace", "serena")
START = "<!-- ai-workbench:serena:start -->"
END = "<!-- ai-workbench:serena:end -->"
SERENA_EXECUTABLE = "serena.exe" if sys.platform == "win32" else "serena"


def selection(names):
    names = set(names)
    unknown = names - set(SERVERS) - {"all"}
    if unknown:
        raise ValueError("Unknown MCP server selection.")
    return list(SERVERS) if "all" in names else [name for name in SERVERS if name in names]


def gitlab_endpoint(value):
    if not isinstance(value, str) or not value or re.search(r"\s", value):
        raise ValueError("GitLab MCP requires an explicit HTTPS --gitlab-url ending in /api/v4/mcp.")
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError:
        raise ValueError("Invalid GitLab MCP address or port.") from None
    if (url.scheme != "https" or not url.hostname or url.username is not None
            or url.password is not None or "?" in value or "#" in value
            or not url.path.rstrip("/").endswith("/api/v4/mcp") or port == 0):
        raise ValueError("GitLab MCP requires HTTPS without credentials, query parameters, or fragments, ending in /api/v4/mcp.")
    return value


def resolve_selection(home, names, gitlab_url=None, serena_command=None):
    names = selection(names)
    if gitlab_url is not None and "gitlab" not in names:
        raise ValueError("--gitlab-url requires --mcp gitlab (or all).")
    if serena_command is not None and "serena" not in names:
        raise ValueError("--serena-command requires --mcp serena (or all).")
    endpoint = gitlab_endpoint(gitlab_url) if "gitlab" in names else None
    command = None
    if "serena" in names:
        command = Path(serena_command).expanduser() if serena_command is not None else home / ".local/bin" / SERENA_EXECUTABLE
        if not command.is_absolute() or re.search(r"[\r\n\x00]", str(command)):
            raise ValueError("--serena-command must be an absolute executable path, not a shell command.")
    return names, endpoint, command


def fragments(home, names, gitlab_url=None, serena_command=None):
    names, gitlab_url, serena_command = resolve_selection(home, names, gitlab_url, serena_command)
    servers = {}
    for name in names:
        fragment = json.loads((ROOT / "configs/mcp" / name / "opencode.json").read_text(encoding="utf-8"))
        server = fragment["mcp"]["servers"][name]
        if name == "gitlab":
            server["url"] = gitlab_endpoint(gitlab_url)
        elif name == "serena":
            server["command"][0] = str(serena_command)
        servers[name] = server
    return {"mcp": {"servers": servers}} if servers else {}


def codex_fragments_text(home, names, gitlab_url=None, serena_command=None):
    names, gitlab_url, serena_command = resolve_selection(home, names, gitlab_url, serena_command)
    fragments = []
    for name in names:
        fragment = (ROOT / "configs/mcp" / name / "codex.toml").read_text(encoding="utf-8").strip()
        if name == "gitlab":
            fragment = fragment.replace("@GITLAB_MCP_URL@", json.dumps(gitlab_url))
        elif name == "serena":
            fragment = fragment.replace("@SERENA_COMMAND@", json.dumps(str(serena_command)))
        fragments.append(fragment)
    return "\n\n".join(fragments) + "\n" if fragments else ""


def codex_fragments(home, names, gitlab_url=None, serena_command=None):
    text = codex_fragments_text(home, names, gitlab_url, serena_command)
    if not text:
        return {}
    fragment = tomllib.loads(text)
    if set(fragment) != {"mcp_servers"} or not isinstance(fragment["mcp_servers"], dict):
        raise ValueError("The Codex MCP fragments have an invalid structure.")
    for name, server in fragment["mcp_servers"].items():
        if name not in SERVERS or not isinstance(server, dict):
            raise ValueError(f"The {name} Codex MCP fragment has an invalid server entry.")
    return fragment


def _managed_conflict(current, desired):
    """Compare managed leaves, allowing missing values and unrelated nested settings."""
    if isinstance(desired, dict):
        return not isinstance(current, dict) or any(
            key in current and _managed_conflict(current[key], value)
            for key, value in desired.items()
        )
    return type(current) is not type(desired) or current != desired


def check_conflicts(existing, desired):
    """Refuse changed managed values; retain extra fields and unselected servers."""
    if not isinstance(existing, dict):
        raise ValueError("Existing OpenCode configuration must be a JSON object.")
    mcp = existing.get("mcp", {})
    if not isinstance(mcp, dict):
        raise ValueError("Existing OpenCode MCP settings require manual review.")
    if any(isinstance(value, dict) and set(value) & {"type", "url", "command"}
           for key, value in mcp.items() if key != "servers"):
        raise ValueError("Existing MCP settings require manual migration to OpenCode V2 mcp.servers.")
    servers = mcp.get("servers", {})
    if not isinstance(servers, dict):
        raise ValueError("Existing OpenCode mcp.servers settings require manual review.")
    for name, server in desired.get("mcp", {}).get("servers", {}).items():
        if name not in servers:
            continue
        current = servers[name]
        if _managed_conflict(current, server):
            raise ValueError(f"Existing {name} MCP settings conflict; review them manually. Nothing is overwritten.")


def check_codex_conflicts(existing, desired):
    """Refuse changed managed values; retain extra fields and unselected servers."""
    if not isinstance(existing, dict):
        raise ValueError("Existing Codex configuration must be a TOML object.")
    servers = existing.get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError("Existing Codex mcp_servers settings require manual review.")
    for name, server in desired.get("mcp_servers", {}).items():
        if name not in servers:
            continue
        current = servers[name]
        if _managed_conflict(current, server):
            raise ValueError(f"Existing {name} MCP settings conflict; review them manually. Nothing is overwritten.")


def serena_instructions():
    return (ROOT / "configs/mcp/serena/AGENTS.md").read_text(encoding="utf-8").strip()


def merge_instructions(text):
    """Update one marked block, or adopt the exact previously installed section."""
    instructions = serena_instructions()
    block = START + "\n" + instructions + "\n" + END
    starts, ends = text.count(START), text.count(END)
    if starts or ends:
        if starts != 1 or ends != 1:
            raise ValueError("Duplicate or incomplete Serena instruction markers; review AGENTS.md manually.")
        first, last = text.index(START), text.index(END)
        if first >= last or any(line.strip() in (START, END) and line not in (START, END)
                                for line in text.splitlines()):
            raise ValueError("Invalid Serena instruction markers; review AGENTS.md manually.")
        if (first and text[first - 1] != "\n") or text[last + len(END):].split("\n", 1)[0] not in ("", "\r"):
            raise ValueError("Serena instruction markers must occupy their own lines.")
        return text[:first] + block + text[last + len(END):]
    if text.count(instructions) == 1:
        return text.replace(instructions, block, 1)
    if re.search(r"^[ \t]{0,3}#{1,6}\s+Serena\b", text, re.M | re.I):
        raise ValueError("A custom Serena instruction section exists; review AGENTS.md manually.")
    if not text:
        return "# OpenCode instructions\n\n" + block + "\n"
    separator = "\n" if text.endswith("\n") else "\n\n"
    return text + separator + block + "\n"

"""Round-trip updates for managed TOML keys and JSON/JSONC object properties."""
import copy
import json
from collections.abc import Mapping
from dataclasses import dataclass, field


CODEX_KEYS = {"model", "model_provider", "model_reasoning_effort", "model_catalog_json",
              "model_providers", "mcp_servers"}


def merge_codex(text, desired):
    try:
        import tomlkit
    except ImportError:
        raise ValueError("TOML merging requires tomlkit. Install requirements.txt in a virtual environment first.") from None
    if set(desired) - CODEX_KEYS or set(desired.get("model_providers", {})) != {"enmaas"}:
        raise ValueError("The Codex template contains settings outside the managed EnMaaS scope.")
    try:
        document = tomlkit.parse(text)
    except Exception:
        raise ValueError("Cannot parse the existing Codex TOML; no files have been changed.") from None

    providers = document.get("model_providers", {})
    enmaas = providers.get("enmaas") if isinstance(providers, Mapping) else None
    if isinstance(enmaas, Mapping) and "requires_openai_auth" in enmaas:
        # Current Codex treats this field as provider authentication and rejects
        # its combination with env_key. It was a managed legacy EnMaaS value.
        del enmaas["requires_openai_auth"]
    if isinstance(enmaas, Mapping) and any(key in enmaas for key in ("auth", "gateway_oauth")):
        raise ValueError(
            "Existing Codex EnMaaS provider authentication conflicts with managed env_key; "
            "choose one authentication mode. Nothing is overwritten."
        )

    def update(target, source):
        for key, value in source.items():
            if isinstance(value, dict):
                if key not in target:
                    target[key] = tomlkit.table()
                if not isinstance(target[key], Mapping):
                    raise ValueError("An existing Codex table has an incompatible type; review it manually.")
                update(target[key], value)
            elif key not in target or target[key] != value:
                target[key] = value

    update(document, desired)
    return tomlkit.dumps(document)


@dataclass
class Node:
    start: int
    end: int
    value: object
    properties: dict = field(default_factory=dict)
    trailing_comma: bool = False


class JsonDocument:
    """Parse JSONC spans so unmodified fields and comments remain byte-for-byte intact."""

    def __init__(self, text, comments=False):
        self.text = text
        self.comments = comments
        self.pos = 0
        self.decoder = json.JSONDecoder(parse_constant=self.invalid_constant)
        self.root = self.read_value()
        self.skip()
        if self.pos != len(text) or not isinstance(self.root.value, dict):
            raise ValueError("Configuration must be a single JSON object.")

    @staticmethod
    def invalid_constant(_):
        raise ValueError("Non-finite JSON values are not supported.")

    def skip(self):
        while self.pos < len(self.text):
            if self.text[self.pos] in " \t\r\n":
                self.pos += 1
            elif self.comments and self.text.startswith("//", self.pos):
                end = self.text.find("\n", self.pos)
                self.pos = len(self.text) if end < 0 else end
            elif self.comments and self.text.startswith("/*", self.pos):
                end = self.text.find("*/", self.pos + 2)
                if end < 0:
                    raise ValueError("Unterminated JSONC comment.")
                self.pos = end + 2
            else:
                break

    def read_value(self):
        self.skip()
        start = self.pos
        if self.pos >= len(self.text):
            raise ValueError("Missing JSON value.")
        token = self.text[self.pos]
        if token not in "{[":
            try:
                value, self.pos = self.decoder.raw_decode(self.text, self.pos)
            except (ValueError, json.JSONDecodeError):
                raise ValueError("Invalid JSON value.") from None
            return Node(start, self.pos, value)
        is_object = token == "{"
        closing = "}" if is_object else "]"
        value = {} if is_object else []
        children = {}
        trailing = False
        self.pos += 1
        self.skip()
        if self.pos < len(self.text) and self.text[self.pos] == closing:
            self.pos += 1
            return Node(start, self.pos, value)
        while True:
            key = None
            if is_object:
                self.skip()
                if self.pos >= len(self.text) or self.text[self.pos] != '"':
                    raise ValueError("JSON object keys must be quoted strings.")
                try:
                    key, self.pos = self.decoder.raw_decode(self.text, self.pos)
                except ValueError:
                    raise ValueError("Invalid JSON object key.") from None
                if key in value:
                    raise ValueError("Duplicate JSON object keys require manual review.")
                self.skip()
                if self.pos >= len(self.text) or self.text[self.pos] != ":":
                    raise ValueError("Missing JSON property separator.")
                self.pos += 1
            child = self.read_value()
            if is_object:
                value[key] = child.value
                children[key] = child
            else:
                value.append(child.value)
            self.skip()
            if self.pos < len(self.text) and self.text[self.pos] == closing:
                self.pos += 1
                break
            if self.pos >= len(self.text) or self.text[self.pos] != ",":
                raise ValueError("Missing JSON item separator.")
            self.pos += 1
            self.skip()
            if self.pos < len(self.text) and self.text[self.pos] == closing:
                if not self.comments:
                    raise ValueError("Trailing commas require a JSONC file.")
                trailing = True
                self.pos += 1
                break
        return Node(start, self.pos, value, children, trailing)

    def update(self, desired, *, replace_paths=()):
        edits = []
        replace_paths = set(replace_paths)

        def same(left, right):
            return json.dumps(left, sort_keys=True, ensure_ascii=False) == json.dumps(right, sort_keys=True, ensure_ascii=False)

        def visit(node, new, path=()):
            if same(node.value, new):
                return
            if not isinstance(node.value, dict) or not isinstance(new, dict):
                edits.append((node.start, node.end, json.dumps(new, indent=2, ensure_ascii=False)))
                return
            if set(node.value) - set(new) and path in replace_paths:
                edits.append((node.start, node.end, json.dumps(new, indent=2, ensure_ascii=False)))
                return
            if set(node.value) - set(new):
                raise ValueError("Removing JSON properties requires an explicitly managed replacement.")
            for key, child in node.properties.items():
                visit(child, new[key], (*path, key))
            added = [(key, value) for key, value in new.items() if key not in node.properties]
            if not added:
                return
            line_start = self.text.rfind("\n", 0, node.start) + 1
            line = self.text[line_start:node.start]
            base_indent = line[:len(line) - len(line.lstrip())]
            indent = base_indent + "  "
            values = []
            for key, value in added:
                encoded = json.dumps(value, indent=2, ensure_ascii=False).replace("\n", "\n" + indent)
                values.append(indent + json.dumps(key, ensure_ascii=False) + ": " + encoded)
            if node.properties and not node.trailing_comma:
                last = next(reversed(node.properties.values()))
                edits.append((last.end, last.end, ","))
            edits.append((node.end - 1, node.end - 1, "\n" + ",\n".join(values) + "\n" + base_indent))

        visit(self.root, desired)
        result = self.text
        ordered = sorted(enumerate(edits), key=lambda entry: (entry[1][0], entry[1][1], entry[0]), reverse=True)
        for _, (start, end, replacement) in ordered:
            result = result[:start] + replacement + result[end:]
        # Validate edits before any file can enter an installation plan.
        parsed = JsonDocument(result, comments=self.comments)
        if not same(parsed.root.value, desired):
            raise ValueError("JSON round-trip validation failed.")
        return result


def merge_catalog(existing, desired):
    def indexed(data):
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise ValueError("The model catalog must contain a models array.")
        result = {}
        for entry in data["models"]:
            if not isinstance(entry, dict) or not isinstance(entry.get("slug"), str) or entry["slug"] in result:
                raise ValueError("Model catalog entries need unique string slugs.")
            result[entry["slug"]] = entry
        return result

    old, new = indexed(existing), indexed(desired)
    merged = copy.deepcopy(existing)
    merged.update({key: copy.deepcopy(value) for key, value in desired.items() if key != "models"})
    merged["models"] = [copy.deepcopy(new.get(slug, entry)) for slug, entry in old.items()]
    merged["models"].extend(copy.deepcopy(entry) for slug, entry in new.items() if slug not in old)
    return merged

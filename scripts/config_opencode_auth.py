"""Explicit OpenCode credential backends; configuration never contains the token."""
import copy

BACKENDS = ("env", "macos-keychain")
PROVIDERS = ("enmaas-openai", "enmaas-chat", "enmaas-anthropic")
IDENTITY = "enmaas-keychain"
KEYCHAIN_IDENTITY = {
    "type": "command",
    "name": "EnMaaS — macOS Keychain",
    "command": ["/usr/bin/security", "find-generic-password", "-a", "enmaas", "-s", "ENMAAS_API_KEY", "-w"],
}


def configure_backend(config, backend):
    """None preserves installed choices; explicit switches refuse custom identities."""
    if backend is None:
        return config
    if backend not in BACKENDS:
        raise ValueError("Unknown OpenCode key backend.")
    result = copy.deepcopy(config)
    providers = result.get("providers", {})
    identities = result.get("identities", {})
    if not isinstance(identities, dict):
        raise ValueError("Existing OpenCode identities require manual review.")
    if backend == "macos-keychain":
        if IDENTITY in identities and identities[IDENTITY] != KEYCHAIN_IDENTITY:
            raise ValueError("Existing enmaas-keychain identity is custom; review it manually.")
        result.setdefault("identities", {})[IDENTITY] = copy.deepcopy(KEYCHAIN_IDENTITY)
    for provider_id in PROVIDERS:
        if provider_id not in providers:
            continue
        provider = providers[provider_id]
        identity = provider.get("identity")
        if identity not in (None, IDENTITY):
            raise ValueError(f"Existing {provider_id} identity is custom; review it manually.")
        # Identity authentication takes precedence over env and saved provider keys.
        provider["env"] = ["ENMAAS_API_KEY"]
        if backend == "macos-keychain":
            provider["identity"] = IDENTITY
        else:
            provider.pop("identity", None)
    # Leave unused identity definitions intact: other integrations can reference them.
    return result


# Removing identity on an explicit switch to env is a managed object replacement.
REPLACEMENT_PATHS = {("providers", provider) for provider in PROVIDERS}

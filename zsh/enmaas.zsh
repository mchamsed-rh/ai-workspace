# Source this file from an interactive zsh session. Loading it does not read Keychain.

# Claude Code already has its own native Keychain callback in settings.json.
enmaas-claude() {
  command claude "$@"
}

# A subshell keeps the key out of the calling shell's environment.
enmaas-opencode() (
  emulate -L zsh
  unsetopt xtrace verbose allexport
  unset ENMAAS_API_KEY

  if ! command -v opencode >/dev/null 2>&1; then
    print -u2 -- 'OpenCode is not on PATH. Install it or add its CLI to PATH.'
    return 127
  fi

  if ! ENMAAS_API_KEY="$(/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w 2>/dev/null)" \
      || [[ -z "$ENMAAS_API_KEY" ]]; then
    print -u2 -- 'The EnMaaS key is unavailable. Unlock Keychain and check the ENMAAS_API_KEY / enmaas item.'
    return 1
  fi

  export ENMAAS_API_KEY
  # A private server inherits this environment; an existing server would not.
  command opencode --standalone "$@"
)

# Convenience mode: deliberately expose the key to the user's GUI session.
enmaas-session-load() (
  emulate -L zsh
  unsetopt xtrace verbose allexport
  unset ENMAAS_API_KEY

  if ! ENMAAS_API_KEY="$(/usr/bin/security find-generic-password -a enmaas -s ENMAAS_API_KEY -w 2>/dev/null)" \
      || [[ -z "$ENMAAS_API_KEY" ]]; then
    print -u2 -- 'The EnMaaS key is unavailable. Unlock Keychain and check the ENMAAS_API_KEY / enmaas item.'
    return 1
  fi

  # launchctl has no stdin interface: the value briefly appears in its argv.
  if ! /bin/launchctl setenv ENMAAS_API_KEY "$ENMAAS_API_KEY" >/dev/null 2>&1; then
    print -u2 -- 'Could not update the GUI session environment.'
    return 1
  fi
  print -- 'EnMaaS is available to newly started GUI applications. Restart affected applications and services.'
)

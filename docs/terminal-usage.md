# Terminal usage with zsh

## Topics

- [How clients get the key](#how-clients-get-the-key)
- [Load the functions once](#load-the-functions-once)
- [Convenience mode](#option-a-convenience-mode)
  - [Automatic GUI environment at login](#optional-load-the-gui-environment-at-login)
- [Isolated mode](#option-b-isolated-mode)
  - [Switching from convenience to isolated mode](#switching-from-convenience-to-isolated-mode)
- [zsh startup fragments](#does-zsh-load-a-zshrcd-directory-automatically)

## How clients get the key

- **Claude Code uses a callback.** Its configured `apiKeyHelper` calls macOS Keychain through `/usr/bin/security` when credentials are needed. Start `claude` normally; it does not need `ENMAAS_API_KEY` or a Python launcher. The client can cache callback results.
- **OpenCode has a selectable [API key backend](opencode.md#api-key-backends).** The portable `env` backend expects `ENMAAS_API_KEY` in the server environment and can use the workflows below. On macOS, `macos-keychain` reads Keychain directly through a native command identity (verified on 2.4.6): start OpenCode normally, with no wrapper or session loader.
- **The configured ChatGPT/Codex runtime expects `ENMAAS_API_KEY` in its environment.** GUI applications and terminal shells need different environment setup.

For environment-based access, choose **convenience mode** for normal client commands, or **isolated mode** to avoid a session-wide export. OpenCode with `macos-keychain` needs neither mode. Both use the same Keychain item: service `ENMAAS_API_KEY`, account `enmaas`. These zsh functions require no Python. Configuration rendering and offline checks remain separate features; login automation is optional.

## Load the functions once

From the repository root, copy the reviewed functions to a stable location:

```zsh
mkdir -p ~/.zshrc.d
cp -i zsh/enmaas.zsh ~/.zshrc.d/enmaas.zsh
```

Run this block **once** to append startup configuration without overwriting `~/.zshrc`:

```zsh
cat >> ~/.zshrc <<'EOF'

# EnMaaS terminal helpers.
source ~/.zshrc.d/enmaas.zsh
EOF
```

Load it into the current terminal without restarting:

```zsh
source ~/.zshrc.d/enmaas.zsh
```

If you use a custom `ZDOTDIR`, adapt the configuration paths accordingly.

Loading this file only defines functions. It does not retrieve a key, export a variable, or change the login session. After a repository update, review the diff and copy the file again; it is not installed or updated by `configure.py`.

## Option A: convenience mode

### 1. Make the key available to GUI applications

```zsh
enmaas-session-load
```

This reads Keychain and calls `launchctl setenv` without printing the key or writing it to a configuration file. Newly started GUI applications can inherit the variable. Restart affected applications and their background services. Run it again after login or key rotation unless an existing login integration already supplies the variable.

For automatic loading at login, choose one of the [LaunchAgent variants](#optional-load-the-gui-environment-at-login). If a login integration already supplies the key, do not add a duplicate loader.

### 2. Make the variable available to terminal sessions

`launchctl setenv` makes a variable available to newly started GUI applications, but is not a reliable way to populate interactive terminal shells. Run this block **once** to append the lookup to `~/.zshrc`, after any existing code that manages this variable:

```zsh
cat >> ~/.zshrc <<'EOF'

# EnMaaS: import the GUI-session key into interactive shells.
export ENMAAS_API_KEY="$(launchctl getenv ENMAAS_API_KEY)"
EOF
```

Then load the updated shell configuration:

```zsh
source ~/.zshrc
```

The line on disk contains only a lookup command, not the key. If the session variable is missing, this exports an empty value; run `enmaas-session-load` and reload the shell configuration. Do not enable shell tracing or record terminal diagnostics while retrieving credentials.

### 3. Start normally

```zsh
claude
opencode
```

Open the configured ChatGPT/Codex application normally from macOS. An already running application or server keeps its previous environment until restarted.

**Trade-off:** the key remains in the GUI-session environment and the shell environment, and child processes can inherit it. This avoids a plaintext `.env` or configuration-file copy and reduces accidental file-based leakage, but is not protection against a compromised account, authorized processes, memory inspection, swap, or system backups. `launchctl setenv` also briefly carries the key in its process arguments because it has no stdin interface for the value. Use isolated mode when this wider exposure is unacceptable.

### Optional: load the GUI environment at login

A user LaunchAgent can run the session loader automatically at login. `RunAtLoad` runs it when the job is loaded, including initial `bootstrap`; it does **not** subscribe to screen or Keychain unlock events.

Choose one variant under the existing label `com.enmaas.codex-env`:

- **Installer-managed agent:** activate it using the [installation guide](bootstrap.md#activating-the-gui-session-environment). It uses the Python helper.
- **Native zsh agent:** follow the steps below after [installing the functions](#load-the-functions-once). No Python is required. This is an alternative, not an additional agent. The file-creation commands refuse existing files; do not replace an installed agent without reviewing and unloading it first.

#### 1. Check the existing installation

Continue only when the check reports that setup is ready.

```zsh
if [[ ! -r ~/.zshrc.d/enmaas.zsh ]]; then
  print -u2 -- 'STOP: install ~/.zshrc.d/enmaas.zsh first.'
  false
elif [[ -e ~/.local/bin/set-codex-enmaas-env || -L ~/.local/bin/set-codex-enmaas-env ||
        -e ~/Library/LaunchAgents/com.enmaas.codex-env.plist || -L ~/Library/LaunchAgents/com.enmaas.codex-env.plist ]]; then
  print -u2 -- 'STOP: EnMaaS login files already exist. Review the existing installation.'
  false
else
  print -- 'Ready to create the EnMaaS login files.'
fi
```

#### 2. Create the helper

```zsh
mkdir -p ~/.local/bin &&
[[ ! -e ~/.local/bin/set-codex-enmaas-env && ! -L ~/.local/bin/set-codex-enmaas-env ]] &&
cat > ~/.local/bin/set-codex-enmaas-env <<'EOF' &&
#!/bin/zsh -f
emulate -L zsh
unsetopt xtrace verbose allexport

if [[ ! -r "$HOME/.zshrc.d/enmaas.zsh" ]]; then
  print -u2 -- 'EnMaaS functions are missing: install ~/.zshrc.d/enmaas.zsh first.'
  exit 1
fi
source "$HOME/.zshrc.d/enmaas.zsh" || exit 1
enmaas-session-load
EOF
chmod 700 ~/.local/bin/set-codex-enmaas-env
```

#### 3. Create the LaunchAgent plist

```zsh
mkdir -p ~/Library/LaunchAgents &&
[[ ! -e ~/Library/LaunchAgents/com.enmaas.codex-env.plist && ! -L ~/Library/LaunchAgents/com.enmaas.codex-env.plist ]] &&
cat > ~/Library/LaunchAgents/com.enmaas.codex-env.plist <<EOF &&
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.enmaas.codex-env</string>
  <key>ProgramArguments</key>
  <array><string>$HOME/.local/bin/set-codex-enmaas-env</string></array>
  <key>RunAtLoad</key><true/>
</dict>
</plist>
EOF
chmod 600 ~/Library/LaunchAgents/com.enmaas.codex-env.plist &&
plutil -lint ~/Library/LaunchAgents/com.enmaas.codex-env.plist
```

#### 4. Activate the agent

Register it once:

```zsh
launchctl bootstrap "gui/$(id -u)" ~/Library/LaunchAgents/com.enmaas.codex-env.plist
```

The plist and helper contain no key. The helper reads Keychain and populates the GUI-session environment. This does not update already running applications, services, or shells, and other login items may start before the loader.

#### 5. Retry if Keychain was unavailable

If Keychain is locked or access is denied at login, unlocking it does not rerun the agent. After unlocking or granting access, retry with:

```zsh
enmaas-session-load
```

Then reload `~/.zshrc` in terminals that import the session variable and restart affected clients and services. No retry loop or `KeepAlive` is enabled.

The native helper is also versioned as `zsh/set-codex-enmaas-env`. It and the manually created plist are not updated by `configure.py`. A recognized native agent is preserved if optional login integration is selected; no competing Python helper is installed. On subsequent updates, select only the required clients and review native helper changes separately.

## Option B: isolated mode

Do not add the global `export` line or enable a session-wide Keychain loader. With the functions loaded, use:

```zsh
enmaas-claude
enmaas-opencode
```

- `enmaas-claude` is a naming convenience that forwards arguments to `claude`. Claude Code's configured callback retrieves credentials as needed; this function does not fetch or export the key.
- `enmaas-opencode` reads Keychain at invocation time, exports the key only inside a subshell, and starts OpenCode with `--standalone`. The private server receives the key rather than reusing a server with an unrelated environment. Arguments and the client's exit status are preserved. Do not use attach/remote-server options with this local-launch workflow.

For example:

```zsh
enmaas-opencode --help
```

**Trade-off:** use the dedicated wrapper rather than a bare `opencode` command. The key is still in OpenCode's environment, its child processes, and process memory while they run; it is not added to the parent shell's environment or passed in OpenCode's command-line arguments. Closing the client is not a guarantee of physical memory erasure or termination of every descendant process. This is narrower exposure, not absolute security.

There is no `enmaas-chatGPT` function. A terminal wrapper does not reliably inject an environment into an already running macOS application. The desktop application uses the GUI-session workflow; isolated CLI launch instructions do not change desktop authentication.

### Switching from convenience to isolated mode

1. Remove the `export ENMAAS_API_KEY=...` line from `.zshrc` and disable any other shell code that exports this key.
2. If the optional login agent is active, unload it so it does not repopulate the session:

   ```zsh
   launchctl bootout "gui/$(id -u)/com.enmaas.codex-env"
   ```

   Only run this command if the agent is loaded. To keep it disabled after the next login, move its plist out of `~/Library/LaunchAgents` into a private backup directory. Moving a file alone does not unload an active agent.

3. Clear the session and current-shell copies without printing them:

   ```zsh
   launchctl unsetenv ENMAAS_API_KEY
   unset ENMAAS_API_KEY
   ```

4. Close other shells and restart affected applications and services after reviewing active sessions. Clearing a variable does not remove copies inherited by running processes. The environment-based desktop configuration no longer receives the key in isolated mode.

## Does zsh load a zshrc.d directory automatically?

No. zsh normally reads `~/.zshrc`. A `.zshrc.d` directory is a user convention, not an automatically discovered startup directory.

The explicit single-file `source` above is the simplest option. For a fresh setup with several reviewed startup fragments, use this alternative **instead of** the single-file startup entry. Do not configure both. If the single-file entry is already present, keep that working setup unless you deliberately migrate it.

Create the dedicated loader below. This writes `~/.zshrc.d-loader.zsh`; review any existing file at that path before replacing it:

```zsh
cat > ~/.zshrc.d-loader.zsh <<'EOF'
# Load reviewed zsh startup fragments in filename order.
for fragment in ~/.zshrc.d/*.zsh(N); do
  source "$fragment"
done
unset fragment
EOF
```

Then run this block **once** to append the loader to `~/.zshrc`:

```zsh
cat >> ~/.zshrc <<'EOF'

# Load reviewed zsh startup fragments.
source ~/.zshrc.d-loader.zsh
EOF
```

`(N)` makes an empty directory harmless. Files are loaded in filename order; prefixes such as `10-enmaas.zsh` help control ordering. Everything sourced here executes with your user's privileges on every interactive shell startup. Only load files you trust; do not make the directory writable by other users.

See the zsh manual's **Files** section for startup-file behavior, and the [security guide](security.md) for Keychain storage, rotation, and exposure boundaries.

# Instructions for ai-workbench

- Use English for all repository content, including documentation, code comments, CLI messages, tests, and configuration annotations. Follow the user's language preference when chatting.
- Describe shipped behavior in the present tense. Keep branch status, implementation diaries, and unfinished-work commentary out of user-facing documentation; retain precise security and compatibility limitations.
- Work on the designated feature branch. Do not push or create a merge request without explicit instructions.
- Never commit secrets, authentication stores, personal absolute paths, or client history exports.
- The canonical macOS Keychain item uses service `ENMAAS_API_KEY` and account `enmaas`.
- Do not create additional persistent copies of the key or print its value during diagnostics.
- Editing this repository must not reconfigure live clients, the shell, or LaunchAgents. Installation is an explicit, separate step.
- Keep OpenCode restricted to the three exact EnMaaS provider IDs using global `provider.use` policies. Do not replace this control with a cosmetic picker filter.
- Keep Responses, Chat Completions, and Anthropic Messages API configurations separate. Discovery availability is not proof of compatibility.
- Do not overwrite custom MCP settings or client security policies without a separate request.
- Before finishing, run `python3 scripts/check.py` and `python3 -m unittest discover -s tests -v`.
- Live API probes, Keychain access, client installation, and login-environment changes must stay out of regular unit tests and CI.
- Keep setup instructions copy-pasteable with normal `~/` paths. Use quoted heredocs for literal shell configuration, append rather than replace existing startup files, and explicitly identify replacement commands. Mention custom `ZDOTDIR` only as an advanced note.
- Write documentation for developers: provide concise, copy-pasteable procedures without explaining basic shell syntax or standard command flags. Retain relevant security boundaries and warnings about destructive or duplicate changes.
- Require explicit client selection for install; keep GUI login automation opt-in. Preserve unrelated MCP/project/security settings and user model entries. Save all original changed files before any target write; keep restore preview-first and refuse overwriting later user edits.

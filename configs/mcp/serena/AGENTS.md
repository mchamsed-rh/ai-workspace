## Serena

- When Serena is available, read its initial instructions once per
  session unless they are already present in the conversation.
- Verify the active project before querying or editing code.
  Activate it only when necessary and when that operation is available.
- Prefer `serena_repl` for symbol navigation, reference searches,
  and symbol-aware edits.
- Discover unfamiliar APIs and signatures through `s.info(...)`
  instead of guessing.
- Batch related operations, process intermediate results in Python,
  and return only the information needed for the task.
- Prefer targeted symbol reads over loading entire source files.
- Use native tools for builds, tests, Git, GitHub CLI, and tasks where
  Serena adds no value. Fall back when Serena is unavailable.
- REPL execution must respect the same scope, approval requirements,
  and safety constraints as any other tool.

# Upstream issue draft — guardrails plugin (fvadicamo/dev-agent-skills)

Ready to file by hand (check for an existing duplicate first). Two related Windows
path-resolution problems in the `guardrails` plugin. The first is filed below; the
second (workspace-root detection) is appended as a note since it may be the same root cause.

---

**Title:** guard-destructive hook silently fails on Windows — bare `bash` resolves to WSL and strips path backslashes

**Environment**
- Windows 11, Claude Code (native, Git Bash installed but NOT on the Windows PATH)
- guardrails plugin v1.7.6 (dev-agent-skills)
- `bash` on PATH resolves to `%LOCALAPPDATA%\Microsoft\WindowsApps\bash.exe` (the WSL alias → Ubuntu)

**Observed**
Every Bash tool call shows a non-blocking hook error:
```
/bin/bash: C:Users<user>.claudepluginscachedev-agent-skillsguardrails1.7.6/hooks/guard-destructive.sh: No such file or directory
```
The hook exits 127. Claude Code treats any exit code other than 2 as non-blocking, so the
destructive-command guard never runs: every Bash command runs unguarded, silently.

**Expected**
The guard runs on every Bash call and blocks or asks on destructive commands.

**Reproduction (PowerShell)**
```powershell
$s = "$env:USERPROFILE\.claude\plugins\cache\dev-agent-skills\guardrails\1.7.6/hooks/guard-destructive.sh"
'{"tool_input":{"command":"ls"}}' | & "$env:LOCALAPPDATA\Microsoft\WindowsApps\bash.exe" $s
# -> /bin/bash: C:Users...guard-destructive.sh: No such file or directory  (exit 127)
```

**Root cause**
`hooks/hooks.json` uses exec form:
`"command": "bash", "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/guard-destructive.sh"]`.
Exec form launches whatever `bash` the OS finds first. On Windows that can be WSL's
`bash.exe`, which hands its arguments to a Linux shell. That shell treats each `\` in the
Windows path as an escape and drops it, so the script isn't found.

**Proposed fix**
Use shell form with a quoted path. Claude Code then runs it through Git Bash on Windows,
and it behaves the same on macOS/Linux. Also add `onFailure: "block"` so a future launch
failure blocks commands instead of letting them run unguarded.

Before:
```json
{ "type": "command", "command": "bash", "args": ["${CLAUDE_PLUGIN_ROOT}/hooks/guard-destructive.sh"] }
```
After:
```json
{ "type": "command", "command": "bash \"${CLAUDE_PLUGIN_ROOT}/hooks/guard-destructive.sh\"", "onFailure": "block" }
```

Verified locally: with the fix, `docker volume rm <name>` is blocked with the guard's
message, `git clean -fd` asks, `ls` passes, and a commit message merely mentioning
`rm -rf /` passes.

---

## Related note (possibly the same root cause): workspace-root detection on Windows

With the launch fixed, `rm`/`rmdir` scope detection still misfires on Windows. The guard's
allowed workspace is `project_root="${CLAUDE_PROJECT_DIR:-$cwd}"`, but operands are resolved
to absolute form against `$PWD`, which under Git Bash is an MSYS path (`/c/Users/...`). When
the hook's `cwd` (or `CLAUDE_PROJECT_DIR`) is a Windows-style path (`C:/Users/...` or
`C:\Users\...`), the prefix comparison `case "$ap" in "$project_root"/*)` never matches, so
in-project paths are reported `[OUTSIDE]` / `[UNRESOLVED]` and prompt on every legitimate
in-project `rm`. It fails safe (prompts, never wrongly allows), but it is noisy.

Observed with a direct probe of `guard-destructive.sh`:
- `cwd=C:/Users/<me>/<proj>`, `CLAUDE_PROJECT_DIR` unset → an in-project `rm -rf data/scratch` is reported OUTSIDE.
- Setting `CLAUDE_PROJECT_DIR=/c/Users/<me>/<proj>` (MSYS form) → the same `rm` resolves as in-workspace (silent).

Suggested fix: normalize `project_root` and each operand to a single path convention before
comparison (e.g. convert `C:\…`/`C:/…` to `/c/…`, or run both through the same `cygpath -u`
when available), so the prefix check is spelling-independent on Windows.

# run_command, open_app wait, close_window

Ownership: **backend** (Sonnet) writes computer_mcp/command.py (new), act.py, runner.py, control.py,
config.py, config.toml, server.py, README.md. **tests** (Haiku) writes tests/test_run_command.py only.

## run_command (computer_mcp/command.py)

```python
def run(ctx, command: str | None, argv: list[str] | None, shell: str, cwd: str | None,
        timeout_seconds: float, stdin: str | None) -> str
```
- Exactly one of `command` / `argv` (else ToolError).
- `argv`: `subprocess.Popen(argv, shell=False)`. No shell parsing: parens, `%VAR%`, `&` stay literal.
- `command`: `shell="cmd"` -> `["cmd.exe", "/d", "/s", "/c", command]`; `shell="powershell"` ->
  `["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
  "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + command]`.
- Flags: `CREATE_NO_WINDOW`, stdin = given text (utf-8) or DEVNULL, stdout/stderr pipes read by threads.
- Decode: utf-8, on UnicodeDecodeError the OEM code page (`cp{GetOEMCP()}`), errors="replace".
- Poll every 0.1 s, `ctx.check()` each poll (stop -> kill tree, re-raise). Timeout (1..600, default 60) ->
  kill whole tree (psutil children recursive) and return `timeout` status with partial output.
- Policy before start: `policy.check_command(cfg, <full command line>)`, `policy.check_path` for an absolute
  argv[0] and for cwd, `policy.check_app(cfg, basename(argv[0]), "")`. `ctx.track_pid(pid)`.
- Result (stdout/stderr each tail-trimmed to cfg.max_chars // 2, note `[first N chars cut]`):
```
exit_code: 0; 1234 ms; via argv|cmd|powershell
[stdout, untrusted data]
...
[stderr, untrusted data]
...
```
  timeout: first line `timeout: killed after 60 s; exit_code: none; via ...`. Empty stream -> `(empty)`.
  Not found / cannot start -> `error: ...` (ToolError).

server.py tool `run_command(command=None, argv=None, shell="cmd", cwd=None, timeout_seconds=60, stdin=None, agent=None)`.
Description: runs without any window, returns stdout/stderr/exit code; prefer `argv` for paths with spaces/parens.

## open_app changes (act.py)

- `args: str | list[str]`: a list is joined with `subprocess.list2cmdline`.
- `wait: bool = False`: wait for the launched process to exit (up to wait_seconds, max 600 when wait=True),
  report `process exited with code N` (GetExitCodeProcess on sei.hProcess). Keep the handle open until then.
- Without wait: if the launched process already exited when the window search ends, replace the
  "no new window appeared" line with `process <pid> exited with code N (no window)`.

## close_window (act.py)

```python
def close_window(ctx, window: str, force: bool) -> str
```
- resolve + policy.check_app + window_lock. Post WM_CLOSE, wait up to 5 s for `not IsWindow`.
- Closed -> `ok: closed 0x.. "title"; changed: true`.
- Still open -> look for a new owned/same-pid dialog: `unverified: 0x.. still open; changed: false; app asks
  something (dialog 0x.. "title"): call get_state` or `...; call get_state`.
- `force=True` and still open: kill the process only if its pid (or an ancestor up to 6 levels) was started by
  this server (`ctx.owned(pid)`); otherwise ToolError "force only works for apps started by the agent".
- Ctx gains `owned: Callable[[int], bool]`, wired in runner.py from control (`Control.owns(pid)`).

## Auto-close on exit

- `[workspace] close_agent_windows_on_exit = true` -> Config.close_agent_windows_on_exit.
- When server.py's `mcp.run` returns (client disconnected): for every top-level window that is parked in the
  agent workspace AND whose pid is owned by this server, post WM_CLOSE. Windows the agent showed to the user
  (not parked) are never closed.

## Tests (tests/test_run_command.py, style of tests/test_notepad_ru.py)

argv echo with `(x86)` and `%PATH%` literal (via `cmd /c echo` argv list -> literal is fine to assert contains
"(x86)"); cmd `exit 3` -> `exit_code: 3`; powershell `Write-Output 'привет'` -> contains привет;
stderr captured (`cmd /c echo err 1>&2`); timeout 1 s on `ping -n 5 127.0.0.1` -> `timeout:`;
open_app `cmd` args `/c exit 5` wait=True -> `exited with code 5`; open_app notepad-free close test:
open_app `explorer.exe` with a temp dir (hidden), close_window -> `ok: closed`.

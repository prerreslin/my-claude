"""Autotest: run_command, open_app wait and close_window through the real MCP server over stdio.
python tests/test_run_command.py
"""
import asyncio
import re
import shutil
import sys
import tempfile

from mcp_client import session  # noqa: E402

results: list[tuple[str, bool, str]] = []
AGENT = "test-run"


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail else ""), flush=True)


async def main():
    async with session() as call:
        out = await call("run_command", argv=["cmd", "/c", "echo", "C:\\Program Files (x86)\\%PATH%"], agent=AGENT)
        check("argv echo keeps (x86) and %PATH% literal",
              "exit_code: 0" in out and "(x86)" in out, out)

        out = await call("run_command", command="exit 3", agent=AGENT)
        check("cmd 'exit 3' reports exit_code: 3", "exit_code: 3" in out, out)

        out = await call("run_command", command="Write-Output 'привет'", shell="powershell", agent=AGENT)
        check("powershell prints Cyrillic output", "привет" in out, out)

        out = await call("run_command", command="echo err 1>&2", agent=AGENT)
        stderr_section = out.split("[stderr", 1)[1] if "[stderr" in out else ""
        check("stderr is captured in the stderr section", "err" in stderr_section, out)

        out = await call("run_command", command="ping -n 5 127.0.0.1", timeout_seconds=1, agent=AGENT)
        check("timeout_seconds=1 kills the process and reports timeout", out.startswith("timeout:"), out)

        out = await call("run_command", agent=AGENT)
        check("neither command nor argv is an error", out.startswith("error"), out)

        out = await call("open_app", name_or_path="cmd", args="/c exit 5", wait=True, agent=AGENT)
        check("open_app wait=True reports exit code 5 (string args)", "exited with code 5" in out, out)

        out = await call("open_app", name_or_path="cmd", args=["/c", "exit", "4"], wait=True, agent=AGENT)
        check("open_app wait=True reports exit code 4 (list args)", "exited with code 4" in out, out)

        tmp = tempfile.mkdtemp(prefix="cmcp_run_")
        try:
            out = await call("open_app", name_or_path="explorer.exe", args=f'"{tmp}"', agent=AGENT)
            m = re.search(r"new window (0x[0-9A-F]+)", out)
            check("explorer window opened hidden", m is not None, out)
            if m:
                res = await call("close_window", window=m.group(1), agent=AGENT)
                check("close_window closes explorer window", res.startswith("ok: closed"), res)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)

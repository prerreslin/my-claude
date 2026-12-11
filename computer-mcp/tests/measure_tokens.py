"""Token measurement: get_state/find before (verbose) and after (compact) on real windows. Prints numbers only.
python tests/measure_tokens.py [title-substring ...]"""
import sys
from pathlib import Path

sys.coinit_flags = 0
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import observe, win32  # noqa: E402
from computer_mcp.config import store  # noqa: E402
from computer_mcp.windows import list_windows  # noqa: E402
from computer_mcp import policy  # noqa: E402

win32.SetProcessDpiAwarenessContext(win32.DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
cfg = store.get()
want = [a.casefold() for a in sys.argv[1:]]
print(f"{'window':28} {'before':>7} {'after':>7} {'saved':>6}  (tokens = chars/3.5, first page, max_lines=0 vs default)")
for win in list_windows():
    if policy.app_rule(cfg, win.proc, win.title):
        continue
    if want and not any(x in win.proc.casefold() or x in win.title.casefold() for x in want):
        continue
    try:
        old = observe.tool_get_state(cfg, f"0x{win.hwnd:X}", 30, "interactive", None, 1, None, "", None, None, False, True)
        new = observe.tool_get_state(cfg, f"0x{win.hwnd:X}", 30, "interactive", None, 1, None, "", None,
                                     cfg.max_lines or None, False, False)
    except Exception as e:  # noqa: BLE001
        print(f"{win.proc:28} error {type(e).__name__}")
        continue
    b, a = len(old) / 3.5, len(new) / 3.5
    print(f"{win.proc:28} {b:7.0f} {a:7.0f} {100 - 100 * a / b if b else 0:5.0f}%")

import time  # speed: median of 3 runs, verbose vs compact
print("speed (s, median of 3):")
for win in list_windows():
    if policy.app_rule(cfg, win.proc, win.title) or (want and not any(x in win.proc.casefold() for x in want)):
        continue
    t = []
    for v in (True, False):
        r = []
        for _ in range(3):
            t0 = time.perf_counter()
            observe.tool_get_state(cfg, f"0x{win.hwnd:X}", 30, "interactive", None, 1, None, "", None, None if v else 80, False, v)
            r.append(time.perf_counter() - t0)
        t.append(sorted(r)[1])
    print(f"{win.proc:28} verbose {t[0]:.2f}  compact {t[1]:.2f}")

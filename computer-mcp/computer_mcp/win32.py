import ctypes
from ctypes import wintypes as wt

from .errors import ToolError

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")

LRESULT = ctypes.c_ssize_t
LONG_PTR = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def _fn(dll, name, restype, *argtypes):
    f = getattr(dll, name)
    f.restype = restype
    f.argtypes = argtypes
    return f


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("flags", wt.DWORD),
        ("hwndActive", wt.HWND), ("hwndFocus", wt.HWND), ("hwndCapture", wt.HWND),
        ("hwndMenuOwner", wt.HWND), ("hwndMoveSize", wt.HWND), ("hwndCaret", wt.HWND),
        ("rcCaret", wt.RECT),
    ]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class SHELLEXECUTEINFOW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD), ("fMask", wt.ULONG), ("hwnd", wt.HWND),
        ("lpVerb", wt.LPCWSTR), ("lpFile", wt.LPCWSTR), ("lpParameters", wt.LPCWSTR),
        ("lpDirectory", wt.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wt.HINSTANCE),
        ("lpIDList", ctypes.c_void_p), ("lpClass", wt.LPCWSTR), ("hkeyClass", wt.HKEY),
        ("dwHotKey", wt.DWORD), ("hIconOrMonitor", wt.HANDLE), ("hProcess", wt.HANDLE),
    ]


EnumWindows = _fn(user32, "EnumWindows", wt.BOOL, WNDENUMPROC, wt.LPARAM)
GetWindowTextLengthW = _fn(user32, "GetWindowTextLengthW", ctypes.c_int, wt.HWND)
GetWindowTextW = _fn(user32, "GetWindowTextW", ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
GetClassNameW = _fn(user32, "GetClassNameW", ctypes.c_int, wt.HWND, wt.LPWSTR, ctypes.c_int)
IsWindow = _fn(user32, "IsWindow", wt.BOOL, wt.HWND)
IsWindowVisible = _fn(user32, "IsWindowVisible", wt.BOOL, wt.HWND)
IsIconic = _fn(user32, "IsIconic", wt.BOOL, wt.HWND)
IsZoomed = _fn(user32, "IsZoomed", wt.BOOL, wt.HWND)
GetWindowThreadProcessId = _fn(user32, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
GetWindowLongPtrW = _fn(user32, "GetWindowLongPtrW", LONG_PTR, wt.HWND, ctypes.c_int)
GetAncestor = _fn(user32, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
GetForegroundWindow = _fn(user32, "GetForegroundWindow", wt.HWND)
SetForegroundWindow = _fn(user32, "SetForegroundWindow", wt.BOOL, wt.HWND)
BringWindowToTop = _fn(user32, "BringWindowToTop", wt.BOOL, wt.HWND)
ShowWindow = _fn(user32, "ShowWindow", wt.BOOL, wt.HWND, ctypes.c_int)
AttachThreadInput = _fn(user32, "AttachThreadInput", wt.BOOL, wt.DWORD, wt.DWORD, wt.BOOL)
PostMessageW = _fn(user32, "PostMessageW", wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
SendMessageTimeoutW = _fn(user32, "SendMessageTimeoutW", LRESULT, wt.HWND, wt.UINT, wt.WPARAM,
                          wt.LPARAM, wt.UINT, wt.UINT, ctypes.POINTER(ULONG_PTR))
ScreenToClient = _fn(user32, "ScreenToClient", wt.BOOL, wt.HWND, ctypes.POINTER(wt.POINT))
ChildWindowFromPointEx = _fn(user32, "ChildWindowFromPointEx", wt.HWND, wt.HWND, wt.POINT, wt.UINT)
GetGUIThreadInfo = _fn(user32, "GetGUIThreadInfo", wt.BOOL, wt.DWORD, ctypes.POINTER(GUITHREADINFO))
GetLastInputInfo = _fn(user32, "GetLastInputInfo", wt.BOOL, ctypes.POINTER(LASTINPUTINFO))
ClientToScreen = _fn(user32, "ClientToScreen", wt.BOOL, wt.HWND, ctypes.POINTER(wt.POINT))
GetClientRect = _fn(user32, "GetClientRect", wt.BOOL, wt.HWND, ctypes.POINTER(wt.RECT))
GetWindow = _fn(user32, "GetWindow", wt.HWND, wt.HWND, wt.UINT)
GetCursorPos = _fn(user32, "GetCursorPos", wt.BOOL, ctypes.POINTER(wt.POINT))
SetCursorPos = _fn(user32, "SetCursorPos", wt.BOOL, ctypes.c_int, ctypes.c_int)
SendInput = _fn(user32, "SendInput", wt.UINT, wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
MapVirtualKeyW = _fn(user32, "MapVirtualKeyW", wt.UINT, wt.UINT, wt.UINT)
RegisterHotKey = _fn(user32, "RegisterHotKey", wt.BOOL, wt.HWND, ctypes.c_int, wt.UINT, wt.UINT)
UnregisterHotKey = _fn(user32, "UnregisterHotKey", wt.BOOL, wt.HWND, ctypes.c_int)
GetMessageW = _fn(user32, "GetMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
PostThreadMessageW = _fn(user32, "PostThreadMessageW", wt.BOOL, wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM)
GetKeyboardLayout = _fn(user32, "GetKeyboardLayout", ctypes.c_void_p, wt.DWORD)
LoadKeyboardLayoutW = _fn(user32, "LoadKeyboardLayoutW", ctypes.c_void_p, wt.LPCWSTR, wt.UINT)
SetProcessDpiAwarenessContext = _fn(user32, "SetProcessDpiAwarenessContext", wt.BOOL, ctypes.c_void_p)
GetCurrentThreadId = _fn(kernel32, "GetCurrentThreadId", wt.DWORD)
GetTickCount = _fn(kernel32, "GetTickCount", wt.DWORD)
GetProcessId = _fn(kernel32, "GetProcessId", wt.DWORD, wt.HANDLE)
CloseHandle = _fn(kernel32, "CloseHandle", wt.BOOL, wt.HANDLE)
class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [("length", wt.UINT), ("flags", wt.UINT), ("showCmd", wt.UINT),
                ("ptMinPosition", wt.POINT), ("ptMaxPosition", wt.POINT), ("rcNormalPosition", wt.RECT)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


WINEVENTPROC = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD)
gdi32 = ctypes.WinDLL("gdi32")

GetWindowPlacement = _fn(user32, "GetWindowPlacement", wt.BOOL, wt.HWND, ctypes.POINTER(WINDOWPLACEMENT))
SetWindowPlacement = _fn(user32, "SetWindowPlacement", wt.BOOL, wt.HWND, ctypes.POINTER(WINDOWPLACEMENT))
GetWindowRect = _fn(user32, "GetWindowRect", wt.BOOL, wt.HWND, ctypes.POINTER(wt.RECT))
GetSystemMetrics = _fn(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
WindowFromPoint = _fn(user32, "WindowFromPoint", wt.HWND, wt.POINT)
SetWindowLongPtrW = _fn(user32, "SetWindowLongPtrW", LONG_PTR, wt.HWND, ctypes.c_int, LONG_PTR)
SetWinEventHook = _fn(user32, "SetWinEventHook", wt.HANDLE, wt.DWORD, wt.DWORD, wt.HMODULE, WINEVENTPROC,
                      wt.DWORD, wt.DWORD, wt.DWORD)
UnhookWinEvent = _fn(user32, "UnhookWinEvent", wt.BOOL, wt.HANDLE)
PeekMessageW = _fn(user32, "PeekMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT)
PrintWindow = _fn(user32, "PrintWindow", wt.BOOL, wt.HWND, wt.HDC, wt.UINT)
GetWindowDC = _fn(user32, "GetWindowDC", wt.HDC, wt.HWND)
GetDC = _fn(user32, "GetDC", wt.HDC, wt.HWND)
ReleaseDC = _fn(user32, "ReleaseDC", ctypes.c_int, wt.HWND, wt.HDC)
CreateCompatibleDC = _fn(gdi32, "CreateCompatibleDC", wt.HDC, wt.HDC)
CreateCompatibleBitmap = _fn(gdi32, "CreateCompatibleBitmap", wt.HBITMAP, wt.HDC, ctypes.c_int, ctypes.c_int)
SelectObject = _fn(gdi32, "SelectObject", wt.HGDIOBJ, wt.HDC, wt.HGDIOBJ)
DeleteObject = _fn(gdi32, "DeleteObject", wt.BOOL, wt.HGDIOBJ)
DeleteDC = _fn(gdi32, "DeleteDC", wt.BOOL, wt.HDC)
BitBlt = _fn(gdi32, "BitBlt", wt.BOOL, wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
             wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD)
GetDIBits = _fn(gdi32, "GetDIBits", ctypes.c_int, wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
                ctypes.POINTER(BITMAPINFOHEADER), wt.UINT)
CreateMutexW = _fn(kernel32, "CreateMutexW", wt.HANDLE, ctypes.c_void_p, wt.BOOL, wt.LPCWSTR)
WaitForSingleObject = _fn(kernel32, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)
ReleaseMutex = _fn(kernel32, "ReleaseMutex", wt.BOOL, wt.HANDLE)
DwmSetWindowAttribute = _fn(dwmapi, "DwmSetWindowAttribute", ctypes.c_long, wt.HWND, wt.DWORD,
                            ctypes.c_void_p, wt.DWORD)

SetWindowPos = _fn(user32, "SetWindowPos", wt.BOOL, wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                    ctypes.c_int, ctypes.c_int, wt.UINT)
ShellExecuteExW =_fn(shell32, "ShellExecuteExW", wt.BOOL, ctypes.POINTER(SHELLEXECUTEINFOW))
DwmGetWindowAttribute = _fn(dwmapi, "DwmGetWindowAttribute", ctypes.c_long, wt.HWND, wt.DWORD,
                            ctypes.c_void_p, wt.DWORD)

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_APPWINDOW = 0x40000
GA_ROOT = 2
DWMWA_CLOAKED = 14
SW_MINIMIZE = 6
SW_SHOWMINNOACTIVE = 7
SW_SHOWNOACTIVATE = 4
SW_RESTORE = 9
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SWP_NOZORDER = 0x4
EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_OBJECT_CREATE = 0x8000
EVENT_OBJECT_SHOW = 0x8002
EVENT_OBJECT_LOCATIONCHANGE = 0x800B
WINEVENT_OUTOFCONTEXT = 0x0
WINEVENT_SKIPOWNPROCESS = 0x2
PM_REMOVE = 0x1
PW_RENDERFULLCONTENT = 0x2
SRCCOPY = 0x00CC0020
WAIT_OBJECT_0 = 0
WAIT_ABANDONED = 0x80
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20
WS_EX_NOACTIVATE = 0x08000000
DWMWA_TRANSITIONS_FORCEDISABLED = 3
HWND_BOTTOM = 1
SWP_NOSIZE = 0x1
SWP_NOMOVE = 0x2
SWP_NOACTIVATE = 0x10
SWP_NOOWNERZORDER = 0x200
CWP_SKIPINVISIBLE = 0x1
CWP_SKIPDISABLED = 0x2
CWP_SKIPTRANSPARENT = 0x4
SMTO_ABORTIFHUNG = 0x2

WM_CLOSE = 0x0010
WM_SETTEXT = 0x000C
WM_GETTEXT = 0x000D
WM_GETTEXTLENGTH = 0x000E
WM_CONTEXTMENU = 0x007B
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_RBUTTONDBLCLK = 0x0206
WM_MBUTTONDOWN = 0x0207
WM_MBUTTONUP = 0x0208
WM_MBUTTONDBLCLK = 0x0209
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_INPUTLANGCHANGEREQUEST = 0x0050
MK_LBUTTON = 0x1
MK_RBUTTON = 0x2
MK_MBUTTON = 0x10
GW_OWNER = 4

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x1
KEYEVENTF_KEYUP = 0x2
KEYEVENTF_UNICODE = 0x4
MOUSEEVENTF_MOVE = 0x1
MOUSEEVENTF_LEFTDOWN = 0x2
MOUSEEVENTF_LEFTUP = 0x4
MOUSEEVENTF_RIGHTDOWN = 0x8
MOUSEEVENTF_RIGHTUP = 0x10
MOUSEEVENTF_MIDDLEDOWN = 0x20
MOUSEEVENTF_MIDDLEUP = 0x40
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

MOD_ALT = 0x1
MOD_CONTROL = 0x2
MOD_SHIFT = 0x4
MOD_WIN = 0x8
MOD_NOREPEAT = 0x4000

SEE_MASK_NOCLOSEPROCESS = 0x40
SEE_MASK_FLAG_NO_UI = 0x400

DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)


def window_text(hwnd: int) -> str:
    n = GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    GetClassNameW(hwnd, buf, 256)
    return buf.value


def thread_pid(hwnd: int) -> tuple[int, int]:
    pid = wt.DWORD()
    tid = GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return tid, pid.value


def is_cloaked(hwnd: int) -> bool:
    v = wt.DWORD()
    if DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v)) != 0:
        return False
    return v.value != 0


def send_message(hwnd: int, msg: int, wparam: int = 0, lparam: int = 0, timeout_ms: int = 2000) -> int | None:
    res = ULONG_PTR()
    ok = SendMessageTimeoutW(hwnd, msg, wparam, lparam, SMTO_ABORTIFHUNG, timeout_ms, ctypes.byref(res))
    return res.value if ok else None


def get_text_via_message(hwnd: int) -> str | None:
    n = send_message(hwnd, WM_GETTEXTLENGTH)
    if n is None:
        return None
    buf = ctypes.create_unicode_buffer(n + 1)
    if send_message(hwnd, WM_GETTEXT, n + 1, ctypes.addressof(buf)) is None:
        return None
    return buf.value


def focus_hwnd_of_thread(tid: int) -> int:
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not GetGUIThreadInfo(tid, ctypes.byref(info)):
        return 0
    return info.hwndFocus or 0


def make_lparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def virtual_screen() -> tuple[int, int, int, int]:
    x, y = GetSystemMetrics(SM_XVIRTUALSCREEN), GetSystemMetrics(SM_YVIRTUALSCREEN)
    return x, y, x + GetSystemMetrics(SM_CXVIRTUALSCREEN), y + GetSystemMetrics(SM_CYVIRTUALSCREEN)


def client_origin(hwnd: int) -> tuple[int, int]:
    pt = wt.POINT(0, 0)
    ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y


def client_size(hwnd: int) -> tuple[int, int]:
    r = wt.RECT()
    GetClientRect(hwnd, ctypes.byref(r))
    return r.right - r.left, r.bottom - r.top


def to_screen(hwnd: int, x: int, y: int, coords: str) -> tuple[int, int]:
    if coords == "screen":
        return x, y
    if coords == "client":
        cw, ch = client_size(hwnd)
        if not (0 <= x < cw and 0 <= y < ch):
            raise ToolError(f"point ({x},{y}) is outside the client area {cw}x{ch}")
        ox, oy = client_origin(hwnd)
        return ox + x, oy + y
    if coords == "window":
        l, t, r, b = window_rect(hwnd)
        if not (0 <= x < r - l and 0 <= y < b - t):
            raise ToolError(f"point ({x},{y}) is outside the window {r - l}x{b - t}")
        return l + x, t + y
    raise ToolError(f"unknown coords '{coords}'. Use client, window or screen.")


class NamedLock:
    """Cross-process lock (named mutex). Re-entrant for the owning thread."""

    def __init__(self, name: str, timeout_s: float):
        self.handle = CreateMutexW(None, False, "Local\\computer-mcp-" + name)
        self.timeout_ms = int(timeout_s * 1000)

    def __enter__(self):
        res = WaitForSingleObject(self.handle, self.timeout_ms)
        if res not in (WAIT_OBJECT_0, WAIT_ABANDONED):
            CloseHandle(self.handle)
            raise TimeoutError
        return self

    def __exit__(self, *exc):
        ReleaseMutex(self.handle)
        CloseHandle(self.handle)

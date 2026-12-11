"""Window capture via PrintWindow(PW_RENDERFULLCONTENT): works for covered and off-screen (hidden workspace) windows."""
import ctypes
import io

from PIL import Image, ImageChops

from . import win32 as w
from .errors import ToolError

MAX_SIDE = 864  # longest side of a region shot at default scale: costs no more than a 1920 px window at 0.45


def grab_raw(hwnd: int) -> tuple[int, int, bytes] | None:
    """BGRX pixels of a window (for the live viewer). None if minimized or capture failed."""
    if w.IsIconic(hwnd) or not w.IsWindow(hwnd):
        return None
    l, t, r, b = w.window_rect(hwnd)
    width, height = r - l, b - t
    if width <= 0 or height <= 0:
        return None
    img = _grab(hwnd, width, height, None, raw=True)
    return (width, height, img) if img else None


def _grab(hwnd: int, width: int, height: int, from_screen: tuple[int, int] | None, raw: bool = False):
    screen = w.GetDC(None)
    mem = w.CreateCompatibleDC(screen)
    bmp = w.CreateCompatibleBitmap(screen, width, height)
    old = w.SelectObject(mem, bmp)
    try:
        if from_screen:
            ok = w.BitBlt(mem, 0, 0, width, height, screen, from_screen[0], from_screen[1], w.SRCCOPY)
        else:
            ok = w.PrintWindow(hwnd, mem, w.PW_RENDERFULLCONTENT)
        if not ok:
            return None
        hdr = w.BITMAPINFOHEADER(biSize=ctypes.sizeof(w.BITMAPINFOHEADER), biWidth=width, biHeight=-height,
                                 biPlanes=1, biBitCount=32, biCompression=0)
        buf = ctypes.create_string_buffer(width * height * 4)
        if not w.GetDIBits(mem, bmp, 0, height, buf, ctypes.byref(hdr), 0):
            return None
        if raw:
            return buf.raw
        return Image.frombuffer("RGB", (width, height), buf, "raw", "BGRX", 0, 1)
    finally:
        w.SelectObject(mem, old)
        w.DeleteObject(bmp)
        w.DeleteDC(mem)
        w.ReleaseDC(None, screen)


def screenshot(hwnd: int, region: tuple[int, int, int, int] | None,
               scale: float | None) -> tuple[bytes, str, tuple[int, int]]:
    if w.IsIconic(hwnd):
        raise ToolError("window is minimized and has no image. Call hide_window first: it restores the window "
                        "off-screen (user does not see it), then retry screenshot.")
    l, t, r, b = w.window_rect(hwnd)
    width, height = r - l, b - t
    if width <= 0 or height <= 0:
        raise ToolError("window has no size")
    img = _grab(hwnd, width, height, None)
    how = "printwindow"
    if img is None or not img.getbbox():
        img = _grab(hwnd, width, height, (l, t))
        how = "screen copy"
        if img is None:
            raise ToolError("capture failed (protected content or elevated window)")
    ox = oy = 0
    if region:
        x, y, rw, rh = region
        ox, oy, right, bottom = max(0, x), max(0, y), min(width, x + rw), min(height, y + rh)
        if right <= ox or bottom <= oy:
            raise ToolError(f"region is outside the window ({width}x{height})")
        img = img.crop((ox, oy, right, bottom))
    if scale is None:
        scale = round(min(1.0, MAX_SIDE / max(img.size)), 3) if region else 0.45
    if scale != 1.0:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue(), f"{img.width}x{img.height} scale={scale:g} via {how}", (ox, oy)


_NOISE = [255 if v > 24 else 0 for v in range(256)]


def snap(hwnd: int) -> Image.Image | None:
    try:
        if not w.IsWindow(hwnd) or w.IsIconic(hwnd):
            return None
        l, t, r, b = w.window_rect(hwnd)
        width, height = r - l, b - t
        if width <= 0 or height <= 0:
            return None
        img = _grab(hwnd, width, height, None)
        if img is None or not img.getbbox():
            img = _grab(hwnd, width, height, (l, t))
        if img is None:
            return None
        return img.convert("L").resize((max(1, width // 2), max(1, height // 2)), Image.BOX)
    except Exception:
        return None


def diff(a, b) -> tuple[int, tuple[int, int, int, int] | None]:
    if a is None or b is None:
        return 0, None
    if a.size != b.size:
        return -1, None
    mask = ImageChops.difference(a, b).point(_NOISE)
    box = mask.getbbox()
    if box is None:
        return 0, None
    x0, y0, x1, y1 = box
    return mask.histogram()[255] * 4, (x0 * 2, y0 * 2, (x1 - x0) * 2, (y1 - y0) * 2)

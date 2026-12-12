"""Win32 DPI-aware window management, coordinate conversion, and SendInput/PostMessage automation."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import random
import threading
import time
from typing import NamedTuple, Optional

import win32api
import win32clipboard
import win32con
import win32gui
import win32process


# PostMessage constants
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205

MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002


def _enable_dpi_awareness() -> None:
    """Enable Per-Monitor V2 DPI awareness (fallback to legacy DPI aware)."""
    user32 = ctypes.windll.user32
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except (AttributeError, OSError):
        pass

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        return
    except (AttributeError, OSError):
        pass

    try:
        user32.SetProcessDPIAware()
    except (AttributeError, OSError):
        pass


_enable_dpi_awareness()


class WindowNotFoundError(RuntimeError):
    """Raised when the target game window cannot be found."""


class ClientRect(NamedTuple):
    left: int
    top: int
    width: int
    height: int


# ---------------------------------------------------------------------------
# Win32 SendInput structures (64-bit safe)
# ---------------------------------------------------------------------------
ULONG_PTR = ctypes.c_size_t

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

VK_CONTROL = 0x11
VK_A = 0x41
VK_V = 0x56


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("ii", _INPUT_UNION),
    ]


_user32 = ctypes.windll.user32
_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT
_user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
_user32.MapVirtualKeyW.restype = wintypes.UINT


def _send_inputs(*inputs: INPUT) -> int:
    arr = (INPUT * len(inputs))(*inputs)
    return int(_user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT)))


def _check_stop(stop_event: Optional[threading.Event]) -> bool:
    return stop_event is not None and stop_event.is_set()


def _wait_interruptible(seconds: float, stop_event: Optional[threading.Event]) -> bool:
    """Sleep up to `seconds`. Returns False if interrupted by `stop_event`."""
    if seconds <= 0:
        return not _check_stop(stop_event)
    if stop_event is None:
        time.sleep(seconds)
        return True
    return not stop_event.wait(seconds)


# ---------------------------------------------------------------------------
# Window management & coordinates
# ---------------------------------------------------------------------------
def find_window(title: str = "Pixel Starships") -> Optional[int]:
    """Find window handle by exact title first, then case-insensitive partial match."""
    hwnd = win32gui.FindWindow(None, title)
    if hwnd and win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
        return int(hwnd)

    target_lower = title.strip().lower()
    if not target_lower:
        return None

    exact_matches: list[int] = []
    partial_matches: list[int] = []

    def _enum_cb(h: int, _: object) -> bool:
        if not win32gui.IsWindowVisible(h):
            return True
        text = win32gui.GetWindowText(h)
        if not text:
            return True
        text_lower = text.strip().lower()
        if text_lower == target_lower:
            exact_matches.append(int(h))
        elif target_lower in text_lower:
            partial_matches.append(int(h))
        return True

    win32gui.EnumWindows(_enum_cb, None)
    if exact_matches:
        return exact_matches[0]
    if partial_matches:
        return partial_matches[0]
    return None


def bring_to_foreground(hwnd: Optional[int] = None, title: str = "Pixel Starships") -> int:
    """Restore if minimized and bring window to foreground. Returns hwnd."""
    target_hwnd = hwnd if hwnd is not None else find_window(title)
    if not target_hwnd or not win32gui.IsWindow(target_hwnd):
        raise WindowNotFoundError(f"Window not found: {title!r}")

    if win32gui.IsIconic(target_hwnd):
        win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)
        time.sleep(0.15)
    else:
        win32gui.ShowWindow(target_hwnd, win32con.SW_SHOW)

    current_fg = win32gui.GetForegroundWindow()
    if current_fg == target_hwnd:
        return target_hwnd

    try:
        win32gui.SetForegroundWindow(target_hwnd)
        return target_hwnd
    except Exception:
        pass

    # Fallback when Windows foreground lock blocks direct SetForegroundWindow
    fg_tid = win32process.GetWindowThreadProcessId(current_fg)[0] if current_fg else 0
    cur_tid = win32api.GetCurrentThreadId()
    attached = False
    try:
        if fg_tid and fg_tid != cur_tid:
            win32process.AttachThreadInput(fg_tid, cur_tid, True)
            attached = True
        win32gui.BringWindowToTop(target_hwnd)
        win32gui.SetForegroundWindow(target_hwnd)
    except Exception:
        # Final fallback: tap Alt to unlock foreground switch, then retry
        _send_inputs(
            INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=KEYBDINPUT(wVk=0x12, wScan=0, dwFlags=0))),
            INPUT(type=INPUT_KEYBOARD, ii=_INPUT_UNION(ki=KEYBDINPUT(wVk=0x12, wScan=0, dwFlags=KEYEVENTF_KEYUP))),
        )
        win32gui.SetForegroundWindow(target_hwnd)
    finally:
        if attached:
            try:
                win32process.AttachThreadInput(fg_tid, cur_tid, False)
            except Exception:
                pass

    return target_hwnd


def client_to_screen(hwnd: int, x: int, y: int) -> tuple[int, int]:
    """Convert client-relative (x, y) to physical screen (sx, sy)."""
    sx, sy = win32gui.ClientToScreen(hwnd, (int(x), int(y)))
    return int(sx), int(sy)


def screen_to_client(hwnd: int, sx: int, sy: int) -> tuple[int, int]:
    """Convert physical screen (sx, sy) to client-relative (x, y)."""
    x, y = win32gui.ScreenToClient(hwnd, (int(sx), int(sy)))
    return int(x), int(y)


def get_client_rect_screen(hwnd: Optional[int] = None, title: str = "Pixel Starships") -> ClientRect:
    """Return client area (left, top, width, height) in physical screen coordinates."""
    target_hwnd = hwnd if hwnd is not None else find_window(title)
    if not target_hwnd or not win32gui.IsWindow(target_hwnd):
        raise WindowNotFoundError(f"Window not found: {title!r}")

    _, _, width, height = win32gui.GetClientRect(target_hwnd)
    left, top = win32gui.ClientToScreen(target_hwnd, (0, 0))
    return ClientRect(left=int(left), top=int(top), width=int(width), height=int(height))


# ---------------------------------------------------------------------------
# Hardware SendInput actions
# ---------------------------------------------------------------------------
def _to_absolute_virtual(sx: int, sy: int) -> tuple[int, int]:
    vx = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
    vy = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
    vw = max(1, win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN))
    vh = max(1, win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN))
    nx = int(((sx - vx) + 0.5) * 65536 / vw)
    ny = int(((sy - vy) + 0.5) * 65536 / vh)
    nx = max(0, min(65535, nx))
    ny = max(0, min(65535, ny))
    return nx, ny


def _move_abs(sx: int, sy: int) -> None:
    nx, ny = _to_absolute_virtual(sx, sy)
    inp = INPUT(
        type=INPUT_MOUSE,
        ii=_INPUT_UNION(
            mi=MOUSEINPUT(
                dx=nx,
                dy=ny,
                mouseData=0,
                dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                time=0,
                dwExtraInfo=0,
            )
        ),
    )
    _send_inputs(inp)


def click_rel(
    x: int,
    y: int,
    jitter: int = 2,
    delay: float = 0.12,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    stop_event: Optional[threading.Event] = None,
    button: str = "left",
    input_mode: str = "sendinput",
) -> bool:
    """Click client-relative (x, y) via Win32 SendInput or PostMessage.

    Args:
        input_mode: "sendinput" (default, moves cursor) or "postmessage" (experimental, no cursor move)

    Returns False immediately if `stop_event` is triggered before or during action.
    """
    if _check_stop(stop_event):
        return False

    target_hwnd = bring_to_foreground(hwnd=hwnd, title=title)
    rect = get_client_rect_screen(hwnd=target_hwnd, title=title)
    if rect.width <= 0 or rect.height <= 0:
        raise WindowNotFoundError("Target window client area has zero size (minimized or hidden).")

    tx = int(x)
    ty = int(y)
    if jitter > 0:
        tx += random.randint(-jitter, jitter)
        ty += random.randint(-jitter, jitter)
    tx = max(0, min(rect.width - 1, tx))
    ty = max(0, min(rect.height - 1, ty))

    if _check_stop(stop_event):
        return False

    # Choose input method
    if input_mode == "postmessage":
        return _click_postmessage(target_hwnd, tx, ty, button, delay, stop_event)
    else:
        return _click_sendinput(target_hwnd, tx, ty, button, delay, stop_event)


def _click_sendinput(
    hwnd: int,
    client_x: int,
    client_y: int,
    button: str,
    delay: float,
    stop_event: Optional[threading.Event],
) -> bool:
    """Click using SendInput (moves cursor)."""
    sx, sy = client_to_screen(hwnd, client_x, client_y)

    _move_abs(sx, sy)
    if not _wait_interruptible(0.015, stop_event):
        return False

    if button == "right":
        down_flag, up_flag = MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP
    else:
        down_flag, up_flag = MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP

    nx, ny = _to_absolute_virtual(sx, sy)
    common_flags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK

    _send_inputs(
        INPUT(
            type=INPUT_MOUSE,
            ii=_INPUT_UNION(
                mi=MOUSEINPUT(dx=nx, dy=ny, mouseData=0, dwFlags=down_flag | common_flags, time=0, dwExtraInfo=0)
            ),
        )
    )
    if not _wait_interruptible(0.025, stop_event):
        # Always release mouse button if interrupted mid-click
        _send_inputs(
            INPUT(
                type=INPUT_MOUSE,
                ii=_INPUT_UNION(
                    mi=MOUSEINPUT(dx=nx, dy=ny, mouseData=0, dwFlags=up_flag | common_flags, time=0, dwExtraInfo=0)
                ),
            )
        )
        return False

    _send_inputs(
        INPUT(
            type=INPUT_MOUSE,
            ii=_INPUT_UNION(
                mi=MOUSEINPUT(dx=nx, dy=ny, mouseData=0, dwFlags=up_flag | common_flags, time=0, dwExtraInfo=0)
            ),
        )
    )
    return _wait_interruptible(delay, stop_event)


def _click_postmessage(
    hwnd: int,
    client_x: int,
    client_y: int,
    button: str,
    delay: float,
    stop_event: Optional[threading.Event],
) -> bool:
    """Click using PostMessage (does not move cursor, experimental).

    Posts WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP directly to hwnd.
    Returns False if stop_event is set.
    """
    # Pack coordinates into lParam (low word = x, high word = y)
    lparam = (client_y << 16) | (client_x & 0xFFFF)

    if button == "right":
        down_msg, up_msg = WM_RBUTTONDOWN, WM_RBUTTONUP
        mk_button = MK_RBUTTON
    else:
        down_msg, up_msg = WM_LBUTTONDOWN, WM_LBUTTONUP
        mk_button = MK_LBUTTON

    try:
        # Send mousemove to position
        win32gui.PostMessage(hwnd, WM_MOUSEMOVE, 0, lparam)
        if not _wait_interruptible(0.015, stop_event):
            return False

        # Send button down
        win32gui.PostMessage(hwnd, down_msg, mk_button, lparam)
        if not _wait_interruptible(0.025, stop_event):
            # Always release button if interrupted
            win32gui.PostMessage(hwnd, up_msg, 0, lparam)
            return False

        # Send button up
        win32gui.PostMessage(hwnd, up_msg, 0, lparam)
        return _wait_interruptible(delay, stop_event)

    except Exception as e:
        # PostMessage failed - could log here but just return False
        return False


def drag_rel(
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    duration: float = 0.25,
    steps: int = 12,
    delay: float = 0.12,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    stop_event: Optional[threading.Event] = None,
) -> bool:
    """Drag from client-relative (x1, y1) to (x2, y2) via Win32 SendInput."""
    if _check_stop(stop_event):
        return False

    target_hwnd = bring_to_foreground(hwnd=hwnd, title=title)
    sx1, sy1 = client_to_screen(target_hwnd, x1, y1)
    sx2, sy2 = client_to_screen(target_hwnd, x2, y2)

    _move_abs(sx1, sy1)
    if not _wait_interruptible(0.02, stop_event):
        return False

    nx1, ny1 = _to_absolute_virtual(sx1, sy1)
    common_flags = MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
    _send_inputs(
        INPUT(
            type=INPUT_MOUSE,
            ii=_INPUT_UNION(
                mi=MOUSEINPUT(dx=nx1, dy=ny1, mouseData=0, dwFlags=MOUSEEVENTF_LEFTDOWN | common_flags, time=0, dwExtraInfo=0)
            ),
        )
    )

    step_count = max(1, steps)
    step_sleep = max(0.005, duration / step_count)
    aborted = False
    for i in range(1, step_count + 1):
        if not _wait_interruptible(step_sleep, stop_event):
            aborted = True
            break
        ix = int(round(sx1 + (sx2 - sx1) * (i / step_count)))
        iy = int(round(sy1 + (sy2 - sy1) * (i / step_count)))
        _move_abs(ix, iy)

    nx2, ny2 = _to_absolute_virtual(sx2, sy2)
    _send_inputs(
        INPUT(
            type=INPUT_MOUSE,
            ii=_INPUT_UNION(
                mi=MOUSEINPUT(dx=nx2, dy=ny2, mouseData=0, dwFlags=MOUSEEVENTF_LEFTUP | common_flags, time=0, dwExtraInfo=0)
            ),
        )
    )
    if aborted:
        return False
    return _wait_interruptible(delay, stop_event)


def _key_input(vk: int, key_up: bool = False) -> INPUT:
    scan = _user32.MapVirtualKeyW(vk, 0)
    flags = KEYEVENTF_KEYUP if key_up else 0
    return INPUT(
        type=INPUT_KEYBOARD,
        ii=_INPUT_UNION(
            ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        ),
    )


def _send_chord(mod_vk: int, key_vk: int) -> None:
    _send_inputs(
        _key_input(mod_vk, key_up=False),
        _key_input(key_vk, key_up=False),
        _key_input(key_vk, key_up=True),
        _key_input(mod_vk, key_up=True),
    )


def _open_clipboard_retry(retries: int = 10, wait: float = 0.02) -> bool:
    for _ in range(retries):
        try:
            win32clipboard.OpenClipboard()
            return True
        except Exception:
            time.sleep(wait)
    return False


def fast_paste(
    text: str,
    stop_event: Optional[threading.Event] = None,
    restore_delay: float = 0.08,
) -> bool:
    """Save clipboard, copy `text`, send Ctrl+A then Ctrl+V via SendInput, restore clipboard."""
    if _check_stop(stop_event):
        return False

    saved_text: Optional[str] = None
    had_unicode = False

    if _open_clipboard_retry():
        try:
            if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                saved_text = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                had_unicode = True
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()
    else:
        raise RuntimeError("Failed to open Windows clipboard for fast_paste.")

    try:
        if _check_stop(stop_event):
            return False

        _send_chord(VK_CONTROL, VK_A)
        if not _wait_interruptible(0.035, stop_event):
            return False

        _send_chord(VK_CONTROL, VK_V)
        return _wait_interruptible(restore_delay, stop_event)
    finally:
        if _open_clipboard_retry():
            try:
                win32clipboard.EmptyClipboard()
                if had_unicode and saved_text is not None:
                    win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, saved_text)
            finally:
                win32clipboard.CloseClipboard()


if __name__ == "__main__":
    hwnd = find_window("Pixel Starships")
    if hwnd is None:
        print("Pixel Starships window not found.")
    else:
        rect = get_client_rect_screen(hwnd=hwnd)
        print(f"Found hwnd={hwnd:#x}, client_rect={rect}")

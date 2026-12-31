"""Win32 API ctypes bindings and small helpers used by MarginTab."""

import ctypes
import os
from ctypes import wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(
    None, ctypes.c_void_p, wt.UINT, wt.HWND, wt.LONG, wt.LONG, wt.DWORD, wt.DWORD
)
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wt.DWORD),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND),
        ("message", wt.UINT),
        ("wParam", wt.WPARAM),
        ("lParam", wt.LPARAM),
        ("time", wt.DWORD),
        ("pt", POINT),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wt.HDC),
        ("fErase", wt.BOOL),
        ("rcPaint", RECT),
        ("fRestore", wt.BOOL),
        ("fIncUpdate", wt.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.UINT),
        ("style", wt.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
        ("hIconSm", wt.HICON),
    ]


# ---------------------------------------------------------------- constants
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_QUIT = 0x0012
WM_HOTKEY = 0x0312
WM_TIMER = 0x0113

WM_APP = 0x8000
WM_DOCK_EVENT = WM_APP + 1
WM_CMD = WM_APP + 2

EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_SYSTEM_MOVESIZESTART = 0x000A
EVENT_SYSTEM_MOVESIZEEND = 0x000B
EVENT_OBJECT_DESTROY = 0x8001

WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000

GW_OWNER = 4
GA_ROOT = 2

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_HIDEWINDOW = 0x0080
SWP_FRAMECHANGED = 0x0020

WS_POPUP = 0x80000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
LWA_ALPHA = 0x00000002
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SW_MINIMIZE = 6
SW_SHOWMINNOACTIVE = 7
SW_RESTORE = 9

WM_PAINT = 0x000F
WM_ERASEBKGND = 0x0014
WM_NCHITTEST = 0x0084
HTTRANSPARENT = -1

HWND_MESSAGE = ctypes.c_void_p(-3)
HWND_TOP = ctypes.c_void_p(0)
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)

MONITOR_DEFAULTTONEAREST = 2
DWMWA_CLOAKED = 14
DWMWA_EXTENDED_FRAME_BOUNDS = 9
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

ERROR_ALREADY_EXISTS = 183


# ---------------------------------------------------------------- prototypes
user32.GetForegroundWindow.restype = wt.HWND
user32.GetForegroundWindow.argtypes = []

user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wt.BOOL

user32.SetWindowPos.argtypes = [
    wt.HWND, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT
]
user32.SetWindowPos.restype = wt.BOOL

user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wt.LONG

user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
user32.SetWindowLongW.restype = wt.LONG

user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND

user32.WindowFromPoint.argtypes = [POINT]
user32.WindowFromPoint.restype = wt.HWND

user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.GetWindow.restype = wt.HWND

user32.GetParent.argtypes = [wt.HWND]
user32.GetParent.restype = wt.HWND

user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

for _fn in ("IsWindow", "IsWindowVisible", "IsIconic", "IsZoomed"):
    getattr(user32, _fn).argtypes = [wt.HWND]
    getattr(user32, _fn).restype = wt.BOOL

user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD

user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = ctypes.c_void_p

user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wt.BOOL

user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wt.BOOL

user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL

user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL

user32.SetWinEventHook.argtypes = [
    wt.UINT, wt.UINT, ctypes.c_void_p, WINEVENTPROC, wt.DWORD, wt.DWORD, wt.UINT
]
user32.SetWinEventHook.restype = ctypes.c_void_p

user32.UnhookWinEvent.argtypes = [ctypes.c_void_p]
user32.UnhookWinEvent.restype = wt.BOOL

user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL

user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t

user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.KillTimer.restype = wt.BOOL

user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = ctypes.c_int

user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = LRESULT

user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wt.ATOM

user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, ctypes.c_void_p,
]
user32.CreateWindowExW.restype = wt.HWND

user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT

user32.DestroyWindow.argtypes = [wt.HWND]
user32.PostQuitMessage.argtypes = [ctypes.c_int]

user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL

user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL

user32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
user32.EnumWindows.restype = wt.BOOL

user32.GetDpiForWindow.argtypes = [wt.HWND]
user32.GetDpiForWindow.restype = wt.UINT

user32.GetWindowThreadProcessId.restype = wt.DWORD

kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE

kernel32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)
]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL

kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL

kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, wt.BYTE, wt.DWORD]
user32.SetLayeredWindowAttributes.restype = wt.BOOL

gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
gdi32.CreateRoundRectRgn.restype = wt.HRGN

user32.SetWindowRgn.argtypes = [wt.HWND, wt.HRGN, wt.BOOL]
user32.SetWindowRgn.restype = ctypes.c_int

user32.BeginPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wt.HDC

user32.EndPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wt.BOOL

user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(RECT), wt.HBRUSH]
user32.FillRect.restype = ctypes.c_int

user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(RECT)]
user32.GetClientRect.restype = wt.BOOL

user32.InvalidateRect.argtypes = [wt.HWND, ctypes.c_void_p, wt.BOOL]
user32.InvalidateRect.restype = wt.BOOL

gdi32.CreateSolidBrush.argtypes = [wt.DWORD]
gdi32.CreateSolidBrush.restype = wt.HBRUSH

gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteObject.restype = wt.BOOL

dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

user32.GetShellWindow.argtypes = []
user32.GetShellWindow.restype = wt.HWND

user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
user32.AttachThreadInput.restype = wt.BOOL

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wt.DWORD


# ---------------------------------------------------------------- helpers
def get_foreground():
    return user32.GetForegroundWindow() or 0


def get_rect(hwnd):
    r = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return (r.left, r.top, r.right, r.bottom)


def set_pos(hwnd, x, y):
    user32.SetWindowPos(hwnd, None, int(x), int(y), 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def set_topmost(hwnd, on):
    user32.SetWindowPos(
        hwnd,
        HWND_TOPMOST if on else HWND_NOTOPMOST,
        0, 0, 0, 0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )


def is_topmost(hwnd):
    return bool(user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)


def raise_window(hwnd):
    """Bring a window to the top of the z-order without activating it.

    A plain SetWindowPos(HWND_TOP) is not enough after "Show Desktop" (the
    shell's WorkerW stays above normal windows) and when another foreground
    window covers the revealed window.  Bouncing through HWND_TOPMOST and
    back to HWND_NOTOPMOST puts the window at the top of the normal band
    while keeping its pinned (topmost) state untouched.
    """
    if not hwnd or not user32.IsWindow(hwnd):
        return
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
    if is_topmost(hwnd):
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
        return
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
    user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)


def get_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def get_title(hwnd):
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def get_pid(hwnd):
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def get_process(hwnd):
    """Return (exe_name, exe_full_path) for the window's process."""
    pid = get_pid(hwnd)
    if not pid:
        return "", ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return "", ""
    try:
        size = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            full = buf.value
            name = full.rsplit("\\", 1)[-1]
            return name, full
    finally:
        kernel32.CloseHandle(h)
    return "", ""


def get_monitor_rect(hwnd):
    mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if not mon:
        return None
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return None
    r = mi.rcMonitor
    return (r.left, r.top, r.right, r.bottom)


def get_dpi(hwnd):
    try:
        dpi = user32.GetDpiForWindow(hwnd)
        return dpi or 96
    except Exception:
        return 96


def cursor_pos():
    p = POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return (p.x, p.y)


def window_from_point(x, y):
    """Top-level (root) window under a screen point, or 0."""
    try:
        h = user32.WindowFromPoint(POINT(int(x), int(y))) or 0
        if not h:
            return 0
        root = user32.GetAncestor(h, GA_ROOT)
        return root or h
    except Exception:
        return 0


def is_cloaked(hwnd):
    cloaked = ctypes.c_int(0)
    try:
        hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), 4)
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def get_visible_frame(hwnd):
    """Return the visible frame (DWM extended frame bounds) of a window.

    GetWindowRect includes the invisible DWM resize/shadow borders (about
    7px on left/right/bottom for a normal window), so it is larger than
    what the user actually sees.  Returns None when unavailable.
    """
    r = RECT()
    try:
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r), ctypes.sizeof(r)
        )
        if hr == 0 and r.right > r.left and r.bottom > r.top:
            return (r.left, r.top, r.right, r.bottom)
    except Exception:
        pass
    return None


def activate_window(hwnd):
    """Force a window to become the foreground window (works from background)."""
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    fg = user32.GetForegroundWindow() or 0
    if fg == hwnd:
        return True
    cur = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    if fg_tid and fg_tid != cur:
        attached = bool(user32.AttachThreadInput(cur, fg_tid, True))
    ok = bool(user32.SetForegroundWindow(hwnd))
    if attached:
        user32.AttachThreadInput(cur, fg_tid, False)
    return ok


def release_foreground(hwnd, fallback=0):
    """If hwnd is currently the foreground window, move activation elsewhere.

    Tries `fallback` first (the window the user was in before), otherwise
    hands focus back to the desktop shell.
    """
    if not hwnd or user32.GetForegroundWindow() != hwnd:
        return False
    if fallback and fallback != hwnd and user32.IsWindow(fallback):
        if activate_window(fallback):
            return True
    shell = user32.GetShellWindow()
    if shell:
        return activate_window(shell)
    return False


def point_in_rect(x, y, rect):
    return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]


def inflate(rect, d):
    return (rect[0] - d, rect[1] - d, rect[2] + d, rect[3] + d)


def enum_windows():
    """Return list of visible top-level window handles."""
    out = []

    def _cb(hwnd, lparam):
        out.append(hwnd)
        return True

    cb = WNDENUMPROC(_cb)
    user32.EnumWindows(cb, 0)
    return out


def colorref(hex_color, default=(245, 158, 11)):
    """'#RRGGBB' -> Win32 COLORREF (0x00BBGGRR)."""
    r, g, b = default
    try:
        t = (hex_color or "").strip().lstrip("#")
        if len(t) == 6:
            r, g, b = int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16)
    except Exception:
        pass
    return (r & 0xFF) | ((g & 0xFF) << 8) | ((b & 0xFF) << 16)


def register_popup_class(class_name, wndproc):
    """Register a plain popup window class (no background brush; painted by wndproc)."""
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.style = 0x0003  # CS_HREDRAW | CS_VREDRAW
    wc.lpfnWndProc = wndproc
    wc.hInstance = hinst
    wc.lpszClassName = class_name
    atom = user32.RegisterClassExW(ctypes.byref(wc))
    if not atom:
        err = ctypes.get_last_error()
        if err != 1410:
            return False
    return True


def create_popup_window(class_name, ex_style, title=""):
    hinst = kernel32.GetModuleHandleW(None)
    return user32.CreateWindowExW(
        ex_style, class_name, title, WS_POPUP, 0, 0, 0, 0, None, None, hinst, None
    )


def set_window_rect(hwnd, rect):
    """Restore position and size (no z-order / activation change)."""
    w = max(1, rect[2] - rect[0])
    h = max(1, rect[3] - rect[1])
    user32.SetWindowPos(hwnd, None, int(rect[0]), int(rect[1]), int(w), int(h), SWP_NOZORDER | SWP_NOACTIVATE)


def show_strip(hwnd, x, y, w, h, alpha, radius):
    hrgn = gdi32.CreateRoundRectRgn(0, 0, int(w) + 1, int(h) + 1, int(radius) * 2, int(radius) * 2)
    if hrgn:
        user32.SetWindowRgn(hwnd, hrgn, True)
    user32.SetLayeredWindowAttributes(hwnd, 0, max(0, min(255, int(alpha))), LWA_ALPHA)
    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
    user32.SetWindowPos(
        hwnd, HWND_TOPMOST, int(x), int(y), int(w), int(h),
        SWP_NOACTIVATE | SWP_SHOWWINDOW,
    )


def hide_window(hwnd):
    user32.ShowWindow(hwnd, SW_HIDE)


def register_message_window(class_name, title, wndproc):
    """Create a message-only window on the calling thread; returns (hwnd, hinstance)."""
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSEXW()
    wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
    wc.lpfnWndProc = wndproc
    wc.hInstance = hinst
    wc.lpszClassName = class_name
    atom = user32.RegisterClassExW(ctypes.byref(wc))
    if not atom:
        err = ctypes.get_last_error()
        if err != 1410:  # ERROR_CLASS_ALREADY_EXISTS
            return None, hinst
    hwnd = user32.CreateWindowExW(
        0, class_name, title, 0, 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None
    )
    return hwnd, hinst


# ---------------------------------------------------------------- window icon
# Used for "strip colour follows the app icon's dominant colour".
WM_GETICON = 0x007F
ICON_BIG = 1
ICON_SMALL = 0
ICON_SMALL2 = 2
GCLP_HICON = -14
GCLP_HICONSM = -34


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wt.BOOL),
        ("xHotspot", wt.DWORD),
        ("yHotspot", wt.DWORD),
        ("hbmMask", wt.HBITMAP),
        ("hbmColor", wt.HBITMAP),
    ]


class BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wt.LONG),
        ("bmWidth", wt.LONG),
        ("bmHeight", wt.LONG),
        ("bmWidthBytes", wt.LONG),
        ("bmPlanes", wt.WORD),
        ("bmBitsPixel", wt.WORD),
        ("bmBits", ctypes.c_void_p),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageW.restype = LRESULT
_GetClassLongPtr = getattr(user32, "GetClassLongPtrW", user32.GetClassLongW)
_GetClassLongPtr.argtypes = [wt.HWND, ctypes.c_int]
_GetClassLongPtr.restype = ctypes.c_void_p
user32.GetIconInfo.argtypes = [wt.HICON, ctypes.POINTER(ICONINFO)]
user32.GetIconInfo.restype = wt.BOOL
user32.DestroyIcon.argtypes = [wt.HICON]
user32.DestroyIcon.restype = wt.BOOL
shell32.ExtractIconExW.argtypes = [
    wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.HICON), ctypes.POINTER(wt.HICON), wt.UINT,
]
shell32.ExtractIconExW.restype = wt.UINT
user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.ReleaseDC.restype = ctypes.c_int
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.DeleteDC.restype = wt.BOOL
gdi32.GetObjectW.argtypes = [wt.HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
gdi32.GetObjectW.restype = ctypes.c_int
gdi32.GetDIBits.argtypes = [
    wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wt.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int


def _window_hicon(hwnd, exe_path=""):
    """Return (hicon, owned) for a window: WM_GETICON -> class icon -> exe icon."""
    for kind in (ICON_BIG, ICON_SMALL, ICON_SMALL2):
        try:
            h = user32.SendMessageW(hwnd, WM_GETICON, kind, 0)
        except Exception:
            h = 0
        if h:
            return h, False
    for idx in (GCLP_HICON, GCLP_HICONSM):
        try:
            h = _GetClassLongPtr(hwnd, idx)
        except Exception:
            h = 0
        if h:
            return h, False
    if exe_path:
        try:
            if os.path.isfile(exe_path):
                large = wt.HICON()
                small = wt.HICON()
                n = shell32.ExtractIconExW(exe_path, 0, ctypes.byref(large), ctypes.byref(small), 1)
                if n:
                    if large.value:
                        if small.value:
                            user32.DestroyIcon(small.value)
                        return large.value, True
                    if small.value:
                        return small.value, True
        except Exception:
            pass
    return 0, False


def window_icon_pixels(hwnd, exe_path="", size=32):
    """Extract a window's icon as (width, height, rgba_bytes).

    ``rgba_bytes`` has 4 bytes per pixel (R, G, B, A), row-major, top-down.
    Returns None when the window has no colour icon (e.g. only a monochrome one).
    """
    hicon, owned = _window_hicon(hwnd, exe_path)
    if not hicon:
        return None
    ii = ICONINFO()
    hdc = None
    mem = None
    try:
        if not user32.GetIconInfo(hicon, ctypes.byref(ii)):
            return None
        if not ii.hbmColor:
            return None  # monochrome icon (hbmMask only)
        bm = BITMAP()
        if not gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm)):
            return None
        w = int(bm.bmWidth) or int(size)
        h = abs(int(bm.bmHeight)) or int(size)
        if w <= 0 or h <= 0 or w > 256 or h > 256:
            w, h = int(size), int(size)
        hdc = user32.GetDC(0)
        mem = gdi32.CreateCompatibleDC(hdc)
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB
        buf = (ctypes.c_ubyte * (w * h * 4))()
        got = gdi32.GetDIBits(mem, ii.hbmColor, 0, h, ctypes.byref(buf), ctypes.byref(bmi), 0)
        if got <= 0:
            return None
        raw = bytes(buf)
        has_alpha = any(raw[i] for i in range(3, len(raw), 4))
        out = bytearray(w * h * 4)
        if has_alpha:
            for i in range(0, len(raw), 4):
                out[i] = raw[i + 2]      # R
                out[i + 1] = raw[i + 1]  # G
                out[i + 2] = raw[i]      # B
                out[i + 3] = raw[i + 3]  # A
        else:
            for i in range(0, len(raw), 4):
                out[i] = raw[i + 2]
                out[i + 1] = raw[i + 1]
                out[i + 2] = raw[i]
                out[i + 3] = 255
        return (w, h, bytes(out))
    except Exception:
        return None
    finally:
        try:
            if ii.hbmColor:
                gdi32.DeleteObject(ii.hbmColor)
            if ii.hbmMask:
                gdi32.DeleteObject(ii.hbmMask)
        except Exception:
            pass
        try:
            if mem:
                gdi32.DeleteDC(mem)
            if hdc:
                user32.ReleaseDC(0, hdc)
        except Exception:
            pass
        if owned and hicon:
            try:
                user32.DestroyIcon(hicon)
            except Exception:
                pass

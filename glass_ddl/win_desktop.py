"""Windows desktop-layer adaptation and HKCU boot auto-start helpers."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path
from typing import Optional

IS_WINDOWS = sys.platform == "win32"

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "GlassDDL"

if IS_WINDOWS:
    from ctypes import wintypes
    import winreg

    _user32 = ctypes.windll.user32

    GWL_EXSTYLE = -20
    GWLP_HWNDPARENT = -8

    WS_EX_TOOLWINDOW = 0x00000080
    WS_EX_APPWINDOW = 0x00040000

    HWND_TOP = 0
    HWND_BOTTOM = 1
    HWND_TOPMOST = -1
    HWND_NOTOPMOST = -2

    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOACTIVATE = 0x0010
    SWP_FRAMECHANGED = 0x0020

    WM_WINDOWPOSCHANGING = 0x0046

    if ctypes.sizeof(ctypes.c_void_p) == 8:
        _LONG_PTR = ctypes.c_longlong
        _GetWindowLongPtr = _user32.GetWindowLongPtrW
        _SetWindowLongPtr = _user32.SetWindowLongPtrW
    else:
        _LONG_PTR = ctypes.c_long
        _GetWindowLongPtr = _user32.GetWindowLongW
        _SetWindowLongPtr = _user32.SetWindowLongW

    _GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLongPtr.restype = _LONG_PTR

    _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, _LONG_PTR]
    _SetWindowLongPtr.restype = _LONG_PTR

    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL

    _user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    _user32.FindWindowW.restype = wintypes.HWND

    _user32.FindWindowExW.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
    ]
    _user32.FindWindowExW.restype = wintypes.HWND

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL

    class _MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt", wintypes.POINT),
        ]

    class _WINDOWPOS(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("hwndInsertAfter", wintypes.HWND),
            ("x", ctypes.c_int),
            ("y", ctypes.c_int),
            ("cx", ctypes.c_int),
            ("cy", ctypes.c_int),
            ("flags", ctypes.c_uint),
        ]


def find_desktop_host_hwnd() -> int:
    """Locate the Windows desktop host window (Progman or WorkerW holding SHELLDLL_DefView)."""
    if not IS_WINDOWS:
        return 0
    progman = int(_user32.FindWindowW("Progman", None) or 0)
    if progman and _user32.FindWindowExW(progman, 0, "SHELLDLL_DefView", None):
        return progman

    found = [0]

    @_WNDENUMPROC
    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if _user32.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None):
            found[0] = int(hwnd)
            return False
        return True

    _user32.EnumWindows(_enum_cb, 0)
    return found[0] or progman


def apply_window_layer(hwnd: int, pinned_on_top: bool) -> None:
    """Apply desktop-only (owned by desktop, bottom Z-order) or always-on-top layer."""
    if not IS_WINDOWS or not hwnd:
        return

    ex_style = int(_GetWindowLongPtr(hwnd, GWL_EXSTYLE))
    new_ex_style = (ex_style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
    if new_ex_style != ex_style:
        _SetWindowLongPtr(hwnd, GWL_EXSTYLE, new_ex_style)

    if pinned_on_top:
        _SetWindowLongPtr(hwnd, GWLP_HWNDPARENT, 0)
        _user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
    else:
        host_hwnd = find_desktop_host_hwnd()
        _SetWindowLongPtr(hwnd, GWLP_HWNDPARENT, host_hwnd)
        _user32.SetWindowPos(
            hwnd,
            HWND_BOTTOM,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )


def enforce_bottom_on_pos_changing(msg_ptr: int) -> bool:
    """Keep a desktop-pinned widget at HWND_BOTTOM on WM_WINDOWPOSCHANGING."""
    if not IS_WINDOWS or not msg_ptr:
        return False
    msg = ctypes.cast(msg_ptr, ctypes.POINTER(_MSG)).contents
    if msg.message == WM_WINDOWPOSCHANGING and msg.lParam:
        wp = ctypes.cast(msg.lParam, ctypes.POINTER(_WINDOWPOS)).contents
        wp.hwndInsertAfter = HWND_BOTTOM
    return False


def bring_popup_to_top(hwnd: int) -> None:
    """Ensure calendar/combo popups appear above desktop-pinned widgets."""
    if not IS_WINDOWS or not hwnd:
        return
    _user32.SetWindowPos(
        hwnd,
        HWND_TOPMOST,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
    )


def get_autostart_command(target_exe: Optional[Path] = None) -> str:
    """Build the command string registered under HKCU Run."""
    if target_exe is not None:
        return f'"{Path(target_exe).resolve()}"'
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    py_exe = Path(sys.executable).resolve()
    pythonw = py_exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else py_exe
    return f'"{runner}" -m glass_ddl'


def get_autostart_registered_command() -> Optional[str]:
    """Return the currently registered GlassDDL auto-start command, or None."""
    if not IS_WINDOWS:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, APP_VALUE_NAME)
            return str(value)
    except OSError:
        return None


def is_autostart_enabled() -> bool:
    """Return True if GlassDDL is registered in HKCU Run."""
    return get_autostart_registered_command() is not None


def set_autostart(enabled: bool, target_exe: Optional[Path] = None) -> Optional[str]:
    """Enable or disable Windows boot auto-start in HKCU Run."""
    if not IS_WINDOWS:
        return None
    if enabled:
        cmd = get_autostart_command(target_exe)
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY_PATH,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, APP_VALUE_NAME, 0, winreg.REG_SZ, cmd)
        return cmd

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY_PATH,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.DeleteValue(key, APP_VALUE_NAME)
    except FileNotFoundError:
        pass
    return None

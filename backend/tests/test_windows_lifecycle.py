"""Exercise the real Win32 notification icon without driving the desktop."""

import ctypes as ct
from ctypes import wintypes as wt
import os
import threading

import pytest

from colabconnect.windows_lifecycle import CloseWindow, ICON_ID, OPEN_COMMAND, QUIT_COMMAND, WM_TRAY


def test_tray_bootstrap_error_releases_startup_waiter(monkeypatch):
    tray = CloseWindow(lambda: True)
    error = OSError("Win32 DLL could not load")
    def fail():
        raise error
    monkeypatch.setattr(tray, "_run", fail)
    tray._run_guarded()
    assert tray.ready.is_set()
    assert tray.error is error


@pytest.mark.skipif(os.name != "nt", reason="Windows startup path")
def test_tray_timeout_cancels_late_initialization(monkeypatch):
    tray = CloseWindow(lambda: True)
    late_icon = threading.Event()
    def delayed_start():
        if not tray._stopping.wait(1):
            late_icon.set()
    monkeypatch.setattr(tray, "_run", delayed_start)
    monkeypatch.setattr(tray.ready, "wait", lambda timeout: False)
    try:
        with pytest.raises(RuntimeError, match="initialization timed out"):
            tray.__enter__()
        assert tray._stopping.is_set()
        assert not tray.thread.is_alive()
        assert not late_icon.is_set()
    finally:
        tray._stopping.set()
        if tray.thread:
            tray.thread.join(2)


@pytest.mark.skipif(os.name != "nt", reason="Native Windows notification icon")
def test_notification_icon_open_quit_and_cleanup():
    user32 = ct.WinDLL("user32")
    user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
    user32.FindWindowW.restype = wt.HWND
    if not user32.FindWindowW("Shell_TrayWnd", None):
        pytest.skip("An Explorer notification area is required")
    user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.IsWindow.argtypes = [wt.HWND]

    class Identifier(ct.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT), ("guidItem", ct.c_byte * 16)]

    shell32 = ct.WinDLL("shell32")
    shell32.Shell_NotifyIconGetRect.argtypes = [ct.POINTER(Identifier), ct.POINTER(wt.RECT)]
    shell32.Shell_NotifyIconGetRect.restype = ct.c_long
    opened = threading.Event()
    closed = threading.Event()

    def refuse_close():
        closed.set()
        return False

    with CloseWindow(refuse_close, opened.set) as tray:
        hwnd = tray.hwnd
        identifier = Identifier(cbSize=ct.sizeof(Identifier), hWnd=hwnd, uID=ICON_ID)
        rectangle = wt.RECT()
        assert shell32.Shell_NotifyIconGetRect(ct.byref(identifier), ct.byref(rectangle)) == 0
        user32.SendMessageW(hwnd, 0x111, OPEN_COMMAND, 0)
        assert opened.wait(1)
        opened.clear()
        user32.SendMessageW(hwnd, WM_TRAY, 0, (ICON_ID << 16) | 0x401)  # keyboard activation
        assert opened.wait(1)
        user32.SendMessageW(hwnd, 0x111, QUIT_COMMAND, 0)
        assert closed.wait(1)
        assert user32.IsWindow(hwnd)  # a refused close leaves the application reachable
        closed.clear()
        user32.SendMessageW(hwnd, 0x10, 0, 0)  # updater compatibility
        assert closed.wait(1)
        opened.clear()
        closed.clear()
        tray.set_closing()
        user32.SendMessageW(hwnd, 0x111, OPEN_COMMAND, 0)
        user32.SendMessageW(hwnd, 0x111, QUIT_COMMAND, 0)
        user32.SendMessageW(hwnd, 0x10, 0, 0)
        assert not opened.is_set() and not closed.is_set()
    assert not tray.thread.is_alive()
    assert not user32.IsWindow(hwnd)
    assert shell32.Shell_NotifyIconGetRect(ct.byref(identifier), ct.byref(rectangle)) != 0

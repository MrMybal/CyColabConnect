"""Windows notification icon and normal, save-aware application shutdown."""

from __future__ import annotations

import os
import logging
import queue
import threading
from collections.abc import Callable
from pathlib import Path

from . import __version__

WM_STOP = 0x8001
WM_TRAY = 0x8002
WM_NOTIFY = 0x8003
WM_STATUS = 0x8004
OPEN_COMMAND = 1001
QUIT_COMMAND = 1002
ICON_ID = 1
INITIALIZATION_TIMEOUT_SECONDS = 30


class CloseWindow:
    def __init__(self, on_close: Callable[[], bool], on_open: Callable[[], None] | None = None) -> None:
        self.on_close = on_close
        self.on_open = on_open
        self.hwnd = None
        self.thread = None
        self.ready = threading.Event()
        self.error: Exception | None = None
        self._notifications: queue.SimpleQueue[str] = queue.SimpleQueue()
        self.closing = threading.Event()
        self._stopping = threading.Event()

    def set_closing(self) -> None:
        self.closing.set()
        if self.hwnd:
            import ctypes
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(self.hwnd), WM_STATUS, 0, 0)

    def __enter__(self):
        if os.name == "nt":
            self.thread = threading.Thread(target=self._run_guarded, daemon=True, name="windows-tray")
            self.thread.start()
            if not self.ready.wait(INITIALIZATION_TIMEOUT_SECONDS):
                self.__exit__()
                raise RuntimeError("Windows notification icon initialization timed out")
            if self.error:
                self.__exit__()
                raise self.error
        return self

    def __exit__(self, *_):
        self._stopping.set()
        if self.hwnd:
            import ctypes
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(self.hwnd), WM_STOP, 0, 0)
        if self.thread:
            self.thread.join(timeout=3)

    def _run_guarded(self):
        # DLL loading and Win32 declarations can fail before _run's window
        # cleanup block. Release the startup waiter with the original error.
        try:
            self._run()
        except Exception as exc:
            self.error = exc
        finally:
            self.ready.set()

    def notify(self, message: str) -> None:
        """Report a refused close even when the browser is no longer open."""
        if self.hwnd:
            import ctypes
            self._notifications.put(message)
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(self.hwnd), WM_NOTIFY, 0, 0)

    def _run(self):
        import ctypes as ct
        from ctypes import wintypes as wt

        user32 = ct.WinDLL("user32", use_last_error=True)
        kernel32 = ct.WinDLL("kernel32", use_last_error=True)
        shell32 = ct.WinDLL("shell32", use_last_error=True)
        wndproc_type = ct.WINFUNCTYPE(ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class WindowClass(ct.Structure):
            _fields_ = [("style", wt.UINT), ("lpfnWndProc", wndproc_type), ("cbClsExtra", ct.c_int),
                        ("cbWndExtra", ct.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]

        class NotifyIconData(ct.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("hWnd", wt.HWND), ("uID", wt.UINT),
                        ("uFlags", wt.UINT), ("uCallbackMessage", wt.UINT), ("hIcon", wt.HICON),
                        ("szTip", wt.WCHAR * 128), ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD),
                        ("szInfo", wt.WCHAR * 256), ("uVersion", wt.UINT),
                        ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                        ("guidItem", ct.c_byte * 16), ("hBalloonIcon", wt.HICON)]

        user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        user32.DefWindowProcW.restype = ct.c_ssize_t
        user32.CreateWindowExW.restype = wt.HWND
        user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                          ct.c_int, ct.c_int, ct.c_int, ct.c_int,
                                          wt.HWND, wt.HMENU, wt.HINSTANCE, ct.c_void_p]
        user32.RegisterClassW.argtypes = [ct.POINTER(WindowClass)]
        user32.UnregisterClassW.argtypes = [wt.LPCWSTR, wt.HINSTANCE]
        user32.DestroyWindow.argtypes = [wt.HWND]
        user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ct.c_int, ct.c_int, wt.UINT]
        user32.LoadImageW.restype = wt.HANDLE
        user32.DestroyIcon.argtypes = [wt.HICON]
        user32.CreatePopupMenu.restype = wt.HMENU
        user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ct.c_size_t, wt.LPCWSTR]
        user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ct.c_int, ct.c_int, ct.c_int, wt.HWND, ct.c_void_p]
        user32.TrackPopupMenu.restype = wt.UINT
        user32.SetForegroundWindow.argtypes = [wt.HWND]
        user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        user32.DestroyMenu.argtypes = [wt.HMENU]
        user32.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
        shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ct.POINTER(NotifyIconData)]
        shell32.Shell_NotifyIconW.restype = wt.BOOL
        kernel32.GetModuleHandleW.restype = wt.HMODULE

        taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
        icon = None
        registered = False
        added = False
        data = NotifyIconData(cbSize=ct.sizeof(NotifyIconData), uID=ICON_ID)

        def tooltip():
            state = "Fermeture en cours…" if self.closing.is_set() else "En cours d’exécution"
            return f"CyColabConnect {__version__} — {state}"

        def add_icon():
            nonlocal added
            data.uFlags = 0x01 | 0x02 | 0x04 | 0x80  # message, icon, tooltip, show tooltip
            data.szTip = tooltip()
            if not shell32.Shell_NotifyIconW(0, ct.byref(data)):  # NIM_ADD
                raise RuntimeError("Impossible d’ajouter l’icône CyColabConnect à la zone de notification.")
            added = True
            data.uVersion = 4
            if not shell32.Shell_NotifyIconW(4, ct.byref(data)):  # NIM_SETVERSION
                raise RuntimeError("Impossible d’initialiser le menu de l’icône CyColabConnect.")

        def command(identifier):
            if self.closing.is_set():
                return
            if identifier == OPEN_COMMAND and self.on_open:
                self.on_open()
            elif identifier == QUIT_COMMAND:
                self.on_close()

        def show_menu(hwnd):
            menu = user32.CreatePopupMenu()
            if not menu:
                raise ct.WinError(ct.get_last_error())
            try:
                user32.AppendMenuW(menu, 0x02, 0, tooltip())
                user32.AppendMenuW(menu, 0x800, 0, None)  # separator
                disabled = 0x02 if self.closing.is_set() else 0
                user32.AppendMenuW(menu, disabled, OPEN_COMMAND, "Ouvrir CyColabConnect")
                user32.AppendMenuW(menu, disabled, QUIT_COMMAND, "Quitter")
                position = wt.POINT()
                user32.GetCursorPos(ct.byref(position))
                user32.SetForegroundWindow(hwnd)
                selected = user32.TrackPopupMenu(menu, 0x100 | 0x02, position.x, position.y, 0, hwnd, None)
                user32.PostMessageW(hwnd, 0, 0, 0)
                shell32.Shell_NotifyIconW(3, ct.byref(data))  # restore notification-area focus
                command(selected)
            finally:
                user32.DestroyMenu(menu)

        @wndproc_type
        def wndproc(hwnd, message, wparam, lparam):
            try:
                if message == 0x10:  # CyInstaller WM_CLOSE uses the same save-aware path as Quit.
                    if not self.closing.is_set():
                        self.on_close()
                    return 0
                if message == WM_STOP:
                    user32.DestroyWindow(hwnd)
                    user32.PostQuitMessage(0)
                    return 0
                if message == 0x111:  # WM_COMMAND
                    command(wparam & 0xFFFF)
                    return 0
                if message == WM_TRAY and (lparam >> 16) & 0xFFFF == ICON_ID:
                    event = lparam & 0xFFFF
                    if event in (0x400, 0x401):  # NIN_SELECT / NIN_KEYSELECT, mouse and keyboard
                        command(OPEN_COMMAND)
                    elif event == 0x7B:  # WM_CONTEXTMENU, mouse or keyboard
                        show_menu(hwnd)
                    return 0
                if message == WM_NOTIFY:
                    while not self._notifications.empty():
                        data.uFlags = 0x10 | 0x40  # balloon, realtime (never show stale notices)
                        data.szInfoTitle = "CyColabConnect — Fermeture annulée"
                        data.szInfo = self._notifications.get()[:255]
                        data.dwInfoFlags = 0x02 | 0x80  # warning, respect quiet time
                        shell32.Shell_NotifyIconW(1, ct.byref(data))
                    return 0
                if message == WM_STATUS:
                    data.uFlags = 0x04 | 0x80
                    data.szTip = tooltip()
                    shell32.Shell_NotifyIconW(1, ct.byref(data))
                    return 0
                if taskbar_created and message == taskbar_created:
                    add_icon()  # Explorer can restart while the server keeps running.
                    return 0
            except Exception:
                logging.getLogger(__name__).exception("Windows notification icon callback failed")
            return user32.DefWindowProcW(hwnd, message, wparam, lparam)

        try:
            if self._stopping.is_set():
                return
            instance = kernel32.GetModuleHandleW(None)
            name = f"CyColabConnectLifecycle-{os.getpid()}"
            window_class = WindowClass(lpfnWndProc=wndproc, hInstance=instance, lpszClassName=name)
            if not user32.RegisterClassW(ct.byref(window_class)):
                raise ct.WinError(ct.get_last_error())
            registered = True
            self.hwnd = user32.CreateWindowExW(0, name, "CyColabConnect", 0, 0, 0, 0, 0, None, None, instance, None)
            if not self.hwnd:
                raise ct.WinError(ct.get_last_error())
            icon = user32.LoadImageW(None, str(Path(__file__).with_name("assets") / "app.ico"),
                                    1, user32.GetSystemMetrics(49), user32.GetSystemMetrics(50), 0x10)
            if not icon:
                raise ct.WinError(ct.get_last_error())
            if self._stopping.is_set():
                return
            data.hWnd, data.hIcon, data.uCallbackMessage = self.hwnd, icon, WM_TRAY
            add_icon()
            self.ready.set()
            if self._stopping.is_set():
                return
            message = wt.MSG()
            while user32.GetMessageW(ct.byref(message), None, 0, 0) > 0:
                user32.TranslateMessage(ct.byref(message))
                user32.DispatchMessageW(ct.byref(message))
        except Exception as exc:
            self.error = exc
            self.ready.set()
        finally:
            if added:
                shell32.Shell_NotifyIconW(2, ct.byref(data))
            if self.hwnd:
                user32.DestroyWindow(self.hwnd)
                self.hwnd = None
            if icon:
                user32.DestroyIcon(icon)
            if registered:
                user32.UnregisterClassW(name, instance)

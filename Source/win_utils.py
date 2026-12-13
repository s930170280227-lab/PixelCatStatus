"""Windows-specific utilities: DPI awareness, AppUserModelID, startup registry, and native file drag-and-drop."""
import ctypes
import sys
from pathlib import Path

APP_NAME = 'PixelCatStatus'
APP_USER_MODEL_ID = 'PixelCatStatus.Desktop'


def enable_dpi_awareness():
    """Enable crisp high-DPI rendering on Windows before creating Tk windows."""
    if sys.platform != 'win32':
        return
    try:
        shcore = ctypes.windll.shcore
        # PROCESS_SYSTEM_DPI_AWARE = 1 (scales cleanly with Tk without fractional widget clipping)
        shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def set_windows_app_id(app_id: str = APP_USER_MODEL_ID):
    """Set a stable taskbar identity before creating any Tk window."""
    if sys.platform != 'win32':
        return
    try:
        setter = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
        setter.argtypes = [ctypes.c_wchar_p]
        setter.restype = ctypes.c_long
        setter(app_id)
    except Exception:
        pass


def startup_command():
    """Return quoted executable path when frozen as EXE, else None."""
    if not getattr(sys, 'frozen', False):
        return None
    return '"' + str(Path(sys.executable).resolve()) + '"'


def is_startup_enabled(app_name: str = APP_NAME) -> bool:
    """Check HKCU Run key using read-only access."""
    if sys.platform != 'win32':
        return False
    cmd = startup_command()
    if cmd is None:
        return False
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Run',
            0,
            winreg.KEY_READ,
        ) as key:
            value, _ = winreg.QueryValueEx(key, app_name)
            return value == cmd
    except (OSError, ImportError):
        return False


def toggle_startup(app_name: str = APP_NAME) -> tuple[bool, str]:
    """Toggle Windows HKCU Run entry. Returns (success, user_message)."""
    cmd = startup_command()
    if sys.platform != 'win32' or not cmd:
        return False, '開機自啟需使用已打包的 EXE'
    try:
        import winreg
        currently_enabled = is_startup_enabled(app_name)
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Run',
            0,
            winreg.KEY_READ | winreg.KEY_WRITE,
        ) as key:
            if currently_enabled:
                try:
                    winreg.DeleteValue(key, app_name)
                except FileNotFoundError:
                    pass
                return True, '已取消開機自動啟動'
            winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, cmd)
            return True, '已啟用開機自動啟動'
    except OSError as exc:
        return False, '修改開機自啟失敗：' + str(exc)[:80]


def acquire_single_instance(mutex_name: str = 'Local\\PixelCatStatus_SingleInstance'):
    """Create a named Win32 mutex. Returns handle if primary instance, or None if already running."""
    if sys.platform != 'win32':
        return object()
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.GetLastError.restype = ctypes.c_ulong
        handle = kernel32.CreateMutexW(None, False, mutex_name)
        if not handle:
            return object()
        error_already_exists = 183
        if kernel32.GetLastError() == error_already_exists:
            kernel32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        return object()


def release_single_instance(handle):
    """Release the single-instance mutex handle on exit."""
    if sys.platform != 'win32' or not isinstance(handle, int):
        return
    try:
        ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        pass


def enable_file_drop(widget, callback):
    """Enable native Windows Explorer drag-and-drop (WM_DROPFILES) on a Tkinter widget.

    Zero external dependencies. Silently no-ops on non-Windows platforms.
    """
    if sys.platform != 'win32':
        return False
    try:
        from ctypes import wintypes

        LRESULT = ctypes.c_ssize_t
        WPARAM = ctypes.c_size_t
        LPARAM = ctypes.c_ssize_t
        LONG_PTR = ctypes.c_ssize_t
        GWLP_WNDPROC = -4
        WM_DROPFILES = 0x0233
        WM_DESTROY = 0x0002

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32

        is_64 = ctypes.sizeof(ctypes.c_void_p) == 8
        set_wnd_proc = user32.SetWindowLongPtrW if is_64 else user32.SetWindowLongW
        set_wnd_proc.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
        set_wnd_proc.restype = LONG_PTR

        user32.CallWindowProcW.argtypes = [LONG_PTR, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
        user32.CallWindowProcW.restype = LRESULT

        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragAcceptFiles.restype = None

        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT

        shell32.DragFinish.argtypes = [wintypes.HANDLE]
        shell32.DragFinish.restype = None

        WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

        widget.update_idletasks()
        hwnd = widget.winfo_id()
        if not hwnd:
            return False

        # Subclass the top-level or target widget window safely.
        shell32.DragAcceptFiles(hwnd, True)
        state = {'old_proc': None, 'unhooked': False}

        def _wnd_proc(h, msg, wparam, lparam):
            if msg == WM_DROPFILES:
                hdrop = wintypes.HANDLE(wparam)
                paths = []
                try:
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    for idx in range(count):
                        length = shell32.DragQueryFileW(hdrop, idx, None, 0)
                        buf = ctypes.create_unicode_buffer(length + 1)
                        shell32.DragQueryFileW(hdrop, idx, buf, length + 1)
                        if buf.value:
                            paths.append(buf.value)
                finally:
                    shell32.DragFinish(hdrop)
                if paths:
                    widget.after(0, lambda p=paths: callback(p))
                return 0
            if msg == WM_DESTROY and not state['unhooked']:
                state['unhooked'] = True
                try:
                    set_wnd_proc(h, GWLP_WNDPROC, state['old_proc'])
                except Exception:
                    pass
            return user32.CallWindowProcW(state['old_proc'], h, msg, wparam, lparam)

        new_proc = WNDPROC(_wnd_proc)
        new_proc_ptr = ctypes.cast(new_proc, ctypes.c_void_p).value
        old_proc = set_wnd_proc(hwnd, GWLP_WNDPROC, new_proc_ptr)
        state['old_proc'] = old_proc
        widget._win_dnd_hook = (new_proc, state)
        return True
    except Exception:
        return False

import ctypes
import logging
import string
import threading
from ctypes import wintypes
from typing import Callable, Optional, Tuple

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000
HOTKEY_ID = 0xA17D

_MODIFIERS = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "cmd": MOD_WIN,
}

_SPECIAL_KEYS = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
}
for index in range(1, 25):
    _SPECIAL_KEYS[f"f{index}"] = 0x70 + index - 1


class HotkeyError(ValueError):
    pass


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


def parse_hotkey(hotkey: str) -> Tuple[int, int]:
    tokens = [token.strip().lower() for token in hotkey.replace(" ", "").split("+") if token.strip()]
    if len(tokens) < 2:
        raise HotkeyError("快捷键至少需要一个修饰键和一个按键，例如 alt+d")

    modifiers = 0
    key_vk: Optional[int] = None
    for token in tokens:
        if token in _MODIFIERS:
            modifiers |= _MODIFIERS[token]
            continue
        if key_vk is not None:
            raise HotkeyError("快捷键只能包含一个普通按键")
        key_vk = _parse_key(token)

    if modifiers == 0 or key_vk is None:
        raise HotkeyError("快捷键至少需要一个修饰键和一个按键，例如 alt+d")
    return modifiers | MOD_NOREPEAT, key_vk


def _parse_key(key: str) -> int:
    if key in _SPECIAL_KEYS:
        return _SPECIAL_KEYS[key]
    if len(key) == 1 and key in string.ascii_letters + string.digits:
        return ord(key.upper())
    raise HotkeyError(f"不支持的按键：{key}")


class GlobalHotkey:
    def __init__(self, callback: Callable[[], None], on_error: Optional[Callable[[str], None]] = None):
        self.callback = callback
        self.on_error = on_error
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._ready = threading.Event()
        self._lock = threading.Lock()

    def update(self, hotkey: str, enabled: bool) -> None:
        self.stop()
        if not enabled:
            return
        modifiers, key_vk = parse_hotkey(hotkey)
        self._ready.clear()
        self._thread = threading.Thread(
            target=self._message_loop,
            args=(modifiers, key_vk),
            daemon=True,
        )
        self._thread.start()
        self._ready.wait(timeout=0.5)

    def stop(self) -> None:
        thread = self._thread
        if not thread:
            return
        self._ready.wait(timeout=0.2)
        thread_id = self._thread_id
        if thread_id:
            _user32.PostThreadMessageW(thread_id, WM_QUIT, 0, 0)
        thread.join(timeout=1)
        self._thread = None
        self._thread_id = None
        self._ready.clear()

    def _message_loop(self, modifiers: int, key_vk: int) -> None:
        thread_id = _kernel32.GetCurrentThreadId()
        with self._lock:
            self._thread_id = thread_id

        msg = MSG()
        _user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
        registered = bool(_user32.RegisterHotKey(None, HOTKEY_ID, modifiers, key_vk))
        self._ready.set()
        if not registered:
            error_code = ctypes.get_last_error()
            self._notify_error(f"截图翻译快捷键注册失败，可能已被占用（错误码 {error_code}）")
            return

        try:
            while True:
                result = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0:
                    break
                if result == -1:
                    error_code = ctypes.get_last_error()
                    self._notify_error(f"截图翻译快捷键监听失败（错误码 {error_code}）")
                    break
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    try:
                        self.callback()
                    except Exception as exc:
                        logging.warning("执行全局快捷键回调失败: %s", exc)
        finally:
            _user32.UnregisterHotKey(None, HOTKEY_ID)

    def _notify_error(self, message: str) -> None:
        logging.warning(message)
        if self.on_error:
            self.on_error(message)
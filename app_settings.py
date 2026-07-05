import json
import os
from dataclasses import asdict, dataclass
from typing import Optional

APP_DIR_NAME = "AI翻译助手"
DEFAULT_SCREEN_TRANSLATE_HOTKEY = "alt+d"
SCREEN_TRANSLATE_FONT_OFFSET_MIN = -8
SCREEN_TRANSLATE_FONT_OFFSET_MAX = 32
DEFAULT_SCREEN_TRANSLATE_FONT_SIZE_OFFSET = 4


@dataclass
class AppSettings:
    screen_translate_enabled: bool = True
    screen_translate_hotkey: str = DEFAULT_SCREEN_TRANSLATE_HOTKEY
    screen_translate_font_size_offset: int = DEFAULT_SCREEN_TRANSLATE_FONT_SIZE_OFFSET


def settings_path() -> str:
    base_dir = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base_dir, APP_DIR_NAME, "settings.json")


def _coerce_font_size_offset(value) -> int:
    try:
        offset = int(value)
    except (TypeError, ValueError):
        return DEFAULT_SCREEN_TRANSLATE_FONT_SIZE_OFFSET
    return max(SCREEN_TRANSLATE_FONT_OFFSET_MIN, min(SCREEN_TRANSLATE_FONT_OFFSET_MAX, offset))


def load_settings(path: Optional[str] = None) -> AppSettings:
    target_path = path or settings_path()
    try:
        with open(target_path, "r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError):
        return AppSettings()

    hotkey = str(data.get("screen_translate_hotkey") or DEFAULT_SCREEN_TRANSLATE_HOTKEY).strip()
    return AppSettings(
        screen_translate_enabled=bool(data.get("screen_translate_enabled", True)),
        screen_translate_hotkey=hotkey or DEFAULT_SCREEN_TRANSLATE_HOTKEY,
        screen_translate_font_size_offset=_coerce_font_size_offset(
            data.get("screen_translate_font_size_offset", DEFAULT_SCREEN_TRANSLATE_FONT_SIZE_OFFSET)
        ),
    )


def save_settings(settings: AppSettings, path: Optional[str] = None) -> None:
    target_path = path or settings_path()
    target_dir = os.path.dirname(target_path)
    if target_dir:
        os.makedirs(target_dir, exist_ok=True)
    temp_path = f"{target_path}.tmp"
    with open(temp_path, "w", encoding="utf-8") as file:
        json.dump(asdict(settings), file, ensure_ascii=False, indent=2)
    os.replace(temp_path, target_path)
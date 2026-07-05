import ctypes
import logging
import threading
import uuid
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import tkinter as tk

BBox = Tuple[int, int, int, int]
MAX_TRANSLATION_WORKERS = 4


@dataclass
class CapturedScreen:
    image: Any
    left: int
    top: int
    width: int
    height: int


@dataclass
class TextBlock:
    text: str
    screen_bbox: BBox
    canvas_bbox: BBox
    confidence: float
    translation: str = ""


@dataclass
class RenderItem:
    text: str
    x: int
    y: int
    width: int
    font_size: int
    background_bbox: BBox


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class ScreenTranslator:
    def __init__(
        self,
        root: tk.Tk,
        translate_func: Callable[..., str],
        context_provider: Callable[[], Dict[str, Any]],
        status_callback: Callable[[str, bool, bool], None],
    ):
        self.root = root
        self.translate_func = translate_func
        self.context_provider = context_provider
        self.status_callback = status_callback
        self._ocr_engine: Optional[Any] = None
        self._ocr_lock = threading.Lock()
        self._session_id: Optional[str] = None
        self._screen: Optional[CapturedScreen] = None
        self._window: Optional[tk.Toplevel] = None
        self._canvas: Optional[tk.Canvas] = None
        self._photo: Optional[Any] = None
        self._patch_photos: List[Any] = []
        self._drag_start: Optional[Tuple[int, int]] = None
        self._selection_id: Optional[int] = None
        self._status_id: Optional[int] = None
        self._busy = False

    def start(self) -> None:
        if self._window is not None:
            self._close()
            return

        try:
            screen = self._capture_screen()
        except Exception as exc:
            logging.exception("截图失败")
            self._emit_status(f"截图失败：{exc}", has_error=True)
            return

        self._screen = screen
        self._session_id = uuid.uuid4().hex
        self._patch_photos = []
        self._busy = False
        self._open_overlay(screen)
        self._emit_status("截图翻译：拖动选择要翻译的区域，按 Esc 退出")

    def close(self) -> None:
        self._close()

    def _capture_screen(self) -> CapturedScreen:
        from mss import MSS
        from PIL import Image

        with MSS() as sct:
            monitor = sct.monitors[0]
            raw = sct.grab(monitor)
            image = Image.frombytes("RGB", raw.size, raw.rgb)
            return CapturedScreen(
                image=image,
                left=int(monitor["left"]),
                top=int(monitor["top"]),
                width=int(monitor["width"]),
                height=int(monitor["height"]),
            )

    def _open_overlay(self, screen: CapturedScreen) -> None:
        from PIL import ImageTk

        window = tk.Toplevel(self.root)
        window.withdraw()
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.geometry(f"{screen.width}x{screen.height}{screen.left:+d}{screen.top:+d}")
        window.configure(bg="#000000")

        canvas = tk.Canvas(window, width=screen.width, height=screen.height, highlightthickness=0, cursor="crosshair")
        canvas.pack(fill=tk.BOTH, expand=True)

        self._photo = ImageTk.PhotoImage(screen.image)
        canvas.create_image(0, 0, image=self._photo, anchor="nw", tags=("base",))
        canvas.create_rectangle(0, 0, screen.width, screen.height, fill="#000000", outline="", stipple="gray50", tags=("mask",))
        self._status_id = canvas.create_text(
            screen.width // 2,
            42,
            text="拖动选择翻译区域，Esc 退出",
            fill="#ffffff",
            font=("Microsoft YaHei UI", 18, "bold"),
            tags=("status",),
        )
        self._raise_overlay_ui()

        window.bind("<Escape>", lambda _event: self._close())
        canvas.bind("<ButtonPress-1>", self._on_mouse_down)
        canvas.bind("<B1-Motion>", self._on_mouse_move)
        canvas.bind("<ButtonRelease-1>", self._on_mouse_up)

        self._window = window
        self._canvas = canvas
        self._raise_overlay_ui()
        window.deiconify()
        window.lift()
        window.focus_force()
        try:
            window.grab_set()
        except tk.TclError:
            pass

    def _on_mouse_down(self, event: tk.Event) -> None:
        if self._busy or not self._screen or not self._canvas:
            return
        self._drag_start = self._clamp_point(event.x, event.y)
        if self._selection_id:
            self._canvas.delete(self._selection_id)
            self._selection_id = None
        self._raise_overlay_ui()

    def _on_mouse_move(self, event: tk.Event) -> None:
        if self._busy or not self._drag_start or not self._canvas:
            return
        x1, y1 = self._drag_start
        x2, y2 = self._clamp_point(event.x, event.y)
        bbox = _normalize_bbox((x1, y1, x2, y2))
        if self._selection_id:
            self._canvas.coords(self._selection_id, *bbox)
        else:
            self._selection_id = self._canvas.create_rectangle(
                *bbox,
                outline="#00d2ff",
                width=3,
                dash=(6, 3),
                tags=("selection",),
            )
        self._raise_overlay_ui()

    def _on_mouse_up(self, event: tk.Event) -> None:
        if self._busy or not self._drag_start or not self._screen or not self._canvas or not self._session_id:
            return
        x1, y1 = self._drag_start
        x2, y2 = self._clamp_point(event.x, event.y)
        self._drag_start = None
        selection = _normalize_bbox((x1, y1, x2, y2))
        if selection[2] - selection[0] < 8 or selection[3] - selection[1] < 8:
            self._set_overlay_status("选择区域太小，请重新拖动")
            return

        self._busy = True
        self._canvas.delete("selection")
        self._canvas.create_rectangle(*selection, outline="#00d2ff", width=3, tags=("selected-area",))
        self._raise_overlay_ui()
        self._set_overlay_status("正在识别文字...")
        self._emit_status("截图翻译：正在识别文字...", busy=True)

        crop = self._screen.image.crop(selection)
        context = self.context_provider()
        session_id = self._session_id
        threading.Thread(
            target=self._ocr_and_translate,
            args=(session_id, crop, selection, context),
            daemon=True,
        ).start()

    def _ocr_and_translate(self, session_id: str, crop: Any, selection: BBox, context: Dict[str, Any]) -> None:
        try:
            blocks = self._recognize_blocks(crop, selection)
            if not blocks:
                self.root.after(0, self._finish_no_text, session_id)
                return

            self._translate_blocks(session_id, blocks, context)
            if not self._is_active_session(session_id):
                return

            self.root.after(0, self._render_blocks, session_id, blocks, context)
        except Exception as exc:
            logging.exception("截图翻译失败")
            self.root.after(0, self._finish_error, session_id, str(exc))

    def _translate_blocks(self, session_id: str, blocks: List[TextBlock], context: Dict[str, Any]) -> None:
        worker_count = min(MAX_TRANSLATION_WORKERS, max(1, len(blocks)))
        completed = 0
        self.root.after(0, self._set_overlay_status, f"正在并发翻译 0/{len(blocks)}...")

        def translate_one(index: int, block: TextBlock) -> Tuple[int, str]:
            return index, self.translate_func(
                block.text,
                model=context["model"],
                target_language=context["target_language"],
                source_language=context["source_language"],
                target_language_display=context["target_language_display"],
                source_language_display=context["source_language_display"],
            )

        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(translate_one, index, block) for index, block in enumerate(blocks)]
            for future in as_completed(futures):
                if not self._is_active_session(session_id):
                    return
                completed += 1
                try:
                    index, translation = future.result()
                    blocks[index].translation = translation
                except Exception as exc:
                    logging.warning("截图翻译文本块失败: %s", exc)
                self.root.after(0, self._set_overlay_status, f"正在翻译 {completed}/{len(blocks)}...")

    def _recognize_blocks(self, crop: Any, selection: BBox) -> List[TextBlock]:
        import numpy as np

        engine = self._get_ocr_engine()
        result = engine(np.array(crop.convert("RGB")))
        blocks: List[TextBlock] = []
        for box, text, score in _iter_ocr_rows(result):
            clean_text = str(text or "").strip()
            if not clean_text:
                continue
            local_bbox = _box_to_bbox(box)
            if not local_bbox:
                continue
            x1, y1, x2, y2 = local_bbox
            if x2 - x1 < 2 or y2 - y1 < 2:
                continue
            canvas_bbox = (
                selection[0] + x1,
                selection[1] + y1,
                selection[0] + x2,
                selection[1] + y2,
            )
            screen = self._screen
            if screen is None:
                continue
            screen_bbox = (
                screen.left + canvas_bbox[0],
                screen.top + canvas_bbox[1],
                screen.left + canvas_bbox[2],
                screen.top + canvas_bbox[3],
            )
            blocks.append(TextBlock(clean_text, screen_bbox, canvas_bbox, float(score or 0.0)))
        return blocks

    def _get_ocr_engine(self) -> Any:
        with self._ocr_lock:
            if self._ocr_engine is None:
                self._emit_status("首次加载 OCR 引擎，可能需要几秒...", busy=True)
                from rapidocr import RapidOCR

                self._ocr_engine = RapidOCR()
            return self._ocr_engine

    def _render_blocks(self, session_id: str, blocks: List[TextBlock], context: Dict[str, Any]) -> None:
        if not self._is_active_session(session_id) or not self._canvas:
            return
        self._canvas.delete("selected-area")
        self._canvas.delete("status")
        self._patch_photos = []

        font_size_offset = _context_font_size_offset(context)
        items = self._layout_render_items(blocks, font_size_offset)
        for block in blocks:
            self._draw_mosaic_patch(_expand_bbox(block.canvas_bbox, 2), tags=("translation-source-mask",))

        for item in items:
            text_fill = self._draw_mosaic_patch(item.background_bbox, tags=("translation-bg",))
            self._canvas.create_text(
                (item.background_bbox[0] + item.background_bbox[2]) // 2,
                (item.background_bbox[1] + item.background_bbox[3]) // 2,
                text=item.text,
                anchor="center",
                justify=tk.CENTER,
                fill=text_fill,
                width=item.width,
                font=("Microsoft YaHei UI", -item.font_size),
                tags=("translation",),
            )
        self._busy = False
        self._set_overlay_status("翻译完成，按 Esc 退出")
        self._emit_status(
            f"截图翻译完成：{len(blocks)} 个文本块，目标语言 {context['target_language_display']}",
        )

    def _layout_render_items(self, blocks: List[TextBlock], font_size_offset: int) -> List[RenderItem]:
        if not self._canvas or not self._screen:
            return []

        bounds = (4, 4, self._screen.width - 4, self._screen.height - 4)
        occupied: List[BBox] = []
        items: List[RenderItem] = []
        for block in sorted(blocks, key=lambda item: (item.canvas_bbox[1], item.canvas_bbox[0])):
            item = self._build_render_item(block, occupied, bounds, font_size_offset)
            if item is None:
                continue
            occupied.append(item.background_bbox)
            items.append(item)
        return items

    def _build_render_item(
        self,
        block: TextBlock,
        occupied: List[BBox],
        bounds: BBox,
        font_size_offset: int,
    ) -> Optional[RenderItem]:
        text = (block.translation or block.text).strip()
        if not text or not self._canvas:
            return None

        x1, y1, x2, y2 = block.canvas_bbox
        source_center_x = (x1 + x2) // 2
        source_center_y = (y1 + y2) // 2
        font_size = max(6, min(96, self._font_size_matching_source_height(block.canvas_bbox) + font_size_offset))
        for width in _candidate_text_widths(block.canvas_bbox, bounds):
            measured_bbox = self._measure_text_bbox(text, width, font_size)
            text_bbox = _center_bbox(measured_bbox, source_center_x, source_center_y)
            background_bbox = _expand_bbox(text_bbox, _padding_for_font(font_size))
            placed_bbox = _settle_bbox(background_bbox, occupied, bounds)
            if placed_bbox is None:
                continue
            dx = placed_bbox[0] - background_bbox[0]
            dy = placed_bbox[1] - background_bbox[1]
            return RenderItem(
                text=text,
                x=text_bbox[0] + dx,
                y=text_bbox[1] + dy,
                width=width,
                font_size=font_size,
                background_bbox=placed_bbox,
            )

        width = _candidate_text_widths(block.canvas_bbox, bounds)[-1]
        text_bbox = _center_bbox(self._measure_text_bbox(text, width, font_size), source_center_x, source_center_y)
        background_bbox = _clamp_bbox(_expand_bbox(text_bbox, _padding_for_font(font_size)), bounds)
        return RenderItem(text, background_bbox[0] + 3, background_bbox[1] + 3, width, font_size, background_bbox)

    def _font_size_matching_source_height(self, bbox: BBox) -> int:
        _x1, y1, _x2, y2 = bbox
        source_height = max(1, y2 - y1)
        best_size = 12
        best_delta = float("inf")
        for font_size in range(6, 73):
            measured = self._measure_text_bbox("国Ag", 200, font_size)
            measured_height = measured[3] - measured[1]
            delta = abs(measured_height - source_height)
            if delta < best_delta:
                best_size = font_size
                best_delta = delta
        return best_size

    def _measure_text_bbox(self, text: str, width: int, font_size: int) -> BBox:
        if not self._canvas:
            return (0, 0, 0, 0)
        text_id = self._canvas.create_text(
            -10000,
            -10000,
            text=text,
            anchor="nw",
            width=width,
            font=("Microsoft YaHei UI", -font_size),
            tags=("measure",),
        )
        bbox = self._canvas.bbox(text_id) or (-10000, -10000, -9990, -9990)
        self._canvas.delete(text_id)
        return (0, 0, max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1]))

    def _draw_mosaic_patch(self, bbox: BBox, tags: Tuple[str, ...]) -> str:
        if not self._canvas or not self._screen:
            return "#111111"

        from PIL import Image, ImageEnhance, ImageFilter, ImageStat, ImageTk

        target_bbox = _clamp_bbox(_normalize_bbox(bbox), (0, 0, self._screen.width, self._screen.height))
        x1, y1, x2, y2 = target_bbox
        width = x2 - x1
        height = y2 - y1
        if width <= 0 or height <= 0:
            return "#111111"

        crop = self._screen.image.crop(target_bbox)
        resampling = getattr(Image, "Resampling", Image)
        pixel_size = max(4, min(18, min(width, height) // 3 or 4))
        small_size = (max(1, width // pixel_size), max(1, height // pixel_size))
        patch = crop.resize(small_size, resampling.BILINEAR)
        patch = patch.resize((width, height), resampling.NEAREST)
        patch = patch.filter(ImageFilter.GaussianBlur(radius=max(1, min(8, min(width, height) // 4))))
        luminance = ImageStat.Stat(patch.convert("L")).mean[0]
        tint_color = "#f2efe7" if luminance >= 132 else "#18202b"
        blend_ratio = 0.28 if luminance >= 132 else 0.22
        patch = Image.blend(patch.convert("RGB"), Image.new("RGB", patch.size, tint_color), blend_ratio)
        patch = ImageEnhance.Contrast(patch).enhance(0.72)

        photo = ImageTk.PhotoImage(patch)
        self._patch_photos.append(photo)
        self._canvas.create_image(x1, y1, image=photo, anchor="nw", tags=tags)
        return "#111111" if luminance >= 132 else "#f8fafc"

    def _finish_no_text(self, session_id: str) -> None:
        if not self._is_active_session(session_id):
            return
        self._busy = False
        self._set_overlay_status("未识别到文字，按 Esc 退出或重新按快捷键")
        self._emit_status("截图翻译：未识别到文字", has_error=True)

    def _finish_error(self, session_id: str, message: str) -> None:
        if not self._is_active_session(session_id):
            return
        self._busy = False
        self._set_overlay_status("截图翻译失败，按 Esc 退出")
        self._emit_status(f"截图翻译失败：{message}", has_error=True)

    def _close(self) -> None:
        self._session_id = None
        self._screen = None
        self._photo = None
        self._patch_photos = []
        self._drag_start = None
        self._selection_id = None
        self._status_id = None
        self._busy = False
        window = self._window
        self._window = None
        self._canvas = None
        if window is None:
            return
        try:
            window.grab_release()
        except tk.TclError:
            pass
        window.destroy()
        self._emit_status("截图翻译已退出")

    def _clamp_point(self, x: int, y: int) -> Tuple[int, int]:
        if not self._screen:
            return x, y
        return max(0, min(x, self._screen.width)), max(0, min(y, self._screen.height))

    def _is_active_session(self, session_id: str) -> bool:
        return self._session_id == session_id and self._window is not None

    def _set_overlay_status(self, message: str) -> None:
        if not self._canvas or not self._screen:
            return
        self._canvas.delete("status")
        self._status_id = self._canvas.create_text(
            self._screen.width // 2,
            42,
            text=message,
            fill="#ffffff",
            font=("Microsoft YaHei UI", 18, "bold"),
            tags=("status",),
        )
        self._raise_overlay_ui()

    def _raise_overlay_ui(self) -> None:
        if not self._canvas:
            return
        self._canvas.tag_raise("mask", "base")
        for tag in ("translation-source-mask", "translation-bg", "translation", "selected-area", "selection", "status"):
            self._canvas.tag_raise(tag)

    def _emit_status(self, message: str, has_error: bool = False, busy: bool = False) -> None:
        try:
            self.root.after(0, self.status_callback, message, has_error, busy)
        except Exception:
            logging.warning("更新状态失败", exc_info=True)


def _context_font_size_offset(context: Dict[str, Any]) -> int:
    try:
        return max(-8, min(32, int(context.get("font_size_offset", 0))))
    except (TypeError, ValueError):
        return 0


def _normalize_bbox(bbox: BBox) -> BBox:
    x1, y1, x2, y2 = bbox
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


def _expand_bbox(bbox: BBox, padding: int) -> BBox:
    x1, y1, x2, y2 = bbox
    return x1 - padding, y1 - padding, x2 + padding, y2 + padding


def _move_bbox_to(bbox: BBox, x: int, y: int) -> BBox:
    _x1, _y1, x2, y2 = bbox
    return x, y, x + x2, y + y2


def _center_bbox(bbox: BBox, center_x: int, center_y: int) -> BBox:
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    x1 = int(round(center_x - width / 2))
    y1 = int(round(center_y - height / 2))
    return x1, y1, x1 + width, y1 + height


def _shift_bbox(bbox: BBox, dx: int, dy: int) -> BBox:
    x1, y1, x2, y2 = bbox
    return x1 + dx, y1 + dy, x2 + dx, y2 + dy


def _clamp_bbox(bbox: BBox, bounds: BBox) -> BBox:
    x1, y1, x2, y2 = bbox
    left, top, right, bottom = bounds
    width = x2 - x1
    height = y2 - y1

    if width >= right - left:
        x1, x2 = left, right
    elif x1 < left:
        x2 += left - x1
        x1 = left
    elif x2 > right:
        x1 -= x2 - right
        x2 = right

    if height >= bottom - top:
        y1, y2 = top, bottom
    elif y1 < top:
        y2 += top - y1
        y1 = top
    elif y2 > bottom:
        y1 -= y2 - bottom
        y2 = bottom

    return int(x1), int(y1), int(x2), int(y2)


def _bbox_overlaps(left: BBox, right: BBox, margin: int = 3) -> bool:
    return not (
        left[2] + margin <= right[0]
        or right[2] + margin <= left[0]
        or left[3] + margin <= right[1]
        or right[3] + margin <= left[1]
    )


def _settle_bbox(bbox: BBox, occupied: List[BBox], bounds: BBox) -> Optional[BBox]:
    start = _clamp_bbox(bbox, bounds)
    if not any(_bbox_overlaps(start, item) for item in occupied):
        return start

    candidates = [start]
    width = start[2] - start[0]
    height = start[3] - start[1]
    for item in occupied:
        candidates.extend(
            [
                _clamp_bbox((start[0], item[3] + 4, start[0] + width, item[3] + 4 + height), bounds),
                _clamp_bbox((start[0], item[1] - height - 4, start[0] + width, item[1] - 4), bounds),
                _clamp_bbox((item[2] + 4, start[1], item[2] + 4 + width, start[1] + height), bounds),
                _clamp_bbox((item[0] - width - 4, start[1], item[0] - 4, start[1] + height), bounds),
            ]
        )

    pushed = start
    for _ in range(len(occupied) + 6):
        collisions = [item for item in occupied if _bbox_overlaps(pushed, item)]
        if not collisions:
            candidates.append(pushed)
            break
        next_top = max(item[3] for item in collisions) + 4
        moved = _clamp_bbox((pushed[0], next_top, pushed[2], next_top + height), bounds)
        if moved == pushed:
            break
        pushed = moved
        candidates.append(pushed)

    def distance(candidate: BBox) -> int:
        return abs(candidate[0] - start[0]) + abs(candidate[1] - start[1])

    for candidate in sorted(candidates, key=distance):
        if not any(_bbox_overlaps(candidate, item) for item in occupied):
            return candidate
    return None


def _candidate_text_widths(bbox: BBox, bounds: BBox) -> List[int]:
    x1, _y1, x2, _y2 = bbox
    source_width = max(24, x2 - x1)
    max_width = max(source_width, bounds[2] - x1 - 4)
    candidates = [
        source_width + 18,
        max(source_width + 36, int(source_width * 1.6)),
        max(source_width + 64, int(source_width * 2.3)),
    ]
    return sorted({max(24, min(max_width, width)) for width in candidates}, reverse=True)


def _padding_for_font(font_size: int) -> int:
    return max(3, min(8, font_size // 4))


def _iter_ocr_rows(result: Any) -> Iterable[Tuple[Any, str, float]]:
    boxes = getattr(result, "boxes", None)
    txts = _first_present(getattr(result, "txts", None), getattr(result, "texts", None))
    scores = getattr(result, "scores", None)
    if boxes is not None and txts is not None:
        if scores is None:
            scores = [0.0] * len(txts)
        for box, text, score in zip(boxes, txts, scores):
            yield box, text, score
        return

    if isinstance(result, dict):
        boxes = _first_present(result.get("boxes"), result.get("dt_boxes"))
        txts = _first_present(result.get("txts"), result.get("texts"), result.get("rec_texts"))
        scores = _first_present(result.get("scores"), result.get("rec_scores"))
        if boxes is not None and txts is not None:
            if scores is None:
                scores = [0.0] * len(txts)
            for box, text, score in zip(boxes, txts, scores):
                yield box, text, score
            return

    if not isinstance(result, Sequence):
        return
    for item in result:
        if not isinstance(item, Sequence) or len(item) < 2:
            continue
        box = item[0]
        if len(item) >= 3:
            yield box, item[1], item[2]
            continue
        payload = item[1]
        if isinstance(payload, Sequence) and not isinstance(payload, str) and len(payload) >= 2:
            yield box, payload[0], payload[1]


def _first_present(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _box_to_bbox(box: Any) -> Optional[BBox]:
    try:
        points = list(box)
    except TypeError:
        return None

    if len(points) == 4 and all(_is_scalar(point) for point in points):
        return int(points[0]), int(points[1]), int(points[2]), int(points[3])

    xs: List[float] = []
    ys: List[float] = []
    for point in points:
        try:
            xs.append(float(point[0]))
            ys.append(float(point[1]))
        except (TypeError, ValueError, IndexError):
            continue
    if not xs or not ys:
        return None
    return int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))


def _is_scalar(value: Any) -> bool:
    if isinstance(value, Sequence) and not isinstance(value, str):
        return False
    try:
        float(value)
    except (TypeError, ValueError):
        return False
    return True
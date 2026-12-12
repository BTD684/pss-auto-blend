"""Screen capture, color inspection, template matching + NMS, and RapidOCR helpers."""

from __future__ import annotations

from pathlib import Path
import re
import sys
import threading
from typing import TYPE_CHECKING, Optional, Sequence

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2
import mss
import numpy as np

from config_manager import RectROI
from core.win_input import WindowNotFoundError, find_window, get_client_rect_screen

if TYPE_CHECKING:
    from rapidocr import RapidOCR


_ocr_lock = threading.Lock()
_ocr_engine: Optional["RapidOCR"] = None


def _get_ocr_engine() -> "RapidOCR":
    """Thread-safe lazy singleton initializer for RapidOCR."""
    global _ocr_engine
    if _ocr_engine is None:
        with _ocr_lock:
            if _ocr_engine is None:
                from rapidocr import RapidOCR

                _ocr_engine = RapidOCR()
    return _ocr_engine


def _resolve_client_rect(hwnd: Optional[int], title: str) -> tuple[int, int, int, int]:
    rect = get_client_rect_screen(hwnd=hwnd, title=title)
    if rect.width <= 0 or rect.height <= 0:
        raise WindowNotFoundError(
            f"Window {title!r} client area has invalid size ({rect.width}x{rect.height})."
        )
    return rect.left, rect.top, rect.width, rect.height


def capture_client(
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
) -> np.ndarray:
    """Capture the full game client area via mss as a BGR numpy array."""
    left, top, width, height = _resolve_client_rect(hwnd, title)
    monitor = {"left": left, "top": top, "width": width, "height": height}
    with mss.MSS() as sct:
        shot = sct.grab(monitor)
    bgra = np.asarray(shot, dtype=np.uint8)
    return np.ascontiguousarray(bgra[:, :, :3])


def capture_roi(
    roi: RectROI,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
) -> np.ndarray:
    """Capture a client-relative RectROI via mss as a BGR numpy array."""
    if roi.w <= 0 or roi.h <= 0:
        raise ValueError(f"Invalid ROI dimensions: {roi}")

    left, top, width, height = _resolve_client_rect(hwnd, title)
    rx = max(0, int(roi.x))
    ry = max(0, int(roi.y))
    rw = min(int(roi.w), width - rx)
    rh = min(int(roi.h), height - ry)
    if rw <= 0 or rh <= 0:
        raise ValueError(
            f"ROI {roi} lies outside client area ({width}x{height})."
        )

    monitor = {"left": left + rx, "top": top + ry, "width": rw, "height": rh}
    with mss.MSS() as sct:
        shot = sct.grab(monitor)
    bgra = np.asarray(shot, dtype=np.uint8)
    return np.ascontiguousarray(bgra[:, :, :3])


def get_pixel_rgb_rel(
    x: int,
    y: int,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
) -> tuple[int, int, int]:
    """Read (R, G, B) at client-relative (x, y)."""
    left, top, width, height = _resolve_client_rect(hwnd, title)
    ix, iy = int(x), int(y)
    if not (0 <= ix < width and 0 <= iy < height):
        raise ValueError(
            f"Point ({ix}, {iy}) out of client bounds ({width}x{height})."
        )

    monitor = {"left": left + ix, "top": top + iy, "width": 1, "height": 1}
    with mss.MSS() as sct:
        shot = sct.grab(monitor)
    b, g, r = shot.pixel(0, 0)
    return int(r), int(g), int(b)


def is_color_match(
    x: int,
    y: int,
    target_rgb: Sequence[int],
    tolerance: int = 25,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    image_bgr: Optional[np.ndarray] = None,
) -> bool:
    """Check whether client-relative (x, y) matches target_rgb within per-channel tolerance."""
    if len(target_rgb) != 3:
        raise ValueError(f"target_rgb must have 3 channels, got {target_rgb!r}")

    if image_bgr is not None:
        h, w = image_bgr.shape[:2]
        ix, iy = int(x), int(y)
        if not (0 <= ix < w and 0 <= iy < h):
            raise ValueError(f"Point ({ix}, {iy}) out of image bounds ({w}x{h}).")
        b, g, r = (int(v) for v in image_bgr[iy, ix, :3])
    else:
        r, g, b = get_pixel_rgb_rel(x, y, hwnd=hwnd, title=title)

    tr, tg, tb = (int(target_rgb[0]), int(target_rgb[1]), int(target_rgb[2]))
    tol = int(tolerance)
    return (
        abs(r - tr) <= tol
        and abs(g - tg) <= tol
        and abs(b - tb) <= tol
    )


def _load_template_bgr(template_path: str | Path) -> np.ndarray:
    path = Path(template_path)
    if not path.is_file():
        raise FileNotFoundError(f"Template image not found: {path}")
    data = np.fromfile(str(path), dtype=np.uint8)
    tmpl = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if tmpl is None:
        raise ValueError(f"Failed to decode template image: {path}")
    return tmpl


def find_template_matches(
    template_path: str | Path,
    threshold: float = 0.80,
    nms_dist: int = 24,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    image_bgr: Optional[np.ndarray] = None,
    search_roi: Optional[tuple[int, int, int, int]] = None,
    multi_scale: bool = True,
    scale_range: tuple[float, float] = (0.8, 1.25),
    scale_steps: int = 9,
) -> list[tuple[int, int, float]]:
    """Match template via TM_CCOEFF_NORMED + distance-based NMS with optional multi-scale search.

    Returns list of client-relative center (x, y, score), sorted by descending score.

    Args:
        search_roi: Optional (x, y, w, h) to restrict search area and speed up matching.
        multi_scale: Enable multi-scale template matching (auto-scales template for DPI/resolution variations).
        scale_range: (min_scale, max_scale) for multi-scale search.
        scale_steps: Number of scale steps to try between min and max.
    """
    tmpl = _load_template_bgr(template_path)
    th, tw = tmpl.shape[:2]

    img = image_bgr if image_bgr is not None else capture_client(hwnd=hwnd, title=title)

    # Apply search ROI if provided
    roi_offset_x, roi_offset_y = 0, 0
    if search_roi:
        x, y, w, h = search_roi
        ih, iw = img.shape[:2]
        x = max(0, min(x, iw - 1))
        y = max(0, min(y, ih - 1))
        w = min(w, iw - x)
        h = min(h, ih - y)

        # If search_roi is smaller than template, log warning and return empty
        if w < tw or h < th:
            import sys
            print(f"⚠️ search_roi ({w}x{h}) smaller than template ({tw}x{th}), skipping", file=sys.stderr)
            return []

        img = img[y:y+h, x:x+w]
        roi_offset_x, roi_offset_y = x, y

    ih, iw = img.shape[:2]
    if ih < th or iw < tw:
        return []

    all_matches: list[tuple[int, int, float]] = []

    if multi_scale:
        # Multi-scale search: try template at different scales
        min_scale, max_scale = scale_range
        scales = np.linspace(min_scale, max_scale, scale_steps)

        for scale in scales:
            scaled_tmpl = cv2.resize(tmpl, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)
            sth, stw = scaled_tmpl.shape[:2]

            if sth > ih or stw > iw:
                continue

            res = cv2.matchTemplate(img, scaled_tmpl, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(res >= float(threshold))

            if len(xs) > 0:
                scores = res[ys, xs]
                half_w = stw // 2
                half_h = sth // 2

                for idx in range(len(xs)):
                    cx = int(xs[idx]) + half_w + roi_offset_x
                    cy = int(ys[idx]) + half_h + roi_offset_y
                    score = float(scores[idx])
                    all_matches.append((cx, cy, score))
    else:
        # Single-scale search (original behavior)
        res = cv2.matchTemplate(img, tmpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(res >= float(threshold))

        if len(xs) > 0:
            scores = res[ys, xs]
            half_w = tw // 2
            half_h = th // 2

            for idx in range(len(xs)):
                cx = int(xs[idx]) + half_w + roi_offset_x
                cy = int(ys[idx]) + half_h + roi_offset_y
                score = float(scores[idx])
                all_matches.append((cx, cy, score))

    if not all_matches:
        return []

    # Sort by score descending
    all_matches.sort(key=lambda m: m[2], reverse=True)

    # Apply NMS
    kept: list[tuple[int, int, float]] = []
    min_dist_sq = max(0, int(nms_dist)) ** 2

    for cx, cy, score in all_matches:
        too_close = False
        for kx, ky, _ in kept:
            dx = cx - kx
            dy = cy - ky
            if dx * dx + dy * dy < min_dist_sq:
                too_close = True
                break
        if not too_close:
            kept.append((cx, cy, score))

    return kept


def _preprocess_pixel_art_for_ocr(crop_bgr: np.ndarray) -> np.ndarray:
    """Upscale 4x (INTER_NEAREST), grayscale, Otsu binarize, normalize polarity & pad."""
    upscaled = cv2.resize(crop_bgr, None, fx=4, fy=4, interpolation=cv2.INTER_NEAREST)
    gray = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Pixel Starships UI typically renders light text on dark background.
    # Normalize to dark text on white background with generous white border padding.
    border_pixels = np.concatenate(
        [binary[0, :], binary[-1, :], binary[:, 0], binary[:, -1]]
    )
    if float(np.median(border_pixels)) < 128.0:
        binary = cv2.bitwise_not(binary)

    padded = cv2.copyMakeBorder(
        binary, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=255
    )
    return cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR)


def read_roi_text(
    roi: RectROI,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    image_bgr: Optional[np.ndarray] = None,
) -> str:
    """Read text inside a client-relative RectROI using RapidOCR.

    Automatically crops tightly to target ROI to minimize OCR processing time.
    """
    if image_bgr is not None:
        ih, iw = image_bgr.shape[:2]
        rx = max(0, int(roi.x))
        ry = max(0, int(roi.y))
        rw = min(int(roi.w), iw - rx)
        rh = min(int(roi.h), ih - ry)
        if rw <= 0 or rh <= 0:
            raise ValueError(f"ROI {roi} lies outside image bounds ({iw}x{ih}).")
        crop = image_bgr[ry : ry + rh, rx : rx + rw]
    else:
        crop = capture_roi(roi, hwnd=hwnd, title=title)

    # Skip OCR if crop is too small
    if crop.shape[0] < 5 or crop.shape[1] < 5:
        return ""

    processed = _preprocess_pixel_art_for_ocr(crop)
    engine = _get_ocr_engine()
    result = engine(processed)

    txts = getattr(result, "txts", None)
    if not txts:
        return ""
    return " ".join(str(t).strip() for t in txts if t and str(t).strip()).strip()


_FRACTION_RE = re.compile(r"(\d+)\s*/\s*(\d+)")
_INT_RE = re.compile(r"(\d+(?:,\d{3})*)")


def normalize_ocr_text(text: str) -> str:
    """Normalize common OCR misreads for game UI text.

    - O -> 0
    - I, l -> 1 (only when isolated or near digits)
    - S -> 5 (only when near digits)
    """
    if not text:
        return ""

    normalized = text
    # Replace O with 0 when surrounded by digits or at word boundaries near digits
    normalized = re.sub(r'(?<=[0-9])O(?=[0-9])', '0', normalized)
    normalized = re.sub(r'O(?=[0-9])', '0', normalized)
    normalized = re.sub(r'(?<=[0-9])O', '0', normalized)

    # Replace I or l with 1 when near digits
    normalized = re.sub(r'(?<=[0-9])[Il](?=[0-9])', '1', normalized)
    normalized = re.sub(r'[Il](?=[0-9])', '1', normalized)
    normalized = re.sub(r'(?<=[0-9])[Il]', '1', normalized)

    # Replace S with 5 when near digits
    normalized = re.sub(r'(?<=[0-9])S(?=[0-9])', '5', normalized)
    normalized = re.sub(r'S(?=[0-9])', '5', normalized)
    normalized = re.sub(r'(?<=[0-9])S', '5', normalized)

    return normalized


def parse_fraction(text: str) -> Optional[tuple[int, int]]:
    """Parse 'current/cap' (e.g. '1/5', '12/14') from OCR text."""
    if not text:
        return None
    normalized = normalize_ocr_text(text)
    m = _FRACTION_RE.search(normalized)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def parse_int(text: str) -> Optional[int]:
    """Parse first integer (supports comma thousands separators) from OCR text."""
    if not text:
        return None
    normalized = normalize_ocr_text(text)
    m = _INT_RE.search(normalized)
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


def text_contains_any(text: str, keywords: Sequence[str], case_sensitive: bool = False) -> bool:
    """Check if text contains any of the given keywords."""
    if not text:
        return False
    search_text = text if case_sensitive else text.lower()
    search_keywords = keywords if case_sensitive else [kw.lower() for kw in keywords]
    return any(kw in search_text for kw in search_keywords)


def tap_on_template(
    template_path: str | Path,
    threshold: float = 0.80,
    nms_dist: int = 24,
    jitter: int = 2,
    delay: float = 0.12,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    stop_event: Optional[object] = None,
    button: str = "left",
    image_bgr: Optional[np.ndarray] = None,
    search_roi: Optional[tuple[int, int, int, int]] = None,
) -> tuple[bool, Optional[tuple[int, int]]]:
    """Find template, compute center, and click on it.

    Returns:
        (success, center): (True, (cx, cy)) if clicked, (False, None) if not found/failed.
    """
    matches = find_template_matches(
        template_path=template_path,
        threshold=threshold,
        nms_dist=nms_dist,
        hwnd=hwnd,
        title=title,
        image_bgr=image_bgr,
        search_roi=search_roi,
    )

    if not matches:
        return False, None

    # Use best match (first in list, sorted by score descending)
    cx, cy, score = matches[0]

    # Import here to avoid circular dependency
    from core.win_input import click_rel

    success = click_rel(
        x=cx,
        y=cy,
        jitter=jitter,
        delay=delay,
        hwnd=hwnd,
        title=title,
        stop_event=stop_event,
        button=button,
    )

    return success, (cx, cy) if success else None


def ocr_find_text(
    text_query: str,
    hwnd: Optional[int] = None,
    title: str = "Pixel Starships",
    image_bgr: Optional[np.ndarray] = None,
    search_roi: Optional[tuple[int, int, int, int]] = None,
    case_sensitive: bool = False,
) -> list[tuple[int, int, int, int]]:
    """Find text in image using RapidOCR and return bounding boxes.

    Returns list of (cx, cy, w, h) for each match, where (cx, cy) is the center.

    Args:
        text_query: Text to search for (substring match).
        search_roi: Optional (x, y, w, h) to restrict search area.
        case_sensitive: Whether to match case-sensitively.
    """
    img = image_bgr if image_bgr is not None else capture_client(hwnd=hwnd, title=title)

    # Apply search ROI if provided
    roi_offset_x, roi_offset_y = 0, 0
    if search_roi:
        x, y, w, h = search_roi
        ih, iw = img.shape[:2]
        x = max(0, min(x, iw - 1))
        y = max(0, min(y, ih - 1))
        w = min(w, iw - x)
        h = min(h, ih - y)
        if w > 0 and h > 0:
            img = img[y:y+h, x:x+w]
            roi_offset_x, roi_offset_y = x, y

    # Preprocess for OCR
    processed = _preprocess_pixel_art_for_ocr(img)
    engine = _get_ocr_engine()
    result = engine(processed)

    if not result:
        return []

    # RapidOCR returns (boxes, txts, scores) or similar structure
    # boxes: list of [4 corner points], txts: list of text strings
    boxes = getattr(result, 'boxes', None)
    txts = getattr(result, 'txts', None)

    if not boxes or not txts:
        return []

    matches: list[tuple[int, int, int, int]] = []
    search_text = text_query if case_sensitive else text_query.lower()

    for box, txt in zip(boxes, txts):
        if not txt:
            continue

        txt_str = str(txt).strip()
        compare_txt = txt_str if case_sensitive else txt_str.lower()

        if search_text in compare_txt:
            # box is [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
            pts = np.array(box, dtype=np.float32)
            x_min, y_min = pts.min(axis=0)
            x_max, y_max = pts.max(axis=0)

            # Adjust for preprocessing (4x upscale + 16px padding)
            # Reverse: subtract padding, divide by 4
            x_min_orig = (x_min - 16) / 4.0
            y_min_orig = (y_min - 16) / 4.0
            x_max_orig = (x_max - 16) / 4.0
            y_max_orig = (y_max - 16) / 4.0

            w_box = int(x_max_orig - x_min_orig)
            h_box = int(y_max_orig - y_min_orig)
            cx = int((x_min_orig + x_max_orig) / 2) + roi_offset_x
            cy = int((y_min_orig + y_max_orig) / 2) + roi_offset_y

            matches.append((cx, cy, w_box, h_box))

    return matches


if __name__ == "__main__":
    target_title = "Pixel Starships"
    hwnd = find_window(target_title)
    if hwnd is None:
        print(f"Window {target_title!r} not found (launch the game to test live capture).")
    else:
        rect = get_client_rect_screen(hwnd=hwnd, title=target_title)
        img = capture_client(hwnd=hwnd, title=target_title)
        cx, cy = rect.width // 2, rect.height // 2
        rgb = get_pixel_rgb_rel(cx, cy, hwnd=hwnd, title=target_title)
        print(
            f"Found {target_title!r} hwnd={hwnd:#x}, "
            f"client_rect={rect}, capture_shape={img.shape}, center_rgb={rgb}"
        )

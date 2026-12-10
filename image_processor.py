"""Image loading, aspect-ratio-preserving pixel scaling, GIF animation, and LCD overlay rendering."""
import hashlib
from bisect import bisect_right
from datetime import datetime
from functools import lru_cache
from itertools import accumulate
import os
from pathlib import Path
import time
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageSequence

W, H = 480, 320
CLOCK_FORMAT = '%Y/%m/%d  %H:%M:%S'
WORK_GIF_SHA256 = '8afa2dfa3a5c59de6b9734a3fee0e0e1ecc4453fac2894f5ab54c8af5a14dd45'


IMAGE_BG_RGB = (16, 21, 31)


def is_low_color_pixel_art(frame_rgba: Image.Image) -> bool:
    """Heuristic check: small-palette images (<=256 colors) are treated as pixel art."""
    if frame_rgba.mode == 'P':
        return True
    sample = frame_rgba
    if sample.width > 320 or sample.height > 320:
        sample = sample.resize((min(sample.width, 320), min(sample.height, 320)), Image.Resampling.NEAREST)
    colors = sample.convert('RGB').getcolors(maxcolors=257)
    return colors is not None


def choose_resampling(src_w: int, src_h: int, target_w: int, target_h: int,
                      sample_frame: Image.Image) -> Image.Resampling:
    scale = min(target_w / max(src_w, 1), target_h / max(src_h, 1))
    if scale >= 1.0 or is_low_color_pixel_art(sample_frame):
        return Image.Resampling.NEAREST
    return Image.Resampling.LANCZOS


def fit_rgba_to_canvas(frame_rgba: Image.Image, target_w: int, target_h: int,
                       bg_rgb: tuple[int, int, int],
                       resampling: Image.Resampling) -> Image.Image:
    """Scale an RGBA frame to fit inside target dimensions, preserving aspect ratio and compositing alpha."""
    src_w, src_h = frame_rgba.size
    if src_w <= 0 or src_h <= 0:
        return Image.new('RGB', (target_w, target_h), bg_rgb)

    if src_w == target_w and src_h == target_h:
        resized = frame_rgba
    else:
        scale = min(target_w / src_w, target_h / src_h)
        new_w = max(1, round(src_w * scale))
        new_h = max(1, round(src_h * scale))
        resized = frame_rgba.resize((new_w, new_h), resampling)

    canvas = Image.new('RGBA', (target_w, target_h), (*bg_rgb, 255))
    x_off = (target_w - resized.width) // 2
    y_off = (target_h - resized.height) // 2
    canvas.alpha_composite(resized, dest=(x_off, y_off))
    return canvas.convert('RGB')


def stabilize_work_frames(path: Path, frames: list[Image.Image], enabled: bool = True) -> list[Image.Image]:
    """Keep the original cat/typing motion; freeze incidental background jitter for the reference work GIF."""
    if not enabled or len(frames) < 2:
        return frames
    try:
        if hashlib.sha256(path.read_bytes()).hexdigest() != WORK_GIF_SHA256:
            return frames
    except OSError:
        return frames
    mask = Image.new('L', (W, H), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon([
        (84, 134), (151, 132), (161, 47), (204, 38), (246, 70),
        (312, 43), (335, 55), (335, 124), (351, 171), (343, 199),
        (365, 249), (350, 267), (157, 278), (75, 278), (63, 220), (65, 169),
    ], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(5))
    reference = frames[0]
    return [Image.composite(frame, reference, mask) for frame in frames]


def load_fitted_frames(path: Path, target_w: int = W, target_h: int = H,
                       stabilize_background: bool = True) -> tuple[list[Image.Image], list[int], dict]:
    """Load static or animated image frames fitted to (target_w, target_h).

    Returns (frames_rgb, durations_ms, metadata_dict).
    """
    bg_rgb = IMAGE_BG_RGB
    frames_rgb: list[Image.Image] = []
    durations: list[int] = []

    with Image.open(path) as source:
        n_frames = int(getattr(source, 'n_frames', 1) or 1)
        src_format = source.format or path.suffix.lstrip('.').upper()
        src_size = source.size
        resampling = None

        if n_frames <= 1:
            oriented = ImageOps.exif_transpose(source)
            src_size = oriented.size
            rgba = oriented.convert('RGBA')
            resampling = choose_resampling(rgba.width, rgba.height, target_w, target_h, oriented)
            frames_rgb.append(fit_rgba_to_canvas(rgba, target_w, target_h, bg_rgb, resampling))
            durations.append(100)
        else:
            default_dur = source.info.get('duration', 100)
            for idx, frame in enumerate(ImageSequence.Iterator(source)):
                rgba = frame.convert('RGBA')
                if idx == 0:
                    resampling = choose_resampling(
                        rgba.width, rgba.height, target_w, target_h,
                        source if source.mode == 'P' else rgba,
                    )
                frames_rgb.append(fit_rgba_to_canvas(rgba, target_w, target_h, bg_rgb, resampling))
                dur = frame.info.get('duration', default_dur)
                try:
                    dur_ms = int(dur) if dur else 100
                except (TypeError, ValueError):
                    dur_ms = 100
                durations.append(max(dur_ms, 40))

    if not frames_rgb:
        raise ValueError('圖片沒有可讀取的畫格')

    if target_w == W and target_h == H:
        frames_rgb = stabilize_work_frames(path, frames_rgb, stabilize_background)

    meta = {
        'format': src_format,
        'source_size': src_size,
        'frame_count': len(frames_rgb),
        'resampling': 'NEAREST' if resampling == Image.Resampling.NEAREST else 'LANCZOS',
    }
    return frames_rgb, durations, meta


@lru_cache(maxsize=2)
def overlay_font(kind: str):
    """Load local system fonts once (no external font file needed on Windows)."""
    windows_fonts = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    if kind == 'status':
        candidates = [
            (windows_fonts / 'msjhbd.ttc', 0),
            (windows_fonts / 'msjh.ttc', 0),
            (windows_fonts / 'msyhbd.ttc', 0),
            (windows_fonts / 'msyh.ttc', 0),
            (Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'), 3),
            (Path('/usr/share/fonts/truetype/arphic/uming.ttc'), 0),
        ]
        size = 24
    else:
        candidates = [
            (windows_fonts / 'consola.ttf', 0),
            (windows_fonts / 'arial.ttf', 0),
            (Path('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'), 0),
        ]
        size = 22
    for path, index in candidates:
        try:
            return ImageFont.truetype(str(path), size, index=index)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_badge(draw: ImageDraw.ImageDraw, text: str, font, *, x: int, y: int = 8,
               height: int = 36, right_aligned: bool = False):
    """Draw a screen-coordinate label independent of the source artwork."""
    bounds = draw.textbbox((0, 0), text, font=font)
    width = bounds[2] - bounds[0]
    text_height = bounds[3] - bounds[1]
    pad_x = 10
    box_width = width + 2 * pad_x
    left = x - box_width if right_aligned else x
    right = left + box_width
    draw.rounded_rectangle(
        (left, y, right, y + height),
        radius=7,
        fill=(18, 27, 39),
        outline=(117, 139, 159),
        width=1,
    )
    draw.text(
        (left + pad_x - bounds[0], y + (height - text_height) // 2 - bounds[1]),
        text,
        font=font,
        fill=(255, 255, 255),
    )


def render_usb_display(background: Image.Image, display_text: str, now: datetime | None = None) -> Image.Image:
    """Composite the live status label (left) and clock (right) onto a copy for the LCD."""
    now = now or datetime.now()
    frame = background.copy()
    draw = ImageDraw.Draw(frame)
    draw_badge(draw, display_text, overlay_font('status'), x=9)
    draw_badge(draw, now.strftime(CLOCK_FORMAT), overlay_font('clock'), x=W - 9, right_aligned=True)
    return frame


def make_error_image(label: str, error_text: str) -> Image.Image:
    """Create a readable pixel-console fallback image when an image is missing or corrupt."""
    image = Image.new('RGB', (W, H), '#17283f')
    d = ImageDraw.Draw(image)
    d.rectangle((14, 60, W - 14, H - 18), outline='#ff8d88', width=2)
    d.text((28, 80), 'MISSING / INVALID STATUS IMAGE', font=overlay_font('clock'), fill='#ff8d88')
    d.text((28, 122), str(label)[:28], font=overlay_font('status'), fill='#ffffff')
    msg = str(error_text or '無法讀取圖片')
    d.text((28, 168), msg[:42], font=overlay_font('clock'), fill='#f3cf78')
    if len(msg) > 42:
        d.text((28, 198), msg[42:84], font=overlay_font('clock'), fill='#f3cf78')
    d.text((28, 246), '請開啟「管理狀態」重新匯入圖片或恢復預設', fill='#9cb3c9')
    return image


class Engine:
    """Manages frame loading, caching, and timing for static images and animated GIFs."""

    def __init__(self, status_entry: dict, path_resolver, stabilize_background: bool = True):
        self.status_entry = dict(status_entry)
        self.path_resolver = path_resolver
        self.stabilize_background = stabilize_background
        self._file_key = None
        self._cache_key = None
        self._frames: list[Image.Image] = []
        self._durations: list[int] = []
        self._frame_ends: list[int] = []
        self._frame_index = 0
        self._last_frame_time = time.monotonic()
        self._error_cache_key = None
        self._error_image: Image.Image | None = None
        self.last_error: str | None = None

    def change(self, status_entry: dict):
        new_sig = (
            status_entry.get('id'),
            status_entry.get('image_file'),
            status_entry.get('display_text'),
        )
        old_sig = (
            self.status_entry.get('id'),
            self.status_entry.get('image_file'),
            self.status_entry.get('display_text'),
        )
        self.status_entry = dict(status_entry)
        if new_sig != old_sig:
            self._clear_frames()

    def _clear_frames(self):
        for frame in self._frames:
            try:
                frame.close()
            except Exception:
                pass
        self._frames = []
        self._durations = []
        self._frame_ends = []
        self._file_key = None
        self._cache_key = None
        self._error_cache_key = None
        self._error_image = None
        self.last_error = None

    def close(self):
        self._clear_frames()

    def update(self):
        if len(self._frames) <= 1:
            return
        elapsed_ms = (time.monotonic() - self._last_frame_time) * 1000
        phase = elapsed_ms % self._frame_ends[-1]
        index = min(bisect_right(self._frame_ends, phase), len(self._frames) - 1)
        if index != self._frame_index:
            self._frame_index = index
            self._cache_key = (*self._file_key, index)

    def render(self) -> Image.Image:
        path = self.path_resolver(self.status_entry)
        label = self.status_entry.get('display_text') or self.status_entry.get('name', '')

        try:
            stat = path.stat()
            file_key = (str(path), stat.st_mtime_ns, stat.st_size, self.stabilize_background)
            if file_key != self._file_key:
                frames, durations, _ = load_fitted_frames(
                    path, W, H,
                    stabilize_background=self.stabilize_background,
                )
                self._clear_frames()
                self._frames = frames
                self._durations = durations
                self._frame_ends = list(accumulate(durations))
                self._file_key = file_key
                self._frame_index = 0
                self._last_frame_time = time.monotonic()
                self._cache_key = (*file_key, 0)
                self.last_error = None
            else:
                self.update()
            return self._frames[self._frame_index]
        except Exception as exc:
            err_msg = str(exc)
            err_key = ('error', self.status_entry.get('id'), label, str(path), err_msg)
            if err_key != self._error_cache_key or self._error_image is None:
                self._clear_frames()
                self._error_cache_key = err_key
                self._cache_key = err_key
                self.last_error = err_msg
                self._error_image = make_error_image(label, err_msg)
            return self._error_image

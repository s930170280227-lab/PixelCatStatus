"""Portable settings and one named image per status."""
import copy
import filecmp
import json
import os
import re
import shutil
import sys
import uuid
import tempfile
import unicodedata
from pathlib import Path
from PIL import Image, ImageSequence

BASE_DIR = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent))
PROJECT_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent

DEFAULT_STATUS_NAMES = [
    '今日休假',
    '今日晚到',
    '工作中',
    '在老師辦公室',
    '在質譜室',
    '在貴儀忙',
    '休息中',
    '有事外出',
    '已下班',
]

IMAGE_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.gif')


def default_config_dir() -> Path:
    return PROJECT_DIR


def build_default_config() -> dict:
    return {
        'active_status_id': '工作中',
        'status': '工作中',
        'stable_background': True,
        'com_port': 'AUTO',
        'statuses': [dict(id=name, name=name, display_text=name,
                          image_file=name + '.png') for name in DEFAULT_STATUS_NAMES],
    }


def validate_image_file(path: Path) -> tuple[bool, str]:
    """Verify an image file can be opened and decoded cleanly by Pillow."""
    try:
        if not path.is_file():
            return False, f'找不到檔案：{path}'
        if path.stat().st_size == 0:
            return False, f'圖片檔案為空：{path.name}'
        ext = path.suffix.lower()
        if ext not in IMAGE_EXTENSIONS:
            return False, f'不支援的圖片格式 ({ext})，請使用 PNG、JPG 或 GIF'
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            frame_count = 0
            for frame in ImageSequence.Iterator(im):
                frame.load()
                frame_count += 1
                if frame_count >= 1:
                    break
            if frame_count == 0:
                return False, f'圖片沒有可顯示的畫格：{path.name}'
        return True, ''
    except Exception as exc:
        return False, f'圖片損毀或無法讀取：{exc}'


class ConfigStore:
    """All persistent data lives beside the application."""

    def __init__(self, config_dir: Path | None = None):
        self.config_dir = Path(config_dir).resolve() if config_dir else default_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.prefs_path = self.config_dir / 'settings.json'
        self.status_images_dir = self.config_dir / 'status_images'
        self.images_dir = self.status_images_dir
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.last_warning: str | None = None

    @staticmethod
    def filename_key(name: str) -> str:
        return unicodedata.normalize('NFC', name).casefold()

    @staticmethod
    def validate_status_name(name: str):
        if (not name or name != name.strip() or name.endswith('.') or
                re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or
                len(name.encode('utf-16-le')) // 2 > 120 or
                re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])',
                             name.split('.')[0].rstrip(), re.IGNORECASE)):
            raise ValueError(f'狀態名稱「{name}」不能作為 Windows 檔名，請修改名稱。')

    def resolve_image_path(self, status: dict) -> Path:
        image_file = str(status.get('image_file') or '').strip()
        if image_file:
            p = Path(image_file)
            if p.is_absolute():
                return p  # temporary editing copy
        return self.images_dir / (Path(image_file).name or f"{status.get('name', 'unknown')}.png")

    @staticmethod
    def stage_image(source_path: str | Path, directory: Path) -> Path:
        """Copy to an isolated editing directory, never modify the live image before Save."""
        src = Path(source_path)
        ok, err = validate_image_file(src)
        if not ok:
            raise ValueError(err)
        with Image.open(src) as im:
            ext = {'PNG': '.png', 'JPEG': '.jpg', 'GIF': '.gif'}.get(im.format)
        if not ext:
            raise ValueError('僅支援 PNG、JPG、GIF 圖片。')
        directory.mkdir(parents=True, exist_ok=True)
        dest = directory / (uuid.uuid4().hex + ext)
        shutil.copyfile(src, dest)
        return dest

    def commit_statuses(self, config: dict, previous: dict) -> dict:
        """Validate, snapshot and commit one independent named file per status.

        Stage every source before touching targets (also handles renames/swaps).
        Roll back touched files if an image or settings write fails.
        """
        result = copy.deepcopy(config)
        self.images_dir.mkdir(parents=True, exist_ok=True)
        names = set()
        old_names = set()
        for item in (previous or {}).get('statuses', []):
            path = self.resolve_image_path(item)
            if path.parent.resolve() == self.images_dir.resolve():
                old_names.add(path.name)
        with tempfile.TemporaryDirectory(prefix='.pixelcat-edit-', dir=self.config_dir) as td:
            work = Path(td)
            targets = {}
            for item in result['statuses']:
                name = str(item.get('name') or '').strip()
                self.validate_status_name(name)
                key = self.filename_key(name)
                if key in names:
                    raise ValueError(f'狀態名稱重複：「{name}」。每個狀態須有獨立檔名。')
                names.add(key)
                src = self.resolve_image_path(item)
                staged = self.stage_image(src, work)
                filename = name + staged.suffix
                targets[filename] = staged
                item['name'] = name
                item['image_file'] = filename
            # Refuse to silently overwrite an unrelated loose image on an explicit edit.
            existing = {self.filename_key(p.name): p for p in self.images_dir.iterdir() if p.is_file()}
            old_keys = {self.filename_key(n) for n in old_names}
            target_keys = {self.filename_key(n) for n in targets}
            if previous is not None:
                for path in existing.values():
                    if (path.suffix.lower() in IMAGE_EXTENSIONS and
                            self.filename_key(path.stem) in names and
                            self.filename_key(path.name) not in target_keys and
                            self.filename_key(path.name) not in old_keys):
                        raise ValueError(f'已有同名的未管理圖片「{path.name}」，請先移走或改名。')
            touched = {}
            replacements = []
            obsolete = []

            def snapshot(path):
                if path not in touched:
                    backup = work / (uuid.uuid4().hex + '.backup') if path.is_file() else None
                    if backup is not None:
                        shutil.copy2(path, backup)
                    touched[path] = backup

            for filename, staged in targets.items():
                key = self.filename_key(filename)
                current = existing.get(key)
                same = current is not None and filecmp.cmp(current, staged, shallow=False)
                if current is not None and same and current.name == filename:
                    continue
                if current is not None and previous is not None and key not in old_keys and not same:
                    raise ValueError(f'已有未被狀態使用的圖片「{current.name}」，請先移走或改名。')
                if current is not None:
                    snapshot(current)
                dest = self.images_dir / filename
                # Case-only renaming needs an independent rollback entry on case-sensitive systems.
                if current is None or (current.name != filename and not dest.exists()):
                    snapshot(dest)
                replacements.append((current, dest, staged))
            for name in old_names:
                if self.filename_key(name) not in target_keys:
                    path = self.images_dir / name
                    if path.is_file():
                        snapshot(path)
                        obsolete.append(path)
            try:
                for current, dest, staged in replacements:
                    if current is not None and current.name != dest.name:
                        current.unlink()
                    os.replace(staged, dest)
                for path in obsolete:
                    path.unlink(missing_ok=True)
                self.save(result)
            except Exception:
                # Remove replacement destinations before restoring their original spelling.
                for current, dest, _ in replacements:
                    if current is not None and current.name != dest.name:
                        dest.unlink(missing_ok=True)
                for path, backup in touched.items():
                    if backup is None:
                        path.unlink(missing_ok=True)
                for path, backup in touched.items():
                    if backup is not None:
                        shutil.copy2(backup, path)
                raise
        return self._normalize_config(result)

    def _sanitize_status(self, raw: dict, index: int) -> dict | None:
        if not isinstance(raw, dict):
            return None
        name = str(raw.get('name') or '').strip()
        if not name:
            return None
        sid = str(raw.get('id') or '').strip() or f'status_{index}_{uuid.uuid4().hex[:6]}'
        display_text = str(raw.get('display_text') or name).strip() or name
        image_file = str(raw.get('image_file') or '').strip()
        return {
            'id': sid,
            'name': name,
            'display_text': display_text,
            'image_file': image_file,
        }

    @staticmethod
    def _read_config(path: Path) -> dict:
        raw = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(raw, dict):
            raise ValueError('設定檔格式必須為 JSON 物件')
        return raw

    def _normalize_config(self, raw: dict) -> dict:
        statuses = []
        seen_ids = set()
        seen_names = set()
        raw_statuses = raw.get('statuses', [])
        if isinstance(raw_statuses, list):
            for idx, entry in enumerate(raw_statuses):
                clean = self._sanitize_status(entry, idx)
                if not clean:
                    raise ValueError('狀態設定無效')
                name = clean['name']
                self.validate_status_name(name)
                filename = clean['image_file']
                key = self.filename_key(name)
                if (clean['id'] in seen_ids or key in seen_names or
                        filename != Path(filename).name or Path(filename).stem != name or
                        Path(filename).suffix.lower() not in IMAGE_EXTENSIONS):
                    raise ValueError(f'狀態與圖片檔名不符或重複：{name}')
                seen_ids.add(clean['id'])
                seen_names.add(key)
                statuses.append(clean)
        if not statuses:
            raise ValueError('設定檔中無有效狀態')
        active_id = str(raw.get('active_status_id') or '').strip()
        if active_id not in seen_ids:
            old_name = str(raw.get('status') or '').strip()
            active_id = next((s['id'] for s in statuses if s['name'] == old_name), statuses[0]['id'])
        return {
            'active_status_id': active_id,
            'status': next(s['name'] for s in statuses if s['id'] == active_id),
            'stable_background': bool(raw.get('stable_background', True)),
            'com_port': str(raw.get('com_port') or 'AUTO').strip() or 'AUTO',
            'statuses': statuses,
        }

    def _config_from_images(self) -> dict:
        """First launch: use the actual local images, not a duplicate asset store."""
        cfg = build_default_config()
        order = {name: idx for idx, name in enumerate(DEFAULT_STATUS_NAMES)}
        files = sorted(self.images_dir.iterdir(), key=lambda p: (order.get(p.stem, len(order)), self.filename_key(p.name)))
        statuses = []
        seen = set()
        for path in files:
            if not path.is_file() or path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            name = path.stem
            try:
                self.validate_status_name(name)
            except ValueError:
                continue
            key = self.filename_key(name)
            if key in seen or not validate_image_file(path)[0]:
                continue
            seen.add(key)
            statuses.append(dict(id=name, name=name, display_text=name,
                                 image_file=path.name))
        if not statuses:
            raise ValueError('status_images 資料夾沒有可用圖片，請放入 PNG、JPG 或 GIF 後重新啟動。')
        cfg['statuses'] = statuses
        cfg['active_status_id'] = next((s['id'] for s in statuses if s['name'] == '工作中'), statuses[0]['id'])
        return self._normalize_config(cfg)

    def load(self) -> dict:
        self.last_warning = None
        if self.prefs_path.is_file():
            try:
                return self._normalize_config(self._read_config(self.prefs_path))
            except (OSError, ValueError) as exc:
                self.last_warning = f'設定無法讀取，已依現有圖片重新建立狀態（{exc}）。圖片未刪除。'
        cfg = self._config_from_images()
        self.save(cfg)
        return cfg

    @staticmethod
    def _atomic_write(path: Path, payload: str):
        tmp_path = path.parent / f'.{path.name}_{uuid.uuid4().hex}.tmp'
        try:
            with tmp_path.open('w', encoding='utf-8') as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, path)
        finally:
            tmp_path.unlink(missing_ok=True)

    def save(self, config: dict):
        """Atomically replace the single settings file; never delete images here."""
        to_save = self._normalize_config(copy.deepcopy(config))
        self._atomic_write(self.prefs_path, json.dumps(to_save, ensure_ascii=False, indent=2))

    @staticmethod
    def new_status_id() -> str:
        return uuid.uuid4().hex

"""Pixel Cat Status — stationary/animated desktop status controller & Turing Smart Screen bridge."""
import os
import queue
import sys
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageDraw, ImageTk

from config_store import BASE_DIR, ConfigStore
from dirty_rects import changed_rectangles
from image_processor import (
    CLOCK_FORMAT,
    H,
    W,
    Engine,
    render_usb_display,
)
from status_manager import StatusManagerDialog
from win_utils import (
    APP_NAME,
    acquire_single_instance,
    enable_dpi_awareness,
    is_startup_enabled,
    release_single_instance,
    set_windows_app_id,
    toggle_startup,
)

APP_ICON = BASE_DIR / 'PixelCatStatus.ico'
# Ignore low-amplitude GIF palette/background jitter on the physical LCD only.
ANIMATION_TOLERANCE = 24


def load_app_icon(size: int) -> Image.Image:
    """Read the requested resolution from the bundled multi-size ICO."""
    with Image.open(APP_ICON) as icon:
        if (size, size) in icon.ico.sizes():
            return icon.ico.getimage((size, size)).convert('RGBA')
        return icon.convert('RGBA').resize((size, size), Image.Resampling.LANCZOS)


def set_window_icon(root):
    """Set the running window icon, independent of the executable resource."""
    if sys.platform == 'win32' and APP_ICON.is_file():
        try:
            root.iconbitmap(default=str(APP_ICON))
            root.iconbitmap(str(APP_ICON))
            return
        except tk.TclError:
            pass
    try:
        root._app_icon_images = [
            ImageTk.PhotoImage(load_app_icon(size), master=root)
            for size in (16, 32, 48, 64, 128, 256)
        ]
        root.iconphoto(True, *root._app_icon_images)
    except Exception as exc:
        print('Custom window icon unavailable:', exc)


class ScreenWorker(threading.Thread):
    """Only the worker thread touches the LCD; newest-frame queue prevents backlog."""

    def __init__(self, notify_queue: queue.Queue, com_port: str = 'AUTO'):
        super().__init__(daemon=True)
        self.requested_port = com_port or 'AUTO'
        self.notifications = notify_queue
        self.images: queue.Queue = queue.Queue(maxsize=1)
        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._connected_port: str | None = None
        self._has_previous = False
        self.screen = None
        self.previous = None
        self.previous_render_key = None
        self.previous_clock = None

    @property
    def running(self) -> bool:
        return not self._stop_event.is_set()

    @property
    def connected_port(self) -> str | None:
        with self._state_lock:
            return self._connected_port

    @property
    def needs_full_frame(self) -> bool:
        with self._state_lock:
            return not self._has_previous

    def notify(self, kind: str, message: str, port: str | None = None):
        self.notifications.put((kind, message, port))

    def _find_target_port(self, comports):
        ports = list(comports())
        if self.requested_port.upper() == 'AUTO':
            for port in ports:
                if port.serial_number == 'USB35INCHIPSV2' or (port.vid == 0x1A86 and port.pid == 0x5722):
                    return port
            raise RuntimeError('找不到 USB 螢幕裝置，請確認已連接 USB35INCHIPSV2')

        devices = [port for port in ports if port.device.upper() == self.requested_port.upper()]
        if not devices:
            raise RuntimeError(f'找不到 {self.requested_port}，請確認 USB 螢幕已連線')
        port = devices[0]
        if not (port.vid == 0x1A86 and port.pid == 0x5722) and port.serial_number != 'USB35INCHIPSV2':
            raise RuntimeError(f'{port.device} 不是預期的 USB35INCHIPSV2 裝置，為安全起見未傳送資料')
        return port

    def run(self):
        try:
            from serial.tools.list_ports import comports
            from library.lcd.lcd_comm_rev_a import LcdCommRevA, Orientation

            port = self._find_target_port(comports)
            port_name = port.device
            self.screen = LcdCommRevA(com_port=port_name, display_width=320, display_height=480)
            self.screen.InitializeComm()
            # Hardware is mounted upside-down relative to the driver's default landscape.
            self.screen.SetOrientation(orientation=Orientation.REVERSE_LANDSCAPE)
            self.screen.SetBrightness(level=60)
            with self._state_lock:
                self._connected_port = port_name
            self.notify('connected', f'{port_name} 已連線（480×320）', port_name)

            while self.running:
                try:
                    img, render_key, clock_key, animated = self.images.get(timeout=0.2)
                except queue.Empty:
                    continue
                if not self.running:
                    break
                if img.size != (W, H):
                    img = img.resize((W, H))
                if img.mode != 'RGB':
                    img = img.convert('RGB')
                try:
                    if self.previous is None or render_key != self.previous_render_key:
                        self.screen.DisplayPILImage(img)
                        self.previous = img.copy()
                        with self._state_lock:
                            self._has_previous = True
                    else:
                        tolerance = ANIMATION_TOLERANCE if animated else 0
                        boxes = changed_rectangles(
                            self.previous, img, tolerance=tolerance,
                            exact_top=46 if clock_key != self.previous_clock else 0,
                        )
                        for x0, y0, x1, y1 in boxes:
                            patch = img.crop((x0, y0, x1, y1))
                            self.screen.DisplayPILImage(patch, x=x0, y=y0)
                            self.previous.paste(patch, (x0, y0))
                    self.previous_render_key = render_key
                    self.previous_clock = clock_key
                except Exception as exc:
                    self.notify('error', '螢幕傳輸失敗：' + str(exc)[:120], port_name)
                    break
        except BaseException as exc:
            if self.running:
                self.notify('error', 'USB 連線失敗：' + str(exc)[:120], None)
        finally:
            self._stop_event.set()
            with self._state_lock:
                self._connected_port = None
                self._has_previous = False
            if self.screen:
                try:
                    self.screen.closeSerial()
                except Exception:
                    pass
                self.screen = None

    def send(self, img: Image.Image, render_key, clock_key: str, animated: bool):
        payload = (img, render_key, clock_key, animated)
        if not self.running:
            return
        try:
            self.images.put_nowait(payload)
        except queue.Full:
            try:
                self.images.get_nowait()
            except queue.Empty:
                pass
            try:
                self.images.put_nowait(payload)
            except queue.Full:
                pass

    def stop(self):
        self._stop_event.set()


class App:
    # Compact pixel-console style, drawn with native Tk widgets.
    BG = '#10151f'
    BUTTON = '#202c3b'
    BORDER = '#3a4b60'
    SHADOW = '#080d14'
    HOVER = '#30455b'
    ACCENT = '#a3ef9a'
    ACCENT_HOVER = '#c0ffb8'
    ACTIVE_BORDER = '#c6ffba'
    ACTIVE_SHADOW = '#407550'
    TEXT = '#e5edf6'
    MUTED = '#8e9eaf'
    INK = '#142a20'
    FONT = 'Microsoft JhengHei UI'
    MONO = 'Consolas'

    def __init__(self, root, config_dir: Path | None = None, auto_connect: bool = True, enable_tray: bool = True):
        self.root = root
        root.title('Pixel Cat Status')
        set_window_icon(root)
        root.configure(bg=self.BG)

        self.store = ConfigStore(config_dir=config_dir)
        self.config = self.store.load()
        self.statuses: list[dict] = self.config['statuses']
        self.active_status_id: str = self.config['active_status_id']

        active_entry = self.current_status_entry()
        self.engine = Engine(
            active_entry,
            self.store.resolve_image_path,
            stabilize_background=self.config.get('stable_background', True),
        )

        self.worker: ScreenWorker | None = None
        self.usb_notifications: queue.Queue = queue.Queue()
        self.last_image_key = None
        self._last_sent_image_key = None
        self._initial_sent = False
        self._connected_port: str | None = None

        self.buttons: list[tuple[str, tk.Button]] = []
        self.button_frames: dict[tk.Button, tuple[tk.Frame, tk.Frame]] = {}
        self._grid_canvas: tk.Canvas | None = None
        self._grid_scrollbar: tk.Scrollbar | None = None
        self._grid_window_id = None

        self.device_message = tk.StringVar(value='尚未連線')
        self.usb_text = tk.StringVar(value='USB 未連線')
        self.notice_text = tk.StringVar(value=self.store.last_warning or '')

        self._tick_after_id = None
        self._connect_after_id = None
        self._notice_after_id = None
        self.manager_dialog: StatusManagerDialog | None = None

        self._build_ui()
        self.rebuild_status_buttons()
        self._fit_window_geometry()

        self.tray = None
        self.tray_commands: queue.Queue = queue.Queue()
        self.is_exiting = False
        self.tray_available = False
        if enable_tray:
            self.start_tray()

        root.protocol('WM_DELETE_WINDOW', self.on_window_close)
        self._tick_after_id = self.root.after(40, self.tick)
        if auto_connect:
            self._connect_after_id = self.root.after(550, self.connect)

    @property
    def state(self) -> str:
        """Backward-compatible active status name property."""
        return self.current_status_entry()['name']

    def current_status_entry(self) -> dict:
        for item in self.statuses:
            if item['id'] == self.active_status_id:
                return item
        if self.statuses:
            self.active_status_id = self.statuses[0]['id']
            return self.statuses[0]
        return {'id': 'default', 'name': '工作中', 'display_text': '工作中', 'image_file': '工作中.png'}

    def _build_ui(self):
        self.content = tk.Frame(self.root, bg=self.BG)
        self.content.pack(fill='both', expand=True, padx=10, pady=9)

        header = tk.Frame(self.content, bg=self.BG)
        header.pack(fill='x', pady=(0, 9))
        # A tiny 8-bit cat, built from square pixels; no extra image assets.
        cat = tk.Canvas(header, width=24, height=21, bg=self.BG, highlightthickness=0, bd=0)
        cat.pack(side='left', padx=(0, 7))
        pixels = (
            '11000011', '11100111', '11111111', '11111111',
            '11211211', '11111111', '01111110',
        )
        for yy, row in enumerate(pixels):
            for xx, bit in enumerate(row):
                if bit != '0':
                    cat.create_rectangle(
                        xx * 3, yy * 3, xx * 3 + 3, yy * 3 + 3,
                        fill=self.INK if bit == '2' else self.ACCENT, width=0,
                    )
        tk.Label(header, text='PIXEL CAT', bg=self.BG, fg=self.TEXT,
                 font=(self.MONO, 13, 'bold')).pack(side='left')
        tk.Label(header, text='STATUS', bg=self.BG, fg=self.MUTED,
                 font=(self.MONO, 9, 'bold')).pack(side='right')

        self.grid_host = tk.Frame(self.content, bg=self.BG)
        self.grid_host.pack(fill='both', expand=True)

        # Optional notice banner (only shown when warning/notice text is non-empty)
        self.notice_label = tk.Label(
            self.content, textvariable=self.notice_text, bg='#1b2434', fg='#f3cf78',
            font=(self.FONT, 8), anchor='w', padx=6, pady=2,
        )
        self.notice_divider = tk.Frame(self.content, bg=self.BORDER, height=1)
        self.notice_divider.pack(fill='x', pady=(8, 7))
        # The packing anchor must exist before displaying a startup warning.
        self.notice_text.trace_add('write', self._update_notice_banner)
        self._update_notice_banner()
        footer = tk.Frame(self.content, bg=self.BG)
        footer.pack(fill='x')
        self.usb_led = tk.Canvas(footer, width=9, height=9, bg=self.BG, highlightthickness=0, bd=0)
        self.usb_led.pack(side='left', padx=(2, 5))
        self.usb_dot = self.usb_led.create_rectangle(0, 0, 9, 9, fill=self.MUTED, width=0)
        usb_label = tk.Label(
            footer, textvariable=self.usb_text, bg=self.BG, fg=self.MUTED,
            font=(self.FONT, 9), cursor='hand2', anchor='w',
        )
        usb_label.pack(side='left', fill='x', expand=True)
        usb_label.bind('<Button-1>', self.show_usb_details)
        self.usb_led.bind('<Button-1>', self.show_usb_details)
        self.device_message.trace_add('write', self.refresh_usb_indicator)
        self.refresh_usb_indicator()

        self._footer_btn(footer, '連接 USB', self.connect).pack(side='right')
        self._footer_btn(footer, '管理狀態', self.open_manager).pack(side='right', padx=(0, 6))

    def _footer_btn(self, parent, text: str, command):
        return tk.Button(
            parent, text=text, command=command, relief='flat', overrelief='flat',
            borderwidth=0, bg=self.BUTTON, fg=self.TEXT,
            activebackground=self.HOVER, activeforeground=self.ACCENT,
            highlightthickness=1, highlightbackground=self.BORDER, highlightcolor=self.ACCENT,
            font=(self.FONT, 9, 'bold'), padx=8, pady=3, cursor='hand2',
        )

    def _update_notice_banner(self, *_):
        msg = self.notice_text.get().strip()
        # Geometry management is independent of window visibility (e.g. system tray).
        packed = self.notice_label.winfo_manager() == 'pack'
        if msg and not packed:
            self.notice_label.pack(fill='x', pady=(6, 0), before=self.notice_divider)
        elif not msg and packed:
            self.notice_label.pack_forget()

    def set_notice(self, message: str, duration_ms: int = 5000):
        if self._notice_after_id is not None:
            try:
                self.root.after_cancel(self._notice_after_id)
            except Exception:
                pass
            self._notice_after_id = None
        self.notice_text.set(message)
        if message and duration_ms > 0:
            self._notice_after_id = self.root.after(duration_ms, lambda: self.notice_text.set(''))

    def rebuild_status_buttons(self):
        for child in self.grid_host.winfo_children():
            child.destroy()
        self.buttons.clear()
        self.button_frames.clear()
        self._grid_canvas = None
        self._grid_scrollbar = None
        self._grid_window_id = None

        use_scroll = len(self.statuses) > 12
        if use_scroll:
            canvas = tk.Canvas(self.grid_host, bg=self.BG, highlightthickness=0, bd=0)
            sb = tk.Scrollbar(self.grid_host, orient='vertical', command=canvas.yview)
            canvas.configure(yscrollcommand=sb.set)
            canvas.pack(side='left', fill='both', expand=True)
            sb.pack(side='right', fill='y')
            grid = tk.Frame(canvas, bg=self.BG)
            win_id = canvas.create_window((0, 0), window=grid, anchor='nw')
            grid.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
            canvas.bind('<Configure>', lambda e: canvas.itemconfigure(win_id, width=e.width))
            canvas.bind('<MouseWheel>', lambda e: canvas.yview_scroll(int(-e.delta / 120), 'units'))
            self._grid_canvas = canvas
            self._grid_scrollbar = sb
            self._grid_window_id = win_id
        else:
            grid = tk.Frame(self.grid_host, bg=self.BG)
            grid.pack(fill='both', expand=True)

        cols = 3
        total_rows = max(1, (len(self.statuses) + cols - 1) // cols)
        for idx, item in enumerate(self.statuses):
            r, c = divmod(idx, cols)
            sid = item['id']
            label = item['name']
            outer = tk.Frame(grid, bg=self.SHADOW, padx=0, pady=0)
            outer.grid(row=r, column=c, sticky='nsew', padx=2, pady=3)
            edge = tk.Frame(outer, bg=self.BORDER, padx=1, pady=1)
            edge.pack(fill='both', expand=True, pady=(0, 3))
            btn = tk.Button(
                edge, text=label, font=(self.FONT, 10, 'bold'),
                relief='flat', overrelief='flat', borderwidth=0,
                highlightthickness=0, takefocus=True,
                padx=3, pady=5, cursor='hand2',
                command=lambda s_id=sid: self.select(s_id),
            )
            btn.pack(fill='both', expand=True)
            btn.bind('<Enter>', lambda _e, s_id=sid, b=btn: self.paint_button(b, s_id, True))
            btn.bind('<Leave>', lambda _e, s_id=sid, b=btn: self.paint_button(b, s_id))
            btn.bind('<FocusIn>', lambda _e, s_id=sid, b=btn: self.paint_button(b, s_id))
            btn.bind('<FocusOut>', lambda _e, s_id=sid, b=btn: self.paint_button(b, s_id))
            self.buttons.append((sid, btn))
            self.button_frames[btn] = (outer, edge)

        for c in range(cols):
            grid.columnconfigure(c, weight=1, uniform='status')
        for r in range(total_rows):
            grid.rowconfigure(r, weight=1, uniform='status')

        self.paint_buttons()

    def _fit_window_geometry(self):
        self.root.update_idletasks()
        rows = max(1, (len(self.statuses) + 2) // 3)
        visible_rows = min(rows, 4)
        min_w = 340
        min_h = max(210, 104 + visible_rows * 36)
        req_w = max(min_w, self.root.winfo_reqwidth())
        req_h = max(min_h, self.root.winfo_reqheight())
        if len(self.statuses) > 12:
            req_h = max(min_h, 310)
        self.root.geometry(f'{req_w}x{req_h}')
        self.root.minsize(min_w, min_h)

    def refresh_usb_indicator(self, *_):
        message = self.device_message.get()
        if '失敗' in message or '找不到' in message or '不是預期' in message:
            text, color = 'USB 連線異常', '#ff8d88'
        elif '正在連接' in message:
            text, color = 'USB 連接中…', '#f3cf78'
        elif '已連線' in message:
            port_label = self._connected_port or 'COM'
            text, color = f'USB 已連線 · {port_label}', self.ACCENT
        else:
            text, color = 'USB 未連線', self.MUTED
        self.usb_text.set(text)
        self.usb_led.itemconfigure(self.usb_dot, fill=color)

    def show_usb_details(self, _event=None):
        details = [f'USB 狀態：{self.device_message.get()}']
        details.append(f'目前狀態：{self.state}')
        if self.engine.last_error:
            details.append(f'圖片警告：{self.engine.last_error}')
        details.append(f'設定檔位置：{self.store.prefs_path}')
        messagebox.showinfo('Pixel Cat Status', '\n'.join(details), parent=self.root)

    def paint_button(self, btn: tk.Button, status_id: str, hover: bool = False):
        active = status_id == self.active_status_id
        bg = (self.ACCENT_HOVER if hover else self.ACCENT) if active else (self.HOVER if hover else self.BUTTON)
        fg = self.INK if active else self.TEXT
        outer, edge = self.button_frames[btn]
        outer.configure(bg=self.ACTIVE_SHADOW if active else self.SHADOW)
        focused = False
        try:
            focused = self.root.focus_get() == btn
        except Exception:
            pass
        edge.configure(bg=self.ACTIVE_BORDER if active else (self.ACCENT if hover or focused else self.BORDER))
        btn.configure(
            bg=bg, fg=fg,
            activebackground=self.ACCENT_HOVER if active else self.HOVER,
            activeforeground=fg,
        )

    def paint_buttons(self):
        for sid, btn in self.buttons:
            self.paint_button(btn, sid)

    def select(self, status_id_or_name: str):
        target = next(
            (s for s in self.statuses if s['id'] == status_id_or_name or s['name'] == status_id_or_name),
            None,
        )
        if not target:
            return
        self.active_status_id = target['id']
        self.config['active_status_id'] = self.active_status_id
        self.config['status'] = target['name']
        self.engine.change(target)
        self.last_image_key = None
        self.paint_buttons()
        self.save_prefs()
        self._refresh_tray_menu()

    def save_prefs(self):
        try:
            self.store.save(self.config)
        except Exception as exc:
            self.set_notice(f'儲存設定失敗：{exc}')

    def open_manager(self):
        if self.manager_dialog and self.manager_dialog.winfo_exists():
            self.manager_dialog.lift()
            self.manager_dialog.focus_force()
            return
        self.manager_dialog = StatusManagerDialog(
            self.root,
            self.store,
            self.config,
            on_apply=self.apply_updated_config,
            icon_setter=set_window_icon,
        )

    def apply_updated_config(self, new_config: dict):
        self.config = new_config
        self.statuses = self.config['statuses']
        self.active_status_id = self.config['active_status_id']
        active_entry = self.current_status_entry()
        self.engine.stabilize_background = self.config.get('stable_background', True)
        self.engine.close()
        self.engine.change(active_entry)
        self.last_image_key = None
        self._last_sent_image_key = None
        self.rebuild_status_buttons()
        self._fit_window_geometry()
        self._refresh_tray_menu()
        self.set_notice('已套用最新狀態與圖片設定', duration_ms=3500)

    def connect(self):
        if self.worker and self.worker.is_alive():
            return
        port = self.config.get('com_port', 'AUTO') or 'AUTO'
        self._connected_port = None
        self.device_message.set(f'正在連接 {port}…')
        self.worker = ScreenWorker(self.usb_notifications, port)
        self.worker.start()
        self._last_sent_image_key = None
        self._initial_sent = False

    def _build_tray_menu(self, pystray):
        status_items = [
            pystray.MenuItem(
                item['name'],
                lambda _icon, _item, sid=item['id']: self.tray_commands.put(('select', sid)),
                checked=lambda _item, sid=item['id']: self.active_status_id == sid,
                radio=True,
            )
            for item in self.statuses
        ]
        return pystray.Menu(
            pystray.MenuItem('開啟控制視窗', lambda _icon, _item: self.tray_commands.put(('show', None)), default=True),
            pystray.MenuItem('切換狀態', pystray.Menu(*status_items)),
            pystray.MenuItem('管理自訂狀態…', lambda _icon, _item: self.tray_commands.put(('manage', None))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                '開機自動啟動',
                lambda _icon, _item: self.tray_commands.put(('toggle_startup', None)),
                checked=lambda _item: is_startup_enabled(APP_NAME),
            ),
            pystray.MenuItem('結束程式', lambda _icon, _item: self.tray_commands.put(('quit', None))),
        )

    def _refresh_tray_menu(self):
        if not self.tray:
            return
        try:
            import pystray
            self.tray.menu = self._build_tray_menu(pystray)
            self.tray.update_menu()
        except Exception:
            pass

    def start_tray(self):
        try:
            import pystray
            try:
                icon_img = load_app_icon(64)
            except Exception:
                icon_img = Image.new('RGB', (64, 64), '#233b44')
                icon_d = ImageDraw.Draw(icon_img)
                icon_d.polygon([(11, 26), (13, 9), (26, 19), (38, 19), (51, 9), (53, 26), (52, 48), (40, 55), (23, 55), (11, 46)], fill='#e7a45e')
                icon_d.ellipse((23, 32, 29, 38), fill='#273447')
                icon_d.ellipse((39, 32, 45, 38), fill='#273447')
                icon_d.polygon([(32, 41), (29, 44), (35, 44)], fill='#c26f73')
            self.tray = pystray.Icon('PixelCatStatus', icon_img, 'Pixel Cat Status', self._build_tray_menu(pystray))
            self.tray.run_detached()
            self.tray_available = True
        except Exception as exc:
            print('System tray unavailable:', exc)
            self.tray_available = False

    def handle_toggle_startup(self):
        _ok, msg = toggle_startup(APP_NAME)
        self.set_notice(msg)
        self._refresh_tray_menu()

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def on_window_close(self):
        if self.tray_available:
            self.root.withdraw()
        else:
            self.close()

    def tick(self):
        if self._tick_after_id is not None:
            try:
                self.root.after_cancel(self._tick_after_id)
            except Exception:
                pass
            self._tick_after_id = None
        if self.is_exiting:
            return
        try:
            while True:
                cmd, arg = self.tray_commands.get_nowait()
                if cmd == 'show':
                    self.show_window()
                elif cmd == 'select' and arg:
                    self.select(arg)
                elif cmd == 'manage':
                    self.show_window()
                    self.open_manager()
                elif cmd == 'toggle_startup':
                    self.handle_toggle_startup()
                elif cmd == 'quit':
                    self.close()
                    return
        except queue.Empty:
            pass

        try:
            while True:
                kind, msg, port = self.usb_notifications.get_nowait()
                if kind == 'connected':
                    self._connected_port = port
                elif kind == 'error':
                    self._connected_port = None
                self.device_message.set(msg)
        except queue.Empty:
            pass

        background = self.engine.render()
        active_entry = self.current_status_entry()
        display_text = active_entry.get('display_text') or active_entry.get('name', '')

        now = datetime.now()
        clock_key = now.strftime(CLOCK_FORMAT)
        render_key = (active_entry['id'], display_text, active_entry.get('image_file'))
        image_key = (render_key, self.engine._cache_key, clock_key)
        if image_key != self.last_image_key:
            self.last_image_key = image_key

        if self.worker and self.worker.is_alive():
            if image_key != self._last_sent_image_key or (self.worker.needs_full_frame and not self._initial_sent):
                self.worker.send(
                    render_usb_display(background, display_text, now),
                    render_key,
                    clock_key,
                    len(self.engine._frames) > 1,
                )
                self._last_sent_image_key = image_key
                self._initial_sent = True

        interval = 40 if len(self.engine._frames) > 1 else 200
        self._tick_after_id = self.root.after(interval, self.tick)

    def close(self):
        if self.is_exiting:
            return
        self.is_exiting = True
        for after_id in (self._tick_after_id, self._connect_after_id, self._notice_after_id):
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except Exception:
                    pass
        self._tick_after_id = self._connect_after_id = self._notice_after_id = None

        if self.manager_dialog and self.manager_dialog.winfo_exists():
            try:
                self.manager_dialog._clear_preview_resources()
                self.manager_dialog.destroy()
            except Exception:
                pass

        if self.worker:
            self.worker.stop()
            try:
                self.worker.join(timeout=0.8)
            except Exception:
                pass
            self.worker = None

        self.engine.close()

        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
            self.tray = None

        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    enable_dpi_awareness()
    set_windows_app_id()
    mutex_handle = None
    if os.environ.get('PIXELCAT_MULTI_INSTANCE') != '1':
        mutex_handle = acquire_single_instance()
        if mutex_handle is None:
            root = tk.Tk()
            root.withdraw()
            set_window_icon(root)
            messagebox.showinfo('Pixel Cat Status', 'PixelCatStatus 已在執行中，請從右下角系統匣圖示開啟控制視窗。')
            root.destroy()
            return
    try:
        root = tk.Tk()
        try:
            App(root)
        except (OSError, ValueError) as exc:
            root.withdraw()
            messagebox.showerror('啟動失敗', str(exc), parent=root)
            root.destroy()
            return
        root.mainloop()
    finally:
        release_single_instance(mutex_handle)


if __name__ == '__main__':
    if sys.argv[1:] == ['--check-images']:
        # Validate portable assets without starting the GUI or connecting to USB.
        try:
            ConfigStore()._config_from_images()
        except (OSError, ValueError):
            sys.exit(1)
        sys.exit(0)
    main()

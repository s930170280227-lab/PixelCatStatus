"""GUI dialog for managing statuses, images, animations and ordering."""
import copy
import tempfile
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageTk

from config_store import (
    IMAGE_EXTENSIONS,
    ConfigStore,
)
from image_processor import (
    H,
    W,
    load_fitted_frames,
    make_error_image,
    render_usb_display,
)
from win_utils import enable_file_drop


class StatusManagerDialog(tk.Toplevel):
    """Pixel-console style manager for custom statuses and images/animations."""

    BG = '#10151f'
    PANEL = '#151c28'
    BUTTON = '#202c3b'
    BORDER = '#3a4b60'
    SHADOW = '#080d14'
    HOVER = '#30455b'
    ACCENT = '#a3ef9a'
    ACCENT_HOVER = '#c0ffb8'
    TEXT = '#e5edf6'
    MUTED = '#8e9eaf'
    INK = '#142a20'
    DANGER = '#ff8d88'
    WARN = '#f3cf78'
    FONT = 'Microsoft JhengHei UI'
    MONO = 'Consolas'

    PREVIEW_W = 360
    PREVIEW_H = 240

    def __init__(self, parent, store: ConfigStore, current_config: dict, on_apply, icon_setter=None):
        super().__init__(parent)
        self.transient(parent)
        self.grab_set()
        self.title('管理自訂狀態與圖片')
        self.configure(bg=self.BG)
        self.resizable(True, True)
        if icon_setter:
            icon_setter(self)

        self.store = store
        self._edit_temp = tempfile.TemporaryDirectory(prefix="pixelcat-edit-")
        self._edit_dir = Path(self._edit_temp.name)
        self.original_config = copy.deepcopy(current_config)
        self.working_statuses = copy.deepcopy(current_config.get('statuses', []))
        self.active_status_id = current_config.get('active_status_id')
        self.on_apply = on_apply

        self._selected_index = 0
        self._loading_fields = False
        self._syncing_text = True
        self._preview_frames: list[Image.Image] = []
        self._preview_durations: list[int] = []
        self._preview_photo: ImageTk.PhotoImage | None = None
        self._preview_index = 0
        self._preview_after_id = None
        self._preview_meta_text = ''
        self._dirty = False

        self.var_name = tk.StringVar()
        self.var_display = tk.StringVar()
        self.var_sync_display = tk.BooleanVar(value=True)
        self.var_overlay_preview = tk.BooleanVar(value=True)
        self.var_meta = tk.StringVar(value='')
        self.var_dirty = tk.StringVar(value='可直接新增、編輯、排序狀態或拖曳圖片匯入')

        self._build_ui()
        self._bind_vars()
        self._select_initial_status()

        self.update_idletasks()
        req_w = max(760, self.winfo_reqwidth())
        req_h = max(560, self.winfo_reqheight())
        self.geometry(f'{min(req_w, self.winfo_screenwidth()-40)}x{min(req_h, self.winfo_screenheight()-100)}')
        self.minsize(720, 360)

        # Register native Windows drag-and-drop on dialog and preview canvas.
        enable_file_drop(self, self._on_files_dropped)
        enable_file_drop(self.preview_canvas, self._on_files_dropped)

        self.protocol('WM_DELETE_WINDOW', self._on_cancel)
        self.bind('<Escape>', lambda _e: self._on_cancel())
        self.bind('<Destroy>', self._on_destroy)

    def _build_ui(self):
        root_pad = tk.Frame(self, bg=self.BG)
        root_pad.pack(fill='both', expand=True, padx=12, pady=10)

        # Top header
        hdr = tk.Frame(root_pad, bg=self.BG)
        hdr.pack(fill='x', pady=(0, 8))
        tk.Label(hdr, text='STATUS MANAGER', bg=self.BG, fg=self.ACCENT,
                 font=(self.MONO, 12, 'bold')).pack(side='left')
        tk.Label(hdr, text='自訂狀態、圖片與動畫管理', bg=self.BG, fg=self.MUTED,
                 font=(self.FONT, 9)).pack(side='left', padx=(8, 0))

        # Fixed bottom action bar: reserve space before the expandable editor.
        bottom = tk.Frame(root_pad, bg=self.BG)
        bottom.pack(side='bottom', fill='x', pady=(8, 0))
        self._make_btn(bottom, '取消', self._on_cancel).pack(side='right', padx=(6, 0))
        self.save_button = self._make_btn(bottom, '儲存並套用', self._on_save, accent=True)
        self.save_button.pack(side='right')
        tk.Label(bottom, textvariable=self.var_dirty, bg=self.BG, fg=self.MUTED,
                 font=(self.FONT, 9), anchor='w').pack(side='left', fill='x', expand=True)
        tk.Frame(root_pad, bg=self.BORDER, height=1).pack(side='bottom', fill='x', pady=(4, 0))

        body = tk.Frame(root_pad, bg=self.BG)
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=0, minsize=220)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # Left column: Status list + order/add/delete controls
        left = tk.Frame(body, bg=self.PANEL, highlightbackground=self.BORDER, highlightthickness=1)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        left_inner = tk.Frame(left, bg=self.PANEL)
        left_inner.pack(fill='both', expand=True, padx=8, pady=8)

        tk.Label(left_inner, text='狀態列表', bg=self.PANEL, fg=self.TEXT,
                 font=(self.FONT, 10, 'bold'), anchor='w').pack(fill='x', pady=(0, 6))

        list_wrap = tk.Frame(left_inner, bg=self.BORDER, padx=1, pady=1)
        list_wrap.pack(fill='both', expand=True)
        self.listbox = tk.Listbox(
            list_wrap,
            bg=self.BG,
            fg=self.TEXT,
            selectbackground=self.ACCENT,
            selectforeground=self.INK,
            activestyle='none',
            borderwidth=0,
            highlightthickness=0,
            exportselection=False,
            font=(self.FONT, 10),
        )
        sb = tk.Scrollbar(list_wrap, orient='vertical', command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        self.listbox.bind('<<ListboxSelect>>', self._on_list_select)

        btn_row1 = tk.Frame(left_inner, bg=self.PANEL)
        btn_row1.pack(fill='x', pady=(8, 4))
        self._make_btn(btn_row1, '+ 新增狀態', self._add_status, accent=True).pack(
            side='left', fill='x', expand=True, padx=(0, 3))
        self._make_btn(btn_row1, '刪除', self._delete_status, danger=True).pack(
            side='left', fill='x', expand=True, padx=(3, 0))

        btn_row2 = tk.Frame(left_inner, bg=self.PANEL)
        btn_row2.pack(fill='x', pady=(0, 6))
        self._make_btn(btn_row2, '▲ 上移', lambda: self._move_status(-1)).pack(
            side='left', fill='x', expand=True, padx=(0, 3))
        self._make_btn(btn_row2, '▼ 下移', lambda: self._move_status(1)).pack(
            side='left', fill='x', expand=True, padx=(3, 0))


        # Right column: Editor + Preview
        right = tk.Frame(body, bg=self.PANEL, highlightbackground=self.BORDER, highlightthickness=1)
        right.grid(row=0, column=1, sticky='nsew')
        self.editor_canvas = tk.Canvas(right, bg=self.PANEL, highlightthickness=0, bd=0)
        editor_scroll = tk.Scrollbar(right, orient='vertical', command=self.editor_canvas.yview)
        editor_scroll.pack(side='right', fill='y')
        self.editor_canvas.pack(side='left', fill='both', expand=True)
        self.editor_canvas.configure(yscrollcommand=editor_scroll.set)
        right_inner = tk.Frame(self.editor_canvas, bg=self.PANEL, padx=12, pady=10)
        editor_window = self.editor_canvas.create_window(0, 0, anchor='nw', window=right_inner)
        right_inner.bind('<Configure>', lambda _e: self.editor_canvas.configure(scrollregion=self.editor_canvas.bbox('all')))
        self.editor_canvas.bind('<Configure>', lambda e: self.editor_canvas.itemconfigure(editor_window, width=e.width))
        def wheel(event):
            if event.num == 4:
                units = -1
            elif event.num == 5:
                units = 1
            else:
                units = -1 if event.delta > 0 else 1
            self.editor_canvas.yview_scroll(units * 3, 'units')
            return 'break'
        self._editor_wheel = wheel


        form = tk.Frame(right_inner, bg=self.PANEL)
        form.pack(fill='x')
        form.columnconfigure(1, weight=1)

        tk.Label(form, text='狀態名稱', bg=self.PANEL, fg=self.TEXT,
                 font=(self.FONT, 9, 'bold')).grid(row=0, column=0, sticky='w', pady=4, padx=(0, 8))
        self.entry_name = tk.Entry(
            form, textvariable=self.var_name, bg=self.BG, fg=self.TEXT,
            insertbackground=self.ACCENT, relief='flat',
            highlightbackground=self.BORDER, highlightcolor=self.ACCENT, highlightthickness=1,
            font=(self.FONT, 10),
        )
        self.entry_name.grid(row=0, column=1, sticky='ew', pady=4, ipady=3)

        tk.Label(form, text='螢幕顯示文字', bg=self.PANEL, fg=self.TEXT,
                 font=(self.FONT, 9, 'bold')).grid(row=1, column=0, sticky='w', pady=4, padx=(0, 8))
        disp_row = tk.Frame(form, bg=self.PANEL)
        disp_row.grid(row=1, column=1, sticky='ew', pady=4)
        self.entry_display = tk.Entry(
            disp_row, textvariable=self.var_display, bg=self.BG, fg=self.TEXT,
            insertbackground=self.ACCENT, relief='flat',
            highlightbackground=self.BORDER, highlightcolor=self.ACCENT, highlightthickness=1,
            font=(self.FONT, 10),
        )
        self.entry_display.pack(side='left', fill='x', expand=True, ipady=3)
        tk.Checkbutton(
            disp_row, text='同步名稱', variable=self.var_sync_display,
            command=self._on_sync_toggle,
            bg=self.PANEL, fg=self.MUTED, selectcolor=self.BG,
            activebackground=self.PANEL, activeforeground=self.TEXT,
            font=(self.FONT, 9), cursor='hand2',
        ).pack(side='left', padx=(8, 0))

        # Preview & Drop Zone
        tk.Frame(right_inner, bg=self.BORDER, height=1).pack(fill='x', pady=(8, 8))
        prev_hdr = tk.Frame(right_inner, bg=self.PANEL)
        prev_hdr.pack(fill='x', pady=(0, 4))
        tk.Label(prev_hdr, text='即時預覽（支援拖曳 PNG / JPG / GIF 匯入）',
                 bg=self.PANEL, fg=self.TEXT, font=(self.FONT, 9, 'bold')).pack(side='left')
        tk.Checkbutton(
            prev_hdr, text='疊加標籤與時鐘', variable=self.var_overlay_preview,
            command=self._refresh_preview_frame_only,
            bg=self.PANEL, fg=self.MUTED, selectcolor=self.BG,
            activebackground=self.PANEL, activeforeground=self.TEXT,
            font=(self.FONT, 9), cursor='hand2',
        ).pack(side='right')

        drop_wrap = tk.Frame(right_inner, bg=self.BORDER, padx=1, pady=1)
        drop_wrap.pack(pady=(2, 4))
        self.preview_canvas = tk.Canvas(
            drop_wrap, width=self.PREVIEW_W, height=self.PREVIEW_H,
            bg=self.BG, highlightthickness=0, bd=0,
        )
        self.preview_canvas.pack()

        tk.Label(right_inner, textvariable=self.var_meta, bg=self.PANEL, fg=self.MUTED,
                 font=(self.FONT, 9), anchor='w').pack(fill='x', pady=(2, 6))

        img_btns = tk.Frame(right_inner, bg=self.PANEL)
        img_btns.pack(fill='x')
        self._make_btn(img_btns, '選擇圖片 / 動畫 (PNG, JPG, GIF)…', self._browse_image).pack(side='left')

        def bind_editor_wheel(widget):
            for event in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
                widget.bind(event, self._editor_wheel, add='+')
            for child in widget.winfo_children():
                bind_editor_wheel(child)
        bind_editor_wheel(self.editor_canvas)

    def _make_btn(self, parent, text, command, accent=False, danger=False):
        bg = self.ACCENT if accent else self.BUTTON
        fg = self.INK if accent else (self.DANGER if danger else self.TEXT)
        hover = self.ACCENT_HOVER if accent else self.HOVER
        btn = tk.Button(
            parent, text=text, command=command,
            bg=bg, fg=fg, activebackground=hover, activeforeground=fg,
            relief='flat', overrelief='flat', borderwidth=0,
            highlightthickness=1, highlightbackground=self.BORDER, highlightcolor=self.ACCENT,
            font=(self.FONT, 9, 'bold'), padx=10, pady=4, cursor='hand2',
        )
        return btn

    def _bind_vars(self):
        self.var_name.trace_add('write', self._on_field_edited)
        self.var_display.trace_add('write', self._on_display_edited)

    def _select_initial_status(self):
        self._refresh_listbox()
        idx = 0
        for i, item in enumerate(self.working_statuses):
            if item['id'] == self.active_status_id:
                idx = i
                break
        self._select_index(idx)

    def _refresh_listbox(self):
        self.listbox.delete(0, 'end')
        for idx, item in enumerate(self.working_statuses):
            path = self.store.resolve_image_path(item)
            prefix = f'{idx + 1}. '
            suffix = '' if path.is_file() else ' [缺圖]'
            self.listbox.insert('end', f"{prefix}{item['name']}{suffix}")

    def _select_index(self, idx: int):
        if not self.working_statuses:
            return
        idx = max(0, min(idx, len(self.working_statuses) - 1))
        self._selected_index = idx
        self.listbox.selection_clear(0, 'end')
        self.listbox.selection_set(idx)
        self.listbox.see(idx)
        self._load_selected_into_fields()

    def _current_item(self) -> dict | None:
        if 0 <= self._selected_index < len(self.working_statuses):
            return self.working_statuses[self._selected_index]
        return None

    def _load_selected_into_fields(self):
        item = self._current_item()
        if not item:
            return
        self._loading_fields = True
        try:
            name = item.get('name', '')
            disp = item.get('display_text', name)
            sync = (disp == name)
            self.var_name.set(name)
            self.var_sync_display.set(sync)
            self.var_display.set(disp)
            self.entry_display.configure(state='disabled' if sync else 'normal')
        finally:
            self._loading_fields = False
        self._reload_preview()

    def _mark_dirty(self):
        self._dirty = True
        self.var_dirty.set('有未儲存的變更（點擊「儲存並套用」立即生效）')

    def _on_list_select(self, _event=None):
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = int(sel[0])
        if idx != self._selected_index:
            self._selected_index = idx
            self._load_selected_into_fields()

    def _on_sync_toggle(self):
        item = self._current_item()
        if not item:
            return
        sync = self.var_sync_display.get()
        self.entry_display.configure(state='disabled' if sync else 'normal')
        if sync:
            self._loading_fields = True
            self.var_display.set(self.var_name.get())
            self._loading_fields = False
            item['display_text'] = self.var_name.get()
            self._mark_dirty()
            self._refresh_preview_frame_only()

    def _on_field_edited(self, *_):
        if self._loading_fields:
            return
        item = self._current_item()
        if not item:
            return
        name = self.var_name.get()
        item['name'] = name
        if self.var_sync_display.get():
            self._loading_fields = True
            self.var_display.set(name)
            self._loading_fields = False
            item['display_text'] = name
        self._mark_dirty()
        self._refresh_listbox_row(self._selected_index)
        if self.var_overlay_preview.get():
            self._refresh_preview_frame_only()

    def _on_display_edited(self, *_):
        if self._loading_fields:
            return
        item = self._current_item()
        if not item:
            return
        item['display_text'] = self.var_display.get()
        self._mark_dirty()
        if self.var_overlay_preview.get():
            self._refresh_preview_frame_only()

    def _refresh_listbox_row(self, idx: int):
        if not (0 <= idx < len(self.working_statuses)):
            return
        item = self.working_statuses[idx]
        path = self.store.resolve_image_path(item)
        suffix = '' if path.is_file() else ' [缺圖]'
        self.listbox.delete(idx)
        self.listbox.insert(idx, f'{idx + 1}. {item["name"]}{suffix}')
        self.listbox.selection_set(idx)

    def _add_status(self):
        new_id = self.store.new_status_id()
        base_name = '新狀態'
        existing_names = {s['name'] for s in self.working_statuses}
        name = base_name
        num = 1
        while name in existing_names:
            num += 1
            name = f'{base_name} {num}'
        # New status owns its own copied image, even if the user never imports one.
        current = self._current_item()
        try:
            source = self.store.resolve_image_path(current) if current else None
            if source is not None and source.is_file():
                staged = self.store.stage_image(source, self._edit_dir)
            else:
                raise ValueError('目前狀態的圖片不存在，請先更換圖片。')
        except (OSError, ValueError) as exc:
            messagebox.showerror('新增狀態失敗', str(exc), parent=self)
            return
        entry = {
            'id': new_id,
            'name': name,
            'display_text': name,
            'image_file': str(staged),
        }
        insert_at = min(self._selected_index + 1, len(self.working_statuses))
        self.working_statuses.insert(insert_at, entry)
        self._mark_dirty()
        self._refresh_listbox()
        self._select_index(insert_at)
        self.entry_name.focus_set()
        self.entry_name.selection_range(0, 'end')

    def _delete_status(self):
        if len(self.working_statuses) <= 1:
            messagebox.showwarning('無法刪除', '至少須保留一個狀態。', parent=self)
            return
        item = self._current_item()
        if not item:
            return
        if not messagebox.askyesno('確認刪除', f'確定要刪除狀態「{item["name"]}」嗎？', parent=self):
            return
        self.working_statuses.pop(self._selected_index)
        self._mark_dirty()
        self._refresh_listbox()
        self._select_index(min(self._selected_index, len(self.working_statuses) - 1))

    def _move_status(self, delta: int):
        idx = self._selected_index
        target = idx + delta
        if not (0 <= target < len(self.working_statuses)):
            return
        self.working_statuses[idx], self.working_statuses[target] = (
            self.working_statuses[target],
            self.working_statuses[idx],
        )
        self._mark_dirty()
        self._refresh_listbox()
        self._select_index(target)

    def _browse_image(self):
        path = filedialog.askopenfilename(
            parent=self,
            title='選擇狀態圖片或 GIF 動畫',
            filetypes=[
                ('支援的圖片/動畫', '*.png;*.jpg;*.jpeg;*.gif'),
                ('PNG 圖片', '*.png'),
                ('JPG 圖片', '*.jpg;*.jpeg'),
                ('GIF 動畫', '*.gif'),
            ],
        )
        if path:
            self._import_image_path(Path(path))

    def _on_files_dropped(self, paths: list[str]):
        if not paths:
            return
        for raw in paths:
            p = Path(raw)
            if p.suffix.lower() in IMAGE_EXTENSIONS:
                self._import_image_path(p)
                return
        messagebox.showwarning(
            '不支援的檔案格式',
            '請拖曳 PNG、JPG 或 GIF 圖片檔案。',
            parent=self,
        )

    def _import_image_path(self, source_path: Path):
        item = self._current_item()
        if not item:
            return
        try:
            stored_name = str(self.store.stage_image(source_path, self._edit_dir))
        except Exception as exc:
            messagebox.showerror('圖片匯入失敗', str(exc), parent=self)
            return
        item['image_file'] = stored_name
        self._mark_dirty()
        self._refresh_listbox_row(self._selected_index)
        self._reload_preview()

    def _stop_preview_timer(self):
        if self._preview_after_id is not None:
            try:
                self.after_cancel(self._preview_after_id)
            except Exception:
                pass
            self._preview_after_id = None

    def _clear_preview_resources(self):
        self._stop_preview_timer()
        for frame in self._preview_frames:
            try:
                frame.close()
            except Exception:
                pass
        self._preview_frames = []
        self._preview_durations = []
        self._preview_photo = None
        self._preview_index = 0

    def _reload_preview(self):
        self._clear_preview_resources()
        item = self._current_item()
        if not item:
            return
        path = self.store.resolve_image_path(item)
        try:
            frames, durations, meta = load_fitted_frames(
                path, W, H,
                stabilize_background=self.original_config.get('stable_background', True),
            )
            self._preview_frames = frames
            self._preview_durations = durations
            sw, sh = meta['source_size']
            self.var_meta.set(
                f"格式: {meta['format']} ({meta['frame_count']} 幀) · 原圖: {sw}×{sh}"
            )
        except Exception as exc:
            label = item.get('display_text') or item.get('name', '')
            self._preview_frames = [make_error_image(label, str(exc))]
            self._preview_durations = [500]
            self.var_meta.set(f'圖片錯誤：{exc}')
        self._show_preview_frame(0)

    def _refresh_preview_frame_only(self):
        if not self._preview_frames:
            return
        self._stop_preview_timer()
        self._show_preview_frame(self._preview_index % len(self._preview_frames))

    def _show_preview_frame(self, idx: int):
        self._stop_preview_timer()
        if not self._preview_frames or not self.winfo_exists():
            return
        item = self._current_item()
        if not item:
            return
        idx = idx % len(self._preview_frames)
        self._preview_index = idx
        frame = self._preview_frames[idx]
        if self.var_overlay_preview.get():
            disp = (item.get('display_text') or item.get('name') or '').strip()
            frame = render_usb_display(frame, disp, datetime.now())
        thumb = frame.resize((self.PREVIEW_W, self.PREVIEW_H), Image.Resampling.NEAREST)
        photo = ImageTk.PhotoImage(thumb, master=self.preview_canvas)
        self._preview_photo = photo
        self.preview_canvas.delete('all')
        self.preview_canvas.create_image(0, 0, anchor='nw', image=photo)

        if len(self._preview_frames) > 1:
            dur = self._preview_durations[idx] if idx < len(self._preview_durations) else 100
            self._preview_after_id = self.after(dur, lambda: self._show_preview_frame(idx + 1))

    def _on_save(self):
        if not self.working_statuses:
            messagebox.showwarning('無法儲存', '至少需要一個狀態。', parent=self)
            return

        seen_names = set()
        for idx, item in enumerate(self.working_statuses):
            name = str(item.get('name') or '').strip()
            if not name:
                messagebox.showwarning('欄位不可為空', f'第 {idx + 1} 個狀態的「狀態名稱」不能為空。', parent=self)
                self._select_index(idx)
                self.entry_name.focus_set()
                return
            try:
                self.store.validate_status_name(name)
                key = self.store.filename_key(name)
                if key in seen_names:
                    raise ValueError(f'狀態名稱重複：「{name}」')
                seen_names.add(key)
            except ValueError as exc:
                messagebox.showwarning('狀態名稱無效', str(exc), parent=self)
                self._select_index(idx)
                self.entry_name.focus_set()
                return
            item['name'] = name
            disp = str(item.get('display_text') or '').strip()
            item['display_text'] = disp or name

        new_cfg = copy.deepcopy(self.original_config)
        new_cfg['statuses'] = copy.deepcopy(self.working_statuses)
        valid_ids = {s['id'] for s in new_cfg['statuses']}
        if self.active_status_id in valid_ids:
            new_cfg['active_status_id'] = self.active_status_id
        else:
            # Prefer currently selected item if active was deleted
            cur = self._current_item()
            new_cfg['active_status_id'] = cur['id'] if cur else new_cfg['statuses'][0]['id']

        try:
            new_cfg = self.store.commit_statuses(new_cfg, self.original_config)
        except Exception as exc:
            messagebox.showerror('儲存失敗', f'無法寫入設定檔：{exc}', parent=self)
            return

        self._clear_preview_resources()
        self.destroy()
        self.on_apply(new_cfg)

    def _on_cancel(self):
        if self._dirty:
            if not messagebox.askyesno('放棄變更', '有尚未儲存的變更，確定要關閉嗎？', parent=self):
                return
        # Cancel discards only temporary editing copies; live images remain unchanged.
        self._clear_preview_resources()
        self.destroy()

    def _on_destroy(self, event):
        if event.widget is self:
            self._clear_preview_resources()
            self._edit_temp.cleanup()

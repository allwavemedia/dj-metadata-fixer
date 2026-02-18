#!/usr/bin/env python3
"""
DJ Metadata Fixer — GUI Application

A modern desktop app for cleaning YouTube/social-media music filenames,
writing proper metadata tags, and renaming files for DJ software
(Rekordbox, Serato, Traktor).

Supports:
  • Folder scanning (bulk load)
  • Individual file selection
  • Inline editable Artist / Title fields
  • Per-row Edit dialog for full metadata control
  • Manual file entry (browse + type metadata from scratch)

Built with customtkinter for a clean dark-mode interface.
"""

import os
import threading
import customtkinter as ctk
from tkinter import filedialog, END

try:
    from dj_metadata_fixer.metadata_engine import (
        scan_directory,
        parse_filename,
        safe_filename,
        write_tags,
        MEDIA_EXTENSIONS,
        TagData, read_tags, write_tag_data, validate_tag_data,
    )
except ModuleNotFoundError:
    from metadata_engine import (
        scan_directory,
        parse_filename,
        safe_filename,
        write_tags,
        MEDIA_EXTENSIONS,
        TagData, read_tags, write_tag_data, validate_tag_data,
    )

# ─── Theme ──────────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

BG_DARK = "#1a1a2e"
BG_CARD = "#16213e"
ACCENT = "#0f3460"
HIGHLIGHT = "#e94560"
TEXT_PRIMARY = "#eaeaea"
TEXT_DIM = "#8d99ae"
SUCCESS = "#2ecc71"
WARNING = "#f39c12"
ERROR_CLR = "#e74c3c"

MEDIA_FILETYPES = [
    ("Media files", " ".join(f"*{e}" for e in sorted(MEDIA_EXTENSIONS))),
    ("MP4", "*.mp4"), ("MKV", "*.mkv"), ("WebM", "*.webm"),
    ("MP3", "*.mp3"), ("M4A", "*.m4a"), ("All files", "*.*"),
]


# ─── FileRow ────────────────────────────────────────────────────────────────
class FileRow:
    """Data + widget references for one file in the table."""

    def __init__(self, filepath: str, artist: str, title: str, ext: str,
                 original: str):
        self.filepath = filepath
        self.original = original
        self.ext = ext
        self.artist_var = ctk.StringVar(value=artist)
        self.title_var = ctk.StringVar(value=title)
        self.status = "pending"
        self.widgets: dict = {}

    @property
    def artist(self):
        return self.artist_var.get().strip()

    @property
    def title(self):
        return self.title_var.get().strip()

    def computed_new_name(self):
        if self.artist and self.title:
            return safe_filename(f"{self.artist} - {self.title}{self.ext}")
        return self.original


# ─── Edit Dialog ────────────────────────────────────────────────────────────
class EditDialog(ctk.CTkToplevel):
    """Modal dialog for full metadata editing on a single file."""

    def __init__(self, parent, row: FileRow):
        super().__init__(parent)
        self.row = row
        self.result = None  # will be set if user clicks Save

        self.title(f"Edit Metadata — {row.original}")
        self.geometry("560x380")
        self.resizable(False, False)
        self.configure(fg_color=BG_DARK)
        self.transient(parent)
        self.grab_set()

        self._build()
        # Centre on parent
        self.update_idletasks()
        px = parent.winfo_x() + (parent.winfo_width() - 560) // 2
        py = parent.winfo_y() + (parent.winfo_height() - 380) // 2
        self.geometry(f"+{px}+{py}")

    def _build(self):
        pad = dict(padx=20, pady=(8, 0), anchor="w")

        # File path (read-only)
        ctk.CTkLabel(self, text="File", font=ctk.CTkFont(size=11, weight="bold"),
                      text_color=TEXT_DIM).pack(**pad)
        path_entry = ctk.CTkEntry(
            self, width=520, height=32, font=ctk.CTkFont(size=11),
            fg_color=ACCENT, border_color=ACCENT, text_color=TEXT_DIM,
            corner_radius=6,
        )
        path_entry.pack(padx=20, pady=(2, 0))
        path_entry.insert(0, self.row.filepath)
        path_entry.configure(state="disabled")

        # Artist
        ctk.CTkLabel(self, text="Artist", font=ctk.CTkFont(size=11, weight="bold"),
                      text_color=TEXT_DIM).pack(**pad)
        self.artist_entry = ctk.CTkEntry(
            self, width=520, height=34, font=ctk.CTkFont(size=13),
            fg_color=ACCENT, border_color=HIGHLIGHT, text_color=TEXT_PRIMARY,
            corner_radius=6,
        )
        self.artist_entry.pack(padx=20, pady=(2, 0))
        self.artist_entry.insert(0, self.row.artist)

        # Title
        ctk.CTkLabel(self, text="Title", font=ctk.CTkFont(size=11, weight="bold"),
                      text_color=TEXT_DIM).pack(**pad)
        self.title_entry = ctk.CTkEntry(
            self, width=520, height=34, font=ctk.CTkFont(size=13),
            fg_color=ACCENT, border_color=HIGHLIGHT, text_color=TEXT_PRIMARY,
            corner_radius=6,
        )
        self.title_entry.pack(padx=20, pady=(2, 0))
        self.title_entry.insert(0, self.row.title)

        # Preview
        ctk.CTkLabel(self, text="Will rename to:", font=ctk.CTkFont(size=11),
                      text_color=TEXT_DIM).pack(padx=20, pady=(14, 0), anchor="w")
        self.preview_label = ctk.CTkLabel(
            self, text="", font=ctk.CTkFont(size=12, weight="bold"),
            text_color=SUCCESS, wraplength=520, anchor="w",
        )
        self.preview_label.pack(padx=20, pady=(2, 0), anchor="w")
        self._update_preview()

        self.artist_entry.bind("<KeyRelease>", lambda _: self._update_preview())
        self.title_entry.bind("<KeyRelease>", lambda _: self._update_preview())

        # Buttons
        btn_frame = ctk.CTkFrame(self, fg_color=BG_DARK)
        btn_frame.pack(fill="x", padx=20, pady=(18, 16))

        ctk.CTkButton(
            btn_frame, text="Cancel", width=100, height=34,
            font=ctk.CTkFont(size=13), fg_color=ACCENT, hover_color="#1a4a7a",
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_frame, text="Save", width=100, height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=SUCCESS, hover_color="#27ae60", text_color="#1a1a2e",
            command=self._save,
        ).pack(side="right")

    def _update_preview(self):
        a = self.artist_entry.get().strip()
        t = self.title_entry.get().strip()
        ext = self.row.ext
        if a and t:
            self.preview_label.configure(text=safe_filename(f"{a} - {t}{ext}"))
        else:
            self.preview_label.configure(text="(need both Artist and Title)")

    def _save(self):
        a = self.artist_entry.get().strip()
        t = self.title_entry.get().strip()
        if a and t:
            self.result = (a, t)
            self.row.artist_var.set(a)
            self.row.title_var.set(t)
        self.destroy()


# ─── Manual Add Dialog ──────────────────────────────────────────────────────
class ManualAddDialog(ctk.CTkToplevel):
    """Dialog to pick a file and manually enter Artist / Title."""

    def __init__(self, parent):
        super().__init__(parent)
        self.result = None  # (filepath, artist, title) or None

        self.title("Add File Manually")
        self.geometry("560x340")
        self.resizable(False, False)
        self.configure(fg_color=BG_DARK)
        self.transient(parent)
        self.grab_set()

        self._build()
        self.update_idletasks()
        px = parent.winfo_x() + (parent.winfo_width() - 560) // 2
        py = parent.winfo_y() + (parent.winfo_height() - 340) // 2
        self.geometry(f"+{px}+{py}")

    def _build(self):
        pad = dict(padx=20, pady=(8, 0), anchor="w")

        ctk.CTkLabel(self, text="File", font=ctk.CTkFont(size=11, weight="bold"),
                      text_color=TEXT_DIM).pack(**pad)

        file_frame = ctk.CTkFrame(self, fg_color=BG_DARK)
        file_frame.pack(fill="x", padx=20, pady=(2, 0))

        self.file_var = ctk.StringVar()
        self.file_entry = ctk.CTkEntry(
            file_frame, textvariable=self.file_var, height=32,
            font=ctk.CTkFont(size=11), fg_color=ACCENT, border_color=ACCENT,
            text_color=TEXT_PRIMARY, corner_radius=6,
        )
        self.file_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

        ctk.CTkButton(
            file_frame, text="Browse", width=80, height=32,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=HIGHLIGHT, hover_color="#c0392b",
            command=self._pick_file,
        ).pack(side="left")

        # Artist
        ctk.CTkLabel(self, text="Artist", font=ctk.CTkFont(size=11, weight="bold"),
                      text_color=TEXT_DIM).pack(**pad)
        self.artist_entry = ctk.CTkEntry(
            self, width=520, height=34, font=ctk.CTkFont(size=13),
            fg_color=ACCENT, border_color=HIGHLIGHT, text_color=TEXT_PRIMARY,
            corner_radius=6, placeholder_text="e.g. Drake",
        )
        self.artist_entry.pack(padx=20, pady=(2, 0))

        # Title
        ctk.CTkLabel(self, text="Title", font=ctk.CTkFont(size=11, weight="bold"),
                      text_color=TEXT_DIM).pack(**pad)
        self.title_entry = ctk.CTkEntry(
            self, width=520, height=34, font=ctk.CTkFont(size=13),
            fg_color=ACCENT, border_color=HIGHLIGHT, text_color=TEXT_PRIMARY,
            corner_radius=6, placeholder_text="e.g. God's Plan (Official Video)",
        )
        self.title_entry.pack(padx=20, pady=(2, 0))

        # Buttons
        btn_frame = ctk.CTkFrame(self, fg_color=BG_DARK)
        btn_frame.pack(fill="x", padx=20, pady=(24, 16))

        ctk.CTkButton(
            btn_frame, text="Cancel", width=100, height=34,
            font=ctk.CTkFont(size=13), fg_color=ACCENT, hover_color="#1a4a7a",
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_frame, text="Add", width=100, height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=SUCCESS, hover_color="#27ae60", text_color="#1a1a2e",
            command=self._add,
        ).pack(side="right")

    def _pick_file(self):
        path = filedialog.askopenfilename(
            title="Select a media file",
            filetypes=MEDIA_FILETYPES,
        )
        if path:
            self.file_var.set(path)
            # Auto-parse filename to pre-fill Artist/Title
            fname = os.path.basename(path)
            artist, title, _ = parse_filename(fname)
            if artist and not self.artist_entry.get().strip():
                self.artist_entry.insert(0, artist)
            if title and not self.title_entry.get().strip():
                self.title_entry.insert(0, title)

    def _add(self):
        fp = self.file_var.get().strip()
        a = self.artist_entry.get().strip()
        t = self.title_entry.get().strip()
        if fp and os.path.isfile(fp):
            self.result = (fp, a, t)
        self.destroy()


# ─── Main Application ──────────────────────────────────────────────────────
class App(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("DJ Metadata Fixer")
        self.geometry("1400x860")
        self.minsize(1060, 620)
        self.configure(fg_color=BG_DARK)

        self.rows: list[FileRow] = []
        self._processing = False
        self._loaded_paths: set[str] = set()  # track loaded files to avoid duplicates

        self._build_ui()

    # ─── UI Construction ────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Top bar ─────────────────────────────────────────────────────
        top = ctk.CTkFrame(self, fg_color=BG_CARD, corner_radius=0, height=60)
        top.pack(fill="x")
        top.pack_propagate(False)

        ctk.CTkLabel(
            top, text="DJ Metadata Fixer",
            font=ctk.CTkFont(size=22, weight="bold"), text_color=HIGHLIGHT,
        ).pack(side="left", padx=20)

        ctk.CTkLabel(
            top, text="Tag & rename music files for Rekordbox / Serato / Traktor",
            font=ctk.CTkFont(size=13), text_color=TEXT_DIM,
        ).pack(side="left", padx=10)

        # ── Controls bar ────────────────────────────────────────────────
        controls = ctk.CTkFrame(self, fg_color=BG_DARK, height=50)
        controls.pack(fill="x", padx=16, pady=(12, 4))
        controls.pack_propagate(False)

        self.dir_var = ctk.StringVar(value="")
        self.dir_entry = ctk.CTkEntry(
            controls, textvariable=self.dir_var,
            placeholder_text="Folder path — or use the buttons to the right ➜",
            font=ctk.CTkFont(size=13), height=38, corner_radius=8,
            fg_color=ACCENT, border_color=ACCENT, text_color=TEXT_PRIMARY,
        )
        self.dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.browse_folder_btn = ctk.CTkButton(
            controls, text="📁 Open Folder", width=130, height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=HIGHLIGHT, hover_color="#c0392b",
            command=self._browse_folder,
        )
        self.browse_folder_btn.pack(side="left", padx=(0, 4))

        self.browse_files_btn = ctk.CTkButton(
            controls, text="📄 Add Files", width=120, height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=ACCENT, hover_color="#1a4a7a",
            command=self._browse_files,
        )
        self.browse_files_btn.pack(side="left", padx=(0, 4))

        self.manual_add_btn = ctk.CTkButton(
            controls, text="＋ Manual", width=100, height=38,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2d3436", hover_color="#636e72",
            command=self._manual_add,
        )
        self.manual_add_btn.pack(side="left", padx=(0, 4))

        self.clear_btn = ctk.CTkButton(
            controls, text="Clear", width=70, height=38,
            font=ctk.CTkFont(size=12),
            fg_color="#2d3436", hover_color="#636e72", text_color=TEXT_DIM,
            command=self._clear_table,
        )
        self.clear_btn.pack(side="left")

        # ── Action bar ──────────────────────────────────────────────────
        action_bar = ctk.CTkFrame(self, fg_color=BG_DARK, height=44)
        action_bar.pack(fill="x", padx=16, pady=(4, 4))
        action_bar.pack_propagate(False)

        self.summary_label = ctk.CTkLabel(
            action_bar, text="No files loaded",
            font=ctk.CTkFont(size=13), text_color=TEXT_DIM,
        )
        self.summary_label.pack(side="left")

        self.process_btn = ctk.CTkButton(
            action_bar, text="Process All", width=140, height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=SUCCESS, hover_color="#27ae60", text_color="#1a1a2e",
            command=self._process_all, state="disabled",
        )
        self.process_btn.pack(side="right", padx=(8, 0))

        self.select_all_var = ctk.BooleanVar(value=True)
        self.select_all_cb = ctk.CTkCheckBox(
            action_bar, text="Select All",
            variable=self.select_all_var,
            font=ctk.CTkFont(size=12), text_color=TEXT_DIM,
            command=self._toggle_select_all,
            checkbox_width=20, checkbox_height=20,
            fg_color=HIGHLIGHT, hover_color="#c0392b",
        )
        self.select_all_cb.pack(side="right", padx=(8, 16))

        # ── Table header ────────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color=ACCENT, corner_radius=0, height=36)
        header.pack(fill="x", padx=16, pady=(4, 0))
        header.pack_propagate(False)

        cols = [
            ("", 40), ("#", 36), ("Original Filename", 300),
            ("Artist", 200), ("Title", 270), ("New Filename", 270),
            ("", 50), ("Status", 70),
        ]
        for text, w in cols:
            ctk.CTkLabel(
                header, text=text, width=w, anchor="w",
                font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_PRIMARY,
            ).pack(side="left", padx=3)

        # ── Scrollable table ────────────────────────────────────────────
        self.table_frame = ctk.CTkScrollableFrame(
            self, fg_color=BG_DARK,
            scrollbar_button_color=ACCENT,
            scrollbar_button_hover_color=HIGHLIGHT,
        )
        self.table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 4))

        # ── Progress ────────────────────────────────────────────────────
        self.progress = ctk.CTkProgressBar(
            self, height=6, corner_radius=3,
            fg_color=ACCENT, progress_color=HIGHLIGHT,
        )
        self.progress.pack(fill="x", padx=16, pady=(0, 4))
        self.progress.set(0)

        # ── Log ─────────────────────────────────────────────────────────
        ctk.CTkLabel(
            self, text="Log", anchor="w",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=TEXT_DIM,
        ).pack(fill="x", padx=20, pady=(4, 0))

        self.log_box = ctk.CTkTextbox(
            self, height=110, font=ctk.CTkFont(family="Menlo", size=11),
            fg_color=BG_CARD, text_color=TEXT_DIM, corner_radius=8,
            state="disabled",
        )
        self.log_box.pack(fill="x", padx=16, pady=(2, 12))

    # ─── Loading actions ────────────────────────────────────────────────────

    def _browse_folder(self):
        """Open a folder and scan for media files (bulk)."""
        path = filedialog.askdirectory(title="Select music folder")
        if not path:
            return
        self.dir_var.set(path)
        self._log(f"Scanning folder: {path}")

        files = scan_directory(path)
        added = self._add_files(files)
        self._log(f"Added {added} files from folder.")

    def _browse_files(self):
        """Pick individual media files."""
        paths = filedialog.askopenfilenames(
            title="Select media files",
            filetypes=MEDIA_FILETYPES,
        )
        if not paths:
            return
        added = self._add_files(list(paths))
        self._log(f"Added {added} file(s).")

    def _manual_add(self):
        """Open the Manual Add dialog to browse & type metadata from scratch."""
        dlg = ManualAddDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            fp, artist, title = dlg.result
            if fp in self._loaded_paths:
                self._log(f"Already loaded: {os.path.basename(fp)}")
                return
            fname = os.path.basename(fp)
            _, _, ext = parse_filename(fname)
            row = FileRow(fp, artist, title, ext, fname)
            self.rows.append(row)
            self._loaded_paths.add(fp)
            self._render_table()
            self._update_summary()
            self._log(f"Manually added: {fname}")

    def _add_files(self, filepaths: list[str]) -> int:
        """Add files to the table, skipping duplicates. Returns count added."""
        added = 0
        for fpath in filepaths:
            if fpath in self._loaded_paths:
                continue
            fname = os.path.basename(fpath)
            _, ext = os.path.splitext(fname)
            if ext.lower() not in MEDIA_EXTENSIONS:
                continue
            artist, title, ext = parse_filename(fname)
            row = FileRow(fpath, artist or '', title or '', ext, fname)
            self.rows.append(row)
            self._loaded_paths.add(fpath)
            added += 1

        if added:
            self._render_table()
            self._update_summary()
        return added

    def _update_summary(self):
        n = len(self.rows)
        self.summary_label.configure(text=f"{n} file{'s' if n != 1 else ''} loaded")
        self.process_btn.configure(state="normal" if n else "disabled")

    def _clear_table(self):
        for w in self.table_frame.winfo_children():
            w.destroy()
        self.rows.clear()
        self._loaded_paths.clear()
        self.process_btn.configure(state="disabled")
        self.progress.set(0)
        self.summary_label.configure(text="No files loaded")
        self._log("Table cleared.")

    # ─── Table rendering ────────────────────────────────────────────────────

    def _render_table(self):
        for w in self.table_frame.winfo_children():
            w.destroy()

        for i, row in enumerate(self.rows):
            bg = BG_CARD if i % 2 == 0 else BG_DARK
            frame = ctk.CTkFrame(self.table_frame, fg_color=bg, corner_radius=0, height=38)
            frame.pack(fill="x", pady=1)
            frame.pack_propagate(False)

            # Checkbox
            cb_var = ctk.BooleanVar(value=True)
            ctk.CTkCheckBox(
                frame, text="", variable=cb_var,
                width=40, checkbox_width=18, checkbox_height=18,
                fg_color=HIGHLIGHT, hover_color="#c0392b",
            ).pack(side="left", padx=3)
            row.widgets['selected'] = cb_var

            # Row number
            ctk.CTkLabel(
                frame, text=str(i + 1), width=36, anchor="w",
                font=ctk.CTkFont(size=11), text_color=TEXT_DIM,
            ).pack(side="left", padx=3)

            # Original filename
            disp = row.original if len(row.original) <= 42 else row.original[:39] + "…"
            ctk.CTkLabel(
                frame, text=disp, width=300, anchor="w",
                font=ctk.CTkFont(size=11), text_color=TEXT_PRIMARY,
            ).pack(side="left", padx=3)

            # Editable artist
            ctk.CTkEntry(
                frame, textvariable=row.artist_var, width=200, height=28,
                font=ctk.CTkFont(size=11), fg_color=ACCENT,
                border_color=ACCENT, text_color=TEXT_PRIMARY, corner_radius=4,
            ).pack(side="left", padx=3)

            # Editable title
            ctk.CTkEntry(
                frame, textvariable=row.title_var, width=270, height=28,
                font=ctk.CTkFont(size=11), fg_color=ACCENT,
                border_color=ACCENT, text_color=TEXT_PRIMARY, corner_radius=4,
            ).pack(side="left", padx=3)

            # Preview new filename
            preview = row.computed_new_name()
            disp_new = preview if len(preview) <= 38 else preview[:35] + "…"
            new_label = ctk.CTkLabel(
                frame, text=disp_new, width=270, anchor="w",
                font=ctk.CTkFont(size=11), text_color=SUCCESS,
            )
            new_label.pack(side="left", padx=3)
            row.widgets['new_name_label'] = new_label

            # Edit button
            ctk.CTkButton(
                frame, text="✎", width=44, height=26,
                font=ctk.CTkFont(size=13), fg_color=ACCENT, hover_color="#1a4a7a",
                corner_radius=4, command=lambda r=row: self._open_edit(r),
            ).pack(side="left", padx=3)

            # Status
            status_label = ctk.CTkLabel(
                frame, text="—", width=70, anchor="center",
                font=ctk.CTkFont(size=11, weight="bold"), text_color=TEXT_DIM,
            )
            status_label.pack(side="left", padx=3)
            row.widgets['status_label'] = status_label
            row.widgets['frame'] = frame

            # Live preview updates
            row.artist_var.trace_add("write", lambda *_, r=row: self._on_edit(r))
            row.title_var.trace_add("write", lambda *_, r=row: self._on_edit(r))

    def _on_edit(self, row: FileRow):
        new = row.computed_new_name()
        disp = new if len(new) <= 38 else new[:35] + "…"
        label = row.widgets.get('new_name_label')
        if label:
            label.configure(text=disp)

    def _open_edit(self, row: FileRow):
        """Open the full Edit dialog for a row."""
        dlg = EditDialog(self, row)
        self.wait_window(dlg)
        # The dialog already updates the row's StringVars on Save,
        # which triggers _on_edit via the trace.

    def _toggle_select_all(self):
        val = self.select_all_var.get()
        for row in self.rows:
            cb_var = row.widgets.get('selected')
            if cb_var:
                cb_var.set(val)

    # ─── Processing ─────────────────────────────────────────────────────────

    def _process_all(self):
        if self._processing:
            return
        selected = [r for r in self.rows
                    if r.widgets.get('selected', ctk.BooleanVar(value=False)).get()]
        if not selected:
            self._log("No files selected.")
            return

        self._processing = True
        self.process_btn.configure(state="disabled", text="Processing…")
        self.browse_folder_btn.configure(state="disabled")
        self.browse_files_btn.configure(state="disabled")
        self.manual_add_btn.configure(state="disabled")
        self.clear_btn.configure(state="disabled")
        self.progress.set(0)

        thread = threading.Thread(target=self._process_worker, args=(selected,), daemon=True)
        thread.start()

    def _process_worker(self, selected: list[FileRow]):
        total = len(selected)
        tagged = renamed = errors = 0

        for i, row in enumerate(selected):
            self.after(0, lambda r=row: self._set_row_status(r, "processing", "…"))

            artist, title, filepath = row.artist, row.title, row.filepath

            if not artist or not title:
                self.after(0, lambda r=row: self._set_row_status(r, "error", "SKIP"))
                self._log_safe(f"Skipped (empty fields): {row.original}")
                errors += 1
                self.after(0, lambda v=(i + 1) / total: self.progress.set(v))
                continue

            # Tag
            ok, err = write_tags(filepath, artist, title)
            if ok:
                tagged += 1
            else:
                self._log_safe(f"Tag error: {row.original}: {err}")

            # Rename
            ext = row.ext
            new_filename = safe_filename(f"{artist} - {title}{ext}")
            filename = os.path.basename(filepath)
            directory = os.path.dirname(filepath)
            did_rename = False

            if new_filename != filename:
                new_fp = os.path.join(directory, new_filename)
                if os.path.exists(new_fp) and os.path.abspath(new_fp) != os.path.abspath(filepath):
                    self._log_safe(f"Collision: {new_filename}")
                    errors += 1
                else:
                    try:
                        os.rename(filepath, new_fp)
                        # Update tracked path
                        self._loaded_paths.discard(filepath)
                        self._loaded_paths.add(new_fp)
                        row.filepath = new_fp
                        did_rename = True
                        renamed += 1
                    except OSError as e:
                        self._log_safe(f"Rename error: {e}")
                        errors += 1
            else:
                did_rename = True
                renamed += 1

            if ok and did_rename:
                self.after(0, lambda r=row: self._set_row_status(r, "done", "✓"))
            elif ok:
                self.after(0, lambda r=row: self._set_row_status(r, "done", "TAG"))
            else:
                self.after(0, lambda r=row: self._set_row_status(r, "error", "ERR"))
                errors += 1

            self.after(0, lambda v=(i + 1) / total: self.progress.set(v))

        summary = f"Done — Tagged: {tagged}, Renamed: {renamed}, Errors: {errors}"
        self._log_safe(summary)
        self.after(0, lambda: self.summary_label.configure(text=summary))
        self.after(0, self._restore_buttons)
        self._processing = False

    def _restore_buttons(self):
        self.process_btn.configure(state="normal", text="Process All")
        self.browse_folder_btn.configure(state="normal")
        self.browse_files_btn.configure(state="normal")
        self.manual_add_btn.configure(state="normal")
        self.clear_btn.configure(state="normal")

    def _set_row_status(self, row: FileRow, status: str, text: str):
        label = row.widgets.get('status_label')
        if not label:
            return
        colors = {"processing": WARNING, "done": SUCCESS, "error": ERROR_CLR}
        label.configure(text=text, text_color=colors.get(status, TEXT_DIM))

    # ─── Logging ────────────────────────────────────────────────────────────

    def _log(self, msg: str):
        self.log_box.configure(state="normal")
        self.log_box.insert(END, msg + "\n")
        self.log_box.see(END)
        self.log_box.configure(state="disabled")

    def _log_safe(self, msg: str):
        self.after(0, lambda: self._log(msg))


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()

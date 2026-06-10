#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║          ULTRATUBE STUDIO PRO  ·  v2.0.0                    ║
║  Downloader · Converter · Transcriber · AI · Analytics      ║
╚══════════════════════════════════════════════════════════════╝
"""

import os, sys, time, threading, json, re, shutil, subprocess
import sqlite3, hashlib, math, random, csv, platform
from pathlib import Path
from io import BytesIO
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Optional, List, Dict, Any

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import customtkinter as ctk
from PIL import Image, ImageTk, ImageDraw, ImageFilter, ImageFont
import requests
import yt_dlp

# ──────────────────────────────────────────────────────────────
#  OPTIONAL IMPORTS  (gracefully degraded if missing)
# ──────────────────────────────────────────────────────────────
try:
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False

try:
    import faster_whisper
    HAS_WHISPER = True
except ImportError:
    try:
        import whisper
        HAS_WHISPER = True
        faster_whisper = None
    except ImportError:
        HAS_WHISPER = False
        faster_whisper = None

try:
    import openpyxl
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    from reportlab.pdfgen import canvas as rlcanvas
    from reportlab.lib.pagesizes import A4
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

# ──────────────────────────────────────────────────────────────
#  THEME  —  Cyberpunk Hacker Aesthetic
# ──────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# Core Palette
BG          = "#050508"
BG2         = "#080810"
SURFACE     = "#0D0D1A"
CARD        = "#111120"
CARD2       = "#161628"
CARD3       = "#1C1C35"
GLASS       = "#12122080"

# Neon Accents
NEON_GREEN  = "#00FF88"
NEON_CYAN   = "#00F0FF"
NEON_PURPLE = "#B84EFF"
NEON_PINK   = "#FF2D78"
NEON_ORANGE = "#FF6B2B"
NEON_YELLOW = "#FFE000"
NEON_BLUE   = "#2979FF"

# Semantic
ACCENT      = "#00F0FF"
ACCENT2     = "#B84EFF"
ACCENT3     = "#00FF88"
SUCCESS     = "#00FF88"
WARNING     = "#FFE000"
DANGER      = "#FF2D78"
INFO        = "#2979FF"

# Text
TEXT        = "#E8E8FF"
TEXT2       = "#A0A0C0"
MUTED       = "#505070"
BORDER      = "#1E1E3A"
BORDER2     = "#2A2A4A"

# Glow CSS-like strings for reference
GLOW_GREEN  = "#00FF88"
GLOW_CYAN   = "#00F0FF"

FONT_MONO   = "Courier New"
FONT_HEAD   = "Courier New"
FONT_BODY   = "Courier New"

# ──────────────────────────────────────────────────────────────
#  UTILITIES
# ──────────────────────────────────────────────────────────────

def fmt_size(b: float) -> str:
    if b <= 0: return "0 B"
    for u in ("B","KB","MB","GB","TB"):
        if b < 1024: return f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} PB"

def fmt_time(s: float) -> str:
    if s <= 0 or s > 86400: return "--:--"
    m, s = divmod(int(s), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"

def fmt_dur(s) -> str:
    if not s: return "0s"
    s = int(s)
    m, sec = divmod(s, 60)
    h, m   = divmod(m, 60)
    return f"{h}h {m:02d}m {sec:02d}s" if h else f"{m}m {sec:02d}s"

def sanitize_filename(name: str) -> str:
    name = re.sub(r'[\\/*?:"<>|]', "_", name)
    return name[:200]

def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None

def validate_url(url: str) -> bool:
    pattern = re.compile(
        r'^(https?://)?(www\.)?(youtube\.com|youtu\.be|m\.youtube\.com)'
        r'/(watch\?v=|shorts/|playlist\?list=|channel/|@|c/|user/)?'
        r'[\w\-_=%&?./]+'
    )
    return bool(pattern.match(url.strip()))

def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def hash_url(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:8]

# ──────────────────────────────────────────────────────────────
#  DATABASE  (SQLite)
# ──────────────────────────────────────────────────────────────

class Database:
    def __init__(self, db_path: str):
        self.path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._init_tables()

    def _init_tables(self):
        c = self.conn.cursor()
        c.executescript("""
        CREATE TABLE IF NOT EXISTS downloads (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            url         TEXT NOT NULL,
            url_hash    TEXT,
            title       TEXT,
            channel     TEXT,
            duration    INTEGER,
            resolution  TEXT,
            file_size   REAL,
            file_path   TEXT,
            format      TEXT,
            status      TEXT DEFAULT 'pending',
            error_msg   TEXT,
            started_at  TEXT,
            finished_at TEXT,
            mode        TEXT DEFAULT 'single'
        );
        CREATE TABLE IF NOT EXISTS queue (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            url         TEXT NOT NULL,
            title       TEXT,
            resolution  TEXT,
            format      TEXT DEFAULT 'mp4',
            priority    INTEGER DEFAULT 5,
            scheduled   TEXT,
            added_at    TEXT,
            status      TEXT DEFAULT 'pending'
        );
        CREATE TABLE IF NOT EXISTS history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            url         TEXT,
            searched_at TEXT
        );
        CREATE TABLE IF NOT EXISTS stats (
            key         TEXT PRIMARY KEY,
            value       TEXT
        );
        """)
        self.conn.commit()

    def execute(self, sql: str, params=()):
        with self._lock:
            c = self.conn.cursor()
            c.execute(sql, params)
            self.conn.commit()
            return c

    def fetchall(self, sql: str, params=()) -> list:
        with self._lock:
            c = self.conn.cursor()
            c.execute(sql, params)
            return [dict(r) for r in c.fetchall()]

    def fetchone(self, sql: str, params=()):
        with self._lock:
            c = self.conn.cursor()
            c.execute(sql, params)
            row = c.fetchone()
            return dict(row) if row else None

    def add_download(self, url, title, channel, duration, resolution,
                     file_path, fmt, mode="single") -> int:
        url_hash = hash_url(url)
        c = self.execute(
            """INSERT INTO downloads
               (url, url_hash, title, channel, duration, resolution, file_path,
                format, status, started_at, mode)
               VALUES (?,?,?,?,?,?,?,?,'downloading',?,?)""",
            (url, url_hash, title, channel, duration, resolution,
             file_path, fmt, now_str(), mode)
        )
        return c.lastrowid

    def update_download(self, row_id: int, **kwargs):
        sets = ", ".join(f"{k}=?" for k in kwargs)
        vals = list(kwargs.values()) + [row_id]
        self.execute(f"UPDATE downloads SET {sets} WHERE id=?", vals)

    def is_duplicate(self, url: str) -> bool:
        row = self.fetchone(
            "SELECT id FROM downloads WHERE url_hash=? AND status='completed' LIMIT 1",
            (hash_url(url),)
        )
        return row is not None

    def add_to_queue(self, url, title="", resolution="Best", fmt="mp4",
                     priority=5, scheduled=None):
        self.execute(
            """INSERT INTO queue (url, title, resolution, format, priority,
               scheduled, added_at, status)
               VALUES (?,?,?,?,?,?,?,'pending')""",
            (url, title, resolution, fmt, priority, scheduled, now_str())
        )

    def get_queue(self) -> list:
        return self.fetchall(
            "SELECT * FROM queue WHERE status='pending' ORDER BY priority DESC, id ASC"
        )

    def add_history(self, url: str):
        self.execute("INSERT INTO history (url, searched_at) VALUES (?,?)",
                     (url, now_str()))

    def get_stats(self) -> dict:
        rows = self.fetchall("SELECT * FROM downloads WHERE status='completed'")
        total_count = len(rows)
        total_size  = sum(r.get("file_size") or 0 for r in rows)

        by_channel  = defaultdict(int)
        by_res      = defaultdict(int)
        by_month    = defaultdict(int)
        by_year     = defaultdict(int)

        for r in rows:
            if r.get("channel"):
                by_channel[r["channel"]] += 1
            if r.get("resolution"):
                by_res[r["resolution"]] += 1
            ts = r.get("finished_at") or r.get("started_at") or ""
            if len(ts) >= 7:
                by_month[ts[:7]] += 1
            if len(ts) >= 4:
                by_year[ts[:4]] += 1

        top_channel = max(by_channel, key=by_channel.get) if by_channel else "—"
        top_res     = max(by_res,     key=by_res.get)     if by_res     else "—"
        this_month  = datetime.now().strftime("%Y-%m")
        this_year   = datetime.now().strftime("%Y")

        return {
            "total_count":  total_count,
            "total_size":   total_size,
            "top_channel":  top_channel,
            "top_res":      top_res,
            "this_month":   by_month.get(this_month, 0),
            "this_year":    by_year.get(this_year, 0),
            "by_res":       dict(by_res),
            "by_month":     dict(sorted(by_month.items())[-12:]),
            "all_rows":     rows,
        }

# ──────────────────────────────────────────────────────────────
#  ANIMATED CANVAS BACKGROUND  (Matrix Rain)
# ──────────────────────────────────────────────────────────────

class MatrixRain(tk.Canvas):
    CHARS = "01アイウエオカキクケコサシスセソタチツテトナニヌネノABCDEFGHIJKLMN"

    def __init__(self, parent, **kw):
        super().__init__(parent, bg=BG, highlightthickness=0, **kw)
        self._cols: list = []
        self._after_id = None
        self.bind("<Configure>", self._reset)

    def _reset(self, evt=None):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 2 or h < 2:
            return
        col_w = 14
        n_cols = max(1, w // col_w)
        self._cols = [
            {"x": i * col_w + 7, "y": random.randint(-h, 0),
             "speed": random.randint(2, 6),
             "len": random.randint(8, 24),
             "chars": [random.choice(self.CHARS) for _ in range(30)]}
            for i in range(n_cols)
        ]
        if self._after_id:
            self.after_cancel(self._after_id)
        self._animate()

    def _animate(self):
        self.delete("all")
        w  = self.winfo_width()
        h  = self.winfo_height()
        for col in self._cols:
            y0 = col["y"]
            for j, ch in enumerate(col["chars"][:col["len"]]):
                yy = y0 - j * 14
                if yy < 0 or yy > h:
                    continue
                alpha = max(0, 1 - j / col["len"])
                if j == 0:
                    color = "#CCFFEE"
                elif j < 3:
                    color = NEON_GREEN
                else:
                    g = int(40 + 160 * alpha)
                    color = f"#00{g:02X}44"
                try:
                    self.create_text(col["x"], yy, text=ch,
                                     fill=color, font=(FONT_MONO, 9))
                except Exception:
                    pass
            col["y"] += col["speed"]
            if col["y"] - col["len"] * 14 > h:
                col["y"] = random.randint(-200, 0)
                col["speed"] = random.randint(2, 6)
                col["len"] = random.randint(8, 24)
                col["chars"] = [random.choice(self.CHARS) for _ in range(30)]

        self._after_id = self.after(55, self._animate)

    def stop(self):
        if self._after_id:
            self.after_cancel(self._after_id)

# ──────────────────────────────────────────────────────────────
#  NEON PROGRESS BAR
# ──────────────────────────────────────────────────────────────

class NeonProgressBar(tk.Canvas):
    def __init__(self, parent, height=8, color=NEON_CYAN, **kw):
        super().__init__(parent, height=height, bg=CARD2,
                         highlightthickness=0, **kw)
        self._pct   = 0.0
        self._color = color
        self._anim_pct = 0.0
        self._animating = False
        self.bind("<Configure>", lambda e: self._draw())

    def set(self, pct: float):
        self._pct = max(0.0, min(1.0, pct))
        if not self._animating:
            self._animating = True
            self._anim_step()

    def set_color(self, color: str):
        self._color = color
        self._draw()

    def _anim_step(self):
        diff = self._pct - self._anim_pct
        if abs(diff) < 0.002:
            self._anim_pct = self._pct
            self._animating = False
            self._draw()
            return
        self._anim_pct += diff * 0.18
        self._draw()
        self.after(16, self._anim_step)

    def _draw(self):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        if w < 2: return
        # Background track
        self.create_rectangle(0, 0, w, h, fill=CARD2, outline="")
        # Border
        self.create_rectangle(0, 0, w-1, h-1, fill="", outline=BORDER2)
        # Fill
        fw = int(w * self._anim_pct)
        if fw > 2:
            self.create_rectangle(0, 0, fw, h, fill=self._color, outline="")
            # Glow pulse
            for g in range(1, 4):
                self.create_rectangle(0, 0, fw, h,
                                      fill="", outline=self._color,
                                      stipple="gray25")
            # Bright leading edge
            self.create_rectangle(max(0,fw-3), 0, fw, h,
                                   fill="#FFFFFF", outline="")

# ──────────────────────────────────────────────────────────────
#  ANIMATED STAT CARD
# ──────────────────────────────────────────────────────────────

class StatCard(ctk.CTkFrame):
    def __init__(self, parent, label: str, value: str,
                 accent: str = NEON_CYAN, icon: str = "◈", **kw):
        super().__init__(parent, fg_color=CARD, corner_radius=12,
                         border_width=1, border_color=BORDER2, **kw)
        self._accent = accent
        self._pulse  = 0
        self._pulsing = False

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 4))

        self.icon_lbl = ctk.CTkLabel(top, text=icon,
                                      font=(FONT_MONO, 18, "bold"),
                                      text_color=accent)
        self.icon_lbl.pack(side="left")

        ctk.CTkLabel(top, text=label.upper(),
                     font=(FONT_MONO, 9, "bold"),
                     text_color=MUTED).pack(side="left", padx=(8, 0))

        self.val_lbl = ctk.CTkLabel(self, text=value,
                                     font=(FONT_MONO, 20, "bold"),
                                     text_color=TEXT)
        self.val_lbl.pack(padx=16, pady=(2, 14), anchor="w")

    def update_value(self, v: str):
        self.val_lbl.configure(text=v)
        if not self._pulsing:
            self._pulsing = True
            self._do_pulse()

    def _do_pulse(self):
        self._pulse += 1
        colors = [self._accent, TEXT, self._accent, TEXT, TEXT]
        idx = min(self._pulse - 1, len(colors) - 1)
        self.val_lbl.configure(text_color=colors[idx])
        if self._pulse < len(colors):
            self.after(80, self._do_pulse)
        else:
            self._pulse = 0
            self._pulsing = False

# ──────────────────────────────────────────────────────────────
#  DOWNLOAD CARD WIDGET
# ──────────────────────────────────────────────────────────────

class DownloadCard(ctk.CTkFrame):
    def __init__(self, parent, row_data: dict, db: "Database",
                 on_open=None, on_delete=None, **kw):
        super().__init__(parent, fg_color=CARD, corner_radius=14,
                         border_width=1, border_color=BORDER2, **kw)
        self.db = db
        self.row = row_data
        self.on_open   = on_open
        self.on_delete = on_delete
        self._build()

    def _build(self):
        r = self.row
        status = r.get("status", "unknown")
        color_map = {
            "completed":   NEON_GREEN,
            "downloading": NEON_CYAN,
            "failed":      DANGER,
            "cancelled":   WARNING,
            "pending":     MUTED,
        }
        sc = color_map.get(status, MUTED)

        # Status dot
        dot_row = ctk.CTkFrame(self, fg_color="transparent")
        dot_row.pack(fill="x", padx=16, pady=(12, 0))

        ctk.CTkLabel(dot_row, text="●", font=(FONT_MONO, 12),
                     text_color=sc).pack(side="left")
        ctk.CTkLabel(dot_row, text=status.upper(),
                     font=(FONT_MONO, 9, "bold"),
                     text_color=sc).pack(side="left", padx=(4, 0))

        ts = r.get("finished_at") or r.get("started_at") or ""
        ctk.CTkLabel(dot_row, text=ts[:16],
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).pack(side="right")

        # Title
        title = (r.get("title") or "Unknown")[:60]
        ctk.CTkLabel(self, text=title,
                     font=(FONT_MONO, 12, "bold"),
                     text_color=TEXT, wraplength=380, justify="left", anchor="w"
                     ).pack(fill="x", padx=16, pady=(6, 2))

        # Meta row
        meta_row = ctk.CTkFrame(self, fg_color="transparent")
        meta_row.pack(fill="x", padx=16, pady=(2, 8))

        res  = r.get("resolution") or "—"
        size = fmt_size(r.get("file_size") or 0)
        chan = (r.get("channel") or "—")[:30]
        fmt  = (r.get("format") or "mp4").upper()

        for lbl, val, clr in [
            ("RES", res, NEON_CYAN),
            ("SIZE", size, NEON_PURPLE),
            ("CHAN", chan, NEON_GREEN),
            ("FMT", fmt, NEON_ORANGE),
        ]:
            f = ctk.CTkFrame(meta_row, fg_color=CARD2, corner_radius=6)
            f.pack(side="left", padx=(0, 6))
            ctk.CTkLabel(f, text=f" {lbl}: ",
                         font=(FONT_MONO, 9), text_color=MUTED).pack(side="left")
            ctk.CTkLabel(f, text=f"{val} ",
                         font=(FONT_MONO, 9, "bold"), text_color=clr).pack(side="left")

        # Buttons
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(0, 12))

        fp = r.get("file_path", "")
        if fp and os.path.exists(fp):
            ctk.CTkButton(
                btn_row, text="▶ Open", width=80, height=28,
                corner_radius=6, font=(FONT_MONO, 10),
                fg_color=CARD3, hover_color=BORDER2,
                border_width=1, border_color=NEON_GREEN, text_color=NEON_GREEN,
                command=lambda: self._open_file(fp)
            ).pack(side="left", padx=(0, 6))

            ctk.CTkButton(
                btn_row, text="📁 Folder", width=88, height=28,
                corner_radius=6, font=(FONT_MONO, 10),
                fg_color=CARD3, hover_color=BORDER2,
                border_width=1, border_color=NEON_CYAN, text_color=NEON_CYAN,
                command=lambda: self._open_folder(fp)
            ).pack(side="left", padx=(0, 6))

            ctk.CTkButton(
                btn_row, text="⎘ Copy", width=80, height=28,
                corner_radius=6, font=(FONT_MONO, 10),
                fg_color=CARD3, hover_color=BORDER2,
                border_width=1, border_color=NEON_PURPLE, text_color=NEON_PURPLE,
                command=lambda: self._copy_path(fp)
            ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            btn_row, text="✕", width=32, height=28,
            corner_radius=6, font=(FONT_MONO, 11),
            fg_color=CARD3, hover_color=BORDER2,
            border_width=1, border_color=DANGER, text_color=DANGER,
            command=self._delete
        ).pack(side="right")

    def _open_file(self, fp):
        if sys.platform == "win32":
            os.startfile(fp)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", fp])
        else:
            subprocess.Popen(["xdg-open", fp])

    def _open_folder(self, fp):
        folder = os.path.dirname(fp)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", folder])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])

    def _copy_path(self, fp):
        self.clipboard_clear()
        self.clipboard_append(fp)

    def _delete(self):
        if messagebox.askyesno("Delete", "Remove this record from history?"):
            self.db.execute("DELETE FROM downloads WHERE id=?", (self.row["id"],))
            if self.on_delete:
                self.on_delete()

# ──────────────────────────────────────────────────────────────
#  MAIN APPLICATION
# ──────────────────────────────────────────────────────────────

class UltraTubeStudioPro(ctk.CTk):
    APP_NAME = "ULTRATUBE STUDIO PRO"
    VERSION  = "v2.0.0"

    def __init__(self):
        super().__init__()
        self.title(f"{self.APP_NAME}  {self.VERSION}")
        self.geometry("1200x860")
        self.minsize(1000, 720)
        self.configure(fg_color=BG)

        # Paths
        self._data_dir    = Path.home() / ".ultratube"
        self._data_dir.mkdir(exist_ok=True)
        self._db_path     = str(self._data_dir / "data.db")
        self._cfg_path    = str(self._data_dir / "config.json")

        # Config
        self._cfg = self._load_cfg()

        # State
        self.db            = Database(self._db_path)
        self.download_dir  = self._cfg.get("download_dir", str(Path.home() / "Downloads"))
        self.video_info    = None
        self.thumb_image   = None
        self.dl_thread     = None
        self.cancel_flag   = threading.Event()
        self.pause_flag    = threading.Event()
        self._dl_start_t   = 0
        self._current_row_id: Optional[int] = None
        self._queue_running  = False
        self._active_tab     = "downloader"
        self._playlist_info: list = []
        self._batch_urls: list    = []
        self._transcription_thread = None
        self._speed_history: list = []

        self._build_ui()
        self._refresh_stats()
        self._start_queue_watcher()

    # ── CONFIG ─────────────────────────────────────────────────

    def _load_cfg(self) -> dict:
        try:
            with open(self._cfg_path) as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_cfg(self):
        self._cfg["download_dir"] = self.download_dir
        with open(self._cfg_path, "w") as f:
            json.dump(self._cfg, f, indent=2)

    # ── MAIN UI ────────────────────────────────────────────────

    def _build_ui(self):
        # Top bar
        self._build_topbar()
        # Nav + Content
        main = ctk.CTkFrame(self, fg_color=BG)
        main.pack(fill="both", expand=True)
        main.grid_columnconfigure(1, weight=1)
        main.grid_rowconfigure(0, weight=1)

        self._build_sidebar(main)
        self._build_content(main)

    def _build_topbar(self):
        bar = ctk.CTkFrame(self, fg_color=CARD, height=52,
                            corner_radius=0, border_width=0)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)

        # Animated logo text
        logo_f = ctk.CTkFrame(bar, fg_color="transparent")
        logo_f.pack(side="left", padx=20)

        ctk.CTkLabel(logo_f, text="▶ ",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).pack(side="left")
        ctk.CTkLabel(logo_f, text="ULTRA",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_GREEN).pack(side="left")
        ctk.CTkLabel(logo_f, text="TUBE",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).pack(side="left")
        ctk.CTkLabel(logo_f, text=" STUDIO PRO",
                     font=(FONT_MONO, 14, "bold"),
                     text_color=TEXT2).pack(side="left")
        ctk.CTkLabel(logo_f, text=f"  {self.VERSION}",
                     font=(FONT_MONO, 9),
                     text_color=MUTED).pack(side="left", pady=(4, 0))

        # Right indicators
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=20)

        if not ffmpeg_available():
            ctk.CTkLabel(right, text="⚠ ffmpeg missing",
                         font=(FONT_MONO, 9), text_color=WARNING).pack(side="left", padx=10)

        self._top_status = ctk.CTkLabel(right, text="● READY",
                                         font=(FONT_MONO, 10, "bold"),
                                         text_color=NEON_GREEN)
        self._top_status.pack(side="left", padx=10)

        self._time_lbl = ctk.CTkLabel(right, text="",
                                       font=(FONT_MONO, 10), text_color=MUTED)
        self._time_lbl.pack(side="left")
        self._tick_clock()

    def _tick_clock(self):
        self._time_lbl.configure(text=datetime.now().strftime("  %H:%M:%S"))
        self.after(1000, self._tick_clock)

    def _build_sidebar(self, parent):
        sidebar = ctk.CTkFrame(parent, fg_color=SURFACE, width=200,
                                corner_radius=0, border_width=0)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)

        # Matrix rain in sidebar
        self._matrix = MatrixRain(sidebar, width=200, height=120)
        self._matrix.pack(fill="x")
        self._matrix.after(200, lambda: self._matrix._reset())

        # Nav items
        nav_items = [
            ("⬇", "DOWNLOADER", "downloader"),
            ("◈", "QUEUE",       "queue"),
            ("⏱", "HISTORY",     "history"),
            ("◑", "CONVERTER",   "converter"),
            ("◉", "TRANSCRIBE",  "transcribe"),
            ("✦", "AI TOOLS",    "ai"),
            ("▦", "ANALYTICS",   "analytics"),
            ("⚙", "SETTINGS",    "settings"),
        ]

        self._nav_btns: dict = {}
        nav_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav_frame.pack(fill="both", expand=True, pady=(8, 0))

        for icon, label, key in nav_items:
            btn = ctk.CTkButton(
                nav_frame,
                text=f"  {icon}  {label}",
                height=44, corner_radius=0,
                font=(FONT_MONO, 11, "bold"),
                fg_color="transparent",
                hover_color=CARD2,
                border_width=0,
                text_color=TEXT2,
                anchor="w",
                command=lambda k=key: self._switch_tab(k)
            )
            btn.pack(fill="x", padx=0, pady=1)
            self._nav_btns[key] = btn

        self._switch_tab("downloader", init=True)

        # Bottom version
        ctk.CTkLabel(sidebar, text=f"© 2025 UltraTube\n{self.VERSION}",
                     font=(FONT_MONO, 8), text_color=MUTED,
                     justify="center").pack(side="bottom", pady=12)

    def _switch_tab(self, key: str, init=False):
        self._active_tab = key
        for k, btn in self._nav_btns.items():
            if k == key:
                btn.configure(fg_color=CARD2, text_color=NEON_CYAN,
                               border_width=0)
            else:
                btn.configure(fg_color="transparent", text_color=TEXT2,
                               border_width=0)
        if not init:
            self._content_frames[key].tkraise()
            if key == "history":
                self._refresh_history()
            elif key == "analytics":
                self._refresh_analytics()
            elif key == "queue":
                self._refresh_queue_view()

    def _build_content(self, parent):
        container = ctk.CTkFrame(parent, fg_color=BG, corner_radius=0)
        container.grid(row=0, column=1, sticky="nsew")
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self._content_frames: dict = {}
        builders = {
            "downloader": self._build_downloader_tab,
            "queue":      self._build_queue_tab,
            "history":    self._build_history_tab,
            "converter":  self._build_converter_tab,
            "transcribe": self._build_transcribe_tab,
            "ai":         self._build_ai_tab,
            "analytics":  self._build_analytics_tab,
            "settings":   self._build_settings_tab,
        }
        for key, builder in builders.items():
            frame = ctk.CTkFrame(container, fg_color=BG, corner_radius=0)
            frame.grid(row=0, column=0, sticky="nsew")
            self._content_frames[key] = frame
            builder(frame)

        self._content_frames["downloader"].tkraise()

    # ──────────────────────────────────────────────────────────
    #  TAB: DOWNLOADER
    # ──────────────────────────────────────────────────────────

    def _build_downloader_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=BG,
                                         scrollbar_button_color=BORDER)
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        # ── URL INPUT ──
        url_card = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                 border_width=1, border_color=BORDER2)
        url_card.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 0))
        url_card.grid_columnconfigure(0, weight=1)

        hdr = ctk.CTkFrame(url_card, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 8))

        ctk.CTkLabel(hdr, text="◈ TARGET URL",
                     font=(FONT_MONO, 12, "bold"),
                     text_color=NEON_CYAN).pack(side="left")

        # Mode selector
        self._dl_mode = ctk.StringVar(value="Single Video")
        mode_seg = ctk.CTkSegmentedButton(
            hdr,
            values=["Single Video", "Playlist", "Channel", "Batch"],
            variable=self._dl_mode,
            font=(FONT_MONO, 10),
            fg_color=CARD2,
            selected_color=NEON_CYAN,
            selected_hover_color="#00C8CC",
            unselected_color=CARD2,
            unselected_hover_color=CARD3,
            text_color=TEXT,
            command=self._on_mode_change
        )
        mode_seg.pack(side="right")

        row_f = ctk.CTkFrame(url_card, fg_color="transparent")
        row_f.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 8))
        row_f.grid_columnconfigure(0, weight=1)

        self.url_var = ctk.StringVar()
        self.url_entry = ctk.CTkEntry(
            row_f, textvariable=self.url_var,
            placeholder_text="https://www.youtube.com/watch?v=...  or  playlist?list=...  or  @channel",
            height=48, corner_radius=10,
            font=(FONT_MONO, 12),
            fg_color=CARD2, border_color=BORDER2, border_width=1,
            text_color=TEXT, placeholder_text_color=MUTED
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.url_entry.bind("<Return>", lambda _: self._fetch_info())
        # Drag & Drop support (tkinterdnd2 optional — basic paste binding)
        self.url_entry.bind("<Control-v>", lambda _: self.after(50, self._on_paste))

        self.fetch_btn = ctk.CTkButton(
            row_f, text="⚡ FETCH", width=110, height=48,
            corner_radius=10, font=(FONT_MONO, 12, "bold"),
            fg_color=NEON_CYAN, hover_color="#00C0CC", text_color="#000000",
            command=self._fetch_info
        )
        self.fetch_btn.grid(row=0, column=1)

        # Batch textarea (hidden by default)
        self._batch_frame = ctk.CTkFrame(url_card, fg_color="transparent")
        self._batch_frame.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 12))
        self._batch_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self._batch_frame,
                     text="Paste URLs (one per line, max 200):",
                     font=(FONT_MONO, 10), text_color=MUTED).grid(
                     row=0, column=0, sticky="w")

        self._batch_text = ctk.CTkTextbox(
            self._batch_frame, height=100,
            font=(FONT_MONO, 11), fg_color=CARD2,
            text_color=TEXT, border_color=BORDER2, border_width=1
        )
        self._batch_text.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self._batch_frame.grid_remove()

        # ── VIDEO INFO ──
        self.info_frame = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                        border_width=1, border_color=BORDER2)
        self.info_frame.grid_columnconfigure(1, weight=1)

        self.thumb_label = ctk.CTkLabel(self.info_frame, text="")
        self.thumb_label.grid(row=0, column=0, rowspan=4,
                               padx=20, pady=20, sticky="n")

        self.title_label = ctk.CTkLabel(
            self.info_frame, text="",
            wraplength=580, font=(FONT_MONO, 14, "bold"),
            text_color=TEXT, justify="left", anchor="w"
        )
        self.title_label.grid(row=0, column=1, sticky="ew",
                               padx=(0, 20), pady=(20, 4))

        self.meta_label = ctk.CTkLabel(
            self.info_frame, text="",
            font=(FONT_MONO, 11), text_color=MUTED,
            justify="left", anchor="w"
        )
        self.meta_label.grid(row=1, column=1, sticky="w", padx=(0, 20))

        self.res_avail_label = ctk.CTkLabel(
            self.info_frame, text="",
            font=(FONT_MONO, 11), text_color=NEON_PURPLE,
            justify="left", anchor="w"
        )
        self.res_avail_label.grid(row=2, column=1, sticky="w",
                                   padx=(0, 20), pady=(6, 0))

        self.dup_label = ctk.CTkLabel(
            self.info_frame, text="",
            font=(FONT_MONO, 10), text_color=WARNING
        )
        self.dup_label.grid(row=3, column=1, sticky="w", padx=(0, 20))

        # ── OPTIONS ──
        self.opts_frame = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                        border_width=1, border_color=BORDER2)
        self.opts_frame.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(self.opts_frame, text="◑ DOWNLOAD OPTIONS",
                     font=(FONT_MONO, 12, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, columnspan=3, sticky="w",
                     padx=24, pady=(18, 12))

        # Resolution
        ctk.CTkLabel(self.opts_frame, text="RESOLUTION",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=0, sticky="w", padx=24)

        self.res_var = ctk.StringVar(value="Best available")
        self.res_menu = ctk.CTkOptionMenu(
            self.opts_frame,
            variable=self.res_var,
            values=["Best available", "8K (4320p)", "4K HDR (2160p)",
                    "4K (2160p)", "2K (1440p)", "1080p 60fps",
                    "1080p", "720p 60fps", "720p", "480p", "360p", "Audio Only"],
            width=200, height=38, corner_radius=8,
            fg_color=CARD2, button_color=NEON_CYAN,
            button_hover_color="#00C0CC",
            font=(FONT_MONO, 11), dropdown_font=(FONT_MONO, 11),
            text_color=TEXT
        )
        self.res_menu.grid(row=2, column=0, sticky="w", padx=24, pady=(4, 16))

        # Format
        ctk.CTkLabel(self.opts_frame, text="FORMAT",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=1, sticky="w", padx=24)

        self.fmt_var = ctk.StringVar(value="mp4")
        ctk.CTkOptionMenu(
            self.opts_frame,
            variable=self.fmt_var,
            values=["mp4", "mkv", "webm", "mp3", "m4a", "wav", "flac"],
            width=130, height=38, corner_radius=8,
            fg_color=CARD2, button_color=NEON_PURPLE,
            button_hover_color="#9A30E8",
            font=(FONT_MONO, 11), dropdown_font=(FONT_MONO, 11),
            text_color=TEXT
        ).grid(row=2, column=1, sticky="w", padx=24, pady=(4, 16))

        # Folder
        ctk.CTkLabel(self.opts_frame, text="SAVE TO",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=2, sticky="w", padx=24)

        folder_f = ctk.CTkFrame(self.opts_frame, fg_color="transparent")
        folder_f.grid(row=2, column=2, sticky="ew", padx=24, pady=(4, 16))
        folder_f.grid_columnconfigure(0, weight=1)

        self.folder_var = ctk.StringVar(value=self.download_dir)
        ctk.CTkEntry(
            folder_f, textvariable=self.folder_var,
            height=38, corner_radius=8, font=(FONT_MONO, 10),
            fg_color=CARD2, border_color=BORDER2, text_color=TEXT,
            state="readonly"
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(
            folder_f, text="Browse", width=70, height=38,
            corner_radius=8, font=(FONT_MONO, 10),
            fg_color=CARD3, hover_color=BORDER2,
            border_width=1, border_color=BORDER2, text_color=TEXT2,
            command=self._browse_folder
        ).grid(row=0, column=1)

        # Extras row
        extras_f = ctk.CTkFrame(self.opts_frame, fg_color="transparent")
        extras_f.grid(row=3, column=0, columnspan=3, sticky="w",
                      padx=24, pady=(0, 8))

        self._subtitles_var = ctk.BooleanVar(value=False)
        self._thumbnail_var = ctk.BooleanVar(value=False)
        self._metadata_var  = ctk.BooleanVar(value=True)
        self._no_dup_var    = ctk.BooleanVar(value=True)

        for txt, var in [
            ("Download Subtitles", self._subtitles_var),
            ("Save Thumbnail",     self._thumbnail_var),
            ("Embed Metadata",     self._metadata_var),
            ("Skip Duplicates",    self._no_dup_var),
        ]:
            ctk.CTkCheckBox(
                extras_f, text=txt, variable=var,
                font=(FONT_MONO, 10), text_color=TEXT2,
                checkbox_width=16, checkbox_height=16,
                fg_color=NEON_CYAN, hover_color=NEON_CYAN,
                border_color=BORDER2
            ).pack(side="left", padx=(0, 20))

        # Action buttons
        btn_row = ctk.CTkFrame(self.opts_frame, fg_color="transparent")
        btn_row.grid(row=4, column=0, columnspan=3, sticky="ew",
                     padx=24, pady=(8, 20))
        btn_row.grid_columnconfigure((0, 1, 2), weight=1)

        self.dl_btn = ctk.CTkButton(
            btn_row,
            text="⬇  DOWNLOAD NOW",
            height=52, corner_radius=12,
            font=(FONT_MONO, 14, "bold"),
            fg_color=NEON_GREEN, hover_color="#00CC66",
            text_color="#000000",
            command=self._start_download
        )
        self.dl_btn.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.queue_btn = ctk.CTkButton(
            btn_row,
            text="+ ADD TO QUEUE",
            height=52, corner_radius=12,
            font=(FONT_MONO, 13, "bold"),
            fg_color=CARD2, hover_color=CARD3,
            border_width=1, border_color=NEON_PURPLE,
            text_color=NEON_PURPLE,
            command=self._add_to_queue
        )
        self.queue_btn.grid(row=0, column=1, sticky="ew", padx=4)

        ctk.CTkButton(
            btn_row,
            text="⬇ THUMB ONLY",
            height=52, corner_radius=12,
            font=(FONT_MONO, 12),
            fg_color=CARD2, hover_color=CARD3,
            border_width=1, border_color=NEON_ORANGE,
            text_color=NEON_ORANGE,
            command=self._download_thumbnail_only
        ).grid(row=0, column=2, sticky="ew", padx=(8, 0))

        # ── PROGRESS ──
        self.prog_frame = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                        border_width=1, border_color=BORDER2)
        self.prog_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.prog_frame, text="◉ DOWNLOAD ENGINE",
                     font=(FONT_MONO, 12, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, sticky="w", padx=24, pady=(18, 8))

        self.stage_label = ctk.CTkLabel(
            self.prog_frame, text="STANDBY",
            font=(FONT_MONO, 11, "bold"), text_color=MUTED
        )
        self.stage_label.grid(row=1, column=0, sticky="w", padx=24)

        self._neon_bar = NeonProgressBar(self.prog_frame, height=10,
                                          color=NEON_CYAN)
        self._neon_bar.grid(row=2, column=0, sticky="ew", padx=24, pady=(8, 4))

        self.pct_label = ctk.CTkLabel(
            self.prog_frame, text="0.0%",
            font=(FONT_MONO, 13, "bold"), text_color=NEON_CYAN
        )
        self.pct_label.grid(row=3, column=0, sticky="e", padx=24)

        # Stats grid
        stats_grid = ctk.CTkFrame(self.prog_frame, fg_color=CARD2, corner_radius=10)
        stats_grid.grid(row=4, column=0, sticky="ew", padx=24, pady=(10, 0))
        stats_grid.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)

        self._sp_speed = self._make_stat(stats_grid, 0, "SPEED", "—")
        self._sp_dled  = self._make_stat(stats_grid, 1, "DOWNLOADED", "—")
        self._sp_total = self._make_stat(stats_grid, 2, "TOTAL", "—")
        self._sp_eta   = self._make_stat(stats_grid, 3, "ETA", "—")
        self._sp_frags = self._make_stat(stats_grid, 4, "THREADS", "—")

        # Speed graph (mini matplotlib or canvas fallback)
        self._speed_canvas_frame = ctk.CTkFrame(
            self.prog_frame, fg_color=CARD2, corner_radius=10, height=80
        )
        self._speed_canvas_frame.grid(row=5, column=0, sticky="ew",
                                       padx=24, pady=(10, 0))
        self._build_speed_graph()

        # Control buttons
        ctrl_row = ctk.CTkFrame(self.prog_frame, fg_color="transparent")
        ctrl_row.grid(row=6, column=0, pady=(14, 8))

        self.pause_btn = ctk.CTkButton(
            ctrl_row, text="⏸ PAUSE", width=100, height=36,
            corner_radius=8, font=(FONT_MONO, 11),
            fg_color=CARD2, hover_color=CARD3,
            border_width=1, border_color=WARNING, text_color=WARNING,
            command=self._toggle_pause
        )
        self.pause_btn.pack(side="left", padx=6)

        self.cancel_btn = ctk.CTkButton(
            ctrl_row, text="✕ CANCEL", width=100, height=36,
            corner_radius=8, font=(FONT_MONO, 11),
            fg_color=CARD2, hover_color=CARD3,
            border_width=1, border_color=DANGER, text_color=DANGER,
            command=self._cancel_download
        )
        self.cancel_btn.pack(side="left", padx=6)

        self.status_label = ctk.CTkLabel(
            self.prog_frame, text="",
            wraplength=800, font=(FONT_MONO, 11), text_color=MUTED
        )
        self.status_label.grid(row=7, column=0, pady=(4, 18), padx=24)

        # Initial grid placements
        self._show(self.info_frame,  row=1, show=False)
        self._show(self.opts_frame,  row=2, show=False)
        self._show(self.prog_frame,  row=3, show=False)

    def _make_stat(self, parent, col, label, val):
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.grid(row=0, column=col, padx=8, pady=10, sticky="ew")
        ctk.CTkLabel(f, text=label, font=(FONT_MONO, 8),
                     text_color=MUTED).pack()
        v = ctk.CTkLabel(f, text=val,
                          font=(FONT_MONO, 12, "bold"), text_color=TEXT)
        v.pack()
        return v

    def _build_speed_graph(self):
        self._speed_points: list = []
        if HAS_MATPLOTLIB:
            fig = Figure(figsize=(1, 0.8), dpi=80)
            fig.patch.set_facecolor(CARD2)
            self._ax = fig.add_subplot(111)
            self._ax.set_facecolor(CARD2)
            self._ax.tick_params(colors=MUTED, labelsize=6)
            for spine in self._ax.spines.values():
                spine.set_edgecolor(BORDER2)
            self._mpl_canvas = FigureCanvasTkAgg(
                fig, master=self._speed_canvas_frame
            )
            self._mpl_canvas.get_tk_widget().pack(fill="both", expand=True)
            self._mpl_fig = fig
        else:
            # Fallback ASCII-ish canvas
            self._fallback_speed = tk.Canvas(
                self._speed_canvas_frame, bg=CARD2,
                height=70, highlightthickness=0
            )
            self._fallback_speed.pack(fill="both", expand=True)

    def _update_speed_graph(self, speed_bps: float):
        self._speed_points.append(speed_bps / (1024 * 1024))
        if len(self._speed_points) > 60:
            self._speed_points = self._speed_points[-60:]

        if HAS_MATPLOTLIB:
            self._ax.clear()
            self._ax.set_facecolor(CARD2)
            xs = list(range(len(self._speed_points)))
            self._ax.plot(xs, self._speed_points,
                          color=NEON_CYAN, linewidth=1.5)
            self._ax.fill_between(xs, self._speed_points,
                                   alpha=0.2, color=NEON_CYAN)
            self._ax.set_ylim(bottom=0)
            self._ax.tick_params(colors=MUTED, labelsize=6)
            for spine in self._ax.spines.values():
                spine.set_edgecolor(BORDER2)
            try:
                self._mpl_canvas.draw()
            except Exception:
                pass
        else:
            c = self._fallback_speed
            c.delete("all")
            w, h = c.winfo_width(), c.winfo_height()
            if w < 10 or not self._speed_points:
                return
            mx = max(self._speed_points) or 1
            pts = [(i * w // max(len(self._speed_points), 1),
                    h - int(v / mx * (h - 4)) - 2)
                   for i, v in enumerate(self._speed_points)]
            if len(pts) > 1:
                c.create_line(pts, fill=NEON_CYAN, width=2, smooth=True)

    # ──────────────────────────────────────────────────────────
    #  TAB: QUEUE
    # ──────────────────────────────────────────────────────────

    def _build_queue_tab(self, parent):
        top = ctk.CTkFrame(parent, fg_color=BG)
        top.pack(fill="x", padx=24, pady=(20, 0))

        ctk.CTkLabel(top, text="◈ DOWNLOAD QUEUE",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).pack(side="left")

        ctk.CTkButton(
            top, text="▶ RUN QUEUE", width=130, height=36,
            corner_radius=8, font=(FONT_MONO, 11, "bold"),
            fg_color=NEON_GREEN, hover_color="#00CC66", text_color="#000000",
            command=self._run_queue
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            top, text="✕ CLEAR ALL", width=110, height=36,
            corner_radius=8, font=(FONT_MONO, 11),
            fg_color=CARD, hover_color=CARD2,
            border_width=1, border_color=DANGER, text_color=DANGER,
            command=self._clear_queue
        ).pack(side="right")

        self._queue_scroll = ctk.CTkScrollableFrame(
            parent, fg_color=BG, scrollbar_button_color=BORDER
        )
        self._queue_scroll.pack(fill="both", expand=True, padx=24, pady=12)
        self._queue_scroll.grid_columnconfigure(0, weight=1)

    def _refresh_queue_view(self):
        for w in self._queue_scroll.winfo_children():
            w.destroy()
        rows = self.db.get_queue()
        if not rows:
            ctk.CTkLabel(self._queue_scroll,
                         text="Queue is empty.\nFetch a video and click '+ ADD TO QUEUE'",
                         font=(FONT_MONO, 13), text_color=MUTED,
                         justify="center").grid(row=0, column=0, pady=60)
            return
        for i, r in enumerate(rows):
            f = ctk.CTkFrame(self._queue_scroll, fg_color=CARD,
                              corner_radius=12, border_width=1,
                              border_color=BORDER2)
            f.grid(row=i, column=0, sticky="ew", pady=(0, 8))
            f.grid_columnconfigure(1, weight=1)

            ctk.CTkLabel(f, text=f"#{r['id']}",
                         font=(FONT_MONO, 11, "bold"),
                         text_color=NEON_CYAN).grid(
                         row=0, column=0, padx=16, pady=12)
            ctk.CTkLabel(f, text=(r.get("title") or r.get("url"))[:60],
                         font=(FONT_MONO, 12), text_color=TEXT,
                         anchor="w").grid(row=0, column=1, sticky="w")
            ctk.CTkLabel(f, text=f"RES: {r.get('resolution','—')}  "
                                   f"FMT: {r.get('format','mp4').upper()}  "
                                   f"PRI: {r.get('priority',5)}",
                         font=(FONT_MONO, 10), text_color=MUTED
                         ).grid(row=1, column=1, sticky="w", padx=(0, 20), pady=(0, 8))

            ctk.CTkButton(
                f, text="✕", width=30, height=28,
                corner_radius=6, font=(FONT_MONO, 11),
                fg_color=CARD2, hover_color=CARD3,
                border_width=1, border_color=DANGER, text_color=DANGER,
                command=lambda rid=r["id"]: self._remove_from_queue(rid)
            ).grid(row=0, column=2, padx=12, pady=12)

    def _remove_from_queue(self, rid: int):
        self.db.execute("DELETE FROM queue WHERE id=?", (rid,))
        self._refresh_queue_view()

    def _clear_queue(self):
        self.db.execute("DELETE FROM queue WHERE status='pending'")
        self._refresh_queue_view()

    def _run_queue(self):
        if self._queue_running:
            return
        rows = self.db.get_queue()
        if not rows:
            messagebox.showinfo("Queue", "Queue is empty.")
            return
        self._queue_running = True
        self._switch_tab("downloader")
        threading.Thread(
            target=self._process_queue, args=(rows,), daemon=True
        ).start()

    def _process_queue(self, rows: list):
        for row in rows:
            if self.cancel_flag.is_set():
                break
            url = row["url"]
            self.after(0, lambda u=url: self.url_var.set(u))
            self.after(0, self._fetch_and_queue_download,
                       row["resolution"], row["format"])
            time.sleep(1)
            # Wait for current download to finish
            while self.dl_thread and self.dl_thread.is_alive():
                time.sleep(0.5)
            self.db.execute(
                "UPDATE queue SET status='done' WHERE id=?", (row["id"],)
            )
        self._queue_running = False

    def _fetch_and_queue_download(self, res: str, fmt: str):
        self.res_var.set(res if res in [
            "Best available","8K (4320p)","4K HDR (2160p)","4K (2160p)",
            "2K (1440p)","1080p 60fps","1080p","720p 60fps","720p",
            "480p","360p","Audio Only"] else "Best available")
        self.fmt_var.set(fmt)
        self._fetch_info(auto_download=True)

    def _start_queue_watcher(self):
        pass  # Watcher runs via _process_queue thread

    # ──────────────────────────────────────────────────────────
    #  TAB: HISTORY
    # ──────────────────────────────────────────────────────────

    def _build_history_tab(self, parent):
        top = ctk.CTkFrame(parent, fg_color=BG)
        top.pack(fill="x", padx=24, pady=(20, 0))

        ctk.CTkLabel(top, text="⏱ DOWNLOAD HISTORY",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).pack(side="left")

        # Filter
        self._hist_filter = ctk.StringVar()
        ctk.CTkEntry(
            top, textvariable=self._hist_filter,
            placeholder_text="Search...",
            width=200, height=34, corner_radius=8,
            font=(FONT_MONO, 11),
            fg_color=CARD2, border_color=BORDER2, text_color=TEXT,
            placeholder_text_color=MUTED
        ).pack(side="right", padx=(8, 0))
        self._hist_filter.trace_add("write", lambda *_: self._refresh_history())

        # Export buttons
        for lbl, clr, cmd in [
            ("CSV", NEON_GREEN,  self._export_csv),
            ("XLSX", NEON_CYAN,  self._export_xlsx),
            ("PDF",  NEON_PURPLE, self._export_pdf),
        ]:
            ctk.CTkButton(
                top, text=lbl, width=60, height=34,
                corner_radius=8, font=(FONT_MONO, 10, "bold"),
                fg_color=CARD, hover_color=CARD2,
                border_width=1, border_color=clr, text_color=clr,
                command=cmd
            ).pack(side="right", padx=2)

        self._hist_scroll = ctk.CTkScrollableFrame(
            parent, fg_color=BG, scrollbar_button_color=BORDER
        )
        self._hist_scroll.pack(fill="both", expand=True, padx=24, pady=12)
        self._hist_scroll.grid_columnconfigure(0, weight=1)

    def _refresh_history(self):
        for w in self._hist_scroll.winfo_children():
            w.destroy()
        q = self._hist_filter.get().lower() if hasattr(self, "_hist_filter") else ""
        rows = self.db.fetchall(
            "SELECT * FROM downloads ORDER BY id DESC LIMIT 200"
        )
        if q:
            rows = [r for r in rows
                    if q in (r.get("title") or "").lower()
                    or q in (r.get("channel") or "").lower()
                    or q in (r.get("url") or "").lower()]
        if not rows:
            ctk.CTkLabel(self._hist_scroll, text="No downloads yet.",
                         font=(FONT_MONO, 13), text_color=MUTED
                         ).grid(row=0, column=0, pady=60)
            return
        for i, r in enumerate(rows):
            card = DownloadCard(
                self._hist_scroll, r, self.db,
                on_delete=self._refresh_history
            )
            card.grid(row=i, column=0, sticky="ew", pady=(0, 8))

    # ──────────────────────────────────────────────────────────
    #  TAB: CONVERTER  (Media Studio)
    # ──────────────────────────────────────────────────────────

    def _build_converter_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=BG,
                                         scrollbar_button_color=BORDER)
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="◑ MEDIA STUDIO",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, sticky="w", padx=24, pady=(24, 4))

        ctk.CTkLabel(scroll,
                     text="Convert, compress, trim and extract from your downloaded files.",
                     font=(FONT_MONO, 11), text_color=MUTED
                     ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 16))

        # File selector
        sel_card = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                 border_width=1, border_color=BORDER2)
        sel_card.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 16))
        sel_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(sel_card, text="INPUT FILE",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=0, column=0, sticky="w", padx=20, pady=(14, 4))

        row_f = ctk.CTkFrame(sel_card, fg_color="transparent")
        row_f.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 16))
        row_f.grid_columnconfigure(0, weight=1)

        self._conv_file_var = ctk.StringVar()
        ctk.CTkEntry(
            row_f, textvariable=self._conv_file_var,
            height=40, corner_radius=8, font=(FONT_MONO, 11),
            fg_color=CARD2, border_color=BORDER2, text_color=TEXT,
            state="readonly"
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(
            row_f, text="Browse", width=90, height=40,
            corner_radius=8, font=(FONT_MONO, 11),
            fg_color=NEON_CYAN, hover_color="#00C0CC", text_color="#000000",
            command=self._conv_browse
        ).grid(row=0, column=1)

        # Operations grid
        ops = [
            ("MP4 → MP3",   "mp3",  NEON_GREEN,  "audio"),
            ("MP4 → WAV",   "wav",  NEON_CYAN,   "audio"),
            ("MP4 → FLAC",  "flac", NEON_PURPLE, "audio"),
            ("MP4 → GIF",   "gif",  NEON_PINK,   "gif"),
            ("Compress Video", "compress", NEON_ORANGE, "compress"),
            ("Extract Audio",  "extract",  NEON_YELLOW, "audio"),
        ]

        ops_grid = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                 border_width=1, border_color=BORDER2)
        ops_grid.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 16))

        ctk.CTkLabel(ops_grid, text="OPERATIONS",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=0, column=0, columnspan=3, sticky="w",
                     padx=20, pady=(14, 8))

        for idx, (name, op, clr, _) in enumerate(ops):
            col = idx % 3
            r   = idx // 3 + 1
            ctk.CTkButton(
                ops_grid, text=name, height=44, corner_radius=10,
                font=(FONT_MONO, 11, "bold"),
                fg_color=CARD2, hover_color=CARD3,
                border_width=1, border_color=clr, text_color=clr,
                command=lambda o=op, c=clr: self._run_conversion(o, c)
            ).grid(row=r, column=col, padx=12, pady=6, sticky="ew")

        ops_grid.grid_columnconfigure((0, 1, 2), weight=1)

        # Trim section
        trim_card = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                  border_width=1, border_color=BORDER2)
        trim_card.grid(row=4, column=0, sticky="ew", padx=24, pady=(0, 16))
        trim_card.grid_columnconfigure((1, 3), weight=1)

        ctk.CTkLabel(trim_card, text="✂  VIDEO TRIM",
                     font=(FONT_MONO, 12, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, columnspan=4, sticky="w",
                     padx=20, pady=(14, 8))

        for col, (lbl, default) in enumerate([
            ("START (HH:MM:SS)", "00:00:00"),
            ("END (HH:MM:SS)",   "00:01:00"),
        ]):
            ctk.CTkLabel(trim_card, text=lbl,
                         font=(FONT_MONO, 9), text_color=MUTED
                         ).grid(row=1, column=col*2, sticky="w", padx=20)
            e = ctk.CTkEntry(
                trim_card, width=140, height=36, corner_radius=8,
                font=(FONT_MONO, 11), fg_color=CARD2,
                border_color=BORDER2, text_color=TEXT
            )
            e.insert(0, default)
            e.grid(row=2, column=col*2, sticky="w", padx=20, pady=(4, 16))
            if col == 0:
                self._trim_start = e
                ctk.CTkLabel(trim_card, text="→",
                             font=(FONT_MONO, 14),
                             text_color=MUTED).grid(row=2, column=1)
            else:
                self._trim_end = e

        ctk.CTkButton(
            trim_card, text="✂ TRIM NOW", width=140, height=40,
            corner_radius=10, font=(FONT_MONO, 12, "bold"),
            fg_color=NEON_ORANGE, hover_color="#CC5500", text_color="#000000",
            command=self._run_trim
        ).grid(row=2, column=4, padx=20, pady=(4, 16))

        # Conversion log
        ctk.CTkLabel(scroll, text="CONVERSION LOG",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=5, column=0, sticky="w", padx=24)

        self._conv_log = ctk.CTkTextbox(
            scroll, height=120,
            font=(FONT_MONO, 10), fg_color=CARD,
            text_color=NEON_GREEN, border_color=BORDER2, border_width=1
        )
        self._conv_log.grid(row=6, column=0, sticky="ew",
                             padx=24, pady=(4, 24))
        self._conv_log.configure(state="disabled")

    def _conv_browse(self):
        fp = filedialog.askopenfilename(
            filetypes=[("Media files",
                        "*.mp4 *.mkv *.webm *.avi *.mov *.flv *.mp3 *.wav *.m4a")]
        )
        if fp:
            self._conv_file_var.set(fp)

    def _conv_log_msg(self, msg: str):
        self._conv_log.configure(state="normal")
        self._conv_log.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self._conv_log.see("end")
        self._conv_log.configure(state="disabled")

    def _run_conversion(self, op: str, clr: str):
        fp = self._conv_file_var.get()
        if not fp or not os.path.exists(fp):
            messagebox.showwarning("No File", "Please select a file first.")
            return
        if not ffmpeg_available():
            messagebox.showerror("FFmpeg", "FFmpeg is required for conversion.")
            return
        threading.Thread(
            target=self._do_conversion, args=(fp, op), daemon=True
        ).start()

    def _do_conversion(self, fp: str, op: str):
        base = os.path.splitext(fp)[0]
        ext_map = {
            "mp3": "mp3", "wav": "wav", "flac": "flac",
            "gif": "gif", "compress": "mp4", "extract": "mp3"
        }
        out_ext = ext_map.get(op, "mp4")
        out = f"{base}_{op}.{out_ext}"

        cmd_map = {
            "mp3":      ["ffmpeg", "-y", "-i", fp, "-vn", "-q:a", "0", out],
            "wav":      ["ffmpeg", "-y", "-i", fp, "-vn", "-acodec", "pcm_s16le", out],
            "flac":     ["ffmpeg", "-y", "-i", fp, "-vn", "-acodec", "flac", out],
            "gif":      ["ffmpeg", "-y", "-i", fp, "-vf",
                         "fps=10,scale=480:-1:flags=lanczos", "-loop", "0", out],
            "compress": ["ffmpeg", "-y", "-i", fp, "-vcodec", "libx264",
                         "-crf", "28", "-preset", "fast", out],
            "extract":  ["ffmpeg", "-y", "-i", fp, "-vn", "-q:a", "2", out],
        }
        cmd = cmd_map.get(op)
        if not cmd:
            return

        self.after(0, self._conv_log_msg, f"Starting: {op} → {os.path.basename(out)}")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                self.after(0, self._conv_log_msg,
                           f"✓ Done: {os.path.basename(out)}")
            else:
                self.after(0, self._conv_log_msg,
                           f"✗ Error: {result.stderr[-200:]}")
        except Exception as e:
            self.after(0, self._conv_log_msg, f"✗ Exception: {e}")

    def _run_trim(self):
        fp = self._conv_file_var.get()
        if not fp or not os.path.exists(fp):
            messagebox.showwarning("No File", "Please select a file first.")
            return
        start = self._trim_start.get().strip()
        end   = self._trim_end.get().strip()
        base  = os.path.splitext(fp)[0]
        ext   = os.path.splitext(fp)[1]
        out   = f"{base}_trimmed{ext}"
        cmd   = ["ffmpeg", "-y", "-i", fp,
                 "-ss", start, "-to", end,
                 "-c", "copy", out]
        threading.Thread(
            target=lambda: self._run_ffmpeg_cmd(cmd, out), daemon=True
        ).start()

    def _run_ffmpeg_cmd(self, cmd: list, out: str):
        self.after(0, self._conv_log_msg,
                   f"Running: {' '.join(cmd[-4:])}")
        try:
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode == 0:
                self.after(0, self._conv_log_msg,
                           f"✓ Saved: {os.path.basename(out)}")
            else:
                self.after(0, self._conv_log_msg, f"✗ {r.stderr[-200:]}")
        except Exception as e:
            self.after(0, self._conv_log_msg, f"✗ {e}")

    # ──────────────────────────────────────────────────────────
    #  TAB: TRANSCRIBE
    # ──────────────────────────────────────────────────────────

    def _build_transcribe_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=BG,
                                         scrollbar_button_color=BORDER)
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="◉ TRANSCRIPTION ENGINE",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, sticky="w", padx=24, pady=(24, 4))

        if not HAS_WHISPER:
            ctk.CTkLabel(scroll,
                         text="⚠  faster-whisper or openai-whisper not installed.\n"
                              "Install via:  pip install faster-whisper",
                         font=(FONT_MONO, 12), text_color=WARNING
                         ).grid(row=1, column=0, padx=24, pady=20)
            return

        cfg_card = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                 border_width=1, border_color=BORDER2)
        cfg_card.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 16))
        cfg_card.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(cfg_card, text="CONFIGURATION",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=0, column=0, columnspan=3, sticky="w",
                     padx=20, pady=(14, 8))

        # File
        ctk.CTkLabel(cfg_card, text="AUDIO/VIDEO FILE",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=0, sticky="w", padx=20)

        file_f = ctk.CTkFrame(cfg_card, fg_color="transparent")
        file_f.grid(row=2, column=0, columnspan=2, sticky="ew",
                    padx=20, pady=(4, 12))
        file_f.grid_columnconfigure(0, weight=1)

        self._tr_file_var = ctk.StringVar()
        ctk.CTkEntry(
            file_f, textvariable=self._tr_file_var,
            height=38, corner_radius=8, font=(FONT_MONO, 10),
            fg_color=CARD2, border_color=BORDER2, text_color=TEXT,
            state="readonly"
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(
            file_f, text="Browse", width=90, height=38,
            corner_radius=8, font=(FONT_MONO, 10),
            fg_color=NEON_CYAN, hover_color="#00C0CC", text_color="#000000",
            command=lambda: self._tr_file_var.set(
                filedialog.askopenfilename(
                    filetypes=[("Media", "*.mp4 *.mp3 *.wav *.m4a *.mkv *.webm")]
                ) or self._tr_file_var.get()
            )
        ).grid(row=0, column=1)

        # Model
        ctk.CTkLabel(cfg_card, text="WHISPER MODEL",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=2, sticky="w", padx=20)

        self._tr_model = ctk.StringVar(value="base")
        ctk.CTkOptionMenu(
            cfg_card,
            variable=self._tr_model,
            values=["tiny", "base", "small", "medium", "large", "large-v2"],
            width=150, height=38, corner_radius=8,
            fg_color=CARD2, button_color=NEON_PURPLE,
            button_hover_color="#9A30E8",
            font=(FONT_MONO, 11), dropdown_font=(FONT_MONO, 11),
            text_color=TEXT
        ).grid(row=2, column=2, sticky="w", padx=20, pady=(4, 12))

        # Language + Task
        ctk.CTkLabel(cfg_card, text="LANGUAGE",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=3, column=0, sticky="w", padx=20)

        self._tr_lang = ctk.StringVar(value="auto")
        ctk.CTkOptionMenu(
            cfg_card,
            variable=self._tr_lang,
            values=["auto", "en", "hi", "es", "fr", "de",
                    "zh", "ar", "ja", "ko", "ru", "pt"],
            width=150, height=38, corner_radius=8,
            fg_color=CARD2, button_color=NEON_CYAN,
            button_hover_color="#00C0CC",
            font=(FONT_MONO, 11), dropdown_font=(FONT_MONO, 11),
            text_color=TEXT
        ).grid(row=4, column=0, sticky="w", padx=20, pady=(4, 16))

        ctk.CTkLabel(cfg_card, text="TASK",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=3, column=1, sticky="w", padx=20)

        self._tr_task = ctk.StringVar(value="transcribe")
        ctk.CTkOptionMenu(
            cfg_card,
            variable=self._tr_task,
            values=["transcribe", "translate"],
            width=150, height=38, corner_radius=8,
            fg_color=CARD2, button_color=NEON_GREEN,
            button_hover_color="#00CC66",
            font=(FONT_MONO, 11), dropdown_font=(FONT_MONO, 11),
            text_color=TEXT
        ).grid(row=4, column=1, sticky="w", padx=20, pady=(4, 16))

        ctk.CTkButton(
            cfg_card, text="⚡ START TRANSCRIPTION",
            height=48, corner_radius=10,
            font=(FONT_MONO, 13, "bold"),
            fg_color=NEON_GREEN, hover_color="#00CC66", text_color="#000000",
            command=self._start_transcription
        ).grid(row=4, column=2, sticky="ew", padx=20, pady=(4, 16))

        # Progress
        self._tr_prog_label = ctk.CTkLabel(
            scroll, text="IDLE", font=(FONT_MONO, 11), text_color=MUTED
        )
        self._tr_prog_label.grid(row=2, column=0, sticky="w",
                                  padx=24, pady=(0, 4))

        self._tr_bar = NeonProgressBar(scroll, height=8, color=NEON_PURPLE)
        self._tr_bar.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 12))

        # Output
        ctk.CTkLabel(scroll, text="TRANSCRIPT OUTPUT",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=4, column=0, sticky="w", padx=24)

        self._tr_output = ctk.CTkTextbox(
            scroll, height=280,
            font=(FONT_MONO, 11), fg_color=CARD,
            text_color=NEON_GREEN, border_color=BORDER2, border_width=1
        )
        self._tr_output.grid(row=5, column=0, sticky="ew",
                              padx=24, pady=(4, 8))

        # Export buttons
        exp_row = ctk.CTkFrame(scroll, fg_color=BG)
        exp_row.grid(row=6, column=0, sticky="w", padx=24, pady=(0, 24))

        for lbl, clr, cmd in [
            ("Save TXT",  NEON_GREEN,  lambda: self._save_transcript("txt")),
            ("Save SRT",  NEON_CYAN,   lambda: self._save_transcript("srt")),
            ("Save VTT",  NEON_PURPLE, lambda: self._save_transcript("vtt")),
        ]:
            ctk.CTkButton(
                exp_row, text=lbl, width=100, height=34,
                corner_radius=8, font=(FONT_MONO, 10, "bold"),
                fg_color=CARD, hover_color=CARD2,
                border_width=1, border_color=clr, text_color=clr,
                command=cmd
            ).pack(side="left", padx=(0, 8))

        self._transcript_segments = []

    def _start_transcription(self):
        fp = self._tr_file_var.get()
        if not fp or not os.path.exists(fp):
            messagebox.showwarning("No File", "Select an audio/video file first.")
            return
        if self._transcription_thread and self._transcription_thread.is_alive():
            return
        self._tr_output.configure(state="normal")
        self._tr_output.delete("1.0", "end")
        self._tr_output.configure(state="disabled")
        self._transcription_thread = threading.Thread(
            target=self._do_transcription,
            args=(fp, self._tr_model.get(),
                  self._tr_lang.get(), self._tr_task.get()),
            daemon=True
        )
        self._transcription_thread.start()

    def _do_transcription(self, fp: str, model_name: str,
                           lang: str, task: str):
        self.after(0, self._tr_prog_label.configure,
                   {"text": f"Loading model: {model_name}…"})
        self.after(0, self._tr_bar.set, 0.1)
        try:
            if faster_whisper:
                model = faster_whisper.WhisperModel(model_name)
                lang_kw = {} if lang == "auto" else {"language": lang}
                segments, info = model.transcribe(fp, task=task, **lang_kw)
                self.after(0, self._tr_bar.set, 0.4)
                self.after(0, self._tr_prog_label.configure,
                           {"text": "Transcribing…"})
                segs = []
                for seg in segments:
                    segs.append({"start": seg.start, "end": seg.end,
                                  "text": seg.text})
                    self.after(0, self._tr_append, seg.text)
            else:
                import whisper as w
                model = w.load_model(model_name)
                self.after(0, self._tr_bar.set, 0.4)
                lang_kw = {} if lang == "auto" else {"language": lang}
                result = model.transcribe(fp, task=task, **lang_kw)
                segs = result.get("segments", [])
                self.after(0, self._tr_append, result.get("text", ""))

            self._transcript_segments = segs
            self.after(0, self._tr_bar.set, 1.0)
            self.after(0, self._tr_prog_label.configure,
                       {"text": f"✓ Done — {len(segs)} segments"})
        except Exception as e:
            self.after(0, self._tr_prog_label.configure,
                       {"text": f"✗ Error: {e}"})

    def _tr_append(self, text: str):
        self._tr_output.configure(state="normal")
        self._tr_output.insert("end", text + "\n")
        self._tr_output.see("end")
        self._tr_output.configure(state="disabled")

    def _save_transcript(self, fmt: str):
        segs = self._transcript_segments
        text = self._tr_output.get("1.0", "end").strip()
        if not text and not segs:
            messagebox.showinfo("Empty", "No transcript yet.")
            return
        fp = filedialog.asksaveasfilename(
            defaultextension=f".{fmt}",
            filetypes=[(fmt.upper(), f"*.{fmt}")]
        )
        if not fp:
            return
        with open(fp, "w", encoding="utf-8") as f:
            if fmt == "txt":
                f.write(text)
            elif fmt == "srt":
                for i, s in enumerate(segs, 1):
                    t0 = self._sec_to_srt(s["start"])
                    t1 = self._sec_to_srt(s["end"])
                    f.write(f"{i}\n{t0} --> {t1}\n{s['text'].strip()}\n\n")
            elif fmt == "vtt":
                f.write("WEBVTT\n\n")
                for i, s in enumerate(segs, 1):
                    t0 = self._sec_to_srt(s["start"]).replace(",", ".")
                    t1 = self._sec_to_srt(s["end"]).replace(",", ".")
                    f.write(f"{t0} --> {t1}\n{s['text'].strip()}\n\n")
        messagebox.showinfo("Saved", f"Transcript saved:\n{fp}")

    @staticmethod
    def _sec_to_srt(s: float) -> str:
        h = int(s // 3600)
        m = int((s % 3600) // 60)
        sc = s % 60
        return f"{h:02d}:{m:02d}:{sc:06.3f}".replace(".", ",")

    # ──────────────────────────────────────────────────────────
    #  TAB: AI TOOLS
    # ──────────────────────────────────────────────────────────

    def _build_ai_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=BG,
                                         scrollbar_button_color=BORDER)
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="✦ AI TOOLS",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, sticky="w", padx=24, pady=(24, 4))

        ctk.CTkLabel(scroll,
                     text="Paste a transcript or text below and generate AI-powered content.",
                     font=(FONT_MONO, 11), text_color=MUTED
                     ).grid(row=1, column=0, sticky="w", padx=24, pady=(0, 16))

        # Input
        in_card = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                border_width=1, border_color=BORDER2)
        in_card.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 16))
        in_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(in_card, text="INPUT TEXT / TRANSCRIPT",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=0, column=0, sticky="w", padx=20, pady=(14, 4))

        self._ai_input = ctk.CTkTextbox(
            in_card, height=150,
            font=(FONT_MONO, 11), fg_color=CARD2,
            text_color=TEXT, border_color=BORDER2, border_width=1
        )
        self._ai_input.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 16))

        # From transcript button
        ctk.CTkButton(
            in_card, text="← Load from Transcript Tab",
            width=220, height=32, corner_radius=8,
            font=(FONT_MONO, 10),
            fg_color=CARD2, hover_color=CARD3,
            border_width=1, border_color=NEON_CYAN, text_color=NEON_CYAN,
            command=self._load_transcript_to_ai
        ).grid(row=2, column=0, sticky="w", padx=20, pady=(0, 14))

        # Tool buttons
        tools_grid = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                   border_width=1, border_color=BORDER2)
        tools_grid.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 16))
        tools_grid.grid_columnconfigure((0, 1, 2), weight=1)

        ctk.CTkLabel(tools_grid, text="GENERATORS",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=0, column=0, columnspan=3, sticky="w",
                     padx=20, pady=(14, 8))

        tools = [
            ("📋 AI Summary",    NEON_GREEN,  "summary"),
            ("💡 Key Points",    NEON_CYAN,   "keypoints"),
            ("✍️ Blog Post",     NEON_PURPLE, "blog"),
            ("💼 LinkedIn Post", NEON_BLUE,   "linkedin"),
            ("📝 Study Notes",   NEON_ORANGE, "notes"),
            ("❓ MCQ Quiz",      NEON_PINK,   "mcq"),
        ]

        for idx, (name, clr, key) in enumerate(tools):
            col = idx % 3
            row = idx // 3 + 1
            ctk.CTkButton(
                tools_grid, text=name, height=46,
                corner_radius=10, font=(FONT_MONO, 11, "bold"),
                fg_color=CARD2, hover_color=CARD3,
                border_width=1, border_color=clr, text_color=clr,
                command=lambda k=key, c=clr: self._run_ai_tool(k, c)
            ).grid(row=row, column=col, padx=12, pady=6, sticky="ew")

        tools_grid.grid_rowconfigure((1, 2), pad=0)

        # Output
        ctk.CTkLabel(scroll, text="AI OUTPUT",
                     font=(FONT_MONO, 10, "bold"),
                     text_color=MUTED).grid(
                     row=4, column=0, sticky="w", padx=24, pady=(0, 4))

        self._ai_loading = ctk.CTkLabel(
            scroll, text="",
            font=(FONT_MONO, 11), text_color=NEON_CYAN
        )
        self._ai_loading.grid(row=5, column=0, sticky="w", padx=24)

        self._ai_output = ctk.CTkTextbox(
            scroll, height=300,
            font=(FONT_MONO, 11), fg_color=CARD,
            text_color=TEXT, border_color=BORDER2, border_width=1
        )
        self._ai_output.grid(row=6, column=0, sticky="ew",
                              padx=24, pady=(4, 8))

        ctk.CTkButton(
            scroll, text="⎘ Copy Output",
            width=140, height=34, corner_radius=8,
            font=(FONT_MONO, 10, "bold"),
            fg_color=CARD, hover_color=CARD2,
            border_width=1, border_color=NEON_GREEN, text_color=NEON_GREEN,
            command=self._copy_ai_output
        ).grid(row=7, column=0, sticky="w", padx=24, pady=(0, 24))

    def _load_transcript_to_ai(self):
        if hasattr(self, "_tr_output"):
            txt = self._tr_output.get("1.0", "end").strip()
            if txt:
                self._ai_input.delete("1.0", "end")
                self._ai_input.insert("1.0", txt)
                self._switch_tab("ai")

    def _run_ai_tool(self, key: str, clr: str):
        text = self._ai_input.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("No Input", "Paste some text in the input box first.")
            return
        self._ai_output.configure(state="normal")
        self._ai_output.delete("1.0", "end")
        self._ai_output.configure(state="disabled")
        self._ai_loading.configure(text="⚡ Generating…", text_color=clr)
        threading.Thread(
            target=self._do_ai_tool, args=(key, text), daemon=True
        ).start()

    def _do_ai_tool(self, key: str, text: str):
        """Local rule-based generation (no external API needed)."""
        import textwrap
        sentences = [s.strip() for s in re.split(r'[.!?]+', text) if len(s.strip()) > 20]
        words     = text.split()

        prompts = {
            "summary": self._ai_summary,
            "keypoints": self._ai_keypoints,
            "blog": self._ai_blog,
            "linkedin": self._ai_linkedin,
            "notes": self._ai_notes,
            "mcq": self._ai_mcq,
        }

        fn = prompts.get(key, lambda t, s, w: "Feature not available.")
        result = fn(text, sentences, words)
        self.after(0, self._ai_set_output, result)
        self.after(0, self._ai_loading.configure, {"text": "✓ Done"})

    def _ai_summary(self, text, sentences, words):
        count = max(3, len(sentences) // 6)
        step  = max(1, len(sentences) // count)
        chosen = [sentences[i] for i in range(0, len(sentences), step)][:count]
        wc = len(words)
        return (
            f"── SUMMARY ({wc} words → {len(chosen)} key sentences) ──\n\n"
            + "\n\n".join(f"▸ {s}." for s in chosen)
        )

    def _ai_keypoints(self, text, sentences, words):
        kw_pat = re.compile(
            r'\b(important|key|main|first|second|third|finally|therefore|'
            r'because|since|result|conclusion|however|but|also|note)\b',
            re.I
        )
        scored = sorted(
            sentences,
            key=lambda s: len(kw_pat.findall(s)) + len(s.split()) * 0.01,
            reverse=True
        )[:8]
        return "── KEY POINTS ──\n\n" + "\n".join(f"  {i+1}. {s}." for i, s in enumerate(scored))

    def _ai_blog(self, text, sentences, words):
        title = " ".join(words[:8]).title() + "..."
        intro = " ".join(sentences[:2]) + "." if sentences else text[:200]
        body_sentences = sentences[2:min(len(sentences), 14)]
        body = " ".join(body_sentences)
        return (
            f"── BLOG POST ──\n\n"
            f"# {title}\n\n"
            f"## Introduction\n{intro}\n\n"
            f"## Main Content\n{body}\n\n"
            f"## Conclusion\nIn summary, the content covered above provides valuable "
            f"insights worth exploring further. Whether you are a beginner or an "
            f"expert, these points offer a solid foundation for deeper understanding.\n\n"
            f"*Generated by UltraTube Studio Pro*"
        )

    def _ai_linkedin(self, text, sentences, words):
        hook    = sentences[0] + "." if sentences else text[:100]
        insight = sentences[1] + "." if len(sentences) > 1 else ""
        return (
            f"── LINKEDIN POST ──\n\n"
            f"🚀 {hook}\n\n"
            f"Here's what I learned:\n\n"
            + "\n".join(f"✅ {s}." for s in sentences[2:6]) +
            f"\n\n{insight}\n\n"
            f"What do you think? Drop your thoughts below 👇\n\n"
            f"#Learning #Growth #Content #YouTube"
        )

    def _ai_notes(self, text, sentences, words):
        chunks = [sentences[i:i+3] for i in range(0, len(sentences), 3)]
        out = "── STUDY NOTES ──\n\n"
        for i, chunk in enumerate(chunks[:8], 1):
            out += f"[Section {i}]\n"
            out += "\n".join(f"  • {s}." for s in chunk) + "\n\n"
        return out

    def _ai_mcq(self, text, sentences, words):
        qs = []
        for i, s in enumerate(sentences[:5], 1):
            ws = s.split()
            if len(ws) < 6:
                continue
            blank_i = random.randint(len(ws)//3, 2*len(ws)//3)
            answer  = ws[blank_i]
            distractors = random.sample(
                [w for w in words if len(w) > 4 and w != answer][:20]
                or ["option1", "option2", "option3"], k=min(3, 3)
            )
            options = [answer] + distractors
            random.shuffle(options)
            correct_letter = "ABCD"[options.index(answer)]
            filled = ws.copy()
            filled[blank_i] = "______"
            qs.append(
                f"Q{i}: {' '.join(filled)}?\n"
                + "\n".join(f"  {chr(65+j)}) {o}" for j, o in enumerate(options))
                + f"\n  ✓ Answer: {correct_letter}\n"
            )
        return "── MCQ QUIZ ──\n\n" + "\n".join(qs) if qs else "Not enough text for MCQs."

    def _ai_set_output(self, text: str):
        self._ai_output.configure(state="normal")
        self._ai_output.insert("1.0", text)
        self._ai_output.configure(state="disabled")

    def _copy_ai_output(self):
        txt = self._ai_output.get("1.0", "end").strip()
        self.clipboard_clear()
        self.clipboard_append(txt)

    # ──────────────────────────────────────────────────────────
    #  TAB: ANALYTICS
    # ──────────────────────────────────────────────────────────

    def _build_analytics_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=BG,
                                         scrollbar_button_color=BORDER)
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="▦ ANALYTICS DASHBOARD",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, sticky="w", padx=24, pady=(24, 4))

        # Stats row
        stats_row = ctk.CTkFrame(scroll, fg_color=BG)
        stats_row.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 20))
        stats_row.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self._stat_total  = StatCard(stats_row, "Total Downloads", "0",
                                      NEON_GREEN,  "⬇")
        self._stat_size   = StatCard(stats_row, "Total Size",      "0 B",
                                      NEON_CYAN,   "◈")
        self._stat_month  = StatCard(stats_row, "This Month",      "0",
                                      NEON_PURPLE, "◑")
        self._stat_year   = StatCard(stats_row, "This Year",       "0",
                                      NEON_ORANGE, "✦")

        self._stat_total.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._stat_size.grid( row=0, column=1, sticky="ew", padx=4)
        self._stat_month.grid(row=0, column=2, sticky="ew", padx=4)
        self._stat_year.grid( row=0, column=3, sticky="ew", padx=(8, 0))

        # More stats
        row2 = ctk.CTkFrame(scroll, fg_color=BG)
        row2.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 20))
        row2.grid_columnconfigure((0, 1), weight=1)

        self._stat_chan = StatCard(row2, "Top Channel", "—",
                                   NEON_PINK,   "◉")
        self._stat_res  = StatCard(row2, "Top Resolution", "—",
                                   NEON_YELLOW, "◈")
        self._stat_chan.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._stat_res.grid( row=0, column=1, sticky="ew", padx=(8, 0))

        # Charts
        if HAS_MATPLOTLIB:
            charts_card = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                                        border_width=1, border_color=BORDER2)
            charts_card.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 20))

            ctk.CTkLabel(charts_card, text="DOWNLOAD TRENDS",
                         font=(FONT_MONO, 12, "bold"),
                         text_color=NEON_CYAN).grid(
                         row=0, column=0, sticky="w", padx=20, pady=(14, 8))

            self._chart_frame = ctk.CTkFrame(charts_card, fg_color=CARD,
                                              height=260)
            self._chart_frame.grid(row=1, column=0, sticky="ew",
                                    padx=16, pady=(0, 16))
            self._chart_frame.grid_columnconfigure(0, weight=1)
            self._chart_widget = None
        else:
            ctk.CTkLabel(scroll,
                         text="Install matplotlib for charts:  pip install matplotlib",
                         font=(FONT_MONO, 11), text_color=WARNING
                         ).grid(row=3, column=0, padx=24, pady=10)

        ctk.CTkButton(
            scroll, text="⟳ REFRESH",
            width=110, height=36, corner_radius=8,
            font=(FONT_MONO, 11, "bold"),
            fg_color=NEON_CYAN, hover_color="#00C0CC", text_color="#000000",
            command=self._refresh_analytics
        ).grid(row=4, column=0, sticky="w", padx=24, pady=(0, 24))

    def _refresh_analytics(self):
        s = self.db.get_stats()
        self._stat_total.update_value(str(s["total_count"]))
        self._stat_size.update_value(fmt_size(s["total_size"]))
        self._stat_month.update_value(str(s["this_month"]))
        self._stat_year.update_value(str(s["this_year"]))
        self._stat_chan.update_value(s["top_channel"][:20])
        self._stat_res.update_value(s["top_res"])

        if HAS_MATPLOTLIB and hasattr(self, "_chart_frame"):
            self._draw_charts(s)

    def _draw_charts(self, s: dict):
        if hasattr(self, "_chart_widget") and self._chart_widget:
            try:
                self._chart_widget.get_tk_widget().destroy()
            except Exception:
                pass

        fig = Figure(figsize=(9, 2.6), dpi=88)
        fig.patch.set_facecolor(CARD)
        fig.subplots_adjust(wspace=0.4)

        # Monthly bar chart
        ax1 = fig.add_subplot(1, 2, 1)
        ax1.set_facecolor(CARD2)
        months = list(s["by_month"].keys())[-12:]
        counts = [s["by_month"][m] for m in months]
        labels = [m[-5:] for m in months]
        if months:
            bars = ax1.bar(range(len(months)), counts,
                           color=NEON_CYAN, alpha=0.8)
            ax1.set_xticks(range(len(labels)))
            ax1.set_xticklabels(labels, rotation=45, fontsize=6,
                                  color=TEXT2)
        ax1.set_title("Downloads / Month", color=TEXT, fontsize=8)
        ax1.tick_params(colors=MUTED, labelsize=6)
        for sp in ax1.spines.values():
            sp.set_edgecolor(BORDER2)
        ax1.yaxis.label.set_color(TEXT2)

        # Resolution pie
        ax2 = fig.add_subplot(1, 2, 2)
        ax2.set_facecolor(CARD2)
        res_data = s.get("by_res", {})
        if res_data:
            clrs = [NEON_GREEN, NEON_CYAN, NEON_PURPLE,
                    NEON_PINK, NEON_ORANGE, NEON_YELLOW]
            ax2.pie(
                list(res_data.values()),
                labels=list(res_data.keys()),
                colors=clrs[:len(res_data)],
                textprops={"color": TEXT2, "fontsize": 7},
                startangle=140
            )
        ax2.set_title("By Resolution", color=TEXT, fontsize=8)

        canv = FigureCanvasTkAgg(fig, master=self._chart_frame)
        canv.draw()
        canv.get_tk_widget().pack(fill="both", expand=True)
        self._chart_widget = canv

    def _refresh_stats(self):
        if hasattr(self, "_stat_total"):
            self._refresh_analytics()

    # ──────────────────────────────────────────────────────────
    #  TAB: SETTINGS
    # ──────────────────────────────────────────────────────────

    def _build_settings_tab(self, parent):
        scroll = ctk.CTkScrollableFrame(parent, fg_color=BG,
                                         scrollbar_button_color=BORDER)
        scroll.pack(fill="both", expand=True)
        scroll.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(scroll, text="⚙ SETTINGS",
                     font=(FONT_MONO, 16, "bold"),
                     text_color=NEON_CYAN).grid(
                     row=0, column=0, sticky="w", padx=24, pady=(24, 4))

        def section(row, title):
            f = ctk.CTkFrame(scroll, fg_color=CARD, corner_radius=16,
                              border_width=1, border_color=BORDER2)
            f.grid(row=row, column=0, sticky="ew", padx=24, pady=(0, 16))
            f.grid_columnconfigure((0, 1), weight=1)
            ctk.CTkLabel(f, text=title,
                         font=(FONT_MONO, 12, "bold"),
                         text_color=NEON_CYAN).grid(
                         row=0, column=0, columnspan=2, sticky="w",
                         padx=20, pady=(14, 8))
            return f

        # Paths
        path_sec = section(1, "◈ PATHS")

        ctk.CTkLabel(path_sec, text="DEFAULT DOWNLOAD FOLDER",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=0, sticky="w", padx=20)

        pf = ctk.CTkFrame(path_sec, fg_color="transparent")
        pf.grid(row=2, column=0, columnspan=2, sticky="ew",
                padx=20, pady=(4, 16))
        pf.grid_columnconfigure(0, weight=1)

        self._s_dir_var = ctk.StringVar(value=self.download_dir)
        ctk.CTkEntry(
            pf, textvariable=self._s_dir_var,
            height=38, corner_radius=8, font=(FONT_MONO, 11),
            fg_color=CARD2, border_color=BORDER2, text_color=TEXT,
            state="readonly"
        ).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(
            pf, text="Browse", width=90, height=38,
            corner_radius=8, font=(FONT_MONO, 10),
            fg_color=NEON_CYAN, hover_color="#00C0CC", text_color="#000000",
            command=self._settings_browse_dir
        ).grid(row=0, column=1)

        # Network
        net_sec = section(2, "◑ NETWORK")

        ctk.CTkLabel(net_sec, text="CONCURRENT FRAGMENTS",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=1, column=0, sticky="w", padx=20)

        self._s_threads = ctk.IntVar(
            value=self._cfg.get("concurrent_fragments", 4)
        )
        ctk.CTkSlider(
            net_sec, from_=1, to=16, number_of_steps=15,
            variable=self._s_threads,
            fg_color=CARD2, progress_color=NEON_CYAN,
            button_color=NEON_CYAN, button_hover_color="#00C0CC",
            width=200
        ).grid(row=2, column=0, sticky="w", padx=20, pady=(4, 4))

        self._s_threads_lbl = ctk.CTkLabel(
            net_sec, text=str(self._s_threads.get()),
            font=(FONT_MONO, 11, "bold"), text_color=NEON_CYAN
        )
        self._s_threads_lbl.grid(row=2, column=1, sticky="w", padx=8)
        self._s_threads.trace_add(
            "write",
            lambda *_: self._s_threads_lbl.configure(
                text=str(self._s_threads.get()))
        )

        ctk.CTkLabel(net_sec, text="RETRY ATTEMPTS",
                     font=(FONT_MONO, 9), text_color=MUTED
                     ).grid(row=3, column=0, sticky="w", padx=20, pady=(8, 0))

        self._s_retries = ctk.IntVar(value=self._cfg.get("retries", 5))
        ctk.CTkSlider(
            net_sec, from_=1, to=20, number_of_steps=19,
            variable=self._s_retries,
            fg_color=CARD2, progress_color=NEON_GREEN,
            button_color=NEON_GREEN, button_hover_color="#00CC66",
            width=200
        ).grid(row=4, column=0, sticky="w", padx=20, pady=(4, 16))

        # Info
        info_sec = section(3, "✦ SYSTEM INFO")

        info = [
            ("Platform",  platform.system() + " " + platform.release()),
            ("Python",    sys.version.split()[0]),
            ("yt-dlp",    yt_dlp.version.__version__),
            ("FFmpeg",    "✓ Found" if ffmpeg_available() else "✗ Not found"),
            ("Whisper",   "✓ Available" if HAS_WHISPER else "✗ Not installed"),
            ("Matplotlib","✓ Available" if HAS_MATPLOTLIB else "✗ Not installed"),
            ("DB Path",   self._db_path),
        ]

        for i, (k, v) in enumerate(info):
            ctk.CTkLabel(info_sec, text=k + ":",
                         font=(FONT_MONO, 10), text_color=MUTED
                         ).grid(row=i+1, column=0, sticky="w",
                                padx=20, pady=2)
            ctk.CTkLabel(info_sec, text=v,
                         font=(FONT_MONO, 10, "bold"),
                         text_color=NEON_GREEN if "✓" in v else
                                     DANGER if "✗" in v else TEXT
                         ).grid(row=i+1, column=1, sticky="w",
                                padx=8, pady=2)

        # Save
        ctk.CTkButton(
            scroll, text="💾 SAVE SETTINGS",
            width=160, height=44, corner_radius=10,
            font=(FONT_MONO, 12, "bold"),
            fg_color=NEON_GREEN, hover_color="#00CC66", text_color="#000000",
            command=self._save_settings
        ).grid(row=4, column=0, sticky="w", padx=24, pady=(0, 32))

    def _settings_browse_dir(self):
        p = filedialog.askdirectory(initialdir=self.download_dir)
        if p:
            self.download_dir = p
            self._s_dir_var.set(p)
            self.folder_var.set(p)

    def _save_settings(self):
        self._cfg["concurrent_fragments"] = self._s_threads.get()
        self._cfg["retries"]              = self._s_retries.get()
        self._cfg["download_dir"]         = self._s_dir_var.get()
        self.download_dir                 = self._s_dir_var.get()
        self._save_cfg()
        messagebox.showinfo("Saved", "Settings saved successfully.")

    # ──────────────────────────────────────────────────────────
    #  DOWNLOADER LOGIC
    # ──────────────────────────────────────────────────────────

    def _on_mode_change(self, value: str):
        if value == "Batch":
            self._batch_frame.grid()
        else:
            self._batch_frame.grid_remove()

    def _on_paste(self):
        url = self.url_var.get().strip()
        if url and validate_url(url):
            self.url_entry.configure(border_color=NEON_GREEN)
            self.after(800, lambda: self.url_entry.configure(border_color=BORDER2))

    def _show(self, frame, row: int, show: bool = True):
        container = frame.master
        if show:
            frame.grid(row=row, column=0, sticky="ew", padx=24, pady=(0, 16))
        else:
            frame.grid_remove()

    def _browse_folder(self):
        p = filedialog.askdirectory(initialdir=self.download_dir)
        if p:
            self.download_dir = p
            self.folder_var.set(p)

    def _flash_entry(self):
        for c in [DANGER, BORDER2, DANGER, BORDER2]:
            self.url_entry.configure(border_color=c)
            self.update()
            time.sleep(0.10)
        self.url_entry.configure(border_color=BORDER2)

    def _fetch_info(self, auto_download: bool = False):
        mode = self._dl_mode.get()
        if mode == "Batch":
            self._start_batch_download()
            return

        url = self.url_var.get().strip()
        if not url:
            self._flash_entry()
            return
        if not validate_url(url):
            messagebox.showwarning("Invalid URL",
                                   "Please enter a valid YouTube URL.")
            return

        self.db.add_history(url)
        self.fetch_btn.configure(state="disabled", text="FETCHING…")
        self._show(self.info_frame,  row=1, show=False)
        self._show(self.opts_frame,  row=2, show=False)
        self._top_status.configure(text="● FETCHING", text_color=NEON_YELLOW)

        threading.Thread(
            target=self._do_fetch,
            args=(url, mode, auto_download),
            daemon=True
        ).start()

    def _do_fetch(self, url: str, mode: str, auto_dl: bool):
        ydl_opts = {
            "quiet":       True,
            "no_warnings": True,
            "skip_download": True,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if mode in ("Playlist", "Channel") and "entries" in info:
                self._playlist_info = list(info.get("entries", []))
                self.after(0, self._display_playlist_info, info, mode)
            else:
                if "entries" in info:
                    info = info["entries"][0]
                self.video_info = info
                self.after(0, self._display_info, info, auto_dl)
        except Exception as e:
            self.after(0, self._fetch_error, str(e))

    def _display_info(self, info: dict, auto_dl: bool = False):
        self.fetch_btn.configure(state="normal", text="⚡ FETCH")
        self._top_status.configure(text="● READY", text_color=NEON_GREEN)

        title = info.get("title", "Unknown")
        self.title_label.configure(text=title)

        dur   = fmt_dur(info.get("duration", 0))
        chan  = info.get("uploader", "Unknown")
        views = f"{info.get('view_count', 0):,}"
        self.meta_label.configure(
            text=f"⏱ {dur}  ·  📺 {chan}  ·  👁 {views} views"
        )

        fmts    = info.get("formats", [])
        heights = sorted({f.get("height") for f in fmts
                          if f.get("height")}, reverse=True)
        res_str = self._res_label(heights[0]) if heights else "unknown"
        all_res = "  ".join(self._res_label(h) for h in heights[:6])
        self.res_avail_label.configure(
            text=f"✨ Best: {res_str}  ·  Available: {all_res}"
        )

        # Duplicate check
        if self._no_dup_var.get() and \
                self.db.is_duplicate(info.get("webpage_url", "")):
            self.dup_label.configure(
                text="⚠ Already downloaded (skip duplicates is ON)"
            )
        else:
            self.dup_label.configure(text="")

        self._load_thumbnail(info.get("thumbnail", ""))
        self._show(self.info_frame, row=1, show=True)
        self._show(self.opts_frame, row=2, show=True)

        if auto_dl:
            self.after(500, self._start_download)

    def _display_playlist_info(self, info: dict, mode: str):
        self.fetch_btn.configure(state="normal", text="⚡ FETCH")
        self._top_status.configure(text="● READY", text_color=NEON_GREEN)
        n = len(self._playlist_info)
        pname = info.get("title") or info.get("uploader") or "Playlist"

        self.title_label.configure(
            text=f"{'📋' if mode=='Playlist' else '📺'} {pname}"
        )
        self.meta_label.configure(
            text=f"{n} videos found  ·  Mode: {mode}"
        )
        self.res_avail_label.configure(
            text="✨ All videos will be downloaded at selected quality"
        )
        self.dup_label.configure(text="")
        self.thumb_label.configure(text=f"{'📋' if mode=='Playlist' else '📺'}",
                                    font=(FONT_MONO, 48))

        self._show(self.info_frame, row=1, show=True)
        self._show(self.opts_frame, row=2, show=True)

    def _res_label(self, h: int) -> str:
        if h >= 4320: return "8K"
        if h >= 2160: return "4K"
        if h >= 1440: return "2K"
        if h >= 1080: return "1080p"
        if h >= 720:  return "720p"
        if h > 0:     return f"{h}p"
        return "?"

    def _load_thumbnail(self, url: str):
        if not url:
            self.thumb_label.configure(text="🎬", font=(FONT_MONO, 48))
            return
        try:
            r   = requests.get(url, timeout=8)
            img = Image.open(BytesIO(r.content)).convert("RGBA")
            img.thumbnail((200, 120), Image.LANCZOS)
            # Add neon border glow
            mask = Image.new("L", img.size, 0)
            draw = ImageDraw.Draw(mask)
            draw.rounded_rectangle([0, 0, *img.size], radius=10, fill=255)
            glow_img = Image.new("RGBA", img.size, (0, 240, 255, 50))
            rounded  = Image.new("RGBA", img.size, (0, 0, 0, 0))
            rounded.paste(img, mask=mask)
            self.thumb_image = ImageTk.PhotoImage(rounded)
            self.thumb_label.configure(image=self.thumb_image, text="")
        except Exception:
            self.thumb_label.configure(text="🎬", font=(FONT_MONO, 48))

    def _fetch_error(self, msg: str):
        self.fetch_btn.configure(state="normal", text="⚡ FETCH")
        self._top_status.configure(text="● ERROR", text_color=DANGER)
        messagebox.showerror("Fetch Error",
                             f"Could not retrieve video info.\n\n{msg[:400]}")

    # ── Download ──────────────────────────────────────────────

    def _get_format_string(self) -> str:
        res = self.res_var.get()
        fmt = self.fmt_var.get()

        if fmt in ("mp3", "m4a", "wav", "flac") or res == "Audio Only":
            return "bestaudio/best"

        h_map = {
            "8K (4320p)":     4320,
            "4K HDR (2160p)": 2160,
            "4K (2160p)":     2160,
            "2K (1440p)":     1440,
            "1080p 60fps":    1080,
            "1080p":          1080,
            "720p 60fps":     720,
            "720p":           720,
            "480p":           480,
            "360p":           360,
        }
        fps_required = "60fps" in res
        h = h_map.get(res)

        if h:
            fps_filt = "[fps>50]" if fps_required else ""
            return (
                f"bestvideo[height<={h}]{fps_filt}[ext=mp4]"
                f"+bestaudio[ext=m4a]"
                f"/bestvideo[height<={h}]{fps_filt}+bestaudio"
                f"/best[height<={h}]/best"
            )
        # HDR preference for 4K HDR
        if "HDR" in res:
            return ("bestvideo[height<=2160][dynamic_range=HDR]+bestaudio"
                    "/bestvideo[height<=2160]+bestaudio/best")
        return "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"

    def _start_download(self):
        mode = self._dl_mode.get()
        if mode in ("Playlist", "Channel") and self._playlist_info:
            self._start_playlist_download()
            return

        if not self.video_info:
            return
        if self.dl_thread and self.dl_thread.is_alive():
            return

        # Duplicate guard
        url = self.video_info.get("webpage_url", "")
        if self._no_dup_var.get() and self.db.is_duplicate(url):
            if not messagebox.askyesno(
                "Duplicate",
                "This video was already downloaded.\nDownload again?"
            ):
                return

        self.cancel_flag.clear()
        self.pause_flag.clear()
        self._dl_start_t    = time.time()
        self._speed_points  = []

        self._show(self.prog_frame, row=3, show=True)
        self._neon_bar.set(0)
        self._neon_bar.set_color(NEON_CYAN)
        self.pct_label.configure(text="0.0%", text_color=NEON_CYAN)
        for lbl in (self._sp_speed, self._sp_dled, self._sp_total,
                    self._sp_eta, self._sp_frags):
            lbl.configure(text="—")
        self.status_label.configure(text="")
        self.stage_label.configure(text="⚡ INITIALIZING…")
        self.dl_btn.configure(state="disabled")
        self.fetch_btn.configure(state="disabled")
        self._top_status.configure(text="● DOWNLOADING", text_color=NEON_CYAN)

        self.dl_thread = threading.Thread(
            target=self._do_download, daemon=True
        )
        self.dl_thread.start()

    def _start_playlist_download(self):
        if not self._playlist_info:
            return
        total = len(self._playlist_info)
        if not messagebox.askyesno(
            "Playlist Download",
            f"Download all {total} videos?\n"
            f"Format: {self.res_var.get()}  ·  {self.fmt_var.get().upper()}"
        ):
            return

        self.cancel_flag.clear()
        self._show(self.prog_frame, row=3, show=True)
        self.stage_label.configure(text=f"⚡ PLAYLIST: 0 / {total}")
        self.dl_btn.configure(state="disabled")
        self.fetch_btn.configure(state="disabled")
        self._top_status.configure(text="● PLAYLIST", text_color=NEON_PURPLE)

        threading.Thread(
            target=self._do_playlist_download,
            args=(list(self._playlist_info), total),
            daemon=True
        ).start()

    def _do_playlist_download(self, entries: list, total: int):
        for i, entry in enumerate(entries):
            if self.cancel_flag.is_set():
                break
            self.after(0, self.stage_label.configure,
                       {"text": f"⚡ VIDEO {i+1}/{total}: {(entry.get('title',''))[:40]}"})
            self.after(0, self._neon_bar.set, i / total)
            self.after(0, self.pct_label.configure,
                       {"text": f"{i}/{total}"})

            url = entry.get("webpage_url") or entry.get("url", "")
            if not url:
                continue

            title = sanitize_filename(entry.get("title", f"video_{i}"))
            out   = os.path.join(self.download_dir, f"{title}.%(ext)s")
            fmt   = self.fmt_var.get()
            merge = "mp4" if ffmpeg_available() else "mkv"

            db_id = self.db.add_download(
                url, title,
                entry.get("uploader", ""), entry.get("duration", 0),
                self.res_var.get(), out, fmt, mode="playlist"
            )

            ydl_opts = {
                "format":        self._get_format_string(),
                "outtmpl":       out,
                "quiet":         True,
                "no_warnings":   True,
                "noplaylist":    True,
                "merge_output_format": merge,
                "retries":       self._cfg.get("retries", 5),
                "fragment_retries": 10,
                "concurrent_fragment_downloads":
                    self._cfg.get("concurrent_fragments", 4),
            }
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    ydl.download([url])
                self.db.update_download(db_id, status="completed",
                                         finished_at=now_str())
            except Exception as e:
                self.db.update_download(db_id, status="failed",
                                         error_msg=str(e)[:300])

        self.after(0, self._playlist_complete, total)

    def _playlist_complete(self, total: int):
        self._neon_bar.set(1)
        self._neon_bar.set_color(NEON_GREEN)
        self.stage_label.configure(
            text=f"✅ PLAYLIST COMPLETE — {total} videos"
        )
        self.dl_btn.configure(state="normal")
        self.fetch_btn.configure(state="normal")
        self._top_status.configure(text="● READY", text_color=NEON_GREEN)
        self._refresh_stats()

    def _start_batch_download(self):
        raw   = self._batch_text.get("1.0", "end").strip()
        urls  = [u.strip() for u in raw.splitlines()
                 if u.strip() and validate_url(u.strip())][:200]
        if not urls:
            messagebox.showwarning("Batch", "No valid URLs found.")
            return
        if not messagebox.askyesno("Batch Download",
                                   f"Download {len(urls)} URLs?"):
            return
        for url in urls:
            self.db.add_to_queue(url, resolution=self.res_var.get(),
                                  fmt=self.fmt_var.get())
        self._switch_tab("queue")
        self._refresh_queue_view()

    def _do_download(self):
        info  = self.video_info
        url   = info.get("webpage_url", info.get("url", ""))
        title = sanitize_filename(info.get("title", "video"))
        out   = os.path.join(self.download_dir, f"{title}.%(ext)s")
        fmt   = self.fmt_var.get()
        merge = fmt if fmt in ("mp4", "mkv", "webm") else \
                "mp4" if ffmpeg_available() else "mkv"

        db_id = self.db.add_download(
            url, title,
            info.get("uploader", ""), info.get("duration", 0),
            self.res_var.get(), out, fmt
        )
        self._current_row_id = db_id

        def progress_hook(d):
            if self.cancel_flag.is_set():
                raise yt_dlp.utils.DownloadError("Cancelled by user")
            while self.pause_flag.is_set():
                time.sleep(0.3)

            status = d.get("status")
            if status == "downloading":
                total   = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                dled    = d.get("downloaded_bytes", 0)
                pct     = (dled / total) if total else 0
                elapsed = max(0.1, time.time() - self._dl_start_t)
                speed   = dled / elapsed
                eta     = (total - dled) / speed if speed > 0 and total else 0
                frags   = d.get("fragment_index", "?")
                total_f = d.get("fragment_count", "?")

                size_now = d.get("file_size") or total
                self.after(0, self._update_progress,
                           pct, dled, total, speed, eta,
                           f"{frags}/{total_f}")
                self.after(0, self._update_speed_graph, speed)

            elif status == "finished":
                self.after(0, self.stage_label.configure,
                           {"text": "⚙ MERGING WITH FFMPEG…",
                            "text_color": WARNING})
                self.after(0, self._neon_bar.set_color, WARNING)

        # Audio extraction postprocessors
        pp = []
        if fmt in ("mp3", "m4a", "wav", "flac"):
            pp.append({
                "key": "FFmpegExtractAudio",
                "preferredcodec": fmt,
                "preferredquality": "0",
            })
        elif ffmpeg_available() and fmt in ("mp4", "mkv", "webm"):
            pp.append({
                "key": "FFmpegVideoConvertor",
                "preferedformat": fmt,
            })

        # Subtitle options
        sub_opts = {}
        if self._subtitles_var.get():
            sub_opts = {
                "writesubtitles": True,
                "writeautomaticsub": True,
                "subtitleslangs": ["en"],
            }

        # Thumbnail
        if self._thumbnail_var.get():
            pp.append({"key": "EmbedThumbnail"})

        ydl_opts = {
            "format":            self._get_format_string(),
            "outtmpl":           out,
            "progress_hooks":    [progress_hook],
            "quiet":             True,
            "no_warnings":       True,
            "noplaylist":        True,
            "merge_output_format": merge,
            "postprocessors":    pp,
            "socket_timeout":    30,
            "retries":           self._cfg.get("retries", 5),
            "fragment_retries":  10,
            "concurrent_fragment_downloads":
                self._cfg.get("concurrent_fragments", 4),
            "continuedl":        True,  # Resume support
            "addmetadata":       self._metadata_var.get(),
            **sub_opts,
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

            # Get actual file size
            final_path = out.replace("%(ext)s", merge)
            actual_size = 0
            for ext in [merge, "mp3", "m4a", "wav", "flac", "webm", "mkv"]:
                p = out.replace("%(ext)s", ext)
                if os.path.exists(p):
                    actual_size = os.path.getsize(p)
                    final_path  = p
                    break

            self.db.update_download(
                db_id,
                status="completed",
                file_size=actual_size,
                file_path=final_path,
                finished_at=now_str()
            )
            self.after(0, self._download_complete, title, merge, final_path)

        except yt_dlp.utils.DownloadError as e:
            msg = str(e)
            self.db.update_download(db_id, status="cancelled" if "Cancelled" in msg
                                    else "failed", error_msg=msg[:300])
            if "Cancelled" in msg:
                self.after(0, self._download_cancelled)
            else:
                self.after(0, self._download_error, msg)
        except Exception as e:
            self.db.update_download(db_id, status="failed", error_msg=str(e))
            self.after(0, self._download_error, str(e))

    def _update_progress(self, pct, dled, total, speed, eta, frags):
        self._neon_bar.set(pct)
        self.pct_label.configure(text=f"{pct*100:.1f}%")
        self._sp_speed.configure(text=fmt_size(speed) + "/s")
        self._sp_dled.configure(text=fmt_size(dled))
        self._sp_total.configure(text=fmt_size(total) if total else "—")
        self._sp_eta.configure(text=fmt_time(eta))
        self._sp_frags.configure(text=str(frags))
        self.stage_label.configure(
            text="⬇ DOWNLOADING…",
            text_color=NEON_CYAN
        )

    def _download_complete(self, title: str, ext: str, path: str):
        self._neon_bar.set(1.0)
        self._neon_bar.set_color(NEON_GREEN)
        self.pct_label.configure(text="100%", text_color=NEON_GREEN)
        self.stage_label.configure(text="✅ DOWNLOAD COMPLETE",
                                    text_color=NEON_GREEN)
        self.status_label.configure(
            text=f"Saved → {path}", text_color=NEON_GREEN
        )
        self.dl_btn.configure(state="normal")
        self.fetch_btn.configure(state="normal")
        self._top_status.configure(text="● READY", text_color=NEON_GREEN)
        self._refresh_stats()
        # Flash notification
        self._flash_topbar(NEON_GREEN, "✅ COMPLETE")

    def _download_cancelled(self):
        self._neon_bar.set_color(WARNING)
        self.stage_label.configure(text="⚠ CANCELLED", text_color=WARNING)
        self.status_label.configure(text="Download was cancelled.", text_color=WARNING)
        self.dl_btn.configure(state="normal")
        self.fetch_btn.configure(state="normal")
        self._top_status.configure(text="● READY", text_color=NEON_GREEN)

    def _download_error(self, msg: str):
        self._neon_bar.set_color(DANGER)
        self.stage_label.configure(text="✗ DOWNLOAD FAILED", text_color=DANGER)
        self.status_label.configure(text=f"Error: {msg[:300]}", text_color=DANGER)
        self.dl_btn.configure(state="normal")
        self.fetch_btn.configure(state="normal")
        self._top_status.configure(text="● ERROR", text_color=DANGER)

    def _cancel_download(self):
        self.cancel_flag.set()
        self.pause_flag.clear()

    def _toggle_pause(self):
        if self.pause_flag.is_set():
            self.pause_flag.clear()
            self.pause_btn.configure(text="⏸ PAUSE")
            self.stage_label.configure(text="⬇ RESUMING…")
        else:
            self.pause_flag.set()
            self.pause_btn.configure(text="▶ RESUME")
            self.stage_label.configure(text="⏸ PAUSED", text_color=WARNING)

    def _flash_topbar(self, color: str, msg: str):
        self._top_status.configure(text=f"● {msg}", text_color=color)
        self.after(3000, lambda: self._top_status.configure(
            text="● READY", text_color=NEON_GREEN
        ))

    def _download_thumbnail_only(self):
        if not self.video_info:
            return
        url = self.video_info.get("thumbnail", "")
        if not url:
            messagebox.showwarning("No Thumbnail", "No thumbnail URL found.")
            return
        title = sanitize_filename(self.video_info.get("title", "thumb"))
        path  = os.path.join(self.download_dir, f"{title}_thumb.jpg")
        try:
            r = requests.get(url, timeout=10)
            with open(path, "wb") as f:
                f.write(r.content)
            messagebox.showinfo("Saved", f"Thumbnail saved:\n{path}")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _add_to_queue(self):
        if not self.video_info and not self._playlist_info:
            return
        url   = self.url_var.get().strip()
        title = ""
        if self.video_info:
            title = self.video_info.get("title", "")
        self.db.add_to_queue(
            url, title=title,
            resolution=self.res_var.get(),
            fmt=self.fmt_var.get(),
            priority=5
        )
        self._flash_topbar(NEON_PURPLE, "+ QUEUED")
        self._refresh_queue_view()

    # ── Export ────────────────────────────────────────────────

    def _export_csv(self):
        rows = self.db.fetchall("SELECT * FROM downloads ORDER BY id DESC")
        fp   = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            initialfile="UltraTube_Report.csv"
        )
        if not fp:
            return
        with open(fp, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "id","title","channel","url","resolution",
                "file_size","format","status","started_at","finished_at","mode"
            ])
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k,"") for k in writer.fieldnames})
        messagebox.showinfo("Exported", f"CSV saved:\n{fp}")

    def _export_xlsx(self):
        if not HAS_OPENPYXL:
            messagebox.showerror("Missing", "Install openpyxl:  pip install openpyxl")
            return
        rows = self.db.fetchall("SELECT * FROM downloads ORDER BY id DESC")
        fp   = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
            initialfile="UltraTube_Report.xlsx"
        )
        if not fp:
            return
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Downloads"
        headers = ["ID","Title","Channel","URL","Resolution",
                   "Size (bytes)","Format","Status",
                   "Started","Finished","Mode"]
        ws.append(headers)
        keys    = ["id","title","channel","url","resolution",
                   "file_size","format","status",
                   "started_at","finished_at","mode"]
        for r in rows:
            ws.append([r.get(k,"") for k in keys])
        wb.save(fp)
        messagebox.showinfo("Exported", f"Excel saved:\n{fp}")

    def _export_pdf(self):
        if not HAS_REPORTLAB:
            messagebox.showerror("Missing",
                                 "Install reportlab:  pip install reportlab")
            return
        rows = self.db.fetchall(
            "SELECT * FROM downloads ORDER BY id DESC LIMIT 500"
        )
        fp   = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            initialfile="UltraTube_Report.pdf"
        )
        if not fp:
            return
        c  = rlcanvas.Canvas(fp, pagesize=A4)
        w, h = A4
        c.setFont("Courier-Bold", 14)
        c.setFillColorRGB(0, 0.94, 1)
        c.drawString(40, h - 40, "ULTRATUBE STUDIO PRO — Download Report")
        c.setFont("Courier", 8)
        c.setFillColorRGB(0.6, 0.6, 0.8)
        c.drawString(40, h - 56, f"Generated: {now_str()}  |  Total records: {len(rows)}")
        y = h - 80
        for r in rows:
            if y < 60:
                c.showPage()
                y = h - 40
            line = (f"[{r.get('status','?').upper()[:4]}] "
                    f"{(r.get('title') or '?')[:50]}  "
                    f"{r.get('resolution','—')}  "
                    f"{fmt_size(r.get('file_size') or 0)}  "
                    f"{(r.get('finished_at') or r.get('started_at') or '')[:16]}")
            st = r.get("status", "")
            if st == "completed":
                c.setFillColorRGB(0, 1, 0.53)
            elif st == "failed":
                c.setFillColorRGB(1, 0.17, 0.47)
            else:
                c.setFillColorRGB(0.6, 0.6, 0.8)
            c.setFont("Courier", 7)
            c.drawString(40, y, line)
            y -= 14
        c.save()
        messagebox.showinfo("Exported", f"PDF saved:\n{fp}")


# ──────────────────────────────────────────────────────────────
#  SPLASH SCREEN
# ──────────────────────────────────────────────────────────────

class SplashScreen(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.overrideredirect(True)
        w, h = 500, 300
        sw   = self.winfo_screenwidth()
        sh   = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.configure(bg=BG)
        self.lift()
        self.focus_force()

        # Matrix background
        self._matrix = MatrixRain(self, width=w, height=h)
        self._matrix.place(x=0, y=0, width=w, height=h)
        self._matrix.after(100, self._matrix._reset)

        # Overlay
        overlay = tk.Frame(self, bg=BG, bd=0)
        overlay.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(overlay, text="ULTRA", font=(FONT_MONO, 36, "bold"),
                 fg=NEON_GREEN, bg=BG).pack()
        tk.Label(overlay, text="TUBE STUDIO PRO",
                 font=(FONT_MONO, 18, "bold"),
                 fg=NEON_CYAN, bg=BG).pack()
        tk.Label(overlay, text="v2.0.0",
                 font=(FONT_MONO, 11), fg=MUTED, bg=BG).pack(pady=(4, 16))

        self._prog_var = tk.DoubleVar(value=0)
        self._bar = ttk.Progressbar(
            overlay, variable=self._prog_var, length=300,
            mode="determinate"
        )
        self._bar.pack()

        self._status = tk.Label(overlay, text="Initializing…",
                                 font=(FONT_MONO, 9), fg=MUTED, bg=BG)
        self._status.pack(pady=(8, 0))

        self._steps = [
            (20,  "Loading database…"),
            (45,  "Checking dependencies…"),
            (65,  "Preparing UI…"),
            (85,  "Starting matrix…"),
            (100, "Ready."),
        ]
        self._step_i = 0
        self._animate()

    def _animate(self):
        if self._step_i < len(self._steps):
            val, msg = self._steps[self._step_i]
            self._prog_var.set(val)
            self._status.configure(text=msg)
            self._step_i += 1
            self.after(320, self._animate)
        else:
            self.after(400, self.destroy)


# ──────────────────────────────────────────────────────────────
#  ENTRY POINT
# ──────────────────────────────────────────────────────────────

def check_deps():
    missing = []
    try:
        import customtkinter
    except ImportError:
        missing.append("customtkinter")
    try:
        import PIL
    except ImportError:
        missing.append("Pillow")
    try:
        import requests
    except ImportError:
        missing.append("requests")
    try:
        import yt_dlp
    except ImportError:
        missing.append("yt-dlp")
    return missing

if __name__ == "__main__":
    missing = check_deps()
    if missing:
        print("Missing required packages:")
        for m in missing:
            print(f"  pip install {m}")
        sys.exit(1)

    if not ffmpeg_available():
        print("⚠  ffmpeg not found in PATH.")
        print("   Video+audio merging and conversion will not work.")
        print("   Install from: https://ffmpeg.org/download.html")

    # Hidden root for splash
    root = tk.Tk()
    root.withdraw()

    splash = SplashScreen(root)

    def launch():
        root.destroy()
        app = UltraTubeStudioPro()
        app.mainloop()

    splash.after(2000, launch)
    root.mainloop()

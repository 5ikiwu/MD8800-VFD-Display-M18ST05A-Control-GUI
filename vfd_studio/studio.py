"""Studio shell, live display rendering, and device settings."""

import json
import logging
import os
import tkinter as tk
from collections import deque
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from queue import Empty
from tkinter import messagebox, ttk

from .panels import Panels

LOGGER = logging.getLogger("vfd_studio")
APP_DIR = (
    Path(
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
    )
    / "MD8800 VFD Studio"
)

MODE_GROUPS = {
    "matrix": "spin twinkle rain snake ball stickman gol clock_bars snake_game arcade timeline audio game_plugin",
    "text": "clock_text marquee text_bounce snake_game arcade sources",
    "volume": "vol_sweep cylon audio",
    "waves": "wifi_scan net_meter",
    "icons": "icon_wave icon_pulse icon_carousel disk_meter mem_meter",
    "record": "record_blink",
}


class StudioTools(Panels):
    def init_studio(self):
        self.settings = {}
        self.page_canvases = []
        self.profiles = {}
        self.trace = deque(maxlen=1500)
        self.trace_packets = []
        self.recording = False
        self.frames = []
        self.layer = (0,) * 9
        self.results = []
        self.daily_scenes = []
        self.last_daily_scene = None
        self.capture = None
        self.plugin = None
        self.source_job = None
        self.tray = None
        self.rules = []
        self.connection_status = tk.StringVar(value="Simulation")
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            if not any(
                isinstance(handler, RotatingFileHandler) for handler in LOGGER.handlers
            ):
                handler = RotatingFileHandler(
                    APP_DIR / "studio.log",
                    maxBytes=1_000_000,
                    backupCount=2,
                    encoding="utf-8",
                )
                LOGGER.addHandler(handler)
                LOGGER.setLevel(logging.INFO)
            path = APP_DIR / "settings.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.settings = data
            if isinstance(self.settings.get("profiles"), dict):
                self.profiles = self.settings["profiles"]
            self.results = [
                item
                for item in self.settings.get("results", [])
                if isinstance(item, dict)
                and {"timestamp", "evidence", "note"} <= item.keys()
            ]
            self.daily_scenes = [
                item
                for item in self.settings.get("daily_scenes", [])
                if isinstance(item, dict) and {"time", "path"} <= item.keys()
            ]
        except (OSError, ValueError, TypeError):
            LOGGER.exception("Loading preferences")

        self.dark_mode = bool(self.settings.get("dark", True))
        try:
            self.geometry(self.settings.get("geometry", "1040x820"))
        except (tk.TclError, TypeError):
            self.geometry("1040x820")
        self.minsize(830, 620)

        header = ttk.Frame(self, padding=(20, 12))
        header.pack(fill="x")
        ttk.Label(header, text="MD8800 VFD Studio", font=("Segoe UI", 19, "bold")).pack(
            side="left"
        )
        ttk.Label(header, textvariable=self.connection_status).pack(side="right")
        self.monitor = tk.Canvas(self, height=177, highlightthickness=0, bg="#10171b")
        self.show_monitor = tk.BooleanVar(
            value=bool(self.settings.get("preview", True))
        )
        if self.show_monitor.get():
            self.monitor.pack(fill="x", padx=20)
        self.monitor.bind("<Configure>", lambda _: self.schedule_preview())
        self.monitor.bind("<Button-1>", self.monitor_click)
        self.framing = tk.StringVar(value=self.settings.get("framing", "8N2"))
        self.reconnect = tk.BooleanVar(value=bool(self.settings.get("reconnect", True)))
        self.connection_bar = ttk.Frame(self, padding=(12, 0))
        self.connection_bar.pack(fill="x", padx=8)
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=14, pady=10)
        self.bind_all("<MouseWheel>", self.scroll_page, add="+")
        self.bind_all("<Button-4>", self.scroll_page, add="+")
        self.bind_all("<Button-5>", self.scroll_page, add="+")

    def toggle_monitor(self):
        if self.show_monitor.get():
            self.monitor.pack(fill="x", padx=20, before=self.connection_bar)
            self.schedule_preview()
        else:
            self.monitor.pack_forget()
        self.save_settings()

    def page(self, name):
        outer = ttk.Frame(self.notebook)
        self.notebook.add(outer, text=name)
        canvas = tk.Canvas(outer, highlightthickness=0)
        self.page_canvases.append(canvas)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(fill="both", expand=True)
        canvas.configure(yscrollcommand=scrollbar.set)
        content = ttk.Frame(canvas, padding=(4, 8))
        window = canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind(
            "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.bind(
            "<Configure>", lambda e: canvas.itemconfigure(window, width=e.width)
        )
        return content

    def scroll_page(self, event):
        if isinstance(event.widget, (tk.Text, tk.Listbox)):
            return
        tab = self.notebook.select()
        if tab:
            canvas = self.page_canvases[self.notebook.index(tab)]
            direction = {-1: -1, 4: -1, 5: 1}.get(
                event.num, -1 if event.delta > 0 else 1
            )
            canvas.yview_scroll(direction * 2, "units")

    def schedule_preview(self):
        if "preview" not in self.scheduler.jobs:
            self.scheduler.schedule("preview", 8, self.draw_preview)

    def draw_preview(self):
        canvas = self.monitor
        canvas.delete("all")
        state = self.vfd.preview_override or self.vfd.state
        width = canvas.winfo_width()
        if width < 100:
            return
        canvas.create_rectangle(
            12, 12, width - 12, 165, fill="#071013", outline="#385057", width=2
        )
        canvas.create_text(
            31,
            28,
            text="M18ST05A",
            anchor="w",
            fill="#6c8186",
            font=("Consolas", 10, "bold"),
        )
        level = state.brightness / 5 if state.visible else 0
        glow = f"#{int(25 + 115 * level):02x}{int(45 + 209 * level):02x}{int(42 + 165 * level):02x}"
        encoding = "ascii" if self.vfd.encoding == "romanian" else self.vfd.encoding
        lines = [text.decode(encoding, "replace") for text in state.lines]
        if state.clock_visible:
            clock = state.current_clock() or datetime.now()
            lines = [
                clock.strftime("%H:%M" if state.clock_format == 1 else "%I:%M %p"),
                clock.strftime("%d.%m.%Y"),
            ]
        for row, line in enumerate(lines):
            y = 55 + row * 37
            for col in range(16):
                x = 33 + col * 26
                canvas.create_rectangle(
                    x, y - 15, x + 23, y + 15, fill="#0b181a", outline=""
                )
                ch = line[col] if col < len(line) and level else " "
                canvas.create_text(
                    x + 11, y, text=ch, fill=glow, font=("Consolas", 21, "bold")
                )
        start = width - 203
        self.matrix_origin = (start, 33)
        for c, column in enumerate(state.columns):
            for r in range(7):
                active = level and column & (1 << r)
                x, y = start + c * 16, 33 + r * 16
                canvas.create_rectangle(
                    x, y, x + 12, y + 12, width=0, fill=glow if active else "#142629"
                )
        labels = (
            "HDD",
            "1394",
            "CD",
            "USB",
            "MOVIE",
            "TV",
            "MUSIC",
            "PHOTO",
            "REC",
            "MAIL",
            "MAIL+",
            "▂",
            "▃",
            "▄",
            "▅",
            "▆",
            "▇",
            "█",
            "MAX",
            "SPK",
            "MUTE",
            "Ⅰ",
            "Ⅱ",
            "Ⅲ",
        )
        gap = min(40, (width - 72) / len(labels))
        now = datetime.now().timestamp()
        for sub, label in enumerate(labels):
            x = 31 + sub * gap
            enabled = level and state.icons.get(sub, 0)
            code = (
                0x32
                if sub == 2
                else 0x33
                if sub == 8
                else 0x34
                if 21 <= sub <= 23
                else None
            )
            if enabled and code in state.animations:
                tick = int(now / (0.14 * (1 + state.animations[code])))
                if sub == 8:
                    enabled = tick % 2
                elif sub == 2:
                    label += ("◐", "◓", "◑", "◒")[tick % 4]
                else:
                    enabled = sub - 21 == tick % 3
            color = "#ef786e" if sub in (8, 10, 18, 21, 22, 23) else glow
            canvas.create_text(
                x,
                146,
                text=label,
                anchor="w",
                fill=color if enabled else "#4b6469",
                font=("Consolas", 9, "bold"),
            )
        groups = ((0, 4), (4, 8), (8, 9), (9, 11), (11, 24))
        for index, (first, last) in enumerate(groups):
            if level and state.icons.get(24 + index):
                canvas.create_rectangle(
                    27 + first * gap, 135, 27 + last * gap, 157, outline=glow
                )
        if state.clock_visible or state.animations:
            self.scheduler.schedule("preview-animation", 100, self.schedule_preview)

    def monitor_click(self, event):
        if not hasattr(self, "matrix_origin"):
            return
        x, y = self.matrix_origin
        col, row = (event.x - x) // 16, (event.y - y) // 16
        if 0 <= col < 9 and 0 <= row < 7:
            columns = list(self.vfd.state.columns)
            columns[col] ^= 1 << row
            self.set_editor_frame(columns)

    def send_typed_text(self):
        try:
            self.stop_modes("text")
            self.vfd.write_text(self.txt.get())
        except ValueError as exc:
            messagebox.showerror("Text", str(exc))

    def stop_modes(self, group, keep=None):
        for name in MODE_GROUPS[group].split():
            if name == keep:
                continue
            self.scheduler.cancel(name)
            variable = {"rain": "mini_rain", "snake": "mini_snake"}.get(name, name)
            if hasattr(self, "loop_" + variable):
                setattr(self, "loop_" + variable, False)
            if name == "audio" and self.capture is not None:
                self.stop_audio()

    def poll_serial(self):
        if self.tray is not None:
            action = self.tray.next_action()
            if action == "show":
                self.deiconify()
                self.lift()
            elif action == "exit":
                self.close_studio()
                return
        for _ in range(150):
            try:
                trace = self.vfd.worker.events.get_nowait()
            except Empty:
                break
            self.trace.append(trace)
            self.log(str(trace))
            if (
                trace.direction == "TX"
                and self.recording
                and len(self.trace_packets) < 32
                and len(trace.data) <= 64
            ):
                self.trace_packets.append(trace.data)
            if trace.note.startswith("[connected]"):
                self.connection_status.set(trace.note.removeprefix("[connected] "))
            elif trace.note.startswith("[disconnected]"):
                self.connection_status.set("Simulation")
            elif trace.note.startswith("[error]"):
                self.connection_status.set(trace.note.removeprefix("[error] "))
        self.scheduler.schedule("serial-events", 40, self.poll_serial)

    def save_settings(self):
        values = {
            "port": self.cmb.get(),
            "framing": self.framing.get(),
            "reconnect": self.reconnect.get(),
            "dark": self.dark_mode,
            "geometry": self.geometry(),
            "profiles": self.profiles,
            "encoding": self.vfd.encoding,
            "preview": self.show_monitor.get(),
            "results": self.results[-1000:],
            "daily_scenes": self.daily_scenes,
            "accent": self.palette_dark["accent"],
            "flip_x": self.flip_x.get(),
            "flip_y": self.flip_y.get(),
        }
        try:
            path = APP_DIR / "settings.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(values, indent=2), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            LOGGER.exception("Saving preferences")

    def close_studio(self):
        self.save_settings()
        self.scheduler.close()
        if self.tray is not None:
            self.tray.close()
        if self.capture:
            self.capture.stop.set()
        self.vfd.worker.shutdown()
        self.destroy()

"""Tk controls for scenes, games, device research, audio, and data sources."""

import json
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from queue import Empty
from time import monotonic
from tkinter import colorchooser, filedialog, messagebox, ttk

from . import lab, scenes, sources
from .audio import FRAME_RATES, MODES, Capture
from .games import Arcade
from .media import windows_media
from .protocol import hexstr, points_frame


def section(parent, title):
    box = ttk.LabelFrame(parent, text=title, padding=8)
    box.pack(fill="x", padx=8, pady=6)
    return box


def buttons(parent, items):
    row = ttk.Frame(parent)
    row.pack(fill="x", pady=4)
    for title, action in items:
        ttk.Button(row, text=title, command=action).pack(side="left", padx=(0, 5))
    return row


class Panels:
    def build_settings(self, parent):
        box = section(parent, "Serial profile")
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Label(row, text="9600 baud").pack(side="left", padx=6)
        ttk.Combobox(
            row,
            textvariable=self.framing,
            values=("8N1", "8N2"),
            width=7,
            state="readonly",
        ).pack(side="left", padx=6)
        ttk.Checkbutton(
            row, text="Reconnect automatically", variable=self.reconnect
        ).pack(side="left")
        self.flip_x = tk.BooleanVar(value=bool(self.settings.get("flip_x", False)))
        self.flip_y = tk.BooleanVar(value=bool(self.settings.get("flip_y", False)))
        self.update_orientation(save=False)
        ttk.Checkbutton(
            row,
            text="Flip matrix horizontally",
            variable=self.flip_x,
            command=self.update_orientation,
        ).pack(side="left", padx=8)
        ttk.Checkbutton(
            row,
            text="Flip matrix vertically",
            variable=self.flip_y,
            command=self.update_orientation,
        ).pack(side="left")
        self.profile_name = tk.StringVar()
        self.profile_menu = ttk.Combobox(
            box, textvariable=self.profile_name, values=tuple(self.profiles)
        )
        self.profile_menu.pack(anchor="w", pady=4)
        buttons(
            box,
            (("Save profile", self.save_profile), ("Load profile", self.load_profile)),
        )
        box = section(parent, "Appearance and text")
        encodings = ("romanian", "ascii", "cp437", "cp850", "latin-1")
        saved = self.settings.get("encoding", "romanian")
        self.vfd.encoding = saved if saved in encodings else "romanian"
        self.encoding = tk.StringVar(value=self.vfd.encoding)
        chooser = ttk.Combobox(
            box, values=encodings, textvariable=self.encoding, state="readonly"
        )
        chooser.pack(anchor="w")
        chooser.bind("<<ComboboxSelected>>", self.set_encoding)
        ttk.Label(
            box,
            text="ROM layout is firmware-dependent. Romanian mode transliterates diacritics.",
        ).pack(anchor="w")
        buttons(box, (("Switch dark/light theme", self._toggle_theme),))

        ttk.Checkbutton(
            box,
            text="Show live preview",
            variable=self.show_monitor,
            command=self.toggle_monitor,
        ).pack(anchor="w")
        ttk.Button(box, text="Choose accent color", command=self.choose_accent).pack(
            anchor="w", pady=6
        )
        if sys.platform == "win32":
            self._build_shell_settings(parent)

    def update_orientation(self, save=True):
        self.vfd.set_orientation(self.flip_x.get(), self.flip_y.get())
        if save:
            self.save_settings()

    def choose_accent(self):
        _, color = colorchooser.askcolor(color=self.palette_dark["accent"], parent=self)
        if color:
            self.palette_dark["accent"] = self.palette_light["accent"] = color
            self._apply_palette(
                self.palette_dark if self.dark_mode else self.palette_light
            )
            self.save_settings()

    def _build_shell_settings(self, parent):
        shell = section(parent, "Windows desktop")
        from .windows_shell import startup_enabled

        try:
            initial = startup_enabled()
        except OSError:
            initial = False
        self.auto_start = tk.BooleanVar(value=initial)
        ttk.Checkbutton(
            shell,
            text="Launch Studio at sign-in",
            variable=self.auto_start,
            command=self.toggle_startup,
        ).pack(anchor="w")
        ttk.Button(shell, text="Hide to system tray", command=self.hide_to_tray).pack(
            anchor="w", pady=6
        )

    def toggle_startup(self):
        from .windows_shell import set_startup

        try:
            set_startup(
                self.auto_start.get(),
                Path(__file__).resolve().parents[1] / "md8800_gui.py",
            )
        except OSError as exc:
            self.auto_start.set(not self.auto_start.get())
            messagebox.showerror("Startup", str(exc))

    def hide_to_tray(self):
        from .windows_shell import Tray

        try:
            if self.tray is None:
                self.tray = Tray()
            self.withdraw()
        except (ImportError, OSError, RuntimeError) as exc:
            messagebox.showerror("System tray", str(exc))

    def set_encoding(self, _):
        self.vfd.encoding = self.encoding.get()
        self.schedule_preview()
        self.save_settings()

    def save_profile(self):
        name = self.profile_name.get().strip()
        if not name:
            messagebox.showwarning("Profiles", "Enter a name for this profile.")
            return
        self.profiles[name] = {
            "port": self.cmb.get(),
            "framing": self.framing.get(),
            "reconnect": self.reconnect.get(),
            "flip_x": self.flip_x.get(),
            "flip_y": self.flip_y.get(),
        }
        self.profile_menu.configure(values=tuple(self.profiles))
        self.save_settings()

    def load_profile(self):
        profile = self.profiles.get(self.profile_name.get())
        if not isinstance(profile, dict) or profile.get("framing") not in (
            "8N1",
            "8N2",
        ):
            messagebox.showwarning("Profiles", "Choose a saved profile.")
            return
        self.cmb.set(profile["port"])
        self.framing.set(profile["framing"])
        self.reconnect.set(profile["reconnect"])
        self.flip_x.set(bool(profile.get("flip_x", False)))
        self.flip_y.set(bool(profile.get("flip_y", False)))
        self.update_orientation()

    def character_picker(self):
        window = tk.Toplevel(self)
        window.title("Character ROM picker")
        ttk.Label(
            window,
            text="Select a glyph to insert. High bytes depend on the selected encoding.",
        ).pack(padx=10, pady=8)
        grid = ttk.Frame(window)
        grid.pack(padx=10, pady=6)
        charset = self.vfd.encoding if self.vfd.encoding != "romanian" else "ascii"
        for index, value in enumerate(v for v in range(32, 256) if v != 127):
            char = bytes((value,)).decode(charset, errors="replace")
            label = f"{value:02X} {char}" if char.isprintable() else f"{value:02X}"
            action = lambda ch=char: self.txt.insert("insert", ch)
            ttk.Button(
                grid,
                width=5,
                text=label,
                command=action,
                state="normal" if char != "�" and char.isprintable() else "disabled",
            ).grid(row=index // 16, column=index % 16)
        raw = ttk.Frame(window)
        raw.pack(fill="x", padx=10, pady=5)
        ttk.Label(raw, text="ROM page").pack(side="left")
        selected = tk.StringVar(value="80")
        ttk.Combobox(
            raw,
            textvariable=selected,
            width=5,
            state="readonly",
            values=tuple(f"{n:02X}" for n in range(0x20, 0x100, 16)),
        ).pack(side="left", padx=8)
        ttk.Button(
            raw,
            text="Show ROM page (line 2)",
            command=lambda: self.show_rom_page(int(selected.get(), 16)),
        ).pack(side="left")

    def show_rom_page(self, start):
        self.stop_modes("text")
        data = bytes(
            value if value != 127 else 32 for value in range(start, start + 16)
        )
        self.vfd.write_line_bytes(1, data)

    def editor_frame(self):
        return tuple(
            sum(self.mm_cells[r][c].get() << r for r in range(7)) for c in range(9)
        )

    def set_editor_frame(self, columns):
        self._stop_all_mm(clear=False)
        for c, value in enumerate(columns):
            for r in range(7):
                self.mm_cells[r][c].set(int(bool(value & (1 << r))))
        self.send_editor_layers()

    def send_editor_layers(self):
        mixed = tuple(a | b for a, b in zip(self.editor_frame(), self.layer))
        self.vfd.mm_send_cols(mixed)
        self.draw_sprite_grid()

    def build_timeline(self, parent):
        box = section(parent, "Frame timeline")
        self.timeline = tk.Listbox(box, height=5, exportselection=False)
        self.timeline.pack(fill="x")
        self.timeline.bind("<<ListboxSelect>>", lambda _: self.select_frame())
        row = ttk.Frame(box)
        row.pack(fill="x")
        self.frame_duration = tk.StringVar(value="120")
        ttk.Label(row, text="Duration (ms)").pack(side="left")
        ttk.Entry(row, textvariable=self.frame_duration, width=7).pack(
            side="left", padx=5
        )
        buttons(
            box,
            (
                ("Add frame", self.add_frame),
                ("Replace", lambda: self.add_frame(True)),
                ("Delete", self.delete_frame),
                ("Move up", lambda: self.move_frame(-1)),
                ("Move down", lambda: self.move_frame(1)),
            ),
        )
        buttons(
            box,
            (
                ("Import image / GIF", self.import_image),
                ("Open scene", self.open_scene),
                ("Append scene", lambda: self.open_scene(append=True)),
                ("Save scene", self.save_timeline),
            ),
        )
        buttons(
            box,
            (
                ("Play", self.play_timeline),
                ("Stop", lambda: self.scheduler.cancel("timeline")),
                ("Mirror", lambda: self.transform_sprite("Mirror")),
                ("Rotate 90°", lambda: self.transform_sprite("Rotate")),
                ("Scale 2×", lambda: self.transform_sprite("Scale 2×")),
            ),
        )
        buttons(
            box,
            (
                ("Store grid as overlay", self.store_overlay),
                ("Clear overlay", self.clear_overlay),
            ),
        )
        native = section(parent, "Native indicator effects")
        native_rate = tk.StringVar(value="3")
        row = buttons(
            native,
            (
                ("Rotate CD", lambda: self.start_native(0x32, int(native_rate.get()))),
                (
                    "Blink recording",
                    lambda: self.start_native(0x33, int(native_rate.get())),
                ),
                ("Animate red waves", lambda: self.start_native(0x34, 3)),
                ("Stop native effects", self.stop_native),
            ),
        )
        ttk.Combobox(
            row,
            textvariable=native_rate,
            width=4,
            values=(1, 2, 3, 4),
            state="readonly",
        ).pack(side="left")
        ttk.Label(
            native,
            text="Rate 1–4 for CD/REC. Waves use 3. Stop sends rate 0 as reported for M18ST05B.",
        ).pack(anchor="w")

    def daily_scene_controls(self, parent):
        box = section(parent, "Daily scenes")
        self.daily_time = tk.StringVar(value="09:00")
        self.daily_list = tk.Listbox(box, height=3, exportselection=False)
        self.daily_list.pack(fill="x")
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Label(row, text="Local time (HH:MM)").pack(side="left")
        ttk.Entry(row, textvariable=self.daily_time, width=8).pack(side="left", padx=6)
        buttons(
            box,
            (
                ("Schedule scene file", self.add_daily_scene),
                ("Remove selected", self.remove_daily_scene),
            ),
        )
        self.show_daily_scenes()
        self.scheduler.schedule("daily-scenes", 1000, self.daily_scene_tick)

    def show_daily_scenes(self):
        self.daily_list.delete(0, "end")
        for entry in self.daily_scenes:
            self.daily_list.insert("end", f"{entry['time']}  {entry['path']}")

    def add_daily_scene(self):
        try:
            when = datetime.strptime(self.daily_time.get(), "%H:%M").strftime("%H:%M")
        except ValueError:
            messagebox.showwarning("Daily scene", "Enter a local time such as 09:00.")
            return
        path = filedialog.askopenfilename(filetypes=[("Studio scene", "*.json")])
        if path:
            try:
                scenes.load_scene(path)
            except (OSError, ValueError, TypeError) as exc:
                messagebox.showerror("Daily scene", str(exc))
                return
            self.daily_scenes.append({"time": when, "path": path})
            self.show_daily_scenes()
            self.save_settings()

    def remove_daily_scene(self):
        selected = self.daily_list.curselection()
        if selected:
            del self.daily_scenes[selected[0]]
            self.show_daily_scenes()
            self.save_settings()

    def play_scene_file(self, path):
        self.frames = scenes.load_scene(path)
        self.refresh_timeline()
        self.play_timeline()

    def daily_scene_tick(self):
        now = datetime.now()
        stamp = now.strftime("%Y-%m-%d %H:%M")
        if stamp != self.last_daily_scene and "lab" not in self.scheduler.jobs:
            self.last_daily_scene = stamp
            for entry in self.daily_scenes:
                if entry["time"] == stamp[-5:]:
                    try:
                        self.play_scene_file(entry["path"])
                    except (OSError, ValueError, TypeError) as exc:
                        self.log(f"Daily scene: {exc}")
                    break
        self.scheduler.schedule("daily-scenes", 1000, self.daily_scene_tick)

    def start_native(self, code, rate):
        resource = {0x32: "icons", 0x33: "record", 0x34: "waves"}[code]
        self.stop_modes(resource)
        self.vfd.native_animation(code, rate)

    def stop_native(self):
        for code in (0x32, 0x33, 0x34):
            self.vfd.native_animation(code, 0)

    def build_sprite_tools(self, parent):
        editor = section(parent, "Sprite tools")
        self.brush = tk.StringVar(value="Draw")
        self.brush_start = None
        ttk.Combobox(
            editor,
            textvariable=self.brush,
            state="readonly",
            values=("Draw", "Erase", "Line", "Rectangle"),
        ).pack(anchor="w")
        self.brush.trace_add("write", lambda *_: setattr(self, "brush_start", None))
        self.sprite_grid = tk.Canvas(
            editor,
            width=9 * 22,
            height=7 * 22,
            background="#101d22",
            highlightthickness=0,
        )
        self.sprite_grid.pack(anchor="w", pady=6)
        self.sprite_grid.bind("<Button-1>", self.sprite_click)
        self.sprite_grid.bind(
            "<B1-Motion>", lambda event: self.sprite_click(event, drag=True)
        )
        self.draw_sprite_grid()

    def draw_sprite_grid(self):
        if not hasattr(self, "sprite_grid"):
            return
        self.sprite_grid.delete("all")
        for c, column in enumerate(self.editor_frame()):
            for r in range(7):
                x, y = c * 22, r * 22
                color = "#7ff0c6" if column & (1 << r) else "#20353d"
                if not column & (1 << r) and self.layer[c] & (1 << r):
                    color = "#4d8293"
                if self.brush_start == (r, c):
                    color = "#ffc17a"
                self.sprite_grid.create_rectangle(
                    x + 2, y + 2, x + 20, y + 20, fill=color, width=0
                )

    def sprite_click(self, event, drag=False):
        col, row = event.x // 22, event.y // 22
        if not (0 <= col < 9 and 0 <= row < 7):
            return
        tool = self.brush.get()
        if tool in ("Draw", "Erase"):
            if self.mm_cells[row][col].get() != (tool == "Draw"):
                self.mm_cells[row][col].set(int(tool == "Draw"))
                self._send_mm_from_grid()
            return
        if drag:
            return
        if self.brush_start is None:
            self.brush_start = (row, col)
            self.draw_sprite_grid()
            return
        sr, sc = self.brush_start
        self.brush_start = None
        if tool == "Line":
            count = max(abs(row - sr), abs(col - sc), 1)
            points = {
                (round(sr + (row - sr) * i / count), round(sc + (col - sc) * i / count))
                for i in range(count + 1)
            }
        else:
            points = {
                (r, c)
                for r in range(min(row, sr), max(row, sr) + 1)
                for c in range(min(col, sc), max(col, sc) + 1)
                if r in (sr, row) or c in (sc, col)
            }
        self.set_editor_frame(
            tuple(a | b for a, b in zip(self.editor_frame(), points_frame(points)))
        )

    def transform_sprite(self, action):
        self.set_editor_frame(scenes.transform(self.editor_frame(), action))

    def store_overlay(self):
        self.layer = self.editor_frame()
        self.set_editor_frame((0,) * 9)

    def clear_overlay(self):
        self.layer = (0,) * 9
        self.send_editor_layers()

    def selected_frame(self):
        selected = self.timeline.curselection()
        return selected[0] if selected else None

    def refresh_timeline(self, index=None):
        self.scheduler.cancel("timeline")
        self.timeline.delete(0, "end")
        for number, frame in enumerate(self.frames, 1):
            self.timeline.insert(
                "end",
                f"{number:03d}    {frame.duration_ms:5d} ms    {bytes(frame.columns).hex(' ').upper()}",
            )
        if index is not None and 0 <= index < len(self.frames):
            self.timeline.selection_set(index)
            self.timeline.see(index)
            self.select_frame()

    def select_frame(self):
        index = self.selected_frame()
        if index is not None:
            frame = self.frames[index]
            self.frame_duration.set(str(frame.duration_ms))
            self.set_editor_frame(frame.columns)

    def add_frame(self, replace=False):
        index = self.selected_frame()
        if replace and index is None:
            return
        try:
            frame = scenes.Frame(self.editor_frame(), int(self.frame_duration.get()))
            if replace:
                self.frames[index] = frame
            else:
                if len(self.frames) >= scenes.MAX_FRAMES:
                    raise ValueError("Timeline is limited to 500 frames")
                self.frames.append(frame)
                index = len(self.frames) - 1
            self.refresh_timeline(index)
        except (ValueError, TypeError) as exc:
            messagebox.showerror("Frame", str(exc))

    def delete_frame(self):
        index = self.selected_frame()
        if index is not None:
            del self.frames[index]
            self.refresh_timeline(min(index, len(self.frames) - 1))

    def move_frame(self, offset):
        index = self.selected_frame()
        if index is not None and 0 <= index + offset < len(self.frames):
            other = index + offset
            self.frames[index], self.frames[other] = (
                self.frames[other],
                self.frames[index],
            )
            self.refresh_timeline(other)

    def import_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Artwork", "*.gif *.png *.jpg *.jpeg *.bmp *.webp")]
        )
        if path:
            try:
                self.frames = scenes.image_frames(path)
                self.refresh_timeline(0)
            except (ImportError, OSError, ValueError, RuntimeError) as exc:
                messagebox.showerror("Import artwork", str(exc))

    def open_scene(self, append=False):
        path = filedialog.askopenfilename(filetypes=[("Studio scene", "*.json")])
        if path:
            try:
                frames = scenes.load_scene(path)
                combined = self.frames + frames if append else frames
                if len(combined) > scenes.MAX_FRAMES:
                    raise ValueError("Timeline is limited to 500 frames")
                start = len(self.frames) if append else 0
                self.frames = combined
                self.refresh_timeline(start)
            except (OSError, ValueError, TypeError) as exc:
                messagebox.showerror("Open scene", str(exc))

    def save_timeline(self):
        if not self.frames:
            messagebox.showwarning("Save scene", "Add at least one frame.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".json")
        if path:
            try:
                composed = [
                    scenes.Frame(
                        tuple(a | b for a, b in zip(frame.columns, self.layer)),
                        frame.duration_ms,
                    )
                    for frame in self.frames
                ]
                scenes.save_scene(path, composed)
            except OSError as exc:
                messagebox.showerror("Save scene", str(exc))

    def play_timeline(self):
        if self.frames:
            self.stop_modes("matrix")
            self.timeline_tick(self.selected_frame() or 0)

    def timeline_tick(self, index):
        frame = self.frames[index]
        self.timeline.selection_clear(0, "end")
        self.timeline.selection_set(index)
        self.timeline.see(index)
        self.vfd.mm_send_cols(tuple(a | b for a, b in zip(frame.columns, self.layer)))
        self.scheduler.schedule(
            "timeline",
            frame.duration_ms,
            lambda: self.timeline_tick((index + 1) % len(self.frames)),
        )

    def build_arcade(self, parent):
        box = section(parent, "Matrix arcade")
        self.arcade_mode = tk.StringVar(value=Arcade.MODES[0])
        ttk.Combobox(
            box, textvariable=self.arcade_mode, values=Arcade.MODES, state="readonly"
        ).pack(anchor="w")
        buttons(
            box,
            (
                ("Start", self.start_arcade),
                ("Stop", lambda: self.scheduler.cancel("arcade")),
            ),
        )
        buttons(
            box,
            (
                ("Run Python game / effect", self.start_game_plugin),
                ("Stop script", lambda: self.scheduler.cancel("game_plugin")),
            ),
        )
        if sys.platform == "win32":
            self.controller_enabled = tk.BooleanVar(value=False)
            ttk.Checkbutton(
                box,
                text="Enable XInput controller D-pad",
                variable=self.controller_enabled,
                command=self.toggle_controller,
            ).pack(anchor="w")

        ttk.Label(
            box,
            text="Arrow keys control the paddle or the raycaster. Other modes run automatically.",
        ).pack(anchor="w")

    def start_game_plugin(self):
        path = filedialog.askopenfilename(filetypes=[("Game plugin", "*.py")])
        if not path or not messagebox.askyesno(
            "Run game script", f"Run {path} with Studio permissions?"
        ):
            return
        try:
            self.game_tick_function = sources.read_callable(path, "frame")
        except Exception as exc:  # noqa: BLE001 - optional provider or user code boundary
            messagebox.showerror("Game plugin", str(exc))
            return
        self.stop_modes("matrix")
        self.stop_modes("text")
        self.game_plugin_direction = (0, 0)
        self.game_plugin_index = 0
        self.game_plugin_tick()

    def game_plugin_tick(self):
        try:
            frame = self.game_tick_function(
                self.game_plugin_index, self.game_plugin_direction
            )
            self.vfd.mm_send_cols(frame)
            self.game_plugin_index += 1
        except Exception as exc:  # noqa: BLE001 - optional provider or user code boundary
            messagebox.showerror("Game plugin", str(exc))
            return
        self.scheduler.schedule("game_plugin", 100, self.game_plugin_tick)

    def toggle_controller(self):
        if not self.controller_enabled.get():
            self.scheduler.cancel("controller")
            return
        from .controller import Controller

        try:
            self.controller = Controller()
        except OSError as exc:
            self.controller_enabled.set(False)
            messagebox.showerror("Controller", str(exc))
            return
        self.controller_tick()

    def controller_tick(self):
        direction = self.controller.direction()
        if direction is not None:
            self._snake_key(*direction, external=True)
        self.scheduler.schedule("controller", 60, self.controller_tick)

    def start_arcade(self):
        self.stop_modes("matrix")
        self.stop_modes("text")
        self.arcade = Arcade(self.arcade_mode.get())
        self.vfd.write_line(0, self.arcade.mode.upper())
        self.arcade_tick()

    def arcade_tick(self):
        self.vfd.mm_send_cols(self.arcade.frame())
        self.vfd.write_line(
            1,
            f"Score {self.arcade.score}"
            if self.arcade.mode in ("Pong", "Breakout", "AI Snake")
            else "Matrix arcade",
        )
        self.scheduler.schedule("arcade", 135, self.arcade_tick)

    def build_lab(self, parent):
        browser = section(parent, "Command database")
        self.command_filter = tk.StringVar()
        ttk.Entry(browser, textvariable=self.command_filter).pack(fill="x")
        self.command_list = ttk.Treeview(
            browser,
            columns=("hex", "name", "params", "evidence"),
            show="headings",
            height=7,
        )
        for column, heading, width in (
            ("hex", "ESC", 70),
            ("name", "Command", 235),
            ("params", "Parameters", 175),
            ("evidence", "Evidence", 110),
        ):
            self.command_list.heading(column, text=heading)
            self.command_list.column(column, width=width)
        self.command_list.pack(fill="x", pady=4)
        self.command_filter.trace_add("write", lambda *_: self.filter_commands())
        self.command_list.bind("<<TreeviewSelect>>", self.use_command)
        self.filter_commands()

        box = section(parent, "Sequence editor")
        ttk.Label(
            box,
            text="One hex packet per line. Comments begin with #. Runs at 300 ms per packet.",
        ).pack(anchor="w")
        self.sequence_box = tk.Text(
            box,
            height=5,
            width=60,
            bg="#152127",
            fg="#dcebe8",
            insertbackground="#dcebe8",
            font=("Consolas", 10),
        )
        self.sequence_box.pack(fill="x", pady=5)
        self.sequence_box.insert(
            "1.0", "1B 31 40 00 00 00 08 00 00 00 01 # orientation"
        )
        buttons(
            box,
            (
                ("Run sequence", self.run_sequence),
                ("Open sequence", self.open_sequence),
                ("Save sequence", self.save_sequence),
                ("Cancel", self.cancel_lab),
                ("Recover / reset", self.recover_lab),
                ("Brightness sweep", self.brightness_probe),
                ("ROM explorer", self.character_picker),
            ),
        )
        buttons(
            box,
            (
                ("Record TX", self.record_trace),
                ("Stop recording", self.stop_recording),
                ("Load recording", self.load_recording),
                ("Export trace", self.export_trace),
            ),
        )
        self.lab_status = tk.StringVar(value="Idle")
        ttk.Label(box, textvariable=self.lab_status).pack(anchor="w")
        observations = section(parent, "Observations")
        self.result_evidence = tk.StringVar(value="Unknown")
        ttk.Combobox(
            observations,
            textvariable=self.result_evidence,
            width=24,
            state="readonly",
            values=("Verified on hardware", "Inferred", "Unknown"),
        ).pack(anchor="w")
        self.result_note = ttk.Entry(observations, width=60)
        self.result_note.pack(fill="x", pady=4)
        buttons(
            observations,
            (
                ("Record observation", self.add_result),
                ("Import results", self.import_results),
                ("Export results", self.export_results),
                ("Generate Markdown", self.export_protocol),
                ("Serial statistics", self.serial_statistics),
            ),
        )
        self.result_count = tk.StringVar(value=f"{len(self.results)} observations")
        ttk.Label(observations, textvariable=self.result_count).pack(anchor="w")

    def filter_commands(self):
        term = self.command_filter.get().casefold()
        for item in self.command_list.get_children():
            self.command_list.delete(item)
        for code, params, label, evidence in lab.COMMANDS:
            if term in f"{code} {params} {label} {evidence}".casefold():
                self.command_list.insert(
                    "", "end", values=(code, label, params, evidence)
                )

    def use_command(self, _):
        selection = self.command_list.selection()
        if selection:
            code = self.command_list.item(selection[0], "values")[0]
            if len(code) == 2:
                self.e_code.delete(0, "end")
                self.e_code.insert(0, code)

    def confirm_raw(self, packets):
        if not packets or any(not p or len(p) > lab.MAX_PACKET_BYTES for p in packets):
            messagebox.showwarning("Protocol Lab", "Each packet needs 1–64 bytes.")
            return
        profile = self.vfd.worker.profile
        if profile is None:
            messagebox.showwarning(
                "Protocol Lab", "Connect a serial port or Simulator in Settings."
            )
            return
        detail = f"Send {len(packets)} packet(s) to {profile.port}?\n\n"
        detail += "\n".join(hexstr(p) for p in packets[:5])
        if len(packets) > 5:
            detail += "\n…"
        detail += "\n\nUnknown commands can leave the display in a test mode. Recover / reset is available."
        if messagebox.askyesno("Confirm serial experiment", detail):
            self.cancel_lab()
            for group in ("matrix", "text", "volume", "waves", "icons", "record"):
                self.stop_modes(group)
            for name in ("clock_sync", "email_blink"):
                self.scheduler.cancel(name)
                setattr(self, "loop_" + name, False)
            self.last_experiment = [hexstr(p) for p in packets]
            self.lab_send(packets, 0)

    def lab_send(self, packets, index):
        self.lab_status.set(f"Sent {index} / {len(packets)}")
        if index < len(packets):
            queued = self.vfd.send(packets[index], "protocol lab")
            if not queued:
                self.lab_status.set("Serial unavailable or queue full")
                return
            if self.vfd.preview_notice:
                self.log(f"Simulator: {self.vfd.preview_notice}")
            self.scheduler.schedule(
                "lab", lab.MIN_INTERVAL_MS, lambda: self.lab_send(packets, index + 1)
            )

    def cancel_lab(self):
        self.scheduler.cancel("lab")
        if hasattr(self, "lab_status"):
            self.lab_status.set("Idle")

    def run_sequence(self):
        try:
            packets = lab.sequence(self.sequence_box.get("1.0", "end"))
        except ValueError as exc:
            messagebox.showerror("Sequence", str(exc))
            return
        self.confirm_raw(packets)

    def open_sequence(self):
        path = filedialog.askopenfilename(filetypes=[("Hex sequence", "*.txt")])
        if path:
            try:
                with open(path, encoding="utf-8-sig") as file:
                    content = file.read(16001)
                if len(content) > 16000:
                    raise ValueError("Sequence file exceeds 16 KB")
                lab.sequence(content)
                self.sequence_box.delete("1.0", "end")
                self.sequence_box.insert("1.0", content)
            except (OSError, ValueError) as exc:
                messagebox.showerror("Open sequence", str(exc))

    def save_sequence(self):
        content = self.sequence_box.get("1.0", "end")
        try:
            lab.sequence(content)
            self.write_report(".txt", content)
        except ValueError as exc:
            messagebox.showerror("Save sequence", str(exc))

    def brightness_probe(self):
        self.confirm_raw(
            [
                bytes((0x1B, 0x40, level))
                for level in (*range(6), self.vfd.state.brightness)
            ]
        )

    def recover_lab(self):
        self.cancel_lab()
        for group in ("matrix", "text", "volume", "waves", "icons", "record"):
            self.stop_modes(group)
        self.vfd.RESET()

    def record_trace(self):
        self.trace_packets.clear()
        self.recording = True
        self.lab_status.set("Recording up to 32 TX batches of 64 bytes or less")

    def stop_recording(self):
        self.recording = False
        self.lab_status.set(f"Recorded {len(self.trace_packets)} batches")

    def load_recording(self):
        if self.trace_packets:
            self.sequence_box.delete("1.0", "end")
            self.sequence_box.insert("1.0", "\n".join(map(hexstr, self.trace_packets)))

    def write_report(self, suffix, content):
        path = filedialog.asksaveasfilename(defaultextension=suffix)
        if path:
            try:
                Path(path).write_text(content, encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Export", str(exc))

    def export_trace(self):
        self.write_report(".txt", "\n".join(map(str, self.trace)) + "\n")

    def add_result(self):
        note = self.result_note.get().strip()
        if not note:
            return
        self.results.append(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "evidence": self.result_evidence.get(),
                "note": note,
                "packets": getattr(self, "last_experiment", []),
            }
        )
        self.result_count.set(f"{len(self.results)} observations")
        self.result_note.delete(0, "end")
        self.save_settings()

    def import_results(self):
        path = filedialog.askopenfilename(filetypes=[("Results", "*.json")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as file:
                data = json.loads(file.read(1_000_001))
            if (
                not isinstance(data, list)
                or len(data) > 1000
                or any(
                    not isinstance(item, dict)
                    or not all(
                        isinstance(item.get(key), str)
                        for key in ("timestamp", "evidence", "note")
                    )
                    for item in data
                )
            ):
                raise ValueError("Invalid experiment results")
            self.results.extend(data)
            self.result_count.set(f"{len(self.results)} observations")
            self.save_settings()
        except (OSError, ValueError) as exc:
            messagebox.showerror("Results", str(exc))

    def export_results(self):
        self.write_report(
            ".json", json.dumps(self.results, indent=2, ensure_ascii=False)
        )

    def export_protocol(self):
        observations = "\n".join(
            f"- {r['timestamp']} · {r['evidence']} · {r['note']}" for r in self.results
        )
        self.write_report(
            ".md",
            lab.documentation() + "\n## Recorded results\n\n" + observations + "\n",
        )

    def serial_statistics(self):
        tx = [trace for trace in self.trace if trace.direction == "TX"]
        rx = [trace for trace in self.trace if trace.direction == "RX"]
        elapsed = (
            (tx[-1].timestamp - tx[0].timestamp).total_seconds() if len(tx) > 1 else 0
        )
        count = sum(len(trace.data) for trace in tx)
        latency = sum(trace.queue_ms for trace in tx) / max(1, len(tx))
        rate = count / elapsed if elapsed > 0 else 0
        self.lab_status.set(
            f"Recent TX {count} B · RX {sum(len(t.data) for t in rx)} B · "
            f"TX {rate:.0f} B/s · mean queue {latency:.1f} ms"
        )

    def build_audio(self, parent):
        box = section(parent, "Audio analyzer")
        self.audio_source = tk.StringVar(value="Desktop loopback")
        self.audio_effect = tk.StringVar(value=MODES[0])
        self.audio_fps = tk.IntVar(value=60)
        row = ttk.Frame(box)
        row.pack(fill="x")
        self.audio_input = ttk.Combobox(
            row,
            textvariable=self.audio_source,
            width=38,
            values=("Desktop loopback", "Default microphone"),
        )
        self.audio_input.pack(side="left", padx=4)
        ttk.Combobox(
            row,
            textvariable=self.audio_effect,
            values=MODES,
            state="readonly",
            width=16,
        ).pack(side="left", padx=4)
        ttk.Label(row, text="Target FPS").pack(side="left", padx=(8, 3))
        ttk.Combobox(
            row,
            textvariable=self.audio_fps,
            values=FRAME_RATES,
            state="readonly",
            width=4,
        ).pack(side="left")
        buttons(
            box,
            (
                ("List inputs", self.list_audio),
                ("Start capture", self.start_audio),
                ("Stop capture", self.stop_audio),
            ),
        )
        self.stereo_vu = []
        for label in ("Left", "Right"):
            row = ttk.Frame(box)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=label, width=6).pack(side="left")
            meter = ttk.Progressbar(row, maximum=100, length=200)
            meter.pack(side="left")
            self.stereo_vu.append(meter)
        self.audio_status = tk.StringVar(value="Idle · optional SoundCard capture")
        ttk.Label(box, textvariable=self.audio_status).pack(anchor="w")

    def list_audio(self):
        try:
            import soundcard as sc

            devices = [
                "Desktop loopback",
                "Default microphone",
                *(mic.name for mic in sc.all_microphones()),
            ]
            self.audio_input.configure(values=devices)
        except Exception as exc:  # noqa: BLE001 - optional provider or user code boundary
            messagebox.showerror("Audio inputs", str(exc))

    def start_audio(self):
        self.stop_modes("matrix")
        self.stop_modes("volume")
        self.capture = Capture(self.audio_source.get())
        self.audio_report_at = self.audio_meter_at = self.audio_volume_at = monotonic()
        self.audio_frames = 0
        self.audio_next_frame = self.audio_report_at
        self.audio_status.set("Opening audio input…")
        self.audio_tick()

    def stop_audio(self):
        if self.capture:
            self.capture.stop.set()
            self.capture = None
            self.vfd.icon_bool(0x07, False)
            self.vfd.set_volume_level(0)
            for meter in self.stereo_vu:
                meter["value"] = 0
        self.scheduler.cancel("audio")
        self.audio_status.set("Idle")

    def audio_tick(self):
        if not self.capture:
            return
        # Tk's Windows timer often rounds a 17 ms request up to two ticks.
        # Poll with a short timer and pace rendered frames using a monotonic deadline.
        self.scheduler.schedule("audio", 8, self.audio_tick)
        now = monotonic()
        if now < self.audio_next_frame:
            return
        try:
            item = self.capture.frames.get_nowait()
        except Empty:
            item = None
        if isinstance(item, str):
            self.stop_audio()
            self.audio_status.set(item)
            return
        if item is not None:
            fps_target = self.audio_fps.get()
            steps = 1 + int((now - self.audio_next_frame) * fps_target)
            self.audio_next_frame += steps / fps_target
            self.audio_frames += 1
            self.vfd.mm_send_cols(item.columns(self.audio_effect.get()))
            # Keep auxiliary indicators below the refresh rate of the matrix.
            if now >= self.audio_meter_at:
                self.audio_meter_at = now + 0.080
                for control, level in zip(self.stereo_vu, (item.left, item.right)):
                    control["value"] = min(100, level * 200)
            if now >= self.audio_volume_at:
                self.audio_volume_at = now + 0.200
                self.vfd.set_volume_level(min(8, round(item.peak * 15)))
            self.vfd.icon_bool(0x07, item.beat)
            elapsed = now - self.audio_report_at
            if elapsed >= 0.5:
                fps = self.audio_frames / elapsed
                self.audio_status.set(
                    f"{fps:.0f} FPS · Peak {item.peak:.3f}"
                    + (" · Beat" if item.beat else "")
                )
                self.audio_frames = 0
                self.audio_report_at = now

    def build_sources(self, parent):
        box = section(parent, "Data source and display rules")
        self.source_type = tk.StringVar(value="System")
        ttk.Combobox(
            box,
            textvariable=self.source_type,
            state="readonly",
            values=(
                "System",
                "Clock",
                "JSON file / HTTP",
                "LibreHardwareMonitor",
                "Windows media",
                "WebSocket JSON",
                "MQTT",
                "Codex hook",
                "Weather",
                "TCP latency",
                "Download progress",
                "Wi-Fi",
                "Python plugin",
            ),
        ).pack(anchor="w")
        self.source_location = ttk.Entry(box, width=70)
        self.source_location.pack(fill="x", pady=4)
        self.source_location.insert(0, "http://localhost:8085/data.json")
        ttk.Label(
            box, text="Location can be a file path or a URL, depending on the source."
        ).pack(anchor="w")
        self.source_status = tk.StringVar(value="Idle")
        ttk.Label(box, textvariable=self.source_status, wraplength=670).pack(
            anchor="w", pady=4
        )
        grid = ttk.Frame(box)
        grid.pack(fill="x")
        self.rule_field = tk.StringVar(value="cpu")
        self.rule_target = tk.StringVar(value="Line 1")
        self.rule_condition = tk.StringVar(value="Always")
        self.rule_threshold = tk.StringVar(value="0")
        self.rule_priority = tk.StringVar(value="0")
        self.rule_template = tk.StringVar(value="CPU {value:.0f}%")
        for index, (name, value, options, width) in enumerate(
            (
                ("Field", self.rule_field, None, 18),
                ("Output", self.rule_target, sources.TARGETS, 14),
                ("Condition", self.rule_condition, ("Always", *sources.OPERATIONS), 8),
                ("Threshold", self.rule_threshold, None, 8),
                ("Priority", self.rule_priority, None, 7),
                ("Text format", self.rule_template, None, 20),
            )
        ):
            ttk.Label(grid, text=name).grid(row=0, column=index, sticky="w")
            if options is None:
                control = ttk.Entry(grid, textvariable=value, width=width)
            else:
                control = ttk.Combobox(
                    grid,
                    textvariable=value,
                    values=options,
                    state="readonly",
                    width=width,
                )
            control.grid(row=1, column=index, sticky="ew", padx=(0, 4))
        self.rule_list = tk.Listbox(box, height=4, exportselection=False)
        self.rule_list.pack(fill="x", pady=4)
        buttons(
            box,
            (
                ("Add rule", self.add_rule),
                ("Remove rule", self.remove_rule),
                ("Start polling", self.start_sources),
                ("Stop polling", self.stop_sources),
            ),
        )
        ttk.Label(
            box,
            text="Use dotted JSON paths or a LibreHardwareMonitor sensor ID. Higher priority wins per output.",
        ).pack(anchor="w")

        if sys.platform == "win32":
            buttons(box, (("Mirror Windows media", self.use_media_preset),))

    def add_rule(self):
        try:
            rule = sources.Rule(
                self.rule_field.get(),
                self.rule_target.get(),
                self.rule_condition.get(),
                float(self.rule_threshold.get()),
                int(self.rule_priority.get()),
                self.rule_template.get(),
            )
        except ValueError as exc:
            messagebox.showerror("Rule", str(exc))
            return
        self.rules.append(rule)
        self.rule_list.insert(
            "end",
            f"{rule.priority:3d} · {rule.field} → {rule.target} · {rule.condition}",
        )

    def remove_rule(self):
        selected = self.rule_list.curselection()
        if selected:
            del self.rules[selected[0]]
            self.rule_list.delete(selected[0])

    def use_media_preset(self):
        self.rules = [
            sources.Rule("title", "Line 1"),
            sources.Rule("artist", "Line 2"),
            sources.Rule("volume", "Volume bars", template="{value}"),
            sources.Rule("progress", "Progress graph"),
            sources.Rule("muted", "Mute icon"),
            sources.Rule("status", "Music icon"),
        ]
        self.rule_list.delete(0, "end")
        for rule in self.rules:
            self.rule_list.insert("end", f"{rule.field} → {rule.target}")
        self.source_type.set("Windows media")
        self.start_sources()

    def start_sources(self):
        from queue import Queue
        from threading import Thread

        if not self.rules:
            messagebox.showwarning("Sources", "Add at least one display rule.")
            return
        kind, location = self.source_type.get(), self.source_location.get().strip()
        if kind == "Python plugin" and not messagebox.askyesno(
            "Run Python plugin",
            f"Run {location} with the permissions of this application?",
        ):
            return
        if self.source_job and self.source_job.is_alive():
            self.source_status.set("The previous source request is still finishing")
            return
        groups = {
            "Line 1": "text",
            "Line 2": "text",
            "Brightness": None,
            "Volume bars": "volume",
            "Red bars": "waves",
            "USB icon": "icons",
            "Matrix": "matrix",
            "Progress graph": "matrix",
            "Mute icon": "volume",
            "Music icon": "icons",
            "Alert": "text",
            "Scene switch": None,
        }
        for group in {groups[rule.target] for rule in self.rules} - {None}:
            self.stop_modes(group)
        self.source_results = Queue(maxsize=1)
        self.plugin = None
        if kind == "Codex hook":
            from .studio import APP_DIR

            location = str(APP_DIR / "codex-status.json")
        providers = {
            "System": sources.computer,
            "Clock": sources.clock_source,
            "Windows media": windows_media,
            "LibreHardwareMonitor": lambda: sources.hardware_monitor(location),
            "JSON file / HTTP": lambda: sources.json_source(location),
            "Codex hook": lambda: sources.json_source(location),
            "WebSocket JSON": lambda: sources.websocket_source(location),
            "MQTT": lambda: sources.mqtt_source(location),
            "Weather": lambda: sources.weather(location),
            "TCP latency": lambda: sources.tcp_latency(location),
            "Download progress": lambda: sources.download_progress(location),
            "Wi-Fi": sources.wifi_status,
        }

        def query():
            try:
                if kind == "Python plugin":
                    provider = self.plugin or sources.read_plugin(location)
                    self.plugin = provider
                    data = provider()
                else:
                    data = providers[kind]()
                self.source_results.put((data, None))
            except Exception as exc:  # noqa: BLE001 - optional provider or user code boundary
                self.source_results.put((None, str(exc)))

        def poll():
            try:
                data, error = self.source_results.get_nowait()
            except Empty:
                self.scheduler.schedule("sources", 60, poll)
                return
            try:
                if error:
                    self.source_status.set(error)
                else:
                    values = sources.mapped_values(data, tuple(self.rules))
                    if "Alert" not in values:
                        self.last_alert = None
                    if "Scene switch" not in values:
                        self.last_rule_scene = None
                    self.apply_mappings(values)
                    fields = (
                        ", ".join(map(str, list(data)[:9]))
                        if isinstance(data, dict)
                        else type(data).__name__
                    )
                    self.source_status.set(
                        f"{datetime.now():%H:%M:%S} · Fields {fields}"
                    )
            except (
                KeyError,
                ValueError,
                TypeError,
                IndexError,
                AttributeError,
                OSError,
            ) as exc:
                self.source_status.set(f"Mapping error: {exc}")
            interval = {"Weather": 300_000, "Wi-Fi": 15_000, "TCP latency": 5_000}.get(
                kind, 1000
            )
            self.scheduler.schedule("sources", interval, request)

        def request():
            self.source_job = Thread(target=query, daemon=True, name="VFD source")
            self.source_job.start()
            self.scheduler.schedule("sources", 60, poll)

        self.last_alert = None
        self.last_rule_scene = None
        self.source_status.set(f"Reading {kind}…")
        request()

    def apply_mappings(self, values):
        for target, value in values.items():
            if target == "Scene switch":
                if self.last_rule_scene != value:
                    self.play_scene_file(value)
                    self.last_rule_scene = value
            elif target == "Alert":
                if self.last_alert != value:
                    self.last_alert = value
                    self.bell()
                self.vfd.write_line(1, str(value))
            elif target == "Progress graph":
                scale = min(9, max(0, round(float(value) * 9)))
                self.vfd.mm_send_cols(
                    tuple(8 if index < scale else 0 for index in range(9))
                )
            elif target == "Mute icon":
                self.vfd.set_speaker_mode(1 if value else 2)
            elif target == "Music icon":
                self.vfd.icon_brightness(6, 4 if value == "PLAYING" else 0)
            elif target == "Matrix":
                self.vfd.mm_send_cols(value)
            elif target.startswith("Line"):
                self.vfd.write_line(int(target[-1]) - 1, str(value))
            elif target == "USB icon":
                self.vfd.icon_brightness(3, value)
            else:
                actions = {
                    "Brightness": self.vfd.set_brightness,
                    "Volume bars": self.vfd.set_volume_level,
                    "Red bars": self.vfd.set_wifi_level,
                }
                actions[target](
                    round(float(value) * 8)
                    if target == "Volume bars"
                    and self.source_type.get() == "Windows media"
                    else int(float(value))
                )

    def stop_sources(self):
        self.scheduler.cancel("sources")
        self.source_status.set("Idle")

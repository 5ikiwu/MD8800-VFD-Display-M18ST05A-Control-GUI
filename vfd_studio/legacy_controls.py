import datetime
import tkinter as tk
from tkinter import messagebox, ttk

try:
    from serial.tools.list_ports import comports
except ImportError:

    def comports():
        return []


from .protocol import packet, parse_hex
from .sources import HAVE_PSUTIL


class LegacyControls:
    # ---------- Theme ----------
    def _init_style(self):
        self.style = ttk.Style(self)
        if "clam" in self.style.theme_names():
            self.style.theme_use("clam")
        self.palette_light = {
            "bg": "#f4f4f4",
            "fg": "#111",
            "accent": "#2f6fed",
            "entrybg": "#ffffff",
            "textbg": "#ffffff",
            "textfg": "#111",
        }
        self.palette_dark = {
            "bg": "#1e1f22",
            "fg": "#ddd",
            "accent": "#4e8cff",
            "entrybg": "#2a2b2f",
            "textbg": "#1b1c1f",
            "textfg": "#e6e6e6",
        }
        self._apply_palette(self.palette_light)

    def _apply_palette(self, pal):
        self.configure(bg=pal["bg"])
        self.style.configure("TFrame", background=pal["bg"])
        self.style.configure("TLabelframe", background=pal["bg"], foreground=pal["fg"])
        self.style.configure(
            "TLabelframe.Label", background=pal["bg"], foreground=pal["fg"]
        )
        self.style.configure("TLabel", background=pal["bg"], foreground=pal["fg"])
        self.style.configure("TButton", background=pal["bg"], foreground=pal["fg"])
        self.style.map(
            "TButton",
            background=[("active", pal["accent"])],
            foreground=[("active", "#fff")],
        )
        self.style.configure("TRadiobutton", background=pal["bg"], foreground=pal["fg"])
        self.style.configure("TCheckbutton", background=pal["bg"], foreground=pal["fg"])
        if hasattr(self, "logbox"):
            self.logbox.configure(
                bg=pal["textbg"], fg=pal["textfg"], insertbackground=pal["textfg"]
            )
        for canvas in self.page_canvases:
            canvas.configure(bg=pal["bg"])
        self.style.configure("TNotebook", background=pal["bg"])
        self.style.configure(
            "TNotebook.Tab",
            background=pal["entrybg"],
            foreground=pal["fg"],
            padding=(14, 8),
        )
        self.style.map(
            "TNotebook.Tab",
            background=[("selected", pal["accent"])],
            foreground=[("selected", "#fff")],
        )
        self.style.configure(
            "TEntry", fieldbackground=pal["entrybg"], foreground=pal["fg"]
        )
        self.style.configure(
            "TCombobox", fieldbackground=pal["entrybg"], foreground=pal["fg"]
        )
        self.style.map(
            "TCombobox",
            fieldbackground=[("readonly", pal["entrybg"])],
            foreground=[("readonly", pal["fg"])],
        )

    def _toggle_theme(self):
        self.dark_mode = not self.dark_mode
        pal = self.palette_dark if self.dark_mode else self.palette_light
        self._apply_palette(pal)
        self.save_settings()

    def _build_conn(self, parent):
        f = ttk.LabelFrame(parent, text="Connection")
        f.pack(fill="x", padx=8, pady=6)
        ttk.Label(f, text="Port:").pack(side="left", padx=(8, 4))
        self.cmb = ttk.Combobox(f, width=14, state="readonly")
        self._refresh_ports()
        self.cmb.pack(side="left", padx=4)
        ttk.Button(f, text="Refresh", command=self._refresh_ports).pack(
            side="left", padx=4
        )
        ttk.Button(f, text="Connect", command=self._connect).pack(side="left", padx=4)
        ttk.Button(f, text="Disconnect", command=self._disconnect).pack(
            side="left", padx=4
        )
        ttk.Button(f, text="RESET (0x1F)", command=self.recover_lab).pack(
            side="left", padx=10
        )

    def _build_core(self, parent):
        f = ttk.LabelFrame(parent, text="Core / Modes")
        f.pack(fill="x", padx=8, pady=6)
        for text, fn in [
            ("2-line (ESC 20)", self.vfd.mode_2line),
            ("Write line1 (ESC 21)", self.vfd.mode_line1),
            ("Write line2 (ESC 22)", self.vfd.mode_line2),
            ("Soft Clear (ESC 50)", self.vfd.soft_clear),
            ("Pos1 / CR (ESC 51)", self.vfd.pos1),
            ("Display ON (ESC 52)", self.vfd.display_on),
            ("Display OFF (ESC 53)", self.vfd.display_off),
            ("Demo Rain (ESC 54)", lambda: self.confirm_raw([packet(0x54)])),
            ("Bars Vert (ESC F0)", lambda: self.confirm_raw([packet(0xF0)])),
            ("Bars Horiz (ESC F1)", lambda: self.confirm_raw([packet(0xF1)])),
            ("Product/Version (ESC F5)", self.vfd.prod_version),
        ]:
            index = len(f.winfo_children())
            ttk.Button(f, text=text, command=fn).grid(
                row=index // 5, column=index % 5, sticky="ew", padx=4, pady=4
            )

        e = ttk.LabelFrame(parent, text="Write Text")
        e.pack(fill="x", padx=8, pady=6)
        self.txt = ttk.Entry(e, width=44)
        self.txt.pack(side="left", padx=6, pady=4)
        ttk.Button(e, text="Send", command=self.send_typed_text).pack(
            side="left", padx=6
        )
        ttk.Button(e, text="Character picker", command=self.character_picker).pack(
            side="left", padx=6
        )

    def _build_clock(self, parent):
        f = ttk.LabelFrame(parent, text="Clock")
        f.pack(fill="x", padx=8, pady=6)
        ttk.Button(f, text="24h (ESC 01)", command=self.vfd.clock_24h).pack(
            side="left", padx=4, pady=4
        )
        ttk.Button(f, text="12h (ESC 02)", command=self.vfd.clock_12h).pack(
            side="left", padx=4, pady=4
        )
        ttk.Button(f, text="Stop move (ESC 03)", command=self.vfd.clock_stop).pack(
            side="left", padx=4, pady=4
        )
        ttk.Button(f, text="Move (ESC 04)", command=self.vfd.clock_move).pack(
            side="left", padx=4, pady=4
        )
        ttk.Button(f, text="Show (ESC 05)", command=self.vfd.clock_show).pack(
            side="left", padx=4, pady=4
        )
        ttk.Button(
            f,
            text="Set from PC now",
            command=lambda: self.vfd.clock_set(datetime.datetime.now()),
        ).pack(side="left", padx=12)

        ft = ttk.LabelFrame(parent, text="PC clock as TEXT (updates every second)")
        ft.pack(fill="x", padx=8, pady=6)
        ttk.Label(ft, text="Line:").pack(side="left", padx=(8, 4))
        self.clock_line = ttk.Combobox(ft, state="readonly", width=6, values=["0", "1"])
        self.clock_line.set("0")
        self.clock_line.pack(side="left", padx=4)
        ttk.Label(ft, text="Format:").pack(side="left", padx=(12, 4))
        self.clock_fmt = tk.Entry(ft, width=26)
        self.clock_fmt.insert(0, "%H:%M:%S  %d.%m.%Y")
        self.clock_fmt.pack(side="left", padx=4)
        ttk.Button(ft, text="Start", command=self._clock_text_start).pack(
            side="left", padx=8
        )
        ttk.Button(ft, text="Stop", command=self._clock_text_stop).pack(
            side="left", padx=4
        )

        fs = ttk.LabelFrame(parent, text="Sync device clock every minute")
        fs.pack(fill="x", padx=8, pady=6)
        ttk.Button(fs, text="Start sync", command=self._clock_sync_start).pack(
            side="left", padx=8
        )
        ttk.Button(fs, text="Stop sync", command=self._clock_sync_stop).pack(
            side="left", padx=4
        )

    def _build_brightness(self, parent):
        f = ttk.LabelFrame(parent, text="Brightness")
        f.pack(fill="x", padx=8, pady=6)
        ttk.Label(f, text="Global (0..5)").pack(side="left", padx=(8, 4))
        self.bright = tk.Scale(
            f,
            from_=0,
            to=5,
            orient="horizontal",
            length=220,
            command=lambda v: self.vfd.set_brightness(int(float(v))),
        )
        self.bright.set(3)
        self.bright.pack(side="left", padx=6)

    def _build_icons(self, parent):
        f = ttk.LabelFrame(parent, text="Icons & Indicators (ESC 30 xx yy)")
        f.pack(fill="x", padx=8, pady=6)
        top = ttk.Frame(f)
        top.pack(fill="x", pady=3)
        for name, sub in [
            ("HDD", 0x00),
            ("1394", 0x01),
            ("CD", 0x02),
            ("USB", 0x03),
            ("Movie", 0x04),
            ("TV", 0x05),
            ("Music", 0x06),
            ("Photo", 0x07),
        ]:
            col = ttk.Frame(top)
            col.pack(side="left", padx=6)
            ttk.Label(col, text=name).pack()
            s = tk.Scale(
                col,
                from_=0,
                to=4,
                orient="vertical",
                length=120,
                command=lambda v, sub=sub: self.vfd.icon_brightness(sub, int(float(v))),
            )
            s.set(0)
            s.pack()

        mid = ttk.Frame(f)
        mid.pack(fill="x", pady=6)
        recf = ttk.LabelFrame(mid, text="Recording (0x08)")
        recf.pack(side="left", padx=6)
        self.var_rec = tk.BooleanVar()
        tk.Checkbutton(
            recf,
            text="On",
            variable=self.var_rec,
            command=lambda: self.vfd.set_record(self.var_rec.get()),
        ).pack(padx=6, pady=4)

        em = ttk.LabelFrame(mid, text="Email (0x09 white, 0x0A red)")
        em.pack(side="left", padx=6)
        self.email_mode = tk.IntVar(value=0)
        ttk.Radiobutton(
            em,
            text="Off",
            variable=self.email_mode,
            value=0,
            command=lambda: (
                self.vfd.set_email_white(False),
                self.vfd.set_email_red(False),
            ),
        ).pack(anchor="w")
        ttk.Radiobutton(
            em,
            text="White",
            variable=self.email_mode,
            value=1,
            command=lambda: (
                self.vfd.set_email_white(True),
                self.vfd.set_email_red(False),
            ),
        ).pack(anchor="w")
        ttk.Radiobutton(
            em,
            text="White+Red",
            variable=self.email_mode,
            value=2,
            command=lambda: (
                self.vfd.set_email_white(True),
                self.vfd.set_email_red(True),
            ),
        ).pack(anchor="w")

        sp = ttk.LabelFrame(mid, text="Speaker (0x13 speaker / 0x14 muted)")
        sp.pack(side="left", padx=6)
        self.sp_mode = tk.IntVar(value=0)
        for label, val in [("Off", 0), ("Muted", 1), ("Speaker", 2)]:
            ttk.Radiobutton(
                sp,
                text=label,
                variable=self.sp_mode,
                value=val,
                command=lambda: self.vfd.set_speaker_mode(self.sp_mode.get()),
            ).pack(anchor="w")

        vol = ttk.LabelFrame(mid, text="Volume 0..8 (bars 0x0B..0x11, red 0x12)")
        vol.pack(side="left", padx=6)
        self.vol_scale = tk.Scale(
            vol,
            from_=0,
            to=8,
            orient="horizontal",
            length=220,
            command=lambda v: self.vfd.set_volume_level(int(float(v))),
        )
        self.vol_scale.set(0)
        self.vol_scale.pack(padx=6, pady=6)

        wf = ttk.LabelFrame(mid, text="Red bars 0..3 (0x15..0x17)")
        wf.pack(side="left", padx=6)
        self.wifi_scale = tk.Scale(
            wf,
            from_=0,
            to=3,
            orient="horizontal",
            length=160,
            command=lambda v: self.vfd.set_wifi_level(int(float(v))),
        )
        self.wifi_scale.set(0)
        self.wifi_scale.pack(padx=6, pady=6)

        bx = ttk.LabelFrame(f, text="Bounding boxes (0x18..0x1C)")
        bx.pack(fill="x", padx=4, pady=6)
        self.box_vars = [tk.BooleanVar() for _ in range(5)]
        names = [
            "HDD..USB (0x18)",
            "Movie..Photo (0x19)",
            "Rec/MM (0x1A)",
            "Email (0x1B)",
            "Volume (0x1C)",
        ]
        for i, nm in enumerate(names):
            tk.Checkbutton(
                bx,
                text=nm,
                variable=self.box_vars[i],
                command=lambda i=i: self.vfd.set_box(i, self.box_vars[i].get()),
            ).pack(side="left", padx=6)

    def _build_multimedia(self, parent):
        f = ttk.LabelFrame(parent, text="Mini-matrix 9×7 (ESC 31 + 9 cols)")
        f.pack(fill="x", padx=8, pady=6)
        self.mm_cells = [[tk.IntVar(value=0) for _ in range(9)] for __ in range(7)]
        grid = ttk.Frame(f)
        grid.pack(side="left", padx=8, pady=4)
        for r in range(7):
            rowf = ttk.Frame(grid)
            rowf.pack()
            for c in range(9):
                tk.Checkbutton(
                    rowf,
                    width=2,
                    variable=self.mm_cells[r][c],
                    command=self._send_mm_from_grid,
                ).pack(side="left")
        btns = ttk.Frame(f)
        btns.pack(side="left", padx=12)
        ttk.Button(btns, text="Send frame", command=self._send_mm_from_grid).pack(
            fill="x", pady=3
        )
        ttk.Button(
            btns, text="Clear", command=lambda: self.set_editor_frame((0,) * 9)
        ).pack(fill="x", pady=3)
        self.mm_presets = {
            "Play ▶": [0x00, 0x00, 0x08, 0x1C, 0x3E, 0x7F, 0x00, 0x00, 0x00],
            "Stop ■": [0x00, 0x3E, 0x3E, 0x3E, 0x3E, 0x3E, 0x00, 0x00, 0x00],
            "Pause ⏸": [0x00, 0x3E, 0x3E, 0x00, 0x3E, 0x3E, 0x00, 0x00, 0x00],
            "FF »": [0x00, 0x08, 0x1C, 0x3E, 0x08, 0x1C, 0x3E, 0x00, 0x00],
            "RW «": [0x00, 0x3E, 0x1C, 0x08, 0x3E, 0x1C, 0x08, 0x00, 0x00],
            "Heart ♥": [0x00, 0x0C, 0x1E, 0x3E, 0x7C, 0x3E, 0x1E, 0x0C, 0x00],
            "Heart ⭘": [0x0C, 0x12, 0x21, 0x41, 0x02, 0x41, 0x21, 0x12, 0x0C],
        }
        self.mm_choice = ttk.Combobox(
            btns, state="readonly", width=14, values=list(self.mm_presets.keys())
        )
        self.mm_choice.set("Play ▶")
        self.mm_choice.pack(fill="x", pady=3)
        ttk.Button(
            btns,
            text="Send preset",
            command=lambda: self.set_editor_frame(
                self.mm_presets[self.mm_choice.get()]
            ),
        ).pack(fill="x", pady=3)

    # Animation controls
    # To save space, these methods are identical to v7 (volume sweep, wifi, icon waves, marquee,
    # cylon, spin, twinkle, icon carousel/pulse, email blink, record blink, text bounce, rain,
    # snake path, plus psutil meters). They are included below unchanged.

    def _build_macros(self, parent):
        f = ttk.LabelFrame(parent, text="Macros / Fun modes (set FPS for each)")
        f.pack(fill="x", padx=8, pady=6)

        def fps_spin(parent, initial, cb):
            wrap = ttk.Frame(parent)
            wrap.pack(padx=6)
            ttk.Label(wrap, text="FPS:").pack(side="left")
            sp = tk.Spinbox(
                wrap, from_=1, to=60, width=4, command=lambda: cb(int(sp.get()))
            )
            sp.delete(0, "end")
            sp.insert(0, str(initial))
            sp.pack(side="left", padx=4)
            return sp

        vs = ttk.LabelFrame(f, text="Volume sweep")
        vs.pack(side="left", padx=8, pady=4)
        ttk.Button(vs, text="Start", command=self._vol_sweep_start).pack(
            fill="x", pady=2
        )
        ttk.Button(vs, text="Stop", command=self._vol_sweep_stop).pack(fill="x")
        fps_spin(vs, round(1000 / self.ms_vol_sweep), self._set_vol_sweep_fps)

        ws = ttk.LabelFrame(f, text="Wi-Fi scan")
        ws.pack(side="left", padx=8, pady=4)
        ttk.Button(ws, text="Start", command=self._wifi_scan_start).pack(
            fill="x", pady=2
        )
        ttk.Button(ws, text="Stop", command=self._wifi_scan_stop).pack(fill="x")
        fps_spin(ws, round(1000 / self.ms_wifi_scan), self._set_wifi_scan_fps)

        iw = ttk.LabelFrame(f, text="Icon brightness wave")
        iw.pack(side="left", padx=8, pady=4)
        ttk.Button(iw, text="Start", command=self._icon_wave_start).pack(
            fill="x", pady=2
        )
        ttk.Button(iw, text="Stop", command=self._icon_wave_stop).pack(fill="x")
        fps_spin(iw, round(1000 / self.ms_icon_wave), self._set_icon_wave_fps)

        mq = ttk.LabelFrame(f, text="Marquee text")
        mq.pack(fill="x", padx=8, pady=6)
        row = ttk.Frame(mq)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Line:").pack(side="left", padx=(6, 4))
        self.marquee_line = ttk.Combobox(
            row, state="readonly", width=6, values=["0", "1"]
        )
        self.marquee_line.set("0")
        self.marquee_line.pack(side="left")
        ttk.Label(row, text="Text:").pack(side="left", padx=(10, 4))
        self.marquee_text = tk.Entry(row, width=40)
        self.marquee_text.insert(0, "Hello from MD8800   ")
        self.marquee_text.pack(side="left")
        btns = ttk.Frame(mq)
        btns.pack(fill="x")
        ttk.Button(btns, text="Start", command=self._marquee_start).pack(
            side="left", padx=6
        )
        ttk.Button(btns, text="Stop", command=self._marquee_stop).pack(side="left")
        fps_spin(btns, round(1000 / self.ms_marquee), self._set_marquee_fps)

        cy = ttk.LabelFrame(f, text="Cylon (volume ping-pong)")
        cy.pack(side="left", padx=8, pady=6)
        ttk.Button(cy, text="Start", command=self._cylon_start).pack(fill="x", pady=2)
        ttk.Button(cy, text="Stop", command=self._cylon_stop).pack(fill="x")
        fps_spin(cy, round(1000 / self.ms_cylon), self._set_cylon_fps)

        mm = ttk.LabelFrame(f, text="Mini-matrix animations")
        mm.pack(side="left", padx=8, pady=6)
        ttk.Button(mm, text="Spinner Start", command=self._spin_start).pack(
            fill="x", pady=2
        )
        ttk.Button(mm, text="Spinner Stop", command=self._spin_stop).pack(fill="x")
        wrap = ttk.Frame(mm)
        wrap.pack()
        sp = tk.Spinbox(
            wrap,
            from_=1,
            to=60,
            width=4,
            command=lambda: self._set_spin_fps(int(sp.get())),
        )
        tk.Label(wrap, text="FPS:").pack(side="left")
        sp.delete(0, "end")
        sp.insert(0, round(1000 / self.ms_spin))
        sp.pack(side="left", padx=4)
        ttk.Separator(mm, orient="horizontal").pack(fill="x", pady=4)
        ttk.Button(mm, text="Twinkle Start", command=self._twinkle_start).pack(
            fill="x", pady=2
        )
        ttk.Button(mm, text="Twinkle Stop", command=self._twinkle_stop).pack(fill="x")
        wrap2 = ttk.Frame(mm)
        wrap2.pack()
        sp2 = tk.Spinbox(
            wrap2,
            from_=1,
            to=60,
            width=4,
            command=lambda: self._set_twinkle_fps(int(sp2.get())),
        )
        tk.Label(wrap2, text="FPS:").pack(side="left")
        sp2.delete(0, "end")
        sp2.insert(0, round(1000 / self.ms_twinkle))
        sp2.pack(side="left", padx=4)

    def _build_more_macros(self, parent):
        f = ttk.LabelFrame(parent, text="More Macros / Fun modes")
        f.pack(fill="x", padx=8, pady=6)

        def fps_spin(parent, initial, cb):
            wrap = ttk.Frame(parent)
            wrap.pack(padx=6)
            ttk.Label(wrap, text="FPS:").pack(side="left")
            sp = tk.Spinbox(
                wrap, from_=1, to=60, width=4, command=lambda: cb(int(sp.get()))
            )
            sp.delete(0, "end")
            sp.insert(0, str(initial))
            sp.pack(side="left", padx=4)
            return sp

        ic = ttk.LabelFrame(f, text="Icon Carousel")
        ic.pack(side="left", padx=8, pady=6)
        ttk.Button(ic, text="Start", command=self._icon_carousel_start).pack(
            fill="x", pady=2
        )
        ttk.Button(ic, text="Stop", command=self._icon_carousel_stop).pack(fill="x")
        fps_spin(ic, round(1000 / self.ms_icon_carousel), self._set_icon_carousel_fps)

        ip = ttk.LabelFrame(f, text="Icon Pulse (phased)")
        ip.pack(side="left", padx=8, pady=6)
        ttk.Button(ip, text="Start", command=self._icon_pulse_start).pack(
            fill="x", pady=2
        )
        ttk.Button(ip, text="Stop", command=self._icon_pulse_stop).pack(fill="x")
        fps_spin(ip, round(1000 / self.ms_icon_pulse), self._set_icon_pulse_fps)

        eb = ttk.LabelFrame(f, text="Email Blink")
        eb.pack(side="left", padx=8, pady=6)
        ttk.Button(eb, text="Start", command=self._email_blink_start).pack(
            fill="x", pady=2
        )
        ttk.Button(eb, text="Stop", command=self._email_blink_stop).pack(fill="x")
        fps_spin(eb, round(1000 / self.ms_email_blink), self._set_email_blink_fps)

        rb = ttk.LabelFrame(f, text="Record Blink")
        rb.pack(side="left", padx=8, pady=6)
        ttk.Button(rb, text="Start", command=self._record_blink_start).pack(
            fill="x", pady=2
        )
        ttk.Button(rb, text="Stop", command=self._record_blink_stop).pack(fill="x")
        fps_spin(rb, round(1000 / self.ms_record_blink), self._set_record_blink_fps)

        tb = ttk.LabelFrame(f, text="Text Bounce")
        tb.pack(fill="x", padx=8, pady=6)
        row = ttk.Frame(tb)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Line:").pack(side="left", padx=(6, 4))
        self.bounce_line = ttk.Combobox(
            row, state="readonly", width=6, values=["0", "1"]
        )
        self.bounce_line.set("1")
        self.bounce_line.pack(side="left")
        ttk.Label(row, text="Text:").pack(side="left", padx=(10, 4))
        self.bounce_text = tk.Entry(row, width=40)
        self.bounce_text.insert(0, "Bouncing!")
        self.bounce_text.pack(side="left")
        btns = ttk.Frame(tb)
        btns.pack(fill="x")
        ttk.Button(btns, text="Start", command=self._text_bounce_start).pack(
            side="left", padx=6
        )
        ttk.Button(btns, text="Stop", command=self._text_bounce_stop).pack(side="left")
        fps_spin(btns, round(1000 / self.ms_text_bounce), self._set_text_bounce_fps)

        rn = ttk.LabelFrame(f, text="Mini-matrix Rain")
        rn.pack(side="left", padx=8, pady=6)
        ttk.Button(rn, text="Start", command=self._rain_start).pack(fill="x", pady=2)
        ttk.Button(rn, text="Stop", command=self._rain_stop).pack(fill="x")
        fps_spin(rn, round(1000 / self.ms_mini_rain), self._set_mini_rain_fps)

        sn = ttk.LabelFrame(f, text="Mini-matrix Snake (path)")
        sn.pack(side="left", padx=8, pady=6)
        ttk.Button(sn, text="Start", command=self._snake_start).pack(fill="x", pady=2)
        ttk.Button(sn, text="Stop", command=self._snake_stop).pack(fill="x")
        fps_spin(sn, round(1000 / self.ms_mini_snake), self._set_mini_snake_fps)

    def _build_meters(self, parent):
        f = ttk.LabelFrame(parent, text="System meters (psutil optional)")
        f.pack(fill="x", padx=8, pady=6)

        def fps_spin(parent, initial, cb):
            wrap = ttk.Frame(parent)
            wrap.pack(padx=6)
            ttk.Label(wrap, text="FPS:").pack(side="left")
            sp = tk.Spinbox(
                wrap, from_=1, to=60, width=4, command=lambda: cb(int(sp.get()))
            )
            sp.delete(0, "end")
            sp.insert(0, str(initial))
            sp.pack(side="left", padx=4)
            return sp

        nm = ttk.LabelFrame(f, text="Net meter → red bars (0..3)")
        nm.pack(side="left", padx=8, pady=6)
        if HAVE_PSUTIL:
            ttk.Button(nm, text="Start", command=self._net_meter_start).pack(
                fill="x", pady=2
            )
            ttk.Button(nm, text="Stop", command=self._net_meter_stop).pack(fill="x")
            fps_spin(nm, round(1000 / self.ms_net_meter), self._set_net_meter_fps)
        else:
            ttk.Label(nm, text="Install psutil: pip install psutil").pack(
                padx=6, pady=10
            )

        dm = ttk.LabelFrame(f, text="Disk meter → HDD brightness")
        dm.pack(side="left", padx=8, pady=6)
        if HAVE_PSUTIL:
            ttk.Button(dm, text="Start", command=self._disk_meter_start).pack(
                fill="x", pady=2
            )
            ttk.Button(dm, text="Stop", command=self._disk_meter_stop).pack(fill="x")
            fps_spin(dm, round(1000 / self.ms_disk_meter), self._set_disk_meter_fps)
        else:
            ttk.Label(dm, text="Install psutil").pack(padx=6, pady=10)

        mm = ttk.LabelFrame(f, text="RAM meter → USB brightness")
        mm.pack(side="left", padx=8, pady=6)
        if HAVE_PSUTIL:
            ttk.Button(mm, text="Start", command=self._mem_meter_start).pack(
                fill="x", pady=2
            )
            ttk.Button(mm, text="Stop", command=self._mem_meter_stop).pack(fill="x")
            fps_spin(mm, round(1000 / self.ms_mem_meter), self._set_mem_meter_fps)
        else:
            ttk.Label(mm, text="Install psutil").pack(padx=6, pady=10)

    # ---------- NEW: Games & extra mini-matrix modes ----------
    def _build_games(self, parent):
        f = ttk.LabelFrame(parent, text="Games & Extra Mini-matrix Modes")
        f.pack(fill="x", padx=8, pady=8)

        # Snake (playable)
        sg = ttk.LabelFrame(f, text="SNAKE (mini-matrix)")
        sg.pack(side="left", padx=8, pady=6)

        btnrow = ttk.Frame(sg)
        btnrow.pack(fill="x")
        ttk.Button(btnrow, text="Start", command=self._snake_game_start).pack(
            side="left", padx=4
        )
        ttk.Button(
            btnrow, text="Pause/Resume", command=self._snake_game_toggle_pause
        ).pack(side="left", padx=4)
        ttk.Button(btnrow, text="Reset", command=self._snake_game_reset).pack(
            side="left", padx=4
        )

        # FPS spinner for snake
        row = ttk.Frame(sg)
        row.pack(pady=4)
        ttk.Label(row, text="FPS:").pack(side="left")
        self.snake_fps_spin = tk.Spinbox(
            row,
            from_=1,
            to=60,
            width=4,
            command=lambda: self._set_snake_game_fps(int(self.snake_fps_spin.get())),
        )
        self.snake_fps_spin.delete(0, "end")
        self.snake_fps_spin.insert(0, round(1000 / self.ms_snake_game))
        self.snake_fps_spin.pack(side="left", padx=4)

        # On-screen D-pad
        pad = ttk.Frame(sg)
        pad.pack(pady=6)
        ttk.Button(pad, text="↑", width=4, command=lambda: self._snake_key(-1, 0)).grid(
            row=0, column=1
        )
        ttk.Button(pad, text="←", width=4, command=lambda: self._snake_key(0, -1)).grid(
            row=1, column=0
        )
        ttk.Button(pad, text="↓", width=4, command=lambda: self._snake_key(1, 0)).grid(
            row=1, column=1
        )
        ttk.Button(pad, text="→", width=4, command=lambda: self._snake_key(0, 1)).grid(
            row=1, column=2
        )

        self.snake_score_lbl = ttk.Label(sg, text="Score: 0")
        self.snake_score_lbl.pack(pady=(6, 2))
        ttk.Label(sg, text="Controls: Arrow keys or D-pad").pack()

        # Extra mini-matrix quickies
        ex = ttk.LabelFrame(f, text="Extra MM Modes")
        ex.pack(side="left", padx=8, pady=6)
        # Bouncy ball
        bb = ttk.Frame(ex)
        bb.pack(fill="x", pady=2)
        ttk.Button(bb, text="Bouncy Ball Start", command=self._ball_start).pack(
            side="left"
        )
        ttk.Button(bb, text="Stop", command=self._ball_stop).pack(side="left", padx=6)
        self._mk_fps_spin(ex, "Ball FPS:", self.ms_ball, self._set_ball_fps)

        # Stickman run
        st = ttk.Frame(ex)
        st.pack(fill="x", pady=2)
        ttk.Button(st, text="Stickman Run Start", command=self._stickman_start).pack(
            side="left"
        )
        ttk.Button(st, text="Stop", command=self._stickman_stop).pack(
            side="left", padx=6
        )
        self._mk_fps_spin(ex, "Stickman FPS:", self.ms_stickman, self._set_stickman_fps)

        # Game of Life
        gl = ttk.Frame(ex)
        gl.pack(fill="x", pady=2)
        ttk.Button(gl, text="Game of Life Start", command=self._gol_start).pack(
            side="left"
        )
        ttk.Button(gl, text="Stop", command=self._gol_stop).pack(side="left", padx=6)
        ttk.Button(gl, text="Randomize", command=lambda: self._gol_randomize()).pack(
            side="left", padx=6
        )
        self._mk_fps_spin(ex, "GoL FPS:", self.ms_gol, self._set_gol_fps)

        # Clock bars
        cb = ttk.Frame(ex)
        cb.pack(fill="x", pady=2)
        ttk.Button(cb, text="Clock Bars Start", command=self._clock_bars_start).pack(
            side="left"
        )
        ttk.Button(cb, text="Stop", command=self._clock_bars_stop).pack(
            side="left", padx=6
        )
        self._mk_fps_spin(
            ex, "Clock Bars FPS:", self.ms_clock_bars, self._set_clock_bars_fps
        )

    def _mk_fps_spin(self, parent, label, ms_val, setter):
        wrap = ttk.Frame(parent)
        wrap.pack(pady=2)
        ttk.Label(wrap, text=label).pack(side="left")
        sp = tk.Spinbox(
            wrap, from_=1, to=60, width=4, command=lambda: setter(int(sp.get()))
        )
        sp.delete(0, "end")
        sp.insert(0, round(1000 / ms_val))
        sp.pack(side="left", padx=4)

    # ---------- Helpers ----------
    def _refresh_ports(self):
        ports = ["Simulator", *(port.device for port in comports())]
        saved = self.cmb.get() or self.settings.get("port")
        self.cmb["values"] = ports
        self.cmb.set(saved if saved in ports else ports[0])

    def _connect(self):
        self.vfd.open(self.cmb.get(), int(self.framing.get()[-1]), self.reconnect.get())
        self.connection_status.set("Connecting…")
        self.save_settings()

    def _disconnect(self):
        self.cancel_lab()
        self.vfd.close()

    def _send_esc_custom(self):
        try:
            code = int(self.e_code.get().strip(), 16)
            data = packet(code, *parse_hex(self.e_params.get()))
        except ValueError as exc:
            messagebox.showerror("ESC command", str(exc))
            return
        self.confirm_raw([data])

    def _send_raw(self):
        try:
            data = parse_hex(self.e_raw.get())
        except ValueError as exc:
            messagebox.showerror("Raw bytes", str(exc))
            return
        self.confirm_raw([data])

    def _send_mm_from_grid(self):
        self._stop_all_mm(clear=False)
        self.send_editor_layers()

    # ---------- Custom & Log ----------
    def _build_custom(self, parent):
        f = ttk.LabelFrame(parent, text="Custom / RAW")
        f.pack(fill="x", padx=8, pady=6)
        ttk.Label(f, text="ESC code (hex):").pack(side="left", padx=(8, 4))
        self.e_code = tk.Entry(f, width=6)
        self.e_code.insert(0, "52")
        self.e_code.pack(side="left", padx=4)
        ttk.Label(f, text="params (hex):").pack(side="left", padx=(12, 4))
        self.e_params = ttk.Entry(f, width=19)
        self.e_params.insert(0, "")
        self.e_params.pack(side="left", padx=4)
        ttk.Button(f, text="Send ESC", command=self._send_esc_custom).pack(
            side="left", padx=6
        )
        ttk.Label(f, text=" | RAW hex:").pack(side="left", padx=(12, 4))
        self.e_raw = ttk.Entry(f, width=19)
        self.e_raw.insert(0, "1B 52")
        self.e_raw.pack(side="left", padx=4)
        ttk.Button(f, text="Send RAW", command=self._send_raw).pack(side="left", padx=6)

    def _build_log(self, parent):
        f = ttk.LabelFrame(parent, text="Log")
        f.pack(fill="both", expand=True, padx=8, pady=8)
        self.logbox = tk.Text(
            f,
            height=16,
            wrap="none",
            bg="#ffffff",
            fg="#111111",
            insertbackground="#111111",
        )
        self.logbox.pack(fill="both", expand=True, padx=6, pady=6)
        self.log("Ready.")

    def log(self, s: str):
        self.logbox.insert("end", s + "\n")
        if int(self.logbox.index("end-1c").split(".")[0]) > 1200:
            self.logbox.delete("1.0", "201.0")
        self.logbox.see("end")

"""Application entry point for MD8800 VFD Studio."""

import sys
import tkinter as tk

from vfd_studio.device import VFD
from vfd_studio.legacy_controls import LegacyControls
from vfd_studio.legacy_modes import LegacyModes
from vfd_studio.scheduler import Scheduler
from vfd_studio.studio import StudioTools


class App(StudioTools, LegacyControls, LegacyModes, tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MD8800 VFD Studio")
        self.geometry("1040x820")

        self.scheduler = Scheduler(self)
        self.vfd = VFD()
        self.init_studio()
        self._init_style()
        saved_accent = self.settings.get("accent")
        if (
            isinstance(saved_accent, str)
            and len(saved_accent) == 7
            and saved_accent.startswith("#")
        ):
            try:
                self.winfo_rgb(saved_accent)
                self.palette_dark["accent"] = self.palette_light["accent"] = (
                    saved_accent
                )
            except tk.TclError:
                pass
        self._build_conn(self.connection_bar)
        self._apply_palette(self.palette_dark if self.dark_mode else self.palette_light)

        # loops from v7
        self.loop_clock_text = False
        self.loop_clock_sync = False
        self.loop_vol_sweep = False
        self.loop_wifi_scan = False
        self.loop_icon_wave = False
        self.loop_marquee = False
        self.loop_cylon = False
        self.loop_spin = False
        self.loop_twinkle = False
        self.loop_icon_carousel = False
        self.loop_icon_pulse = False
        self.loop_email_blink = False
        self.loop_record_blink = False
        self.loop_text_bounce = False
        self.loop_mini_rain = False
        self.loop_mini_snake = False
        self.loop_net_meter = False
        self.loop_disk_meter = False
        self.loop_mem_meter = False

        # NEW loops (v8)
        self.loop_ball = False
        self.loop_stickman = False
        self.loop_gol = False
        self.loop_clock_bars = False
        self.loop_snake_game = False

        # fps → ms (existing)
        self.ms_vol_sweep = 120
        self.ms_wifi_scan = 160
        self.ms_icon_wave = 140
        self.ms_marquee = 120
        self.ms_cylon = 120
        self.ms_spin = 120
        self.ms_twinkle = 100
        self.ms_icon_carousel = 160
        self.ms_icon_pulse = 120
        self.ms_email_blink = 300
        self.ms_record_blink = 350
        self.ms_text_bounce = 120
        self.ms_mini_rain = 120
        self.ms_mini_snake = 140
        self.ms_net_meter = 400
        self.ms_disk_meter = 300
        self.ms_mem_meter = 500

        # NEW speeds (v8)
        self.ms_ball = 100
        self.ms_stickman = 120
        self.ms_gol = 200
        self.ms_clock_bars = 500
        self.ms_snake_game = 140  # game tick

        # state for some modes
        self._bounce_dir = +1
        self._bounce_pos = 0
        self._snake_path = [
            (r, c)
            for r in range(7)
            for c in (range(9) if r % 2 == 0 else reversed(range(9)))
        ]
        self._snake_len = 10
        self._snake_idx = 0
        self._rain_drops = []
        self._rain_p = 0.35

        # v8 states
        self._ball_pos = [3, 4]  # r,c
        self._ball_vel = [1, 1]
        self._stick_col = -3
        self._stick_frames = self._build_stickman_frames()
        self._gol_grid = self._rand_grid()
        # Snake game state
        self._g_snake = [(3, 2), (3, 1), (3, 0)]  # list of (r,c), head first
        self._g_dir = (0, 1)  # dr,dc
        self._g_pending = (0, 1)
        self._g_food = self._rand_food(self._g_snake)
        self._g_score = 0
        self._g_paused = False

        # Global key binds for snake controls
        self.bind_all("<Left>", lambda e: self._snake_key(-0, -1))
        self.bind_all("<Right>", lambda e: self._snake_key(0, 1))
        self.bind_all("<Up>", lambda e: self._snake_key(-1, 0))
        self.bind_all("<Down>", lambda e: self._snake_key(1, 0))

        # Build pages around the same display and serial session.
        dashboard = self.page("Dashboard")
        animations = self.page("Animations")
        games = self.page("Games")
        integrations = self.page("Integrations")
        lab = self.page("Protocol Lab")
        settings = self.page("Settings")
        self._build_core(dashboard)
        self._build_clock(dashboard)
        self._build_brightness(dashboard)
        self._build_icons(dashboard)
        self._build_multimedia(animations)
        self.build_sprite_tools(animations)
        self.build_timeline(animations)
        self.daily_scene_controls(animations)
        self._build_macros(animations)
        self._build_more_macros(animations)
        self._build_games(games)
        self.build_arcade(games)
        self._build_meters(integrations)
        self.build_sources(integrations)
        self.build_audio(integrations)
        self._build_custom(lab)
        self.build_lab(lab)
        self._build_log(lab)
        self.build_settings(settings)
        self._apply_palette(self.palette_dark if self.dark_mode else self.palette_light)
        self.vfd.preview = self.schedule_preview
        self.schedule_preview()
        self.scheduler.schedule("serial-events", 40, self.poll_serial)
        self.protocol("WM_DELETE_WINDOW", self.close_studio)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--smoke-test":
        from vfd_studio.diagnostics import run_smoke

        raise SystemExit(run_smoke(App, sys.argv[2]))
    App().mainloop()

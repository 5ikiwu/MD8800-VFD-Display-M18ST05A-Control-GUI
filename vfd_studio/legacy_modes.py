"""Original display effects and system meters."""

import datetime
import random
import time
import tkinter as tk
from tkinter import messagebox, ttk

from .games import snake_move
from .protocol import points_frame
from .sources import HAVE_PSUTIL, psutil


class LegacyModes:
    # ---------- FPS utils ----------
    def _fps_to_ms(self, fps):
        return max(10, int(1000 / max(1, min(60, fps))))

    # existing setters
    def _set_vol_sweep_fps(self, fps):
        self.ms_vol_sweep = self._fps_to_ms(fps)

    def _set_wifi_scan_fps(self, fps):
        self.ms_wifi_scan = self._fps_to_ms(fps)

    def _set_icon_wave_fps(self, fps):
        self.ms_icon_wave = self._fps_to_ms(fps)

    def _set_marquee_fps(self, fps):
        self.ms_marquee = self._fps_to_ms(fps)

    def _set_cylon_fps(self, fps):
        self.ms_cylon = self._fps_to_ms(fps)

    def _set_spin_fps(self, fps):
        self.ms_spin = self._fps_to_ms(fps)

    def _set_twinkle_fps(self, fps):
        self.ms_twinkle = self._fps_to_ms(fps)

    def _set_icon_carousel_fps(self, fps):
        self.ms_icon_carousel = self._fps_to_ms(fps)

    def _set_icon_pulse_fps(self, fps):
        self.ms_icon_pulse = self._fps_to_ms(fps)

    def _set_email_blink_fps(self, fps):
        self.ms_email_blink = self._fps_to_ms(fps)

    def _set_record_blink_fps(self, fps):
        self.ms_record_blink = self._fps_to_ms(fps)

    def _set_text_bounce_fps(self, fps):
        self.ms_text_bounce = self._fps_to_ms(fps)

    def _set_mini_rain_fps(self, fps):
        self.ms_mini_rain = self._fps_to_ms(fps)

    def _set_mini_snake_fps(self, fps):
        self.ms_mini_snake = self._fps_to_ms(fps)

    def _set_net_meter_fps(self, fps):
        self.ms_net_meter = self._fps_to_ms(fps)

    def _set_disk_meter_fps(self, fps):
        self.ms_disk_meter = self._fps_to_ms(fps)

    def _set_mem_meter_fps(self, fps):
        self.ms_mem_meter = self._fps_to_ms(fps)

    # new setters
    def _set_ball_fps(self, fps):
        self.ms_ball = self._fps_to_ms(fps)

    def _set_stickman_fps(self, fps):
        self.ms_stickman = self._fps_to_ms(fps)

    def _set_gol_fps(self, fps):
        self.ms_gol = self._fps_to_ms(fps)

    def _set_clock_bars_fps(self, fps):
        self.ms_clock_bars = self._fps_to_ms(fps)

    # ---------- Existing fun modes (same logic as v7) ----------
    # (Implementations identical to v7; omitted comments for brevity)
    def _clock_text_start(self):
        self.stop_modes("text", "clock_text")
        if self.loop_clock_text:
            return
        self.loop_clock_text = True
        self._clock_text_tick()

    def _clock_text_stop(self):
        self.scheduler.cancel("clock_text")
        self.loop_clock_text = False

    def _clock_text_tick(self):
        if not self.loop_clock_text:
            return
        line = 0 if self.clock_line.get() == "0" else 1
        fmt = self.clock_fmt.get() or "%H:%M:%S"
        try:
            s = datetime.datetime.now().strftime(fmt)
        except ValueError:
            s = datetime.datetime.now().strftime("%H:%M:%S %d.%m.%Y")
        self.vfd.write_line(line, s)
        self.scheduler.schedule("clock_text", 1000, self._clock_text_tick)

    def _clock_sync_start(self):
        if self.loop_clock_sync:
            return
        self.loop_clock_sync = True
        self._clock_sync_tick()

    def _clock_sync_stop(self):
        self.scheduler.cancel("clock_sync")
        self.loop_clock_sync = False

    def _clock_sync_tick(self):
        if not self.loop_clock_sync:
            return
        self.vfd.clock_set(datetime.datetime.now())
        self.scheduler.schedule("clock_sync", 60_000, self._clock_sync_tick)

    def _vol_sweep_start(self):
        self.stop_modes("volume", "vol_sweep")
        if self.loop_vol_sweep:
            return
        self.loop_vol_sweep = True
        self._vol_sweep_tick(0, +1)

    def _vol_sweep_stop(self):
        self.scheduler.cancel("vol_sweep")
        self.loop_vol_sweep = False

    def _vol_sweep_tick(self, lvl, step):
        if not self.loop_vol_sweep:
            return
        self.vfd.set_volume_level(lvl)
        nxt = lvl + step
        if nxt > 8:
            nxt, step = 7, -1
        if nxt < 0:
            nxt, step = 1, +1
        self.scheduler.schedule(
            "vol_sweep", self.ms_vol_sweep, lambda: self._vol_sweep_tick(nxt, step)
        )

    def _wifi_scan_start(self):
        self.stop_modes("waves", "wifi_scan")
        if self.loop_wifi_scan:
            return
        self.loop_wifi_scan = True
        self._wifi_scan_tick(0)

    def _wifi_scan_stop(self):
        self.scheduler.cancel("wifi_scan")
        self.loop_wifi_scan = False
        self.vfd.set_wifi_level(0)

    def _wifi_scan_tick(self, state):
        if not self.loop_wifi_scan:
            return
        seq = [0, 1, 2, 3, 2, 1]
        self.vfd.set_wifi_level(seq[state % len(seq)])
        self.scheduler.schedule(
            "wifi_scan", self.ms_wifi_scan, lambda: self._wifi_scan_tick(state + 1)
        )

    def _icon_wave_start(self):
        self.stop_modes("icons", "icon_wave")
        if self.loop_icon_wave:
            return
        self.loop_icon_wave = True
        self._icon_wave_tick(0, +1)

    def _icon_wave_stop(self):
        self.scheduler.cancel("icon_wave")
        self.loop_icon_wave = False
        for sub in range(0x08):
            self.vfd.icon_brightness(sub, 0)

    def _icon_wave_tick(self, lvl, step):
        if not self.loop_icon_wave:
            return
        for sub in range(0x08):
            self.vfd.icon_brightness(sub, lvl)
        nxt = lvl + step
        if nxt > 4:
            nxt, step = 3, -1
        if nxt < 0:
            nxt, step = 1, +1
        self.scheduler.schedule(
            "icon_wave", self.ms_icon_wave, lambda: self._icon_wave_tick(nxt, step)
        )

    def _marquee_start(self):
        self.stop_modes("text", "marquee")
        if self.loop_marquee:
            return
        self.loop_marquee = True
        self._marquee_offset = 0
        self._marquee_tick()

    def _marquee_stop(self):
        self.scheduler.cancel("marquee")
        self.loop_marquee = False

    def _marquee_tick(self):
        if not self.loop_marquee:
            return
        line = 0 if self.marquee_line.get() == "0" else 1
        raw = self.marquee_text.get() or ""
        s = (" " * 16) + raw + (" " * 16)
        i = self._marquee_offset % (len(s) - 15)
        chunk = s[i : i + 16]
        self.vfd.write_line(line, chunk)
        self._marquee_offset += 1
        self.scheduler.schedule("marquee", self.ms_marquee, self._marquee_tick)

    def _cylon_start(self):
        self.stop_modes("volume", "cylon")
        if self.loop_cylon:
            return
        self.loop_cylon = True
        self._cylon_tick(0, +1)

    def _cylon_stop(self):
        self.scheduler.cancel("cylon")
        self.loop_cylon = False
        self.vfd.set_volume_level(0)

    def _cylon_tick(self, pos, step):
        if not self.loop_cylon:
            return
        self.vfd.set_volume_cursor(pos)
        nxt = pos + step
        if nxt > 6:
            nxt, step = 5, -1
        if nxt < 0:
            nxt, step = 1, +1
        self.scheduler.schedule(
            "cylon", self.ms_cylon, lambda: self._cylon_tick(nxt, step)
        )

    def _spin_start(self):
        self.stop_modes("matrix", "spin")
        if self.loop_spin:
            return
        self.loop_spin = True
        self._spin_state = 0
        self._spin_frames = [
            [0x00, 0x08, 0x08, 0x08, 0x7F, 0x08, 0x08, 0x08, 0x00],
            [0x00, 0x00, 0x00, 0x7F, 0x08, 0x7F, 0x00, 0x00, 0x00],
            [0x00, 0x10, 0x10, 0x10, 0x7F, 0x10, 0x10, 0x10, 0x00],
            [0x00, 0x00, 0x00, 0x7F, 0x08, 0x7F, 0x00, 0x00, 0x00],
        ]
        self._spin_tick()

    def _spin_stop(self):
        self.scheduler.cancel("spin")
        self.loop_spin = False
        self.vfd.mm_clear()

    def _spin_tick(self):
        if not self.loop_spin:
            return
        frame = self._spin_frames[self._spin_state % len(self._spin_frames)]
        self.vfd.mm_send_cols(frame)
        self._spin_state += 1
        self.scheduler.schedule("spin", self.ms_spin, self._spin_tick)

    def _twinkle_start(self):
        self.stop_modes("matrix", "twinkle")
        if self.loop_twinkle:
            return
        self.loop_twinkle = True
        self._twinkle_cols = [0] * 9
        self._twinkle_tick()

    def _twinkle_stop(self):
        self.scheduler.cancel("twinkle")
        self.loop_twinkle = False
        self.vfd.mm_clear()

    def _twinkle_tick(self):
        if not self.loop_twinkle:
            return
        cols = self._twinkle_cols[:]
        for _ in range(3):
            c = random.randint(0, 8)
            r = random.randint(0, 6)
            cols[c] ^= 1 << r
        self._twinkle_cols = [c & 0x7F for c in cols]
        self.vfd.mm_send_cols(self._twinkle_cols)
        self.scheduler.schedule("twinkle", self.ms_twinkle, self._twinkle_tick)

    def _icon_carousel_start(self):
        self.stop_modes("icons", "icon_carousel")
        if self.loop_icon_carousel:
            return
        self.loop_icon_carousel = True
        self._icon_carousel_idx = 0
        self._icon_carousel_tick()

    def _icon_carousel_stop(self):
        self.scheduler.cancel("icon_carousel")
        self.loop_icon_carousel = False
        for sub in range(0x08):
            self.vfd.icon_brightness(sub, 0)

    def _icon_carousel_tick(self):
        if not self.loop_icon_carousel:
            return
        i = self._icon_carousel_idx % 8
        for sub in range(0x08):
            self.vfd.icon_brightness(sub, 0)
        self.vfd.icon_brightness(i, 4)
        self._icon_carousel_idx += 1
        self.scheduler.schedule(
            "icon_carousel", self.ms_icon_carousel, self._icon_carousel_tick
        )

    def _icon_pulse_start(self):
        self.stop_modes("icons", "icon_pulse")
        if self.loop_icon_pulse:
            return
        self.loop_icon_pulse = True
        self._icon_pulse_phase = 0
        self._icon_pulse_tick()

    def _icon_pulse_stop(self):
        self.scheduler.cancel("icon_pulse")
        self.loop_icon_pulse = False
        for sub in range(0x08):
            self.vfd.icon_brightness(sub, 0)

    def _icon_pulse_tick(self):
        if not self.loop_icon_pulse:
            return
        for i in range(8):
            p = (self._icon_pulse_phase + i * 2) % 12
            lvl = p if p <= 6 else 12 - p
            self.vfd.icon_brightness(0x00 + i, lvl)
        self._icon_pulse_phase = (self._icon_pulse_phase + 1) % 12
        self.scheduler.schedule("icon_pulse", self.ms_icon_pulse, self._icon_pulse_tick)

    def _email_blink_start(self):
        if self.loop_email_blink:
            return
        self.loop_email_blink = True
        self._email_state = 0
        self._email_blink_tick()

    def _email_blink_stop(self):
        self.scheduler.cancel("email_blink")
        self.loop_email_blink = False
        self.vfd.set_email_white(False)
        self.vfd.set_email_red(False)

    def _email_blink_tick(self):
        if not self.loop_email_blink:
            return
        st = self._email_state % 4
        self.vfd.set_email_white(st in (1, 3))
        self.vfd.set_email_red(st in (2, 3))
        self._email_state += 1
        self.scheduler.schedule(
            "email_blink", self.ms_email_blink, self._email_blink_tick
        )

    def _record_blink_start(self):
        if self.loop_record_blink:
            return
        self.loop_record_blink = True
        self._rec_on = False
        self._record_blink_tick()

    def _record_blink_stop(self):
        self.scheduler.cancel("record_blink")
        self.loop_record_blink = False
        self.vfd.set_record(False)

    def _record_blink_tick(self):
        if not self.loop_record_blink:
            return
        self._rec_on = not self._rec_on
        self.vfd.set_record(self._rec_on)
        self.scheduler.schedule(
            "record_blink", self.ms_record_blink, self._record_blink_tick
        )

    def _text_bounce_start(self):
        self.stop_modes("text", "text_bounce")
        if self.loop_text_bounce:
            return
        self.loop_text_bounce = True
        self._bounce_dir = +1
        self._bounce_pos = 0
        self._text_bounce_tick()

    def _text_bounce_stop(self):
        self.scheduler.cancel("text_bounce")
        self.loop_text_bounce = False

    def _text_bounce_tick(self):
        if not self.loop_text_bounce:
            return
        line = 0 if self.bounce_line.get() == "0" else 1
        raw = (self.bounce_text.get() or " ").strip()
        s = raw[:16]
        width = 16
        n = max(0, width - len(s))
        chunk = (" " * self._bounce_pos) + s + (" " * (n - self._bounce_pos))
        self.vfd.write_line(line, chunk)
        if n > 0:
            self._bounce_pos += self._bounce_dir
            if self._bounce_pos >= n:
                self._bounce_pos, self._bounce_dir = n, -1
            if self._bounce_pos <= 0:
                self._bounce_pos, self._bounce_dir = 0, +1
        self.scheduler.schedule(
            "text_bounce", self.ms_text_bounce, self._text_bounce_tick
        )

    def _rain_start(self):
        self.stop_modes("matrix", "rain")
        if self.loop_mini_rain:
            return
        self.loop_mini_rain = True
        self._rain_drops = []
        self._rain_tick()

    def _rain_stop(self):
        self.scheduler.cancel("rain")
        self.loop_mini_rain = False
        self.vfd.mm_clear()
        self._rain_drops = []

    def _rain_tick(self):
        if not self.loop_mini_rain:
            return
        if random.random() < self._rain_p:
            self._rain_drops.append((0, random.randint(0, 8)))
        new = []
        for r, c in self._rain_drops:
            r2 = r + 1
            if r2 <= 6:
                new.append((r2, c))
        self._rain_drops = new
        cols = [0] * 9
        for r, c in self._rain_drops:
            cols[c] |= 1 << r
        self.vfd.mm_send_cols(cols)
        self.scheduler.schedule("rain", self.ms_mini_rain, self._rain_tick)

    def _snake_start(self):
        self.stop_modes("matrix", "snake")
        if self.loop_mini_snake:
            return
        self.loop_mini_snake = True
        self._snake_idx = 0
        self._snake_tick()

    def _snake_stop(self):
        self.scheduler.cancel("snake")
        self.loop_mini_snake = False
        self.vfd.mm_clear()

    def _snake_tick(self):
        if not self.loop_mini_snake:
            return
        head_idx = self._snake_idx
        tail_idx = max(0, head_idx - self._snake_len)
        segment = []
        for k in range(tail_idx, head_idx + 1):
            (r, c) = self._snake_path[k % len(self._snake_path)]
            segment.append((r, c))
        cols = [0] * 9
        for r, c in segment:
            cols[c] |= 1 << r
        self.vfd.mm_send_cols(cols)
        self._snake_idx += 1
        self.scheduler.schedule("snake", self.ms_mini_snake, self._snake_tick)

    # ---------- NEW v8 mini-matrix modes ----------
    # Bouncy ball
    def _ball_start(self):
        self.stop_modes("matrix", "ball")
        self._stop_all_mm()
        self.loop_ball = True
        self._ball_tick()

    def _ball_stop(self):
        self.scheduler.cancel("ball")
        self.loop_ball = False
        self.vfd.mm_clear()

    def _ball_tick(self):
        if not self.loop_ball:
            return
        r, c = self._ball_pos
        vr, vc = self._ball_vel
        r2, c2 = r + vr, c + vc
        if r2 < 0 or r2 > 6:
            vr = -vr
            r2 = r + vr
        if c2 < 0 or c2 > 8:
            vc = -vc
            c2 = c + vc
        self._ball_pos = [r2, c2]
        self._ball_vel = [vr, vc]
        cols = [0] * 9
        cols[c2] |= 1 << r2
        self.vfd.mm_send_cols(cols)
        self.scheduler.schedule("ball", self.ms_ball, self._ball_tick)

    # Stickman run (scroll frames across)
    def _stickman_start(self):
        self.stop_modes("matrix", "stickman")
        self._stop_all_mm()
        self.loop_stickman = True
        self._stick_col = 9
        self._stick_idx = 0
        self._stickman_tick()

    def _stickman_stop(self):
        self.scheduler.cancel("stickman")
        self.loop_stickman = False
        self.vfd.mm_clear()

    def _stickman_tick(self):
        if not self.loop_stickman:
            return
        frame = self._stick_frames[
            self._stick_idx % len(self._stick_frames)
        ]  # 9-wide frame
        # slide from right to left
        self._stick_col -= 1
        cols = [0] * 9
        for i in range(9):
            src = i - (9 - self._stick_col)
            if 0 <= src < 9:
                cols[i] = frame[src]
        self.vfd.mm_send_cols(cols)
        if self._stick_col <= 0:
            self._stick_col = 9
            self._stick_idx += 1
        self.scheduler.schedule("stickman", self.ms_stickman, self._stickman_tick)

    # Game of Life
    def _gol_start(self):
        self.stop_modes("matrix", "gol")
        self._stop_all_mm()
        self.loop_gol = True
        self._gol_tick()

    def _gol_stop(self):
        self.scheduler.cancel("gol")
        self.loop_gol = False
        self.vfd.mm_clear()

    def _gol_randomize(self):
        self._gol_grid = self._rand_grid()

    def _gol_tick(self):
        if not self.loop_gol:
            return
        cols = [0] * 9
        for r in range(7):
            for c in range(9):
                if self._gol_grid[r][c]:
                    cols[c] |= 1 << r
        self.vfd.mm_send_cols(cols)
        self._gol_grid = self._gol_step(self._gol_grid)
        self.scheduler.schedule("gol", self.ms_gol, self._gol_tick)

    # Clock bars (H/M/S bar heights across 3+3+3 columns)
    def _clock_bars_start(self):
        self.stop_modes("matrix", "clock_bars")
        self._stop_all_mm()
        self.loop_clock_bars = True
        self._clock_bars_tick()

    def _clock_bars_stop(self):
        self.scheduler.cancel("clock_bars")
        self.loop_clock_bars = False
        self.vfd.mm_clear()

    def _clock_bars_tick(self):
        if not self.loop_clock_bars:
            return
        now = datetime.datetime.now()
        H, M, S = now.hour, now.minute, now.second

        def bars(val, maxval):
            h = round((val / maxval) * 7)
            col = 0
            for i in range(h):
                col |= 1 << i
            return [col] * 3

        cols = bars(H, 23) + bars(M, 59) + bars(S, 59)
        self.vfd.mm_send_cols(cols[:9])
        self.scheduler.schedule("clock_bars", self.ms_clock_bars, self._clock_bars_tick)

    # ---------- Playable Snake Game ----------
    def _snake_game_start(self):
        self.stop_modes("text", "snake_game")
        self.stop_modes("matrix", "snake_game")
        self._stop_all_mm()
        self.loop_snake_game = True
        self._g_paused = False
        self._snake_game_reset()
        self._snake_game_tick()

    def _snake_game_toggle_pause(self):
        if not self.loop_snake_game:
            return
        self._g_paused = not self._g_paused
        self._status_text("Paused" if self._g_paused else "Running")

    def _snake_game_reset(self):
        self._g_snake = [(3, 2), (3, 1), (3, 0)]
        self._g_dir = (0, 1)
        self._g_pending = (0, 1)
        self._g_food = self._rand_food(self._g_snake)
        self._g_score = 0
        self._show_snake_score()
        self.vfd.mm_clear()

    def _set_snake_game_fps(self, fps):
        self.ms_snake_game = self._fps_to_ms(fps)

    def _snake_key(self, dr, dc, external=False):
        if not external and isinstance(
            self.focus_get(), (tk.Entry, ttk.Entry, tk.Text, ttk.Combobox, tk.Spinbox)
        ):
            return
        if "game_plugin" in self.scheduler.jobs:
            self.game_plugin_direction = (dr, dc)
            return
        if "arcade" in self.scheduler.jobs:
            self.arcade.input(dr, dc)
            return
        if not self.loop_snake_game or self._g_paused:
            return
        pr, pc = self._g_dir
        if (dr, dc) == (-pr, -pc):
            return
        self._g_pending = (dr, dc)

    def _snake_game_tick(self):
        if not self.loop_snake_game:
            return
        if not self._g_paused:
            self._g_dir = self._g_pending
            result = snake_move(self._g_snake, self._g_dir, self._g_food)
            if result is None:
                self._status_text("Game Over!")
                self.loop_snake_game = False
                return
            self._g_snake, ate = result
            if ate:
                self._g_score += 1
                self._g_food = self._rand_food(self._g_snake)
                self._show_snake_score()
            points = self._g_snake + ([self._g_food] if self._g_food else [])
            self.vfd.mm_send_cols(points_frame(points))
            if self._g_food is None:
                self.loop_snake_game = False
                self._status_text("Board cleared!")
                return
        self.scheduler.schedule("snake_game", self.ms_snake_game, self._snake_game_tick)

    def _show_snake_score(self):
        self.snake_score_lbl.config(text=f"Score: {self._g_score}")
        self.vfd.write_line(0, f"SNAKE SCORE:{self._g_score:2d}")
        self.vfd.write_line(1, "Arrows / D-pad")

    def _status_text(self, s):
        self.vfd.write_line(1, s)

    # ---------- Utility (MM stop & helpers) ----------
    def _stop_all_mm(self, clear=True):
        self.stop_modes("matrix")
        if clear:
            self.vfd.mm_clear()

    def _rand_grid(self):
        return [
            [1 if random.random() < 0.3 else 0 for _ in range(9)] for __ in range(7)
        ]

    def _gol_step(self, g):
        out = [[0] * 9 for _ in range(7)]
        for r in range(7):
            for c in range(9):
                n = 0
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        rr, cc = r + dr, c + dc
                        if 0 <= rr < 7 and 0 <= cc < 9 and g[rr][cc]:
                            n += 1
                if g[r][c] and (n == 2 or n == 3) or (not g[r][c]) and (n == 3):
                    out[r][c] = 1
        return out

    def _rand_food(self, snake):
        free = [(r, c) for r in range(7) for c in range(9) if (r, c) not in snake]
        return random.choice(free) if free else None

    def _build_stickman_frames(self):
        # 4 frames; each 9 columns; bit0 = top row
        # Simple 3-wide stickman centered; rest columns zero.
        frames = []

        # helper to place a 3-col sprite at center (cols 3..5)
        def center3(cols3):
            cols = [0] * 9
            cols[3:6] = cols3
            return cols

        # Frame A (standing)
        A = center3(
            [
                0b0010000,  # head (row 3)
                0b0111000,  # torso block-ish
                0b0010000,
            ]
        )
        # arms/legs sprinkled around via extra bits:
        A[2] |= 0b0001000  # left arm up
        A[6] |= 0b0100000  # right leg
        frames.append(A)

        # Frame B (left step)
        B = center3(
            [
                0b0010000,
                0b0111000,
                0b0010000,
            ]
        )
        B[2] |= 0b0011000  # arms
        B[5] |= 0b0100000  # leg
        frames.append(B)

        # Frame C (right step)
        C = center3(
            [
                0b0010000,
                0b0111000,
                0b0010000,
            ]
        )
        C[4] |= 0b0001000
        C[6] |= 0b0010000
        frames.append(C)

        # Frame D (both out)
        D = center3(
            [
                0b0010000,
                0b0111000,
                0b0010000,
            ]
        )
        D[2] |= 0b0100000
        D[4] |= 0b0001000
        frames.append(D)
        return frames

    # ---------- System meters (psutil) ----------
    def _net_meter_start(self):
        self.stop_modes("waves", "net_meter")
        if not HAVE_PSUTIL:
            messagebox.showwarning("psutil", "Install psutil: pip install psutil")
            return
        if self.loop_net_meter:
            return
        self.loop_net_meter = True
        io = psutil.net_io_counters()
        self._net_prev_bytes = io.bytes_recv + io.bytes_sent
        self._net_prev_t = time.monotonic()
        self._net_meter_tick()

    def _net_meter_stop(self):
        self.scheduler.cancel("net_meter")
        self.loop_net_meter = False
        self.vfd.set_wifi_level(0)

    def _net_meter_tick(self):
        if not self.loop_net_meter:
            return
        io = psutil.net_io_counters()
        now = time.monotonic()
        cur = io.bytes_recv + io.bytes_sent
        dt = max(1e-3, now - self._net_prev_t)
        bps = (cur - self._net_prev_bytes) * 8.0 / dt  # bits per second

        # map to 0..3 (conservative thresholds; tweak if you want)
        if bps < 64_000:
            lvl = 0
        elif bps < 512_000:
            lvl = 1
        elif bps < 5_000_000:
            lvl = 2
        else:
            lvl = 3

        self.vfd.set_wifi_level(lvl)
        self._net_prev_bytes = cur
        self._net_prev_t = now
        self.scheduler.schedule("net_meter", self.ms_net_meter, self._net_meter_tick)

    def _disk_meter_start(self):
        self.stop_modes("icons", "disk_meter")
        if not HAVE_PSUTIL:
            messagebox.showwarning("psutil", "Install psutil: pip install psutil")
            return
        if self.loop_disk_meter:
            return
        self.loop_disk_meter = True
        dio = psutil.disk_io_counters()
        self._disk_prev = dio.read_bytes + dio.write_bytes
        self._disk_prev_t = time.monotonic()
        self._disk_meter_tick()

    def _disk_meter_stop(self):
        self.scheduler.cancel("disk_meter")
        self.loop_disk_meter = False
        # HDD icon brightness → 0
        self.vfd.icon_brightness(0x00, 0)

    def _disk_meter_tick(self):
        if not self.loop_disk_meter:
            return
        dio = psutil.disk_io_counters()
        now = time.monotonic()
        cur = dio.read_bytes + dio.write_bytes
        dt = max(1e-3, now - self._disk_prev_t)
        Bps = (cur - self._disk_prev) / dt  # bytes/s

        # map activity to brightness 0..6
        if Bps < 64_000:
            lvl = 0
        elif Bps < 256_000:
            lvl = 1
        elif Bps < 1_000_000:
            lvl = 2
        elif Bps < 4_000_000:
            lvl = 3
        elif Bps < 16_000_000:
            lvl = 4
        elif Bps < 64_000_000:
            lvl = 5
        else:
            lvl = 6

        self.vfd.icon_brightness(0x00, lvl)  # HDD brightness
        self._disk_prev = cur
        self._disk_prev_t = now
        self.scheduler.schedule("disk_meter", self.ms_disk_meter, self._disk_meter_tick)

    def _mem_meter_start(self):
        self.stop_modes("icons", "mem_meter")
        if not HAVE_PSUTIL:
            messagebox.showwarning("psutil", "Install psutil: pip install psutil")
            return
        if self.loop_mem_meter:
            return
        self.loop_mem_meter = True
        self._mem_meter_tick()

    def _mem_meter_stop(self):
        self.scheduler.cancel("mem_meter")
        self.loop_mem_meter = False
        # USB icon brightness → 0
        self.vfd.icon_brightness(0x03, 0)

    def _mem_meter_tick(self):
        if not self.loop_mem_meter:
            return
        vm = psutil.virtual_memory()
        # map 0..100% → 0..6
        lvl = max(0, min(4, round(vm.percent / 100.0 * 4)))
        self.vfd.icon_brightness(0x03, lvl)  # USB brightness used as "RAM" meter
        self.scheduler.schedule("mem_meter", self.ms_mem_meter, self._mem_meter_tick)

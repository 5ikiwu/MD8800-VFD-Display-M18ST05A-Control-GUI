"""Display state and high-level compatibility commands."""

import time
from dataclasses import dataclass, field

from .protocol import (
    RESET,
    TEXT_WIDTH,
    clock_packet,
    matrix_packet,
    oriented_columns,
    packet,
    text_bytes,
)
from .transport import Profile, SerialWorker


@dataclass
class DisplayState:
    lines: list[bytes] = field(default_factory=lambda: [b" " * TEXT_WIDTH] * 2)
    icons: dict[int, int] = field(default_factory=dict)
    animations: dict[int, int] = field(default_factory=dict)
    columns: tuple[int, ...] = (0,) * 9
    brightness: int = 5
    visible: bool = True
    mode: int = 0x20
    cursor: int = 0
    clock_format: int = 1
    clock_position: int = 3
    clock_visible: bool = False
    clock_value: object = None
    clock_set_at: float = 0.0

    def write(self, data):
        self.clock_visible = False
        if self.mode != 0x20:
            row = self.mode - 0x21
            for value in data:
                ch = bytes((value,))
                line = self.lines[row]
                if self.cursor >= TEXT_WIDTH:
                    self.lines[row] = line[1:] + ch
                else:
                    self.lines[row] = line[: self.cursor] + ch + line[self.cursor + 1 :]
                    self.cursor += 1
            return
        for value in data:
            if self.cursor == 2 * TEXT_WIDTH:
                self.lines[:] = [b" " * TEXT_WIDTH] * 2
                self.cursor = 0
            row, col = divmod(self.cursor, TEXT_WIDTH)
            previous = self.lines[row]
            self.lines[row] = previous[:col] + bytes((value,)) + previous[col + 1 :]
            self.cursor += 1

    def restore(self, flip_x=False, flip_y=False):
        parts = [
            packet(0x40, self.brightness),
            matrix_packet(oriented_columns(self.columns, flip_x, flip_y)),
        ]
        parts.extend(packet(0x30, sub, level) for sub, level in self.icons.items())
        parts.extend(packet(code, rate) for code, rate in self.animations.items())
        for row, line in enumerate(self.lines):
            parts.extend((packet(0x21 + row), packet(0x51), line))
        parts.extend(
            (
                packet(self.mode),
                packet(0x51),
                packet(self.clock_format),
                packet(self.clock_position),
                packet(0x52 if self.visible else 0x53),
            )
        )
        if self.clock_value is not None:
            parts.append(clock_packet(self.current_clock()))
        if self.clock_visible:
            parts.append(packet(0x05))
        return b"".join(parts)

    def current_clock(self):
        if self.clock_value is None:
            return None
        from datetime import timedelta

        return self.clock_value + timedelta(
            seconds=time.monotonic() - self.clock_set_at
        )


class VFD:
    def __init__(self, worker=None):
        self.worker = worker or SerialWorker()
        self.state = DisplayState()
        self.encoding = "romanian"
        self.preview = lambda: None
        self.cache_valid = True
        self.preview_override = None
        self.preview_notice = ""
        self.orientation = (False, False)

    def open(self, port, stop_bits=2, reconnect=True):
        self.preview_override = None
        self.worker.snapshot(self.state.restore(*self.orientation))
        self.worker.connect(Profile(port, stop_bits, reconnect))

    def close(self):
        self.worker.disconnect()

    def _output(self, data, note="", key=None):
        self.preview_override = None
        self.worker.snapshot(self.state.restore(*self.orientation))
        self.preview()
        return self.worker.send(data, note, key)

    def send(self, data, note="RAW"):
        # Arbitrary bytes can change unmodelled device state.
        self.preview_notice = ""
        accepted = self.worker.send(data, note, require_online=True)
        if accepted:
            profile = self.worker.profile
            if profile and profile.port == "Simulator":
                from .emulator import interpret

                try:
                    self.preview_override = interpret(
                        self.preview_override or self.state, data
                    )
                    self.preview()
                except ValueError as exc:
                    self.preview_notice = str(exc)
            else:
                self.cache_valid = False
        return accepted

    def ESC(self, code, *parameters, note=""):
        return self.send(packet(code, *parameters), note or f"ESC {code:02X}")

    def RESET(self):
        self.state = DisplayState()
        self.cache_valid = True
        self._output(RESET, "reset")

    def _mode(self, code):
        self.state.mode = code
        self.state.cursor = 0
        self._output(packet(code), "text mode")

    def mode_2line(self):
        self._mode(0x20)

    def mode_line1(self):
        self._mode(0x21)

    def mode_line2(self):
        self._mode(0x22)

    def soft_clear(self):
        self.state.lines[:] = [b" " * TEXT_WIDTH] * 2
        self.state.clock_visible = False
        self.state.cursor = 0
        self._output(packet(0x50), "soft clear")

    def pos1(self):
        self.state.cursor = 0
        self._output(packet(0x51), "cursor home")

    def _visible(self, enabled):
        self.state.visible = enabled
        self._output(packet(0x52 if enabled else 0x53), "display power", "power")

    def display_on(self):
        self._visible(True)

    def display_off(self):
        self._visible(False)

    def demo_rain(self):
        self.ESC(0x54, note="hardware demo")

    def bars_vert(self):
        self.ESC(0xF0, note="vertical test bars")

    def bars_horiz(self):
        self.ESC(0xF1, note="horizontal test bars")

    def prod_version(self):
        self.ESC(0xF5, note="product/version")

    def set_brightness(self, level):
        level = max(0, min(5, int(level)))
        self.state.brightness = level
        self._output(packet(0x40, level), "brightness", "brightness")

    def write_text(self, text):
        data = text_bytes(text, self.encoding)
        if len(data) > 1024:
            raise ValueError("Text is limited to 1024 encoded bytes")
        self.state.write(data)
        self._output(data, "text")

    def write_line(self, row, text):
        self.write_line_bytes(
            row, text_bytes(text, self.encoding)[:TEXT_WIDTH].ljust(TEXT_WIDTH)
        )

    def write_line_bytes(self, row, data):
        if row not in (0, 1) or len(data) != TEXT_WIDTH:
            raise ValueError("Select line 1 or 2 and supply exactly sixteen bytes")
        if any(value < 32 or value == 127 for value in data):
            raise ValueError("Control bytes belong in the raw console")
        if (
            self.state.lines[row] == data
            and self.cache_valid
            and not self.state.clock_visible
        ):
            return
        mode = 0x21 + row
        current = self.state.mode
        self.state.cursor = 0
        self.state.lines[row] = data
        self.state.clock_visible = False
        self._output(
            packet(mode) + packet(0x51) + data + packet(current),
            f"line {row + 1}",
            ("line", row),
        )

    def _clock(self, code, attribute, value):
        setattr(self.state, attribute, value)
        self._output(packet(code), "clock mode")

    def clock_24h(self):
        self._clock(1, "clock_format", 1)

    def clock_12h(self):
        self._clock(2, "clock_format", 2)

    def clock_stop(self):
        self._clock(3, "clock_position", 3)

    def clock_move(self):
        self._clock(4, "clock_position", 4)

    def clock_show(self):
        self._clock(5, "clock_visible", True)

    def clock_set(self, now):
        self.state.clock_value = now
        self.state.clock_set_at = time.monotonic()
        self._output(clock_packet(now), "clock set", "clock")

    def _icons(self, values, key=None):
        changes = {
            sub: level
            for sub, level in values.items()
            if not self.cache_valid or self.state.icons.get(sub) != level
        }
        if changes:
            self.state.icons.update(changes)
            self._output(
                b"".join(packet(0x30, sub, level) for sub, level in changes.items()),
                "icons",
                key,
            )

    def icon_brightness(self, sub, level):
        if sub not in range(8):
            raise ValueError("Only source and media icons support brightness")
        self._icons({sub: max(0, min(4, int(level)))}, ("icon", sub))

    def icon_bool(self, sub, on):
        self._icons({sub: int(bool(on))}, ("icon", sub))

    def set_record(self, on):
        self.icon_bool(8, on)

    def set_email_white(self, on):
        self.icon_bool(9, on)

    def set_email_red(self, on):
        self.icon_bool(10, on)

    def set_speaker_mode(self, mode):
        self._icons({0x13: int(mode == 2), 0x14: int(mode == 1)})

    def set_volume_level(self, level):
        values = {0x0B + i: int(i < level) for i in range(7)}
        values[0x12] = int(level >= 8)
        self._icons(values)

    def set_volume_cursor(self, position):
        self._icons({0x0B + i: int(i == position) for i in range(8)})

    def set_wifi_level(self, level):
        self._icons({0x15 + i: int(i < level) for i in range(3)})

    def set_box(self, which, on):
        self.icon_bool(0x18 + which, on)

    def native_animation(self, code, rate):
        if code not in (0x32, 0x33, 0x34) or rate not in range(5):
            raise ValueError("Native animation requires ESC 32–34 and rate 0–4")
        targets = {0x32: {2: 3}, 0x33: {8: 3}, 0x34: {21: 3, 22: 3, 23: 3}}
        if rate:
            self._icons(targets[code])
            self.state.animations[code] = rate
        else:
            self.state.animations.pop(code, None)
        self._output(packet(code, rate), "native animation", ("native", code))

    def set_orientation(self, flip_x, flip_y):
        self.orientation = bool(flip_x), bool(flip_y)
        data = matrix_packet(oriented_columns(self.state.columns, *self.orientation))
        self._output(data, "matrix orientation", "matrix")

    def mm_send_cols(self, columns):
        columns = tuple(columns)
        matrix_packet(columns)  # Validate the canonical buffer before transforming it.
        data = matrix_packet(oriented_columns(columns, *self.orientation))
        if self.cache_valid and columns == self.state.columns:
            return
        self.state.columns = columns
        self._output(data, "matrix", "matrix")

    def mm_clear(self):
        self.mm_send_cols((0,) * 9)

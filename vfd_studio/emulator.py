"""Interpret documented packets for the offline preview."""

import time
from copy import deepcopy
from datetime import datetime

from .device import DisplayState

LENGTHS = {0x00: 6, 0x30: 2, 0x31: 9, 0x32: 1, 0x33: 1, 0x34: 1, 0x40: 1}
SIMPLE = {1, 2, 3, 4, 5, 0x20, 0x21, 0x22, 0x50, 0x51, 0x52, 0x53, 0xF5}


def interpret(state, data):
    """Return a new state only when the complete stream has modeled semantics."""
    state = deepcopy(state)
    index = 0
    while index < len(data):
        value = data[index]
        index += 1
        if value == 0x1F:
            state = DisplayState()
        elif value == 0x1B:
            if index == len(data):
                raise ValueError("Incomplete ESC command")
            code = data[index]
            count = LENGTHS.get(code, 0)
            end = index + 1 + count
            if end > len(data):
                raise ValueError("Incomplete ESC parameters")
            if code not in LENGTHS and code not in SIMPLE:
                raise ValueError(f"ESC {code:02X} has no simulator model")
            update(state, code, data[index + 1 : end])
            index = end
        elif value >= 32 and value != 127:
            state.write(bytes((value,)))
        else:
            raise ValueError(f"Unsupported text control {value:02X}")
    return state


def update(state, code, params):
    if code == 0:
        if any((value >> 4) > 9 or (value & 15) > 9 for value in params):
            raise ValueError("Invalid packed BCD")
        minute, hour, day, month, century, year = (
            (v >> 4) * 10 + (v & 15) for v in params
        )
        state.clock_value = datetime(100 * century + year, month, day, hour, minute)
        state.clock_set_at = time.monotonic()
    elif code in (1, 2):
        state.clock_format = code
    elif code in (3, 4):
        state.clock_position = code
    elif code == 5:
        state.clock_visible = True
    elif code in (0x20, 0x21, 0x22):
        state.mode, state.cursor = code, 0
    elif code == 0x30:
        sub, level = params
        if sub not in range(29):
            raise ValueError("Indicator is outside the simulator model")
        state.icons[sub] = min(level, 4 if sub < 8 else 1)
    elif code == 0x31:
        state.columns = tuple(value & 127 for value in reversed(params))
    elif code in (0x32, 0x33, 0x34):
        if params[0]:
            state.animations[code] = params[0]
        else:
            state.animations.pop(code, None)
    elif code == 0x40:
        state.brightness = min(5, params[0])
    elif code == 0x50:
        state.lines[:] = [b" " * 16] * 2
        state.cursor = 0
        state.clock_visible = False
    elif code == 0x51:
        state.cursor = 0
    elif code in (0x52, 0x53):
        state.visible = code == 0x52
    else:
        state.lines[:] = [b"SG-1788 ver 1.0 ", b" " * 16]
        state.cursor = 0

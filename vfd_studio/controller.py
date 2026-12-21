"""Optional D-pad input from Windows XInput controllers."""

import ctypes
from ctypes import wintypes


class Gamepad(ctypes.Structure):
    _fields_ = [
        ("buttons", wintypes.WORD),
        ("left_trigger", ctypes.c_ubyte),
        ("right_trigger", ctypes.c_ubyte),
        ("left_x", ctypes.c_short),
        ("left_y", ctypes.c_short),
        ("right_x", ctypes.c_short),
        ("right_y", ctypes.c_short),
    ]


class State(ctypes.Structure):
    _fields_ = [("packet", wintypes.DWORD), ("gamepad", Gamepad)]


class Controller:
    def __init__(self):
        dll = ctypes.WinDLL("xinput1_4.dll")
        self.get_state = dll.XInputGetState
        self.get_state.argtypes = [wintypes.DWORD, ctypes.POINTER(State)]
        self.get_state.restype = wintypes.DWORD

    def direction(self):
        state = State()
        if self.get_state(0, ctypes.byref(state)):
            return None
        for bit, direction in ((1, (-1, 0)), (2, (1, 0)), (4, (0, -1)), (8, (0, 1))):
            if state.gamepad.buttons & bit:
                return direction
        return None

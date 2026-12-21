"""Opt-in Windows desktop shell integration."""

import subprocess
import sys
from pathlib import Path
from queue import Empty, Queue

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ENTRY = "MD8800 VFD Studio"


def startup_enabled():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, ENTRY)
    except FileNotFoundError:
        return False
    return True


def set_startup(enabled, entry_script):
    import winreg

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE
    ) as key:
        if enabled:
            executable = Path(sys.executable)
            args = [str(executable)]
            if not getattr(sys, "frozen", False):
                pythonw = executable.with_name("pythonw.exe")
                args = [
                    str(pythonw if pythonw.exists() else executable),
                    str(entry_script),
                ]
            winreg.SetValueEx(
                key, ENTRY, 0, winreg.REG_SZ, subprocess.list2cmdline(args)
            )
        else:
            try:
                winreg.DeleteValue(key, ENTRY)
            except FileNotFoundError:
                pass


class Tray:
    def __init__(self):
        import pystray
        from PIL import Image, ImageDraw

        image = Image.new("RGB", (64, 64), "#0c181d")
        draw = ImageDraw.Draw(image)
        for col, value in enumerate((0x14, 0x14, 0x22, 0x41, 0x22, 0x14, 0x14)):
            for row in range(7):
                if value & (1 << row):
                    x, y = 5 + col * 8, 5 + row * 8
                    draw.rectangle((x, y, x + 5, y + 5), fill="#a3ffe2")
        self.tasks = Queue()
        self.icon = pystray.Icon(
            "md8800-vfd-studio",
            image,
            ENTRY,
            pystray.Menu(
                pystray.MenuItem("Show Studio", self._show, default=True),
                pystray.MenuItem("Exit", self._exit),
            ),
        )
        self.icon.run_detached()

    def _show(self, _icon, _item):
        self.tasks.put("show")

    def _exit(self, _icon, _item):
        self.tasks.put("exit")

    def next_action(self):
        try:
            return self.tasks.get_nowait()
        except Empty:
            return None

    def close(self):
        self.icon.stop()

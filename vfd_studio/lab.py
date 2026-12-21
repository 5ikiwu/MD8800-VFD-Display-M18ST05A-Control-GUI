"""Known commands and hard limits for interactive hardware experiments."""

from .protocol import parse_hex

COMMANDS = (
    ("00", "6 packed BCD bytes", "Set clock", "Referenced"),
    ("01–05", "None", "Clock format, position and show", "Referenced"),
    ("20–22", "None", "Two lines, line 1 or line 2", "Referenced"),
    ("30", "Icon ID, level", "Set physical indicator", "Referenced"),
    ("31", "9 columns, right to left", "Write 9×7 framebuffer", "Referenced"),
    ("32", "1–4, 0 off on B", "CD rotation", "Referenced"),
    ("33", "1–4, 0 off on B", "Recording blink", "Referenced"),
    ("34", "03 on example, 00 off on B", "Red wave animation", "Inferred range"),
    ("40", "Level 0–5", "Global brightness", "Referenced"),
    ("50–53", "None", "Clear, home, show or hide text", "Referenced"),
    ("54", "None", "Demo, reset to exit", "Referenced"),
    ("55", "Unknown", "Unidentified command", "Unknown"),
    ("F0/F1", "None", "Fixed character test bars; reset to exit", "Referenced"),
    ("F5", "None", "Product/version display", "Referenced"),
)

MAX_PACKETS = 32
MAX_PACKET_BYTES = 64
MIN_INTERVAL_MS = 300


def sequence(text):
    packets = [parse_hex(line.partition("#")[0]) for line in text.splitlines()]
    packets = [data for data in packets if data]
    if not 1 <= len(packets) <= MAX_PACKETS:
        raise ValueError("Enter 1–32 packet lines")
    if any(len(data) > MAX_PACKET_BYTES for data in packets):
        raise ValueError("Each packet may contain up to 64 bytes")
    return packets


def documentation():
    rows = [
        "# MD8800 protocol observations",
        "",
        "| ESC hex | Parameters | Behavior | Evidence |",
        "|---|---|---|---|",
    ]
    rows.extend("| " + " | ".join(command) + " |" for command in COMMANDS)
    return "\n".join(rows) + "\n"

"""Character encoding and packet builders for the MD8800 serial protocol."""

import unicodedata

ESC = b"\x1b"
RESET = b"\x1f"
WIDTH, HEIGHT, TEXT_WIDTH = 9, 7, 16


def hexstr(data):
    return data.hex(" ").upper()


def parse_hex(text):
    return bytes.fromhex(text.replace(",", " ").replace(";", " "))


def packet(code, *parameters):
    return ESC + bytes((code, *parameters))


def bcd(value):
    tens, units = divmod(value, 10)
    if not 0 <= tens <= 9:
        raise ValueError("Packed BCD requires a value from 0 to 99")
    return (tens << 4) | units


def clock_packet(now):
    fields = now.minute, now.hour, now.day, now.month, *divmod(now.year, 100)
    return packet(0x00, *(bcd(field) for field in fields))


def matrix_packet(columns):
    columns = bytes(columns)
    if len(columns) != WIDTH or any(value >= 128 for value in columns):
        raise ValueError("Matrix requires nine 7-bit columns")
    return packet(0x31, *reversed(columns))


def oriented_columns(columns, flip_x=False, flip_y=False):
    if flip_x:
        columns = tuple(reversed(columns))
    if flip_y:
        columns = tuple(
            sum((value >> row & 1) << (HEIGHT - 1 - row) for row in range(HEIGHT))
            for value in columns
        )
    return columns


def text_bytes(text, encoding="romanian"):
    """Keep control bytes out of ordinary text. The ROM layout is board-specific."""
    if encoding == "romanian":
        text = "".join(
            c
            for c in unicodedata.normalize("NFKD", text)
            if not unicodedata.combining(c)
        )
        encoding = "ascii"
    data = text.encode(encoding, errors="replace")
    return bytes(value if value >= 32 and value != 127 else 32 for value in data)


def points_frame(points):
    columns = [0] * WIDTH
    for row, col in points:
        if 0 <= row < HEIGHT and 0 <= col < WIDTH:
            columns[col] |= 1 << row
    return tuple(columns)

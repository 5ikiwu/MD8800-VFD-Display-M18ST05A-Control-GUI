"""Portable scenes and 1-bit artwork for the 9×7 display."""

import json
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from .protocol import matrix_packet, points_frame

MAX_FRAMES = 500


@dataclass(frozen=True)
class Frame:
    columns: tuple[int, ...]
    duration_ms: int = 120

    def __post_init__(self):
        matrix_packet(self.columns)
        if type(self.duration_ms) is not int or not 25 <= self.duration_ms <= 60000:
            raise ValueError("Frame duration must be 25–60000 ms")


def image_frames(path, threshold=96):
    from PIL import Image, ImageOps, ImageSequence

    frames = []
    with Image.open(path) as image:
        if image.width * image.height > 4_000_000:
            raise ValueError("Image dimensions exceed four megapixels")
        for frame in islice(ImageSequence.Iterator(image), MAX_FRAMES + 1):
            if len(frames) == MAX_FRAMES:
                raise ValueError("An animation can contain at most 500 frames")
            rgba = frame.convert("RGBA")
            background = Image.new("RGBA", rgba.size, "black")
            background.alpha_composite(rgba)
            bitmap = ImageOps.pad(background.convert("L"), (9, 7), color=0)
            pixels = (
                (r, c)
                for r in range(7)
                for c in range(9)
                if bitmap.getpixel((c, r)) >= threshold
            )
            duration = max(25, min(60000, int(frame.info.get("duration", 120))))
            frames.append(Frame(points_frame(pixels), duration))
    return frames


def transform(columns, operation):
    points = []
    for c, value in enumerate(columns):
        for r in range(7):
            if not (value & (1 << r)):
                continue
            if operation == "Mirror":
                points.append((r, 8 - c))
            elif operation == "Rotate":
                points.append((c - 1, 7 - r))
            elif operation == "Scale 2×":
                points.extend(
                    (3 + (r - 3) * 2 + dr, 4 + (c - 4) * 2 + dc)
                    for dr in (0, 1)
                    for dc in (0, 1)
                )
            else:
                raise ValueError("Unknown sprite transform")
    return points_frame(points)


def save_scene(path, frames):
    payload = {
        "version": 1,
        "frames": [[list(f.columns), f.duration_ms] for f in frames],
    }
    Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_scene(path):
    with open(path, encoding="utf-8") as file:
        raw = file.read(160_001)
    if len(raw) > 160_000:
        raise ValueError("Scene file exceeds 160 KB")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("Unsupported scene format")
    frames = data.get("frames")
    if not isinstance(frames, list) or not 0 < len(frames) <= MAX_FRAMES:
        raise ValueError("A scene needs 1–500 frames")
    if any(
        not isinstance(f, list) or len(f) != 2 or not isinstance(f[0], list)
        for f in frames
    ):
        raise ValueError("Invalid scene frame")
    return [Frame(tuple(columns), delay) for columns, delay in frames]

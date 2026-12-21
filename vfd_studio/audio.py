"""Low-latency, overlapping stereo analysis for the 9×7 VFD."""

from collections import deque
from dataclasses import dataclass
from itertools import pairwise
from math import exp, sqrt
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic

from .protocol import HEIGHT, WIDTH, points_frame

RATE = 48000
SAMPLES = 2048
HOP = 768
BAND_EDGES = (1, 3, 5, 9, 17, 33, 65, 130, 260, 1025)
MODES = (
    "Spectrum",
    "Spectrum + peaks",
    "Waterfall",
    "Oscilloscope",
    "Stereo waveform",
    "Stereo VU",
    "Stereo phase",
    "Beat pulse",
)
FRAME_RATES = (20, 30, 45, 60)


def bar(height):
    return ((1 << height) - 1) << (HEIGHT - height)


def scope_rows(samples, depth, offset=0):
    """Connect successive points vertically so steep wave edges stay visible."""
    rows = [
        offset + round((1 - min(1.0, max(-1.0, value))) * (depth - 1) / 2)
        for value in samples
    ]
    return points_frame(
        (row, col)
        for col, (a, b) in enumerate(zip([rows[0], *rows], rows))
        for row in range(min(a, b), max(a, b) + 1)
    )


def stereo_meter(left, right):
    left_level = min(21, round(sqrt(min(1.0, left)) * 30))
    right_level = min(21, round(sqrt(min(1.0, right)) * 30))
    left_cols = [bar(min(7, max(0, left_level - i * 7))) for i in range(3)]
    right_cols = [bar(min(7, max(0, right_level - i * 7))) for i in range(3)]
    return (0, *reversed(left_cols), 0x7F, *right_cols, 0)


def pulse_frame(age):
    if age < 0 or age >= 0.24:
        return (0,) * WIDTH
    radius = min(3, int(age / 0.06))
    return points_frame(
        (3 + y, 4 + x)
        for y in range(-radius, radius + 1)
        for x in range(-radius - 1, radius + 2)
        if abs(x) + abs(y) == radius + (radius > 1)
    )


@dataclass(frozen=True)
class AudioFrame:
    spectrum: tuple[int, ...]
    waveform: tuple[int, ...]
    left: float
    right: float
    peak: float
    beat: bool
    peaks: tuple[int, ...]
    waterfall: tuple[int, ...]
    stereo_wave: tuple[int, ...]
    phase: tuple[int, ...]
    beat_age: float

    def columns(self, mode):
        if mode == "Stereo VU":
            return stereo_meter(self.left, self.right)
        if mode == "Beat pulse":
            return pulse_frame(self.beat_age)
        if mode == "Spectrum + peaks":
            return tuple(
                value | marker for value, marker in zip(self.spectrum, self.peaks)
            )
        return {
            "Spectrum": self.spectrum,
            "Waterfall": self.waterfall,
            "Oscilloscope": self.waveform,
            "Stereo waveform": self.stereo_wave,
            "Stereo phase": self.phase,
        }[mode]


class Analyzer:
    def __init__(self):
        import numpy as np

        self.np = np
        self.window = np.hanning(SAMPLES)[:, None]
        self.buffer = np.zeros((SAMPLES, 2), dtype=np.float32)
        self.filled = 0
        self.bands = [0.0] * WIDTH
        self.band_peaks = [0.0] * WIDTH
        self.band_hold_until = [0.0] * WIDTH
        self.gain_peak = 0.07
        self.energy = 0.025
        self.held = 0.0
        self.hold_until = 0.0
        self.last_beat = float("-inf")
        self.last_frame = None
        self.history = deque(maxlen=HEIGHT)
        self.next_history = 0.0

    def _stereo(self, samples):
        data = self.np.asarray(samples, dtype=self.np.float32)
        if data.ndim != 2 or not data.shape[0] or not data.shape[1]:
            raise ValueError(
                "Audio input requires a nonempty samples-by-channels array"
            )
        if data.shape[1] == 1:
            return self.np.repeat(data, 2, axis=1)
        return data[:, :2]

    def feed(self, samples, *, now=None):
        """Keep a 2048-sample FFT window but publish on each short capture hop."""
        data = self._stereo(samples)[-SAMPLES:]
        count = len(data)
        if count < SAMPLES:
            self.buffer[:-count] = self.buffer[count:]
        self.buffer[-count:] = data
        self.filled = min(SAMPLES, self.filled + count)
        if self.filled < SAMPLES:
            return None
        return self._analyze(self.buffer, count, monotonic() if now is None else now)

    def analyze(self, samples, *, now=None):
        data = self._stereo(samples)
        if len(data) != SAMPLES:
            raise ValueError(f"Expected {SAMPLES} samples")
        return self._analyze(data, SAMPLES, monotonic() if now is None else now)

    def _analyze(self, data, count, now):
        np = self.np
        seconds = (
            count / RATE
            if self.last_frame is None
            else max(0.001, now - self.last_frame)
        )
        self.last_frame = now
        centered = data - data.mean(axis=0)
        spectrum = np.abs(np.fft.rfft(centered * self.window, axis=0)).max(axis=1)
        l_rms, r_rms = (
            float(value) for value in np.sqrt(np.mean(data[-count:] ** 2, axis=0))
        )
        level = max(l_rms, r_rms)
        if level > max(0.018, self.energy * 1.65) and now - self.last_beat > 0.24:
            self.last_beat = now
        self.energy += (level - self.energy) * (1 - exp(-seconds / 0.65))
        self.gain_peak = max(level, self.gain_peak * exp(-seconds / 2.8), 0.035)
        if level > self.held:
            self.held, self.hold_until = level, now + 0.5
        elif now > self.hold_until:
            self.held = max(level, self.held * exp(-seconds / 0.55))

        peaks = []
        heights = []
        for i, (start, end) in enumerate(pairwise(BAND_EDGES)):
            maximum = float(spectrum[start:end].max()) / (SAMPLES * 0.25)
            target = min(7, 7 * sqrt(maximum / self.gain_peak))
            time_constant = 0.042 if target > self.bands[i] else 0.115
            self.bands[i] += (target - self.bands[i]) * (
                1 - exp(-seconds / time_constant)
            )
            height = round(self.bands[i])
            if self.bands[i] > self.band_peaks[i]:
                self.band_peaks[i], self.band_hold_until[i] = self.bands[i], now + 0.35
            elif now > self.band_hold_until[i]:
                self.band_peaks[i] = max(
                    self.bands[i], self.band_peaks[i] - seconds * 8
                )
            peak = round(self.band_peaks[i])
            heights.append(height)
            peaks.append(1 << (HEIGHT - peak) if peak else 0)

        if now >= self.next_history:
            self.history.appendleft(tuple(heights))
            self.next_history = now + 0.055
        # Ordered thresholds let a monochrome waterfall distinguish intensity.
        waterfall = points_frame(
            (row, col)
            for row, values in enumerate(self.history)
            for col, value in enumerate(values)
            if value > (col * 3 + row * 2) % 7
        )
        scale = max(0.06, self.gain_peak * 2)
        recent = centered[-HOP:] / scale
        indices = np.linspace(0, len(recent) - 1, WIDTH, dtype=int)
        stereo = recent[indices]
        mono = stereo.mean(axis=1)
        phase_samples = np.clip(recent[::8], -1, 1)
        phase = points_frame(
            (round(3 - 3 * right), round(4 + 4 * left)) for left, right in phase_samples
        )
        stereo_wave = tuple(
            a | b
            for a, b in zip(scope_rows(stereo[:, 0], 3), scope_rows(stereo[:, 1], 3, 4))
        )
        beat_age = now - self.last_beat
        return AudioFrame(
            tuple(bar(height) for height in heights),
            scope_rows(mono, HEIGHT),
            l_rms,
            r_rms,
            self.held,
            beat_age < 0.11,
            tuple(peaks),
            waterfall,
            stereo_wave,
            phase,
            beat_age,
        )


class Capture:
    def __init__(self, source):
        # WASAPI can return several 16 ms hops together. Keep at most three
        # frames so Tk can draw between bursts without building a backlog.
        self.frames = Queue(maxsize=3)
        self.stop = Event()
        self.thread = Thread(
            target=self._capture, args=(source,), daemon=True, name="VFD audio"
        )
        self.thread.start()

    def _publish(self, item):
        try:
            self.frames.put_nowait(item)
        except Full:
            try:
                self.frames.get_nowait()
            except Empty:
                pass
            self.frames.put_nowait(item)

    def _capture(self, source):
        try:
            import soundcard as sc

            if source == "Desktop loopback":
                mic = sc.get_microphone(sc.default_speaker().id, include_loopback=True)
            elif source == "Default microphone":
                mic = sc.default_microphone()
            else:
                mic = sc.get_microphone(source)
            analyzer = Analyzer()
            with mic.recorder(samplerate=RATE, blocksize=HOP) as recorder:
                while not self.stop.is_set():
                    frame = analyzer.feed(recorder.record(numframes=HOP))
                    if frame is not None:
                        self._publish(frame)
        except Exception as exc:  # noqa: BLE001 - report backend failures across the worker boundary
            self._publish(f"{type(exc).__name__}: {exc}")

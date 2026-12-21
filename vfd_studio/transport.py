"""Thread-owned serial I/O, bounded queues, and a memory transport."""

import logging
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from queue import Empty, Full, Queue
from threading import Condition, Thread
from time import monotonic

from .protocol import RESET, hexstr, packet

BAUD = 9600
LOGGER = logging.getLogger(__name__)


class VirtualPort:
    def __init__(self):
        self.writes = deque(maxlen=256)
        self.in_waiting = 0

    def write(self, data):
        self.writes.append(bytes(data))
        return len(data)

    def read(self, size):
        return b""

    def close(self):
        pass


@dataclass(frozen=True)
class Profile:
    port: str = "Simulator"
    stop_bits: int = 2
    reconnect: bool = True

    def __post_init__(self):
        if not self.port or self.stop_bits not in (1, 2):
            raise ValueError("Choose a port and either one or two stop bits")


@dataclass(frozen=True)
class Trace:
    timestamp: datetime
    direction: str
    data: bytes = b""
    note: str = ""
    queue_ms: float = 0.0

    def __str__(self):
        stamp = self.timestamp.isoformat(timespec="milliseconds", sep=" ")
        if not self.data:
            return f"{stamp}  {self.note}"
        printable = "".join(chr(b) if 32 <= b < 127 else "." for b in self.data)
        return f"{stamp}  {self.direction}  {hexstr(self.data)}  |{printable}|  {self.note}"


def open_port(profile):
    if profile.port == "Simulator":
        return VirtualPort()
    import serial

    return serial.Serial(
        port=profile.port,
        baudrate=BAUD,
        bytesize=8,
        parity="N",
        stopbits=profile.stop_bits,
        timeout=0,
        write_timeout=0.5,
    )


class SerialWorker:
    def __init__(self, factory=open_port):
        self.factory = factory
        self.events = Queue(maxsize=1024)
        self.condition = Condition()
        self.pending = deque()
        self.profile = None
        self.restore = b""
        self.boot_restore = b""
        self.online = False
        self.generation = 0
        self.closed = False
        self.thread = Thread(target=self._run, name="VFD serial", daemon=True)
        self.thread.start()

    def connect(self, profile):
        with self.condition:
            self.generation += 1
            self.profile = profile
            self.online = False
            self.boot_restore = self.restore
            self.pending.clear()
            self.condition.notify()

    def disconnect(self):
        self.connect(None)

    def shutdown(self):
        with self.condition:
            self.closed = True
            self.condition.notify()
        self.thread.join(timeout=1)

    def snapshot(self, data):
        with self.condition:
            self.restore = data

    def send(self, data, note="", key=None, *, require_online=False):
        data = bytes(data)
        if not data:
            return True
        with self.condition:
            if (
                self.profile is None
                or self.closed
                or (require_online and not self.online)
            ):
                return False
            if key is not None:
                # A raw or order-dependent command is a barrier.
                for index in range(len(self.pending) - 1, -1, -1):
                    old_key = self.pending[index][0]
                    if old_key is None:
                        break
                    if old_key == key:
                        del self.pending[index]
                        break
            if len(self.pending) >= 128 or len(data) > 1024:
                self._emit("", note="[error] Serial queue or packet limit exceeded")
                return False
            self.pending.append((key, data, note, monotonic()))
            self.condition.notify()
            return True

    def _emit(self, direction, data=b"", note="", queue_ms=0.0):
        record = Trace(datetime.now(), direction, data, note, queue_ms)
        (LOGGER.info if not note.startswith("[error]") else LOGGER.warning)(
            "%s", record
        )
        try:
            self.events.put_nowait(record)
        except Full:
            try:
                self.events.get_nowait()
            except Empty:
                pass
            self.events.put_nowait(record)

    def _write(self, port, profile, data, note, queued=0.0):
        if port.write(data) != len(data):
            raise OSError("Incomplete serial write")
        self._emit("TX", data, note, (monotonic() - queued) * 1000 if queued else 0)
        # Pace submissions by wire time. Driver write completion can mean buffered.
        return monotonic() + (9 + profile.stop_bits) * len(data) / BAUD

    def _run(self):
        port = None
        generation = -1
        ready_at = retry_at = 0.0
        needs_restore = False
        try:
            while True:
                with self.condition:
                    if self.closed:
                        return
                    active, profile = self.generation, self.profile
                if active != generation:
                    self._close(port)
                    port = None
                    generation = active
                    retry_at = ready_at = 0.0
                    needs_restore = False
                    if profile is None:
                        self._emit("", note="[disconnected]")
                with self.condition:
                    if profile is None:
                        self.condition.wait_for(
                            lambda generation=generation: (
                                self.closed or self.generation != generation
                            )
                        )
                        continue
                try:
                    now = monotonic()
                    if port is None and now >= retry_at:
                        port = self.factory(profile)
                        ready_at = (
                            self._write(port, profile, RESET, "connection reset") + 0.08
                        )
                        needs_restore = True
                        self._emit(
                            "",
                            note=f"[connected] {profile.port} @ {BAUD} 8N{profile.stop_bits}",
                        )
                    if port is not None:
                        incoming = (
                            port.read(min(port.in_waiting, 1024))
                            if port.in_waiting
                            else b""
                        )
                        if incoming:
                            self._emit("RX", incoming)
                        if now >= ready_at:
                            with self.condition:
                                if self.generation != generation:
                                    continue
                                batch, notes, queued = [], [], 0
                                if needs_restore:
                                    batch = [self.boot_restore or packet(0x20)]
                                    notes = ["restore display"]
                                    needs_restore = False
                                    self.online = True
                                else:
                                    while self.pending and len(batch) < 16:
                                        _, data, note, added = self.pending[0]
                                        reset = data == RESET
                                        if reset and batch:
                                            break
                                        self.pending.popleft()
                                        batch.append(data)
                                        notes.append(note)
                                        queued = queued or added
                                        if reset or sum(map(len, batch)) >= 128:
                                            break
                            if batch:
                                ready_at = self._write(
                                    port,
                                    profile,
                                    b"".join(batch),
                                    ", ".join(notes),
                                    queued,
                                )
                                if batch == [RESET]:
                                    ready_at += 0.08
                    with self.condition:
                        if not self.closed and self.generation == generation:
                            delay = 0.04
                            if port is None:
                                delay = max(0.001, retry_at - monotonic())
                            elif self.pending or needs_restore:
                                delay = max(0.001, min(delay, ready_at - monotonic()))
                            self.condition.wait(delay)
                except (OSError, ValueError, ImportError) as exc:
                    self._close(port)
                    port = None
                    self._emit("", note=f"[error] {profile.port}: {exc}")
                    with self.condition:
                        if self.generation == generation:
                            self.pending.clear()
                            self.online = False
                            self.boot_restore = self.restore
                            if not profile.reconnect:
                                self.profile = None
                                self.generation += 1
                    retry_at = monotonic() + 2.0
        finally:
            self._close(port)

    @staticmethod
    def _close(port):
        if port is not None:
            try:
                port.close()
            except OSError:
                LOGGER.exception("Closing serial port")

import math
import tempfile
import time
import unittest
from datetime import datetime
from importlib.util import find_spec
from pathlib import Path
from queue import Empty

from vfd_studio.audio import HOP, MODES, RATE, SAMPLES, Analyzer
from vfd_studio.device import VFD, DisplayState
from vfd_studio.emulator import interpret
from vfd_studio.games import Arcade, snake_move
from vfd_studio.lab import sequence
from vfd_studio.protocol import clock_packet, matrix_packet, packet, text_bytes
from vfd_studio.scenes import Frame, image_frames, load_scene, save_scene, transform
from vfd_studio.sources import Rule, mapped_values
from vfd_studio.transport import Profile, SerialWorker, VirtualPort


class ProtocolTests(unittest.TestCase):
    def test_clock_golden_packets(self):
        self.assertEqual(
            clock_packet(datetime(2006, 4, 5, 8, 18)),
            bytes.fromhex("1B 00 18 08 05 04 20 06"),
        )
        self.assertEqual(
            clock_packet(datetime(2026, 12, 31, 23, 59)),
            bytes.fromhex("1B 00 59 23 31 12 20 26"),
        )

    def test_matrix_orientation_and_dimensions(self):
        columns = (1, 0, 0, 0, 8, 0, 0, 0, 64)
        self.assertEqual(
            matrix_packet(columns), bytes.fromhex("1B 31 40 00 00 00 08 00 00 00 01")
        )
        self.assertEqual(
            interpret(DisplayState(), matrix_packet(columns)).columns, columns
        )
        for invalid in [(0,) * 8, (128,) * 9, (-1,) * 9]:
            with self.assertRaises(ValueError):
                matrix_packet(invalid)

    def test_encoding_keeps_control_bytes_out(self):
        self.assertEqual(text_bytes("ȘșȚțĂăÂâÎî\x1b"), b"SsTtAaAaIi ")
        self.assertEqual(text_bytes("é", "cp437"), b"\x82")

    def test_sequence_limits_and_comments(self):
        self.assertEqual(sequence("1B 52 # ON\n\n1F"), [packet(0x52), b"\x1f"])
        for bad in ["", "xyz", "00\n" * 33, "00 " * 65]:
            with self.assertRaises(ValueError):
                sequence(bad)

    def test_raw_unknown_preserves_emulator_state(self):
        initial = DisplayState()
        with self.assertRaises(ValueError):
            interpret(initial, packet(0x40, 2) + packet(0x55))
        self.assertEqual(initial.brightness, 5)


class WireTests(unittest.TestCase):
    def setUp(self):
        self.ports = []
        self.worker = SerialWorker(self.open_port)
        self.vfd = VFD(self.worker)
        self.addCleanup(self.worker.shutdown)

    def open_port(self, profile):
        self.ports.append((profile, VirtualPort()))
        return self.ports[-1][1]

    def wait_trace(self, predicate, timeout=4):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                trace = self.worker.events.get(timeout=0.1)
            except Empty:
                continue
            if predicate(trace):
                return trace
        self.fail("Expected serial event did not arrive")

    def test_frame_coalescing_and_restore(self):
        self.vfd.write_line(0, "offline")
        self.vfd.open("Simulator", 1)
        for value in range(32):
            self.vfd.mm_send_cols([value] * 9)
        restore = self.wait_trace(lambda trace: trace.note == "restore display")
        self.assertIn(b"offline", restore.data)
        self.assertEqual(self.ports[0][0], Profile("Simulator", 1))
        expected = matrix_packet([31] * 9)
        self.wait_trace(lambda trace: expected in trace.data)
        self.assertLessEqual(len(self.ports[0][1].writes), 4)

    def test_profile_orientation_transforms_wire_not_editor(self):
        self.vfd.set_orientation(True, True)
        self.vfd.mm_send_cols((1,) + (0,) * 8)
        self.vfd.open("Simulator")
        trace = self.wait_trace(lambda trace: trace.note == "restore display")
        self.assertIn(matrix_packet((0,) * 8 + (64,)), trace.data)
        self.assertEqual(self.vfd.state.columns[0], 1)

    def test_native_wire_and_reset(self):
        self.vfd.open("Simulator")
        self.wait_trace(lambda trace: trace.note == "restore display")
        for code in (0x32, 0x33, 0x34):
            self.vfd.native_animation(code, 3)
        self.wait_trace(lambda trace: packet(0x34, 3) in trace.data)
        wire = b"".join(self.ports[0][1].writes)
        self.assertIn(packet(0x30, 2, 3) + packet(0x32, 3), wire)
        self.assertIn(packet(0x30, 8, 3) + packet(0x33, 3), wire)
        self.vfd.RESET()
        self.wait_trace(lambda trace: trace.note == "reset")
        self.assertFalse(self.vfd.state.animations)

    def test_reconnect_after_write_error_restores_typed_state(self):
        self.vfd.open("Simulator")
        self.wait_trace(lambda trace: trace.note == "restore display")
        port = self.ports[0][1]

        def fail(_data):
            raise OSError("Unplugged")

        port.write = fail
        self.vfd.write_line(1, "recover me")
        self.wait_trace(lambda trace: "Unplugged" in trace.note)
        self.assertFalse(self.vfd.send(packet(0x55)))
        restore = self.wait_trace(lambda trace: trace.note == "restore display")
        self.assertIn(b"recover me", restore.data)
        self.assertNotIn(packet(0x55), restore.data)
        self.assertEqual(len(self.ports), 2)

    def test_simulator_raw_preview_is_separate_from_restore_state(self):
        self.vfd.open("Simulator")
        self.wait_trace(lambda trace: trace.note == "restore display")
        self.vfd.send(packet(0x40, 1))
        self.assertEqual(self.vfd.preview_override.brightness, 1)
        self.assertEqual(self.vfd.state.brightness, 5)


class FeatureTests(unittest.TestCase):
    def test_snake_can_enter_vacating_tail(self):
        body = [(2, 2), (2, 3), (3, 3), (3, 2)]
        self.assertIsNotNone(snake_move(body, (1, 0), (0, 0)))
        self.assertIsNone(snake_move(body, (1, 0), (3, 2)))

    def test_all_arcade_modes_remain_in_bounds(self):
        for mode in Arcade.MODES:
            with self.subTest(mode=mode):
                game = Arcade(mode)
                for _ in range(120):
                    self.assertEqual(len(matrix_packet(game.frame())), 11)

    def test_frame_json_artwork_and_transform(self):
        from PIL import Image

        frames = [Frame((1,) + (0,) * 8), Frame((0,) * 8 + (64,), 50)]
        with tempfile.TemporaryDirectory() as directory:
            scene = Path(directory) / "scene.json"
            save_scene(scene, frames)
            self.assertEqual(load_scene(scene), frames)
            image = Path(directory) / "test.png"
            Image.new("L", (9, 7), 255).save(image)
            self.assertEqual(image_frames(image)[0].columns, (127,) * 9)
        self.assertEqual(transform(frames[0].columns, "Mirror"), (0,) * 8 + (1,))

    def test_thresholds_priorities_and_format(self):
        rules = [
            Rule("cpu", "Line 1", template="CPU {value:.0f}%"),
            Rule("cpu", "Line 1", ">", 80, 5, "HOT {value:.0f}%"),
        ]
        self.assertEqual(mapped_values({"cpu": 44}, rules), {"Line 1": "CPU 44%"})
        self.assertEqual(mapped_values({"cpu": 93}, rules), {"Line 1": "HOT 93%"})

    @unittest.skipUnless(find_spec("numpy"), "install the optional audio dependencies")
    def test_audio_tone_and_stereo(self):
        analyzer = Analyzer()
        data = [
            (0.3 * math.sin(i * 2 * math.pi * 24 / SAMPLES), 0.0)
            for i in range(SAMPLES)
        ]
        for i in range(8):
            sample = analyzer.analyze(data, now=1 + i * SAMPLES / RATE)
        self.assertEqual(max(range(9), key=lambda i: sample.spectrum[i].bit_count()), 4)
        self.assertGreater(sample.left, 0.15)
        self.assertEqual(sample.right, 0.0)
        self.assertEqual(len(sample.waveform), 9)

    @unittest.skipUnless(find_spec("numpy"), "install the optional audio dependencies")
    def test_audio_hop_and_visualization_modes(self):
        analyzer = Analyzer()
        data = [(0.23 * math.sin(i * 2 * math.pi * 24 / SAMPLES),) for i in range(HOP)]
        self.assertIsNone(analyzer.feed(data, now=1.0))
        self.assertIsNone(analyzer.feed(data, now=1.0 + HOP / RATE))
        third = analyzer.feed(data, now=1.0 + 2 * HOP / RATE)
        self.assertIsNotNone(third)
        sample = analyzer.feed(data, now=1.0 + 3 * HOP / RATE)
        self.assertEqual(sample.left, sample.right)
        for mode in MODES:
            with self.subTest(mode=mode):
                self.assertEqual(len(matrix_packet(sample.columns(mode))), 11)
        self.assertGreaterEqual(len({sample.columns(mode) for mode in MODES}), 6)

    @unittest.skipUnless(find_spec("numpy"), "install the optional audio dependencies")
    def test_antiphase_stereo_retains_spectrum(self):
        analyzer = Analyzer()
        tone = [0.2 * math.sin(i * 2 * math.pi * 24 / SAMPLES) for i in range(SAMPLES)]
        sample = analyzer.analyze([(value, -value) for value in tone], now=1)
        self.assertGreater(sample.spectrum[4], 0)
        self.assertEqual(sample.waveform, (8,) * 9)
        self.assertNotEqual(sample.columns("Stereo waveform"), sample.waveform)


if __name__ == "__main__":
    unittest.main()

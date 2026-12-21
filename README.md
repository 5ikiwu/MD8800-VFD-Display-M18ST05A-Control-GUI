# MD8800 VFD Studio

A desktop control and development studio for the Medion MD8800 / Futaba M18ST05A family. It supports the two 16-character rows, 9×7 pixel matrix, clock, brightness, and physical indicators. The live preview and Simulator work without a serial adapter.

## Run on Windows

Download or build `MD8800-VFD-Studio-windows.zip`. Extract the entire folder and run **MD8800 VFD Studio.exe**. The executable loads its dependencies from the adjacent `_internal` directory. No Python installation is needed for this bundle.

Choose **Simulator** in the connection bar, then **Connect** to exercise the protocol and see its traffic. Regular text and graphics controls update the preview even while disconnected.

## Run from source

Use Python 3.10 or later with Tk. On Linux, install your distribution's Tkinter package when it is separate from Python.

```text
python -m venv .venv
```

| Platform | Install and run |
| --- | --- |
| Windows | `.venv\Scripts\python.exe -m pip install -r requirements.txt`, then `.venv\Scripts\python.exe md8800_gui.py` |
| Linux | `.venv/bin/python -m pip install -r requirements.txt`, then `.venv/bin/python md8800_gui.py` |

Install `requirements-extras.txt` in the same environment for audio capture, Windows media/tray, MQTT, and WebSocket providers. The app can launch without pySerial and operate offline.

## Connect a display

1. Confirm the board's connector pinout and electrical interface for your exact revision. The A and B references use different signal naming conventions. Follow the board reference and adapter documentation before connecting power or serial signals.
2. Select the corresponding COM or tty device. The default is **9600 8N2**. Change framing in **Settings** and reconnect to try **8N1**.
3. Start with Dashboard text, brightness level 3, and a matrix preset. Protocol Lab includes an asymmetric orientation pattern with the top-left, center, and bottom-right pixels lit.
4. If the matrix appears mirrored, set the horizontal or vertical flip in **Settings**. Save the port, framing and orientation as a named profile.

On connect, Studio sends a reset and reapplies the designed display state. Automatic reconnect applies the desired state again. Unknown raw sequences are excluded from restoration.

## Workspaces

| Workspace | Main tasks |
| --- | --- |
| Dashboard | Text and character picker, clock and BCD sync, brightness, indicators and device-test shortcuts |
| Animations | Live 9×7 editor, draw/erase/line/rectangle tools, transforms, overlay, timeline, GIF/image import, presets, scene playlists, daily schedules, native CD/REC/waves and original macros |
| Games | Playable Snake, Pong, Breakout, AI Snake, maze solver, raycaster, gravity and orbit effects, and local Python game scripts |
| Integrations | Audio analyzer, media mirror, legacy system meters, optional data providers and display rules |
| Protocol Lab | Searchable command reference, raw HEX, paced sequences, orientation/brightness probes, trace recording and replay, ROM pages and evidence reports |
| Settings | Serial profiles, text encoding, theme and preview visibility, optional Windows tray and startup |

Use **Add frame** for each artwork pose and duration. Save a scene as versioned JSON, or append another scene to build a playlist. An overlay is OR-composited with the base frame. Saved timeline frames contain the composite. Daily scenes use local time and run while Studio is open. An image import is letterboxed to 9×7 and thresholded. GIFs retain per-frame duration within 25–60,000 ms.

Romanian mode transliterates Romanian diacritics to readable ASCII. CP437, CP850 and Latin-1 emit the selected encoding bytes. Use the character ROM pages to compare the preview's candidate encoding with your panel.

## Integration quick start

Set a provider, choose or enter its location, add a field-to-output rule, and start polling. Dotted paths reach nested values, such as `current.temperature` or `devices.0.power`. LibreHardwareMonitor rules can use full sensor IDs. For multiple matching rules targeting the same output, the highest numeric priority wins. A condition can switch to a saved scene or raise a bell and text alert when the value changes.

| Provider | Location and fields |
| --- | --- |
| System | No location. `cpu`, `memory`, `disk`, `net_sent`, `net_received`, and `load` when available. Legacy meters provide network throughput and disk activity. |
| LibreHardwareMonitor | Local or remote `http://host:8085/data.json`, with its web server enabled. Sensor IDs expose the metrics reported by the running instance, including supported GPU, CPU, SMART, fan, clock, power, and temperature sensors. |
| JSON file / HTTP | JSON path or HTTP(S) URL. Use a remotely provided JSON document for Dell Optiplex/server metrics, Home Assistant data, or FPS/frame-time counters. |
| WebSocket JSON | `ws://` or `wss://` URL that sends a JSON message to newly connected clients. |
| MQTT | `mqtt[s]://host[:port]/topic`; use a retained or regularly published topic. Plain text messages appear in `value`. Prefer TLS when authenticating with a remote broker. |
| Windows media | No location. The preset mirrors title, artist, audio endpoint volume/mute, playback state and estimated position. Spotify, browsers and other apps appear when they publish a Windows media session. |
| TCP latency | One `host:port`, e.g. `optiplex.local:22`. Measures connection latency in `latency_ms`. |
| Wi-Fi | No location. Windows uses `netsh` and Linux uses NetworkManager's `nmcli`. Successful reads expose `ssid`, `signal_percent` and `state`. |
| Download progress | `partial-file-path | expected-byte-count`. Maps `bytes`, `total_bytes` and `percent`. |
| Weather | Decimal `latitude,longitude`. Uses Open-Meteo current conditions. |
| Clock | No location. Fields include `time`, `date`, `hour`, `minute` and `second`. |
| Codex hook | Reads the Studio status file. See [setting up the hook](docs/INTEGRATIONS.md). |
| Python plugin | A trusted local `.py` file with a `sample()` callable. See [plugin examples](docs/INTEGRATIONS.md). |

The audio analyzer defaults to desktop loopback and a 60 FPS target. Set **Target FPS** to 20, 30, 45, or 60 in **Integrations**. The status shows the measured rate at which Studio consumes analyzer frames. The serial worker can skip duplicate or outdated matrix frames. Select a microphone or USB guitar interface in **List inputs**.

| Analyzer mode | 9×7 output |
| --- | --- |
| Spectrum | Nine frequency bands |
| Spectrum + peaks | Bands with peak-hold markers |
| Waterfall | Recent spectral energy scrolling down the matrix |
| Oscilloscope | Mixed waveform |
| Stereo waveform | Left trace above right trace |
| Stereo VU | Mirrored left/right levels |
| Stereo phase | XY plot of left versus right samples |
| Beat pulse | Expanding pulse on detected onsets |

The FFT uses a 2,048-sample window and advances by 768 samples at 48 kHz. Stereo level meters, peak hold, and beat detection remain available in every mode.

## Research and troubleshooting

- [Protocol evidence and bench checklist](docs/PROTOCOL.md)
- [Feature status and remaining verification](docs/ROADMAP.md)
- [Plugins, Codex hook and troubleshooting](docs/INTEGRATIONS.md)

If the device is blank, check the selected port and framing, then test Display ON at a visible brightness. If a hardware demo or test pattern persists, try **Recover / reset**. The log shows serial activity and reports the adapter write result. A TX event is not a hardware acknowledgement. Disconnection and reconnection events are timestamped.

Settings and rotating logs are under `%LOCALAPPDATA%\MD8800 VFD Studio` on Windows or `$XDG_CONFIG_HOME/MD8800 VFD Studio` on Linux, falling back to `~/.config`. Serial traces include transmitted display text.

## Build and verification

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
powershell -NoProfile -ExecutionPolicy Bypass -File build-windows.ps1
```

Build output is under `dist/`. The script includes third-party notices from the build environment.

```text
python -m unittest discover -s tests -v
ruff check md8800_gui.py vfd_studio tests scripts
ruff format --check md8800_gui.py vfd_studio tests scripts
python md8800_gui.py --smoke-test smoke.json
```

The smoke test also runs in the Windows bundle. It connects only to Simulator. Optional media and loopback probes report separately from the simulator result.

The upstream snapshot contained the original Tkinter program and README, without a license file. See the protocol notes for the upstream research references and attribution.

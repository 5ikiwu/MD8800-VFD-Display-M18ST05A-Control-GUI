# Integrations and troubleshooting

## Python plug-ins

A source supplies an ordinary mapping and can compose multiple sources.

```python
def sample():
    return {"status": "RUNNING", "cpu": 27.5, "matrix": [8] * 9}
```

Choose **Python plugin**, enter its file path and add a rule. The polling worker calls `sample()` periodically, after approval to execute the selected file. Errors are shown in the Integrations workspace.

A game/effect supplies nine columns from left to right with row 0 in bit 0. Its `frame(index, direction)` callable runs on the render timer. Keep it quick and use the incoming direction for keyboard or XInput control.

```python
def frame(index, direction):
    row_delta, column_delta = direction
    column = (index + column_delta) % 9
    return [1 << ((index + row_delta) % 7) if i == column else 0 for i in range(9)]
```

## Codex status

Configure a Codex command hook for `UserPromptSubmit`, `Stop`, and optionally `Interrupt`. Point each entry at the same script using your full Python and project paths. Hook configuration can be placed in a trusted project's `.codex/hooks.json` or in the Codex user config directory. Merge the handler into any existing hook file. See the [official Codex hook format](https://developers.openai.com/codex/hooks).

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python \"C:/path/to/MD8800/vfd_studio/codex_status.py\""
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python \"C:/path/to/MD8800/vfd_studio/codex_status.py\""
          }
        ]
      }
    ]
  }
}
```

Choose **Codex hook** in Studio. Map field `status` to a line or an alert. The script writes the latest lifecycle label and timestamp locally. `TURN COMPLETE` records a Codex turn reaching its Stop event. It does not certify that a development goal was achieved.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Port unavailable | Close software that already opened it. Refresh the port list. On Linux, verify your account has access to the serial device. |
| Garbled text or missed commands | Check ground and adapter signal levels against the board documentation. Compare 8N2 and 8N1 at 9600. Use the lab orientation and ROM pages to distinguish framing from a glyph mismatch. |
| Device remains in a test mode | Stop host effects, use **Recover / reset**, then restore power if the firmware ignores the command. |
| Windows audio is quiet with desktop loopback | Confirm the intended playback device is the default output and actually playing. Select the recording interface explicitly for microphone or guitar signals. |
| Media source reports no session | Play media in a Windows app that publishes a system media session. Enable browser media controls if the browser provides that option. |
| LibreHardwareMonitor has no sensor | Check the local web endpoint and its sensor tree first. The provider reports only what the selected LHM instance exports. |
| MQTT or WebSocket never returns data | Confirm the client receives a message within three seconds. Prefer a retained MQTT message or a snapshot-on-connect WebSocket endpoint. |
| Wi-Fi source cannot read Windows signal | Check that location permission is granted where required. Parsing currently expects English `netsh` fields. On Linux, NetworkManager must manage the device. |
| Frozen Windows program does not start | Extract the entire folder. Run the executable alongside `_internal`. Try the source smoke test to isolate system dependencies from packaging. |

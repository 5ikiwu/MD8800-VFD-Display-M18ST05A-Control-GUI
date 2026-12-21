# MD8800 protocol evidence

Studio uses its own implementation of the documented byte sequences. The table in Protocol Lab is searchable and can be exported as Markdown along with your observations. “Referenced” means the behavior has a published source. “Verified on hardware” in an exported observation is a classification entered by its author.

| Finding | Evidence and remaining check |
| --- | --- |
| Clock set uses six packed-BCD bytes | ESC 00 is followed by minute, hour, day, month, century and year. LCDproc and the M18ST05B header independently give examples. Studio tests the emitted bytes. |
| Serial framing differs across sources | The LCDproc termios setup uses two stop bits. spacerace's C code and the medion-vfd documentation use one. The original Studio repository defaulted to two. Verify each specimen. |
| ESC 31 updates the entire mini-matrix | Wire order is rightmost column first, top pixel in bit 0, seven used bits per column. A changed matrix needs a complete 11-byte packet. |
| ESC 32 and 33 take one rate byte | Enable the physical CD or recording segment first. The B header reports 0 off, 1 fastest and 4 slowest. The A notes describe 0–4 as rates with smaller values faster. Studio offers 1–4 and a separate stop action that sends 0. Check stop behavior on A firmware. |
| ESC 34 controls the three red wave segments | The A example enables the individual segments and sends 03. The B header lists 00 for off. Wider parameter semantics and timing are unknown. |
| Global dimming and icon levels are separate | ESC 40 accepts 0–5 in LCDproc's protocol notes and the B header. The A reference lists icon levels 0–4 for source/media, while the B examples commonly send 3 when enabling certain segments. Photometric levels and firmware differences await bench verification. |
| Test modes and clearing | ESC 54 starts the demo, which exits by reset in the A and B reports. F0/F1 light fixed patterns in existing character cells. B reports limited command acceptance in test modes. Try 1F and power-cycle if normal behavior cannot be restored. ESC 50 behavior also depends on the selected text mode in the B report. |
| Main-character graphics and extended ROM | Existing sources implement text and fixed patterns, and identify only the 9×7 area as a bitmap target. The related Futaba HD44780-style modules document a different interface and CGRAM. No compatible MD8800 command for main-cell graphics or user-defined characters was established. An exact model/firmware-specific character ROM remains unknown. |
| Undocumented commands | ESC 55 and any parameters outside the documented ranges remain unknown. No automated unknown-opcode sweep is included. |

## Bench checklist

1. Establish a normal text/clock baseline in 8N2, then repeat with 8N1 where needed. Save the device and firmware identifiers, framing, and notes in an observation.
2. Send the orientation pattern from Protocol Lab. Confirm top-left, center and bottom-right positions. Record whether lit pixels shift, mirror, or wrap.
3. Compare global levels 0–5, including restoring the visible level at the end. Use icon sliders separately for 0–4.
4. With the device idle, test CD/REC rates 1 and 4 and compare the separate stop action. Test wave animation 03 and then 00. Log variant-specific differences.
5. For ROM research, record the displayed glyphs from each high-byte page in an observation. Select a candidate codec only after comparing the byte-to-glyph behavior.
6. Measure physical response time externally if needed. Studio reports host queue latency and bytes written, since the VFD supplies no reliable application ACK in the cited sources.

The sequence editor bounds runs to 32 packets of up to 64 bytes each, with at least 300 ms between submissions. Confirm the exact selected transport and bytes before sending. Disconnecting cancels future sequence steps. Recover/reset stops active modes and returns to a normal display state. Unknown sequences are not rerun by automatic reconnection.

## Sources

- [yetanothercarbot/medion-vfd protocol notes](https://github.com/yetanothercarbot/medion-vfd/blob/master/PROTOCOL.md) and [native animation examples](https://github.com/yetanothercarbot/medion-vfd/blob/master/examples/anim.py)
- [spacerace/m18st05 archive and board notes](https://github.com/spacerace/m18st05) and [Linux C source](https://github.com/spacerace/m18st05/blob/master/linux-c/main.c). The tracked protocol.txt in the inspected snapshot was empty.
- [LCDproc MD8800 serial driver and protocol comments](https://github.com/lcdproc/lcdproc/blob/master/server/drivers/MD8800.c)
- [M18ST05B bench report](https://www.mikrocontroller.net/topic/484741) and [its vfd.h command definitions](https://www.mikrocontroller.net/attachment/highlight/435615)
- [Futaba LCD emulator family documentation](https://www.futaba.com/wp-content/uploads/2019/04/LCD_Emulators.pdf), used to compare interfaces only
- [pySerial Windows transport source](https://github.com/pyserial/pyserial/blob/master/serial/serialwin32.py) and [serial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html)
- [LibreHardwareMonitor JSON server](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/blob/master/LibreHardwareMonitor.Windows.Forms/Utilities/HttpServer.cs)

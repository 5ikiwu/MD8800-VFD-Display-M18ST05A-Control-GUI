"""Exercise the packaged application without touching physical ports."""

import json
from pathlib import Path
from queue import Empty

from .audio import Capture
from .media import windows_media


def run_smoke(app_class, output):
    app = app_class()
    app.withdraw()
    errors = []
    app.report_callback_exception = lambda kind, error, _trace: errors.append(
        f"{kind.__name__}: {error}"
    )
    app.cmb.set("Simulator")
    app.vfd.open("Simulator")
    app.vfd.write_line(0, "STUDIO SMOKE")
    app.vfd.mm_send_cols([1, 0, 0, 0, 8, 0, 0, 0, 64])
    app.after(450, app.quit)
    try:
        app.mainloop()
        if not any(trace.note == "restore display" for trace in app.trace):
            errors.append("Virtual serial restore was not observed")
        if app.vfd.state.lines[0] != b"STUDIO SMOKE    ":
            errors.append("Text state did not update")
        if len(app.notebook.tabs()) != 6:
            errors.append("Expected six Studio workspaces")
    finally:
        app.scheduler.close()
        app.vfd.worker.shutdown()
        app.destroy()
    report = {"gui": "passed" if not errors else "failed", "errors": errors}
    try:
        report["windows_media"] = (
            "passed" if "active" in windows_media() else "missing media state"
        )
    except Exception as exc:  # noqa: BLE001 - optional platform diagnostic
        report["windows_media"] = f"{type(exc).__name__}: {exc}"

    capture = Capture("Desktop loopback")
    try:
        result = capture.frames.get(timeout=5)
        report["loopback"] = result if isinstance(result, str) else "passed"
    except Empty:
        report["loopback"] = "No loopback sample within five seconds"
    finally:
        capture.stop.set()
    Path(output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return int(bool(errors))

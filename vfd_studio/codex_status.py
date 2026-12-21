import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

EVENTS = {
    "UserPromptSubmit": "WORKING",
    "Stop": "TURN COMPLETE",
    "Interrupt": "INTERRUPTED",
}


def main():
    event = json.load(sys.stdin)
    status = EVENTS.get(event.get("hook_event_name"))
    if status is None:
        return
    root = (
        Path(
            os.environ.get("LOCALAPPDATA")
            or os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
        )
        / "MD8800 VFD Studio"
    )
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=root, delete=False
    ) as file:
        json.dump(
            {
                "status": status,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
            },
            file,
        )
        name = file.name
    try:
        os.replace(name, root / "codex-status.json")
    finally:
        Path(name).unlink(missing_ok=True)


if __name__ == "__main__":
    main()

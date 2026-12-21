"""Optional data providers and display rules. Providers run outside the UI thread."""

import importlib.util
import json
import operator
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

try:
    import psutil
except ImportError:
    psutil = None

HAVE_PSUTIL = psutil is not None


def json_source(location):
    if location.lower().startswith(("http://", "https://")):
        with urlopen(location, timeout=3) as response:
            data = response.read(1_000_001)
    else:
        with open(location, "rb") as file:
            data = file.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError("JSON source exceeds 1 MB")
    return json.loads(data)


def resolve(data, field):
    if isinstance(data, dict) and field in data:
        return data[field]
    for part in field.split(".") if field else ():
        data = data[int(part)] if isinstance(data, list) else data[part]
    return data


def computer():
    if psutil is None:
        raise ImportError("Install psutil to sample system metrics")

    memory = psutil.virtual_memory()
    network = psutil.net_io_counters()
    disk = psutil.disk_usage(os.path.abspath(os.sep))
    return {
        "cpu": psutil.cpu_percent(interval=0.1),
        "memory": memory.percent,
        "disk": disk.percent,
        "net_sent": network.bytes_sent if network else 0,
        "net_received": network.bytes_recv if network else 0,
        "load": os.getloadavg()[0] if hasattr(os, "getloadavg") else None,
    }


def hardware_monitor(location):
    def sensors(node):
        if "SensorId" in node:
            yield node["SensorId"], node.get("RawValue", node.get("Value"))
        for child in node.get("Children", ()):
            yield from sensors(child)

    return dict(sensors(json_source(location)))


def read_plugin(path):
    return read_callable(path, "sample")


def read_callable(path, function):
    spec = importlib.util.spec_from_file_location("vfd_user_plugin", Path(path))
    if spec is None or spec.loader is None:
        raise ValueError("Select a Python plugin")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    callback = getattr(module, function, None)
    if not callable(callback):
        raise TypeError(f"A plugin must define {function}()")
    return callback


OPERATIONS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "=": operator.eq,
}
TARGETS = (
    "Line 1",
    "Line 2",
    "Brightness",
    "Volume bars",
    "Red bars",
    "USB icon",
    "Matrix",
    "Progress graph",
    "Mute icon",
    "Music icon",
    "Alert",
    "Scene switch",
)


@dataclass(frozen=True)
class Rule:
    field: str
    target: str
    condition: str = "Always"
    threshold: float = 0.0
    priority: int = 0
    template: str = "{value}"

    def match(self, data):
        value = resolve(data, self.field)
        if self.condition == "Always" or OPERATIONS[self.condition](
            float(value), self.threshold
        ):
            if self.target == "Scene switch":
                return self.template
            return (
                self.template.format(value=value)
                if self.target.startswith("Line") or self.target == "Alert"
                else value
            )
        return None


def mapped_values(data, rules):
    result = {}
    for rule in sorted(rules, key=lambda rule: rule.priority, reverse=True):
        if rule.target not in result:
            value = rule.match(data)
            if value is not None:
                result[rule.target] = value
    return result


def clock_source():
    now = datetime.now()
    return {
        "time": now.strftime("%H:%M:%S"),
        "date": now.strftime("%Y-%m-%d"),
        "hour": now.hour,
        "minute": now.minute,
        "second": now.second,
    }


def websocket_source(location):
    from websockets.sync.client import connect

    with connect(
        location, open_timeout=3, close_timeout=1, max_size=1_000_000
    ) as stream:
        return json.loads(stream.recv(timeout=3))


def mqtt_source(location):
    from time import monotonic
    from urllib.parse import unquote, urlsplit

    import paho.mqtt.client as mqtt

    url = urlsplit(location)
    if url.scheme not in ("mqtt", "mqtts") or not url.hostname or len(url.path) < 2:
        raise ValueError("Use mqtt[s]://host[:port]/topic")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect_timeout = 3.0
    if url.scheme == "mqtts":
        client.tls_set()
    if url.username:
        client.username_pw_set(unquote(url.username), unquote(url.password or ""))
    payloads = []
    failures = []

    def subscribed(connection, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            failures.append(str(reason_code))
        else:
            connection.subscribe(unquote(url.path[1:]))

    client.on_connect = subscribed
    client.on_message = lambda _c, _u, message: payloads.append(message.payload)
    try:
        client.connect(
            url.hostname, url.port or (8883 if url.scheme == "mqtts" else 1883), 15
        )
        deadline = monotonic() + 3
        while not payloads and not failures and monotonic() < deadline:
            if client.loop(timeout=0.25) != mqtt.MQTT_ERR_SUCCESS:
                break
        if not payloads:
            raise TimeoutError(
                failures[0] if failures else "No MQTT message received within 3 seconds"
            )
        data = payloads[0]
        if len(data) > 1_000_000:
            raise ValueError("MQTT message exceeds 1 MB")
        try:
            return json.loads(data)
        except (ValueError, UnicodeError):
            return {"value": data.decode("utf-8", errors="replace")}
    finally:
        client.disconnect()


def weather(location):
    from urllib.parse import urlencode

    latitude, longitude = map(float, location.split(","))
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Provide latitude, longitude in decimal degrees")
    query = urlencode(
        {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
        }
    )
    return json_source("https://api.open-meteo.com/v1/forecast?" + query)["current"]


def tcp_latency(location):
    import socket
    from time import monotonic
    from urllib.parse import urlsplit

    target = urlsplit("//" + location)
    if not target.hostname or not target.port:
        raise ValueError("Provide one host and port, for example optiplex.local:22")
    before = monotonic()
    with socket.create_connection((target.hostname, target.port), timeout=2):
        return {"latency_ms": (monotonic() - before) * 1000, "available": True}


def download_progress(location):
    filename, expected = location.rsplit("|", 1)
    target = int(expected)
    if target <= 0:
        raise ValueError("Provide file path | expected size in bytes")
    size = Path(filename.strip()).stat().st_size
    return {
        "bytes": size,
        "total_bytes": target,
        "percent": min(100, size * 100 / target),
    }


def wifi_status():
    import subprocess
    import sys

    if sys.platform == "win32":
        result = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            check=True,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        fields = {}
        for line in result.stdout.splitlines():
            key, separator, value = line.partition(":")
            if separator:
                fields[key.strip().lower()] = value.strip()
        if "ssid" not in fields:
            raise RuntimeError(
                "No readable Wi-Fi interface (check location permissions and locale)"
            )
        return {
            "ssid": fields["ssid"],
            "signal_percent": int(fields["signal"].rstrip("%")),
            "state": fields.get("state", ""),
        }
    result = subprocess.run(
        [
            "nmcli",
            "-t",
            "--escape",
            "no",
            "-f",
            "ACTIVE,SIGNAL,SSID",
            "device",
            "wifi",
            "list",
            "--rescan",
            "no",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=3,
    )
    for line in result.stdout.splitlines():
        active, level, ssid = line.split(":", 2)
        if active == "yes":
            return {"ssid": ssid, "signal_percent": int(level), "state": "connected"}
    raise RuntimeError("No active Wi-Fi connection reported by NetworkManager")

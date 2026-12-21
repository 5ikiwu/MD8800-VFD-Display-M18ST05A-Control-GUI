"""Read-only Windows media session and endpoint volume provider."""

import asyncio
import sys
from datetime import datetime


async def _session():
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager,
    )

    manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
    session = manager.get_current_session()
    if session is None:
        return {
            "title": "",
            "artist": "",
            "status": "NO SESSION",
            "active": False,
            "position": 0.0,
            "duration": 0.0,
            "progress": 0.0,
            "app": "",
        }
    properties = await session.try_get_media_properties_async()
    playback = session.get_playback_info()
    timeline = session.get_timeline_properties()
    status = playback.playback_status.name
    position = (timeline.position - timeline.start_time).total_seconds()
    duration = max(0, (timeline.end_time - timeline.start_time).total_seconds())
    if status == "PLAYING" and timeline.last_updated_time.tzinfo is not None:
        elapsed = (
            datetime.now(timeline.last_updated_time.tzinfo) - timeline.last_updated_time
        ).total_seconds()
        if 0 <= elapsed <= 3600:
            position += elapsed * (playback.playback_rate or 1)
    position = max(0, min(position, duration)) if duration else max(0, position)
    return {
        "title": properties.title,
        "artist": properties.artist,
        "status": status,
        "active": True,
        "position": position,
        "duration": duration,
        "progress": position / duration if duration else 0.0,
        "app": session.source_app_user_model_id,
    }


async def _session_with_timeout():
    return await asyncio.wait_for(_session(), timeout=3.0)


def windows_media():
    if sys.platform != "win32":
        raise RuntimeError("System media sessions require Windows 10 or later")
    data = asyncio.run(_session_with_timeout())
    # pycaw uses COM on the calling thread. Explicitly initialize worker threads.
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        try:
            endpoint = AudioUtilities.GetSpeakers().EndpointVolume
            data["volume"] = endpoint.GetMasterVolumeLevelScalar()
            data["muted"] = bool(endpoint.GetMute())
        except (OSError, AttributeError):
            data["volume"] = data["muted"] = None
    finally:
        comtypes.CoUninitialize()
    return data

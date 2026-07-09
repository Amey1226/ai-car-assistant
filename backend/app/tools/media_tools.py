"""Music playback tool over a small simulated library."""
from app.services import vehicle
from app.can import messages as msg
from app.can.bus import CANFrame, get_bus

_LIBRARY = {
    "jazz": ["Take Five - Dave Brubeck", "So What - Miles Davis", "Feeling Good - Nina Simone"],
    "rock": ["Bohemian Rhapsody - Queen", "Back In Black - AC/DC", "Hotel California - Eagles"],
    "pop": ["Blinding Lights - The Weeknd", "Levitating - Dua Lipa", "As It Was - Harry Styles"],
    "classical": ["Clair de Lune - Debussy", "Nocturne Op.9 No.2 - Chopin", "Four Seasons: Spring - Vivaldi"],
    "lofi": ["Snowman - WYS", "Affection - Jinsang", "Cotton Cloud - Fakear"],
}


def _playlist(genre: str | None) -> tuple[str, list[str]]:
    if genre and genre.lower() in _LIBRARY:
        return genre.lower(), _LIBRARY[genre.lower()]
    return "pop", _LIBRARY["pop"]


def music_control(args: dict) -> dict:
    action = args.get("action")
    state = vehicle.get_state()
    music = dict(state.get("music") or {})
    genre, tracks = _playlist(args.get("genre") or music.get("genre"))

    if action == "play":
        track = args.get("track")
        if track is None and not args.get("genre"):
            # resume what was playing only when no genre was requested
            track = music.get("track")
        if track is None:
            track = tracks[0]
        music = {"status": "playing", "track": track, "genre": genre}
    elif action == "pause":
        music["status"] = "paused"
    elif action in ("next", "previous"):
        current = music.get("track")
        idx = tracks.index(current) if current in tracks else 0
        step = 1 if action == "next" else -1
        music = {"status": "playing", "track": tracks[(idx + step) % len(tracks)], "genre": genre}
    else:
        return {"success": False, "message": f"Unknown music action: {action}"}

    get_bus().send(CANFrame(msg.MEDIA_CMD,
        msg.encode_media_cmd(action, args.get("genre") or music.get("genre"))))
    vehicle.update_state({"music": music})
    suffix = f": {music['track']}" if music.get("track") and music["status"] == "playing" else ""
    return {"success": True, "message": f"Music {music['status']}{suffix}.",
            "state": {"music": music}}

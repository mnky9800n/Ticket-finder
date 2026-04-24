import base64
import os
import requests
from urllib.parse import urlencode
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "")
CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("SPOTIFY_REDIRECT_URI", "http://localhost:8000/auth/callback")
SCOPES = "user-top-read user-read-recently-played playlist-read-private"

_API = "https://api.spotify.com/v1"
_TOKEN_URL = "https://accounts.spotify.com/api/token"


def _auth_header() -> str:
    raw = f"{CLIENT_ID}:{CLIENT_SECRET}"
    return "Basic " + base64.b64encode(raw.encode()).decode()


def get_auth_url(state: str | None = None) -> str:
    params: dict = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "show_dialog": "true",
    }
    if state:
        params["state"] = state
    return f"https://accounts.spotify.com/authorize?{urlencode(params)}"


def exchange_code(code: str) -> dict:
    resp = requests.post(
        _TOKEN_URL,
        headers={"Authorization": _auth_header()},
        data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT_URI},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def refresh_access_token(refresh_token: str) -> dict:
    resp = requests.post(
        _TOKEN_URL,
        headers={"Authorization": _auth_header()},
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def _get(endpoint: str, token: str, params: dict | None = None) -> dict:
    resp = requests.get(
        f"{_API}{endpoint}",
        headers={"Authorization": f"Bearer {token}"},
        params=params or {},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def get_user_artists(access_token: str) -> list[tuple[str, str]]:
    """Return [(name, spotify_id)] gathered from top artists, recent plays, and playlists."""
    artists: dict[str, str] = {}  # spotify_id -> name

    for term in ("short_term", "medium_term", "long_term"):
        try:
            data = _get("/me/top/artists", access_token, {"limit": 50, "time_range": term})
            for item in data.get("items", []):
                artists[item["id"]] = item["name"]
        except Exception:
            pass

    try:
        data = _get("/me/player/recently-played", access_token, {"limit": 50})
        for item in data.get("items", []):
            for a in item.get("track", {}).get("artists", []):
                if a.get("id"):
                    artists[a["id"]] = a["name"]
    except Exception:
        pass

    try:
        pl_data = _get("/me/playlists", access_token, {"limit": 20})
        for playlist in pl_data.get("items") or []:
            if not playlist:
                continue
            try:
                tracks = _get(
                    f"/playlists/{playlist['id']}/tracks",
                    access_token,
                    {"limit": 50, "fields": "items(track(artists(id,name)))"},
                )
                for item in tracks.get("items") or []:
                    if not item or not item.get("track"):
                        continue
                    for a in item["track"].get("artists", []):
                        if a.get("id"):
                            artists[a["id"]] = a["name"]
            except Exception:
                pass
    except Exception:
        pass

    return [(name, sid) for sid, name in artists.items()]

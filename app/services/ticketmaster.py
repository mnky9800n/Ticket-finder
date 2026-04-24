import os
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("TICKETMASTER_API_KEY", "")
_BASE = "https://app.ticketmaster.com/discovery/v2"


def search_events(artist_name: str, city: str, days_ahead: int = 30) -> list[dict]:
    if not API_KEY:
        return []

    start = datetime.utcnow().strftime("%Y-%m-%dT00:00:00Z")
    end = (datetime.utcnow() + timedelta(days=days_ahead)).strftime("%Y-%m-%dT23:59:59Z")

    try:
        resp = requests.get(
            f"{_BASE}/events.json",
            params={
                "apikey": API_KEY,
                "keyword": artist_name,
                "city": city,
                "startDateTime": start,
                "endDateTime": end,
                "classificationName": "music",
                "size": 5,
                "sort": "date,asc",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        return []

    events = []
    for event in data.get("_embedded", {}).get("events", []):
        venue = (event.get("_embedded", {}).get("venues") or [{}])[0]
        events.append({
            "name": event.get("name"),
            "date": event.get("dates", {}).get("start", {}).get("dateTime"),
            "venue_name": venue.get("name"),
            "venue_city": venue.get("city", {}).get("name"),
            "venue_state": venue.get("state", {}).get("stateCode"),
            "url": event.get("url"),
            "artist": artist_name,
        })
    return events


def search_all_artists(artist_names: list[str], city: str) -> list[dict]:
    """Search events for multiple artists, dedup, sort by date."""
    all_events: list[dict] = []
    seen: set[str] = set()

    for artist in artist_names:
        for event in search_events(artist, city):
            key = f"{event['name']}|{event['date']}"
            if key not in seen:
                seen.add(key)
                all_events.append(event)

    all_events.sort(key=lambda e: e.get("date") or "")
    return all_events

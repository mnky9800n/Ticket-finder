from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from .database import SessionLocal
from . import models
from .services import spotify as spotify_svc
from .services import ticketmaster as tm_svc
from .services import email_service


def run_weekly_digest() -> None:
    print(f"[scheduler] Weekly digest started at {datetime.utcnow().isoformat()}")
    db = SessionLocal()
    try:
        users = (
            db.query(models.User)
            .filter(
                models.User.active == True,
                models.User.spotify_connected == True,
                models.User.spotify_refresh_token != None,
            )
            .all()
        )
        print(f"[scheduler] Processing {len(users)} user(s)")
        for user in users:
            try:
                _process_user(db, user)
            except Exception as exc:
                print(f"[scheduler] Error for {user.email}: {exc}")
    finally:
        db.close()


def _process_user(db, user: models.User) -> None:
    print(f"[scheduler] Processing {user.email}")

    # Refresh Spotify token
    try:
        token = spotify_svc.refresh_access_token(user.spotify_refresh_token)
        user.spotify_access_token = token["access_token"]
        if "refresh_token" in token:
            user.spotify_refresh_token = token["refresh_token"]
        user.spotify_token_expires = datetime.utcnow() + timedelta(
            seconds=token.get("expires_in", 3600)
        )
        db.commit()
    except Exception as exc:
        print(f"[scheduler] Token refresh failed for {user.email}: {exc}")
        return

    artist_data = spotify_svc.get_user_artists(user.spotify_access_token)
    _upsert_artists(db, user, artist_data)

    artist_names = [name for name, _ in artist_data]
    events = tm_svc.search_all_artists(artist_names[:25], user.location)
    print(f"[scheduler] Found {len(events)} event(s) for {user.email}")

    sent = email_service.send_concert_email(user.email, user.location, events)

    if sent:
        for event in events:
            db.add(
                models.NotificationLog(
                    user_id=user.id,
                    event_name=event.get("name"),
                    artist_name=event.get("artist"),
                    venue=event.get("venue_name"),
                    email_sent=True,
                )
            )
        db.commit()


def _upsert_artists(db, user: models.User, artist_data: list[tuple[str, str]]) -> None:
    existing_ids = {a.spotify_id for a in user.artists}
    for name, sid in artist_data:
        if sid in existing_ids:
            continue
        artist = db.query(models.Artist).filter_by(spotify_id=sid).first()
        if not artist:
            artist = models.Artist(name=name, spotify_id=sid)
            db.add(artist)
            db.flush()
        user.artists.append(artist)
        existing_ids.add(sid)
    db.commit()


def create_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        run_weekly_digest,
        CronTrigger(day_of_week="sun", hour=9, minute=0),
        id="weekly_digest",
        replace_existing=True,
    )
    return scheduler


# Expose process_user for manual trigger from API
def process_user_now(db, user: models.User) -> None:
    _process_user(db, user)

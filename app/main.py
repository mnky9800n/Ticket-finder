from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .database import engine, get_db
from . import models
from .services import spotify as spotify_svc
from .services import ticketmaster as tm_svc
from .scheduler import create_scheduler, process_user_now

models.Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = create_scheduler()
    scheduler.start()
    yield
    scheduler.shutdown()


app = FastAPI(title="Concert Finder", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


# ── Helpers ─────────────────────────────────────────────────────────────────

def _get_user(session_token: Optional[str], db: Session) -> models.User:
    if not session_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = db.query(models.User).filter_by(session_token=session_token).first()
    if not user:
        raise HTTPException(status_code=401, detail="Session not found")
    return user


# ── Pages ────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    with open("static/index.html") as f:
        return f.read()


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard():
    with open("static/dashboard.html") as f:
        return f.read()


# ── Auth ─────────────────────────────────────────────────────────────────────

class SignupRequest(BaseModel):
    email: str
    location: str


@app.post("/api/signup")
async def signup(
    body: SignupRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    email = body.email.strip().lower()
    location = body.location.strip()
    if not email or not location:
        raise HTTPException(status_code=400, detail="Email and location are required")

    user = db.query(models.User).filter_by(email=email).first()
    if not user:
        user = models.User(email=email, location=location)
        db.add(user)
        db.commit()
        db.refresh(user)

    response.set_cookie(
        "session_token", user.session_token,
        max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax",
    )
    return {"spotify_connected": user.spotify_connected, "token": user.session_token}


@app.get("/auth/spotify")
async def start_spotify_auth(session_token: Optional[str] = Cookie(None)):
    if not session_token:
        return RedirectResponse("/?error=signup_first")
    return RedirectResponse(spotify_svc.get_auth_url(state=session_token))


@app.get("/auth/callback")
async def spotify_callback(
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if error or not code:
        return RedirectResponse("/dashboard?error=spotify_denied")

    user = db.query(models.User).filter_by(session_token=state).first()
    if not user:
        return RedirectResponse("/?error=session_expired")

    try:
        token = spotify_svc.exchange_code(code)
        user.spotify_access_token = token["access_token"]
        user.spotify_refresh_token = token.get("refresh_token")
        user.spotify_token_expires = datetime.utcnow() + timedelta(
            seconds=token.get("expires_in", 3600)
        )
        user.spotify_connected = True
        db.commit()

        artist_data = spotify_svc.get_user_artists(user.spotify_access_token)
        from .scheduler import _upsert_artists
        _upsert_artists(db, user, artist_data)
    except Exception as exc:
        print(f"Spotify callback error: {exc}")
        return RedirectResponse("/dashboard?error=spotify_failed")

    resp = RedirectResponse("/dashboard?connected=true")
    resp.set_cookie(
        "session_token", state,
        max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax",
    )
    return resp


# ── API ───────────────────────────────────────────────────────────────────────

@app.get("/api/me")
async def get_me(
    session_token: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    user = _get_user(session_token, db)
    return {
        "email": user.email,
        "location": user.location,
        "spotify_connected": user.spotify_connected,
        "artists": [{"name": a.name, "id": a.spotify_id} for a in user.artists],
    }


@app.get("/api/events")
async def get_events(
    session_token: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    user = _get_user(session_token, db)
    if not user.artists:
        return {"events": [], "artists_searched": 0}

    names = [a.name for a in user.artists[:25]]
    events = tm_svc.search_all_artists(names, user.location)
    return {"events": events, "artists_searched": len(names)}


@app.post("/api/trigger-digest")
async def trigger_digest(
    session_token: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    user = _get_user(session_token, db)
    if not user.spotify_connected:
        raise HTTPException(status_code=400, detail="Spotify not connected")
    process_user_now(db, user)
    return {"message": "Digest sent — check your inbox!"}


@app.delete("/api/unsubscribe")
async def unsubscribe(
    session_token: Optional[str] = Cookie(None),
    db: Session = Depends(get_db),
):
    user = _get_user(session_token, db)
    user.active = False
    db.commit()
    return {"message": "Unsubscribed"}

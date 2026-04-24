from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Table, ForeignKey,
)
from sqlalchemy.orm import relationship
from datetime import datetime
import uuid

from .database import Base

user_artist = Table(
    "user_artist",
    Base.metadata,
    Column("user_id", Integer, ForeignKey("users.id")),
    Column("artist_id", Integer, ForeignKey("artists.id")),
)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    location = Column(String, nullable=False)
    session_token = Column(String, unique=True, default=lambda: str(uuid.uuid4()))
    spotify_access_token = Column(Text, nullable=True)
    spotify_refresh_token = Column(Text, nullable=True)
    spotify_token_expires = Column(DateTime, nullable=True)
    spotify_connected = Column(Boolean, default=False)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    artists = relationship("Artist", secondary=user_artist, back_populates="users")
    notification_logs = relationship("NotificationLog", back_populates="user")


class Artist(Base):
    __tablename__ = "artists"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    spotify_id = Column(String, unique=True, nullable=False)

    users = relationship("User", secondary=user_artist, back_populates="artists")


class NotificationLog(Base):
    __tablename__ = "notification_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    event_name = Column(String)
    artist_name = Column(String)
    venue = Column(String)
    event_date = Column(DateTime, nullable=True)
    email_sent = Column(Boolean, default=False)
    sent_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="notification_logs")

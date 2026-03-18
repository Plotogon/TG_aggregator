from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from tg_aggregator.database import Base
from datetime import datetime


class Channel(Base):
    __tablename__ = "channels"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    type = Column(String)  # discounts, articles, deals, news, ai
    active = Column(Boolean, default=True)

    filters = relationship("Filter", back_populates="channel", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="channel", cascade="all, delete-orphan")


class Filter(Base):
    __tablename__ = "filters"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(Integer, ForeignKey("channels.id"))
    type = Column(String)  # keyword, domain
    keyword = Column(String)
    enabled = Column(Boolean, default=True)

    channel = relationship("Channel", back_populates="filters")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    channel_id = Column(Integer, ForeignKey("channels.id"))
    text = Column(String)
    url = Column(String)
    timestamp = Column(DateTime, default=datetime.utcnow)
    sent_to_user = Column(Boolean, default=False)
    # Reliable deduplication: store the original Telegram message ID
    telegram_message_id = Column(Integer, nullable=True)

    channel = relationship("Channel", back_populates="messages")


class Settings(Base):
    """Key/value store for runtime settings that survive restarts."""
    __tablename__ = "settings"

    key = Column(String, primary_key=True, index=True)
    value = Column(String, nullable=True)

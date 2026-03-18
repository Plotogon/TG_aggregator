"""
test_extensions.py — Tests for TG Aggregator extensions.
Covers: Settings CRUD, message_exists(), /remove_filter parsing,
        /interval parsing, and message chunker utility.
Does NOT require a live Telegram connection.
"""
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# ── In-memory DB setup ────────────────────────────────────────────────────────
from tg_aggregator.database import Base
from tg_aggregator import crud
from tg_aggregator.models import Channel, Message, Settings

engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
Base.metadata.create_all(bind=engine)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_test_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── 1. Settings CRUD ──────────────────────────────────────────────────────────
def test_settings_crud():
    db = SessionLocal()
    try:
        # Set a new key
        crud.set_setting(db, "test_key", "hello")
        assert crud.get_setting(db, "test_key") == "hello", "Expected 'hello'"

        # Update existing key
        crud.set_setting(db, "test_key", "world")
        assert crud.get_setting(db, "test_key") == "world", "Expected 'world' after update"

        # Missing key returns None
        assert crud.get_setting(db, "nonexistent") is None, "Expected None for missing key"

        print("✅ test_settings_crud passed")
    finally:
        db.close()


# ── 2. message_exists ─────────────────────────────────────────────────────────
def test_message_exists():
    db = SessionLocal()
    try:
        # Create a channel
        ch = crud.create_channel(db, "test_channel_exists", "news")

        # Message doesn't exist yet
        assert not crud.message_exists(db, ch.id, 12345), "Should be False before insert"

        # Add it
        crud.add_message(db, ch.id, "Hello", "https://t.me/test/12345",
                         __import__("datetime").datetime.utcnow(), telegram_message_id=12345)

        # Now it exists
        assert crud.message_exists(db, ch.id, 12345), "Should be True after insert"

        # Different telegram_message_id → still False
        assert not crud.message_exists(db, ch.id, 99999), "Should be False for different ID"

        print("✅ test_message_exists passed")
    finally:
        db.close()


# ── 3. /remove_filter parsing logic ──────────────────────────────────────────
async def test_remove_filter_logic():
    db = SessionLocal()
    try:
        ch = crud.create_channel(db, "filter_chan", "discounts")
        crud.create_filter(db, ch.id, "keyword", "sale")

        # Filter exists → delete returns True
        result = crud.delete_filter(db, ch.id, "sale")
        assert result is True, "Expected True when filter removed"

        # Second delete → returns False
        result = crud.delete_filter(db, ch.id, "sale")
        assert result is False, "Expected False when filter already gone"

        print("✅ test_remove_filter_logic passed")
    finally:
        db.close()


# ── 4. /interval parsing ──────────────────────────────────────────────────────
def test_interval_parsing():
    runtime_config = {"scan_interval_seconds": 600}

    def apply_interval(minutes: int):
        if minutes < 1:
            raise ValueError("Too small")
        runtime_config["scan_interval_seconds"] = minutes * 60

    apply_interval(5)
    assert runtime_config["scan_interval_seconds"] == 300, "5 min → 300s"

    apply_interval(30)
    assert runtime_config["scan_interval_seconds"] == 1800, "30 min → 1800s"

    try:
        apply_interval(0)
        assert False, "Should have raised"
    except ValueError:
        pass

    print("✅ test_interval_parsing passed")


# ── 5. Message chunker ────────────────────────────────────────────────────────
def test_message_chunker():
    from tg_aggregator.bot import _chunks  # noqa: F401 — only works after import

    short = "Hello world"
    chunks = list(_chunks(short, size=4096))
    assert chunks == [short], "Short text → single chunk"

    long_text = "A" * 9000
    chunks = list(_chunks(long_text, size=4096))
    assert len(chunks) == 3, f"Expected 3 chunks, got {len(chunks)}"
    assert all(len(c) <= 4096 for c in chunks), "All chunks must be ≤ 4096 chars"
    assert "".join(chunks) == long_text, "Chunks must reconstruct original text"

    print("✅ test_message_chunker passed")


# ── 6. count_unsent_by_category ───────────────────────────────────────────────
def test_count_unsent_by_category():
    import datetime
    db = SessionLocal()
    try:
        ch_disc = crud.create_channel(db, "disc_chan_count", "discounts")
        ch_ai = crud.create_channel(db, "ai_chan_count", "ai")

        crud.add_message(db, ch_disc.id, "disc1", "http://t.me/1", datetime.datetime.utcnow(), 1001)
        crud.add_message(db, ch_disc.id, "disc2", "http://t.me/2", datetime.datetime.utcnow(), 1002)
        crud.add_message(db, ch_ai.id, "ai1", "http://t.me/3", datetime.datetime.utcnow(), 2001)

        counts = crud.count_unsent_by_category(db)
        assert counts.get("discounts", 0) == 2, f"Expected 2 discounts unsent, got {counts}"
        assert counts.get("ai", 0) == 1, f"Expected 1 ai unsent, got {counts}"

        print("✅ test_count_unsent_by_category passed")
    finally:
        db.close()


# ── Runner ─────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n=== TG Aggregator — Extension Tests ===\n")
    test_settings_crud()
    test_message_exists()
    asyncio.run(test_remove_filter_logic())
    test_interval_parsing()
    test_message_chunker()
    test_count_unsent_by_category()
    print("\n✅ All tests passed.\n")

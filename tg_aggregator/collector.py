import asyncio
from telethon import TelegramClient
from telethon.tl.types import Message as TelethonMessage
from tg_aggregator.config import API_ID, API_HASH
from tg_aggregator.database import get_db
from tg_aggregator import crud
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DOMAIN_ALIASES = {
    'amazon': ['amzn', 'amazon'],
    'youtube': ['youtu.be', 'youtube'],
    # Add more here as needed
}

from datetime import datetime, timedelta, timezone


def _chunk_text(text: str, limit: int = 4096):
    """Split a long text into Telegram-safe chunks."""
    return [text[i:i + limit] for i in range(0, len(text), limit)]


async def process_channel(client: TelegramClient, channel_name: str,
                          time_limit: timedelta = None):
    """
    Process a single channel. Opens and closes its own DB session so that
    multiple channels can be processed without sharing session state.
    """
    db = next(get_db())
    try:
        channel = crud.get_channel_by_name(db, channel_name)
        if not channel or not channel.active:
            return

        # Resolve entity
        entity = await client.get_entity(channel_name)

        # Collect messages
        messages = []
        if time_limit:
            limit_date = datetime.now(timezone.utc) - time_limit
            async for msg in client.iter_messages(entity, offset_date=None, reverse=False):
                if msg.date < limit_date:
                    break
                messages.append(msg)
        else:
            # Default: last 20 messages
            messages = await client.get_messages(entity, limit=20)

        filters = crud.get_filters_by_channel(db, channel.id)

        for msg in messages:
            if not msg.text:
                continue

            # ── Deduplication by Telegram message ID ────────────────────────
            if crud.message_exists(db, channel.id, msg.id):
                continue

            # ── Filter logic ─────────────────────────────────────────────────
            if not filters:
                # No filters → capture everything from this channel
                matches = True
            else:
                matches = False
                for f in filters:
                    if not f.enabled:
                        continue

                    if f.type == 'keyword':
                        if f.keyword.lower() in msg.text.lower():
                            matches = True
                            break

                    elif f.type == 'domain':
                        keywords_to_check = DOMAIN_ALIASES.get(
                            f.keyword.lower(), [f.keyword.lower()]
                        )
                        if any(kw in msg.text.lower() for kw in keywords_to_check):
                            matches = True
                            break

            if not matches:
                continue

            url = f"https://t.me/{channel_name}/{msg.id}"
            crud.add_message(
                db, channel.id, msg.text, url, msg.date,
                telegram_message_id=msg.id,
            )
            logger.info(f"Saved message from {channel_name}: {msg.text[:50]}...")

    except Exception as e:
        logger.error(f"Error processing channel {channel_name}: {e}")
    finally:
        db.close()


async def run_collector_cycle(client: TelegramClient, time_limit: timedelta = None):
    db = next(get_db())
    try:
        channels = crud.get_all_channels(db)
    finally:
        db.close()

    for channel in channels:
        logger.info(f"Checking channel: {channel.name}")
        await process_channel(client, channel.name, time_limit)

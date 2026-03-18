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

# This client will be used for scraping. 
# It can be the same as the bot client or a separate user client if needed.
# For simplicity, we'll assume it's a client running as a user or bot.
# If running as a bot, it might not be able to read history of some channels unless added.
# The requirements suggest "Telethon or Pyrogram", implying getting messages.

from datetime import datetime, timedelta, timezone

async def process_channel(client: TelegramClient, channel_name: str, db, time_limit: timedelta = None):
    channel = crud.get_channel_by_name(db, channel_name)
    if not channel or not channel.active:
        return

    try:
        # Get entity (resolve username)
        entity = await client.get_entity(channel_name)
        
        # If time_limit is set, we need to iterate until we hit the date
        messages = []
        if time_limit:
             # Calculate offset date
             # Telethon messages have timezone info (UTC usually)
             limit_date = datetime.now(timezone.utc) - time_limit
             
             # Fetch messages with valid offset
             # destructively iterating might be slow if history is huge, but for "12 hours" it's fine.
             async for msg in client.iter_messages(entity, offset_date=None, reverse=False):
                 if msg.date < limit_date:
                     break
                 messages.append(msg)
        else:
            # Default behavior: last 20 messages
            messages = await client.get_messages(entity, limit=20)
        
        filters = crud.get_filters_by_channel(db, channel.id)
        
        for msg in messages:
            if not msg.text:
                continue
                
            # Filter Logic
            matches = False
            if not filters:
                # If no filters, maybe we want all? Or none? 
                # Requirement says "filters: what to extract". 
                # If no filters are defined, we probably skip, OR we treat the channel type as a global filter.
                # Let's assume if no filters, we don't save anything, UNLESS we want to capture everything.
                # But requirement says "filters... keyword... enabled".
                # Let's implement: if filters exist, match any.
                pass
            
            for f in filters:
                if not f.enabled:
                    continue
                
                if f.type == 'keyword':
                    if f.keyword.lower() in msg.text.lower():
                        matches = True
                        break
                elif f.type == 'domain':
                    # Check for links in message entities or text
                    # Handle aliases
                    keywords_to_check = DOMAIN_ALIASES.get(f.keyword.lower(), [f.keyword.lower()])
                    
                    msg_text_lower = msg.text.lower()
                    for kw in keywords_to_check:
                        if kw in msg_text_lower: # Simplified domain check
                            matches = True
                            break
                    if matches:
                        break
            
            if filters and not matches:
                continue

            # If no filters, do we save? 
            # If the channel type is 'ai', maybe we save all?
            # Let's assume: matches = True if filters exist and match, OR if no filters exist (capture all? risky).
            # Safety: only save if matches filter OR if explicit allow. 
            # Let's imply: if 0 filters, we assume the user wants everything from this channel 
            # (since they added it to the aggregator).
            if not filters:
                matches = True

            if matches:
                # Construct URL
                # Username might be channel_name (if it's a public channel)
                # If private, it's harder. Assume public for now.
                url = f"https://t.me/{channel_name}/{msg.id}"
                
                # Add to DB
                # crud.add_message handles basic duplicate check logic if we expanded it, 
                # but currently it just adds. 
                # We should check if message with this URL/content exists to avoid duplicates.
                # In production we'd filter by message ID or checking DB.
                # For this MVP, we'll query DB to check if exists.
                
                exists = db.query(crud.Message).filter(crud.Message.url == url).first()
                if not exists:
                    crud.add_message(db, channel.id, msg.text, url, msg.date)
                    logger.info(f"Saved message from {channel_name}: {msg.text[:30]}...")

    except Exception as e:
        logger.error(f"Error processing channel {channel_name}: {e}")

async def run_collector_cycle(client: TelegramClient, time_limit: timedelta = None):
    db = next(get_db())
    channels = crud.get_all_channels(db)
    
    for channel in channels:
        logger.info(f"Checking channel: {channel.name}")
        await process_channel(client, channel.name, db, time_limit)
    
    db.close()

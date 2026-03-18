from telethon import TelegramClient, events
from tg_aggregator.database import get_db
from tg_aggregator import crud

from tg_aggregator.collector import run_collector_cycle
import asyncio
import logging

# Global flag for auto scan
AUTO_SCAN = False
TARGET_CHAT_ID = None

async def send_unsent_messages(client: TelegramClient, chat_id):
    db = next(get_db())
    try:
        # Fetch all unsent messages (aggregated from all categories)
        # We can just get all messages with sent=False
        messages = crud.get_unsent_messages(db)
        
        if not messages:
            return 0

        logger = logging.getLogger(__name__)
        logger.info(f"Sending {len(messages)} new messages to {chat_id}")
        
        ids_to_mark = []
        for msg in messages:
            try:
                # Format: **ChannelName**: Text... [Link]
                channel = crud.get_channel_by_id(db, msg.channel_id)
                channel_name = channel.name if channel else "Unknown"
                
                text = f"**{channel_name}**\n{msg.text[:200]}...\n{msg.url}"
                await client.send_message(chat_id, text)
                ids_to_mark.append(msg.id)
                # Small delay to avoid flood wait
                await asyncio.sleep(0.5)
            except Exception as e:
                logger.error(f"Failed to send message {msg.id}: {e}")
        
        crud.mark_messages_as_sent(db, ids_to_mark)
        return len(ids_to_mark)
    finally:
        db.close()

def register_handlers(bot_client: TelegramClient, user_client: TelegramClient):
    @bot_client.on(events.NewMessage(pattern=r'/start'))
    async def start_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        await event.respond("Welcome to TG Aggregator Bot!\n"
                            "Commands:\n"
                            "/add <channel> <type> - Add a channel\n"
                            "/remove <channel> - Remove a channel\n"
                            "/channels - List channels\n"
                            "/add_filter <channel> <type> <keyword> - Add filter\n"
                            "/remove_filter <channel> <keyword> - Remove filter\n"
                            "/discount - Show discounts\n"
                            "/ai - Show AI news\n"
                            "/force <amount> <unit> - Force update (e.g., /force 12 hours)\n"
                            "/auto <on/off> - Toggle background scan")

    @bot_client.on(events.NewMessage(pattern=r'/add (?P<name>\S+) (?P<type>\S+)'))
    async def add_channel_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        name = event.pattern_match.group('name')
        channel_type = event.pattern_match.group('type')
        db = next(get_db())
        try:
            if crud.get_channel_by_name(db, name):
                await event.respond(f"Channel {name} already exists.")
            else:
                try:
                    # check with user client!
                    await user_client.get_entity(name)
                except ValueError:
                    await event.respond(f"Channel {name} not found on Telegram. Please check the username.")
                    return
                except Exception as e:
                    await event.respond(f"Error finding channel: {e}")
                    return

                crud.create_channel(db, name, channel_type)
                await event.respond(f"Channel {name} added as {channel_type}.")
        finally:
            db.close()

    @bot_client.on(events.NewMessage(pattern=r'/remove (?P<name>\S+)'))
    async def remove_channel_handler(event):
        name = event.pattern_match.group('name')
        db = next(get_db())
        try:
            if crud.delete_channel(db, name):
                await event.respond(f"Channel {name} removed.")
            else:
                await event.respond(f"Channel {name} not found.")
        finally:
            db.close()

    @bot_client.on(events.NewMessage(pattern=r'/channels'))
    async def list_channels_handler(event):
        db = next(get_db())
        try:
            channels = crud.get_all_channels(db)
            if not channels:
                await event.respond("No channels added.")
            else:
                resp_lines = []
                await event.respond("Checking channel status... please wait.")
                
                for c in channels:
                    status = ""
                    try:
                        # Check with user client
                        await user_client.get_entity(c.name)
                        status = "✅ OK"
                    except Exception:
                        status = "❌ INVALID/INACCESSIBLE"
                    
                    resp_lines.append(f"{c.name} ({c.type}) - {status}")

                resp = "\n".join(resp_lines)
                await event.respond(f"Channels:\n{resp}")
        finally:
            db.close()

    @bot_client.on(events.NewMessage(pattern=r'/add_filter (?P<channel>\S+) (?P<type>\S+) (?P<keyword>.+)'))
    async def add_filter_handler(event):
        channel_name = event.pattern_match.group('channel')
        filter_type = event.pattern_match.group('type')
        keyword = event.pattern_match.group('keyword')
        
        db = next(get_db())
        try:
            channel = crud.get_channel_by_name(db, channel_name)
            if not channel:
                await event.respond(f"Channel {channel_name} not found.")
                return
            
            crud.create_filter(db, channel.id, filter_type, keyword)
            await event.respond(f"Filter '{keyword}' added to {channel_name}.")
        finally:
            db.close()

    @bot_client.on(events.NewMessage(pattern=r'/discount'))
    async def discount_handler(event):
        db = next(get_db())
        try:
            messages = crud.get_unsent_messages(db, category='discounts')
            if not messages:
                await event.respond("No new discounts found.")
                return
            
            resp = "New Discounts:\n"
            ids_to_mark = []
            for i, msg in enumerate(messages):
                resp += f"{i+1}. {msg.text[:50]}... - {msg.url}\n"
                ids_to_mark.append(msg.id)
            
            await event.respond(resp)
            crud.mark_messages_as_sent(db, ids_to_mark)
        finally:
            db.close()

    @bot_client.on(events.NewMessage(pattern=r'/ai'))
    async def ai_handler(event):
        db = next(get_db())
        try:
            # Logic: Get messages from channels of type 'ai', OR messages where filter keyword contains 'ai' (maybe?). 
            # Requirement says "AI news". 
            # Simplest interpretation: get messages from channels with type 'ai'.
            # OR we could reuse `get_unsent_messages` with category='ai'.
            
            messages = crud.get_unsent_messages(db, category='ai')
            if not messages:
                await event.respond("No new AI news found.")
                return
            
            resp = "AI News:\n"
            ids_to_mark = []
            for i, msg in enumerate(messages):
                resp += f"{i+1}. {msg.text[:50]}... - {msg.url}\n"
                ids_to_mark.append(msg.id)
                
            await event.respond(resp)
            crud.mark_messages_as_sent(db, ids_to_mark)
        finally:
            db.close()

    @bot_client.on(events.NewMessage(pattern=r'/force (?P<amount>\d+) (?P<unit>\S+)'))
    async def force_scan_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        amount = int(event.pattern_match.group('amount'))
        unit = event.pattern_match.group('unit').lower()
        
        from datetime import timedelta
        delta = None
        
        if 'hour' in unit:
            delta = timedelta(hours=amount)
        elif 'day' in unit:
            delta = timedelta(days=amount)
        elif 'minute' in unit:
            delta = timedelta(minutes=amount)
        else:
            await event.respond("Invalid unit. Use hours, days, or minutes.")
            return

        await event.respond(f"Starting force scan for last {amount} {unit}...")
        try:
            # Pass USER CLIENT to collector!
            await run_collector_cycle(user_client, time_limit=delta)
            await event.respond("Force scan complete!")
        except Exception as e:
            await event.respond(f"Scan failed: {e}")
            
        # Send notifications
        count = await send_unsent_messages(bot_client, event.chat_id)
        if count > 0:
            await event.respond(f"Sent {count} new messages.")
        else:
            await event.respond("No new matching messages found.")

    @bot_client.on(events.NewMessage(pattern=r'/auto (?P<state>\S+)'))
    async def auto_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        state = event.pattern_match.group('state').lower()
        global AUTO_SCAN
        if state == 'on':
            AUTO_SCAN = True
            await event.respond("Auto-scan enabled (every 10 minutes).")
        elif state == 'off':
            AUTO_SCAN = False
            await event.respond("Auto-scan disabled. Use /scan to update manually.")
        else:
            await event.respond("Usage: /auto on OR /auto off")

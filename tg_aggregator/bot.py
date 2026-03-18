import asyncio
import logging
from telethon import TelegramClient, events
from tg_aggregator.database import get_db
from tg_aggregator import crud
from tg_aggregator.collector import run_collector_cycle

# Global runtime state
AUTO_SCAN = False
TARGET_CHAT_ID = None

logger = logging.getLogger(__name__)

# ── Helpers ────────────────────────────────────────────────────────────────────

TG_LIMIT = 4096  # Telegram single-message character limit


def _chunks(text: str, size: int = TG_LIMIT):
    """Yield successive chunks of 'text' up to 'size' characters."""
    for i in range(0, len(text), size):
        yield text[i:i + size]


async def _respond_long(event, text: str):
    """Send a response, splitting into multiple messages if over 4096 chars."""
    for chunk in _chunks(text):
        await event.respond(chunk)


async def send_unsent_messages(client: TelegramClient, chat_id):
    db = next(get_db())
    try:
        messages = crud.get_unsent_messages(db)
        if not messages:
            return 0

        logger.info(f"Sending {len(messages)} new messages to {chat_id}")

        ids_to_mark = []
        for msg in messages:
            try:
                channel = crud.get_channel_by_id(db, msg.channel_id)
                channel_name = channel.name if channel else "Unknown"
                text = f"**{channel_name}**\n{msg.text[:200]}...\n{msg.url}"
                await client.send_message(chat_id, text)
                ids_to_mark.append(msg.id)
                await asyncio.sleep(0.5)  # avoid flood-wait
            except Exception as e:
                logger.error(f"Failed to send message {msg.id}: {e}")

        crud.mark_messages_as_sent(db, ids_to_mark)
        return len(ids_to_mark)
    finally:
        db.close()


def _persist(key: str, value: str):
    """Persist a setting to the DB."""
    db = next(get_db())
    try:
        crud.set_setting(db, key, value)
    finally:
        db.close()


# ── Handler registration ───────────────────────────────────────────────────────

def register_handlers(bot_client: TelegramClient, user_client: TelegramClient,
                      runtime_config: dict = None):
    """
    Register all bot command handlers.

    runtime_config: shared dict from main.py (keys: scan_interval_seconds).
                    If None, commands that mutate it are silently no-ops.
    """
    if runtime_config is None:
        runtime_config = {}

    # ── /start ──────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/start'))
    async def start_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        _persist("target_chat_id", str(TARGET_CHAT_ID))
        await event.respond(
            "🤖 **TG Aggregator Bot**\n\n"
            "**Channel Management**\n"
            "/add <channel> <type> — Add a channel\n"
            "/remove <channel> — Remove a channel\n"
            "/channels — List channels with status\n\n"
            "**Filters**\n"
            "/add_filter <channel> <type> <keyword> — Add filter\n"
            "/remove_filter <channel> <keyword> — Remove filter\n\n"
            "**Digest**\n"
            "/discount — Show new discounts\n"
            "/articles — Show new articles\n"
            "/news — Show new news\n"
            "/ai — Show new AI posts\n\n"
            "**Control**\n"
            "/force <amount> <unit> — Force scan (e.g. /force 12 hours)\n"
            "/auto <on/off> — Toggle background scan\n"
            "/interval <minutes> — Set scan interval\n"
            "/status — Show system status"
        )

    # ── /add ────────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/add (?P<name>\S+) (?P<type>\S+)'))
    async def add_channel_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        _persist("target_chat_id", str(TARGET_CHAT_ID))
        name = event.pattern_match.group('name')
        channel_type = event.pattern_match.group('type')
        db = next(get_db())
        try:
            if crud.get_channel_by_name(db, name):
                await event.respond(f"Channel {name} already exists.")
            else:
                try:
                    await user_client.get_entity(name)
                except ValueError:
                    await event.respond(
                        f"Channel `{name}` not found on Telegram. Check the username."
                    )
                    return
                except Exception as e:
                    await event.respond(f"Error finding channel: {e}")
                    return
                crud.create_channel(db, name, channel_type)
                await event.respond(f"✅ Channel `{name}` added as `{channel_type}`.")
        finally:
            db.close()

    # ── /remove ─────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/remove (?P<name>\S+)'))
    async def remove_channel_handler(event):
        name = event.pattern_match.group('name')
        db = next(get_db())
        try:
            if crud.delete_channel(db, name):
                await event.respond(f"✅ Channel `{name}` removed.")
            else:
                await event.respond(f"Channel `{name}` not found.")
        finally:
            db.close()

    # ── /channels ────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/channels'))
    async def list_channels_handler(event):
        db = next(get_db())
        try:
            channels = crud.get_all_channels(db)
            if not channels:
                await event.respond("No channels added yet.")
                return

            await event.respond("Checking channel status…")

            # Check all channels concurrently instead of one-by-one
            async def check(ch):
                try:
                    await user_client.get_entity(ch.name)
                    return f"{ch.name} ({ch.type}) — ✅ OK"
                except Exception:
                    return f"{ch.name} ({ch.type}) — ❌ INACCESSIBLE"

            results = await asyncio.gather(*[check(c) for c in channels])
            await _respond_long(event, "Channels:\n" + "\n".join(results))
        finally:
            db.close()

    # ── /add_filter ──────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(
        pattern=r'/add_filter (?P<channel>\S+) (?P<type>\S+) (?P<keyword>.+)'
    ))
    async def add_filter_handler(event):
        channel_name = event.pattern_match.group('channel')
        filter_type = event.pattern_match.group('type')
        keyword = event.pattern_match.group('keyword').strip()
        db = next(get_db())
        try:
            channel = crud.get_channel_by_name(db, channel_name)
            if not channel:
                await event.respond(f"Channel `{channel_name}` not found.")
                return
            crud.create_filter(db, channel.id, filter_type, keyword)
            await event.respond(f"✅ Filter `{keyword}` ({filter_type}) added to `{channel_name}`.")
        finally:
            db.close()

    # ── /remove_filter ───────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(
        pattern=r'/remove_filter (?P<channel>\S+) (?P<keyword>.+)'
    ))
    async def remove_filter_handler(event):
        channel_name = event.pattern_match.group('channel')
        keyword = event.pattern_match.group('keyword').strip()
        db = next(get_db())
        try:
            channel = crud.get_channel_by_name(db, channel_name)
            if not channel:
                await event.respond(f"Channel `{channel_name}` not found.")
                return
            if crud.delete_filter(db, channel.id, keyword):
                await event.respond(f"✅ Filter `{keyword}` removed from `{channel_name}`.")
            else:
                await event.respond(
                    f"Filter `{keyword}` not found on `{channel_name}`."
                )
        finally:
            db.close()

    # ── Generic digest helper ─────────────────────────────────────────────────
    async def _send_digest(event, category: str, label: str):
        db = next(get_db())
        try:
            messages = crud.get_unsent_messages(db, category=category)
            if not messages:
                await event.respond(f"No new {label} found.")
                return

            ids_to_mark = []
            lines = [f"**{label}:**\n"]
            for i, msg in enumerate(messages, 1):
                lines.append(f"{i}. {msg.text[:100]}…\n{msg.url}\n")
                ids_to_mark.append(msg.id)

            await _respond_long(event, "".join(lines))
            crud.mark_messages_as_sent(db, ids_to_mark)
        finally:
            db.close()

    # ── /discount ────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/discount'))
    async def discount_handler(event):
        await _send_digest(event, 'discounts', 'Discounts')

    # ── /articles ────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/articles'))
    async def articles_handler(event):
        await _send_digest(event, 'articles', 'Articles')

    # ── /news ────────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/news'))
    async def news_handler(event):
        await _send_digest(event, 'news', 'News')

    # ── /ai ──────────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/ai'))
    async def ai_handler(event):
        await _send_digest(event, 'ai', 'AI News')

    # ── /status ──────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/status'))
    async def status_handler(event):
        db = next(get_db())
        try:
            channels = crud.get_all_channels(db)
            unsent = crud.count_unsent_by_category(db)
            interval_secs = runtime_config.get("scan_interval_seconds", 600)
            interval_min = interval_secs // 60

            unsent_lines = "\n".join(
                f"  • {cat}: {cnt}" for cat, cnt in sorted(unsent.items())
            ) or "  (none)"

            status_text = (
                f"📊 **System Status**\n\n"
                f"**Channels:** {len(channels)}\n"
                f"**AUTO_SCAN:** {'✅ on' if AUTO_SCAN else '❌ off'}\n"
                f"**Scan interval:** {interval_min} min\n"
                f"**TARGET_CHAT_ID:** {TARGET_CHAT_ID or 'not set'}\n\n"
                f"**Unsent messages by category:**\n{unsent_lines}"
            )
            await event.respond(status_text)
        finally:
            db.close()

    # ── /force ────────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(
        pattern=r'/force (?P<amount>\d+) (?P<unit>\S+)'
    ))
    async def force_scan_handler(event):
        global TARGET_CHAT_ID
        TARGET_CHAT_ID = event.chat_id
        _persist("target_chat_id", str(TARGET_CHAT_ID))
        amount = int(event.pattern_match.group('amount'))
        unit = event.pattern_match.group('unit').lower()

        from datetime import timedelta
        if 'hour' in unit:
            delta = timedelta(hours=amount)
        elif 'day' in unit:
            delta = timedelta(days=amount)
        elif 'minute' in unit:
            delta = timedelta(minutes=amount)
        else:
            await event.respond("Invalid unit. Use: hours, days, or minutes.")
            return

        await event.respond(f"🔍 Starting force scan for last {amount} {unit}…")
        try:
            await run_collector_cycle(user_client, time_limit=delta)
            await event.respond("✅ Force scan complete!")
        except Exception as e:
            await event.respond(f"❌ Scan failed: {e}")
            return

        count = await send_unsent_messages(bot_client, event.chat_id)
        if count > 0:
            await event.respond(f"📨 Sent {count} new messages.")
        else:
            await event.respond("No new matching messages found.")

    # ── /auto ────────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/auto (?P<state>\S+)'))
    async def auto_handler(event):
        global TARGET_CHAT_ID, AUTO_SCAN
        TARGET_CHAT_ID = event.chat_id
        _persist("target_chat_id", str(TARGET_CHAT_ID))
        state = event.pattern_match.group('state').lower()
        if state == 'on':
            AUTO_SCAN = True
            _persist("auto_scan", "true")
            interval_min = runtime_config.get("scan_interval_seconds", 600) // 60
            await event.respond(
                f"✅ Auto-scan enabled (every {interval_min} min)."
            )
        elif state == 'off':
            AUTO_SCAN = False
            _persist("auto_scan", "false")
            await event.respond("⏹ Auto-scan disabled. Use /force to scan manually.")
        else:
            await event.respond("Usage: /auto on  OR  /auto off")

    # ── /interval ─────────────────────────────────────────────────────────────
    @bot_client.on(events.NewMessage(pattern=r'/interval (?P<minutes>\d+)'))
    async def interval_handler(event):
        minutes = int(event.pattern_match.group('minutes'))
        if minutes < 1:
            await event.respond("Interval must be at least 1 minute.")
            return
        runtime_config["scan_interval_seconds"] = minutes * 60
        _persist("scan_interval_minutes", str(minutes))
        await event.respond(
            f"✅ Scan interval set to {minutes} minute(s). "
            f"Takes effect after the current sleep cycle."
        )

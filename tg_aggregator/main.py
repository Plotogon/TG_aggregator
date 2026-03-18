import asyncio
import logging
from telethon import TelegramClient
from tg_aggregator.config import API_ID, API_HASH, BOT_TOKEN
from tg_aggregator.database import init_db, get_db
from tg_aggregator.bot import register_handlers
from tg_aggregator.collector import run_collector_cycle
from tg_aggregator import crud
import tg_aggregator.bot as bot_module

logging.basicConfig(
    format='[%(levelname) 5s/%(asctime)s] %(name)s: %(message)s',
    level=logging.INFO,
)

# Shared mutable config so /interval can affect the running loop without restart
runtime_config = {"scan_interval_seconds": 600}


async def collector_loop(user_client, bot_client=None):
    while True:
        if bot_module.AUTO_SCAN:
            try:
                logging.info("Auto-scan started...")
                await run_collector_cycle(user_client)

                if bot_client and bot_module.TARGET_CHAT_ID:
                    logging.info(
                        f"Sending notifications to {bot_module.TARGET_CHAT_ID}..."
                    )
                    await bot_module.send_unsent_messages(
                        bot_client, bot_module.TARGET_CHAT_ID
                    )
            except Exception as e:
                logging.error(f"Error in collector loop: {e}")

        interval = runtime_config.get("scan_interval_seconds", 600)
        logging.info(f"Sleeping {interval}s until next scan cycle.")
        await asyncio.sleep(interval)


async def main():
    # ── Database ──────────────────────────────────────────────────────────────
    init_db()

    # ── Load persisted settings ───────────────────────────────────────────────
    db = next(get_db())
    try:
        target_chat_raw = crud.get_setting(db, "target_chat_id")
        auto_scan_raw = crud.get_setting(db, "auto_scan")
        interval_raw = crud.get_setting(db, "scan_interval_minutes")
    finally:
        db.close()

    if target_chat_raw:
        bot_module.TARGET_CHAT_ID = int(target_chat_raw)
        logging.info(f"Restored TARGET_CHAT_ID={bot_module.TARGET_CHAT_ID}")

    if auto_scan_raw == "true":
        bot_module.AUTO_SCAN = True
        logging.info("Restored AUTO_SCAN=True")

    if interval_raw:
        minutes = int(interval_raw)
        runtime_config["scan_interval_seconds"] = minutes * 60
        logging.info(f"Restored scan interval: {minutes} minutes")

    # ── Telegram clients ──────────────────────────────────────────────────────
    bot_client = TelegramClient('aggregator_bot', API_ID, API_HASH)
    user_client = TelegramClient('aggregator_user', API_ID, API_HASH)

    # Pass runtime_config so /interval can mutate it in the running loop
    register_handlers(bot_client, user_client, runtime_config)

    # ── Start user client ─────────────────────────────────────────────────────
    print("Starting User Client... (You might be asked to log in)")
    await user_client.start()

    me_user = await user_client.get_me()
    print(f"User Client: {me_user.first_name} (ID: {me_user.id}, Bot: {me_user.bot})")

    if me_user.bot:
        logging.error(
            "CRITICAL: User Client is logged in as a BOT! "
            "Delete 'aggregator_user.session' and restart with your phone number."
        )
        return

    # ── Start bot client ──────────────────────────────────────────────────────
    print("Starting Bot Client...")
    await bot_client.start(bot_token=BOT_TOKEN)
    me_bot = await bot_client.get_me()
    print(f"Bot Client: {me_bot.first_name} (ID: {me_bot.id}, Bot: {me_bot.bot})")

    # ── Background collector ───────────────────────────────────────────────────
    asyncio.create_task(collector_loop(user_client, bot_client))

    logging.info("System is running... Press Ctrl+C to stop.")
    await asyncio.gather(
        bot_client.run_until_disconnected(),
        user_client.run_until_disconnected(),
    )


if __name__ == '__main__':
    asyncio.run(main())

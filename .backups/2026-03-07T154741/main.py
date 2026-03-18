import asyncio
import logging
from telethon import TelegramClient
from tg_aggregator.config import API_ID, API_HASH, BOT_TOKEN
from tg_aggregator.database import init_db
from tg_aggregator.bot import register_handlers, AUTO_SCAN
from tg_aggregator.collector import run_collector_cycle
import tg_aggregator.bot as bot_module # to access global variable updates

logging.basicConfig(format='[%(levelname) 5s/%(asctime)s] %(name)s: %(message)s',
                    level=logging.INFO)

async def collector_loop(user_client, bot_client=None):
    while True:
        if bot_module.AUTO_SCAN:
            try:
                logging.info("Auto-scan started...")
                await run_collector_cycle(user_client)
                
                # Send notifications if bot_client and TARGET_CHAT_ID are available
                if bot_client and bot_module.TARGET_CHAT_ID:
                    logging.info(f"Sending notifications to {bot_module.TARGET_CHAT_ID}...")
                    await bot_module.send_unsent_messages(bot_client, bot_module.TARGET_CHAT_ID)
                    
            except Exception as e:
                logging.error(f"Error in collector loop: {e}")
        
        # Wait for 10 minutes (or configurable)
        await asyncio.sleep(600)

async def main():
    # Initialize Database
    init_db()
    
    # Initialize Clients
    # 1. Bot Client (for commands)
    bot_client = TelegramClient('aggregator_bot', API_ID, API_HASH)
    
    # 2. User Client (for scraping)
    # We use a session file 'aggregator_user'
    user_client = TelegramClient('aggregator_user', API_ID, API_HASH)
    
    # Register Bot Handlers
    # We pass BOTH clients to the handlers so commands can use the user_client for scraping
    register_handlers(bot_client, user_client)
    
    # Start User Client
    print("Starting User Client... (You might be asked to log in)")
    await user_client.start()
    
    me_user = await user_client.get_me()
    print(f"User Client Logged in as: {me_user.first_name} (ID: {me_user.id}, Bot: {me_user.bot})")
    
    if me_user.bot:
        logging.error("CRITICAL: The User Client is logged in as a BOT! This will not work.")
        logging.error("Please delete 'aggregator_user.session' and restart, logging in with your PHONE NUMBER.")
        return

    # Start Bot Client
    print("Starting Bot Client...")
    await bot_client.start(bot_token=BOT_TOKEN)
    me_bot = await bot_client.get_me()
    print(f"Bot Client Logged in as: {me_bot.first_name} (ID: {me_bot.id}, Bot: {me_bot.bot})")
    
    # Start Collector in background using USER client
    asyncio.create_task(collector_loop(user_client, bot_client))
    
    logging.info("System is running... Press Ctrl+C to stop.")
    
    # Run both (using bot_client as the main awaiter, but keeping user_client alive)
    await asyncio.gather(
        bot_client.run_until_disconnected(),
        user_client.run_until_disconnected()
    )

if __name__ == '__main__':
    asyncio.run(main())

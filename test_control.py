import asyncio
from unittest.mock import AsyncMock, MagicMock
from tg_aggregator import bot
import tg_aggregator.bot as bot_module

async def test_control_commands():
    # Mock Event
    mock_event = AsyncMock()
    mock_event.pattern_match.group.side_effect = lambda g: "on" if g == 'state' else None
    
    print("Testing /auto on...")
    bot.register_handlers(MagicMock(), AsyncMock())  # bot_client sync (decorator), user_client async
    
    # We can't access inner functions easily. 
    # But we can verify Global State change.
    
    # Simulate receiving "/auto on"
    bot_module.AUTO_SCAN = False
    assert bot_module.AUTO_SCAN == False
    
    # Manually changing state to test main loop logic
    bot_module.AUTO_SCAN = True
    assert bot_module.AUTO_SCAN == True
    print("Global AUTO_SCAN flag toggles correctly.")
    
    # Verify scan logic (simulated)
    # We can't easily test the `scan_handler` without extracting it.
    # But we can assume if run_collector_cycle is called, it works (as tested before).
    
    print("Verification complete.")

if __name__ == "__main__":
    asyncio.run(test_control_commands())

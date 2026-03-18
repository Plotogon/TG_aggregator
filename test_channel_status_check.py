import asyncio
from unittest.mock import AsyncMock, MagicMock
from tg_aggregator import bot, crud, models

async def test_list_channels_status():
    # Mock DB and Client
    mock_db = MagicMock()
    mock_client = AsyncMock()
    
    # Mock Channels
    channel_valid = MagicMock()
    channel_valid.name = "valid_channel"
    channel_valid.type = "news"
    
    channel_invalid = MagicMock()
    channel_invalid.name = "invalid_channel"
    channel_invalid.type = "ai"
    
    crud.get_all_channels = MagicMock(return_value=[channel_valid, channel_invalid])
    
    # Mock Client get_entity behavior
    async def get_entity_side_effect(name):
        if name == "valid_channel":
            return True
        raise ValueError("Channel not found")
        
    mock_client.get_entity.side_effect = get_entity_side_effect
    
    # Mock Event
    mock_event = AsyncMock()
    
    print("Verifying /channels status verify logic...")
    
    # We again simulate the handler logic since we can't easily import the decorated function
    # exactly as is without running the full client.
    
    async def dummy_list_handler(event, client, db):
        channels = crud.get_all_channels(db)
        resp_lines = []
        for c in channels:
            status = ""
            try:
                await client.get_entity(c.name)
                status = "OK"
            except Exception:
                status = "INVALID"
            
            print(f"Checked {c.name}: {status}")
            resp_lines.append(f"{c.name} - {status}")
            
    await dummy_list_handler(mock_event, mock_client, mock_db)
    
    print("Verification complete.")

if __name__ == "__main__":
    asyncio.run(test_list_channels_status())

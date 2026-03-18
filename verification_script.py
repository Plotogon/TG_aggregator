import os
import sys

# Mock env vars BEFORE importing config
os.environ["API_ID"] = "12345"
os.environ["API_HASH"] = "test_hash"
os.environ["BOT_TOKEN"] = "test_token"
os.environ["DB_NAME"] = "test_aggregator.db"

# Add project root to path
sys.path.append(os.getcwd())

from tg_aggregator.database import init_db, get_db, Base, engine
from tg_aggregator import crud, models
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
import asyncio

async def test_logic():
    print("Initializing test DB...")
    # Re-create DB
    Base.metadata.drop_all(bind=engine)
    init_db()
    
    db = next(get_db())
    
    print("Testing CRUD: Create Channel...")
    crud.create_channel(db, "test_channel", "discounts")
    ch = crud.get_channel_by_name(db, "test_channel")
    assert ch is not None
    assert ch.type == "discounts"
    print("Channel created successfully.")
    
    print("Testing CRUD: Add Filter...")
    crud.create_filter(db, ch.id, "keyword", "sale")
    filters = crud.get_filters_by_channel(db, ch.id)
    assert len(filters) == 1
    assert filters[0].keyword == "sale"
    print("Filter added successfully.")
    
    print("Testing Message Flow (Simulation)...")
    # Simulate a message that matches
    msg_text = "Big SALE on Amazon!"
    msg_url = "http://t.me/test/1"
    
    # Manually add message (simulating collector)
    crud.add_message(db, ch.id, msg_text, msg_url, datetime.utcnow())
    
    # Verify it is unsent and in 'discounts' category
    unsent = crud.get_unsent_messages(db, category="discounts")
    assert len(unsent) == 1
    assert unsent[0].text == msg_text
    print("Message added and retrieved successfully.")
    
    # Test 'ai' command logic (should return nothing for 'discounts' channel)
    unsent_ai = crud.get_unsent_messages(db, category="ai")
    assert len(unsent_ai) == 0
    print("Category filtering working.")
    
    # Mark as sent
    crud.mark_messages_as_sent(db, [unsent[0].id])
    unsent_again = crud.get_unsent_messages(db, category="discounts")
    assert len(unsent_again) == 0
    print("Message marking working.")

    print("\nALL TESTS PASSED!")

if __name__ == "__main__":
    asyncio.run(test_logic())

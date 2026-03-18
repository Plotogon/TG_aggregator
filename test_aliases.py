import asyncio
from unittest.mock import MagicMock

# Import the ALIASES from collector (need to mock imports if running outside context, 
# but for simple logic test we can copy the logic or import if path is good)
from tg_aggregator.collector import DOMAIN_ALIASES

def test_alias_logic():
    print("Testing Domain Alias Logic...")
    
    # Simulation of filter and message
    filter_keyword = "amazon"
    
    # Message containing shortener
    msg_text = "Check this out https://amzn.to/12345"
    
    # Logic from collector
    keywords_to_check = DOMAIN_ALIASES.get(filter_keyword.lower(), [filter_keyword.lower()])
    print(f"Checking keywords: {keywords_to_check}")
    
    matches = False
    msg_text_lower = msg_text.lower()
    for kw in keywords_to_check:
        if kw in msg_text_lower:
            matches = True
            break
            
    assert matches == True
    print("Match found for 'amzn' when filter is 'amazon'.")
    
    # Test strict mismatch
    msg_text_2 = "Check google.com"
    matches_2 = False
    msg_text_lower_2 = msg_text_2.lower()
    for kw in keywords_to_check:
        if kw in msg_text_lower_2:
            matches_2 = True
            break
    
    assert matches_2 == False
    print("No match for 'google.com'.")
    
    print("Verification complete.")

if __name__ == "__main__":
    test_alias_logic()

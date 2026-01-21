import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Telegram
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x]
    
    # Marzban
    MARZBAN_URL = os.getenv("MARZBAN_URL")
    MARZBAN_USERNAME = os.getenv("MARZBAN_USERNAME")
    MARZBAN_PASSWORD = os.getenv("MARZBAN_PASSWORD")
    
    # Subscription
    DEFAULT_DATA_LIMIT_GB = int(os.getenv("DEFAULT_DATA_LIMIT_GB", 50))
    SUBSCRIPTION_LINK_PREFIX = os.getenv("SUBSCRIPTION_LINK_PREFIX", "")
    
    # Prices
    PRICES = {
        1: int(os.getenv("PRICE_1_MONTH", 199)),
        3: int(os.getenv("PRICE_3_MONTHS", 499)),
        6: int(os.getenv("PRICE_6_MONTHS", 899)),
        12: int(os.getenv("PRICE_12_MONTHS", 1499)),
    }
    
    # Database
    DATABASE_URL = "sqlite+aiosqlite:///vpn_bot.db"

config = Config()

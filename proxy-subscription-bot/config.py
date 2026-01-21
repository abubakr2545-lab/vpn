import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Telegram
    BOT_TOKEN = os.getenv("BOT_TOKEN", "")
    ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x]
    
    # Subscription server
    DOMAIN = os.getenv("DOMAIN", "http://localhost:8000")
    SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-production")
    
    # CodeePay API
    CODEEPAY_API_KEY = os.getenv("CODEEPAY_API_KEY", "")
    CODEEPAY_API_URL = "https://codeepay.ru"
    
    # Device limit settings
    # Время в минутах, после которого сессия устройства считается неактивной
    DEVICE_SESSION_TIMEOUT = int(os.getenv("DEVICE_SESSION_TIMEOUT", 30))
    # Максимум устройств по умолчанию для новых подписок
    DEFAULT_MAX_DEVICES = int(os.getenv("DEFAULT_MAX_DEVICES", 1))
    
    # Prices
    PRICES = {
        1: int(os.getenv("PRICE_1_MONTH", 199)),
        3: int(os.getenv("PRICE_3_MONTHS", 499)),
        6: int(os.getenv("PRICE_6_MONTHS", 899)),
        12: int(os.getenv("PRICE_12_MONTHS", 1499)),
    }
    
    # Цена за дополнительное устройство (в месяц)
    EXTRA_DEVICE_PRICE = int(os.getenv("EXTRA_DEVICE_PRICE", 50))
    
    # Database
    DATABASE_URL = "sqlite+aiosqlite:///subscriptions.db"

    # Marzban
    MARZBAN_URL = os.getenv("MARZBAN_URL", "")
    MARZBAN_USERNAME = os.getenv("MARZBAN_USERNAME", "")
    MARZBAN_PASSWORD = os.getenv("MARZBAN_PASSWORD", "")

config = Config()

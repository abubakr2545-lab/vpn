from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

from config import config
from .handlers import start_router, subscription_router, instructions_router, admin_router

# Initialize bot
bot = Bot(
    token=config.BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

# Initialize dispatcher
dp = Dispatcher()

# Register routers
dp.include_router(start_router)
dp.include_router(subscription_router)
dp.include_router(instructions_router)
dp.include_router(admin_router)

__all__ = ["bot", "dp"]

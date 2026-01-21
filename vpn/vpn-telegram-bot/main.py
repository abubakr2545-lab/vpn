import asyncio
import logging
from datetime import datetime

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, update

from bot import bot, dp
from database import init_db, async_session, Subscription
from services import marzban
from config import config

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def check_expired_subscriptions():
    """Check and disable expired subscriptions"""
    logger.info("Checking expired subscriptions...")
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription)
            .where(Subscription.is_active == True)
            .where(Subscription.expires_at < datetime.utcnow())
        )
        expired_subs = result.scalars().all()
        
        for sub in expired_subs:
            try:
                # Disable in Marzban
                await marzban.disable_user(sub.marzban_username)
                
                # Update database
                sub.is_active = False
                
                # Notify user
                try:
                    await bot.send_message(
                        sub.user_id,
                        "⚠️ <b>Ваша подписка истекла!</b>\n\n"
                        "Для продолжения использования VPN, пожалуйста, продлите подписку.\n\n"
                        "Нажмите «🛒 Купить подписку» в меню.",
                        parse_mode="HTML"
                    )
                except Exception as e:
                    logger.warning(f"Failed to notify user {sub.user_id}: {e}")
                
                logger.info(f"Disabled expired subscription: {sub.marzban_username}")
                
            except Exception as e:
                logger.error(f"Error disabling subscription {sub.marzban_username}: {e}")
        
        await session.commit()


async def notify_expiring_soon():
    """Notify users about subscriptions expiring soon (3 days)"""
    logger.info("Checking subscriptions expiring soon...")
    
    from datetime import timedelta
    
    async with async_session() as session:
        # Find subscriptions expiring in 3 days
        expiry_date = datetime.utcnow() + timedelta(days=3)
        result = await session.execute(
            select(Subscription)
            .where(Subscription.is_active == True)
            .where(Subscription.expires_at <= expiry_date)
            .where(Subscription.expires_at > datetime.utcnow())
        )
        expiring_subs = result.scalars().all()
        
        for sub in expiring_subs:
            days_left = (sub.expires_at - datetime.utcnow()).days
            try:
                await bot.send_message(
                    sub.user_id,
                    f"⏰ <b>Напоминание!</b>\n\n"
                    f"Ваша подписка истекает через {days_left} дн.\n"
                    f"📅 Дата окончания: {sub.expires_at.strftime('%d.%m.%Y')}\n\n"
                    f"Продлите подписку, чтобы не потерять доступ к VPN.",
                    parse_mode="HTML"
                )
            except Exception as e:
                logger.warning(f"Failed to notify user {sub.user_id}: {e}")


async def on_startup():
    """Actions to perform on bot startup"""
    logger.info("Starting VPN Bot...")
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    # Notify admins
    for admin_id in config.ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                "🟢 <b>Бот запущен!</b>\n\n"
                f"⏰ Время: {datetime.utcnow().strftime('%d.%m.%Y %H:%M UTC')}",
                parse_mode="HTML"
            )
        except Exception:
            pass
    
    logger.info("Bot started successfully!")


async def on_shutdown():
    """Actions to perform on bot shutdown"""
    logger.info("Shutting down bot...")
    
    # Notify admins
    for admin_id in config.ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                "🔴 <b>Бот остановлен</b>",
                parse_mode="HTML"
            )
        except Exception:
            pass


async def main():
    """Main function to run the bot"""
    # Setup scheduler
    scheduler = AsyncIOScheduler()
    
    # Check expired subscriptions every hour
    scheduler.add_job(check_expired_subscriptions, 'interval', hours=1)
    
    # Notify about expiring subscriptions once a day
    scheduler.add_job(notify_expiring_soon, 'cron', hour=10, minute=0)
    
    scheduler.start()
    
    # Register startup/shutdown handlers
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    
    # Start polling
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler.shutdown()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

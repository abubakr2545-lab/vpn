"""
Главный файл - запускает бота и сервер подписок одновременно
"""

import asyncio
import uvicorn
import sys
import io

# Устанавливаем кодировку UTF-8 для вывода
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

from config import config
from database import init_db, async_session, Subscription
from subscription_server import app, disable_expired_marzban_user
from sqlalchemy import select
from datetime import datetime, timezone

# Импортируем бота и диспетчер из bot.py
from bot import bot, dp, ADMIN_COMMAND


async def start_bot():
    """Запуск Telegram бота"""
    print(f"Bot started! Admin command: /{ADMIN_COMMAND}", flush=True)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    except Exception as e:
        print(f"Bot error: {e}", flush=True)


async def start_server():
    """Запуск FastAPI сервера"""
    config_uvicorn = uvicorn.Config(
        app, 
        host="0.0.0.0", 
        port=8000, 
        log_level="warning"
    )
    server = uvicorn.Server(config_uvicorn)
    await server.serve()


async def check_expired_subscriptions():
    """Периодическая проверка и отключение истекших подписок в Marzban"""
    first_run = True
    while True:
        try:
            if not first_run:
                await asyncio.sleep(300)  # Проверяем каждые 5 минут
            else:
                first_run = False
                print("[Auto-Expire] Starting expired subscriptions check...", flush=True)
            
            async with async_session() as session:
                # Находим все активные подписки, которые истекли
                result = await session.execute(
                    select(Subscription).where(
                        Subscription.is_active == True,
                        Subscription.expires_at < datetime.now(timezone.utc)
                    )
                )
                expired_subs = result.scalars().all()
                
                if expired_subs:
                    print(f"[Auto-Expire] Found {len(expired_subs)} expired subscription(s)", flush=True)
                
                for sub in expired_subs:
                    print(f"[Auto-Expire] Processing subscription {sub.id} for user {sub.user_id}, expired at {sub.expires_at}", flush=True)
                    
                    # Отключаем подписку в БД
                    sub.is_active = False
                    await session.commit()
                    print(f"[Auto-Expire] Marked subscription {sub.id} as inactive in database", flush=True)
                    
                    # Отключаем пользователя в Marzban
                    if sub.marzban_username:
                        await disable_expired_marzban_user(sub)
                        print(f"[Auto-Expire] Disabled Marzban user {sub.marzban_username} for subscription {sub.id}", flush=True)
                    else:
                        print(f"[Auto-Expire] Warning: No marzban_username for subscription {sub.id}", flush=True)
                    
                    print(f"[Auto-Expire] Successfully disabled subscription {sub.id} for user {sub.user_id}", flush=True)
                    
        except Exception as e:
            print(f"[Auto-Expire] Error: {e}", flush=True)
            import traceback
            traceback.print_exc()


async def main():
    """Запуск бота и сервера параллельно"""
    # Инициализация БД
    await init_db()
    print("[OK] Database initialized", flush=True)
    
    # Создаём задачи
    bot_task = asyncio.create_task(start_bot())
    server_task = asyncio.create_task(start_server())
    expire_check_task = asyncio.create_task(check_expired_subscriptions())
    
    print("[OK] All services started!", flush=True)
    
    # Ждём все задачи
    await asyncio.gather(bot_task, server_task, expire_check_task)


if __name__ == "__main__":
    print("""
========================================
       Lynx VPN Bot Started
========================================
  Bot: Running...
  Server: http://localhost:8000
  Admin: /lynx
========================================
    """, flush=True)
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nBot stopped!", flush=True)

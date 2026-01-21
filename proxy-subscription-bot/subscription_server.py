"""
Сервер подписок - отдаёт список прокси/VPN конфигов по ссылке

Клиент вводит ссылку в приложение → получает список всех серверов
"""

import base64
import hashlib
import os
import secrets
import uuid
import httpx
from datetime import datetime, timedelta
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, delete
from database import async_session, Subscription, Proxy, DeviceSession, Settings, Referral, ReferralEarning, UserBalance, UserDevice
from sqlalchemy import func
from config import config
from marzban import marzban_api


# ==================== CODEEPAY INTEGRATION ====================

async def create_codeepay_payment(
    amount: int,
    method: str,  # 'sbp' or 'card'
    order_id: str,
    description: str,
    metadata: dict = None
) -> dict:
    """
    Создать платёж через CodeePay API
    Возвращает: {"url": "...", "order_id": "...", "amount": ...}
    """
    if not config.CODEEPAY_API_KEY:
        raise HTTPException(status_code=500, detail="Payment system not configured")
    
    # URL для webhook уведомлений
    notification_url = f"{config.DOMAIN}/webhook/codeepay"
    
    async with httpx.AsyncClient() as client:
        payload = {
            "method_slug": method,
            "amount": float(amount),  # ВАЖНО: float, не int!
            "order_id": order_id,
            "email": "user@example.com",
            "description": description,
            "shop_name": "Lynx Store",
            "shop_url": "https://t.me/lynxvpn1_bot",
            "metadata": {
                "order_id": order_id,
                "notification_url": notification_url,
                **(metadata or {})
            }
        }
        
        print(f"[CodeePay] Request: {payload}")
        
        response = await client.post(
            f"{config.CODEEPAY_API_URL}/initiate_payment",
            headers={
                "X-Api-Key": config.CODEEPAY_API_KEY,
                "Content-Type": "application/json"
            },
            json=payload
        )
        
        print(f"[CodeePay] Response: {response.status_code} - {response.text}")
        
        if response.status_code != 200:
            raise HTTPException(status_code=500, detail="Payment creation failed")
        
        data = response.json()
        return data

async def disable_expired_marzban_user(subscription: Subscription):
    """УДАЛИТЬ пользователя из Marzban при истечении подписки"""
    if not subscription.marzban_username:
        print(f"[Marzban] Warning: No marzban_username for subscription {subscription.id}")
        return
    
    if not marzban_api.enabled:
        print(f"[Marzban] Warning: Marzban API is not enabled")
        return
    
    try:
        print(f"[Marzban] Attempting to DELETE user {subscription.marzban_username} for subscription {subscription.id}")
        await marzban_api.delete_user(subscription.marzban_username)
        print(f"[Marzban] Successfully DELETED expired user: {subscription.marzban_username}")
    except Exception as e:
        print(f"[Marzban] Error deleting user {subscription.marzban_username}: {e}")
        import traceback
        traceback.print_exc()


def get_expired_response(user_id: int = 0, device_name: str = ""):
    """Возвращает заглушку для истекшей или ненайденной подписки"""
    ref_link = f"https://t.me/lynxvpn1_bot"
    if user_id:
        ref_link += f"?start=ref_{user_id}"
    
    random_uuid = str(uuid.uuid4())
    dummy_config = f"vless://{random_uuid}@1.1.1.1:443?encryption=none&security=none&type=tcp&headerType=none#⛔_SUBSCRIPTION_EXPIRED"
    encoded = base64.b64encode(dummy_config.encode()).decode()
    
    response = PlainTextResponse(content=encoded, media_type="text/plain")
    response.headers["Content-Disposition"] = f"attachment; filename=subscription.txt"
    response.headers["Subscription-Userinfo"] = f"expire={int(datetime.utcnow().timestamp())}"
    response.headers["profile-update-interval"] = "1"
    
    title = "Lynx VPN (Expired)"
    if device_name:
        title += f" - {device_name}"
        
    response.headers["profile-title"] = "base64:" + base64.b64encode(title.encode()).decode()
    response.headers["profile-web-page-url"] = ref_link
    response.headers["support-url"] = ref_link
    
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


app = FastAPI(title="Proxy Subscription Server")

# CORS для Mini App
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Путь к папке webapp
WEBAPP_DIR = os.path.join(os.path.dirname(__file__), "webapp")

# Монтируем статические файлы если папка существует
if os.path.exists(WEBAPP_DIR):
    app.mount("/static", StaticFiles(directory=WEBAPP_DIR), name="static")


def get_device_hash(ip: str, user_agent: str) -> str:
    """Создаёт уникальный хеш устройства из IP и User-Agent"""
    data = f"{ip}:{user_agent}"
    h = hashlib.sha256(data.encode()).hexdigest()[:32]
    print(f"[Device Hash] IP: {ip}, UA: {user_agent} -> Hash: {h}")
    return h


async def check_device_limit(session, subscription: Subscription, device_hash: str, ip: str, user_agent: str) -> bool:
    """
    Проверяет лимит устройств.
    Возвращает True если доступ разрешён, False если превышен лимит.
    """
    timeout = timedelta(minutes=config.DEVICE_SESSION_TIMEOUT)
    cutoff_time = datetime.utcnow() - timeout
    
    # Удаляем старые неактивные сессии
    await session.execute(
        delete(DeviceSession).where(
            DeviceSession.subscription_id == subscription.id,
            DeviceSession.last_access < cutoff_time
        )
    )
    await session.commit()
    
    # Проверяем существует ли сессия для этого устройства
    result = await session.execute(
        select(DeviceSession).where(
            DeviceSession.subscription_id == subscription.id,
            DeviceSession.device_hash == device_hash
        )
    )
    existing_session = result.scalar_one_or_none()
    
    if existing_session:
        # Обновляем время последнего доступа
        existing_session.last_access = datetime.utcnow()
        existing_session.ip_address = ip
        await session.commit()
        return True
    
    # Считаем активные сессии
    result = await session.execute(
        select(DeviceSession).where(
            DeviceSession.subscription_id == subscription.id,
            DeviceSession.last_access >= cutoff_time
        )
    )
    active_sessions = result.scalars().all()
    
    max_devices = subscription.max_devices or 1
    
    if len(active_sessions) >= max_devices:
        # Лимит превышен
        return False
    
    # Создаём новую сессию для устройства
    new_session = DeviceSession(
        subscription_id=subscription.id,
        device_hash=device_hash,
        ip_address=ip,
        user_agent=user_agent[:500] if user_agent else None,  # Ограничиваем длину
        last_access=datetime.utcnow()
    )
    session.add(new_session)
    await session.commit()
    
    return True


@app.get("/sub/{token}")
async def get_subscription(token: str, request: Request):
    """
    Главный endpoint - возвращает список конфигов для приложения
    
    Формат ответа: Base64-encoded список конфигов, разделённых \n
    
    Пример:
    vless://uuid@server:443?...#🇺🇸 USA
    vmess://base64config#🇬🇧 UK
    trojan://pass@server:443#🇩🇪 Germany
    """
    
    # Получаем IP и User-Agent клиента
    client_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    if "," in client_ip:
        client_ip = client_ip.split(",")[0].strip()
    user_agent = request.headers.get("User-Agent", "unknown")
    
    device_hash = get_device_hash(client_ip, user_agent)
    
    async with async_session() as session:
        # Проверяем подписку (ищем по токену, даже если не активна)
        result = await session.execute(
            select(Subscription).where(
                Subscription.token == token
            )
        )
        subscription = result.scalar_one_or_none()
        
        if not subscription:
            return get_expired_response()
        
        # Проверяем срок действия или статус
        if not subscription.is_active or subscription.expires_at < datetime.utcnow():
            # Отключаем пользователя в Marzban при истечении
            if subscription.is_active:  # Если еще не отключена в БД
                subscription.is_active = False
                await session.commit()
                await disable_expired_marzban_user(subscription)
            return get_expired_response(subscription.user_id)
        
        # Проверяем лимит устройств
        
        # === НОВАЯ ЛОГИКА: ЖЕСТКАЯ ПРИВЯЗКА ДЛЯ ВСЕХ УСТРОЙСТВ ===
        # Находим "основное" устройство для этой подписки
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.subscription_id == subscription.id,
                UserDevice.is_free == True
            ).limit(1)
        )
        main_device = result.scalars().first()
        
        device_allowed = True  # По умолчанию разрешаем доступ
        
        # Если основного устройства нет, создаем его автоматически (для старых подписок)
        if not main_device:
            # Создаем основное устройство для этой подписки
            main_device = UserDevice(
                subscription_id=subscription.id,
                user_id=subscription.user_id,
                device_type="main",  # Тип "main" для основного устройства
                device_name="Основное устройство",
                is_free=True,
                is_active=True
            )
            session.add(main_device)
            await session.commit()
            print(f"[Sub Access] Created main device for subscription {subscription.id}")
        
        # Если устройство найдено или создано, обрабатываем привязку
        if main_device:
            if main_device.bound_device_hash:
                # Уже привязано - проверяем
                if main_device.bound_device_hash != device_hash:
                    # Игнорируем браузеры и ботов, чтобы не блокировать доступ при клике
                    if "telegrambot" in user_agent.lower() or "googlebot" in user_agent.lower():
                         print(f"[Sub Access] Ignoring bot/crawler: {user_agent}")
                         device_allowed = True
                    else:
                        print(f"[Sub Access] Denied: Hash mismatch. Bound: {main_device.bound_device_hash}, Current: {device_hash} (IP: {client_ip}, UA: {user_agent})")
                        raise HTTPException(
                            status_code=403,
                            detail="Эта ссылка привязана к другому устройству. Сбросьте привязку в Mini App (раздел Устройства)."
                        )
                else:
                    print(f"[Sub Access] Allowed: Hash match")
                    device_allowed = True
            else:
                # Первое подключение - привязываем
                # ВАЖНО: Не привязываем, если это TelegramBot или превью
                if "telegrambot" in user_agent.lower() or "googlebot" in user_agent.lower() or "facebot" in user_agent.lower():
                    print(f"[Sub Access] Skipping bind for bot: {user_agent}")
                    device_allowed = True
                else:
                    main_device.bound_device_hash = device_hash
                    main_device.bound_at = datetime.utcnow()
                    await session.commit()
                    print(f"[Sub Access] First connect. Bound to {device_hash} (IP: {client_ip}, UA: {user_agent})")
                    device_allowed = True
        else:
            # Fallback - если основное устройство не найдено, используем старую логику сессий
            device_allowed = await check_device_limit(
                session, subscription, device_hash, client_ip, user_agent
            )
        
        if not device_allowed:
            print(f"[Sub Access] Denied: Limit exceeded for {device_hash}")
            raise HTTPException(
                status_code=429,
                detail=f"Device limit exceeded. Maximum {subscription.max_devices or 1} device(s) allowed."
            )
        print(f"[Sub Access] Allowed (Device bound or session based)")
        # === КОНЕЦ НОВОЙ ЛОГИКИ ===
        
        # Собираем конфиги
        configs = []
        
        
        # Реферальная ссылка в заголовке Profile-Web-Page-Url
        # Это поддерживают некоторые клиенты (v2RayTun, etc)
        ref_link = f"{config.BOT_LINK}?start=ref_{subscription.user_id}" if hasattr(config, 'BOT_LINK') else f"https://t.me/lynxvpn1_bot?start=ref_{subscription.user_id}"
        
        # ПРИОРИТЕТ 1: Если есть пользователь в Marzban, используем его конфиги
        if subscription.marzban_username and marzban_api.enabled:
            print(f"[Marzban] Getting configs for user: {subscription.marzban_username}")
            marzban_configs = await marzban_api.get_subscription_configs(subscription.marzban_username)
            
            if marzban_configs:
                print(f"[Marzban] Found {len(marzban_configs)} Marzban configs")
                configs.extend(marzban_configs)
            else:
                print(f"[Marzban] No configs found for {subscription.marzban_username}, falling back to static proxies")
        
        # ПРИОРИТЕТ 2: Если Marzban не вернул конфиги, используем статические прокси (fallback)
        if not configs:
            print(f"[Subscription] Using static proxies (fallback)")
            result = await session.execute(
                select(Proxy).where(Proxy.is_active == True)
            )
            proxies = result.scalars().all()
            
            if not proxies:
                raise HTTPException(status_code=404, detail="No servers available")
            
            for proxy in proxies:
                # Добавляем название страны к конфигу
                config_link = proxy.config_link.strip()
                
                # Если в конфиге нет названия (#name), добавляем
                if "#" not in config_link:
                    flag = get_flag(proxy.country_code)
                    config_link = f"{config_link}#{flag} {proxy.name}"
                
                configs.append(config_link)
        
        # Кодируем в Base64 (стандартный формат для subscription)
        config_text = "\n".join(configs)
        encoded = base64.b64encode(config_text.encode()).decode()
        
        response = PlainTextResponse(content=encoded, media_type="text/plain")
        response.headers["Content-Disposition"] = f"attachment; filename=subscription.txt"
        response.headers["Subscription-Userinfo"] = f"expire={int(subscription.expires_at.timestamp())}"
        response.headers["profile-update-interval"] = "1"
        profile_title = "Lynx VPN"
        response.headers["profile-title"] = "base64:" + base64.b64encode(profile_title.encode()).decode()
        
        # Добавляем ссылку на поддержку/сайт (реферальная ссылка)
        response.headers["profile-web-page-url"] = ref_link
        response.headers["support-url"] = ref_link
        
        # Запрещаем кэширование
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        
        return response


@app.get("/sub/{token}/raw")
async def get_subscription_raw(token: str, request: Request):
    """Возвращает конфиги без Base64 кодирования (для отладки)"""
    
    # Получаем IP и User-Agent клиента
    client_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    if "," in client_ip:
        client_ip = client_ip.split(",")[0].strip()
    user_agent = request.headers.get("User-Agent", "unknown")
    
    device_hash = get_device_hash(client_ip, user_agent)
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).where(
                Subscription.token == token
            )
        )
        subscription = result.scalar_one_or_none()
        
        if not subscription:
            raise HTTPException(status_code=404, detail="Subscription not found")
        
        if not subscription.is_active or subscription.expires_at < datetime.utcnow():
            # Отключаем пользователя в Marzban при истечении
            if subscription.is_active:  # Если еще не отключена в БД
                subscription.is_active = False
                await session.commit()
                await disable_expired_marzban_user(subscription)
            return PlainTextResponse("vless://00000000-0000-0000-0000-000000000000@127.0.0.1:443?encryption=none&security=none&type=tcp&headerType=none#⛔_SUBSCRIPTION_EXPIRED")
        
        # Проверяем лимит устройств
        
        # === НОВАЯ ЛОГИКА: ЖЕСТКАЯ ПРИВЯЗКА ДЛЯ ОСНОВНОЙ ПОДПИСКИ ===
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.subscription_id == subscription.id,
                UserDevice.is_free == True
            ).limit(1)
        )
        main_device = result.scalars().first()
        
        device_allowed = True  # По умолчанию разрешаем доступ
        
        # Если основного устройства нет, создаем его автоматически (для старых подписок)
        if not main_device:
            # Создаем основное устройство для этой подписки
            main_device = UserDevice(
                subscription_id=subscription.id,
                user_id=subscription.user_id,
                device_type="main",  # Тип "main" для основного устройства
                device_name="Основное устройство",
                is_free=True,
                is_active=True
            )
            session.add(main_device)
            await session.commit()
            print(f"[Sub Access Raw] Created main device for subscription {subscription.id}")
        
        if main_device:
            if main_device.bound_device_hash:
                if main_device.bound_device_hash != device_hash:
                    raise HTTPException(
                        status_code=403,
                        detail="This subscription is bound to another device."
                    )
                else:
                    device_allowed = True
            else:
                main_device.bound_device_hash = device_hash
                main_device.bound_at = datetime.utcnow()
                await session.commit()
                device_allowed = True
        else:
            # Fallback - если основное устройство не найдено, используем старую логику сессий
            device_allowed = await check_device_limit(
                session, subscription, device_hash, client_ip, user_agent
            )
        
        if not device_allowed:
            raise HTTPException(
                status_code=429,
                detail=f"Device limit exceeded. Maximum {subscription.max_devices or 1} device(s) allowed."
            )
        # === КОНЕЦ НОВОЙ ЛОГИКИ ===
        
        configs = []
        
        # ПРИОРИТЕТ 1: Если есть пользователь в Marzban, используем его конфиги
        if subscription.marzban_username and marzban_api.enabled:
            print(f"[Marzban Raw] Getting configs for user: {subscription.marzban_username}")
            marzban_configs = await marzban_api.get_subscription_configs(subscription.marzban_username)
            
            if marzban_configs:
                print(f"[Marzban Raw] Found {len(marzban_configs)} Marzban configs")
                configs.extend(marzban_configs)
            else:
                print(f"[Marzban Raw] No configs found, falling back to static proxies")
        
        # ПРИОРИТЕТ 2: Если Marzban не вернул конфиги, используем статические прокси (fallback)
        if not configs:
            result = await session.execute(
                select(Proxy).where(Proxy.is_active == True)
            )
            proxies = result.scalars().all()
            
            for proxy in proxies:
                config_link = proxy.config_link.strip()
                if "#" not in config_link:
                    flag = get_flag(proxy.country_code)
                    config_link = f"{config_link}#{flag} {proxy.name}"
                configs.append(config_link)
        
        return PlainTextResponse(content="\n".join(configs))


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    """Корневой путь - открывает Mini App"""
    index_path = os.path.join(WEBAPP_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path, media_type="text/html")
    return {"status": "ok", "message": "Proxy Subscription Server"}


# ==================== API для Mini App ====================

@app.get("/api/prices")
async def get_prices():
    """Получить цены тарифов из базы данных"""
    prices = {}
    async with async_session() as session:
        for months in [1, 3, 6, 12]:
            result = await session.execute(
                select(Settings).where(Settings.key == f"price_{months}")
            )
            setting = result.scalar_one_or_none()
            if setting:
                prices[str(months)] = int(setting.value)
            else:
                prices[str(months)] = config.PRICES.get(months, 199)
    
    return {"prices": prices}


@app.get("/api/user-status/{user_id}")
async def get_user_status(user_id: int, response: Response):
    """Получить статус подписки пользователя"""
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    
    async with async_session() as session:
        # Получаем активную подписку (берем последнюю по дате истечения)
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            ).order_by(Subscription.expires_at.desc()).limit(1)
        )
        subscription = result.scalars().first()
        
        # Считаем серверы
        result = await session.execute(
            select(Proxy).where(Proxy.is_active == True)
        )
        servers = result.scalars().all()
        servers_count = len(servers)
        
        if subscription and subscription.expires_at > datetime.utcnow():
            days_left = (subscription.expires_at - datetime.utcnow()).days
            return {
                "has_subscription": True,
                "days_left": max(0, days_left),
                "expires_at": subscription.expires_at.strftime("%d.%m.%Y"),
                "sub_link": f"{config.DOMAIN}/sub/{subscription.token}",
                "servers_count": servers_count
            }
        
        return {
            "has_subscription": False,
            "days_left": 0,
            "expires_at": None,
            "sub_link": None,
            "servers_count": servers_count
        }


@app.get("/api/servers")
async def get_servers():
    """Получить список серверов"""
    async with async_session() as session:
        result = await session.execute(
            select(Proxy).where(Proxy.is_active == True)
        )
        proxies = result.scalars().all()
        
        servers = []
        for p in proxies:
            servers.append({
                "name": p.name,
                "country": p.country,
                "country_code": p.country_code,
                "protocol": p.protocol,
                "flag": get_flag(p.country_code)
            })
        
        return {"servers": servers}


# ==================== УСТРОЙСТВА ====================

@app.get("/api/devices/{user_id}")
async def get_user_devices(user_id: int):
    """Получить устройства пользователя"""
    print(f"[Devices API] Getting devices for user {user_id}")
    
    async with async_session() as session:
        # Получаем активную подписку (берем последнюю по дате истечения)
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True,
                Subscription.expires_at > datetime.utcnow()
            ).order_by(Subscription.expires_at.desc()).limit(1)
        )
        subscription = result.scalars().first()
        
        print(f"[Devices API] Subscription: {subscription}")
        
        if not subscription:
            print(f"[Devices API] No active subscription found")
            return {"devices": [], "can_add": False, "subscription_active": False}
        
        # Получаем устройства
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.subscription_id == subscription.id,
                UserDevice.is_active == True
            ).order_by(UserDevice.created_at)
        )
        devices = result.scalars().all()
        
        print(f"[Devices API] Found {len(devices)} devices for subscription {subscription.id}")
        
        device_list = []
        device_types_used = set()
        has_free_device = False
        
        for d in devices:
            device_types_used.add(d.device_type)
            if d.is_free:
                has_free_device = True
            
            # Для бесплатного устройства (первого) используем ссылку подписки
            # Это позволяет использовать его как основную подписку без привязки к устройству
            # но с ограничением сессий
            if d.is_free:
                config_url = f"{config.DOMAIN}/sub/{subscription.token}"
                is_bound = d.bound_device_hash is not None # Теперь проверяем реальную привязку
            else:
                config_url = f"{config.DOMAIN}/connect/{d.config_link}"
                is_bound = d.bound_device_hash is not None

            device_list.append({
                "id": d.id,
                "device_type": d.device_type,
                "device_name": d.device_name or d.device_type.upper(),
                "config_link": config_url,
                "is_free": d.is_free,
                "is_bound": is_bound,
                "bound_at": d.bound_at.strftime('%d.%m.%Y %H:%M') if d.bound_at else None,
                "paid_until": d.paid_until.strftime('%d.%m.%Y') if d.paid_until else None,
                "created_at": d.created_at.strftime('%d.%m.%Y')
            })
        
        # Какие типы ещё можно добавить (1 устройство каждого типа)
        all_types = {"ios", "android", "windows", "macos"}
        types_available = list(all_types - device_types_used)
        
        # Цена за устройство в месяц из настроек
        price_per_month = config.EXTRA_DEVICE_PRICE
        try:
            result = await session.execute(
                select(Settings).where(Settings.key == "extra_device_price")
            )
            setting = result.scalar_one_or_none()
            if setting:
                price_per_month = int(setting.value)
        except:
            pass
        
        # Вычисляем оставшиеся месяцы и полную стоимость
        days_left = (subscription.expires_at - datetime.utcnow()).days
        months_left = max(1, round(days_left / 30))
        total_device_price = price_per_month * months_left
        
        return {
            "devices": device_list,
            "devices_count": len(device_list),
            "can_add": len(types_available) > 0,
            "types_available": types_available,
            "has_free_device": has_free_device,
            "price_per_month": price_per_month,
            "months_left": months_left,
            "total_device_price": total_device_price,
            "subscription_active": True,
            "subscription_expires": subscription.expires_at.strftime('%d.%m.%Y')
        }


@app.post("/api/devices/add")
async def add_device(request: Request):
    """Добавить устройство"""
    data = await request.json()
    user_id = int(data.get("user_id"))
    device_type = data.get("device_type", "").lower()
    device_name = data.get("device_name", "")
    method = data.get("method", "balance")  # sbp, card, balance, free
    
    if device_type not in ["ios", "android", "windows", "macos"]:
        raise HTTPException(status_code=400, detail="Invalid device type")
    
    async with async_session() as session:
        # Получаем активную подписку (берем последнюю по дате истечения)
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True,
                Subscription.expires_at > datetime.utcnow()
            ).order_by(Subscription.expires_at.desc()).limit(1)
        )
        subscription = result.scalars().first()
        
        if not subscription:
            raise HTTPException(status_code=400, detail="No active subscription")
        
        # Проверяем есть ли уже устройство этого типа (лимит 1 на тип)
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.subscription_id == subscription.id,
                UserDevice.device_type == device_type,
                UserDevice.is_active == True
            ).limit(1)
        )
        existing_device = result.scalars().first()
        
        if existing_device:
            raise HTTPException(status_code=400, detail=f"У вас уже есть устройство {device_type.upper()}")
        
        # Проверяем есть ли уже ЛЮБОЕ бесплатное устройство
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.subscription_id == subscription.id,
                UserDevice.is_free == True,
                UserDevice.is_active == True
            ).limit(1)
        )
        existing_free = result.scalars().first()
        
        is_free = existing_free is None  # Бесплатно только если это первое устройство
        
        # Цена за устройство в месяц из настроек
        price_per_month = config.EXTRA_DEVICE_PRICE
        try:
            result = await session.execute(
                select(Settings).where(Settings.key == "extra_device_price")
            )
            setting = result.scalar_one_or_none()
            if setting:
                price_per_month = int(setting.value)
        except:
            pass
        
        # Если платное - считаем стоимость на оставшийся срок подписки
        total_price = 0
        if not is_free:
            # Вычисляем оставшиеся месяцы (минимум 1)
            days_left = (subscription.expires_at - datetime.utcnow()).days
            months_left = max(1, round(days_left / 30))  # Округляем до ближайшего месяца, минимум 1
            
            total_price = price_per_month * months_left
            
            if method == "balance":
                # Оплата с баланса
                result = await session.execute(
                    select(UserBalance).where(UserBalance.user_id == user_id)
                )
                balance_record = result.scalar_one_or_none()
                
                if not balance_record or balance_record.balance < total_price:
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Недостаточно средств. Нужно {total_price}₽ ({price_per_month}₽ × {months_left} мес.)"
                    )
                
                # Списываем с баланса
                balance_record.balance -= total_price
            elif method in ["sbp", "card"]:
                # Оплата через CodeePay
                order_id = f"device_{user_id}_{device_type}_{secrets.token_hex(4)}"
                
                try:
                    payment = await create_codeepay_payment(
                        amount=total_price,
                        method=method,
                        order_id=order_id,
                        description=f"Доп. устройство {device_type.upper()} для Lynx VPN",
                        metadata={
                            "user_id": user_id,
                            "device_type": device_type,
                            "subscription_id": subscription.id,
                            "type": "device"
                        }
                    )
                    
                    return {
                        "success": True,
                        "payment_required": True,
                        "method": method,
                        "total_price": total_price,
                        "payment_url": payment.get("url"),
                        "order_id": payment.get("order_id"),
                        "message": f"Для добавления устройства оплатите {total_price}₽"
                    }
                except Exception as e:
                    print(f"[Device Payment] CodeePay error: {e}")
                    raise HTTPException(status_code=500, detail="Ошибка создания платежа")
        
        # Генерируем уникальную ссылку
        config_link = secrets.token_urlsafe(12)
        
        # Название устройства
        type_names = {"ios": "iOS", "android": "Android", "windows": "Windows", "macos": "MacOS"}
        final_name = device_name or type_names.get(device_type, device_type)
        
        # Создаём устройство
        device = UserDevice(
            subscription_id=subscription.id,
            device_type=device_type,
            device_name=final_name,
            config_link=config_link,
            is_free=is_free,
            paid_until=subscription.expires_at if not is_free else None
        )
        session.add(device)
        await session.commit()
        
        return {
            "success": True,
            "device": {
                "id": device.id,
                "device_type": device.device_type,
                "device_name": device.device_name,
                "config_link": f"{config.DOMAIN}/connect/{config_link}",
                "is_free": is_free
            },
            "message": "Устройство добавлено" + ("" if is_free else f" (списано {total_price}₽)")
        }


@app.post("/api/devices/reset")
async def reset_main_device(request: Request):
    """Сбросить привязку конкретного устройства (или основного, если не указан ID)"""
    data = await request.json()
    user_id = int(data.get("user_id"))
    device_id = data.get("device_id")  # Опционально: ID устройства для сброса
    
    async with async_session() as session:
        # Получаем активную подписку
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True,
                Subscription.expires_at > datetime.utcnow()
            ).order_by(Subscription.expires_at.desc()).limit(1)
        )
        subscription = result.scalars().first()
        
        if not subscription:
            raise HTTPException(status_code=404, detail="Активная подписка не найдена")
            
        target_device = None
        
        if device_id:
            # Сбрасываем конкретное устройство
            result = await session.execute(
                select(UserDevice).where(
                    UserDevice.id == device_id,
                    UserDevice.subscription_id == subscription.id
                )
            )
            target_device = result.scalars().first()
        else:
            # Сбрасываем основное устройство (fallback)
            result = await session.execute(
                select(UserDevice).where(
                    UserDevice.subscription_id == subscription.id,
                    UserDevice.is_free == True
                )
            )
            target_device = result.scalars().first()
            
        if not target_device:
            raise HTTPException(status_code=404, detail="Устройство не найдено")
            
        # СБРОС ПРИВЯЗКИ
        target_device.bound_device_hash = None
        target_device.bound_at = None
        
        # Если это основное устройство -> меняем токен подписки
        if target_device.is_free:
            new_token = secrets.token_urlsafe(16)
            subscription.token = new_token
            new_link = f"{config.DOMAIN}/sub/{new_token}"
            
            # Также сбрасываем сессии, чтобы "выбить" устройство
            await session.execute(
                delete(DeviceSession).where(DeviceSession.subscription_id == subscription.id)
            )
        else:
            # Если это доп. устройство -> меняем его личную ссылку
            target_device.config_link = secrets.token_urlsafe(12)
            new_link = f"{config.DOMAIN}/connect/{target_device.config_link}"
                
        await session.commit()
        
        return {
            "success": True, 
            "message": "Устройство сброшено!",
            "detail": "⚠️ Старая ссылка отключена. Введите НОВУЮ ссылку в приложение.",
            "new_link": new_link
        }


@app.delete("/api/devices/{device_id}")
async def delete_device(device_id: int, request: Request):
    """Удалить устройство (только платные)"""
    data = await request.json()
    user_id = int(data.get("user_id"))
    
    async with async_session() as session:
        # Проверяем что устройство принадлежит пользователю
        result = await session.execute(
            select(UserDevice).join(Subscription).where(
                UserDevice.id == device_id,
                Subscription.user_id == user_id
            )
        )
        device = result.scalar_one_or_none()
        
        if not device:
            raise HTTPException(status_code=404, detail="Устройство не найдено")
        
        # Нельзя удалить бесплатное устройство
        if device.is_free:
            raise HTTPException(status_code=403, detail="Нельзя удалить основное устройство")
        
        device.is_active = False
        await session.commit()
        
        return {"success": True, "message": "Устройство удалено"}




def detect_device_type(user_agent: str) -> str:
    """Определить тип устройства по User-Agent"""
    ua = user_agent.lower()
    
    print(f"[Device Detection] User-Agent: {ua}")
    
    # iOS (iPhone, iPad) - проверяем первым
    if "iphone" in ua or "ipad" in ua or "ipod" in ua:
        print("[Device Detection] -> iOS")
        return "ios"
    
    # Android - проверяем перед macOS/Linux
    if "android" in ua:
        print("[Device Detection] -> Android")
        return "android"
    
    # macOS (после проверки iOS!)
    if "macintosh" in ua or "mac os x" in ua:
        print("[Device Detection] -> macOS")
        return "macos"
    
    # Windows
    if "windows" in ua:
        print("[Device Detection] -> Windows")
        return "windows"
    
    # Darwin без iPhone/iPad = macOS
    if "darwin" in ua:
        print("[Device Detection] -> macOS (darwin)")
        return "macos"
    
    # Linux (не Android) = предполагаем Windows-подобное
    if "linux" in ua:
        print("[Device Detection] -> Linux (unknown)")
        return "unknown"
    
    print("[Device Detection] -> Unknown")
    return "unknown"


def get_device_hash(ip: str, user_agent: str) -> str:
    """Создать хеш устройства"""
    data = f"{ip}:{user_agent}"
    return hashlib.sha256(data.encode()).hexdigest()[:32]


@app.get("/connect/{config_link}")
async def get_device_config(config_link: str, request: Request):
    """Получить конфиг для устройства"""
    
    # Correctly get IP from X-Forwarded-For (crucial for Ngrok)
    client_ip = request.headers.get("X-Forwarded-For", request.client.host if request.client else "unknown")
    if "," in client_ip:
        client_ip = client_ip.split(",")[0].strip()
        
    user_agent = request.headers.get("user-agent", "")
    detected_type = detect_device_type(user_agent)
    device_hash = get_device_hash(client_ip, user_agent)
    
    async with async_session() as session:
        # Находим устройство по ссылке
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.config_link == config_link
            )
        )
        device = result.scalar_one_or_none()
        
        if not device:
            return get_expired_response()
            
        # Получаем подписку
        result = await session.execute(
            select(Subscription).where(
                Subscription.id == device.subscription_id
            )
        )
        subscription = result.scalar_one_or_none()
        
        if not subscription:
            return get_expired_response(device_name=device.device_name)

        # === ПРОВЕРКА СРОКА ПОДПИСКИ (ЗАГЛУШКА) ===
        if not subscription.is_active or subscription.expires_at < datetime.utcnow():
            # Отключаем пользователя в Marzban при истечении
            if subscription.is_active:  # Если еще не отключена в БД
                subscription.is_active = False
                await session.commit()
                await disable_expired_marzban_user(subscription)
            return get_expired_response(subscription.user_id, device.device_name)

        # === ПРОВЕРКА ОПЛАТЫ УСТРОЙСТВА ===
        if not device.is_free and device.paid_until and device.paid_until < datetime.utcnow():
            return get_expired_response(subscription.user_id, device.device_name)
        
        # === ПРОВЕРКА ПРИВЯЗКИ УСТРОЙСТВА ===
        if device.bound_device_hash:
            print(f"[Connect] Device bound to {device.bound_device_hash}, current: {device_hash}")
            # Устройство уже привязано - проверяем совпадение
            if device.bound_device_hash != device_hash:
                # Если хеш не совпадает, но это первое подключение с нового IP, возможно хеш изменился
                # Для Android приложений хеш может меняться при переустановке или смене сети
                
                # РАЗРЕШАЕМ подключение, но логируем предупреждение
                # Это временное решение, пока не будет реализована более умная привязка
                print(f"[Connect] WARNING: Hash mismatch. Bound: {device.bound_device_hash}, Current: {device_hash}")
                
                # Игнорируем проверку если это бот или превью
                if "telegrambot" in user_agent.lower() or "googlebot" in user_agent.lower():
                    print(f"[Connect] Ignoring bot/crawler access: {user_agent}")
                else:
                    # Если устройство не бесплатное - жесткая привязка
                    if not device.is_free:
                        print(f"[Connect] Denied: Hash mismatch for paid device")
                        raise HTTPException(
                            status_code=403, 
                            detail="Ошибка привязки устройства. Попробуйте пересоздать устройство в боте."
                        )
                    # Если бесплатное - разрешаем перепривязку через сессию (как /sub/)
                    print(f"[Connect] Free device, mismatch but allowed via session check")
        else:
            # Первое подключение - привязываем устройство (только если не бесплатное)
            # ВАЖНО: Не привязываем, если это TelegramBot или превью
            if "telegrambot" in user_agent.lower() or "googlebot" in user_agent.lower() or "facebot" in user_agent.lower():
                print(f"[Connect] Skipping bind for bot: {user_agent}")
            elif not device.is_free:
                device.bound_device_hash = device_hash
                device.bound_at = datetime.utcnow()
                await session.commit()
                print(f"[Bind] Device {device.id} bound to {device_hash[:8]}...")
            else:
                print(f"[Connect] Free device, skipping bind")
        # === КОНЕЦ ПРОВЕРКИ ПРИВЯЗКИ ===
        
        # Если устройство бесплатное - проверяем лимит сессий (как для основной подписки)
        if device.is_free:
             device_allowed = await check_device_limit(
                session, subscription, device_hash, client_ip, user_agent
            )
             if not device_allowed:
                raise HTTPException(
                    status_code=429,
                    detail=f"Device limit exceeded. Maximum {subscription.max_devices or 1} device(s) allowed."
                )
        
        
        # Формируем конфиг (как в /sub/ endpoint)
        configs = []
        
        # ПРИОРИТЕТ 1: Если есть пользователь в Marzban, используем его конфиги
        if subscription.marzban_username and marzban_api.enabled:
            print(f"[Marzban Connect] Getting configs for user: {subscription.marzban_username}")
            marzban_configs = await marzban_api.get_subscription_configs(subscription.marzban_username)
            
            if marzban_configs:
                print(f"[Marzban Connect] Found {len(marzban_configs)} Marzban configs")
                configs.extend(marzban_configs)
            else:
                print(f"[Marzban Connect] No configs found, falling back to static proxies")
        
        # ПРИОРИТЕТ 2: Если Marzban не вернул конфиги, используем статические прокси (fallback)
        if not configs:
            # Получаем все прокси
            result = await session.execute(
                select(Proxy).where(Proxy.is_active == True)
            )
            proxies = result.scalars().all()
            
            if not proxies:
                return PlainTextResponse("# No servers available", media_type="text/plain")
            
            # Реферальная ссылка в заголовке
            ref_link = f"https://t.me/lynxvpn1_bot?start=ref_{subscription.user_id}"
            
            for proxy in proxies:
                config_link = proxy.config_link.strip()
                
                # Если в конфиге нет названия (#name), добавляем
                if "#" not in config_link:
                    flag = get_flag(proxy.country_code)
                    config_link = f"{config_link}#{flag} {proxy.name}"
                
                configs.append(config_link)
        
        # Реферальная ссылка в заголовке
        ref_link = f"https://t.me/lynxvpn1_bot?start=ref_{subscription.user_id}"
        
        # Кодируем в Base64
        config_text = "\n".join(configs)
        encoded = base64.b64encode(config_text.encode()).decode()
        
        # Добавляем заголовок с информацией о подписке
        response = PlainTextResponse(encoded, media_type="text/plain")
        response.headers["subscription-userinfo"] = f"expire={int(subscription.expires_at.timestamp())}"
        response.headers["profile-update-interval"] = "12"
        profile_title = f"Lynx VPN - {device.device_name}"
        response.headers["profile-title"] = "base64:" + base64.b64encode(profile_title.encode()).decode()
        
        # Добавляем ссылку на поддержку/сайт
        response.headers["profile-web-page-url"] = ref_link
        response.headers["support-url"] = ref_link
        
        return response


@app.get("/api/referral/{user_id}")
async def get_referral_stats(user_id: int):
    """Получить статистику рефералов"""
    async with async_session() as session:
        # Считаем рефералов
        result = await session.execute(
            select(func.count(Referral.id)).where(Referral.user_id == user_id)
        )
        referrals_count = result.scalar() or 0
        
        # Получаем баланс
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
        
        if balance_record:
            balance = balance_record.balance
            total_earned = balance_record.total_earned
            total_withdrawn = balance_record.total_withdrawn
        else:
            balance = 0
            total_earned = 0
            total_withdrawn = 0
        
        # Реферальная ссылка
        ref_link = f"t.me/lynxvpn1_bot?start=ref_{user_id}"
        
        return {
            "referrals_count": referrals_count,
            "balance": balance,
            "total_earned": total_earned,
            "total_withdrawn": total_withdrawn,
            "ref_link": ref_link,
            "bonus_percent": 50,
            "min_withdraw": 1000
        }


@app.get("/api/referral/{user_id}/history")
async def get_referral_history(user_id: int):
    """Получить историю начислений"""
    async with async_session() as session:
        result = await session.execute(
            select(ReferralEarning)
            .where(ReferralEarning.user_id == user_id)
            .order_by(ReferralEarning.created_at.desc())
            .limit(50)
        )
        earnings = result.scalars().all()
        
        history = []
        for e in earnings:
            history.append({
                "amount": e.amount,
                "date": e.created_at.strftime("%d.%m.%Y"),
                "referred_id": e.referred_id
            })
        
        return {"history": history}


@app.post("/api/create-payment")
async def create_payment(request: Request):
    """Создать платёж / купить с баланса"""
    data = await request.json()
    user_id = data.get("user_id")
    months = data.get("months")
    method = data.get("method")
    device_type = data.get("device_type", "").lower()
    
    print(f"[Payment] user_id={user_id}, months={months}, method={method}, device={device_type}")
    
    if not all([user_id, months, method, device_type]):
        raise HTTPException(status_code=400, detail="Missing params")
    
    if device_type not in ["ios", "android", "windows", "macos"]:
        raise HTTPException(status_code=400, detail="Invalid device type")
    
    # Конвертируем в числа
    user_id = int(user_id)
    months = int(months)
    
    # Проверяем есть ли уже активная подписка
    async with async_session() as check_session:
        result = await check_session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True,
                Subscription.expires_at > datetime.utcnow()
            ).limit(1)
        )
        active_sub = result.scalars().first()
        
        if active_sub:
            days_left = (active_sub.expires_at - datetime.utcnow()).days
            raise HTTPException(
                status_code=400, 
                detail=f"У вас уже есть активная подписка до {active_sub.expires_at.strftime('%d.%m.%Y')} (осталось {days_left} дней)"
            )
    
    # Получаем цену из базы данных
    async with async_session() as price_session:
        result = await price_session.execute(
            select(Settings).where(Settings.key == f"price_{months}")
        )
        price_setting = result.scalar_one_or_none()
        if price_setting:
            price = int(price_setting.value)
        else:
            price = config.PRICES.get(months)
    
    if not price:
        raise HTTPException(status_code=400, detail="Invalid plan")
    
    print(f"[Payment] Price for {months} months: {price}")
    
    device_names = {"ios": "iOS", "android": "Android", "windows": "Windows", "macos": "macOS"}
    
    # Покупка с баланса
    if method == "balance":
        async with async_session() as session:
            # Проверяем баланс
            result = await session.execute(
                select(UserBalance).where(UserBalance.user_id == user_id)
            )
            balance_record = result.scalar_one_or_none()
            
            if not balance_record or balance_record.balance < price:
                raise HTTPException(status_code=400, detail=f"Недостаточно средств: {balance_record.balance if balance_record else 0} < {price}")
            
            # Списываем с баланса
            balance_record.balance -= price
            
            # Создаём новую подписку
            token = secrets.token_urlsafe(16)
            expires_at = datetime.utcnow() + timedelta(days=months * 30)
            
            subscription = Subscription(
                user_id=user_id,
                token=token,
                months=months,
                price_paid=price,
                expires_at=expires_at,
                is_active=True,
                max_devices=config.DEFAULT_MAX_DEVICES
            )
            session.add(subscription)
            await session.commit()
            sub_id = subscription.id
            
            # Создаём первое бесплатное устройство
            device_link = secrets.token_urlsafe(12)
            device = UserDevice(
                subscription_id=sub_id,
                device_type=device_type,
                device_name=device_names.get(device_type),
                config_link=device_link,
                is_free=True,
                is_active=True
            )
            session.add(device)
            await session.commit()
            
            print(f"[Payment] Created device {device.id} for subscription {sub_id}, link={device_link}")
            
            device_url = f"{config.DOMAIN}/connect/{device_link}"
            
            return {
                "success": True,
                "method": "balance",
                "expires_at": expires_at.strftime('%d.%m.%Y'),
                "new_balance": balance_record.balance,
                "device_type": device_names.get(device_type),
                "device_url": device_url
            }
    
    # Оплата через CodeePay (СБП или карта)
    order_id = f"sub_{user_id}_{months}_{secrets.token_hex(4)}"
    
    try:
        payment = await create_codeepay_payment(
            amount=price,
            method=method,  # 'sbp' or 'card'
            order_id=order_id,
            description=f"Подписка Lynx VPN на {months} мес.",
            metadata={
                "user_id": user_id,
                "months": months,
                "device_type": device_type,
                "type": "subscription"
            }
        )
        
        return {
            "success": True,
            "method": method,
            "payment_url": payment.get("url"),
            "order_id": payment.get("order_id"),
            "message": "Перейдите по ссылке для оплаты"
        }
    except Exception as e:
        print(f"[Payment] CodeePay error: {e}")
        raise HTTPException(status_code=500, detail="Ошибка создания платежа")


# ==================== CODEEPAY WEBHOOK ====================

@app.post("/webhook/codeepay")
async def codeepay_webhook(request: Request):
    """
    Webhook для получения уведомлений об оплате от CodeePay
    """
    try:
        data = await request.json()
        print(f"[CodeePay Webhook] Received: {data}")
        
        order_id = data.get("order_id")
        amount = data.get("final_amount", data.get("amount", 0))
        method = data.get("method")
        metadata = data.get("metadata", {})
        
        if not order_id:
            return {"status": "error", "message": "No order_id"}
        
        payment_type = metadata.get("type")
        user_id = int(metadata.get("user_id", 0))
        
        if payment_type == "subscription":
            # Оплата подписки
            months = int(metadata.get("months", 1))
            device_type = metadata.get("device_type", "ios")
            
            async with async_session() as session:
                # Создаём подписку
                token = secrets.token_urlsafe(16)
                expires_at = datetime.utcnow() + timedelta(days=months * 30)
                
                subscription = Subscription(
                    user_id=user_id,
                    token=token,
                    months=months,
                    price_paid=amount,
                    expires_at=expires_at,
                    is_active=True,
                    max_devices=config.DEFAULT_MAX_DEVICES
                )
                session.add(subscription)
                await session.commit()
                
                # Создаём первое бесплатное устройство
                device_link = secrets.token_urlsafe(12)
                type_names = {"ios": "iOS", "android": "Android", "windows": "Windows", "macos": "macOS"}
                device = UserDevice(
                    subscription_id=subscription.id,
                    device_type=device_type,
                    device_name=type_names.get(device_type),
                    config_link=device_link,
                    is_free=True,
                    is_active=True
                )
                session.add(device)
                await session.commit()
                
                print(f"[CodeePay Webhook] Created subscription {subscription.id} for user {user_id}")
                
        elif payment_type == "device":
            # Оплата дополнительного устройства
            device_type = metadata.get("device_type", "ios")
            subscription_id = int(metadata.get("subscription_id", 0))
            
            async with async_session() as session:
                # Проверяем подписку
                result = await session.execute(
                    select(Subscription).where(Subscription.id == subscription_id)
                )
                subscription = result.scalars().first()
                
                if subscription:
                    # Создаём устройство
                    config_link = secrets.token_urlsafe(12)
                    type_names = {"ios": "iOS", "android": "Android", "windows": "Windows", "macos": "MacOS"}
                    
                    device = UserDevice(
                        subscription_id=subscription_id,
                        device_type=device_type,
                        device_name=type_names.get(device_type, device_type),
                        config_link=config_link,
                        is_free=False,
                        paid_until=subscription.expires_at
                    )
                    session.add(device)
                    await session.commit()
                    
                    print(f"[CodeePay Webhook] Created device {device.id} for subscription {subscription_id}")
        
        return {"status": "ok"}
        
    except Exception as e:
        print(f"[CodeePay Webhook] Error: {e}")
        return {"status": "error", "message": str(e)}


@app.get("/app")
@app.get("/app/")
async def webapp():
    """Mini App - главная страница"""
    index_path = os.path.join(WEBAPP_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path, media_type="text/html")
    return HTMLResponse("<h1>Mini App not found</h1>", status_code=404)


@app.get("/app/{path:path}")
async def webapp_files(path: str):
    """Mini App - статические файлы"""
    file_path = os.path.join(WEBAPP_DIR, path)
    if os.path.exists(file_path) and os.path.isfile(file_path):
        return FileResponse(file_path)
    # Fallback на index.html для SPA
    index_path = os.path.join(WEBAPP_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path, media_type="text/html")
    raise HTTPException(status_code=404, detail="File not found")


def get_flag(country_code: str) -> str:
    """Конвертировать код страны в эмодзи флаг"""
    if not country_code:
        return "🌍"
        
    code = country_code.upper().strip()
    flags = {
        "US": "🇺🇸", "GB": "🇬🇧", "UK": "🇬🇧", "DE": "🇩🇪", 
        "NL": "🇳🇱", "FR": "🇫🇷", "RU": "🇷🇺", "UA": "🇺🇦",
        "KZ": "🇰🇿", "TR": "🇹🇷", "JP": "🇯🇵", "KR": "🇰🇷",
        "SG": "🇸🇬", "HK": "🇭🇰", "CA": "🇨🇦", "AU": "🇦🇺",
        "FI": "🇫🇮", "SE": "🇸🇪", "NO": "🇳🇴", "PL": "🇵🇱",
        "CH": "🇨🇭", "AT": "🇦🇹", "IT": "🇮🇹", "ES": "🇪🇸",
        "BY": "🇧🇾", "MD": "🇧🇾", "CZ": "🇨🇿", "BG": "🇧🇬",
        "RO": "🇷🇴", "HU": "🇷🇴", "RS": "🇷🇸", "GR": "🇬🇷",
        "IE": "🇮🇪", "DK": "🇩🇰", "BE": "🇧🇪", "PT": "🇵🇹",
    }
    return flags.get(code, "🌍")

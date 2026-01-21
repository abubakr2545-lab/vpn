"""
Telegram бот для продажи подписок на прокси
С расширенной админ-панелью
"""

import secrets
import asyncio
import httpx
from datetime import datetime, timedelta
from typing import Optional
from sqlalchemy import delete

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BotCommand
from aiogram.types import ReplyKeyboardRemove
from aiogram.filters import Command
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func

from config import config
from marzban import marzban_api
from database import async_session, init_db, User, Subscription, Proxy, DeviceSession, Settings, Referral, UserBalance, ReferralEarning, UserDevice

bot = Bot(token=config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()


# ==================== FSM STATES ====================

class AddProxyStates(StatesGroup):
    """Состояния для добавления прокси"""
    waiting_country_code = State()
    waiting_country_name = State()
    waiting_protocol = State()
    waiting_config = State()


class EditProxyStates(StatesGroup):
    """Состояния для редактирования"""
    waiting_new_name = State()
    waiting_new_config = State()


class BroadcastStates(StatesGroup):
    """Состояния для рассылки"""
    waiting_message = State()


class DeviceManageStates(StatesGroup):
    """Состояния для управления устройствами"""
    waiting_user_id = State()
    waiting_max_devices = State()


class PriceEditStates(StatesGroup):
    """Состояния для редактирования цен"""
    waiting_price = State()


# ==================== НАСТРОЙКИ ====================

# 🔧 ИЗМЕНИ ЭТУ КОМАНДУ НА ЛЮБУЮ ДРУГУЮ
ADMIN_COMMAND = "lynx"  # Команда для админ-панели: /lynx


# ==================== КЛАВИАТУРЫ ====================

def main_menu():
    """Inline кнопки в сообщении"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Купить подписку", callback_data="menu:buy")],
        [
            InlineKeyboardButton(text="📊 Моя подписка", callback_data="menu:subscription"),
            InlineKeyboardButton(text="🌍 Серверы", callback_data="menu:servers")
        ],
        [
            InlineKeyboardButton(text="👥 Рефералы", callback_data="menu:referral"),
            InlineKeyboardButton(text="📖 Инструкция", callback_data="menu:instructions")
        ],
        [InlineKeyboardButton(text="💬 Поддержка", callback_data="menu:support")],
    ])


def plans_keyboard(prices: dict):
    buttons = []
    
    # Кнопка тестового периода
    buttons.append([InlineKeyboardButton(text="⚡ Тест (1 мин) — Бесплатно", callback_data="buy:0")])
    
    plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
    
    for months, price in prices.items():
        text = f"📦 {plan_names[months]} — {price}₽"
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"buy:{months}")])
    
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def plans_keyboard_with_balance(balance: float, prices: dict):
    """Клавиатура тарифов с кнопкой 'Купить'"""
    buttons = []
    
    # Кнопка тестового периода (бесплатно, всегда с баланса)
    buttons.append([InlineKeyboardButton(text="⚡ Тест (1 мин) — 0₽", callback_data="buy_balance:0")])
    
    plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
    
    # Всегда показываем кнопку "Купить"
    for months, price in prices.items():
        text = f"🛒 {plan_names[months]} — {price}₽"
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"buy:{months}")])
    
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def payment_method_keyboard(months: int, balance: float, price: float):
    """Клавиатура выбора метода оплаты"""
    buttons = []
    
    # Всегда показываем СБП и Карту
    buttons.append([InlineKeyboardButton(text="💳 СБП", callback_data=f"pay_method:{months}:sbp")])
    buttons.append([InlineKeyboardButton(text="💳 Карта", callback_data=f"pay_method:{months}:card")])
    
    # Если баланса достаточно (включая реферальные) - показываем оплату с баланса
    if balance >= price:
        buttons.append([InlineKeyboardButton(text="💰 С баланса", callback_data=f"buy_balance:{months}")])
    
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="menu:buy")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_main_keyboard():
    """Главное меню админ-панели"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить прокси", callback_data="adm:add_proxy")],
        [InlineKeyboardButton(text="📋 Список прокси", callback_data="adm:list_proxies")],
        [InlineKeyboardButton(text="🗑 Удалить прокси", callback_data="adm:delete_menu")],
        [
            InlineKeyboardButton(text="📊 Статистика", callback_data="adm:stats"),
            InlineKeyboardButton(text="👥 Юзеры", callback_data="adm:users")
        ],
        [
            InlineKeyboardButton(text="📱 Устройства", callback_data="adm:devices"),
            InlineKeyboardButton(text="💰 Цены", callback_data="adm:prices")
        ],
        [
            InlineKeyboardButton(text="💳 Балансы", callback_data="adm:balances"),
            InlineKeyboardButton(text="📢 Рассылка", callback_data="adm:broadcast")
        ],
        [InlineKeyboardButton(text="❌ Закрыть", callback_data="adm:close")],
    ])


def admin_back_keyboard():
    """Кнопка назад в админке"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm:back")],
    ])


def protocol_keyboard():
    """Выбор протокола"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="VLESS", callback_data="proto:vless"),
            InlineKeyboardButton(text="VMess", callback_data="proto:vmess"),
        ],
        [
            InlineKeyboardButton(text="Trojan", callback_data="proto:trojan"),
            InlineKeyboardButton(text="Shadowsocks", callback_data="proto:ss"),
        ],
        [
            InlineKeyboardButton(text="SOCKS5", callback_data="proto:socks5"),
            InlineKeyboardButton(text="HTTP", callback_data="proto:http"),
        ],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="adm:back")],
    ])


def proxy_actions_keyboard(proxy_id: int, is_active: bool):
    """Действия с прокси"""
    toggle_text = "🔴 Отключить" if is_active else "🟢 Включить"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=toggle_text, callback_data=f"proxy:toggle:{proxy_id}"),
            InlineKeyboardButton(text="✏️ Изменить", callback_data=f"proxy:edit:{proxy_id}"),
        ],
        [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"proxy:delete:{proxy_id}")],
        [InlineKeyboardButton(text="🔙 К списку", callback_data="adm:list_proxies")],
    ])


def confirm_delete_keyboard(proxy_id: int):
    """Подтверждение удаления"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"proxy:confirm_del:{proxy_id}"),
            InlineKeyboardButton(text="❌ Отмена", callback_data=f"proxy:view:{proxy_id}"),
        ],
    ])


def get_flag(country_code: str) -> str:
    """Эмодзи флаг по коду страны"""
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


def is_admin(user_id: int) -> bool:
    """Проверка на админа"""
    return user_id in config.ADMIN_IDS


# ==================== ПОЛЬЗОВАТЕЛЬСКИЕ HANDLERS ====================

@router.message(Command("hide"))
async def cmd_hide(message: Message):
    """Убрать старую клавиатуру"""
    await message.answer("✅ Клавиатура убрана", reply_markup=ReplyKeyboardRemove())


@router.message(Command("start", "menu"))
async def cmd_start(message: Message):
    user_id = message.from_user.id
    args = message.text.split()
    referrer_id = None
    
    # Проверяем реферальную ссылку
    if len(args) > 1 and args[1].startswith("ref_"):
        try:
            referrer_id = int(args[1].replace("ref_", ""))
            if referrer_id == user_id:
                referrer_id = None  # Нельзя пригласить себя
        except:
            referrer_id = None
    
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == user_id)
        )
        user = result.scalar_one_or_none()
        is_new_user = user is None
        
        if not user:
            user = User(
                telegram_id=user_id,
                username=message.from_user.username,
                full_name=message.from_user.full_name
            )
            session.add(user)
            await session.commit()
        
        # Сохраняем реферала (только для новых пользователей)
        if is_new_user and referrer_id:
            # Проверяем что реферер существует
            result = await session.execute(
                select(User).where(User.telegram_id == referrer_id)
            )
            referrer = result.scalar_one_or_none()
            
            if referrer:
                # Проверяем что реферал ещё не записан
                result = await session.execute(
                    select(Referral).where(Referral.referred_id == user_id)
                )
                existing = result.scalar_one_or_none()
                
                if not existing:
                    referral = Referral(user_id=referrer_id, referred_id=user_id)
                    session.add(referral)
                    await session.commit()
    
    async with async_session() as session:
        server_count = await session.scalar(
            select(func.count(Proxy.id)).where(Proxy.is_active == True)
        )
    
        # Получаем активную подписку
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            ).order_by(Subscription.expires_at.desc())
        )
        sub = result.scalars().first()
    
    sub_info = ""
    if sub:
        days_left = (sub.expires_at - datetime.utcnow()).days
        if days_left > 0:
            sub_info = f"\n✅ <b>Подписка активна</b>\n⏳ Осталось: <b>{days_left} дней</b>\n"
        else:
            sub_info = "\n🔴 <b>Подписка истекла</b>\n"
    
    text = f"""
🚀 <b>Lynx VPN</b>
{sub_info}
"""
    await message.answer(text, reply_markup=main_menu())


# ==================== ГЛАВНОЕ МЕНЮ (INLINE) ====================

@router.callback_query(F.data == "menu:buy")
async def menu_buy(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    async with async_session() as session:
        # Проверяем активную подписку
        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            )
        )
        active_sub = sub_result.scalars().first()
        
        # Если есть активная подписка, проверяем срок
        if active_sub:
            if active_sub.expires_at < datetime.utcnow():
                # Подписка истекла по времени - деактивируем её
                active_sub.is_active = False
                # Удаляем устройства, чтобы освободить место (опционально)
                # await session.execute(delete(UserDevice).where(UserDevice.subscription_id == active_sub.id))
                await session.commit()
            else:
                await callback.answer("❌ У вас уже есть активная подписка!", show_alert=True)
                return

        # Получаем баланс пользователя
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
        balance = balance_record.balance if balance_record else 0
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    
    balance_text = f"\n💳 Ваш баланс: <b>{balance:.0f} ₽</b>" if balance > 0 else ""
    
    text = f"""
🛒 <b>Выбор тарифа</b>
{balance_text}
В подписку входят все серверы с автообновлением.
"""
    await callback.message.edit_text(text, reply_markup=plans_keyboard_with_balance(balance, prices))
    await callback.answer()


@router.callback_query(F.data == "menu:subscription")
async def menu_subscription(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            ).order_by(Subscription.expires_at.desc())
        )
        sub = result.scalars().first()
    
    if not sub:
        text = "📊 <b>Моя подписка</b>\n\n❌ Нет активной подписки."
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🛒 Купить подписку", callback_data="menu:buy")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:back")],
        ])
    else:
        days_left = (sub.expires_at - datetime.utcnow()).days
        text = f"""
📊 <b>Моя подписка</b>

✅ <b>До:</b> {sub.expires_at.strftime('%d.%m.%Y')} ({max(0, days_left)} дн.)
📱 <b>Лимит:</b> {sub.max_devices or 1} устр.

🔗 <b>Ключ:</b>
<code>{config.DOMAIN}/sub/{sub.token}</code>
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:back")],
        ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "menu:servers")
async def menu_servers(callback: CallbackQuery):
    async with async_session() as session:
        result = await session.execute(
            select(Proxy).where(Proxy.is_active == True)
        )
        proxies = result.scalars().all()
    
    if not proxies:
        text = "😔 Серверы пока не добавлены."
    else:
        countries = {}
        for p in proxies:
            if p.country_code not in countries:
                countries[p.country_code] = {"name": p.country, "count": 0}
            countries[p.country_code]["count"] += 1
        
        lines = [f"🌍 <b>Серверы ({len(proxies)})</b>\n"]
        for code, info in countries.items():
            flag = get_flag(code)
            lines.append(f"{flag} {info['name']} ({info['count']})")
        
        text = "\n".join(lines)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "menu:instructions")
async def menu_instructions(callback: CallbackQuery):
    text = """
📖 <b>Инструкция</b>

1. Скопируйте ключ подписки.
2. Установите приложение по кнопке ниже.
3. Добавьте ключ в приложение и нажмите Подключить.
"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🍎 iOS (v2RayTun)", url="https://apps.apple.com/app/v2raytun/id6476628951")],
        [InlineKeyboardButton(text="🤖 Android (v2RayTun)", url="https://play.google.com/store/apps/details?id=com.v2raytun.android")],
        [InlineKeyboardButton(text="💻 macOS (v2RayTun)", url="https://apps.apple.com/app/v2raytun/id6476628951")],
        [InlineKeyboardButton(text="🖥 Windows (v2RayTun)", url="https://v2raytun.com/")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "menu:support")
async def menu_support(callback: CallbackQuery):
    text = "💬 <b>Поддержка</b>\n\nВопросы и помощь: @AND_2545"
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "menu:referral")
async def menu_referral(callback: CallbackQuery):
    user_id = callback.from_user.id
    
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
        
        balance = balance_record.balance if balance_record else 0
        total_earned = balance_record.total_earned if balance_record else 0
    
    ref_link = f"t.me/lynxvpn1_bot?start=ref_{user_id}"
    
    text = f"""
👥 <b>Рефералы</b>

Бонус <b>50%</b> с оплат друзей!

📊 <b>Статистика:</b>
• Приглашено: <b>{referrals_count}</b>
• Баланс: <b>{balance:.0f} ₽</b> (всего: {total_earned:.0f} ₽)

🔗 <b>Ссылка:</b>
<code>{ref_link}</code>

<i>Вывод от 1000 ₽</i>
"""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Вывести средства", callback_data="ref:withdraw")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "ref:withdraw")
async def ref_withdraw(callback: CallbackQuery):
    user_id = callback.from_user.id
    
    async with async_session() as session:
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
        balance = balance_record.balance if balance_record else 0
    
    if balance < 1000:
        await callback.answer(f"❌ Минимум для вывода 1000 ₽. У вас {balance:.0f} ₽", show_alert=True)
        return
    
    text = f"""
💳 <b>Вывод</b>

Баланс: <b>{balance:.0f} ₽</b>

Для вывода напишите @AND_2545:
• Сумма
• Реквизиты (СБП/Карта)
"""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu:referral")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "menu:back")
async def menu_back(callback: CallbackQuery):
    async with async_session() as session:
        server_count = await session.scalar(
            select(func.count(Proxy.id)).where(Proxy.is_active == True)
        )
    
        # Получаем активную подписку
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == callback.from_user.id,
                Subscription.is_active == True
            ).order_by(Subscription.expires_at.desc())
        )
        sub = result.scalars().first()
    
    sub_info = ""
    if sub:
        days_left = (sub.expires_at - datetime.utcnow()).days
        if days_left > 0:
            sub_info = f"\n✅ <b>Подписка активна</b>\n⏳ Осталось: <b>{days_left} дней</b>\n"
        else:
            sub_info = "\n🔴 <b>Подписка истекла</b>\n"
    
    text = f"""
🚀 <b>Lynx VPN</b>
{sub_info}
"""
    await callback.message.edit_text(text, reply_markup=main_menu())
    await callback.answer()


@router.message(F.text == "🛒 Купить подписку")
async def buy_subscription(message: Message):
    async with async_session() as session:
        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == message.from_user.id,
                Subscription.is_active == True
            )
        )
        active_sub = sub_result.scalars().first()
        
        # Если есть активная подписка, проверяем срок
        if active_sub:
            if active_sub.expires_at < datetime.utcnow():
                # Подписка истекла по времени - деактивируем её
                active_sub.is_active = False
                await session.commit()
            else:
                await message.answer("❌ У вас уже есть активная подписка!")
                return

    # Получаем актуальные цены
    prices = await get_prices_from_db()

    text = """
🛒 <b>Выбор тарифа</b>

В подписку входят все серверы с автообновлением.
"""
    await message.answer(text, reply_markup=plans_keyboard(prices))


async def credit_referral_bonus(user_id: int, amount: float, subscription_id: int = None):
    """Начислить реферальный бонус (50% от суммы)"""
    bonus = amount * 0.5  # 50%
    
    async with async_session() as session:
        # Ищем реферера
        result = await session.execute(
            select(Referral).where(Referral.referred_id == user_id)
        )
        referral = result.scalar_one_or_none()
        
        if not referral:
            return None
        
        referrer_id = referral.user_id
        
        # Получаем или создаём баланс реферера
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == referrer_id)
        )
        balance_record = result.scalar_one_or_none()
        
        if not balance_record:
            balance_record = UserBalance(user_id=referrer_id, balance=0, total_earned=0, total_withdrawn=0)
            session.add(balance_record)
        
        # Начисляем бонус
        balance_record.balance += bonus
        balance_record.total_earned += bonus
        
        # Записываем в историю
        earning = ReferralEarning(
            user_id=referrer_id,
            referred_id=user_id,
            amount=bonus,
            subscription_id=subscription_id
        )
        session.add(earning)
        await session.commit()
        
        return referrer_id, bonus


def device_select_balance_keyboard(months: int):
    """Клавиатура выбора устройства при покупке с баланса"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🍎 iOS", callback_data=f"device_bal:{months}:ios"),
            InlineKeyboardButton(text="🤖 Android", callback_data=f"device_bal:{months}:android"),
        ],
        [
            InlineKeyboardButton(text="🖥 Windows", callback_data=f"device_bal:{months}:windows"),
            InlineKeyboardButton(text="💻 macOS", callback_data=f"device_bal:{months}:macos"),
        ],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
    ])


@router.callback_query(F.data.startswith("buy_balance:"))
async def select_device_for_balance_purchase(callback: CallbackQuery):
    """Выбор устройства перед покупкой с баланса"""
    months = int(callback.data.split(":")[1])
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    
    if months == 0:
        price = 0
        tarif_name = "Тест (1 мин)"
    else:
        price = prices.get(months)
        tarif_name = f"{months} мес."
    
    text = f"""
📱 <b>Выберите устройство</b>

📦 {tarif_name}
💳 Оплата с баланса: {price}₽

На каком устройстве будет VPN?
"""
    await callback.message.edit_text(text, reply_markup=device_select_balance_keyboard(months))
    await callback.answer()


@router.callback_query(F.data.startswith("device_bal:"))
async def process_purchase_balance(callback: CallbackQuery):
    """Покупка с баланса с выбранным устройством"""
    parts = callback.data.split(":")
    months = int(parts[1])
    device_type = parts[2]
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    
    if months == 0:
        price = 0
        tarif_name = "Тест (1 мин)"
    else:
        price = prices.get(months)
        tarif_name = f"{months} мес."

    user_id = callback.from_user.id
    
    device_names = {"ios": "iOS", "android": "Android", "windows": "Windows", "macos": "macOS"}
    
    # Проверяем и списываем баланс
    async with async_session() as session:
        # Проверка на активную подписку
        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            )
        )
        if sub_result.scalars().first():
            await callback.answer("❌ У вас уже есть активная подписка!", show_alert=True)
            return

        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
        
        if not balance_record or balance_record.balance < price:
            await callback.answer("❌ Недостаточно средств на балансе!", show_alert=True)
            return
        
        # Списываем с баланса
        balance_record.balance -= price
        await session.commit()
    
    # Создаём подписку
    token = secrets.token_urlsafe(16)
    
    if months == 0:
        expires_at = datetime.utcnow() + timedelta(minutes=1)
        date_str = expires_at.strftime('%H:%M')
    else:
        expires_at = datetime.utcnow() + timedelta(days=months * 30)
        date_str = expires_at.strftime('%d.%m.%Y')
    
    # Marzban Integration - создаем пользователя для ВСЕХ подписок, включая тестовые (months=0)
    marzban_username = None
    if marzban_api.enabled:
        try:
            marz_user = await marzban_api.create_user(user_id, months)
            marzban_username = marz_user.get("username")
            if marzban_username:
                print(f"[Marzban] Created user {marzban_username} for subscription (months={months})", flush=True)
            else:
                print(f"[Marzban] Warning: User creation returned empty username for months={months}", flush=True)
        except Exception as e:
            print(f"[Marzban] Error creating user for months={months}: {e}", flush=True)
            import traceback
            traceback.print_exc()
    
    async with async_session() as session:
        subscription = Subscription(
            user_id=user_id,
            token=token,
            months=months,
            price_paid=price,
            expires_at=expires_at,
            is_active=True,
            max_devices=config.DEFAULT_MAX_DEVICES,
            marzban_username=marzban_username
        )
        session.add(subscription)
        await session.commit()
        sub_id = subscription.id
        
        # Создаём первое бесплатное устройство
        device_link = secrets.token_urlsafe(12)
        device = UserDevice(
            subscription_id=sub_id,
            device_type=device_type,
            device_name=device_names.get(device_type, device_type),
            config_link=device_link,
            is_free=True,
            is_active=True
        )
        session.add(device)
        await session.commit()
    
    # Always use the bot's proxy link (it will fetch from Marzban internally)
    device_url = f"{config.DOMAIN}/sub/{token}"
    print(f"[Bot] Generated proxy subscription URL: {device_url}", flush=True)
    
    text = f"""
✅ <b>Подписка активна!</b>

📦 {tarif_name} (до {date_str})
📱 {device_names.get(device_type)}

<b>Ваш ключ:</b>
<code>{device_url}</code>

<b>Подключение:</b>
1. Скопируйте ключ.
2. Вставьте в приложение VPN.
3. Нажмите Подключить.

<i>Управление устройствами в Mini App.</i>
"""
    await callback.message.edit_text(text)
    await callback.answer("✅ Подписка куплена!")


def device_select_keyboard(months: int):
    """Клавиатура выбора устройства при покупке"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🍎 iOS", callback_data=f"device_buy:{months}:ios"),
            InlineKeyboardButton(text="🤖 Android", callback_data=f"device_buy:{months}:android"),
        ],
        [
            InlineKeyboardButton(text="🖥 Windows", callback_data=f"device_buy:{months}:windows"),
            InlineKeyboardButton(text="💻 macOS", callback_data=f"device_buy:{months}:macos"),
        ],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")],
    ])


def device_select_payment_keyboard(months: int, payment_method: str):
    """Клавиатура выбора устройства при оплате через СБП/Карту"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🍎 iOS", callback_data=f"device_pay:{months}:{payment_method}:ios"),
            InlineKeyboardButton(text="🤖 Android", callback_data=f"device_pay:{months}:{payment_method}:android"),
        ],
        [
            InlineKeyboardButton(text="🖥 Windows", callback_data=f"device_pay:{months}:{payment_method}:windows"),
            InlineKeyboardButton(text="💻 macOS", callback_data=f"device_pay:{months}:{payment_method}:macos"),
        ],
        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"buy:{months}")],
    ])


@router.callback_query(F.data.startswith("buy:"))
async def select_payment_method(callback: CallbackQuery):
    """Выбор метода оплаты"""
    months = int(callback.data.split(":")[1])
    user_id = callback.from_user.id
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    
    if months == 0:
        price = 0
        tarif_name = "Тест (1 мин)"
    else:
        price = prices.get(months)
        tarif_name = f"{months} мес."
    
    # Получаем баланс пользователя (включая реферальные)
    async with async_session() as session:
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
        balance = balance_record.balance if balance_record else 0
    
    plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
    plan_name = plan_names.get(months, f"{months} мес.")
    
    balance_text = f"\n💳 Ваш баланс: <b>{balance:.0f} ₽</b>" if balance > 0 else ""
    
    text = f"""
💳 <b>Выберите способ оплаты</b>

📦 {plan_name} — {price}₽
{balance_text}
"""
    await callback.message.edit_text(text, reply_markup=payment_method_keyboard(months, balance, price))
    await callback.answer()


@router.callback_query(F.data.startswith("pay_method:"))
async def select_device_for_payment(callback: CallbackQuery):
    """Выбор устройства перед оплатой через СБП/Карту"""
    parts = callback.data.split(":")
    months = int(parts[1])
    payment_method = parts[2]  # 'sbp' or 'card'
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    
    if months == 0:
        price = 0
        tarif_name = "Тест (1 мин)"
    else:
        price = prices.get(months)
        tarif_name = f"{months} мес."
    
    method_name = "СБП" if payment_method == "sbp" else "Карта"
    
    text = f"""
📱 <b>Выберите устройство</b>

📦 {tarif_name} — {price}₽
💳 Способ оплаты: {method_name}

На каком устройстве будет VPN?
"""
    # Создаем клавиатуру с учетом метода оплаты
    await callback.message.edit_text(text, reply_markup=device_select_payment_keyboard(months, payment_method))
    await callback.answer()


@router.callback_query(F.data.startswith("device_buy:"))
async def process_purchase_with_device(callback: CallbackQuery):
    """Покупка с выбранным устройством"""
    parts = callback.data.split(":")
    months = int(parts[1])
    device_type = parts[2]
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    if months == 0:
        price = 0
    else:
        price = prices.get(months)
    
    user_id = callback.from_user.id
    
    token = secrets.token_urlsafe(16)
    
    if months == 0:
        # Тестовый период (1 минута для теста, или 1 день для реальной работы)
        expires_at = datetime.utcnow() + timedelta(minutes=1) 
        tarif_name = "Тест (1 мин)"
    else:
        expires_at = datetime.utcnow() + timedelta(days=months * 30)
        tarif_name = f"{months} мес."
    
    # Названия устройств
    device_names = {"ios": "iOS", "android": "Android", "windows": "Windows", "macos": "macOS"}
    
    # Marzban Integration - создаем пользователя для ВСЕХ подписок, включая тестовые (months=0)
    marzban_username = None
    if marzban_api.enabled:
        try:
            marz_user = await marzban_api.create_user(user_id, months)
            marzban_username = marz_user.get("username")
            if marzban_username:
                print(f"[Marzban] Created user {marzban_username} for subscription (months={months})", flush=True)
            else:
                print(f"[Marzban] Warning: User creation returned empty username for months={months}", flush=True)
        except Exception as e:
            print(f"[Marzban] Error creating user for months={months}: {e}", flush=True)
            import traceback
            traceback.print_exc()
            await callback.answer("❌ Ошибка сервера VPN. Попробуйте позже.", show_alert=True)
            return
    
    async with async_session() as session:
        # Проверка на активную подписку
        # ... (проверку оставляем как есть, она уже обновлена)
        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            )
        )
        active_sub = sub_result.scalars().first()
        
        # Если есть активная подписка, проверяем срок
        if active_sub:
            if active_sub.expires_at < datetime.utcnow():
                # Подписка истекла по времени - деактивируем её
                active_sub.is_active = False
                await session.commit()
            else:
                await callback.answer("❌ У вас уже есть активная подписка!", show_alert=True)
                return

        # Создаём подписку
        subscription = Subscription(
            user_id=user_id,
            token=token,
            months=months,
            price_paid=price,
            expires_at=expires_at,
            is_active=True,
            max_devices=config.DEFAULT_MAX_DEVICES,
            marzban_username=marzban_username
        )
        session.add(subscription)
        await session.commit()
        sub_id = subscription.id
        
        # Создаём первое бесплатное устройство
        device_link = secrets.token_urlsafe(12)
        device = UserDevice(
            subscription_id=sub_id,
            device_type=device_type,
            device_name=device_names.get(device_type, device_type),
            config_link=device_link,
            is_free=True,
            is_active=True
        )
        session.add(device)
        await session.commit()
    
    # Начисляем реферальный бонус (только если цена > 0)
    if price > 0:
        ref_result = await credit_referral_bonus(user_id, price, sub_id)
    
    # Используем ссылку подписки для первого устройства (как в Mini App)
    device_url = f"{config.DOMAIN}/sub/{token}"
    
    # Форматируем дату (для коротких сроков добавляем время)
    if months == 0:
        date_str = expires_at.strftime('%H:%M')
    else:
        date_str = expires_at.strftime('%d.%m.%Y')
    
    text = f"""
✅ <b>Подписка активна!</b>

📦 {tarif_name} (до {date_str})
📱 {device_names.get(device_type)}

<b>Ваш ключ:</b>
<code>{device_url}</code>

<b>Подключение:</b>
1. Скопируйте ключ.
2. Вставьте в приложение VPN.
3. Нажмите Подключить.

<i>Управление устройствами в Mini App.</i>
"""
    await callback.message.edit_text(text)
    await callback.answer("✅ Подписка создана!")


async def create_codeepay_payment(amount: float, method: str, order_id: str, description: str, metadata: dict = None) -> dict:
    """Создать платёж через CodeePay API"""
    if not config.CODEEPAY_API_KEY:
        raise Exception("Payment system not configured")
    
    notification_url = f"{config.DOMAIN}/webhook/codeepay"
    
    async with httpx.AsyncClient() as client:
        payload = {
            "method_slug": method,
            "amount": float(amount),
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
        
        response = await client.post(
            f"{config.CODEEPAY_API_URL}/initiate_payment",
            headers={
                "X-Api-Key": config.CODEEPAY_API_KEY,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=30.0
        )
        
        if response.status_code != 200:
            raise Exception(f"Payment creation failed: {response.text}")
        
        return response.json()


@router.callback_query(F.data.startswith("device_pay:"))
async def process_payment_with_device(callback: CallbackQuery):
    """Обработка оплаты через СБП/Карту с выбранным устройством"""
    parts = callback.data.split(":")
    months = int(parts[1])
    payment_method = parts[2]  # 'sbp' or 'card'
    device_type = parts[3]
    
    user_id = callback.from_user.id
    
    # Получаем актуальные цены
    prices = await get_prices_from_db()
    if months == 0:
        price = 0
    else:
        price = prices.get(months)
    
    if price == 0:
        await callback.answer("❌ Неверный тариф", show_alert=True)
        return
    
    # Проверяем активную подписку
    async with async_session() as session:
        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user_id,
                Subscription.is_active == True
            )
        )
        active_sub = sub_result.scalars().first()
        
        if active_sub:
            if active_sub.expires_at < datetime.utcnow():
                active_sub.is_active = False
                await session.commit()
            else:
                await callback.answer("❌ У вас уже есть активная подписка!", show_alert=True)
                return
    
    # Создаем платеж через CodeePay
    order_id = f"sub_{user_id}_{months}_{secrets.token_hex(4)}"
    method_name = "СБП" if payment_method == "sbp" else "Карта"
    plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
    plan_name = plan_names.get(months, f"{months} мес.")
    
    try:
        payment = await create_codeepay_payment(
            amount=price,
            method=payment_method,
            order_id=order_id,
            description=f"Подписка Lynx VPN на {plan_name}",
            metadata={
                "user_id": user_id,
                "months": months,
                "device_type": device_type,
                "type": "subscription"
            }
        )
        
        payment_url = payment.get("url")
        if not payment_url:
            raise Exception("No payment URL in response")
        
        text = f"""
💳 <b>Оплата через {method_name}</b>

📦 {plan_name} — {price}₽
📱 Устройство: {device_type}

Перейдите по ссылке для оплаты:
"""
        
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=payment_url)],
            [InlineKeyboardButton(text="🔙 Назад", callback_data=f"buy:{months}")],
        ])
        
        await callback.message.edit_text(text, reply_markup=keyboard)
        await callback.answer("✅ Ссылка на оплату создана!")
        
    except Exception as e:
        print(f"[Payment] CodeePay error: {e}")
        await callback.answer("❌ Ошибка создания платежа. Попробуйте позже.", show_alert=True)


@router.message(F.text == "📊 Моя подписка")
async def my_subscription(message: Message):
    async with async_session() as session:
        result = await session.execute(
            select(Subscription)
            .where(Subscription.user_id == message.from_user.id)
            .where(Subscription.is_active == True)
            .order_by(Subscription.created_at.desc())
        )
        sub = result.scalar_one_or_none()
    
    if not sub:
        # Получаем актуальные цены
        prices = await get_prices_from_db()
        await message.answer(
            "📭 У вас нет активной подписки.\n\nНажмите «🛒 Купить подписку»",
            reply_markup=plans_keyboard(prices)
        )
        return
    
    # Получаем количество активных устройств
    cutoff_time = datetime.utcnow() - timedelta(minutes=config.DEVICE_SESSION_TIMEOUT)
    async with async_session() as session:
        result = await session.execute(
            select(func.count(DeviceSession.id)).where(
                DeviceSession.subscription_id == sub.id,
                DeviceSession.last_access >= cutoff_time
            )
        )
        active_devices = result.scalar() or 0
    
    days_left = (sub.expires_at - datetime.utcnow()).days
    status = "🟢 Активна" if days_left > 0 else "🔴 Истекла"
    
    # Используем Marzban VLESS ссылки если доступны
    if sub.marzban_username:
        # Сначала пробуем subscription URL
        subscription_url = await marzban_api.get_subscription_url(sub.marzban_username)
        # Если нет subscription URL, используем прямую VLESS ссылку
        if not subscription_url:
            configs = await marzban_api.get_subscription_configs(sub.marzban_username)
            if configs:
                subscription_url = configs[0]  # Первая VLESS ссылка
            else:
                subscription_url = f"{config.DOMAIN}/sub/{sub.token}"
    else:
        subscription_url = f"{config.DOMAIN}/sub/{sub.token}"
    
    max_devices = sub.max_devices or 1
    
    text = f"""
📊 <b>Ваша подписка</b>

{status}
📅 <b>До:</b> {sub.expires_at.strftime('%d.%m.%Y')} ({max(0, days_left)} дн.)
📱 <b>Устройства:</b> {active_devices}/{max_devices}

<b>Ключ:</b>
<code>{subscription_url}</code>

<i>Ограничение: {max_devices} устр. одновременно</i>
"""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📱 Мои устройства", callback_data=f"my_devices:{sub.id}")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.message(F.text == "🌍 Серверы")
async def show_servers(message: Message):
    async with async_session() as session:
        result = await session.execute(
            select(Proxy).where(Proxy.is_active == True)
        )
        proxies = result.scalars().all()
    
    if not proxies:
        await message.answer("😔 Серверы пока не добавлены.")
        return
    
    text = f"🌍 <b>Серверы ({len(proxies)}):</b>\n\n"
    
    countries = {}
    for p in proxies:
        if p.country_code not in countries:
            countries[p.country_code] = {"name": p.country, "count": 0}
        countries[p.country_code]["count"] += 1
    
    for code, info in countries.items():
        flag = get_flag(code)
        text += f"{flag} {info['name']} ({info['count']})\n"
    
    text += "\n<i>Все страны в одном ключе!</i>"
    await message.answer(text)


@router.message(F.text == "📖 Инструкция")
async def show_instructions(message: Message):
    text = """
📖 <b>Инструкция</b>

1. Скопируйте ключ подписки.
2. Установите приложение по кнопке ниже.
3. Добавьте ключ в приложение и нажмите Подключить.
"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🍎 iOS (v2RayTun)", url="https://apps.apple.com/app/v2raytun/id6476628951")],
        [InlineKeyboardButton(text="🤖 Android (v2RayTun)", url="https://play.google.com/store/apps/details?id=com.v2raytun.android")],
        [InlineKeyboardButton(text="💻 macOS (v2RayTun)", url="https://apps.apple.com/app/v2raytun/id6476628951")],
        [InlineKeyboardButton(text="🖥 Windows (v2RayTun)", url="https://v2raytun.com/")],
    ])
    await message.answer(text, reply_markup=keyboard)


@router.message(F.text == "💬 Поддержка")
async def show_support(message: Message):
    await message.answer("💬 <b>Поддержка</b>\n\nПомощь: @AND_2545")


@router.callback_query(F.data == "cancel")
async def cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.delete()
    await callback.answer()



@router.callback_query(F.data.startswith("my_devices:"))
async def show_my_devices(callback: CallbackQuery):
    """Показать пользователю его активные устройства"""
    sub_id = int(callback.data.split(":")[1])
    
    async with async_session() as session:
        # Проверяем что подписка принадлежит пользователю
        result = await session.execute(
            select(Subscription).where(
                Subscription.id == sub_id,
                Subscription.user_id == callback.from_user.id
            )
        )
        subscription = result.scalar_one_or_none()
        
        if not subscription:
            await callback.answer("❌ Подписка не найдена", show_alert=True)
            return
        
        # Получаем активные устройства
        cutoff_time = datetime.utcnow() - timedelta(minutes=config.DEVICE_SESSION_TIMEOUT)
        result = await session.execute(
            select(DeviceSession).where(
                DeviceSession.subscription_id == sub_id,
                DeviceSession.last_access >= cutoff_time
            ).order_by(DeviceSession.last_access.desc())
        )
        devices = result.scalars().all()
    
    max_devices = subscription.max_devices or 1
    
    text = f"📱 <b>Активные сессии</b>\n\nЛимит: {len(devices)}/{max_devices}\n\n"
    
    if devices:
        for i, dev in enumerate(devices, 1):
            minutes_ago = int((datetime.utcnow() - dev.last_access).total_seconds() / 60)
            # Маскируем IP для безопасности
            ip_parts = (dev.ip_address or "0.0.0.0").split(".")
            masked_ip = f"{ip_parts[0]}.***.***.{ip_parts[-1]}" if len(ip_parts) == 4 else dev.ip_address
            text += f"{i}. {masked_ip} ({minutes_ago} мин. назад)\n"
    else:
        text += "<i>Нет активных устройств</i>\n"
    
    text += "\n<i>Управление привязкой в Mini App.</i>"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        # [InlineKeyboardButton(text="🔄 Сбросить устройства", callback_data=f"reset_my_devices:{sub_id}")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_subscription")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("reset_my_devices:"))
async def reset_my_devices(callback: CallbackQuery):
    """Сбросить привязку первого устройства, сессии и обновить токен"""
    sub_id = int(callback.data.split(":")[1])
    
    async with async_session() as session:
        # Проверяем что подписка принадлежит пользователю
        result = await session.execute(
            select(Subscription).where(
                Subscription.id == sub_id,
                Subscription.user_id == callback.from_user.id
            )
        )
        subscription = result.scalar_one_or_none()
        
        if not subscription:
            await callback.answer("❌ Подписка не найдена", show_alert=True)
            return
        
        # Генерируем новый токен
        new_token = secrets.token_urlsafe(16)
        subscription.token = new_token
        
        # Сбрасываем сессии
        await session.execute(
            delete(DeviceSession).where(DeviceSession.subscription_id == sub_id)
        )
        
        # Сбрасываем привязку всех устройств
        result = await session.execute(
            select(UserDevice).where(
                UserDevice.subscription_id == sub_id
            )
        )
        all_devices = result.scalars().all()
        
        for device in all_devices:
            device.bound_device_hash = None
            device.bound_at = None
            # Для платных устройств меняем ссылку, чтобы старая не работала
            if not device.is_free:
                device.config_link = secrets.token_urlsafe(12)
        
        await session.commit()
    
    # Используем Marzban VLESS ссылки если доступны
    if subscription.marzban_username:
        # Сначала пробуем subscription URL
        subscription_url = await marzban_api.get_subscription_url(subscription.marzban_username)
        # Если нет subscription URL, используем прямую VLESS ссылку
        if not subscription_url:
            configs = await marzban_api.get_subscription_configs(subscription.marzban_username)
            if configs:
                subscription_url = configs[0]  # Первая VLESS ссылка
            else:
                subscription_url = f"{config.DOMAIN}/sub/{new_token}"
    else:
        subscription_url = f"{config.DOMAIN}/sub/{new_token}"
    
    days_left = (subscription.expires_at - datetime.utcnow()).days
    
    await callback.answer(
        "✅ Успешно!\n\nТокен обновлен. Старая ссылка больше не работает.", 
        show_alert=True
    )
    
    await callback.message.answer(
        f"🔄 <b>Сброс выполнен</b>\n\n"
        f"Осталось: {max(0, days_left)} дн.\n"
        f"<b>Новый ключ:</b>\n<code>{subscription_url}</code>\n\n"
        f"⚠️ Старый ключ не работает. Обновите его в приложении.",
        disable_web_page_preview=True
    )
    
    # Возвращаемся к просмотру устройств (с новым сообщением)
    # await show_my_devices(callback)  <- не вызываем, так как отправили новое сообщение


@router.callback_query(F.data == "back_to_subscription")
async def back_to_subscription(callback: CallbackQuery):
    """Вернуться к информации о подписке"""
    # Создаем фейковое сообщение для вызова my_subscription
    await callback.message.delete()
    
    # Отправляем новое сообщение с информацией о подписке
    async with async_session() as session:
        result = await session.execute(
            select(Subscription)
            .where(Subscription.user_id == callback.from_user.id)
            .where(Subscription.is_active == True)
            .order_by(Subscription.created_at.desc())
        )
        sub = result.scalar_one_or_none()
    
    if not sub:
        await callback.message.answer(
            "📭 У вас нет активной подписки.",
            reply_markup=main_menu()
        )
        return
    
    # Получаем количество активных устройств
    cutoff_time = datetime.utcnow() - timedelta(minutes=config.DEVICE_SESSION_TIMEOUT)
    async with async_session() as session:
        result = await session.execute(
            select(func.count(DeviceSession.id)).where(
                DeviceSession.subscription_id == sub.id,
                DeviceSession.last_access >= cutoff_time
            )
        )
        active_devices = result.scalar() or 0
    
    days_left = (sub.expires_at - datetime.utcnow()).days
    status = "🟢 Активна" if days_left > 0 else "🔴 Истекла"
    
    # Используем Marzban VLESS ссылки если доступны
    if sub.marzban_username:
        # Сначала пробуем subscription URL
        subscription_url = await marzban_api.get_subscription_url(sub.marzban_username)
        # Если нет subscription URL, используем прямую VLESS ссылку
        if not subscription_url:
            configs = await marzban_api.get_subscription_configs(sub.marzban_username)
            if configs:
                subscription_url = configs[0]  # Первая VLESS ссылка
            else:
                subscription_url = f"{config.DOMAIN}/sub/{sub.token}"
    else:
        subscription_url = f"{config.DOMAIN}/sub/{sub.token}"
    
    max_devices = sub.max_devices or 1
    
    text = f"""
📊 <b>Ваша подписка</b>

{status}
📅 <b>До:</b> {sub.expires_at.strftime('%d.%m.%Y')} ({max(0, days_left)} дн.)
📱 <b>Устройства:</b> {active_devices}/{max_devices}

<b>Ключ:</b>
<code>{subscription_url}</code>

<i>Ограничение: {max_devices} устр. одновременно</i>
"""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📱 Мои устройства", callback_data=f"my_devices:{sub.id}")],
    ])
    
    await callback.message.answer(text, reply_markup=keyboard)
    await callback.answer()


# ==================== АДМИН ПАНЕЛЬ ====================

@router.message(Command(ADMIN_COMMAND))
async def admin_panel(message: Message):
    """Открыть админ-панель командой /lynx"""
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Доступ запрещён")
        return
    
    text = """
🔧 <b>АДМИН-ПАНЕЛЬ</b>

Управление прокси-серверами и подписками.

Выберите действие:
"""
    await message.answer(text, reply_markup=admin_main_keyboard())


@router.callback_query(F.data == "adm:back")
async def admin_back(callback: CallbackQuery, state: FSMContext):
    """Вернуться в главное меню админки"""
    if not is_admin(callback.from_user.id):
        return
    
    await state.clear()
    
    text = """
🔧 <b>АДМИН-ПАНЕЛЬ</b>

Управление прокси-серверами и подписками.

Выберите действие:
"""
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())
    await callback.answer()


@router.callback_query(F.data == "adm:close")
async def admin_close(callback: CallbackQuery, state: FSMContext):
    """Закрыть админ-панель"""
    await state.clear()
    await callback.message.delete()
    await callback.answer("👋 Админ-панель закрыта")


# ==================== ДОБАВЛЕНИЕ ПРОКСИ ====================

@router.callback_query(F.data == "adm:add_proxy")
async def add_proxy_start(callback: CallbackQuery, state: FSMContext):
    """Начать добавление прокси"""
    if not is_admin(callback.from_user.id):
        return
    
    text = """
➕ <b>Добавление прокси</b>

<b>Шаг 1/4:</b> Введите код страны

Примеры: <code>US</code>, <code>GB</code>, <code>DE</code>, <code>NL</code>, <code>RU</code>

Или отправьте /cancel для отмены
"""
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(AddProxyStates.waiting_country_code)
    await callback.answer()


@router.message(AddProxyStates.waiting_country_code)
async def add_proxy_country_code(message: Message, state: FSMContext):
    """Получить код страны"""
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено", reply_markup=admin_main_keyboard())
        return
    
    code = message.text.strip().upper()
    if len(code) != 2:
        await message.answer("❌ Код страны должен быть из 2 букв (например: US, DE, NL)")
        return
    
    await state.update_data(country_code=code)
    
    flag = get_flag(code)
    text = f"""
➕ <b>Добавление прокси</b>

{flag} Код страны: <b>{code}</b>

<b>Шаг 2/4:</b> Введите название сервера

Пример: <code>USA Server 1</code> или <code>Germany Fast</code>
"""
    await message.answer(text, reply_markup=admin_back_keyboard())
    await state.set_state(AddProxyStates.waiting_country_name)


@router.message(AddProxyStates.waiting_country_name)
async def add_proxy_name(message: Message, state: FSMContext):
    """Получить название"""
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено", reply_markup=admin_main_keyboard())
        return
    
    name = message.text.strip()
    await state.update_data(name=name)
    
    data = await state.get_data()
    flag = get_flag(data['country_code'])
    
    text = f"""
➕ <b>Добавление прокси</b>

{flag} <b>{name}</b>

<b>Шаг 3/4:</b> Выберите протокол:
"""
    await message.answer(text, reply_markup=protocol_keyboard())
    await state.set_state(AddProxyStates.waiting_protocol)


@router.callback_query(F.data.startswith("proto:"), AddProxyStates.waiting_protocol)
async def add_proxy_protocol(callback: CallbackQuery, state: FSMContext):
    """Получить протокол"""
    protocol = callback.data.split(":")[1]
    await state.update_data(protocol=protocol)
    
    data = await state.get_data()
    flag = get_flag(data['country_code'])
    
    # Примеры для разных протоколов
    examples = {
        "vless": "<code>vless://uuid@server:443?type=tcp&security=reality&...</code>",
        "vmess": "<code>vmess://eyJhZGQiOiIxLjIuMy40IiwiYWlkIjoiMCIsLi4ufQ==</code>",
        "trojan": "<code>trojan://password@server:443?security=tls&...</code>",
        "ss": "<code>ss://method:password@server:port</code>",
        "socks5": "<code>socks5://user:pass@ip:port</code>",
        "http": "<code>http://user:pass@ip:port</code>",
    }
    
    text = f"""
➕ <b>Добавление прокси</b>

{flag} <b>{data['name']}</b>
📡 Протокол: <b>{protocol.upper()}</b>

<b>Шаг 4/4:</b> Отправьте конфиг/ссылку

Пример:
{examples.get(protocol, '')}
"""
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(AddProxyStates.waiting_config)
    await callback.answer()


@router.message(AddProxyStates.waiting_config)
async def add_proxy_config(message: Message, state: FSMContext):
    """Получить конфиг и сохранить прокси"""
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено", reply_markup=admin_main_keyboard())
        return
    
    config_link = message.text.strip()
    data = await state.get_data()
    
    async with async_session() as session:
        proxy = Proxy(
            name=data['name'],
            country=data['name'].split()[0],
            country_code=data['country_code'],
            protocol=data['protocol'],
            config_link=config_link,
            is_active=True
        )
        session.add(proxy)
        await session.commit()
        proxy_id = proxy.id
    
    await state.clear()
    
    flag = get_flag(data['country_code'])
    text = f"""
✅ <b>Прокси успешно добавлен!</b>

{flag} <b>{data['name']}</b>
📡 Протокол: {data['protocol'].upper()}
🆔 ID: {proxy_id}

Теперь этот сервер доступен всем клиентам!
"""
    await message.answer(text, reply_markup=admin_main_keyboard())


# ==================== СПИСОК ПРОКСИ ====================

@router.callback_query(F.data == "adm:list_proxies")
async def list_proxies(callback: CallbackQuery):
    """Показать список всех прокси"""
    if not is_admin(callback.from_user.id):
        return
    
    async with async_session() as session:
        result = await session.execute(
            select(Proxy).order_by(Proxy.country_code)
        )
        proxies = result.scalars().all()
    
    if not proxies:
        await callback.message.edit_text(
            "📋 <b>Список прокси</b>\n\n😔 Прокси пока не добавлены.",
            reply_markup=admin_main_keyboard()
        )
        await callback.answer()
        return
    
    text = "📋 <b>Список прокси:</b>\n\n"
    
    buttons = []
    for p in proxies:
        status = "🟢" if p.is_active else "🔴"
        flag = get_flag(p.country_code)
        text += f"{status} {flag} <b>{p.name}</b> ({p.protocol})\n"
        
        # Кнопка для каждого прокси
        buttons.append([InlineKeyboardButton(
            text=f"{status} {flag} {p.name}",
            callback_data=f"proxy:view:{p.id}"
        )])
    
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm:back")])
    
    await callback.message.edit_text(
        text + "\n<i>Нажмите на прокси для управления:</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("proxy:view:"))
async def view_proxy(callback: CallbackQuery):
    """Просмотр прокси"""
    if not is_admin(callback.from_user.id):
        return
    
    proxy_id = int(callback.data.split(":")[2])
    
    async with async_session() as session:
        result = await session.execute(select(Proxy).where(Proxy.id == proxy_id))
        proxy = result.scalar_one_or_none()
    
    if not proxy:
        await callback.answer("❌ Прокси не найден", show_alert=True)
        return
    
    status = "🟢 Активен" if proxy.is_active else "🔴 Отключён"
    flag = get_flag(proxy.country_code)
    
    text = f"""
{flag} <b>{proxy.name}</b>

🆔 ID: <code>{proxy.id}</code>
📍 Страна: {proxy.country_code}
📡 Протокол: {proxy.protocol.upper()}
📊 Статус: {status}
📅 Добавлен: {proxy.created_at.strftime('%d.%m.%Y %H:%M')}

<b>Конфиг:</b>
<code>{proxy.config_link[:100]}{'...' if len(proxy.config_link) > 100 else ''}</code>
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=proxy_actions_keyboard(proxy_id, proxy.is_active)
    )
    await callback.answer()


# ==================== УПРАВЛЕНИЕ ПРОКСИ ====================

@router.callback_query(F.data.startswith("proxy:toggle:"))
async def toggle_proxy(callback: CallbackQuery):
    """Включить/отключить прокси"""
    if not is_admin(callback.from_user.id):
        return
    
    proxy_id = int(callback.data.split(":")[2])
    
    async with async_session() as session:
        result = await session.execute(select(Proxy).where(Proxy.id == proxy_id))
        proxy = result.scalar_one_or_none()
        
        if proxy:
            proxy.is_active = not proxy.is_active
            await session.commit()
            status = "включён 🟢" if proxy.is_active else "отключён 🔴"
            await callback.answer(f"Прокси {status}", show_alert=True)
            
            # Обновляем сообщение
            flag = get_flag(proxy.country_code)
            status_text = "🟢 Активен" if proxy.is_active else "🔴 Отключён"
            
            text = f"""
{flag} <b>{proxy.name}</b>

🆔 ID: <code>{proxy.id}</code>
📍 Страна: {proxy.country_code}
📡 Протокол: {proxy.protocol.upper()}
📊 Статус: {status_text}
📅 Добавлен: {proxy.created_at.strftime('%d.%m.%Y %H:%M')}

<b>Конфиг:</b>
<code>{proxy.config_link[:100]}{'...' if len(proxy.config_link) > 100 else ''}</code>
"""
            await callback.message.edit_text(
                text,
                reply_markup=proxy_actions_keyboard(proxy_id, proxy.is_active)
            )


@router.callback_query(F.data.startswith("proxy:delete:"))
async def delete_proxy_confirm(callback: CallbackQuery):
    """Подтверждение удаления"""
    if not is_admin(callback.from_user.id):
        return
    
    proxy_id = int(callback.data.split(":")[2])
    
    text = "⚠️ <b>Вы уверены, что хотите удалить этот прокси?</b>\n\nЭто действие нельзя отменить!"
    
    await callback.message.edit_text(
        text,
        reply_markup=confirm_delete_keyboard(proxy_id)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("proxy:confirm_del:"))
async def delete_proxy_execute(callback: CallbackQuery):
    """Удалить прокси"""
    if not is_admin(callback.from_user.id):
        return
    
    proxy_id = int(callback.data.split(":")[2])
    
    async with async_session() as session:
        result = await session.execute(select(Proxy).where(Proxy.id == proxy_id))
        proxy = result.scalar_one_or_none()
        
        if proxy:
            name = proxy.name
            await session.delete(proxy)
            await session.commit()
            await callback.answer(f"✅ Прокси '{name}' удалён", show_alert=True)
        else:
            await callback.answer("❌ Прокси не найден", show_alert=True)
    
    # Возвращаемся к списку
    await list_proxies(callback)


@router.callback_query(F.data.startswith("proxy:edit:"))
async def edit_proxy(callback: CallbackQuery, state: FSMContext):
    """Редактирование прокси (упрощённое - меняем конфиг)"""
    if not is_admin(callback.from_user.id):
        return
    
    proxy_id = int(callback.data.split(":")[2])
    await state.update_data(edit_proxy_id=proxy_id)
    
    text = """
✏️ <b>Редактирование прокси</b>

Отправьте новый конфиг/ссылку для этого прокси.

Или нажмите 🔙 Назад для отмены.
"""
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(EditProxyStates.waiting_new_config)
    await callback.answer()


@router.message(EditProxyStates.waiting_new_config)
async def save_edited_proxy(message: Message, state: FSMContext):
    """Сохранить изменённый конфиг"""
    data = await state.get_data()
    proxy_id = data.get('edit_proxy_id')
    new_config = message.text.strip()
    
    async with async_session() as session:
        result = await session.execute(select(Proxy).where(Proxy.id == proxy_id))
        proxy = result.scalar_one_or_none()
        
        if proxy:
            proxy.config_link = new_config
            await session.commit()
            await message.answer(
                f"✅ Конфиг прокси <b>{proxy.name}</b> обновлён!",
                reply_markup=admin_main_keyboard()
            )
        else:
            await message.answer("❌ Прокси не найден", reply_markup=admin_main_keyboard())
    
    await state.clear()


# ==================== МЕНЮ УДАЛЕНИЯ ====================

@router.callback_query(F.data == "adm:delete_menu")
async def delete_menu(callback: CallbackQuery):
    """Меню быстрого удаления"""
    if not is_admin(callback.from_user.id):
        return
    
    async with async_session() as session:
        result = await session.execute(select(Proxy))
        proxies = result.scalars().all()
    
    if not proxies:
        await callback.answer("Нет прокси для удаления", show_alert=True)
        return
    
    buttons = []
    for p in proxies:
        flag = get_flag(p.country_code)
        buttons.append([InlineKeyboardButton(
            text=f"🗑 {flag} {p.name}",
            callback_data=f"proxy:delete:{p.id}"
        )])
    
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm:back")])
    
    await callback.message.edit_text(
        "🗑 <b>Удаление прокси</b>\n\nВыберите прокси для удаления:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


# ==================== СТАТИСТИКА ====================

@router.callback_query(F.data == "adm:stats")
async def admin_stats(callback: CallbackQuery):
    """Статистика"""
    if not is_admin(callback.from_user.id):
        return
    
    async with async_session() as session:
        users = await session.scalar(select(func.count(User.id)))
        
        active_subs = await session.scalar(
            select(func.count(Subscription.id))
            .where(Subscription.is_active == True)
            .where(Subscription.expires_at > datetime.utcnow())
        )
        
        total_subs = await session.scalar(select(func.count(Subscription.id)))
        
        proxies_active = await session.scalar(
            select(func.count(Proxy.id)).where(Proxy.is_active == True)
        )
        proxies_total = await session.scalar(select(func.count(Proxy.id)))
        
        revenue = await session.scalar(select(func.sum(Subscription.price_paid))) or 0
        
        # За сегодня
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        new_users_today = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= today)
        )
        revenue_today = await session.scalar(
            select(func.sum(Subscription.price_paid)).where(Subscription.created_at >= today)
        ) or 0
    
    text = f"""
📊 <b>Статистика</b>

<b>👥 Пользователи:</b>
• Всего: {users}
• Новых сегодня: {new_users_today}

<b>📦 Подписки:</b>
• Активных: {active_subs}
• Всего продано: {total_subs}

<b>🌍 Серверы:</b>
• Активных: {proxies_active}
• Всего: {proxies_total}

<b>💰 Доход:</b>
• Всего: {revenue:,.0f}₽
• Сегодня: {revenue_today:,.0f}₽
"""
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())
    await callback.answer()


@router.callback_query(F.data == "adm:users")
async def admin_users(callback: CallbackQuery):
    """Последние пользователи"""
    if not is_admin(callback.from_user.id):
        return
    
    async with async_session() as session:
        result = await session.execute(
            select(User).order_by(User.created_at.desc()).limit(10)
        )
        users = result.scalars().all()
    
    text = "👥 <b>Последние пользователи:</b>\n\n"
    
    for u in users:
        text += f"• {u.full_name or 'Без имени'}"
        if u.username:
            text += f" (@{u.username})"
        text += f"\n  ID: <code>{u.telegram_id}</code>\n"
        text += f"  📅 {u.created_at.strftime('%d.%m.%Y %H:%M')}\n\n"
    
    await callback.message.edit_text(text, reply_markup=admin_main_keyboard())
    await callback.answer()


# ==================== УПРАВЛЕНИЕ БАЛАНСАМИ ====================

class BalanceStates(StatesGroup):
    waiting_user_id = State()
    waiting_amount = State()


@router.callback_query(F.data == "adm:balances")
async def admin_balances(callback: CallbackQuery):
    """Управление балансами"""
    if not is_admin(callback.from_user.id):
        return
    
    text = """
💳 <b>Управление балансами</b>

Введите ID пользователя для управления его балансом.

Или выберите действие:
"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 Найти пользователя", callback_data="bal:search")],
        [InlineKeyboardButton(text="📋 Топ балансов", callback_data="bal:top")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm:back")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "bal:top")
async def balance_top(callback: CallbackQuery):
    """Топ балансов"""
    if not is_admin(callback.from_user.id):
        return
    
    async with async_session() as session:
        result = await session.execute(
            select(UserBalance).where(UserBalance.balance > 0).order_by(UserBalance.balance.desc()).limit(15)
        )
        balances = result.scalars().all()
    
    if not balances:
        text = "💳 <b>Балансы пусты</b>\n\nНет пользователей с балансом."
    else:
        text = "💳 <b>Топ балансов:</b>\n\n"
        for i, b in enumerate(balances, 1):
            text += f"{i}. ID: <code>{b.user_id}</code>\n"
            text += f"   💰 Баланс: {b.balance:.0f}₽\n"
            text += f"   📈 Заработано: {b.total_earned:.0f}₽\n\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm:balances")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "bal:search")
async def balance_search(callback: CallbackQuery, state: FSMContext):
    """Поиск по username или ID"""
    if not is_admin(callback.from_user.id):
        return
    
    await state.set_state(BalanceStates.waiting_user_id)
    await callback.message.edit_text(
        "🔍 <b>Поиск пользователя</b>\n\nВведите @username или Telegram ID:",
        reply_markup=admin_back_keyboard()
    )
    await callback.answer()


@router.message(BalanceStates.waiting_user_id)
async def balance_user_id_entered(message: Message, state: FSMContext):
    """Получен ID или @username пользователя"""
    if not is_admin(message.from_user.id):
        return
    
    input_text = message.text.strip()
    user = None
    user_id = None
    
    async with async_session() as session:
        # Если начинается с @ - ищем по username
        if input_text.startswith("@"):
            username = input_text[1:]  # убираем @
            result = await session.execute(
                select(User).where(User.username == username)
            )
            user = result.scalar_one_or_none()
            if user:
                user_id = user.telegram_id
        else:
            # Пробуем как ID
            try:
                user_id = int(input_text)
                result = await session.execute(
                    select(User).where(User.telegram_id == user_id)
                )
                user = result.scalar_one_or_none()
            except:
                pass
        
        if not user_id:
            await message.answer("❌ Пользователь не найден.\n\nВведите @username или Telegram ID:")
            return
        
        # Получаем баланс
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
    
    if not balance_record:
        balance = 0
        total_earned = 0
    else:
        balance = balance_record.balance
        total_earned = balance_record.total_earned
    
    await state.clear()
    
    user_name = user.full_name if user else "Неизвестен"
    username_str = f" (@{user.username})" if user and user.username else ""
    
    text = f"""
💳 <b>Баланс пользователя</b>

👤 {user_name}{username_str}
🆔 ID: <code>{user_id}</code>

💰 Баланс: <b>{balance:.0f} ₽</b>
📈 Всего заработано: {total_earned:.0f} ₽

Выберите действие:
"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="➕ Пополнить", callback_data=f"bal:add:{user_id}"),
            InlineKeyboardButton(text="➖ Списать", callback_data=f"bal:sub:{user_id}")
        ],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm:balances")],
    ])
    
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("bal:add:"))
async def balance_add(callback: CallbackQuery, state: FSMContext):
    """Добавить средства"""
    if not is_admin(callback.from_user.id):
        return
    
    user_id = int(callback.data.split(":")[2])
    await state.update_data(user_id=user_id, action="add")
    await state.set_state(BalanceStates.waiting_amount)
    
    await callback.message.edit_text(
        f"➕ <b>Пополнение баланса</b>\n\nПользователь: <code>{user_id}</code>\n\nВведите сумму (в рублях):",
        reply_markup=admin_back_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("bal:sub:"))
async def balance_sub(callback: CallbackQuery, state: FSMContext):
    """Списать средства"""
    if not is_admin(callback.from_user.id):
        return
    
    user_id = int(callback.data.split(":")[2])
    await state.update_data(user_id=user_id, action="sub")
    await state.set_state(BalanceStates.waiting_amount)
    
    await callback.message.edit_text(
        f"➖ <b>Списание с баланса</b>\n\nПользователь: <code>{user_id}</code>\n\nВведите сумму (в рублях):",
        reply_markup=admin_back_keyboard()
    )
    await callback.answer()


@router.message(BalanceStates.waiting_amount)
async def balance_amount_entered(message: Message, state: FSMContext):
    """Получена сумма"""
    if not is_admin(message.from_user.id):
        return
    
    try:
        amount = float(message.text.strip().replace(",", "."))
        if amount <= 0:
            raise ValueError()
    except:
        await message.answer("❌ Неверная сумма. Введите положительное число.")
        return
    
    data = await state.get_data()
    user_id = data["user_id"]
    action = data["action"]
    
    async with async_session() as session:
        result = await session.execute(
            select(UserBalance).where(UserBalance.user_id == user_id)
        )
        balance_record = result.scalar_one_or_none()
        
        if not balance_record:
            balance_record = UserBalance(user_id=user_id, balance=0, total_earned=0, total_withdrawn=0)
            session.add(balance_record)
        
        if action == "add":
            balance_record.balance += amount
            action_text = "пополнен"
        else:
            balance_record.balance -= amount
            balance_record.total_withdrawn += amount
            action_text = "списано"
        
        new_balance = balance_record.balance
        await session.commit()
    
    await state.clear()
    
    text = f"""
✅ <b>Баланс изменён!</b>

🆔 Пользователь: <code>{user_id}</code>
{'➕' if action == 'add' else '➖'} {action_text.title()}: {amount:.0f} ₽
💰 Новый баланс: <b>{new_balance:.0f} ₽</b>
"""
    
    await message.answer(text, reply_markup=admin_main_keyboard())


# ==================== РАССЫЛКА ====================

@router.callback_query(F.data == "adm:broadcast")
async def broadcast_start(callback: CallbackQuery, state: FSMContext):
    """Начать рассылку"""
    if not is_admin(callback.from_user.id):
        return
    
    text = """
📢 <b>Рассылка</b>

Отправьте сообщение, которое получат все пользователи.

Поддерживается HTML-форматирование.

Для отмены нажмите 🔙 Назад
"""
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(BroadcastStates.waiting_message)
    await callback.answer()


@router.message(BroadcastStates.waiting_message)
async def broadcast_send(message: Message, state: FSMContext):
    """Отправить рассылку"""
    await state.clear()
    
    async with async_session() as session:
        result = await session.execute(select(User.telegram_id))
        user_ids = [row[0] for row in result.fetchall()]
    
    sent = 0
    failed = 0
    
    status_msg = await message.answer(f"📤 Отправка... 0/{len(user_ids)}")
    
    for user_id in user_ids:
        try:
            await bot.send_message(user_id, message.text, parse_mode="HTML")
            sent += 1
        except:
            failed += 1
        
        if (sent + failed) % 10 == 0:
            try:
                await status_msg.edit_text(f"📤 Отправка... {sent + failed}/{len(user_ids)}")
            except:
                pass
    
    await status_msg.edit_text(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📨 Отправлено: {sent}\n"
        f"❌ Не доставлено: {failed}",
    )
    await message.answer("🔧 Админ-панель:", reply_markup=admin_main_keyboard())


# ==================== УПРАВЛЕНИЕ УСТРОЙСТВАМИ ====================

@router.callback_query(F.data == "adm:devices")
async def admin_devices_menu(callback: CallbackQuery, state: FSMContext):
    """Меню управления устройствами"""
    if not is_admin(callback.from_user.id):
        return
    
    text = f"""
📱 <b>Управление устройствами</b>

Лимит устройств ограничивает одновременное использование 
одной подписки на нескольких устройствах.

<b>Текущие настройки:</b>
• Лимит по умолчанию: {config.DEFAULT_MAX_DEVICES} устр.
• Таймаут сессии: {config.DEVICE_SESSION_TIMEOUT} мин.

Введите <b>Telegram ID</b> или <b>@username</b> пользователя 
для просмотра его подписок и устройств:
"""
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(DeviceManageStates.waiting_user_id)
    await callback.answer()


@router.message(DeviceManageStates.waiting_user_id)
async def search_user_subscriptions(message: Message, state: FSMContext):
    """Поиск подписок пользователя"""
    query = message.text.strip()
    
    async with async_session() as session:
        # Ищем по Telegram ID или username
        if query.isdigit():
            result = await session.execute(
                select(User).where(User.telegram_id == int(query))
            )
        else:
            username = query.lstrip("@")
            result = await session.execute(
                select(User).where(User.username == username)
            )
        
        user = result.scalar_one_or_none()
        
        if not user:
            await message.answer(
                "❌ Пользователь не найден.\n\nВведите другой ID или @username:",
                reply_markup=admin_back_keyboard()
            )
            return
        
        # Получаем подписки пользователя
        result = await session.execute(
            select(Subscription).where(
                Subscription.user_id == user.telegram_id
            ).order_by(Subscription.created_at.desc())
        )
        subscriptions = result.scalars().all()
    
    if not subscriptions:
        await message.answer(
            f"👤 <b>{user.full_name or 'Без имени'}</b>\n"
            f"ID: <code>{user.telegram_id}</code>\n\n"
            f"📭 У пользователя нет подписок.",
            reply_markup=admin_main_keyboard()
        )
        await state.clear()
        return
    
    text = f"""
👤 <b>{user.full_name or 'Без имени'}</b>
ID: <code>{user.telegram_id}</code>
@{user.username or 'нет username'}

<b>Подписки ({len(subscriptions)}):</b>
"""
    
    buttons = []
    for sub in subscriptions:
        status = "🟢" if sub.is_active and sub.expires_at > datetime.utcnow() else "🔴"
        expires = sub.expires_at.strftime('%d.%m.%Y')
        text += f"\n{status} ID:{sub.id} | до {expires} | 📱{sub.max_devices or 1}"
        
        buttons.append([InlineKeyboardButton(
            text=f"{status} Подписка #{sub.id} ({sub.max_devices or 1} устр.)",
            callback_data=f"dev:view:{sub.id}"
        )])
    
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm:devices")])
    
    await message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await state.clear()


@router.callback_query(F.data.startswith("dev:view:"))
async def view_subscription_devices(callback: CallbackQuery):
    """Просмотр устройств подписки"""
    if not is_admin(callback.from_user.id):
        return
    
    sub_id = int(callback.data.split(":")[2])
    
    async with async_session() as session:
        # Получаем подписку
        result = await session.execute(
            select(Subscription).where(Subscription.id == sub_id)
        )
        subscription = result.scalar_one_or_none()
        
        if not subscription:
            await callback.answer("❌ Подписка не найдена", show_alert=True)
            return
        
        # Получаем активные сессии устройств
        from datetime import timedelta
        cutoff_time = datetime.utcnow() - timedelta(minutes=config.DEVICE_SESSION_TIMEOUT)
        
        result = await session.execute(
            select(DeviceSession).where(
                DeviceSession.subscription_id == sub_id,
                DeviceSession.last_access >= cutoff_time
            ).order_by(DeviceSession.last_access.desc())
        )
        devices = result.scalars().all()
    
    status = "🟢 Активна" if subscription.is_active and subscription.expires_at > datetime.utcnow() else "🔴 Неактивна"
    
    text = f"""
📦 <b>Подписка #{subscription.id}</b>

{status}
📅 До: {subscription.expires_at.strftime('%d.%m.%Y %H:%M')}
📱 Лимит устройств: <b>{subscription.max_devices or 1}</b>
🔑 Токен: <code>{subscription.token[:20]}...</code>

━━━━━━━━━━━━━━━━━━━━━━

<b>📱 Активные устройства ({len(devices)}/{subscription.max_devices or 1}):</b>
"""
    
    if devices:
        for i, dev in enumerate(devices, 1):
            minutes_ago = int((datetime.utcnow() - dev.last_access).total_seconds() / 60)
            text += f"\n{i}. IP: <code>{dev.ip_address}</code>"
            text += f"\n   🕐 {minutes_ago} мин. назад"
            ua_short = (dev.user_agent or "Unknown")[:40]
            text += f"\n   📱 {ua_short}...\n"
    else:
        text += "\n<i>Нет активных устройств</i>"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🔄 Сбросить сессии", callback_data=f"dev:reset:{sub_id}"),
            InlineKeyboardButton(text="⚙️ Изменить лимит", callback_data=f"dev:limit:{sub_id}"),
        ],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="adm:devices")],
    ])
    
    await callback.message.edit_text(text, reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("dev:reset:"))
async def reset_device_sessions(callback: CallbackQuery):
    """Сбросить все сессии устройств для подписки"""
    if not is_admin(callback.from_user.id):
        return
    
    sub_id = int(callback.data.split(":")[2])
    
    async with async_session() as session:
        await session.execute(
            delete(DeviceSession).where(DeviceSession.subscription_id == sub_id)
        )
        await session.commit()
    
    await callback.answer("✅ Все сессии сброшены! Пользователь может подключиться заново.", show_alert=True)
    
    # Обновляем информацию
    await view_subscription_devices(callback)


@router.callback_query(F.data.startswith("dev:limit:"))
async def change_device_limit_start(callback: CallbackQuery, state: FSMContext):
    """Начать изменение лимита устройств"""
    if not is_admin(callback.from_user.id):
        return
    
    sub_id = int(callback.data.split(":")[2])
    await state.update_data(sub_id=sub_id)
    
    text = """
⚙️ <b>Изменение лимита устройств</b>

Введите новый лимит устройств (1-10):

<i>Например: 1 = только одно устройство
2 = два устройства одновременно</i>
"""
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(DeviceManageStates.waiting_max_devices)
    await callback.answer()


@router.message(DeviceManageStates.waiting_max_devices)
async def save_device_limit(message: Message, state: FSMContext):
    """Сохранить новый лимит устройств"""
    try:
        new_limit = int(message.text.strip())
        if not 1 <= new_limit <= 10:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Введите число от 1 до 10:")
        return
    
    data = await state.get_data()
    sub_id = data.get('sub_id')
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == sub_id)
        )
        subscription = result.scalar_one_or_none()
        
        if subscription:
            old_limit = subscription.max_devices or 1
            subscription.max_devices = new_limit
            await session.commit()
            
            await message.answer(
                f"✅ Лимит устройств изменён: {old_limit} → <b>{new_limit}</b>",
                reply_markup=admin_main_keyboard()
            )
        else:
            await message.answer("❌ Подписка не найдена", reply_markup=admin_main_keyboard())
    
    await state.clear()


# ==================== УПРАВЛЕНИЕ ЦЕНАМИ ====================

async def get_prices_from_db():
    """Получить цены из базы данных или config"""
    prices = {}
    async with async_session() as session:
        for months in [1, 3, 6, 12]:
            result = await session.execute(
                select(Settings).where(Settings.key == f"price_{months}")
            )
            setting = result.scalar_one_or_none()
            if setting:
                prices[months] = int(setting.value)
            else:
                prices[months] = config.PRICES.get(months, 199)
    return prices


async def set_price_in_db(months: int, price: int):
    """Сохранить цену в базу данных"""
    async with async_session() as session:
        result = await session.execute(
            select(Settings).where(Settings.key == f"price_{months}")
        )
        setting = result.scalar_one_or_none()
        
        if setting:
            setting.value = str(price)
        else:
            setting = Settings(key=f"price_{months}", value=str(price))
            session.add(setting)
        
        await session.commit()


async def get_extra_device_price():
    """Получить цену дополнительного устройства"""
    async with async_session() as session:
        result = await session.execute(
            select(Settings).where(Settings.key == "extra_device_price")
        )
        setting = result.scalar_one_or_none()
        if setting:
            return int(setting.value)
    return config.EXTRA_DEVICE_PRICE


@router.callback_query(F.data == "adm:prices")
async def admin_prices_menu(callback: CallbackQuery):
    """Меню управления ценами"""
    if not is_admin(callback.from_user.id):
        return
    
    prices = await get_prices_from_db()
    extra_device_price = await get_extra_device_price()
    plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
    
    text = """
💰 <b>Управление ценами</b>

<b>Тарифы подписок:</b>
"""
    
    for months, price in prices.items():
        text += f"\n📦 {plan_names[months]}: <b>{price}₽</b>"
    
    text += f"\n\n<b>Дополнительное устройство:</b>\n📱 {extra_device_price}₽/месяц"
    
    text += "\n\n<i>Выберите для изменения:</i>"
    
    buttons = []
    for months, price in prices.items():
        buttons.append([InlineKeyboardButton(
            text=f"📦 {plan_names[months]} — {price}₽",
            callback_data=f"price:edit:{months}"
        )])
    
    buttons.append([InlineKeyboardButton(
        text=f"📱 Доп. устройство — {extra_device_price}₽",
        callback_data="price:edit:device"
    )])
    
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adm:back")])
    
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("price:edit:"))
async def edit_price_start(callback: CallbackQuery, state: FSMContext):
    """Начать редактирование цены"""
    if not is_admin(callback.from_user.id):
        return
    
    price_type = callback.data.split(":")[2]
    
    # Цена дополнительного устройства
    if price_type == "device":
        current_price = await get_extra_device_price()
        await state.update_data(edit_type="device")
        
        text = f"""
💰 <b>Изменение цены устройства</b>

📱 Дополнительное устройство
💵 Текущая цена: <b>{current_price}₽/месяц</b>

Введите новую цену (только число):
"""
    else:
        # Цена подписки
        months = int(price_type)
        plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
        
        prices = await get_prices_from_db()
        current_price = prices.get(months, 199)
        
        await state.update_data(edit_type="subscription", edit_months=months)
        
        text = f"""
💰 <b>Изменение цены</b>

📦 Тариф: <b>{plan_names[months]}</b>
💵 Текущая цена: <b>{current_price}₽</b>

Введите новую цену (только число):
"""
    
    await callback.message.edit_text(text, reply_markup=admin_back_keyboard())
    await state.set_state(PriceEditStates.waiting_price)
    await callback.answer()


@router.message(PriceEditStates.waiting_price)
async def save_new_price(message: Message, state: FSMContext):
    """Сохранить новую цену"""
    try:
        new_price = int(message.text.strip())
        if new_price < 1:
            raise ValueError()
    except ValueError:
        await message.answer("❌ Введите корректную цену (число больше 0):")
        return
    
    data = await state.get_data()
    edit_type = data.get('edit_type', 'subscription')
    
    if edit_type == "device":
        # Сохраняем цену устройства
        old_price = await get_extra_device_price()
        
        async with async_session() as session:
            result = await session.execute(
                select(Settings).where(Settings.key == "extra_device_price")
            )
            setting = result.scalar_one_or_none()
            if setting:
                setting.value = str(new_price)
            else:
                setting = Settings(key="extra_device_price", value=str(new_price))
                session.add(setting)
            await session.commit()
        
        await message.answer(
            f"✅ Цена изменена!\n\n"
            f"📱 Доп. устройство: {old_price}₽ → <b>{new_price}₽</b>/месяц",
            reply_markup=admin_main_keyboard()
        )
    else:
        # Сохраняем цену подписки
        months = data.get('edit_months')
        plan_names = {1: "1 месяц", 3: "3 месяца", 6: "6 месяцев", 12: "12 месяцев"}
        
        old_prices = await get_prices_from_db()
        old_price = old_prices.get(months, 199)
        
        await set_price_in_db(months, new_price)
        
        await message.answer(
            f"✅ Цена изменена!\n\n"
            f"📦 {plan_names[months]}: {old_price}₽ → <b>{new_price}₽</b>",
            reply_markup=admin_main_keyboard()
        )
    
    await state.clear()


# ==================== MAIN ====================

dp.include_router(router)


async def main():
    await init_db()
    
    # Сбрасываем старые команды
    await bot.delete_my_commands()
    
    # Установка команд в меню (только /menu)
    commands = [
        BotCommand(command="menu", description="Главное меню")
    ]
    await bot.set_my_commands(commands)
    
    print(f"🚀 Bot started! Admin command: /{ADMIN_COMMAND}")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

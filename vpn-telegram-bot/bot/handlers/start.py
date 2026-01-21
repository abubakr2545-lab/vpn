from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import CommandStart, Command
from sqlalchemy import select

from database import async_session, User
from bot.keyboards import main_menu_keyboard, admin_keyboard
from config import config

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message):
    """Handle /start command"""
    async with async_session() as session:
        # Check if user exists
        result = await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            # Create new user
            user = User(
                telegram_id=message.from_user.id,
                username=message.from_user.username,
                full_name=message.from_user.full_name
            )
            session.add(user)
            await session.commit()
    
    welcome_text = f"""
🚀 <b>Добро пожаловать в VPN Bot!</b>

Привет, {message.from_user.first_name}! 👋

Я помогу тебе получить быстрый и безопасный доступ к интернету.

<b>🔐 Наши преимущества:</b>
• Высокая скорость соединения
• Шифрование трафика
• Работа на всех устройствах
• Поддержка V2Ray, Happ и др.

<b>📱 Выбери действие в меню:</b>
"""
    
    await message.answer(
        welcome_text,
        reply_markup=main_menu_keyboard(),
        parse_mode="HTML"
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    """Handle /admin command"""
    if message.from_user.id not in config.ADMIN_IDS:
        await message.answer("⛔ Доступ запрещён")
        return
    
    await message.answer(
        "🔧 <b>Панель администратора</b>",
        reply_markup=admin_keyboard(),
        parse_mode="HTML"
    )


@router.message(F.text == "👤 Профиль")
async def show_profile(message: Message):
    """Show user profile"""
    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )
        user = result.scalar_one_or_none()
    
    if not user:
        await message.answer("❌ Профиль не найден. Нажмите /start")
        return
    
    profile_text = f"""
👤 <b>Ваш профиль</b>

🆔 ID: <code>{user.telegram_id}</code>
👤 Имя: {user.full_name or 'Не указано'}
📝 Username: @{user.username or 'Не указан'}
📅 Дата регистрации: {user.created_at.strftime('%d.%m.%Y')}
"""
    
    await message.answer(profile_text, parse_mode="HTML")


@router.message(F.text == "💬 Поддержка")
async def show_support(message: Message):
    """Show support info"""
    support_text = """
💬 <b>Поддержка</b>

Если у вас возникли вопросы или проблемы:

📩 Напишите нам: @your_support_username
📧 Email: support@yourvpn.com

⏰ Время ответа: до 24 часов

<b>Частые вопросы:</b>
• Как подключить VPN? — Нажмите «📖 Инструкция»
• Не работает подписка? — Проверьте срок действия в «📊 Мои подписки»
"""
    
    await message.answer(support_text, parse_mode="HTML")


@router.callback_query(F.data == "menu")
async def back_to_menu(callback: CallbackQuery):
    """Return to main menu"""
    await callback.message.delete()
    await callback.message.answer(
        "🏠 Главное меню",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer()


@router.callback_query(F.data == "cancel")
async def cancel_action(callback: CallbackQuery):
    """Cancel current action"""
    await callback.message.delete()
    await callback.message.answer(
        "❌ Действие отменено",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer()

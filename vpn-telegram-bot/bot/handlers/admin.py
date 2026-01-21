from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func
from datetime import datetime, timedelta

from database import async_session, User, Subscription, Payment
from config import config
from bot.keyboards import admin_keyboard, back_to_menu_keyboard

router = Router()


class BroadcastStates(StatesGroup):
    waiting_for_message = State()


def is_admin(user_id: int) -> bool:
    """Check if user is admin"""
    return user_id in config.ADMIN_IDS


@router.callback_query(F.data == "admin:stats")
async def admin_stats(callback: CallbackQuery):
    """Show admin statistics"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    
    async with async_session() as session:
        # Total users
        total_users = await session.scalar(select(func.count(User.id)))
        
        # New users today
        today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        new_today = await session.scalar(
            select(func.count(User.id)).where(User.created_at >= today)
        )
        
        # Active subscriptions
        active_subs = await session.scalar(
            select(func.count(Subscription.id))
            .where(Subscription.is_active == True)
            .where(Subscription.expires_at > datetime.utcnow())
        )
        
        # Total revenue
        total_revenue = await session.scalar(
            select(func.sum(Subscription.price_paid))
        ) or 0
        
        # Revenue this month
        month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_revenue = await session.scalar(
            select(func.sum(Subscription.price_paid))
            .where(Subscription.created_at >= month_start)
        ) or 0
    
    text = f"""
📊 <b>Статистика</b>

<b>👥 Пользователи:</b>
• Всего: {total_users}
• Новых сегодня: {new_today}

<b>📦 Подписки:</b>
• Активных: {active_subs}

<b>💰 Доход:</b>
• Всего: {total_revenue:,.0f}₽
• За этот месяц: {month_revenue:,.0f}₽
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=admin_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "admin:users")
async def admin_users(callback: CallbackQuery):
    """Show recent users"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    
    async with async_session() as session:
        result = await session.execute(
            select(User).order_by(User.created_at.desc()).limit(10)
        )
        users = result.scalars().all()
    
    text = "👥 <b>Последние пользователи:</b>\n\n"
    
    for user in users:
        text += f"• {user.full_name or 'Без имени'} (@{user.username or 'N/A'})\n"
        text += f"  ID: <code>{user.telegram_id}</code>\n"
        text += f"  Дата: {user.created_at.strftime('%d.%m.%Y %H:%M')}\n\n"
    
    await callback.message.edit_text(
        text,
        reply_markup=admin_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "admin:payments")
async def admin_payments(callback: CallbackQuery):
    """Show recent payments"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).order_by(Subscription.created_at.desc()).limit(10)
        )
        subs = result.scalars().all()
    
    text = "💰 <b>Последние покупки:</b>\n\n"
    
    for sub in subs:
        status = "🟢" if sub.is_active else "🔴"
        text += f"{status} {sub.price_paid}₽ ({sub.months} мес.)\n"
        text += f"  User ID: <code>{sub.user_id}</code>\n"
        text += f"  Дата: {sub.created_at.strftime('%d.%m.%Y %H:%M')}\n\n"
    
    await callback.message.edit_text(
        text,
        reply_markup=admin_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "admin:broadcast")
async def admin_broadcast(callback: CallbackQuery, state: FSMContext):
    """Start broadcast message creation"""
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Доступ запрещён", show_alert=True)
        return
    
    await state.set_state(BroadcastStates.waiting_for_message)
    
    await callback.message.edit_text(
        "📢 <b>Рассылка</b>\n\nОтправьте сообщение для рассылки всем пользователям.\n\nДля отмены напишите /cancel",
        parse_mode="HTML"
    )
    await callback.answer()


@router.message(BroadcastStates.waiting_for_message)
async def process_broadcast(message: Message, state: FSMContext):
    """Process and send broadcast message"""
    if message.text == "/cancel":
        await state.clear()
        await message.answer(
            "❌ Рассылка отменена",
            reply_markup=admin_keyboard()
        )
        return
    
    await state.clear()
    
    async with async_session() as session:
        result = await session.execute(select(User.telegram_id))
        user_ids = [row[0] for row in result.fetchall()]
    
    sent = 0
    failed = 0
    
    status_msg = await message.answer(f"📤 Отправка... 0/{len(user_ids)}")
    
    for user_id in user_ids:
        try:
            await message.bot.send_message(
                user_id,
                message.text,
                parse_mode="HTML"
            )
            sent += 1
        except Exception:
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
        parse_mode="HTML"
    )

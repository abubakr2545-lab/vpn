from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select
from datetime import datetime

from database import async_session, Subscription, Payment
from services import marzban
from bot.keyboards import (
    subscription_plans_keyboard,
    my_subscriptions_keyboard,
    subscription_keyboard,
    main_menu_keyboard,
    back_to_menu_keyboard
)
from config import config

router = Router()


@router.message(F.text == "🛒 Купить подписку")
@router.callback_query(F.data == "buy_new")
async def buy_subscription(message: Message | CallbackQuery):
    """Show subscription plans"""
    text = """
🛒 <b>Выберите тариф</b>

Все тарифы включают:
✅ Безлимитная скорость
✅ {data_limit} ГБ трафика в месяц
✅ Поддержка всех устройств
✅ Протоколы VLESS, VMess, Trojan

<b>Выберите период подписки:</b>
""".format(data_limit=config.DEFAULT_DATA_LIMIT_GB)
    
    if isinstance(message, CallbackQuery):
        await message.message.edit_text(
            text,
            reply_markup=subscription_plans_keyboard(),
            parse_mode="HTML"
        )
        await message.answer()
    else:
        await message.answer(
            text,
            reply_markup=subscription_plans_keyboard(),
            parse_mode="HTML"
        )


@router.callback_query(F.data.startswith("buy:"))
async def process_buy(callback: CallbackQuery):
    """Process subscription purchase"""
    months = int(callback.data.split(":")[1])
    price = config.PRICES.get(months)
    
    if not price:
        await callback.answer("❌ Неверный тариф", show_alert=True)
        return
    
    # Create subscription directly (for demo - in production use payment system)
    try:
        user_id = callback.from_user.id
        
        # Create VPN user in Marzban
        vpn_user = await marzban.create_user(
            telegram_id=user_id,
            months=months,
            data_limit_gb=config.DEFAULT_DATA_LIMIT_GB
        )
        
        # Save subscription to database
        async with async_session() as session:
            subscription = Subscription(
                user_id=user_id,
                marzban_username=vpn_user["username"],
                subscription_url=vpn_user["subscription_url"],
                months=months,
                price_paid=price,
                data_limit_gb=vpn_user["data_limit_gb"],
                expires_at=vpn_user["expires_at"],
                is_active=True
            )
            session.add(subscription)
            await session.commit()
            sub_id = subscription.id
        
        # Send subscription info
        success_text = f"""
✅ <b>Подписка успешно создана!</b>

📦 Тариф: {months} мес.
💰 Цена: {price}₽
📅 Действует до: {vpn_user['expires_at'].strftime('%d.%m.%Y')}
📊 Трафик: {vpn_user['data_limit_gb']} ГБ

<b>🔗 Ваша ссылка для подключения:</b>
<code>{vpn_user['subscription_url']}</code>

👆 Нажмите на ссылку, чтобы скопировать

📖 Инструкция по подключению — нажмите «📖 Инструкция» в меню
"""
        
        await callback.message.edit_text(
            success_text,
            reply_markup=subscription_keyboard(sub_id),
            parse_mode="HTML"
        )
        
    except Exception as e:
        await callback.message.edit_text(
            f"❌ Ошибка создания подписки: {str(e)}\n\nПопробуйте позже или обратитесь в поддержку.",
            reply_markup=back_to_menu_keyboard(),
            parse_mode="HTML"
        )
    
    await callback.answer()


@router.message(F.text == "📊 Мои подписки")
async def my_subscriptions(message: Message):
    """Show user's subscriptions"""
    async with async_session() as session:
        result = await session.execute(
            select(Subscription)
            .where(Subscription.user_id == message.from_user.id)
            .order_by(Subscription.created_at.desc())
        )
        subscriptions = result.scalars().all()
    
    if not subscriptions:
        await message.answer(
            "📭 У вас пока нет подписок.\n\nНажмите «🛒 Купить подписку» чтобы получить доступ к VPN.",
            reply_markup=subscription_plans_keyboard(),
            parse_mode="HTML"
        )
        return
    
    text = "📊 <b>Ваши подписки:</b>\n\nВыберите подписку для просмотра деталей:"
    
    await message.answer(
        text,
        reply_markup=my_subscriptions_keyboard(subscriptions),
        parse_mode="HTML"
    )


@router.callback_query(F.data.startswith("view_sub:"))
async def view_subscription(callback: CallbackQuery):
    """View subscription details"""
    sub_id = int(callback.data.split(":")[1])
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == sub_id)
        )
        subscription = result.scalar_one_or_none()
    
    if not subscription:
        await callback.answer("❌ Подписка не найдена", show_alert=True)
        return
    
    # Get usage from Marzban
    try:
        usage = await marzban.get_user_usage(subscription.marzban_username)
        usage_text = f"""
📊 <b>Использование:</b>
• Использовано: {usage['used_traffic_gb']} ГБ из {usage['data_limit_gb']} ГБ
• Статус: {'🟢 Активна' if usage['status'] == 'active' else '🔴 Неактивна'}
"""
    except:
        usage_text = ""
    
    status = "🟢 Активна" if subscription.is_active else "🔴 Истекла"
    days_left = (subscription.expires_at - datetime.utcnow()).days
    
    text = f"""
📦 <b>Информация о подписке</b>

🆔 ID: {subscription.marzban_username}
📊 Статус: {status}
📅 Действует до: {subscription.expires_at.strftime('%d.%m.%Y')}
⏳ Осталось дней: {max(0, days_left)}
{usage_text}
<b>🔗 Ссылка для подключения:</b>
<code>{subscription.subscription_url}</code>

👆 Нажмите на ссылку, чтобы скопировать
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=subscription_keyboard(sub_id),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("copy_sub:"))
async def copy_subscription_link(callback: CallbackQuery):
    """Send subscription link for easy copying"""
    sub_id = int(callback.data.split(":")[1])
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == sub_id)
        )
        subscription = result.scalar_one_or_none()
    
    if subscription:
        await callback.message.answer(
            f"<code>{subscription.subscription_url}</code>\n\n👆 Нажмите чтобы скопировать",
            parse_mode="HTML"
        )
    
    await callback.answer("Ссылка отправлена ⬇️")


@router.callback_query(F.data.startswith("sub_stats:"))
async def subscription_stats(callback: CallbackQuery):
    """Show subscription statistics"""
    sub_id = int(callback.data.split(":")[1])
    
    async with async_session() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == sub_id)
        )
        subscription = result.scalar_one_or_none()
    
    if not subscription:
        await callback.answer("❌ Подписка не найдена", show_alert=True)
        return
    
    try:
        usage = await marzban.get_user_usage(subscription.marzban_username)
        
        # Calculate percentage
        percent = (usage['used_traffic_gb'] / usage['data_limit_gb']) * 100 if usage['data_limit_gb'] > 0 else 0
        progress_bar = "█" * int(percent / 10) + "░" * (10 - int(percent / 10))
        
        text = f"""
📊 <b>Статистика использования</b>

{progress_bar} {percent:.1f}%

📥 Использовано: {usage['used_traffic_gb']} ГБ
📦 Лимит: {usage['data_limit_gb']} ГБ
📤 Осталось: {max(0, usage['data_limit_gb'] - usage['used_traffic_gb']):.2f} ГБ

🔌 Статус: {'🟢 Подключён' if usage['status'] == 'active' else '🔴 Отключён'}
"""
        
        await callback.message.edit_text(
            text,
            reply_markup=subscription_keyboard(sub_id),
            parse_mode="HTML"
        )
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)
    
    await callback.answer()


@router.callback_query(F.data.startswith("extend_sub:"))
async def extend_subscription(callback: CallbackQuery):
    """Show extension options"""
    sub_id = int(callback.data.split(":")[1])
    
    # For simplicity, redirect to buy page
    # In production, implement proper extension with discounts
    await callback.message.edit_text(
        "🔄 <b>Продление подписки</b>\n\nВыберите период для продления:",
        reply_markup=subscription_plans_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

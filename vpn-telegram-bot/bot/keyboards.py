from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from config import config


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    """Main menu keyboard"""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🛒 Купить подписку")],
            [KeyboardButton(text="📊 Мои подписки"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="📖 Инструкция"), KeyboardButton(text="💬 Поддержка")],
        ],
        resize_keyboard=True
    )


def subscription_plans_keyboard() -> InlineKeyboardMarkup:
    """Keyboard with subscription plans"""
    buttons = []
    
    plan_names = {
        1: "1 месяц",
        3: "3 месяца",
        6: "6 месяцев",
        12: "12 месяцев"
    }
    
    discounts = {
        1: "",
        3: " (-17%)",
        6: " (-25%)",
        12: " (-37%)"
    }
    
    for months, price in config.PRICES.items():
        text = f"📦 {plan_names[months]} — {price}₽{discounts[months]}"
        buttons.append([InlineKeyboardButton(
            text=text,
            callback_data=f"buy:{months}"
        )])
    
    buttons.append([InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def payment_keyboard(payment_url: str, payment_id: str) -> InlineKeyboardMarkup:
    """Keyboard with payment link"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Оплатить", url=payment_url)],
        [InlineKeyboardButton(text="✅ Я оплатил", callback_data=f"check_payment:{payment_id}")],
        [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]
    ])


def subscription_keyboard(subscription_id: int) -> InlineKeyboardMarkup:
    """Keyboard for subscription management"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Скопировать ссылку", callback_data=f"copy_sub:{subscription_id}")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data=f"sub_stats:{subscription_id}")],
        [InlineKeyboardButton(text="🔄 Продлить", callback_data=f"extend_sub:{subscription_id}")],
    ])


def my_subscriptions_keyboard(subscriptions: list) -> InlineKeyboardMarkup:
    """Keyboard with user's subscriptions list"""
    buttons = []
    
    for sub in subscriptions:
        status = "🟢" if sub.is_active else "🔴"
        text = f"{status} {sub.marzban_username[:15]}..."
        buttons.append([InlineKeyboardButton(
            text=text,
            callback_data=f"view_sub:{sub.id}"
        )])
    
    if not buttons:
        buttons.append([InlineKeyboardButton(
            text="🛒 Купить первую подписку",
            callback_data="buy_new"
        )])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    """Back to menu button"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔙 В меню", callback_data="menu")]
    ])


def confirm_keyboard(action: str, item_id: str) -> InlineKeyboardMarkup:
    """Confirmation keyboard"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да", callback_data=f"confirm:{action}:{item_id}"),
            InlineKeyboardButton(text="❌ Нет", callback_data="cancel")
        ]
    ])


def admin_keyboard() -> InlineKeyboardMarkup:
    """Admin panel keyboard"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin:stats")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="admin:users")],
        [InlineKeyboardButton(text="💰 Платежи", callback_data="admin:payments")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin:broadcast")],
    ])

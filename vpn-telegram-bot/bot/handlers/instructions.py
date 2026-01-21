from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

router = Router()


def instructions_keyboard() -> InlineKeyboardMarkup:
    """Keyboard with instruction options"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📱 Android (V2rayNG)", callback_data="guide:android")],
        [InlineKeyboardButton(text="🍎 iOS (Streisand/V2Box)", callback_data="guide:ios")],
        [InlineKeyboardButton(text="💻 Windows (Hiddify/V2rayN)", callback_data="guide:windows")],
        [InlineKeyboardButton(text="🍏 macOS (V2rayU/Hiddify)", callback_data="guide:macos")],
        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu")]
    ])


@router.message(F.text == "📖 Инструкция")
async def show_instructions(message: Message):
    """Show instruction selection menu"""
    text = """
📖 <b>Инструкция по подключению</b>

Выберите вашу операционную систему:

После выбора вы получите пошаговую инструкцию по настройке VPN на вашем устройстве.
"""
    
    await message.answer(
        text,
        reply_markup=instructions_keyboard(),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "guide:android")
async def guide_android(callback: CallbackQuery):
    """Android setup guide"""
    text = """
📱 <b>Настройка на Android (V2rayNG)</b>

<b>Шаг 1:</b> Установите приложение
• Скачайте <b>V2rayNG</b> из Google Play
• Или: <b>Hiddify Next</b> (рекомендуем)
• Ссылка: https://play.google.com/store/apps/details?id=com.v2ray.ang

<b>Шаг 2:</b> Скопируйте вашу ссылку
• Перейдите в «📊 Мои подписки»
• Нажмите на вашу подписку
• Скопируйте ссылку подписки

<b>Шаг 3:</b> Добавьте подписку
• Откройте V2rayNG
• Нажмите «+» → «Импорт из буфера обмена»
• Или: «+» → «Подписка» → вставьте ссылку

<b>Шаг 4:</b> Подключитесь
• Выберите сервер из списка
• Нажмите кнопку ▶️ для подключения
• Разрешите VPN-подключение

✅ Готово! VPN подключён.
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 К выбору ОС", callback_data="guide:back")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "guide:ios")
async def guide_ios(callback: CallbackQuery):
    """iOS setup guide"""
    text = """
🍎 <b>Настройка на iOS (Streisand / V2Box)</b>

<b>Шаг 1:</b> Установите приложение
• Скачайте <b>Streisand</b> из App Store (бесплатно)
• Или: <b>V2Box</b> / <b>Shadowrocket</b> (платные)
• Ссылка: https://apps.apple.com/app/streisand/id6450534064

<b>Шаг 2:</b> Скопируйте вашу ссылку
• Перейдите в «📊 Мои подписки»
• Нажмите на вашу подписку
• Скопируйте ссылку подписки

<b>Шаг 3:</b> Добавьте подписку
• Откройте Streisand
• Нажмите «+» → «Добавить из буфера»
• Или перейдите в Подписки → вставьте ссылку

<b>Шаг 4:</b> Подключитесь
• Выберите сервер
• Нажмите «Подключить»
• Разрешите добавление VPN-конфигурации

✅ Готово! VPN подключён.
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 К выбору ОС", callback_data="guide:back")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "guide:windows")
async def guide_windows(callback: CallbackQuery):
    """Windows setup guide"""
    text = """
💻 <b>Настройка на Windows</b>

<b>Рекомендуемые приложения:</b>
• <b>Hiddify Next</b> (рекомендуем) - https://github.com/hiddify/hiddify-next
• <b>V2rayN</b> - https://github.com/2dust/v2rayN

<b>Шаг 1:</b> Установите Hiddify Next
• Скачайте с GitHub (Releases)
• Установите как обычную программу

<b>Шаг 2:</b> Скопируйте вашу ссылку
• Перейдите в «📊 Мои подписки» в боте
• Скопируйте ссылку подписки

<b>Шаг 3:</b> Добавьте подписку
• Откройте Hiddify
• Нажмите «+» → «Добавить из буфера»
• Подождите загрузку серверов

<b>Шаг 4:</b> Подключитесь
• Выберите сервер с лучшим пингом
• Нажмите кнопку подключения

✅ Готово! VPN подключён.
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 К выбору ОС", callback_data="guide:back")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "guide:macos")
async def guide_macos(callback: CallbackQuery):
    """macOS setup guide"""
    text = """
🍏 <b>Настройка на macOS</b>

<b>Рекомендуемые приложения:</b>
• <b>Hiddify Next</b> (рекомендуем) - https://github.com/hiddify/hiddify-next
• <b>V2rayU</b> - https://github.com/yanue/V2rayU

<b>Шаг 1:</b> Установите Hiddify Next
• Скачайте .dmg с GitHub
• Перетащите в папку Applications

<b>Шаг 2:</b> Скопируйте вашу ссылку
• Перейдите в «📊 Мои подписки» в боте
• Скопируйте ссылку подписки

<b>Шаг 3:</b> Добавьте подписку
• Откройте Hiddify
• Нажмите «Импорт» → вставьте ссылку
• Или: Cmd+V после копирования

<b>Шаг 4:</b> Подключитесь
• Выберите сервер
• Включите VPN-переключатель

✅ Готово! VPN подключён.
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 К выбору ОС", callback_data="guide:back")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data == "guide:back")
async def guide_back(callback: CallbackQuery):
    """Back to instructions menu"""
    text = """
📖 <b>Инструкция по подключению</b>

Выберите вашу операционную систему:
"""
    
    await callback.message.edit_text(
        text,
        reply_markup=instructions_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()

# VPN Telegram Bot 🚀

Телеграм-бот для продажи VPN-подписок с интеграцией Marzban.

## 📋 Функционал

- 🛒 Покупка VPN-подписок через Telegram
- 🔗 Автоматическая генерация уникальных ссылок подписки
- 📊 Управление подписками (просмотр, продление)
- 📱 Инструкции для разных платформ (Android, iOS, Windows, macOS)
- 👨‍💼 Админ-панель со статистикой
- 📢 Рассылка сообщений пользователям
- ⏰ Автоматические уведомления об истечении подписки

## 🏗️ Архитектура

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Telegram Bot   │────▶│   Marzban Panel  │────▶│   Xray Server   │
│   (Python)      │     │      (API)       │     │    (VPN)        │
└─────────────────┘     └──────────────────┘     └─────────────────┘
        │
        ▼
┌─────────────────┐
│    SQLite DB    │
└─────────────────┘
```

## 🛠️ Установка

### 1. Установите Marzban на сервере

```bash
# На вашем VPS (Ubuntu/Debian)
sudo bash -c "$(curl -sL https://github.com/Gozargah/Marzban-scripts/raw/master/marzban.sh)" @ install
```

Следуйте инструкциям установщика. После установки:
- Панель будет доступна по адресу: `https://your-server-ip:8443`
- Создайте admin пользователя
- Настройте inbounds (VLESS, VMess, Trojan)

### 2. Создайте Telegram бота

1. Откройте [@BotFather](https://t.me/BotFather)
2. Отправьте `/newbot`
3. Следуйте инструкциям и получите `BOT_TOKEN`

### 3. Настройте проект

```bash
# Клонируйте или скопируйте проект
cd vpn-telegram-bot

# Создайте виртуальное окружение
python -m venv venv

# Активируйте (Linux/Mac)
source venv/bin/activate

# Активируйте (Windows)
venv\Scripts\activate

# Установите зависимости
pip install -r requirements.txt
```

### 4. Настройте переменные окружения

Создайте файл `.env`:

```env
# Telegram Bot
BOT_TOKEN=your_telegram_bot_token_here
ADMIN_IDS=123456789,987654321

# Marzban Panel API
MARZBAN_URL=https://your-marzban-panel.com:8443
MARZBAN_USERNAME=admin
MARZBAN_PASSWORD=your_marzban_password

# Subscription Settings
DEFAULT_DATA_LIMIT_GB=50

# Prices in RUB
PRICE_1_MONTH=199
PRICE_3_MONTHS=499
PRICE_6_MONTHS=899
PRICE_12_MONTHS=1499
```

### 5. Запустите бота

```bash
python main.py
```

## 📱 Как это работает для клиента

1. Клиент запускает бота в Telegram (`/start`)
2. Нажимает «🛒 Купить подписку»
3. Выбирает тариф (1/3/6/12 месяцев)
4. Получает уникальную ссылку подписки
5. Копирует ссылку и вставляет в VPN-приложение:
   - **Android**: V2rayNG, Hiddify
   - **iOS**: Streisand, V2Box
   - **Windows**: Hiddify Next, V2rayN
   - **macOS**: Hiddify Next, V2rayU

## 🔧 Настройка Marzban

### Рекомендуемые Inbounds

В панели Marzban настройте следующие протоколы:

1. **VLESS + Reality** (рекомендуется)
   - Port: 443
   - Network: TCP
   - Security: Reality

2. **VMess + WebSocket**
   - Port: 80/443
   - Network: WebSocket
   - TLS: enabled

3. **Trojan + TLS**
   - Port: 443
   - TLS: enabled

### Настройка DNS и домена

1. Приобретите домен
2. Настройте A-запись на IP вашего сервера
3. Укажите домен в настройках Marzban

## 💳 Интеграция с оплатой

Для production-версии рекомендуется интегрировать платежную систему:

- **ЮKassa** - для России
- **Cryptomus** - криптовалюта
- **Stripe** - международные карты

Пример интеграции находится в `services/payment.py` (добавьте по необходимости).

## 📁 Структура проекта

```
vpn-telegram-bot/
├── bot/
│   ├── __init__.py
│   ├── keyboards.py
│   └── handlers/
│       ├── __init__.py
│       ├── start.py
│       ├── subscription.py
│       ├── instructions.py
│       └── admin.py
├── database/
│   ├── __init__.py
│   ├── database.py
│   └── models.py
├── services/
│   ├── __init__.py
│   └── marzban.py
├── config.py
├── main.py
├── requirements.txt
└── README.md
```

## 🚀 Запуск в production

### Используйте systemd

Создайте файл `/etc/systemd/system/vpn-bot.service`:

```ini
[Unit]
Description=VPN Telegram Bot
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/vpn-telegram-bot
Environment=PATH=/home/ubuntu/vpn-telegram-bot/venv/bin
ExecStart=/home/ubuntu/vpn-telegram-bot/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Запуск:
```bash
sudo systemctl daemon-reload
sudo systemctl enable vpn-bot
sudo systemctl start vpn-bot
```

### Или используйте Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "main.py"]
```

## ⚠️ Важно

- Храните `.env` файл в безопасности
- Регулярно делайте бэкап базы данных
- Используйте HTTPS для Marzban панели
- Настройте firewall на сервере

## 📞 Поддержка

При возникновении вопросов:
1. Проверьте логи: `journalctl -u vpn-bot -f`
2. Убедитесь, что Marzban API доступен
3. Проверьте правильность токена бота

---

Made with ❤️ for VPN sellers

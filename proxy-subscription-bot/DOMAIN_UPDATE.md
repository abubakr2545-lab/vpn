# Обновление DOMAIN в конфигурации

## После получения SSL сертификата

### 1. Обновите .env файл на сервере

Откройте файл `.env` в директории `proxy-subscription-bot`:

```bash
cd ~/proxy-subscription-bot
nano .env
```

Измените строку:
```env
DOMAIN=http://localhost:8000
```

На:
```env
DOMAIN=https://lynxvpn.ru
```

**ВАЖНО:** Используйте `https://` (не `http://`)!

### 2. Перезапустите бота

```bash
# Остановите текущий процесс
pkill -f "python.*bot.py"
pkill -f "python.*subscription_server.py"

# Запустите заново
cd ~/proxy-subscription-bot
python main.py
```

Или если используете systemd:
```bash
sudo systemctl restart vpn-bot
```

### 3. Настройте URL в BotFather

1. Откройте [@BotFather](https://t.me/BotFather) в Telegram
2. Отправьте команду `/mybots`
3. Выберите вашего бота
4. Выберите "Bot Settings" → "Domain"
5. Введите: `lynxvpn.ru`
6. Подтвердите

**Или через команду:**
```
/setdomain
@your_bot_username
lynxvpn.ru
```

### 4. Проверка

После обновления:
- Откройте бота в Telegram
- Купите тестовую подписку
- Проверьте, что ссылка подписки начинается с `https://lynxvpn.ru/sub/...`
- Откройте ссылку в браузере - должна открыться страница с конфигурацией

### 5. Проверка webhook

Webhook для CodeePay должен работать автоматически:
- URL: `https://lynxvpn.ru/webhook/codeepay`
- Проверьте логи бота при оплате

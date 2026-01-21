# 🌍 Proxy Subscription Bot

Telegram бот для продажи подписок на прокси/VPN с поддержкой нескольких стран в одной ссылке.

## ✨ Как это работает

```
Админ добавляет прокси разных стран
              │
              ▼
┌─────────────────────────────────────────┐
│  База данных с прокси:                  │
│  🇺🇸 USA Server 1 (vless://...)        │
│  🇬🇧 UK Server (vmess://...)           │
│  🇩🇪 Germany (trojan://...)            │
│  🇳🇱 Netherlands (socks5://...)        │
└─────────────────────────────────────────┘
              │
              ▼
Клиент покупает подписку через бота
              │
              ▼
Получает одну ссылку: https://domain.com/sub/abc123
              │
              ▼
Вводит в приложение (V2rayNG, Happ)
              │
              ▼
┌─────────────────────────────────────────┐
│  В приложении появляется:               │
│  🇺🇸 USA Server 1                       │
│  🇬🇧 UK Server                          │
│  🇩🇪 Germany                            │
│  🇳🇱 Netherlands                        │
└─────────────────────────────────────────┘
```

## 🚀 Быстрый старт

### 1. Установка

```bash
cd proxy-subscription-bot
pip install -r requirements.txt
```

### 2. Настройка

Создайте файл `.env`:

```env
BOT_TOKEN=123456:ABC-YourBotToken
ADMIN_IDS=123456789
DOMAIN=https://your-domain.com
SECRET_KEY=random-secret-key
```

### 3. Запуск

```bash
python main.py
```

## 📝 Добавление прокси (для админа)

### Способ 1: Команда в боте

```
/addproxy US|USA Server|vless|vless://uuid@server:443?type=tcp&security=reality&...
```

### Способ 2: Разные протоколы

**VLESS (рекомендуется):**
```
/addproxy US|USA VPS|vless|vless://uuid@1.2.3.4:443?type=tcp&security=reality&pbk=xxx&fp=chrome&sni=google.com&sid=xx&flow=xtls-rprx-vision#USA
```

**VMess:**
```
/addproxy GB|UK Server|vmess|vmess://eyJhZGQiOiIxLjIuMy40IiwicG9ydCI6IjQ0MyIsLi4ufQ==
```

**Trojan:**
```
/addproxy DE|Germany|trojan|trojan://password@server:443?security=tls&sni=example.com#Germany
```

**SOCKS5 (купленный прокси):**
```
/addproxy NL|Netherlands|socks5|socks5://username:password@proxy-ip:1080
```

**Shadowsocks:**
```
/addproxy JP|Japan|ss|ss://base64config@server:port#Japan
```

## 🛒 Где купить прокси

| Провайдер | Тип | Цена | Ссылка |
|-----------|-----|------|--------|
| **Webshare** | Datacenter | от $0.05/шт | webshare.io |
| **Proxy-Seller** | Dedicated | от $1.5/мес | proxy-seller.com |
| **922proxy** | Residential | от $0.04/GB | 922proxy.com |
| **IPRoyal** | Mixed | от $1.39/шт | iproyal.com |
| **Bright Data** | Premium | от $0.6/GB | brightdata.com |

## 🔧 Свои VPS как прокси

Можно купить дешёвые VPS и настроить на них Xray:

### Быстрая установка Xray на VPS:

```bash
# Установить Xray
bash -c "$(curl -L https://github.com/XTLS/Xray-install/raw/main/install-release.sh)" @ install

# Сгенерировать конфиг
xray uuid  # Получить UUID
```

### Пример конфига Xray (`/usr/local/etc/xray/config.json`):

```json
{
  "inbounds": [{
    "port": 443,
    "protocol": "vless",
    "settings": {
      "clients": [{"id": "YOUR-UUID", "flow": "xtls-rprx-vision"}],
      "decryption": "none"
    },
    "streamSettings": {
      "network": "tcp",
      "security": "reality",
      "realitySettings": {
        "dest": "google.com:443",
        "serverNames": ["google.com"],
        "privateKey": "GENERATED_KEY",
        "shortIds": [""]
      }
    }
  }],
  "outbounds": [{"protocol": "freedom"}]
}
```

Затем добавьте в бота:
```
/addproxy US|USA VPS|vless|vless://UUID@SERVER_IP:443?type=tcp&security=reality&pbk=PUBLIC_KEY&fp=chrome&sni=google.com&flow=xtls-rprx-vision#USA
```

## 📁 Структура проекта

```
proxy-subscription-bot/
├── bot.py                  # Telegram бот
├── subscription_server.py  # Сервер подписок (FastAPI)
├── database.py             # Модели БД
├── config.py               # Конфигурация
├── main.py                 # Точка входа
└── requirements.txt
```

## 🌐 Деплой на сервер

### С использованием systemd:

```bash
# /etc/systemd/system/proxy-bot.service
[Unit]
Description=Proxy Subscription Bot
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/proxy-subscription-bot
ExecStart=/home/ubuntu/proxy-subscription-bot/venv/bin/python main.py
Restart=always

[Install]
WantedBy=multi-user.target
```

### Настройка Nginx (reverse proxy):

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;
    
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    
    location /sub/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
}
```

## 📱 Поддерживаемые приложения

| Платформа | Приложение | Поддержка |
|-----------|------------|-----------|
| Android | V2rayNG | ✅ |
| Android | Hiddify | ✅ |
| iOS | Streisand | ✅ |
| iOS | V2Box | ✅ |
| iOS | Happ | ✅ |
| Windows | Hiddify Next | ✅ |
| Windows | V2rayN | ✅ |
| macOS | Hiddify Next | ✅ |

---

💡 **Совет:** Добавляйте прокси разных типов — некоторые протоколы лучше работают в определённых регионах!

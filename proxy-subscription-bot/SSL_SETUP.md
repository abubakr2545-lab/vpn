# Настройка SSL для lynxvpn.ru

## Шаг 1: Установка Certbot

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install certbot python3-certbot-nginx -y

# CentOS/RHEL
sudo yum install certbot python3-certbot-nginx -y
```

## Шаг 2: Получение SSL сертификата

```bash
sudo certbot --nginx -d lynxvpn.ru
```

Certbot автоматически:
- Получит SSL сертификат от Let's Encrypt
- Настроит nginx для использования HTTPS
- Настроит автоматическое обновление сертификата

## Шаг 3: Проверка конфигурации nginx

После установки SSL, certbot автоматически обновит конфигурацию nginx.
Проверьте файл `/etc/nginx/sites-available/lynxvpn.ru`:

```nginx
server {
    listen 80;
    server_name lynxvpn.ru;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name lynxvpn.ru;

    ssl_certificate /etc/letsencrypt/live/lynxvpn.ru/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/lynxvpn.ru/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Шаг 4: Перезагрузка nginx

```bash
sudo nginx -t  # Проверка конфигурации
sudo systemctl reload nginx
```

## Шаг 5: Проверка SSL

Откройте в браузере: https://lynxvpn.ru

## Автоматическое обновление

Certbot автоматически настроит cron для обновления сертификата.
Проверить можно командой:
```bash
sudo certbot renew --dry-run
```

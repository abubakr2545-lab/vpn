# Поиск директории бота на сервере

## Команды для поиска:

```bash
# Поиск по имени файла
find ~ -name "bot.py" 2>/dev/null
find ~ -name "main.py" 2>/dev/null
find ~ -name ".env" 2>/dev/null

# Поиск по имени директории
find ~ -type d -name "*bot*" 2>/dev/null
find ~ -type d -name "*proxy*" 2>/dev/null
find ~ -type d -name "*subscription*" 2>/dev/null

# Поиск запущенных процессов Python
ps aux | grep python
ps aux | grep bot

# Поиск по рабочей директории процесса
pwdx $(pgrep -f "python.*bot")
```

## Альтернативные варианты расположения:

```bash
# Проверьте эти директории:
ls -la ~/
ls -la /opt/
ls -la /home/
ls -la /root/
```

## После нахождения директории:

```bash
# Перейдите в найденную директорию
cd /путь/к/директории

# Откройте .env
nano .env

# Найдите DOMAIN и измените на:
DOMAIN=https://lynxvpn.ru
```

import sqlite3
import secrets
from datetime import datetime, timedelta
import os

# Конфигурация
DB_PATH = 'subscriptions.db'
DOMAIN = 'https://pseudoambidextrously-unrepellable-jaida.ngrok-free.dev' # Обновите на актуальный ngrok URL если он менялся
USER_ID = 1276363101
MINUTES = 1

def create_sub():
    print(f"Connecting to database: {DB_PATH}")
    
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # 1. Очистка старых подписок
        print("Cleaning old data...")
        cursor.execute("SELECT id FROM subscriptions WHERE user_id = ? AND is_active = 1", (USER_ID,))
        old_subs = cursor.fetchall()
        
        for sub in old_subs:
            sub_id = sub[0]
            cursor.execute("DELETE FROM device_sessions WHERE subscription_id = ?", (sub_id,))
            cursor.execute("DELETE FROM user_devices WHERE subscription_id = ?", (sub_id,))
            cursor.execute("UPDATE subscriptions SET is_active = 0 WHERE id = ?", (sub_id,))
        
        conn.commit()
        
        # 2. Создание новой подписки
        print(f"Creating new sub for {MINUTES} min...")
        token = secrets.token_urlsafe(16)
        created_at = datetime.utcnow()
        expires_at = created_at + timedelta(minutes=MINUTES)
        
        cursor.execute("""
            INSERT INTO subscriptions (user_id, token, months, price_paid, created_at, expires_at, is_active, max_devices)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (USER_ID, token, 0, 0, created_at, expires_at, 1, 1))
        
        sub_id = cursor.lastrowid
        
        # 3. Создание устройства
        print("Creating device...")
        device_link = secrets.token_urlsafe(12)
        cursor.execute("""
            INSERT INTO user_devices (subscription_id, device_type, device_name, config_link, is_free, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (sub_id, "ios", "Test Device", device_link, 1, 1, created_at))
        
        conn.commit()
        conn.close()
        
        sub_url = f"{DOMAIN}/sub/{token}"
        
        print("\n" + "="*40)
        print("SUCCESS! DIRECT SQL WRITE")
        print("="*40)
        print(f"User: {USER_ID}")
        print(f"Expires: {expires_at} UTC")
        print(f"LINK: {sub_url}")
        print("="*40 + "\n")
        
    except Exception as e:
        print(f"ERROR: {e}")

if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print(f"Error: Database not found at {DB_PATH}")
    else:
        create_sub()

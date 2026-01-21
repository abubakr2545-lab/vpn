import sqlite3
import secrets
from datetime import datetime, timedelta
import os

# --- CONFIG ---
USER_ID = 1276363101
DB_PATH = "subscriptions.db"
# Получаем DOMAIN из .env или хардкодим для теста
DOMAIN = "https://your-domain.com" # Скрипт попробует прочитать .env
# --- END CONFIG ---

def get_domain():
    try:
        with open(".env", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("DOMAIN="):
                    return line.split("=", 1)[1].strip()
    except:
        pass
    return "http://localhost:8000"

def create_expired_sub():
    domain = get_domain()
    print(f"Connecting to database: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Clean up old active subscriptions for this user
        print("Cleaning old data...")
        cursor.execute("UPDATE subscriptions SET is_active = 0 WHERE user_id = ?", (USER_ID,))
        conn.commit()

        # Create new subscription (EXPIRED YESTERDAY)
        token = secrets.token_urlsafe(16)
        # Expires yesterday
        expires_at = datetime.utcnow() - timedelta(days=1)
        created_at = datetime.utcnow() - timedelta(days=31)

        print(f"Creating EXPIRED sub...")
        cursor.execute(
            """
            INSERT INTO subscriptions (user_id, token, months, price_paid, created_at, expires_at, is_active, max_devices)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (USER_ID, token, 1, 0.0, created_at, expires_at, 0, 1) # is_active=0, но мы поправили сервер искать и такие
        )
        sub_id = cursor.lastrowid
        conn.commit()

        # Create device
        device_link = secrets.token_urlsafe(12)
        print("Creating device...")
        cursor.execute(
            """
            INSERT INTO user_devices (subscription_id, device_type, device_name, config_link, is_free, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (sub_id, "ios", "Expired Test", device_link, 1, 1, created_at)
        )
        conn.commit()

        link = f"{domain}/sub/{token}"
        
        print("\n========================================")
        print("SUCCESS! EXPIRED SUBSCRIPTION CREATED")
        print("========================================")
        print(f"User: {USER_ID}")
        print(f"Expires: {expires_at} UTC (ALREADY EXPIRED)")
        print(f"LINK: {link}")
        print("========================================\n")

    except sqlite3.Error as e:
        print(f"Database error: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    script_dir = os.path.dirname(__file__)
    if script_dir:
        os.chdir(script_dir)
    create_expired_sub()

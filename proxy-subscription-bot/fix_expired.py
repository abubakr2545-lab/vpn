import sqlite3
from datetime import datetime

DB_PATH = 'subscriptions.db'
USER_ID = 1276363101

def fix_expired_sub():
    print(f"Connecting to {DB_PATH}...")
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Находим просроченные, но активные подписки
        now = datetime.utcnow()
        cursor.execute("""
            SELECT id, expires_at FROM subscriptions 
            WHERE user_id = ? AND is_active = 1
        """, (USER_ID,))
        
        subs = cursor.fetchall()
        
        for sub in subs:
            sub_id = sub[0]
            expires_at = datetime.strptime(sub[1], '%Y-%m-%d %H:%M:%S.%f')
            
            if expires_at < now:
                print(f"Found expired sub ID {sub_id} (Expires: {expires_at}). Deactivating...")
                cursor.execute("UPDATE subscriptions SET is_active = 0 WHERE id = ?", (sub_id,))
                
                # Также удаляем устройства, чтобы можно было создать новые
                cursor.execute("DELETE FROM user_devices WHERE subscription_id = ?", (sub_id,))
                cursor.execute("DELETE FROM device_sessions WHERE subscription_id = ?", (sub_id,))
        
        if not subs:
            print("No active expired subscriptions found.")
            
        conn.commit()
        conn.close()
        print("Done!")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    fix_expired_sub()

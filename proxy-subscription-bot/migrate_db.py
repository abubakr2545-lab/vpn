import sqlite3
import os

DB_PATH = "subscriptions.db"

def migrate():
    print(f"Checking database at {DB_PATH}...")
    if not os.path.exists(DB_PATH):
        print("Database not found. Nothing to migrate.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Проверяем, есть ли колонка marzban_username
        cursor.execute("PRAGMA table_info(subscriptions)")
        columns = [info[1] for info in cursor.fetchall()]
        
        if "marzban_username" not in columns:
            print("Adding 'marzban_username' column to 'subscriptions' table...")
            cursor.execute("ALTER TABLE subscriptions ADD COLUMN marzban_username TEXT")
            conn.commit()
            print("Done!")
        else:
            print("Column 'marzban_username' already exists.")
            
    except sqlite3.Error as e:
        print(f"Database error: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()

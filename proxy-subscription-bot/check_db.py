import sqlite3
import os

def check_db(username_or_id):
    db_path = 'proxy-subscription-bot/subscriptions.db'
    if not os.path.exists(db_path):
        db_path = 'subscriptions.db'
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print(f"Checking for user: {username_or_id}")
    
    user_id = None
    if str(username_or_id).isdigit():
        user_id = int(username_or_id)
    else:
        username = str(username_or_id).lstrip("@")
        cursor.execute("SELECT telegram_id FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        if row:
            user_id = row[0]
            print(f"Found ID: {user_id}")
        else:
            print("User not found in users table.")
            
    if user_id:
        cursor.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
        subs = cursor.fetchall()
        print(f"Active subscriptions count: {len(subs)}")
        for sub in subs:
            print(f"Sub ID: {sub[0]}, Expires: {sub[6]}, Active: {sub[7]}")
            
    conn.close()

if __name__ == "__main__":
    check_db("@AND_2545")

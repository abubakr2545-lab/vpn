import sqlite3
import sys
import os

def delete_sub(username_or_id):
    # Prioritize the one in the subdirectory if it exists, as that's likely the active one
    potential_paths = [
        'proxy-subscription-bot/subscriptions.db',
        'subscriptions.db'
    ]
    
    db_path = None
    for path in potential_paths:
        if os.path.exists(path):
            db_path = path
            break
            
    if not db_path:
        print(f"Database not found.")
        return

    print(f"Using database: {db_path}")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    user_id = None
    
    if str(username_or_id).isdigit():
        user_id = int(username_or_id)
        # Verify user exists
        cursor.execute("SELECT full_name, username FROM users WHERE telegram_id = ?", (user_id,))
        row = cursor.fetchone()
        if row:
            try:
                print(f"Found user: {row[0]} (@{row[1]})")
            except UnicodeEncodeError:
                print(f"Found user: (name with emoji) (@{row[1]})")
    else:
        username = str(username_or_id).lstrip("@")
        cursor.execute("SELECT telegram_id, full_name FROM users WHERE username = ?", (username,))
        row = cursor.fetchone()
        if row:
            user_id = row[0]
            try:
                print(f"Found user: {row[1]} (@{username}) -> ID: {user_id}")
            except UnicodeEncodeError:
                print(f"Found user: (name with emoji) (@{username}) -> ID: {user_id}")
    
    if not user_id:
        print(f"User {username_or_id} not found.")
        conn.close()
        return

    # Find subscriptions
    cursor.execute("SELECT id FROM subscriptions WHERE user_id = ?", (user_id,))
    subs = cursor.fetchall()
    
    if not subs:
        print("No subscriptions found for this user.")
        conn.close()
        return
        
    sub_ids = [s[0] for s in subs]
    print(f"Found {len(sub_ids)} subscriptions: {sub_ids}")
    
    # Delete related data
    placeholders = ','.join('?' for _ in sub_ids)
    
    # Delete UserDevices
    cursor.execute(f"DELETE FROM user_devices WHERE subscription_id IN ({placeholders})", sub_ids)
    print(f"Deleted {cursor.rowcount} devices.")
    
    # Delete DeviceSessions
    cursor.execute(f"DELETE FROM device_sessions WHERE subscription_id IN ({placeholders})", sub_ids)
    print(f"Deleted {cursor.rowcount} sessions.")
    
    # Delete Subscriptions
    cursor.execute(f"DELETE FROM subscriptions WHERE id IN ({placeholders})", sub_ids)
    print(f"Deleted {cursor.rowcount} subscriptions.")
    
    # Also reset user balance if needed? No, user didn't ask for that.
    
    conn.commit()
    conn.close()
    print("Done.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python delete_sub.py <username_or_id>")
    else:
        delete_sub(sys.argv[1])


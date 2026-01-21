import os
import sys
import time
import subprocess
import json
import urllib.request
import re

def get_ngrok_url():
    for i in range(10):
        try:
            with urllib.request.urlopen("http://127.0.0.1:4040/api/tunnels") as response:
                data = json.loads(response.read().decode())
                if data.get("tunnels"):
                    return data["tunnels"][0]["public_url"]
        except Exception:
            pass
        
        # Try alternate port
        try:
            with urllib.request.urlopen("http://127.0.0.1:4041/api/tunnels") as response:
                data = json.loads(response.read().decode())
                if data.get("tunnels"):
                    return data["tunnels"][0]["public_url"]
        except Exception:
            pass
            
        time.sleep(1)
        print(f"Waiting for ngrok... ({i+1}/10)")
    return None

def update_env(url):
    env_path = ".env"
    if not os.path.exists(env_path):
        print("Error: .env file not found!")
        return False
        
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        # Replace DOMAIN=...
        new_content = re.sub(r"DOMAIN=.*", f"DOMAIN={url}", content)
        
        with open(env_path, "w", encoding="utf-8") as f:
            f.write(new_content)
            
        print(f"Updated .env with: {url}")
        return True
    except Exception as e:
        print(f"Error updating .env: {e}")
        return False

def main():
    print("--- Starting Lynx VPN Bot with Ngrok ---")
    
    # 1. Start Ngrok
    print("[1/3] Launching ngrok...")
    ngrok_log = open("ngrok.log", "w")
    try:
        ngrok_process = subprocess.Popen(
            ["ngrok", "http", "8000"], 
            stdout=ngrok_log, 
            stderr=subprocess.STDOUT
        )
    except FileNotFoundError:
        print("Error: 'ngrok' command not found. Is it installed and in PATH?")
        return

    try:
        # 2. Get URL
        print("[2/3] Getting public URL...")
        url = get_ngrok_url()
        
        if not url:
            print("\nERROR: Could not get ngrok URL!")
            print("Check ngrok.log for details.")
            ngrok_process.terminate()
            return

        print(f"\nSUCCESS: {url}")
        print("IMPORTANT: Update this URL in BotFather if needed!\n")
        
        # 3. Update .env
        if not update_env(url):
            ngrok_process.terminate()
            return
            
        # 4. Start Bot
        print("[3/3] Starting bot...")
        # Use the same python interpreter
        subprocess.run([sys.executable, "main.py"])
        
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        print("Killing ngrok...")
        ngrok_process.terminate()
        ngrok_log.close()

if __name__ == "__main__":
    main()

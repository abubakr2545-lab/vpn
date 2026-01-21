import httpx
from datetime import datetime, timedelta, timezone
from typing import Optional
import secrets
import string
import logging
import socket

from config import config

logger = logging.getLogger(__name__)

class MarzbanAPI:
    """Client for Marzban VPN Panel API"""
    
    def __init__(self):
        # Если URL не задан, API неактивен
        self.enabled = bool(config.MARZBAN_URL and config.MARZBAN_USERNAME and config.MARZBAN_PASSWORD)
        print(f"[Marzban] Initializing: enabled={self.enabled}", flush=True)
        if self.enabled:
            base_url = config.MARZBAN_URL.rstrip("/")
            # Если используется localhost, заменяем на 127.0.0.1 для принудительного IPv4
            if "localhost" in base_url:
                base_url = base_url.replace("localhost", "127.0.0.1")
                print(f"[Marzban] Replaced localhost with 127.0.0.1: {base_url}", flush=True)
            # Если используется 127.0.0.1, но подключение не работает,
            # попробуйте использовать IP контейнера напрямую (например, http://172.19.0.2:62050)
            if "127.0.0.1" in base_url:
                print(f"[Marzban] Using {base_url} - if connection fails, try container IP instead", flush=True)
            self.base_url = base_url
            self.username = config.MARZBAN_USERNAME
            self.password = config.MARZBAN_PASSWORD
            self.token: Optional[str] = None
            self.token_expires: Optional[datetime] = None
            print(f"[Marzban] Base URL: {self.base_url}, Username: {self.username}", flush=True)
        else:
            print(f"[Marzban] Disabled - missing config: URL={bool(config.MARZBAN_URL)}, USERNAME={bool(config.MARZBAN_USERNAME)}, PASSWORD={bool(config.MARZBAN_PASSWORD)}", flush=True)
    
    def _get_local_address(self, host: str) -> Optional[tuple]:
        """Get local address for IPv4 connection"""
        if host in ("localhost", "127.0.0.1"):
            # Принудительно используем IPv4
            return ("127.0.0.1", 0)
        return None
    
    async def _get_token(self) -> str:
        """Get or refresh access token"""
        if not self.enabled:
            raise Exception("Marzban is not configured")

        if self.token and self.token_expires and datetime.now(timezone.utc) < self.token_expires:
            print(f"[Marzban] Using cached token", flush=True)
            return self.token
        
        print(f"[Marzban] Getting new token from {self.base_url}/api/admin/token", flush=True)
        print(f"[Marzban] Username: {self.username}", flush=True)
        
        try:
            # Используем более явные настройки для httpx
            limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
            timeout = httpx.Timeout(30.0, connect=10.0)
            async with httpx.AsyncClient(
                verify=False, 
                timeout=timeout,
                limits=limits,
                follow_redirects=True
            ) as client:
                print(f"[Marzban] Sending POST request to {self.base_url}/api/admin/token", flush=True)
                response = await client.post(
                    f"{self.base_url}/api/admin/token",
                    data={
                        "username": self.username,
                        "password": self.password
                    }
                )
                print(f"[Marzban] Response status: {response.status_code}", flush=True)
                print(f"[Marzban] Response text: {response.text[:200]}", flush=True)
                response.raise_for_status()
                data = response.json()
                self.token = data["access_token"]
                # Token valid for 24 hours, refresh after 23
                self.token_expires = datetime.now(timezone.utc) + timedelta(hours=23)
                print(f"[Marzban] Token obtained successfully", flush=True)
                return self.token
        except Exception as e:
            print(f"[Marzban] Error getting token: {e}", flush=True)
            import traceback
            print(f"[Marzban] Traceback: {traceback.format_exc()}", flush=True)
            raise
    
    async def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        """Make authenticated request to Marzban API"""
        if not self.enabled:
            return {}

        try:
            print(f"[Marzban] Making {method} request to {self.base_url}{endpoint}", flush=True)
            token = await self._get_token()
            headers = {"Authorization": f"Bearer {token}"}
            
            print(f"[Marzban] Sending request with token (first 20 chars): {token[:20] if token else 'None'}...", flush=True)
            # Используем те же настройки для httpx
            limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
            timeout = httpx.Timeout(30.0, connect=10.0)
            async with httpx.AsyncClient(
                verify=False, 
                timeout=timeout,
                limits=limits,
                follow_redirects=True
            ) as client:
                print(f"[Marzban] Client created, sending request...", flush=True)
                response = await client.request(
                    method,
                    f"{self.base_url}{endpoint}",
                    headers=headers,
                    **kwargs
                )
                print(f"[Marzban] Response received: Status {response.status_code}", flush=True)
                # Логируем детали ошибки перед raise_for_status
                if response.status_code >= 400:
                    error_body = response.text
                    print(f"[Marzban API] Error ({endpoint}): Status {response.status_code}, Body: {error_body}", flush=True)
                    try:
                        error_json = response.json()
                        print(f"[Marzban API] Error JSON: {error_json}", flush=True)
                    except:
                        pass
                
                response.raise_for_status()
                return response.json()
        except Exception as e:
            logger.error(f"Marzban API Error ({endpoint}): {e}")
            raise e
    
    def _generate_username(self, telegram_id: int) -> str:
        """Generate unique username for VPN user"""
        random_suffix = ''.join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(6))
        return f"user_{telegram_id}_{random_suffix}"
    
    async def create_user(
        self,
        telegram_id: int,
        months: int,
        data_limit_gb: int = 0
    ) -> dict:
        """
        Create new VPN user in Marzban
        Returns: dict with username, links, etc.
        """
        if not self.enabled:
            return {}

        username = self._generate_username(telegram_id)
        
        # Если months=0 (тест), даем 1 день (или 20 минут для теста)
        if months == 0:
            expire_timestamp = int((datetime.now(timezone.utc) + timedelta(minutes=20)).timestamp())
            note = f"Test User: {telegram_id}"
        else:
            expire_timestamp = int((datetime.now(timezone.utc) + timedelta(days=months * 30)).timestamp())
            note = f"Telegram: {telegram_id}"

        # Для тестовых подписок устанавливаем минимальный лимит (1 GB), чтобы Marzban API не выдавал ошибку
        if data_limit_gb > 0:
            data_limit = data_limit_gb * 1024 ** 3
        elif months == 0:
            # Для тестовых подписок устанавливаем минимальный лимит 1 GB
            data_limit = 1 * 1024 ** 3  # 1 GB в байтах
        else:
            data_limit = 0
        
        # Используем VLESS (протокол включен и настроен на сервере)
        user_data = {
            "username": username,
            "proxies": {
                "vless": {"flow": "xtls-rprx-vision"}
            },
            "expire": expire_timestamp,
            "data_limit": data_limit,
            "data_limit_reset_strategy": "no_reset",
            "status": "active",
            "note": note
        }
        
        # Логируем данные, которые отправляем в Marzban (для отладки)
        print(f"[Marzban] Creating user: username={username}, months={months}, expire_timestamp={expire_timestamp}, data_limit={data_limit}", flush=True)
        print(f"[Marzban] User data: {user_data}", flush=True)
        
        try:
            result = await self._request("POST", "/api/user", json=user_data)
            print(f"[Marzban] User created successfully: {username}", flush=True)
            
            # КРИТИЧНО: Исправляем excluded_inbounds после создания
            # По умолчанию Marzban исключает VLESS TCP, из-за чего links пустой
            try:
                print(f"[Marzban] Fixing excluded_inbounds for {username}", flush=True)
                await self._request("PUT", f"/api/user/{username}", json={
                    'inbounds': {
                        'vless': ['VLESS TCP']  # Явно добавляем
                    },
                    'excluded_inbounds': {
                        'vless': []  # Очищаем исключения
                    }
                })
                print(f"[Marzban] Excluded inbounds fixed for {username}", flush=True)
                
                # Получаем обновленные данные с links
                result = await self.get_user(username)
            except Exception as fix_error:
                print(f"[Marzban] Warning: Could not fix excluded_inbounds: {fix_error}", flush=True)
            
            return result
        except Exception as e:
            print(f"[Marzban] Failed to create user {username}: {e}", flush=True)
            print(f"[Marzban] User data sent: {user_data}", flush=True)
            raise

    async def get_user(self, username: str) -> dict:
        """Get user details"""
        return await self._request("GET", f"/api/user/{username}")

    async def delete_user(self, username: str):
        """Delete user"""
        return await self._request("DELETE", f"/api/user/{username}")
        
    async def disable_user(self, username: str):
        """Disable user (set status to disabled and expire to past)"""
        # Устанавливаем expire в прошлое, чтобы VPN перестал работать немедленно
        past_expire = int((datetime.now(timezone.utc) - timedelta(days=1)).timestamp())
        return await self._request("PUT", f"/api/user/{username}", json={
            "status": "disabled",
            "expire": past_expire
        })

    async def enable_user(self, username: str):
        """Enable user"""
        return await self._request("PUT", f"/api/user/{username}", json={"status": "active"})
    
    async def extend_user(self, username: str, days: int):
        """Extend user subscription"""
        # Сначала получаем текущего юзера
        user = await self.get_user(username)
        current_expire = user.get('expire')
        
        if current_expire:
            new_expire = current_expire + (days * 24 * 3600)
        else:
            new_expire = int((datetime.now(timezone.utc) + timedelta(days=days)).timestamp())
            
        return await self._request("PUT", f"/api/user/{username}", json={
            "expire": new_expire,
            "status": "active"
        })
    
    async def get_subscription_configs(self, username: str) -> list:
        """Get VLESS configs for user from Marzban"""
        try:
            user = await self.get_user(username)
            print(f"[Marzban] User data keys: {list(user.keys()) if user else 'None'}", flush=True)
            
            # Marzban возвращает links - список конфигов
            links = user.get("links", [])
            print(f"[Marzban] Links type: {type(links)}, length: {len(links) if isinstance(links, list) else 'N/A'}", flush=True)
            
            if links:
                print(f"[Marzban] Got {len(links)} configs for {username}", flush=True)
                print(f"[Marzban] First link preview: {links[0][:100] if links else 'N/A'}...", flush=True)
                return links
            
            # Проверяем другие возможные поля
            if "subscription_url" in user:
                print(f"[Marzban] Found subscription_url but no links", flush=True)
            if "proxies" in user:
                print(f"[Marzban] Found proxies: {user.get('proxies')}", flush=True)
            
            print(f"[Marzban] No links found for {username}. Full user data: {user}", flush=True)
            return []
        except Exception as e:
            print(f"[Marzban] Error getting configs for {username}: {e}", flush=True)
            import traceback
            print(f"[Marzban] Traceback: {traceback.format_exc()}", flush=True)
            return []
    
    async def get_subscription_url(self, username: str) -> str:
        """Get Marzban subscription URL for user"""
        try:
            user = await self.get_user(username)
            sub_url = user.get("subscription_url", "")
            if sub_url:
                print(f"[Marzban] Got subscription URL for {username}: {sub_url}")
                return sub_url
            
            print(f"[Marzban] No subscription_url found for {username}")
            return ""
        except Exception as e:
            print(f"[Marzban] Error getting subscription URL for {username}: {e}")
            return ""

marzban_api = MarzbanAPI()

import httpx
from datetime import datetime, timedelta
from typing import Optional
import secrets
import string

from config import config


class MarzbanAPI:
    """Client for Marzban VPN Panel API"""
    
    def __init__(self):
        self.base_url = config.MARZBAN_URL.rstrip("/")
        self.username = config.MARZBAN_USERNAME
        self.password = config.MARZBAN_PASSWORD
        self.token: Optional[str] = None
        self.token_expires: Optional[datetime] = None
    
    async def _get_token(self) -> str:
        """Get or refresh access token"""
        if self.token and self.token_expires and datetime.utcnow() < self.token_expires:
            return self.token
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/api/admin/token",
                data={
                    "username": self.username,
                    "password": self.password
                }
            )
            response.raise_for_status()
            data = response.json()
            self.token = data["access_token"]
            # Token valid for 24 hours, refresh after 23
            self.token_expires = datetime.utcnow() + timedelta(hours=23)
            return self.token
    
    async def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        """Make authenticated request to Marzban API"""
        token = await self._get_token()
        headers = {"Authorization": f"Bearer {token}"}
        
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method,
                f"{self.base_url}{endpoint}",
                headers=headers,
                **kwargs
            )
            response.raise_for_status()
            return response.json()
    
    def _generate_username(self, telegram_id: int) -> str:
        """Generate unique username for VPN user"""
        random_suffix = ''.join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(6))
        return f"tg_{telegram_id}_{random_suffix}"
    
    async def create_user(
        self,
        telegram_id: int,
        months: int,
        data_limit_gb: int = None
    ) -> dict:
        """
        Create new VPN user in Marzban
        
        Returns:
            dict with username, subscription_url, expire date
        """
        username = self._generate_username(telegram_id)
        expire_timestamp = int((datetime.utcnow() + timedelta(days=months * 30)).timestamp())
        data_limit = (data_limit_gb or config.DEFAULT_DATA_LIMIT_GB) * 1024 ** 3  # Convert to bytes
        
        user_data = {
            "username": username,
            "proxies": {
                "vless": {
                    "flow": "xtls-rprx-vision"
                },
                "vmess": {},
                "trojan": {}
            },
            "inbounds": {
                "vless": ["VLESS TCP REALITY"],
                "vmess": ["VMess TCP"],
                "trojan": ["Trojan TLS"]
            },
            "expire": expire_timestamp,
            "data_limit": data_limit,
            "data_limit_reset_strategy": "no_reset",
            "status": "active",
            "note": f"Telegram: {telegram_id}"
        }
        
        result = await self._request("POST", "/api/user", json=user_data)
        
        # Get subscription URL
        if config.SUBSCRIPTION_LINK_PREFIX:
            subscription_url = f"{config.SUBSCRIPTION_LINK_PREFIX.rstrip('/')}/{result['username']}"
        elif result.get("subscription_url"):
            subscription_url = result["subscription_url"]
        else:
            subscription_url = f"{self.base_url}/sub/{result['username']}"
        
        return {
            "username": result["username"],
            "subscription_url": subscription_url,
            "expires_at": datetime.fromtimestamp(expire_timestamp),
            "data_limit_gb": data_limit_gb or config.DEFAULT_DATA_LIMIT_GB
        }
    
    async def get_user(self, username: str) -> Optional[dict]:
        """Get user info from Marzban"""
        try:
            return await self._request("GET", f"/api/user/{username}")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    async def extend_user(self, username: str, months: int) -> dict:
        """Extend user subscription"""
        user = await self.get_user(username)
        if not user:
            raise ValueError(f"User {username} not found")
        
        current_expire = user.get("expire", 0)
        if current_expire:
            # Extend from current expiration
            new_expire = current_expire + (months * 30 * 24 * 3600)
        else:
            # Set new expiration from now
            new_expire = int((datetime.utcnow() + timedelta(days=months * 30)).timestamp())
        
        return await self._request(
            "PUT",
            f"/api/user/{username}",
            json={"expire": new_expire, "status": "active"}
        )
    
    async def delete_user(self, username: str) -> bool:
        """Delete user from Marzban"""
        try:
            await self._request("DELETE", f"/api/user/{username}")
            return True
        except httpx.HTTPStatusError:
            return False
    
    async def disable_user(self, username: str) -> dict:
        """Disable user (suspend subscription)"""
        return await self._request(
            "PUT",
            f"/api/user/{username}",
            json={"status": "disabled"}
        )
    
    async def enable_user(self, username: str) -> dict:
        """Enable user (reactivate subscription)"""
        return await self._request(
            "PUT",
            f"/api/user/{username}",
            json={"status": "active"}
        )
    
    async def get_user_usage(self, username: str) -> dict:
        """Get user traffic usage"""
        user = await self.get_user(username)
        if not user:
            return None
        
        return {
            "used_traffic_gb": round(user.get("used_traffic", 0) / (1024 ** 3), 2),
            "data_limit_gb": round(user.get("data_limit", 0) / (1024 ** 3), 2),
            "status": user.get("status"),
            "expires_at": datetime.fromtimestamp(user.get("expire", 0)) if user.get("expire") else None
        }


# Global instance
marzban = MarzbanAPI()

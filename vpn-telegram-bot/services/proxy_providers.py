"""
Интеграция с провайдерами прокси

Поддерживаемые провайдеры:
- Webshare.io
- 922proxy
- Proxy-seller
- IPRoyal
- Bright Data (Luminati)
"""

import httpx
from typing import Optional, List, Dict
from dataclasses import dataclass
from abc import ABC, abstractmethod


@dataclass
class ProxyInfo:
    """Информация о прокси"""
    country: str
    country_code: str
    host: str
    port: int
    username: str
    password: str
    protocol: str  # socks5, http, https
    expires_at: Optional[str] = None
    
    def to_url(self) -> str:
        """Конвертировать в URL формат"""
        return f"{self.protocol}://{self.username}:{self.password}@{self.host}:{self.port}"
    
    def to_v2ray_link(self) -> str:
        """Конвертировать в формат для V2Ray приложений"""
        if self.protocol == "socks5":
            # socks5 link format
            import base64
            config = f"{self.username}:{self.password}@{self.host}:{self.port}"
            encoded = base64.b64encode(config.encode()).decode()
            return f"socks://{encoded}#{self.country}"
        return self.to_url()


class ProxyProvider(ABC):
    """Базовый класс для провайдеров прокси"""
    
    @abstractmethod
    async def get_available_countries(self) -> List[Dict]:
        """Получить список доступных стран"""
        pass
    
    @abstractmethod
    async def purchase_proxy(self, country_code: str, duration_days: int) -> ProxyInfo:
        """Купить прокси для указанной страны"""
        pass
    
    @abstractmethod
    async def get_proxy_status(self, proxy_id: str) -> Dict:
        """Проверить статус прокси"""
        pass


class WebshareProvider(ProxyProvider):
    """
    Webshare.io - популярный провайдер прокси
    https://www.webshare.io/
    
    Особенности:
    - Датацентр и резидентные прокси
    - API для автоматизации
    - От $0.05 за прокси
    """
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://proxy.webshare.io/api/v2"
    
    async def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        headers = {"Authorization": f"Token {self.api_key}"}
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method,
                f"{self.base_url}{endpoint}",
                headers=headers,
                **kwargs
            )
            response.raise_for_status()
            return response.json()
    
    async def get_available_countries(self) -> List[Dict]:
        """Получить список стран"""
        data = await self._request("GET", "/proxy/list/")
        countries = {}
        for proxy in data.get("results", []):
            cc = proxy.get("country_code")
            if cc not in countries:
                countries[cc] = {
                    "code": cc,
                    "name": proxy.get("country", cc),
                    "count": 0
                }
            countries[cc]["count"] += 1
        return list(countries.values())
    
    async def get_proxy_list(self, country_code: str = None) -> List[ProxyInfo]:
        """Получить список прокси"""
        params = {"mode": "direct", "page_size": 100}
        if country_code:
            params["country_code__in"] = country_code
        
        data = await self._request("GET", "/proxy/list/", params=params)
        
        proxies = []
        for p in data.get("results", []):
            proxies.append(ProxyInfo(
                country=p.get("country", "Unknown"),
                country_code=p.get("country_code", "XX"),
                host=p.get("proxy_address"),
                port=p.get("port"),
                username=p.get("username"),
                password=p.get("password"),
                protocol="socks5"  # or http based on settings
            ))
        return proxies
    
    async def purchase_proxy(self, country_code: str, duration_days: int) -> ProxyInfo:
        """Webshare работает по подписке, возвращаем существующий прокси"""
        proxies = await self.get_proxy_list(country_code)
        if proxies:
            return proxies[0]
        raise ValueError(f"No proxy available for country: {country_code}")
    
    async def get_proxy_status(self, proxy_id: str) -> Dict:
        return await self._request("GET", f"/proxy/{proxy_id}/")


class ProxySeller(ProxyProvider):
    """
    Proxy-Seller.com
    https://proxy-seller.com/
    
    Особенности:
    - Индивидуальные прокси
    - Много стран
    - API для покупки
    """
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://proxy-seller.com/api"
    
    async def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        params = kwargs.pop("params", {})
        params["apiKey"] = self.api_key
        
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method,
                f"{self.base_url}{endpoint}",
                params=params,
                **kwargs
            )
            response.raise_for_status()
            return response.json()
    
    async def get_available_countries(self) -> List[Dict]:
        """Получить список доступных стран"""
        # Примерный список - в реальности получать через API
        return [
            {"code": "US", "name": "США", "price": 2.5},
            {"code": "GB", "name": "Великобритания", "price": 2.5},
            {"code": "DE", "name": "Германия", "price": 2.5},
            {"code": "NL", "name": "Нидерланды", "price": 2.0},
            {"code": "FR", "name": "Франция", "price": 2.5},
            {"code": "RU", "name": "Россия", "price": 1.5},
            {"code": "UA", "name": "Украина", "price": 1.5},
            {"code": "KZ", "name": "Казахстан", "price": 2.0},
        ]
    
    async def purchase_proxy(self, country_code: str, duration_days: int) -> ProxyInfo:
        """Купить прокси"""
        data = await self._request("POST", "/order/create", json={
            "country": country_code,
            "period": duration_days,
            "type": "socks5",
            "quantity": 1
        })
        
        proxy_data = data.get("proxy", {})
        return ProxyInfo(
            country=proxy_data.get("country", country_code),
            country_code=country_code,
            host=proxy_data.get("ip"),
            port=proxy_data.get("port"),
            username=proxy_data.get("login"),
            password=proxy_data.get("password"),
            protocol="socks5",
            expires_at=proxy_data.get("expires")
        )
    
    async def get_proxy_status(self, proxy_id: str) -> Dict:
        return await self._request("GET", f"/proxy/{proxy_id}")


class ManualProxyProvider(ProxyProvider):
    """
    Ручное управление прокси
    
    Для случаев когда вы покупаете прокси вручную
    и просто храните их в базе данных
    """
    
    def __init__(self, proxies: List[Dict] = None):
        self.proxies = proxies or []
    
    def add_proxy(self, proxy_data: Dict):
        """Добавить прокси вручную"""
        self.proxies.append(proxy_data)
    
    async def get_available_countries(self) -> List[Dict]:
        countries = {}
        for p in self.proxies:
            cc = p.get("country_code", "XX")
            if cc not in countries:
                countries[cc] = {"code": cc, "name": p.get("country", cc), "count": 0}
            countries[cc]["count"] += 1
        return list(countries.values())
    
    async def purchase_proxy(self, country_code: str, duration_days: int) -> ProxyInfo:
        """Выдать прокси из пула"""
        for p in self.proxies:
            if p.get("country_code") == country_code and not p.get("assigned"):
                p["assigned"] = True
                return ProxyInfo(
                    country=p.get("country", country_code),
                    country_code=country_code,
                    host=p.get("host"),
                    port=p.get("port"),
                    username=p.get("username"),
                    password=p.get("password"),
                    protocol=p.get("protocol", "socks5")
                )
        raise ValueError(f"No available proxy for {country_code}")
    
    async def get_proxy_status(self, proxy_id: str) -> Dict:
        return {"status": "active"}


# Фабрика для создания провайдеров
def get_proxy_provider(provider_name: str, api_key: str) -> ProxyProvider:
    """Получить провайдера по имени"""
    providers = {
        "webshare": WebshareProvider,
        "proxy-seller": ProxySeller,
        "manual": ManualProxyProvider,
    }
    
    provider_class = providers.get(provider_name.lower())
    if not provider_class:
        raise ValueError(f"Unknown provider: {provider_name}")
    
    return provider_class(api_key)

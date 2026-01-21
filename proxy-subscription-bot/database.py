from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Boolean, BigInteger, Text, Float, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from config import config

Base = declarative_base()
engine = create_async_engine(config.DATABASE_URL, echo=False)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String, nullable=True)
    full_name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Subscription(Base):
    """Подписка пользователя"""
    __tablename__ = "subscriptions"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False)
    token = Column(String, unique=True, nullable=False)  # Уникальный токен для ссылки
    months = Column(Integer, nullable=False)
    price_paid = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)
    max_devices = Column(Integer, default=1)  # Максимум устройств одновременно
    marzban_username = Column(String, nullable=True)  # Имя пользователя в Marzban


class DeviceSession(Base):
    """Сессии устройств для отслеживания одновременных подключений"""
    __tablename__ = "device_sessions"
    
    id = Column(Integer, primary_key=True)
    subscription_id = Column(Integer, ForeignKey("subscriptions.id"), nullable=False)
    device_hash = Column(String, nullable=False)  # Хеш IP + User-Agent
    ip_address = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    last_access = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserDevice(Base):
    """Зарегистрированные устройства пользователя"""
    __tablename__ = "user_devices"
    
    id = Column(Integer, primary_key=True)
    subscription_id = Column(Integer, ForeignKey("subscriptions.id"), nullable=False)
    device_type = Column(String, nullable=False)  # ios, android, windows, macos
    device_name = Column(String, nullable=True)  # Название устройства
    config_link = Column(String, unique=True, nullable=False)  # Уникальная ссылка устройства
    is_free = Column(Boolean, default=True)  # Бесплатное (первое) или платное
    is_active = Column(Boolean, default=True)
    paid_until = Column(DateTime, nullable=True)  # Оплачено до (для платных)
    bound_device_hash = Column(String, nullable=True)  # Привязанное устройство (хеш)
    bound_at = Column(DateTime, nullable=True)  # Когда привязано
    created_at = Column(DateTime, default=datetime.utcnow)


class Proxy(Base):
    """Прокси разных стран (добавляются админом)"""
    __tablename__ = "proxies"
    
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)  # Название (USA Server 1)
    country = Column(String, nullable=False)  # Страна
    country_code = Column(String, nullable=False)  # US, GB, DE
    protocol = Column(String, nullable=False)  # vless, vmess, trojan, ss, socks5
    config_link = Column(Text, nullable=False)  # Полный конфиг (vless://... или socks5://...)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Settings(Base):
    """Настройки бота (цены и т.д.)"""
    __tablename__ = "settings"
    
    id = Column(Integer, primary_key=True)
    key = Column(String, unique=True, nullable=False)
    value = Column(String, nullable=False)


class Referral(Base):
    """Реферальная система"""
    __tablename__ = "referrals"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False)  # Кто пригласил
    referred_id = Column(BigInteger, nullable=False)  # Кого пригласили
    created_at = Column(DateTime, default=datetime.utcnow)
    

class ReferralEarning(Base):
    """Начисления за рефералов"""
    __tablename__ = "referral_earnings"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False)  # Кому начислено
    referred_id = Column(BigInteger, nullable=False)  # От кого
    amount = Column(Float, nullable=False)  # Сумма
    subscription_id = Column(Integer, nullable=True)  # За какую подписку
    created_at = Column(DateTime, default=datetime.utcnow)


class UserBalance(Base):
    """Баланс пользователя (реферальные)"""
    __tablename__ = "user_balances"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, unique=True, nullable=False)
    balance = Column(Float, default=0)  # Текущий баланс
    total_earned = Column(Float, default=0)  # Всего заработано
    total_withdrawn = Column(Float, default=0)  # Всего выведено


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

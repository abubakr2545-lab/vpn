import asyncio
from sqlalchemy import select
from database import async_session, Proxy, init_db

async def main():
    await init_db()
    async with async_session() as session:
        result = await session.execute(select(Proxy))
        proxies = result.scalars().all()
        
        print("--- Proxies ---")
        for p in proxies:
            print(f"ID: {p.id}, Name: {p.name}, Code: '{p.country_code}', Active: {p.is_active}")

if __name__ == "__main__":
    asyncio.run(main())

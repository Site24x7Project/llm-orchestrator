import asyncio
from app.db import init_db, get_session_maker
from app.auth import hash_password
from app import models
from sqlalchemy import select, insert

async def main():
    await init_db()
    Session = get_session_maker()

    async with Session() as session:
        q = select(models.User).where(models.User.username == "demo")
        res = await session.execute(q)
        user = res.scalars().first()

        if user:
            print("demo user already exists")
            return

        hashed = hash_password("demo")
        stmt = insert(models.User).values(username="demo", password_hash=hashed)
        await session.execute(stmt)
        await session.commit()
        print("demo user created successfully")

asyncio.run(main())

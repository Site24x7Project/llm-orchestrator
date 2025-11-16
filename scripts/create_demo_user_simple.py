import asyncio
from sqlalchemy import select
from api.app.db import init_db, get_session_maker
from api.app.models import User
from api.app.auth import create_access_token

async def main():
    # ensure DB and tables exist
    await init_db()
    Session = get_session_maker()
    async with Session() as session:
        # check existing user
        res = await session.execute(select(User).where(User.username == "demo"))
        u = res.scalars().first()
        if u:
            print("user_exists")
        else:
            # create user with a plain demo password stored in password_hash field for local dev
            user = User(username="demo", password_hash="demo")
            session.add(user)
            await session.commit()
            print("user_created")
    # print token
    token = create_access_token(subject="demo")
    print("TOKEN:", token)

if __name__ == "__main__":
    asyncio.run(main())

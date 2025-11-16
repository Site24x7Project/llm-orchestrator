#!/usr/bin/env python3
# scripts/generate_demo_jwt.py
"""
Idempotent helper script to create the demo user if missing and print a JWT.

Usage:
    python scripts/generate_demo_jwt.py

It will:
- initialize DB (create tables) using the same settings as the API,
- create demo user with username 'demo' and password 'demo' if missing,
- print a JWT token signed with JWT_SECRET for quick use in curl/CI.
"""

import asyncio
import os
import logging
from api.app.config import settings
from api.app.db import init_db, get_session_maker
from api.app.auth import hash_password, create_access_token, get_user_by_username
from sqlalchemy import insert, select
from api.app import models

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("generate_demo_jwt")

async def ensure_demo_user_and_print_token():
    # Initialize DB (create tables if missing)
    await init_db()

    Session = get_session_maker()
    async with Session() as session:
        # check if user exists
        stmt = select(models.User).where(models.User.username == "demo")
        res = await session.execute(stmt)
        user = res.scalars().first()
        if not user:
            # create demo user (password 'demo')
            hashed = hash_password("demo")
            stmt_ins = insert(models.User).values(username="demo", password_hash=hashed)
            await session.execute(stmt_ins)
            await session.commit()
            logger.info("Demo user created (username=demo, password=demo)")
        else:
            logger.info("Demo user already exists")

    # Create and print a JWT for the demo user
    token = create_access_token(subject="demo")
    print(token)

def main():
    asyncio.run(ensure_demo_user_and_print_token())

if __name__ == "__main__":
    main()

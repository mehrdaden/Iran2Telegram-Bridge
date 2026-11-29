#!/usr/bin/env python3
"""One-time interactive login for TELEGRAM_MODE=user.

Usage (on the server, once):
  python3 login_telegram_user.py

Creates the session file pointed to by TELEGRAM_SESSION (default ./data/tg_user).
"""
from __future__ import annotations
import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

async def main():
    api_id = int(os.getenv("API_ID", "0") or 0)
    api_hash = (os.getenv("API_HASH") or "").strip()
    session = (os.getenv("TELEGRAM_SESSION") or "./data/tg_user").strip()
    if not api_id or not api_hash:
        raise SystemExit("Set API_ID and API_HASH in .env first (from my.telegram.org)")
    Path(session).parent.mkdir(parents=True, exist_ok=True)
    from telethon import TelegramClient
    client = TelegramClient(session, api_id, api_hash)
    await client.start()
    me = await client.get_me()
    print(f"Logged in as {me.first_name} (@{me.username or '—'}) id={me.id}")
    print(f"Session saved: {session}")
    await client.disconnect()

if __name__ == "__main__":
    asyncio.run(main())

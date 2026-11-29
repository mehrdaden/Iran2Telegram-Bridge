"""Telegram destination: bot API or real user account (Telethon → Saved Messages / peer)."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import aiohttp

log = logging.getLogger(__name__)


class TelegramSink:
    """Unified sink. Prefer user mode for large files and Saved Messages."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.mode = cfg.telegram_mode
        self.max_bytes = cfg.max_media_bytes
        self.session: Optional[aiohttp.ClientSession] = None
        self._client = None          # Telethon client when mode=user
        self._peer = None
        self.base = ""
        if self.mode == "bot":
            self.base = f"https://api.telegram.org/bot{cfg.telegram_token}"
            self.target = cfg.telegram_target
        self.timeout = aiohttp.ClientTimeout(total=600, sock_connect=30)

    async def start(self):
        if self.mode == "user":
            from telethon import TelegramClient
            path = self.cfg.telegram_session
            self._client = TelegramClient(path, self.cfg.api_id, self.cfg.api_hash)
            await self._client.connect()
            if not await self._client.is_user_authorized():
                raise RuntimeError(
                    "Telegram user session is not authorized. "
                    "Run once interactively to log in, then reuse the session file."
                )
            peer = self.cfg.telegram_peer
            if peer in ("me", "saved", "savedmessages", ""):
                self._peer = "me"
            else:
                self._peer = int(peer) if peer.lstrip("-").isdigit() else peer
            me = await self._client.get_me()
            log.info("Telegram user mode ready as %s (target=%s)", me.username or me.id, self._peer)
        else:
            # This bot token is dedicated to the bridge; remove a stale webhook so
            # long polling for admin commands can work. Pending updates are retained.
            await self.call("deleteWebhook", data={"drop_pending_updates": False})
            me = await self.get_me()
            log.info("Telegram bot mode ready as @%s → chat %s", me.get("username", "?"), self.target)

    async def client(self):
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(timeout=self.timeout)
        return self.session

    async def call(self, method: str, *, data=None, form=None):
        s = await self.client()
        async with s.post(f"{self.base}/{method}", json=data, data=form) as r:
            try:
                payload = await r.json(content_type=None)
            except Exception as e:
                raise RuntimeError(f"Telegram returned invalid JSON (HTTP {r.status})") from e
            if r.status >= 400 or not payload.get("ok"):
                raise RuntimeError(
                    f"Telegram {method}: {str(payload.get('description', 'API error'))[:300]}"
                )
            return payload["result"]

    async def get_me(self) -> dict[str, Any]:
        if self.mode == "user":
            me = await self._client.get_me()
            return {"id": me.id, "username": me.username or "", "first_name": me.first_name or ""}
        return await self.call("getMe", data={})

    async def send_admin_text(self, chat_id, text: str):
        if self.mode != "bot":
            raise RuntimeError("Admin Bot API is available only in bot mode")
        chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)] or [""]
        result = None
        for part in chunks:
            result = await self.call("sendMessage", data={
                "chat_id": chat_id, "text": part, "disable_web_page_preview": True,
                "parse_mode": "HTML",
            })
        return result

    async def send_text(self, text: str):
        if self.mode == "user":
            # Stay below Telegram UTF-16 message limits even for non-BMP characters.
            chunks = _split_telegram_text(text, 3900)
            result = None
            for part in chunks:
                result = await self._client.send_message(self._peer, part, link_preview=False)
            return result

        chunks = _split_telegram_text(text, 3900)
        result = None
        for part in chunks:
            result = await self.call(
                "sendMessage",
                data={
                    "chat_id": self.target,
                    "text": part,
                    "disable_web_page_preview": True,
                },
            )
        return result

    async def send_file(self, path: Path, caption: str, kind: str = "document"):
        size = path.stat().st_size
        if size <= 0:
            raise ValueError("Empty media file")
        if size > self.max_bytes:
            raise ValueError(f"Media size {size} exceeds limit {self.max_bytes}")

        if self.mode == "user":
            # Telethon user upload: supports large files (up to ~2 GB)
            force_doc = kind not in ("photo", "video", "audio", "voice", "animation")
            return await self._client.send_file(
                self._peer,
                path,
                caption=_truncate_utf16(caption or "", 900),
                force_document=force_doc,
                allow_cache=False,
            )

        # Bot API path (≤ ~50 MB practical)
        method = {
            "photo": "sendPhoto",
            "video": "sendVideo",
            "audio": "sendAudio",
            "voice": "sendVoice",
            "animation": "sendAnimation",
        }.get(kind, "sendDocument")
        field = {
            "sendPhoto": "photo",
            "sendVideo": "video",
            "sendAudio": "audio",
            "sendVoice": "voice",
            "sendAnimation": "animation",
            "sendDocument": "document",
        }[method]
        form = aiohttp.FormData()
        form.add_field("chat_id", self.target)
        if caption:
            form.add_field("caption", caption[:1024])
        with path.open("rb") as f:
            form.add_field(field, f, filename=path.name, content_type="application/octet-stream")
            return await self.call(method, form=form)

    async def close(self):
        if self._client:
            await self._client.disconnect()
            self._client = None
        if self.session and not self.session.closed:
            await self.session.close()
            self.session = None


def _split_telegram_text(text: str, limit: int):
    chunks, current, units = [], [], 0
    for char in text:
        width = 2 if ord(char) > 0xFFFF else 1
        if units + width > limit and current:
            chunks.append("".join(current)); current, units = [], 0
        current.append(char); units += width
    if current or not chunks:
        chunks.append("".join(current))
    return chunks


def _truncate_utf16(text: str, limit: int):
    out, units = [], 0
    for char in text:
        width = 2 if ord(char) > 0xFFFF else 1
        if units + width > limit:
            break
        out.append(char); units += width
    return "".join(out)

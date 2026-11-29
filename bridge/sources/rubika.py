from pathlib import Path
from urllib.parse import urlparse
from bridge.models import Incoming
from bridge.safeio import safe_download, safe_filename
from bridge.sources.base import PollingSource

class RubikaSource(PollingSource):
    name = "rubika"
    def __init__(self, cfg, store, router):
        super().__init__(cfg, store, router)
        self.token = cfg.rubika_token
        self.url = f"https://botapi.rubika.ir/v3/{self.token}"
        self.allowed = cfg.rubika_allowed

    async def api(self, method, data):
        return await self.post_json(f"{self.url}/{method}", data)

    async def download(self, msg, work):
        meta = await self.api("getFile", {"file_id": msg.media_id})
        if str(meta.get("status", "")).upper() not in ("OK", "SUCCESS"):
            raise RuntimeError("Rubika getFile failed")
        data = meta.get("data") or {}
        url = data.get("download_url")
        if not url:
            raise RuntimeError("Rubika getFile returned no download_url")
        import os
        hosts = tuple(x.strip().lower().lstrip(".") for x in
                      os.getenv("RUBIKA_MEDIA_HOSTS", "rubika.ir").split(",") if x.strip())
        target = work / safe_filename(msg.file_name, "rubika-media.bin")
        return await safe_download(await self.client(), url, target, self.cfg.max_media_bytes, hosts)

    async def poll_once(self):
        cursor = await self.store.get_cursor(self.name)
        payload = {"limit": 100}
        if cursor:
            payload["offset_id"] = cursor
        data = await self.api("getUpdates", payload)
        if str(data.get("status", "")).upper() not in ("OK", "SUCCESS"):
            raise RuntimeError("Rubika getUpdates failed")
        body = data.get("data") or {}
        updates = body.get("updates") or []
        next_cursor = body.get("next_offset_id", cursor)
        for upd in updates:
            # Official Rubika Update model carries chat_id at Update level and
            # new_message / updated_message at message level.
            m = upd.get("new_message") or upd.get("updated_message") or upd.get("message")
            if not m:
                continue
            normalized = normalize_rubika(m, upd.get("chat_id"))
            if normalized and (("*" in self.allowed) or (normalized.chat_id in self.allowed)):
                await self.router.forward(normalized, self.download)
        if next_cursor:
            await self.store.set_cursor(self.name, str(next_cursor))

def normalize_rubika(m, update_chat_id=None):
    chat = m.get("chat") or {}
    chat_id = update_chat_id or m.get("chat_id") or chat.get("id") or chat.get("chat_id")
    msg_id = m.get("message_id") or m.get("id")
    if msg_id is None or chat_id is None:
        return None

    sender_id = m.get("sender_id") or ""
    sender_name = m.get("forwarded_no_link") or (f"شناسه {sender_id}" if sender_id else "")
    file_obj = m.get("file") or m.get("document") or {}
    sticker = m.get("sticker") or {}
    if not file_obj and sticker:
        file_obj = sticker.get("file") or {}
    media_id = file_obj.get("file_id", "")
    file_name = file_obj.get("file_name") or (f"rubika_{msg_id}.bin" if media_id else "")
    media_kind = "document" if media_id else ""
    if sticker and media_id:
        media_kind = "document"
    # Some iGap/Rubika message variants put media metadata under type-specific keys.
    for candidate in ("photo", "video", "audio", "voice", "animation"):
        obj = m.get(candidate)
        if isinstance(obj, dict) and obj.get("file_id"):
            file_obj, media_id, media_kind = obj, obj["file_id"], candidate
            file_name = obj.get("file_name") or f"{candidate}_{msg_id}"
            break

    return Incoming(
        "rubika", str(chat_id), str(msg_id), sender_name,
        chat.get("title") or chat.get("username") or "گفتگوی روبیکا",
        m.get("text", "") or "", m.get("caption", "") or "",
        media_kind, media_id, file_name, m
    )

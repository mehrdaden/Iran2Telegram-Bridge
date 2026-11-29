from pathlib import Path
from bridge.models import Incoming
from bridge.safeio import safe_download, safe_filename
from bridge.sources.base import PollingSource

class BaleSource(PollingSource):
    name = "bale"
    def __init__(self, cfg, store, router):
        super().__init__(cfg, store, router)
        self.token = cfg.bale_token
        self.url = f"https://tapi.bale.ai/bot{self.token}"
        self.allowed = cfg.bale_allowed

    async def api(self, method, data):
        return await self.post_json(f"{self.url}/{method}", data)

    async def download(self, msg, work):
        meta = await self.api("getFile", {"file_id": msg.media_id})
        if not meta.get("ok"):
            raise RuntimeError("Bale getFile failed")
        f = meta.get("result", {})
        file_path = f.get("file_path")
        if not file_path:
            raise RuntimeError("Bale getFile did not return file_path")
        url = f"https://tapi.bale.ai/file/bot{self.token}/{file_path}"
        target = work / safe_filename(msg.file_name, "bale-media.bin")
        s = await self.client()
        return await safe_download(s, url, target, min(self.cfg.max_media_bytes, 20 * 1024 * 1024), ("tapi.bale.ai",))

    async def poll_once(self):
        cursor = await self.store.get_cursor(self.name)
        payload = {"timeout": 25, "limit": 100}
        if cursor:
            payload["offset"] = int(cursor)
        data = await self.api("getUpdates", payload)
        if not data.get("ok"):
            raise RuntimeError("Bale getUpdates returned ok=false")
        updates = data.get("result") or []
        next_offset = int(cursor or 0)
        for upd in updates:
            update_id = int(upd.get("update_id", 0))
            message = upd.get("message") or upd.get("channel_post")
            if message:
                normalized = normalize_bale(message)
                if normalized and (("*" in self.allowed) or (normalized.chat_id in self.allowed)):
                    await self.router.forward(normalized, self.download)
            next_offset = max(next_offset, update_id + 1)
        if updates:
            await self.store.set_cursor(self.name, str(next_offset))

def normalize_bale(m):
    chat = m.get("chat") or {}
    sender = m.get("from") or m.get("sender_chat") or {}
    msg_id = m.get("message_id")
    chat_id = chat.get("id")
    if msg_id is None or chat_id is None:
        return None
    media_kind, media_id, name = "", "", ""
    for kind in ("photo", "video", "document", "audio", "voice", "animation"):
        value = m.get(kind)
        if value:
            if isinstance(value, list):
                value = max(value, key=lambda x: int(x.get("file_size") or 0))
            media_kind = kind
            media_id = value.get("file_id", "")
            name = value.get("file_name") or f"{kind}_{msg_id}"
            break
    display = " ".join(x for x in [sender.get("first_name"), sender.get("last_name"), ("@" + sender["username"]) if sender.get("username") else ""] if x)
    return Incoming("bale", str(chat_id), str(msg_id), display, chat.get("title") or chat.get("username") or "گفتگوی بله",
                    m.get("text", ""), m.get("caption", ""), media_kind, media_id, name, m)

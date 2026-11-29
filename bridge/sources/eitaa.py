from bridge.models import Incoming
from bridge.sources.base import PollingSource

class EitaaSource(PollingSource):
    """Experimental only: getUpdates is shown by third-party examples, not verified as a stable official inbound contract."""
    name = "eitaa"
    def __init__(self, cfg, store, router):
        super().__init__(cfg, store, router)
        self.token = cfg.eitaa_token
        self.url = f"https://eitaayar.ir/api/{self.token}"
        self.allowed = cfg.eitaa_allowed

    async def poll_once(self):
        cursor = await self.store.get_cursor(self.name)
        payload = {"offset": int(cursor) if cursor.isdigit() else 0, "limit": 100, "timeout": 20}
        data = await self.post_json(f"{self.url}/getUpdates", payload)
        if not isinstance(data, dict) or not data.get("ok"):
            raise RuntimeError("EitaaYar getUpdates response is not a confirmed success")
        updates = data.get("result") or []
        next_offset = int(cursor or 0)
        for upd in updates:
            uid = int(upd.get("update_id", 0))
            m = upd.get("message") or upd.get("edited_message") or upd
            chat = m.get("chat") or {}
            chat_id = str(chat.get("id") or m.get("chat_id") or "")
            msg_id = str(m.get("message_id") or uid)
            sender = m.get("from") or {}
            if chat_id and (("*" in self.allowed) or chat_id in self.allowed):
                msg = Incoming("eitaa", chat_id, msg_id,
                    " ".join(x for x in [sender.get("first_name"), sender.get("last_name")] if x),
                    chat.get("title") or "گفتگوی ایتا", m.get("text", ""), m.get("caption", ""),
                    raw=m)
                await self.router.forward(msg, None)
            next_offset = max(next_offset, uid + 1)
        if updates:
            await self.store.set_cursor(self.name, str(next_offset))

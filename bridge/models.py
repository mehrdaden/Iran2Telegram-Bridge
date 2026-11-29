from dataclasses import dataclass
from typing import Any

@dataclass(slots=True)
class Incoming:
    platform: str
    chat_id: str
    message_id: str
    sender: str
    chat_title: str
    text: str = ""
    caption: str = ""
    media_kind: str = ""
    media_id: str = ""
    file_name: str = ""
    raw: dict[str, Any] | None = None

    @property
    def key(self) -> str:
        return f"{self.platform}:{self.chat_id}:{self.message_id}"

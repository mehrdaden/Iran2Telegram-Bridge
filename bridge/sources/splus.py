from __future__ import annotations
import asyncio, logging, re
from pathlib import Path
from bridge.models import Incoming

log = logging.getLogger(__name__)

class SplusSource:
    """Optional third-party SplusPy source using an existing authorized session."""
    name = "splus"

    def __init__(self, cfg, store, router):
        self.cfg, self.store, self.router = cfg, store, router
        self.client = None
        self.main_loop = None
        self.splus_loop = None
        self.allowed = cfg.splus_allowed

    async def run(self):
        try:
            from spluspy import SoroushClient
        except ImportError as exc:
            raise RuntimeError("SPLUS_ENABLED=1 but optional dependency spluspy is not installed") from exc

        self.main_loop = asyncio.get_running_loop()
        self.client = SoroushClient(self.cfg.splus_session)

        @self.client.on_message()
        async def on_message(client, message):
            # The library may run its own event loop. Marshal all bridge work to
            # the main loop because aiohttp sessions and SQLite locks belong there.
            self.splus_loop = asyncio.get_running_loop()
            staged_media = None
            try:
                chat_id = str(getattr(message, "chat_id", "") or "")
                if not chat_id or not (("*" in self.allowed) or chat_id in self.allowed):
                    return
                mid = str(getattr(message, "id", "") or "")
                if not mid:
                    return
                chat = getattr(message, "chat", None)
                sender = getattr(message, "sender", None)
                sender_name = " ".join(x for x in [
                    getattr(sender, "first_name", "") if sender else "",
                    getattr(sender, "last_name", "") if sender else ""
                ] if x)
                media = getattr(message, "media", None)
                media_type = str(getattr(message, "media_type", "") or "").lower()
                kind = "document"
                for k in ("photo", "video", "audio", "voice", "animation"):
                    if k in media_type:
                        kind = k
                        break
                text = getattr(message, "raw_text", None) or getattr(message, "text", "") or ""
                incoming = Incoming(
                    platform="soroushplus", chat_id=chat_id, message_id=mid,
                    sender=sender_name,
                    chat_title=getattr(chat, "title", "") if chat else "گفتگوی سروش‌پلاس",
                    text=text, caption=text if media else "",
                    media_kind=kind if media else "",
                    media_id="splus-media" if media else "",
                    file_name=f"splus_{mid}.bin" if media else "",
                )

                staged_media = None
                if media:
                    # Download using SplusPy in its own event loop. Only the local
                    # file path crosses into the bridge's main loop.
                    key = re.sub(r"[^a-zA-Z0-9_-]", "_", incoming.key)[:120]
                    stage_dir = Path(self.cfg.work_dir) / key
                    stage_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                    from bridge.safeio import safe_filename
                    target = stage_dir / safe_filename(incoming.file_name, "splus-media.bin")
                    result = await message.download(file=str(target))
                    if isinstance(result, str) and Path(result).is_file():
                        staged_media = Path(result)
                    elif target.is_file():
                        staged_media = target
                    else:
                        raise RuntimeError("SplusPy did not produce a local media file")

                async def forward_on_main_loop():
                    async def downloader(_msg, work: Path):
                        if staged_media is None:
                            raise RuntimeError("SplusPy media staging failed")
                        return staged_media
                    await self.router.forward(incoming, downloader if media else None)

                future = asyncio.run_coroutine_threadsafe(forward_on_main_loop(), self.main_loop)
                await asyncio.wrap_future(future)
            except Exception:
                log.exception("Soroush Plus update handling failed")
            finally:
                if staged_media is not None:
                    try:
                        Path(staged_media).unlink(missing_ok=True)
                        Path(staged_media).parent.rmdir()
                    except OSError:
                        pass

        # run_until_disconnected is the documented lifecycle entry point.
        await asyncio.to_thread(self.client.run_until_disconnected)

    async def close(self):
        if self.client and self.splus_loop:
            try:
                future = asyncio.run_coroutine_threadsafe(self.client.disconnect(), self.splus_loop)
                await asyncio.wrap_future(future)
            except Exception:
                log.exception("Soroush Plus disconnect failed")

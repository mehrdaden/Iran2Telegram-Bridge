import asyncio
import logging
import re
import shutil
from pathlib import Path
from bridge.safeio import safe_filename
from bridge.telegram import _truncate_utf16

log = logging.getLogger(__name__)


class Router:
    def __init__(self, store, sink, work_dir: Path, cfg):
        self.store, self.sink, self.work_dir, self.cfg = store, sink, Path(work_dir), cfg
        self.paused = asyncio.Event()
        self.paused.set()
        self.work_dir.mkdir(parents=True, exist_ok=True)

    async def forward(self, msg, downloader=None):
        await self.paused.wait()
        key = msg.key
        if not await self.store.claim(key, msg.platform):
            return False
        work = self.work_dir / re.sub(r'[^a-zA-Z0-9_-]', '_', key)[:120]
        work.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            header = (f'📨 {msg.platform.upper()} | {msg.chat_title or msg.chat_id}\n'
                      f'👤 {msg.sender or "نامشخص"}\n🆔 {msg.chat_id} / {msg.message_id}')
            body = (msg.text or msg.caption or '').strip()
            if msg.media_id and downloader:
                path = Path(await downloader(msg, work))
                if not path.is_file():
                    raise FileNotFoundError('Media downloader returned no file')
                caption = f'{header}\n\n{body}'.strip()
                # Keep Telegram caption within the strictest common caption limit.
                short_caption = _truncate_utf16(caption, 900)
                await self.sink.send_file(path, short_caption, msg.media_kind or 'document')
                if len(short_caption) < len(caption):
                    remainder = caption[len(short_caption):].lstrip()
                    if remainder:
                        await self.sink.send_text(remainder)
            else:
                if msg.media_id:
                    body = (body + '\n\n[رسانه در این اتصال قابل دریافت نیست]').strip()
                await self.sink.send_text(f'{header}\n\n{body}'.strip())
            await self.store.finish(key)
            return True
        except Exception as exc:
            await self.store.fail(key, f'{type(exc).__name__}: {exc}')
            log.exception('Forward failed for %s', key)
            raise
        finally:
            # Handles nested staging directories and partial downloads safely.
            shutil.rmtree(work, ignore_errors=True)

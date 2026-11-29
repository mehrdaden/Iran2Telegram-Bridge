import asyncio
import logging
import time

log = logging.getLogger('admin')


class AdminBot:
    def __init__(self, cfg, sink, store, router):
        self.cfg, self.sink, self.store, self.router = cfg, sink, store, router
        self.offset = 0
        self.last_cmd = {}
        self.started = time.monotonic()

    async def _reply(self, chat_id, text):
        # Admin replies always go to the originating private chat, never to the fixed bridge target.
        await self.sink.send_admin_text(chat_id, text)

    async def run(self):
        s = await self.sink.client()
        while True:
            try:
                async with s.post(f'{self.sink.base}/getUpdates', json={
                    'offset': self.offset, 'timeout': 25,
                    'allowed_updates': ['message']}) as r:
                    data = await r.json(content_type=None)
                if not data.get('ok'):
                    await asyncio.sleep(3)
                    continue
                for upd in data.get('result', []):
                    self.offset = max(self.offset, int(upd['update_id']) + 1)
                    msg = upd.get('message') or {}
                    sender = (msg.get('from') or {}).get('id')
                    chat_id = (msg.get('chat') or {}).get('id')
                    if sender is None or chat_id is None or int(sender) not in self.cfg.admin_ids:
                        continue
                    if (msg.get('chat') or {}).get('type') != 'private':
                        continue
                    raw = (msg.get('text') or '').strip()
                    if not raw.startswith('/'):
                        continue
                    uid = int(sender)
                    now = time.monotonic()
                    if now - self.last_cmd.get(uid, 0) < 1.5:
                        await self._reply(chat_id, '⏳  کمی صبر کن…')
                        continue
                    self.last_cmd[uid] = now
                    cmd = raw.split()[0].split('@', 1)[0].lower()
                    if cmd in ('/start', '/help'):
                        await self._reply(chat_id,
                        '<b>Iran2Telegram</b>\n'
                        'پیام را از بله، روبیکا، ایتا، سروش‌پلاس و آیگپ به تلگرام می‌آورد.\n'
                        '──────────────\n'
                        '<b>دستورها</b>\n'
                        '/status   وضعیت سرویس\n'
                        '/stats    آمار ارسال\n'
                        '/pause    توقف انتقال\n'
                        '/resume   ادامه انتقال')
                    elif cmd in ('/status', '/stats'):
                        stats = await self.store.stats()
                        uptime = int(time.monotonic() - self.started)
                        h, rem = divmod(uptime, 3600); m, sec = divmod(rem, 60)
                        state = 'فعال' if self.router.paused.is_set() else 'متوقف'
                        await self._reply(chat_id,
                            f'<b>وضعیت سرویس</b>\n'
                            f'──────────────\n'
                            f'وضعیت          {state}\n'
                            f'ارسال موفق     {stats["sent"]}\n'
                            f'ناموفق         {stats["failed"]}\n'
                            f'در حال پردازش  {stats["processing"]}\n'
                            f'کل             {stats["total"]}\n'
                            f'زمان فعالیت    {h:02d}:{m:02d}:{sec:02d}')
                    elif cmd == '/pause':
                        self.router.paused.clear()
                        await self._reply(chat_id, '⏸ انتقال متوقف شد.')
                    elif cmd == '/resume':
                        self.router.paused.set()
                        await self._reply(chat_id, '▶️ انتقال ادامه یافت.')
                    else:
                        await self._reply(chat_id, 'دستور ناشناخته است. /help')
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning('Admin polling error: %s', type(exc).__name__)
                await asyncio.sleep(3)


class AdminUser:
    """Private-message admin commands for Telegram user-account mode."""
    def __init__(self, cfg, sink, store, router):
        self.cfg, self.sink, self.store, self.router = cfg, sink, store, router
        self.started = time.monotonic()
        self.handler = None
        self.stop_event = asyncio.Event()
        self.last_cmd = {}

    async def run(self):
        from telethon import events
        client = self.sink._client

        async def handler(event):
            try:
                if not event.is_private or event.sender_id not in self.cfg.admin_ids:
                    return
                raw = (event.raw_text or '').strip()
                if not raw.startswith('/'):
                    return
                now = time.monotonic()
                if now - self.last_cmd.get(event.sender_id, 0) < 1.5:
                    await event.reply('⏳  کمی صبر کن…')
                    return
                self.last_cmd[event.sender_id] = now
                cmd = raw.split()[0].split('@', 1)[0].lower()
                if cmd in ('/start', '/help'):
                    response = (
                        '<b>Iran2Telegram</b>\n'
                        'پیام را از بله، روبیکا، ایتا، سروش‌پلاس و آیگپ به تلگرام می‌آورد.\n'
                        '──────────────\n'
                        '<b>دستورها</b>\n'
                        '/status   وضعیت سرویس\n'
                        '/stats    آمار ارسال\n'
                        '/pause    توقف انتقال\n'
                        '/resume   ادامه انتقال'
                    )
                elif cmd in ('/status', '/stats'):
                    stats = await self.store.stats()
                    uptime = int(time.monotonic() - self.started)
                    h, rem = divmod(uptime, 3600); m, sec = divmod(rem, 60)
                    state = 'فعال' if self.router.paused.is_set() else 'متوقف'
                    response = (
                        f'<b>وضعیت سرویس</b>\n'
                        f'──────────────\n'
                        f'وضعیت          {state}\n'
                        f'ارسال موفق     {stats["sent"]}\n'
                        f'ناموفق         {stats["failed"]}\n'
                        f'در حال پردازش  {stats["processing"]}\n'
                        f'کل             {stats["total"]}\n'
                        f'زمان فعالیت    {h:02d}:{m:02d}:{sec:02d}'
                    )
                elif cmd == '/pause':
                    self.router.paused.clear(); response = '⏸  انتقال متوقف شد.'
                elif cmd == '/resume':
                    self.router.paused.set(); response = '▶️  انتقال ادامه یافت.'
                else:
                    response = 'دستور ناشناخته است.\n/help را بزن.'
                await event.reply(response, parse_mode="html")
            except Exception:
                log.exception('User-mode admin command failed')

        self.handler = handler
        client.add_event_handler(handler, events.NewMessage(incoming=True))
        await self.stop_event.wait()

    async def close(self):
        self.stop_event.set()
        if self.handler and self.sink._client:
            try:
                self.sink._client.remove_event_handler(self.handler)
            except Exception:
                log.exception('Could not remove user-mode admin handler')

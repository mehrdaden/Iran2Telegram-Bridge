"""Experimental iGap Bot API adapter built on the published igap-bot package.

The package documents async on_message callbacks and room_id. We intentionally
forward only fields that can be read without guessing undocumented media APIs.
"""
from __future__ import annotations
import asyncio
import logging
import threading
from bridge.models import Incoming

log = logging.getLogger(__name__)


def _value(obj, *names):
    for name in names:
        if isinstance(obj, dict) and name in obj and obj[name] is not None:
            return obj[name]
        value = getattr(obj, name, None)
        if value is not None:
            return value
    return None


class IGapSource:
    name = 'igap'

    def __init__(self, cfg, store, router):
        self.cfg, self.store, self.router = cfg, store, router
        self.token = cfg.igap_token
        self.allowed = cfg.igap_allowed
        self.bot = None
        self.thread = None
        self.thread_error = None
        self.stop_event = asyncio.Event()
        self.loop = None

    async def run(self):
        try:
            from igap_bot.bot import BotClient
        except ImportError as exc:
            raise RuntimeError('IGAP_BOT_TOKEN configured but igap-bot dependency is unavailable') from exc
        self.loop = asyncio.get_running_loop()
        self.bot = BotClient(self.token)

        @self.bot.on_message()
        async def on_message(message):
            try:
                room_id = _value(message, 'room_id', 'roomId')
                room_message = _value(message, 'room_message', 'roomMessage')
                msg_id = _value(message, 'message_id', 'messageId', 'id') or _value(room_message, 'message_id', 'messageId', 'id')
                if room_id is None or msg_id is None:
                    log.warning('iGap update ignored: room/message ID missing in library payload')
                    return
                room_id = str(room_id)
                if '*' not in self.allowed and room_id not in self.allowed:
                    return
                text = _value(message, 'text', 'message_text') or _value(room_message, 'text', 'message_text') or ''
                sender_obj = _value(message, 'sender', 'user') or _value(room_message, 'sender', 'user')
                sender = _value(sender_obj, 'name', 'display_name', 'username', 'phone') or ''
                title = _value(message, 'room_title', 'room_name') or _value(room_message, 'room_title', 'room_name') or 'گفتگوی آیگپ'
                incoming = Incoming('igap', room_id, str(msg_id), str(sender), str(title), str(text), raw=None)
                await self.router.forward(incoming, None)
            except Exception:
                log.exception('iGap message handler failed')

        # The published package exposes a synchronous run() entry point. A daemon
        # thread prevents a broken third-party client from blocking process exit.
        def runner():
            try:
                self.bot.run()
            except BaseException as exc:
                self.thread_error = exc

        self.thread = threading.Thread(target=runner, name='igap-client', daemon=True)
        self.thread.start()
        while not self.stop_event.is_set():
            if not self.thread.is_alive():
                if self.thread_error:
                    raise RuntimeError('iGap client stopped with an error') from self.thread_error
                raise RuntimeError('iGap client stopped unexpectedly')
            await asyncio.sleep(0.5)

    async def close(self):
        self.stop_event.set()
        if self.bot:
            for method in ('stop', 'close', 'disconnect'):
                fn = getattr(self.bot, method, None)
                if callable(fn):
                    try:
                        result = fn()
                        if asyncio.iscoroutine(result):
                            await result
                    except Exception:
                        log.exception('iGap client shutdown failed')
                    break
        if self.thread and self.thread.is_alive():
            await asyncio.to_thread(self.thread.join, 3)

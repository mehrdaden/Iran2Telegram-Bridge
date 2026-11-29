import asyncio, logging, random
import aiohttp

log = logging.getLogger(__name__)

class PollingSource:
    name = "source"
    def __init__(self, cfg, store, router):
        self.cfg, self.store, self.router = cfg, store, router
        self.session = None
        self.stop_event = asyncio.Event()

    async def client(self):
        if self.session is None or self.session.closed:
            timeout = aiohttp.ClientTimeout(total=70, sock_connect=20)
            self.session = aiohttp.ClientSession(timeout=timeout)
        return self.session

    async def post_json(self, url, payload):
        s = await self.client()
        async with s.post(url, json=payload) as r:
            data = await r.json(content_type=None)
            if r.status >= 400:
                raise RuntimeError(f"{self.name} HTTP {r.status}")
            return data

    async def run(self):
        delay = self.cfg.poll_interval
        while not self.stop_event.is_set():
            try:
                await self.poll_once()
                delay = self.cfg.poll_interval
                await asyncio.sleep(self.cfg.poll_interval)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.warning("%s polling error: %s", self.name, type(exc).__name__)
                await asyncio.sleep(min(delay, 60) + random.random())
                delay = min(delay * 2, 60)

    async def poll_once(self):
        raise NotImplementedError

    async def close(self):
        self.stop_event.set()
        if self.session and not self.session.closed:
            await self.session.close()

from __future__ import annotations
import asyncio
import logging
import os
import signal
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

from bridge.config import Config
from bridge.store import Store
from bridge.telegram import TelegramSink
from bridge.router import Router
from bridge.sources.bale import BaleSource
from bridge.sources.rubika import RubikaSource
from bridge.sources.eitaa import EitaaSource
from bridge.sources.splus import SplusSource
from bridge.sources.igap import IGapSource
from bridge.admin import AdminBot, AdminUser

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO").upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("iran2telegram")


async def main():
    cfg = Config.from_env()
    cfg.validate()
    Path(cfg.data_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.work_dir).mkdir(parents=True, exist_ok=True)

    tasks = []
    sources = []

    # Validate source selection before opening external clients.
    has_source = bool(cfg.bale_token or cfg.rubika_token or
                      (cfg.eitaa_token and cfg.eitaa_unverified) or
                      cfg.splus_enabled or cfg.igap_enabled)
    if not has_source:
        raise SystemExit(
            "No supported source configured. Set at least one source token (Bale, Rubika, Eitaa, Soroush Plus or iGap)."
        )

    store = Store(Path(cfg.data_dir) / "bridge.sqlite3")
    await store.open()
    sink = TelegramSink(cfg)
    try:
        await sink.start()
        router = Router(store, sink, Path(cfg.work_dir), cfg)
        # Rebuild sources with the fully initialized router.
        sources = []
        if cfg.bale_token: sources.append(BaleSource(cfg, store, router))
        if cfg.rubika_token: sources.append(RubikaSource(cfg, store, router))
        if cfg.eitaa_token and cfg.eitaa_unverified: sources.append(EitaaSource(cfg, store, router))
        if cfg.splus_enabled: sources.append(SplusSource(cfg, store, router))
        if cfg.igap_enabled: sources.append(IGapSource(cfg, store, router))
        me = await sink.get_me()
        log.info(
            "Telegram destination ready (%s mode): %s",
            cfg.telegram_mode,
            me.get("username") or me.get("id"),
        )
        for src in sources:
            tasks.append(asyncio.create_task(src.run(), name=f"source-{src.name}"))
        # Admin bot only works meaningfully in bot mode (getUpdates on same token).
        # In user mode we still start a minimal admin over the same Telethon client later if needed.
        if cfg.telegram_mode == "bot":
            admin = AdminBot(cfg, sink, store, router)
            tasks.append(asyncio.create_task(admin.run(), name="telegram-admin"))
        else:
            admin = AdminUser(cfg, sink, store, router)
            tasks.append(asyncio.create_task(admin.run(), name="telegram-user-admin"))

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop.set)
            except NotImplementedError:
                pass
        stop_task = asyncio.create_task(stop.wait(), name="shutdown-signal")
        done, pending = await asyncio.wait(
            tasks + [stop_task], return_when=asyncio.FIRST_COMPLETED
        )
        if stop_task not in done:
            for finished in done:
                if finished is not stop_task:
                    exc = finished.exception()
                    if exc:
                        raise exc
                    raise RuntimeError(
                        f"Background task {finished.get_name()} stopped unexpectedly"
                    )
        stop_task.cancel()
    finally:
        for src in sources:
            await src.close()
        if 'admin' in locals():
            await admin.close()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await sink.close()
        await store.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass

import asyncio
from pathlib import Path
from types import SimpleNamespace
from bridge.models import Incoming
from bridge.router import Router
from bridge.store import Store


class FakeSink:
    def __init__(self):
        self.texts = []
        self.files = []
    async def send_text(self, text):
        self.texts.append(text)
    async def send_file(self, path, caption, kind):
        self.files.append((Path(path).read_bytes(), caption, kind))


def test_router_forwards_once_and_cleans_temp(tmp_path):
    async def run():
        store = Store(tmp_path / 'db.sqlite3')
        await store.open()
        sink = FakeSink()
        cfg = SimpleNamespace()
        work = tmp_path / 'work'
        router = Router(store, sink, work, cfg)
        msg = Incoming('bale', 'room', '1', 'Ali', 'Test', text='hello')
        assert await router.forward(msg)
        assert not await router.forward(msg)
        assert len(sink.texts) == 1 and 'hello' in sink.texts[0]
        assert list(work.iterdir()) == []
        assert (await store.stats())['sent'] == 1
        await store.close()
    asyncio.run(run())


def test_router_forwards_media_and_cleans_partial_directory(tmp_path):
    async def run():
        store = Store(tmp_path / 'db.sqlite3')
        await store.open()
        sink = FakeSink()
        router = Router(store, sink, tmp_path / 'work', SimpleNamespace())
        msg = Incoming('bale', 'room', '2', 'Ali', 'Test', caption='caption',
                       media_kind='document', media_id='f1', file_name='a.txt')
        async def downloader(_msg, work):
            p = work / 'file.txt'
            p.write_text('payload')
            return p
        assert await router.forward(msg, downloader)
        assert sink.files[0][0] == b'payload'
        assert sink.files[0][2] == 'document'
        assert list((tmp_path / 'work').iterdir()) == []
        await store.close()
    asyncio.run(run())

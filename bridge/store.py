import asyncio
import sqlite3
from pathlib import Path


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.db = None
        self.lock = asyncio.Lock()

    async def open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('PRAGMA busy_timeout=30000')
        self.db.execute('''CREATE TABLE IF NOT EXISTS forwarded(
            message_key TEXT PRIMARY KEY, platform TEXT NOT NULL, state TEXT NOT NULL,
            error TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
        self.db.execute('''CREATE TABLE IF NOT EXISTS cursors(source TEXT PRIMARY KEY, cursor TEXT NOT NULL)''')
        self.db.commit()

    async def claim(self, key: str, platform: str) -> bool:
        async with self.lock:
            cur = self.db.execute('''INSERT INTO forwarded(message_key,platform,state)
                VALUES(?,?,'processing') ON CONFLICT(message_key) DO UPDATE SET
                state='processing', error=NULL, updated_at=CURRENT_TIMESTAMP
                WHERE forwarded.state='failed' OR
                (forwarded.state='processing' AND forwarded.updated_at < datetime('now','-30 minutes'))''',
                (key, platform))
            self.db.commit()
            return cur.rowcount == 1

    async def finish(self, key: str):
        async with self.lock:
            self.db.execute("UPDATE forwarded SET state='sent',error=NULL,updated_at=CURRENT_TIMESTAMP WHERE message_key=?", (key,))
            self.db.commit()

    async def fail(self, key: str, error: str):
        async with self.lock:
            self.db.execute("UPDATE forwarded SET state='failed',error=?,updated_at=CURRENT_TIMESTAMP WHERE message_key=?", (error[:1000], key))
            self.db.commit()

    async def get_cursor(self, source: str) -> str:
        async with self.lock:
            row = self.db.execute('SELECT cursor FROM cursors WHERE source=?', (source,)).fetchone()
            return row[0] if row else ''

    async def set_cursor(self, source: str, cursor: str):
        async with self.lock:
            self.db.execute('''INSERT INTO cursors(source,cursor) VALUES(?,?)
                ON CONFLICT(source) DO UPDATE SET cursor=excluded.cursor''', (source, str(cursor)))
            self.db.commit()

    async def stats(self):
        async with self.lock:
            rows = self.db.execute('SELECT state,COUNT(*) FROM forwarded GROUP BY state').fetchall()
            result = {'sent': 0, 'failed': 0, 'processing': 0, 'total': 0}
            for state, count in rows:
                result[state] = count
                result['total'] += count
            return result

    async def close(self):
        if self.db:
            self.db.close()
            self.db = None

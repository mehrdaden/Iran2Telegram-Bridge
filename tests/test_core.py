import asyncio
from pathlib import Path
from bridge.sources.bale import normalize_bale
from bridge.sources.rubika import normalize_rubika
from bridge.store import Store
from bridge.safeio import safe_filename
from bridge.telegram import _split_telegram_text, _truncate_utf16


def test_normalize_bale_text_and_photo():
    m = normalize_bale({
        'message_id': 3, 'chat': {'id': 7, 'title': 'x'},
        'from': {'first_name': 'Ali'}, 'text': 'hi',
        'photo': [{'file_id': 'small', 'file_size': 10}, {'file_id': 'large', 'file_size': 50}],
    })
    assert m.platform == 'bale' and m.chat_id == '7' and m.text == 'hi'
    assert m.media_id == 'large' and m.media_kind == 'photo'


def test_normalize_rubika_official_update_shape():
    update = {
        'chat_id': 'rubika-chat',
        'new_message': {'message_id': 'msg-44', 'sender_id': 'user-9', 'text': 'درود',
                        'file': {'file_id': 'file-8', 'file_name': 'x.pdf'}},
    }
    m = normalize_rubika(update['new_message'], update['chat_id'])
    assert m.chat_id == 'rubika-chat' and m.message_id == 'msg-44'
    assert m.text == 'درود' and m.media_id == 'file-8'


def test_store_dedupe_retry_cursor_and_stats(tmp_path):
    async def run():
        s = Store(tmp_path / 'x.db')
        await s.open()
        assert await s.claim('k', 'bale')
        assert not await s.claim('k', 'bale')
        await s.finish('k')
        assert not await s.claim('k', 'bale')
        await s.fail('k2', 'expected')  # unknown key is a no-op
        assert await s.claim('k2', 'bale')
        await s.fail('k2', 'temporary')
        assert await s.claim('k2', 'bale')
        await s.finish('k2')
        await s.set_cursor('bale', '12')
        assert await s.get_cursor('bale') == '12'
        stats = await s.stats()
        assert stats == {'sent': 2, 'failed': 0, 'processing': 0, 'total': 2}
        await s.close()
    asyncio.run(run())


def test_safe_filename_blocks_path_traversal():
    assert safe_filename('../../../../etc/passwd') == 'passwd'
    assert '/' not in safe_filename('..\\..\\evil.exe')


def test_telegram_text_split_uses_utf16_units():
    text = 'a' * 3899 + '😀' + 'b'
    chunks = _split_telegram_text(text, 3900)
    assert len(chunks) == 2
    assert len(chunks[0].encode('utf-16-le')) // 2 <= 3900
    assert _truncate_utf16('a' * 899 + '😀', 900) == 'a' * 899


def test_config_rejects_empty_allowlist(monkeypatch):
    from bridge.config import Config
    monkeypatch.setenv('TELEGRAM_MODE', 'bot')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', '123:abc')
    monkeypatch.setenv('TELEGRAM_TARGET_CHAT_ID', '123')
    monkeypatch.setenv('BALE_BOT_TOKEN', 'bale-token')
    monkeypatch.delenv('BALE_ALLOWED_CHATS', raising=False)
    cfg = Config.from_env()
    try:
        cfg.validate()
    except ValueError as exc:
        assert 'BALE_ALLOWED_CHATS' in str(exc)
    else:
        raise AssertionError('empty allowlist should be rejected')


def test_config_accepts_bot_mode_defaults(monkeypatch):
    from bridge.config import Config
    for k in ('BALE_BOT_TOKEN', 'RUBIKA_BOT_TOKEN', 'EITAA_BOT_TOKEN', 'IGAP_BOT_TOKEN'):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv('TELEGRAM_MODE', 'bot')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', '123:abc')
    monkeypatch.setenv('TELEGRAM_TARGET_CHAT_ID', '123')
    monkeypatch.setenv('MAX_MEDIA_MB', '45')
    cfg = Config.from_env()
    cfg.validate()
    assert cfg.data_dir == '/opt/iran2telegram/data'
    assert cfg.work_dir == '/opt/iran2telegram/work'


def test_safe_download_rejects_non_https_before_network(tmp_path):
    from bridge.safeio import safe_download
    async def run():
        try:
            await safe_download(None, 'http://127.0.0.1/private', tmp_path / 'x', 1024)
        except ValueError as exc:
            assert 'HTTPS' in str(exc)
        else:
            raise AssertionError('non-HTTPS URL should be rejected')
    asyncio.run(run())


def test_igap_payload_field_extraction():
    from bridge.sources.igap import _value
    obj = {'room_id': 'room-1', 'room_message': {'messageId': 'm-1', 'text': 'hello'}}
    nested = _value(obj, 'room_message')
    assert _value(obj, 'room_id') == 'room-1'
    assert _value(nested, 'message_id', 'messageId') == 'm-1'
    assert _value(nested, 'text') == 'hello'

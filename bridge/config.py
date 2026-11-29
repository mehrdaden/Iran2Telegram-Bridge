from dataclasses import dataclass
import os
from pathlib import Path


def _csv(name: str) -> set[str]:
    return {x.strip() for x in os.getenv(name, '').split(',') if x.strip()}


def _bool(name: str, default: str = '0') -> bool:
    return os.getenv(name, default).strip().lower() in {'1', 'true', 'yes', 'on'}


@dataclass
class Config:
    telegram_mode: str
    telegram_token: str
    telegram_target: str
    api_id: int
    api_hash: str
    telegram_session: str
    telegram_peer: str
    admin_ids: set[int]
    data_dir: str
    work_dir: str
    max_media_bytes: int
    poll_interval: float
    bale_token: str
    bale_allowed: set[str]
    rubika_token: str
    rubika_allowed: set[str]
    eitaa_token: str
    eitaa_allowed: set[str]
    eitaa_unverified: bool
    splus_enabled: bool
    splus_session: str
    splus_allowed: set[str]
    igap_enabled: bool
    igap_token: str
    igap_allowed: set[str]

    @classmethod
    def from_env(cls):
        mode = (os.getenv('TELEGRAM_MODE', 'bot') or 'bot').strip().lower()
        if mode not in ('bot', 'user'):
            raise ValueError('TELEGRAM_MODE must be bot or user')
        try:
            api_id = int(os.getenv('API_ID', '0') or 0)
            max_mb = int(os.getenv('MAX_MEDIA_MB', '45' if mode == 'bot' else '1900'))
            poll = float(os.getenv('POLL_INTERVAL', '3'))
        except ValueError as exc:
            raise ValueError('API_ID, MAX_MEDIA_MB and POLL_INTERVAL must be numeric') from exc
        return cls(
            telegram_mode=mode,
            telegram_token=os.getenv('TELEGRAM_BOT_TOKEN', '').strip(),
            telegram_target=os.getenv('TELEGRAM_TARGET_CHAT_ID', '').strip(),
            api_id=api_id,
            api_hash=os.getenv('API_HASH', '').strip(),
            telegram_session=os.getenv('TELEGRAM_SESSION', '/opt/iran2telegram/data/tg_user').strip(),
            telegram_peer=os.getenv('TELEGRAM_PEER', 'me').strip() or 'me',
            admin_ids={int(x) for x in _csv('ADMIN_IDS') if x.isdigit()},
            data_dir=os.getenv('DATA_DIR', '/opt/iran2telegram/data').strip(),
            work_dir=os.getenv('WORK_DIR', '/opt/iran2telegram/work').strip(),
            max_media_bytes=max_mb * 1024 * 1024,
            poll_interval=poll,
            bale_token=os.getenv('BALE_BOT_TOKEN', '').strip(),
            bale_allowed=_csv('BALE_ALLOWED_CHATS'),
            rubika_token=os.getenv('RUBIKA_BOT_TOKEN', '').strip(),
            rubika_allowed=_csv('RUBIKA_ALLOWED_CHATS'),
            eitaa_token=os.getenv('EITAA_BOT_TOKEN', '').strip(),
            eitaa_allowed=_csv('EITAA_ALLOWED_CHATS'),
            eitaa_unverified=_bool('EITAA_ENABLE_UNVERIFIED_GETUPDATES'),
            splus_enabled=_bool('SPLUS_ENABLED'),
            splus_session=os.getenv('SPLUS_SESSION', '/opt/iran2telegram/data/splus-session').strip(),
            splus_allowed=_csv('SPLUS_ALLOWED_CHATS'),
            igap_enabled=bool(os.getenv('IGAP_BOT_TOKEN', '').strip()),
            igap_token=os.getenv('IGAP_BOT_TOKEN', '').strip(),
            igap_allowed=_csv('IGAP_ALLOWED_ROOMS'),
        )

    def validate(self):
        if self.telegram_mode == 'bot':
            if not self.telegram_token or not self.telegram_target:
                raise ValueError('TELEGRAM_MODE=bot needs TELEGRAM_BOT_TOKEN and TELEGRAM_TARGET_CHAT_ID')
            if ':' not in self.telegram_token or len(self.telegram_token) > 256:
                raise ValueError('TELEGRAM_BOT_TOKEN format looks invalid')
            if len(self.telegram_target) > 128:
                raise ValueError('TELEGRAM_TARGET_CHAT_ID is too long')
            if self.max_media_bytes > 49 * 1024 * 1024:
                raise ValueError('Bot mode MAX_MEDIA_MB must be <=49; use user mode for larger files')
        else:
            if self.api_id <= 0 or not self.api_hash:
                raise ValueError('TELEGRAM_MODE=user needs API_ID and API_HASH from my.telegram.org')
            if self.max_media_bytes > 1900 * 1024 * 1024:
                raise ValueError('MAX_MEDIA_MB must be <=1900 in user mode')
        if self.poll_interval < 1 or self.poll_interval > 60:
            raise ValueError('POLL_INTERVAL must be between 1 and 60 seconds')
        if self.max_media_bytes <= 0:
            raise ValueError('MAX_MEDIA_MB must be positive')
        if self.splus_enabled and not self.splus_allowed:
            raise ValueError('SPLUS_ENABLED requires SPLUS_ALLOWED_CHATS; use * only if you accept all chats')
        for name, token, allowed in (
            ('BALE', self.bale_token, self.bale_allowed),
            ('RUBIKA', self.rubika_token, self.rubika_allowed),
            ('EITAA', self.eitaa_token if self.eitaa_unverified else '', self.eitaa_allowed),
        ):
            if token and not allowed:
                raise ValueError(f'{name}_ALLOWED_CHATS is empty. Add chat IDs or * to explicitly allow all chats')
        if self.igap_enabled and not self.igap_allowed:
            raise ValueError('IGAP_ALLOWED_ROOMS is empty; add room IDs or * to explicitly allow all rooms')

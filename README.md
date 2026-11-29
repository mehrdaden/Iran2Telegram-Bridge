# Iran2Telegram Bridge 2.3.3

English: one-way bridge from Iranian messengers into Telegram. Bale and Rubika use their bot APIs. Eitaa, Soroush Plus, and iGap adapters are experimental.

فارسی: پل یک‌طرفه از پیام‌رسان‌های ایرانی به تلگرام. جزئیات: [README-FA.md](README-FA.md)

## Install

```bash
sudo bash install.sh
sudo nano /opt/iran2telegram/app/.env
sudo systemctl enable --now iran2telegram
```

Only runtime files are copied to `/opt` (`main.py`, `login_telegram_user.py`, `bridge/`). Tests and git metadata stay out of the server install.

## What breaks on a small server

- Minimal images omit `python3-venv`. The installer adds it.
- PyPI blocked: the installer retries three times. Rerun with `sudo PIP_INDEX_URL=<mirror> bash install.sh`. A failed pip run does not replace the previous service.
- Python 3.10+ is enough. This project does not add the Deadsnakes PPA.
- No inbound port. Outbound HTTPS to Telegram and the source APIs is required.
- Same bot token as T2IA: Telegram gives each update to only one client. Use a separate bot. The installer warns when the tokens match.
- systemd allows writes only in `/opt/iran2telegram/data` and `/opt/iran2telegram/work`.

| Item | Value |
|---|---|
| Path | `/opt/iran2telegram` |
| User | `iran2telegram` |
| Unit | `iran2telegram.service` |
| Settings | `/opt/iran2telegram/app/.env` |

Installing both projects on one machine is supported. Directories, users, virtualenvs, and systemd units are separate. Both installers wait on the apt lock.

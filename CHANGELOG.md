# Changelog

## 2.3.3
- Align release metadata and documentation with the packaged version.
- Remove Python bytecode/cache artifacts from the release archive.
- Add repeatable CI checks for unit tests and installer shell syntax.


## 2.3.2
- The installer copies runtime files only, not tests or caches
- pip retries three times and leaves the old service in place if it fails
- Waits for the apt lock so a parallel install does not collide
- Warns when the bot token is shared with T2IA
- Clearer admin command text

## 2.3.1
- بهبود ظاهر پیام‌های مدیریتی (Admin)
- چیدمان منظم‌تر دستورات و وضعیت سرویس
- پشتیبانی HTML در پاسخ‌های ادمین


## 2.3.0
- Fixed systemd path mismatch: default DATA_DIR/WORK_DIR now match writable systemd paths.
- Changed fresh-install default to Telegram Bot Mode; user mode remains opt-in.
- Added iGap Bot API text adapter using third-party `igap-bot` package.
- Fixed admin replies to target the requesting admin's private chat.
- Fixed statistics aggregation and UTF-16-safe Telegram message splitting.
- Added explicit validation for source allowlists, file limits and polling settings.
- Added DNS pinning to media downloads to reduce DNS-rebinding/SSRF risk.
- Hardened temporary-file cleanup and Soroush Plus media staging cleanup.
- Updated installer to accept Python 3.10+ (Ubuntu 22.04 default Python).
- Documented experimental/unsupported media limitations honestly.

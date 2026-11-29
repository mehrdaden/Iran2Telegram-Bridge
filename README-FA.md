# Iran2Telegram Bridge 2.3.3

پل یک‌طرفه برای دریافت پیام از پیام‌رسان‌های ایرانی و ارسال آن به مقصد تلگرام.

## وضعیت پشتیبانی

| پیام‌رسان مبدأ | روش اتصال | وضعیت و محدودیت |
|---|---|---|
| بله | Bot API رسمی (`getUpdates`) | متن و رسانه‌های مستندشده؛ دانلود رسانه حداکثر ۲۰ مگابایت طبق محدودیت API بله |
| روبیکا | Bot API رسمی (`getUpdates`) | متن و فایل‌هایی که API در ساختار پیام ارائه کند؛ محدودیت واقعی تابع API روبیکا |
| آیگپ | کتابخانه ثالث `igap-bot` با Bot API | آداپتور دریافت متن؛ رسانه در این نسخه تضمین نشده و باید روی ربات/گروه واقعی اعتبارسنجی شود |
| سروش‌پلاس | کتابخانه ثالث SplusPy و نشست کاربری | آزمایشی؛ نیازمند نصب اختیاری و نشست مجاز؛ وابسته به تغییرات کتابخانه/سرویس |
| ایتا | نمونه `getUpdates` در EitaaYar | آزمایشی و تأییدنشده؛ فقط متن؛ API ورودی رسمی و پایدار از مستندات اولیه قابل اثبات نیست |

**نکته مهم:** این نسخه نسبت به ۲.۲ بازبینی و اصلاح شده، اما هیچ‌کس بدون دسترسی به توکن‌ها و حساب‌های واقعی شما نمی‌تواند سازگاری زنده همه پیام‌رسان‌ها را تضمین کند. کتابخانه iGap و Soroush Plus ثالث‌اند. اتصال ایتا نیز آزمایشی است. قابلیت رسانه فقط جایی فعال است که آداپتور واقعاً بتواند فایل را دریافت کند.

## معماری و طرز کار

1. هر آداپتور پیام جدید را از سرویس مبدأ دریافت می‌کند.
2. شناسه پیام، شناسه اتاق، فرستنده، متن و اطلاعات رسانه به مدل داخلی مشترک تبدیل می‌شود.
3. فهرست مجاز اتاق‌ها/گفتگوها بررسی می‌شود؛ تا وقتی شناسه‌ای در Allowlist نباشد، پیام آن گفتگو منتقل نمی‌شود.
4. SQLite با WAL و `synchronous=FULL` شناسه پیام و وضعیت پردازش را نگه می‌دارد تا پیام تکراری دوباره ارسال نشود.
5. رسانه در پوشه موقت اختصاصی دریافت و سپس به تلگرام ارسال می‌شود.
6. پس از ارسال موفق، وضعیت پیام `sent` ثبت و فایل موقت پاک می‌شود. پس از خطا، وضعیت `failed` ثبت و در poll بعدی قابل تلاش مجدد است.

ارسال شبکه‌ای و ثبت SQLite یک تراکنش اتمیک مشترک نیست؛ بنابراین اگر فرایند دقیقاً بعد از ارسال موفق و قبل از ثبت `sent` خاموش شود، احتمال ارسال دوباره در راه‌اندازی بعدی صفر نیست. این محدودیت ذاتی انتقال بین دو سرویس مستقل است و در مستندات پنهان نشده است.

## پیش‌نیاز

- Ubuntu 22.04 یا 24.04
- Python 3.10 یا بالاتر
- دسترسی root برای نصب سرویس systemd
- یک ربات تلگرام برای حالت Bot؛ یا API ID/Hash و نشست مجاز برای حالت User
- توکن ربات/دسترسی لازم برای پیام‌رسان مبدأ

## نصب روی سرور

ZIP را در سرور باز کن و وارد پوشه پروژه شو. سپس:

```bash
sudo bash install.sh
```

فایل تنظیمات را باز کن:

```bash
sudo nano /opt/iran2telegram/app/.env
```

پس از تکمیل توکن‌ها و Allowlist:

```bash
sudo systemctl enable --now iran2telegram
sudo systemctl status iran2telegram --no-pager
```

مشاهده گزارش:

```bash
sudo journalctl -u iran2telegram -f
```

## تنظیم تلگرام

### روش پیشنهادی: Bot Mode

در `.env`:

```dotenv
TELEGRAM_MODE=bot
TELEGRAM_BOT_TOKEN=123456:YOUR_TOKEN
TELEGRAM_TARGET_CHAT_ID=YOUR_TARGET_CHAT_ID
ADMIN_IDS=123456789
MAX_MEDIA_MB=45
```

ربات مقصد را به چت/گروه مقصد اضافه کن و دسترسی ارسال پیام و فایل بده. برای استفاده از دستورات مدیریتی، ابتدا به ربات در گفتگوی خصوصی `/start` بفرست. فقط شناسه‌های عددی موجود در `ADMIN_IDS` اجازه اجرای دستور دارند. دستورات مدیریتی در هر دو حالت Bot و User فعال‌اند؛ در User Mode مدیر باید به‌صورت خصوصی به اکانت تلگرام پیام بدهد.

### User Mode (ارسال به Saved Messages)

در `.env`:

```dotenv
TELEGRAM_MODE=user
API_ID=YOUR_API_ID
API_HASH=YOUR_API_HASH
TELEGRAM_SESSION=/opt/iran2telegram/data/tg_user
TELEGRAM_PEER=me
MAX_MEDIA_MB=1900
```

ورود اولیه را در ترمینال سرور انجام بده:

```bash
sudo systemctl stop iran2telegram
sudo -u iran2telegram /opt/iran2telegram/app/.venv/bin/python /opt/iran2telegram/app/login_telegram_user.py
```

کد ورود و در صورت فعال بودن، رمز دومرحله‌ای را فقط در ترمینال وارد کن. فایل session مانند رمز عبور حساس است؛ آن را برای کسی نفرست و در GitHub قرار نده. سپس:

```bash
sudo systemctl start iran2telegram
```

در User Mode، `TELEGRAM_PEER=me` پیام‌ها را به Saved Messages می‌فرستد. اگر مقصد دیگری می‌خواهی، شناسه عددی یا username آن را قرار بده.

## تنظیم منابع

شناسه چت/گروه‌ها را در Allowlist قرار بده. جداکننده کاما است. مقدار `*` همه گفتگوهایی را که بات به آن‌ها دسترسی دارد مجاز می‌کند و از نظر امنیتی توصیه نمی‌شود.

```dotenv
BALE_BOT_TOKEN=
BALE_ALLOWED_CHATS=CHAT_ID_1,CHAT_ID_2

RUBIKA_BOT_TOKEN=
RUBIKA_ALLOWED_CHATS=CHAT_ID_1,CHAT_ID_2
RUBIKA_MEDIA_HOSTS=rubika.ir

IGAP_BOT_TOKEN=
IGAP_ALLOWED_ROOMS=ROOM_ID_1,ROOM_ID_2
```

### آیگپ

برای استفاده از آداپتور آیگپ، توکن ربات آیگپ را در `IGAP_BOT_TOKEN` و شناسه اتاق‌ها را در `IGAP_ALLOWED_ROOMS` وارد کن. آداپتور بر پایه کتابخانه ثالث `igap-bot` است. این نسخه فقط انتقال متن را ادعا می‌کند؛ انتقال رسانه آیگپ تا زمان مشاهده و آزمون payload واقعی، تضمین‌شده نیست.

### سروش‌پلاس (اختیاری و آزمایشی)

```dotenv
SPLUS_ENABLED=1
SPLUS_SESSION=/opt/iran2telegram/data/splus-session
SPLUS_ALLOWED_CHATS=CHAT_ID_1
```

وابستگی جداگانه:

```bash
sudo /opt/iran2telegram/app/.venv/bin/python -m pip install 'spluspy>=2.2.12,<3'
```

سپس نشست مجاز SplusPy را با روش رسمی همان کتابخانه بساز. چون این اتصال ثالث است، قبل از استفاده دائمی، با یک گفتگوی آزمایشی متن و فایل را بررسی کن.

### ایتا (اختیاری و آزمایشی)

```dotenv
EITAA_BOT_TOKEN=YOUR_EITAAYAR_TOKEN
EITAA_ALLOWED_CHATS=CHAT_ID_1
EITAA_ENABLE_UNVERIFIED_GETUPDATES=1
```

این اتصال بر اساس نمونه‌های غیررسمی `getUpdates` است و قرارداد پایدار آن از مستندات رسمی اولیه احراز نشده؛ فقط متن را منتقل می‌کند. اگر خطای API دیدی، قابلیت را خاموش کن.

## مدیریت

در گفتگوی خصوصی ربات تلگرام (Bot Mode):

- `/start` یا `/help` راهنما
- `/status` وضعیت و آمار
- `/stats` آمار تفصیلی
- `/pause` توقف موقت انتقال
- `/resume` ادامه انتقال

## به‌روزرسانی

قبل از جایگزینی نسخه، از تنظیمات و دیتابیس پشتیبان بگیر:

```bash
sudo systemctl stop iran2telegram
sudo cp -a /opt/iran2telegram/data /opt/iran2telegram/data.backup.$(date +%Y%m%d-%H%M%S)
sudo cp -a /opt/iran2telegram/app/.env /opt/iran2telegram/.env.backup.$(date +%Y%m%d-%H%M%S)
```

ZIP جدید را در مسیر دلخواه باز کن و از پوشه آن:

```bash
sudo bash install.sh
sudo systemctl enable --now iran2telegram
```

نصب‌کننده فایل `.env` موجود را حفظ می‌کند. دیتابیس و نشست‌ها در `/opt/iran2telegram/data` می‌مانند.

## عیب‌یابی سریع

```bash
sudo systemctl status iran2telegram --no-pager
sudo journalctl -u iran2telegram -n 150 --no-pager
sudo systemctl restart iran2telegram
```

- `No supported source configured`: حداقل یک توکن منبع را تنظیم کن.
- `Allowed chats is empty`: شناسه گفتگوها را در Allowlist وارد کن.
- `Telegram user session is not authorized`: ورود اولیه را با `login_telegram_user.py` انجام بده.
- `Media host is not in allowlist`: دامنه رسمی دانلود روبیکا را پس از بررسی در `RUBIKA_MEDIA_HOSTS` اضافه کن؛ از `*` استفاده نکن.
- رسانه بله بزرگ‌تر از ۲۰ مگابایت: محدودیت Bot API بله است و با افزایش MAX_MEDIA_MB دور زده نمی‌شود.

## حذف

```bash
sudo bash uninstall.sh
```

حذف‌کننده قبل از پاک کردن `/opt/iran2telegram` و همه نشست‌ها/داده‌ها تأیید می‌گیرد. برای نگهداری داده‌ها، قبل از تأیید از پوشه پشتیبان بگیر.

## مجوز و امنیت

- توکن‌ها و فایل‌های نشست را محرمانه نگه دار.
- دسترسی Allowlist را حداقلی نگه دار.
- دانلود رسانه فقط HTTPS، با محدودیت اندازه، بدون redirect و با DNS pinning انجام می‌شود.
- سرویس با کاربر غیر root اجرا می‌شود و فقط به مسیرهای data/work حق نوشتن دارد.
- هیچ‌وقت فایل `.env` یا session را در مخزن عمومی منتشر نکن.

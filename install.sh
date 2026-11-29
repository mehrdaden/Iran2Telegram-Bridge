#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[[ $EUID -eq 0 ]] || { echo "Run: sudo bash install.sh" >&2; exit 1; }
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT=/opt/iran2telegram
APP=$ROOT/app
DATA=$ROOT/data
WORK=$ROOT/work

. /etc/os-release
case "${VERSION_ID:-}" in 22.04|24.04) ;; *) echo "Ubuntu 22.04/24.04 recommended; continuing on ${PRETTY_NAME:-unknown}";; esac

export DEBIAN_FRONTEND=noninteractive
# Wait if the other project (or unattended-upgrades) holds the apt lock.
aptget() { flock -w 600 /var/lib/dpkg/lock-frontend apt-get "$@"; }
need=()
for pkg in python3 python3-venv python3-pip ca-certificates; do
  dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q 'install ok installed' || need+=("$pkg")
done
if ((${#need[@]})); then
  aptget update -y
  aptget install -y --no-install-recommends "${need[@]}"
fi
if [[ -f /etc/systemd/system/t2ia.service ]]; then
  echo "T2IA is installed separately (/opt/t2ia). This installer will not stop or edit it."
fi

PY="$(command -v python3)"
"$PY" -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'

id iran2telegram >/dev/null 2>&1 || useradd --system --create-home --home-dir "$ROOT" --shell /usr/sbin/nologin iran2telegram
install -d -o root -g iran2telegram -m 0750 "$APP"
install -d -o iran2telegram -g iran2telegram -m 0700 "$DATA" "$WORK"

if [[ -f "$APP/.env" ]]; then cp -p "$APP/.env" "$APP/.env.backup.$(date +%Y%m%d%H%M%S)"; fi

TMP="$ROOT/.venv-new-$$"
rm -rf "$TMP"
"$PY" -m venv "$TMP"
ok=0
for i in 1 2 3; do
  if "$TMP/bin/python" -m pip install --upgrade pip \
     && "$TMP/bin/python" -m pip install -r "$HERE/requirements.txt"; then
    ok=1
    break
  fi
  echo "pip failed (try $i/3). If PyPI is blocked, rerun with a mirror:"
  echo "  sudo PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple bash install.sh"
  sleep 5
done
if [[ $ok -ne 1 ]]; then
  rm -rf "$TMP"
  echo "Dependencies were not installed. The previous service was left untouched." >&2
  exit 1
fi

# Stop only this project's service. Never touch t2ia.service.
systemctl stop iran2telegram 2>/dev/null || true

# Install runtime files only. Tests, git metadata and caches stay out of /opt.
rm -rf "$APP/bridge" "$APP/tests" "$APP/__pycache__" "$APP/deploy" "$APP/.pytest_cache"
install -o root -g iran2telegram -m 0640 "$HERE/main.py" "$APP/main.py"
install -o root -g iran2telegram -m 0640 "$HERE/login_telegram_user.py" "$APP/login_telegram_user.py"
install -o root -g iran2telegram -m 0640 "$HERE/requirements.txt" "$APP/requirements.txt"
install -o root -g iran2telegram -m 0640 "$HERE/.env.example" "$APP/.env.example"
cp -a "$HERE/bridge" "$APP/bridge"
find "$APP/bridge" -type d -name '__pycache__' -prune -exec rm -rf {} +
find "$APP/bridge" -type d -exec chmod 0750 {} +
find "$APP/bridge" -type f -exec chmod 0640 {} +
chown -R root:iran2telegram "$APP/bridge" "$APP/main.py" "$APP/login_telegram_user.py" "$APP/requirements.txt" "$APP/.env.example"
rm -rf "$APP/.venv"
if ! mv "$TMP" "$APP/.venv"; then
  echo "Could not activate the new virtualenv." >&2
  exit 1
fi
chown -R root:iran2telegram "$APP/.venv"
find "$APP/.venv" -type d -exec chmod 0750 {} +
chown iran2telegram:iran2telegram "$DATA" "$WORK"
chmod 0700 "$DATA" "$WORK"

if [[ ! -f "$APP/.env" ]]; then
  install -o root -g iran2telegram -m 0640 "$APP/.env.example" "$APP/.env"
  echo "Created $APP/.env; edit it and add tokens before starting service."
fi
# Migrate the old 2.2 relative defaults to paths writable by the systemd sandbox.
sed -i \
  -e 's|^DATA_DIR=\./data$|DATA_DIR=/opt/iran2telegram/data|' \
  -e 's|^WORK_DIR=\./work$|WORK_DIR=/opt/iran2telegram/work|' \
  "$APP/.env"
chown root:iran2telegram "$APP/.env"
chmod 0640 "$APP/.env"

cat >/etc/systemd/system/iran2telegram.service <<UNIT
[Unit]
Description=Iranian Messengers to Telegram Bridge
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=iran2telegram
Group=iran2telegram
WorkingDirectory=$APP
Environment=PYTHONUNBUFFERED=1
Environment=HOME=$ROOT
ExecStart=$APP/.venv/bin/python $APP/main.py
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA $WORK
LockPersonality=true

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
if [[ -f /opt/t2ia/app/.env && -f "$APP/.env" ]]; then
  mine="$(grep -E '^TELEGRAM_BOT_TOKEN=' "$APP/.env" | head -1 | cut -d= -f2- | tr -d '[:space:]')"
  theirs="$(grep -E '^BOT_TOKEN=' /opt/t2ia/app/.env | head -1 | cut -d= -f2- | tr -d '[:space:]')"
  if [[ -n "$mine" && "$mine" == "$theirs" ]]; then
    echo "WARNING: this bot token is also used by T2IA."
    echo "Telegram delivers each update to only one getUpdates/MTProto client."
    echo "Give each project its own bot from @BotFather."
  fi
fi
echo
echo "Installation files are ready."
echo "1) Edit: sudo nano $APP/.env"
echo "2) Then run: sudo systemctl enable --now iran2telegram"

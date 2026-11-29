#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo"; exit 1; }
read -rp "Remove service and ALL /opt/iran2telegram data/sessions? [y/N] " ans
[[ "$ans" == y || "$ans" == Y ]] || exit 0
systemctl disable --now iran2telegram 2>/dev/null || true
rm -f /etc/systemd/system/iran2telegram.service
systemctl daemon-reload
rm -rf /opt/iran2telegram
id iran2telegram >/dev/null 2>&1 && userdel iran2telegram 2>/dev/null || true
echo "Iran2Telegram removed."

#!/usr/bin/env bash
# 코드를 새로 받아 반영한다:  sudo bash /opt/uca/deploy/update.sh
# 진행 중인 생성 작업은 재시작 때 '중단됨'으로 정리된다. 생성 중이 아닐 때 실행하세요.
set -euo pipefail
APP_DIR=/opt/uca
sudo -u uca git -C "$APP_DIR" pull --ff-only
sudo -u uca "$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
sudo -u uca bash "$APP_DIR/deploy/backup.sh" || echo "(백업 실패 — 반영은 계속)"   # 반영 전 DB 백업
install -m 644 "$APP_DIR/deploy/uca.service" /etc/systemd/system/uca.service
install -m 644 "$APP_DIR/deploy/uca-backup.service" /etc/systemd/system/uca-backup.service
install -m 644 "$APP_DIR/deploy/uca-backup.timer" /etc/systemd/system/uca-backup.timer
systemctl daemon-reload
systemctl enable --now uca-backup.timer >/dev/null
systemctl restart uca
echo "반영 완료."

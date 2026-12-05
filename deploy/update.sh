#!/usr/bin/env bash
# 코드를 새로 받아 반영한다:  sudo bash /opt/uca/deploy/update.sh
# 진행 중인 생성 작업은 재시작 때 '중단됨'으로 정리된다. 생성 중이 아닐 때 실행하세요.
set -euo pipefail
APP_DIR=/opt/uca
sudo -u uca git -C "$APP_DIR" pull --ff-only
sudo -u uca "$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
install -m 644 "$APP_DIR/deploy/uca.service" /etc/systemd/system/uca.service
systemctl daemon-reload
systemctl restart uca
echo "반영 완료."

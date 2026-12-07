#!/usr/bin/env bash
# GCP Compute Engine(Ubuntu 24.04)에 앱을 설치한다. 저장소를 /opt/uca에 받은 뒤 실행:
#   sudo bash /opt/uca/deploy/setup.sh 34-12-56-78.sslip.io
# 여러 번 실행해도 된다(이미 된 단계는 건너뛴다). 비밀번호·API 키는 /etc/uca.env에 직접 넣는다.
set -euo pipefail

DOMAIN="${1:?사용법: sudo bash deploy/setup.sh <도메인>  (예: 34-12-56-78.sslip.io)}"
APP_DIR=/opt/uca
APP_USER=uca
[ "$(id -u)" -eq 0 ] || { echo "sudo로 실행해 주세요."; exit 1; }
[ -f "$APP_DIR/app/main.py" ] || { echo "$APP_DIR에 저장소가 없어요. 먼저 git clone 하세요."; exit 1; }

echo "== 1/7 스왑 2GB (메모리 1GB 보완)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== 2/7 기본 패키지 (Python 3.12, git)"
apt-get update -y
apt-get install -y python3.12 python3.12-venv git curl gpg debian-keyring debian-archive-keyring apt-transport-https

echo "== 3/7 Node.js 22 + Claude Code"
if ! command -v node >/dev/null || [ "$(node -v | cut -d. -f1 | tr -d v)" -lt 20 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y nodejs
fi
command -v claude >/dev/null || npm install -g @anthropic-ai/claude-code

echo "== 4/7 앱 사용자와 파이썬 라이브러리"
id "$APP_USER" >/dev/null 2>&1 || useradd --create-home --shell /usr/sbin/nologin "$APP_USER"
mkdir -p "$APP_DIR/data" "$APP_DIR/workspace" "$APP_DIR/backups"
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
sudo -u "$APP_USER" python3.12 -m venv "$APP_DIR/.venv"
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install --quiet --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"

echo "== 5/7 환경 변수 파일 /etc/uca.env"
if [ ! -f /etc/uca.env ]; then
  install -m 600 -o root -g root "$APP_DIR/deploy/uca.env.example" /etc/uca.env
  echo "   /etc/uca.env를 만들었어요. API 키와 문 앞 비밀번호를 채워야 해요."
fi

echo "== 6/7 자동 실행 등록 (systemd)"
install -m 644 "$APP_DIR/deploy/uca.service" /etc/systemd/system/uca.service
systemctl daemon-reload
systemctl enable uca >/dev/null
install -m 644 "$APP_DIR/deploy/uca-backup.service" /etc/systemd/system/uca-backup.service   # DB 백업 (매일)
install -m 644 "$APP_DIR/deploy/uca-backup.timer" /etc/systemd/system/uca-backup.timer
systemctl daemon-reload
systemctl enable --now uca-backup.timer >/dev/null

echo "== 7/7 HTTPS (Caddy)"
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y
  apt-get install -y caddy
fi
sed "s/__DOMAIN__/$DOMAIN/" "$APP_DIR/deploy/Caddyfile" > /etc/caddy/Caddyfile
systemctl reload caddy || systemctl restart caddy

if grep -qE '^(ANTHROPIC_API_KEY|UCA_BASIC_AUTH)=$' /etc/uca.env; then
  echo
  echo "설치는 끝났어요. 남은 일:"
  echo "  1) sudo nano /etc/uca.env  → ANTHROPIC_API_KEY, UCA_BASIC_AUTH 채우기"
  echo "  2) sudo systemctl restart uca"
  echo "  3) 브라우저에서 https://$DOMAIN 접속"
else
  systemctl restart uca
  echo
  echo "완료. 브라우저에서 https://$DOMAIN 에 접속해 보세요."
fi

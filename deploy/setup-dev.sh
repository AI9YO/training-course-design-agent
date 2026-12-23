#!/usr/bin/env bash
# 데모 서버(dev 브랜치)와 자동 배포(CD) 준비. 운영(/opt/uca)이 이미 설치된 서버에서 한 번 실행한다:
#   sudo -u uca git -C /opt/uca fetch -q origin dev
#   sudo -u uca git -C /opt/uca show origin/dev:deploy/setup-dev.sh > /tmp/setup-dev.sh
#   sudo bash /tmp/setup-dev.sh dev-34-12-56-78.sslip.io      ← 데모 주소 (운영 주소 앞에 'dev-')
#
# 하는 일
#   1. /opt/uca-dev에 dev 브랜치를 받고 파이썬 라이브러리 설치
#   2. /etc/uca-dev.env (운영 설정 복사 + DB·폴더·LangSmith 프로젝트만 데모용으로)
#   3. 운영 DB를 한 번 복사해 데모 DB로 (과정·채용 시장 자료가 처음부터 보이게)
#   4. uca-dev 서비스 (포트 8766) 등록·실행, Caddy에 데모 주소 추가
#   5. 배포 전용 사용자 uca-deployer + uca-deploy 스크립트 + SSH 키 (이 키로는 배포만 가능)
#   6. GitHub Secrets에 넣을 값 3개 출력
# 여러 번 실행해도 된다. 이미 된 단계는 건너뛴다 (SSH 키는 처음 한 번만 만든다).
set -euo pipefail

DEV_DOMAIN="${1:?사용법: sudo bash setup-dev.sh <데모 주소>  (예: dev-34-12-56-78.sslip.io)}"
PROD_DIR=/opt/uca
DEV_DIR=/opt/uca-dev
APP_USER=uca
DEPLOYER=uca-deployer
[ "$(id -u)" -eq 0 ] || { echo "sudo로 실행해 주세요."; exit 1; }
[ -f "$PROD_DIR/app/main.py" ] && [ -f /etc/uca.env ] || { echo "운영($PROD_DIR, /etc/uca.env)이 먼저 설치돼 있어야 해요."; exit 1; }

echo "== 1/6 데모 코드 받기 ($DEV_DIR, dev 브랜치)"
if [ ! -d "$DEV_DIR/.git" ]; then
  url=$(sudo -u "$APP_USER" git -C "$PROD_DIR" remote get-url origin)
  mkdir -p "$DEV_DIR" && chown "$APP_USER:$APP_USER" "$DEV_DIR"
  sudo -u "$APP_USER" git clone -q --branch dev "$url" "$DEV_DIR"
fi
mkdir -p "$DEV_DIR/data" "$DEV_DIR/workspace" "$DEV_DIR/backups"
chown -R "$APP_USER:$APP_USER" "$DEV_DIR"
# 운영 venv와 같은 파이썬으로 만든다 (서버에 python3.12라는 명령이 없을 수 있다)
[ -x "$DEV_DIR/.venv/bin/python" ] || sudo -u "$APP_USER" "$PROD_DIR/.venv/bin/python" -m venv "$DEV_DIR/.venv"
sudo -u "$APP_USER" "$DEV_DIR/.venv/bin/pip" install --quiet --upgrade pip
sudo -u "$APP_USER" "$DEV_DIR/.venv/bin/pip" install --quiet -r "$DEV_DIR/requirements.txt"

echo "== 2/6 데모 환경 변수 /etc/uca-dev.env"
if [ ! -f /etc/uca-dev.env ]; then
  grep -vE '^(UCA_DB|UCA_WORKSPACE|LANGSMITH_PROJECT|UCA_MAX_CONCURRENCY|UCA_API_CONCURRENCY|UCA_EVAL_API)=' /etc/uca.env > /etc/uca-dev.env
  cat >> /etc/uca-dev.env <<EOF

# ── 데모(dev) 전용 — setup-dev.sh가 추가 ──
UCA_DB=$DEV_DIR/data/app.db
UCA_WORKSPACE=$DEV_DIR/workspace
LANGSMITH_PROJECT=curriculum-agent-dev
# 메모리 1GB 서버에서 운영과 함께 돌므로 낮게
UCA_MAX_CONCURRENCY=1
UCA_API_CONCURRENCY=4
# 평가 API (POST /api/eval/judge) — 데모에서만
UCA_EVAL_API=1
EOF
  chmod 600 /etc/uca-dev.env
fi

echo "== 3/6 운영 DB를 데모 DB로 복사 (처음 한 번)"
if [ ! -f "$DEV_DIR/data/app.db" ] && [ -f "$PROD_DIR/data/app.db" ]; then
  sudo -u "$APP_USER" "$DEV_DIR/.venv/bin/python" - "$PROD_DIR/data/app.db" "$DEV_DIR/data/app.db" <<'PY'
import sqlite3, sys
src, dst = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
with dst:
    src.backup(dst)
dst.close(); src.close()
PY
fi

echo "== 4/6 데모 서비스(포트 8766)와 HTTPS 주소"
install -m 644 "$DEV_DIR/deploy/uca-dev.service" /etc/systemd/system/uca-dev.service
systemctl daemon-reload
systemctl enable uca-dev >/dev/null
systemctl restart uca-dev
if ! grep -q "^$DEV_DOMAIN " /etc/caddy/Caddyfile; then
  # 주의: 운영 setup.sh를 다시 돌리면 Caddyfile을 새로 써서 이 블록이 사라진다. 그때는 이 스크립트를 다시 실행
  cat >> /etc/caddy/Caddyfile <<EOF

# 데모(dev 브랜치) — setup-dev.sh가 추가
$DEV_DOMAIN {
	encode gzip
	reverse_proxy 127.0.0.1:8766
}
EOF
  systemctl reload caddy || systemctl restart caddy
fi

echo "== 5/6 배포 전용 사용자와 배포 스크립트"
install -m 755 -o root -g root "$DEV_DIR/deploy/uca-deploy.sh" /usr/local/sbin/uca-deploy
id "$DEPLOYER" >/dev/null 2>&1 || useradd --create-home --shell /bin/sh "$DEPLOYER"
echo "$DEPLOYER ALL=(root) NOPASSWD: /usr/local/sbin/uca-deploy" > /etc/sudoers.d/uca-deploy
chmod 440 /etc/sudoers.d/uca-deploy
visudo -cf /etc/sudoers.d/uca-deploy >/dev/null

SSH_DIR=/home/$DEPLOYER/.ssh
NEW_KEY=""
if [ ! -s "$SSH_DIR/authorized_keys" ]; then
  tmp=$(mktemp -d)
  ssh-keygen -q -t ed25519 -N "" -C "github-actions-deploy" -f "$tmp/key"
  install -d -m 700 -o "$DEPLOYER" -g "$DEPLOYER" "$SSH_DIR"
  # restrict: 터미널·포트 전달 금지. command=: 어떤 명령을 보내도 uca-deploy만 실행된다
  echo "restrict,command=\"/usr/local/sbin/uca-deploy\" $(cat "$tmp/key.pub")" > "$SSH_DIR/authorized_keys"
  chown "$DEPLOYER:$DEPLOYER" "$SSH_DIR/authorized_keys" && chmod 600 "$SSH_DIR/authorized_keys"
  NEW_KEY=$(cat "$tmp/key")
  rm -rf "$tmp"                       # 개인 키는 서버에 남기지 않는다 (아래에서 한 번만 보여 줌)
fi

echo "== 6/6 GitHub Secrets에 넣을 값"
IP=$(curl -s -m 3 -H 'Metadata-Flavor: Google' \
  http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip || true)
IP="${IP:-(이 서버의 외부 IP)}"
echo
echo "──────── DEPLOY_HOST ────────"
echo "$IP"
echo "──────── DEPLOY_KNOWN_HOSTS ────────"
echo "$IP $(cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
if [ -n "$NEW_KEY" ]; then
  echo "──────── DEPLOY_SSH_KEY (지금 한 번만 보여요. BEGIN부터 END 줄까지 전부 복사) ────────"
  echo "$NEW_KEY"
else
  echo "──────── DEPLOY_SSH_KEY ────────"
  echo "(이미 만들어 둔 키가 있어요. 새로 만들려면: sudo rm $SSH_DIR/authorized_keys 후 다시 실행)"
fi
echo "────────────────────────────────"
echo
echo "데모 주소: https://$DEV_DOMAIN  (문 앞 비밀번호는 운영과 같아요)"
echo "메모리 상태:"; free -m | head -2
echo "※ 메모리 1GB 서버예요. 데모와 운영에서 동시에 생성을 돌리지 마세요."

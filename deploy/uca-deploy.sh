#!/usr/bin/env bash
# 자동 배포(CD) 스크립트. setup-dev.sh가 /usr/local/sbin/uca-deploy로 복사한다 (root 소유, 저장소와 분리).
#   sudo uca-deploy prod   # feat/agent-pipeline → /opt/uca     (서비스 uca,     포트 8765)
#   sudo uca-deploy dev    # dev                 → /opt/uca-dev (서비스 uca-dev, 포트 8766)
# GitHub Actions는 배포 전용 사용자(uca-deployer)로 SSH 접속하고, 그 키로는 이 스크립트만 실행된다
# (authorized_keys의 command= 제한). 이때 대상(prod|dev)은 SSH_ORIGINAL_COMMAND로 들어온다.
#
# 하는 일: 생성 작업이 돌고 있으면 끝날 때까지 기다림 → git pull → pip install → DB 백업 → 재시작 → 접속 확인.
# 안 하는 일: systemd 서비스 파일 설치 (root 권한 설정은 손으로만 바꾼다. 필요하면 update.sh 또는 setup-dev.sh)
set -euo pipefail

TARGET="${1:-${SSH_ORIGINAL_COMMAND:-}}"
if [ "$(id -u)" -ne 0 ]; then
  exec sudo -n /usr/local/sbin/uca-deploy "$TARGET"
fi

case "$TARGET" in
  prod) APP_DIR=/opt/uca;     SERVICE=uca;     BRANCH=feat/agent-pipeline; PORT=8765; ENV_FILE=/etc/uca.env ;;
  dev)  APP_DIR=/opt/uca-dev; SERVICE=uca-dev; BRANCH=dev;                 PORT=8766; ENV_FILE=/etc/uca-dev.env ;;
  *)    echo "사용법: uca-deploy prod|dev (받은 값: '$TARGET')"; exit 64 ;;
esac
WAIT_MIN="${UCA_DEPLOY_WAIT_MIN:-20}"     # 생성 작업이 끝나길 기다리는 최대 시간(분)

say() { echo "[$TARGET $(date +%H:%M:%S)] $*"; }

cur=$(sudo -u uca git -C "$APP_DIR" rev-parse --abbrev-ref HEAD)
[ "$cur" = "$BRANCH" ] || { say "$APP_DIR는 '$cur' 브랜치예요. '$BRANCH'여야 해서 멈춰요."; exit 1; }

DB=$(grep -E '^UCA_DB=' "$ENV_FILE" | tail -1 | cut -d= -f2-)
DB="${DB:-$APP_DIR/data/app.db}"

running() {   # 진행 중인 생성 작업 수 (DB가 없으면 0)
  [ -f "$DB" ] || { echo 0; return; }
  "$APP_DIR/.venv/bin/python" - "$DB" <<'PY'
import sqlite3, sys
c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
print(c.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0])
PY
}

for ((i = 0; ; i++)); do
  n=$(running)
  [ "$n" -eq 0 ] && break
  if [ $((i * 30)) -ge $((WAIT_MIN * 60)) ]; then
    say "생성 작업 ${n}개가 ${WAIT_MIN}분 넘게 돌고 있어 배포를 멈춰요. 끝난 뒤 Actions에서 다시 실행하세요."
    exit 75
  fi
  say "생성 작업 ${n}개가 도는 중 — 30초 뒤 다시 확인"
  sleep 30
done

before=$(sudo -u uca git -C "$APP_DIR" rev-parse --short HEAD)
sudo -u uca git -C "$APP_DIR" pull --ff-only --quiet origin "$BRANCH"
after=$(sudo -u uca git -C "$APP_DIR" rev-parse --short HEAD)
say "코드 $before → $after"

sudo -u uca "$APP_DIR/.venv/bin/pip" install --quiet -r "$APP_DIR/requirements.txt"
sudo -u uca env UCA_APP_DIR="$APP_DIR" UCA_DB="$DB" bash "$APP_DIR/deploy/backup.sh" || say "(백업 실패 — 배포는 계속)"
systemctl restart "$SERVICE"

for _ in $(seq 1 30); do   # 최대 30초: 앱이 뜨면 200(인증 없음) 또는 401(문 앞 비밀번호)
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/health" || true)
  if [ "$code" = "200" ] || [ "$code" = "401" ]; then
    say "배포 완료 ($after, 응답 $code)"
    exit 0
  fi
  sleep 1
done
say "재시작 뒤 앱이 응답하지 않아요. 서버에서 'sudo journalctl -u $SERVICE -n 50'을 확인하세요."
exit 1

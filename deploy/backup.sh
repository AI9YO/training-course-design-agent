#!/usr/bin/env bash
# DB 백업: 하루 한 번 uca-backup.timer가 실행한다. 손으로 돌려도 된다:  sudo bash /opt/uca/deploy/backup.sh
# 앱이 켜져 있어도 안전한 SQLite 온라인 백업을 쓴다. 최근 10개만 남긴다 (매일 + update.sh 반영 직전).
set -euo pipefail
APP_DIR="${UCA_APP_DIR:-/opt/uca}"
DB="${UCA_DB:-$APP_DIR/data/app.db}"
OUT_DIR="${UCA_BACKUP_DIR:-$APP_DIR/backups}"
KEEP="${UCA_BACKUP_KEEP:-10}"

[ -f "$DB" ] || { echo "DB가 아직 없어요: $DB"; exit 0; }
mkdir -p "$OUT_DIR"
OUT="$OUT_DIR/app-$(date +%Y-%m-%d-%H%M).db"
"$APP_DIR/.venv/bin/python" - "$DB" "$OUT" <<'PY'
import sqlite3, sys
src, dst = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2] + ".tmp")
with dst:
    src.backup(dst)
ok = dst.execute("PRAGMA integrity_check").fetchone()[0]
dst.close(); src.close()
if ok != "ok":
    sys.exit(f"백업 파일 검사 실패: {ok}")
PY
mv "$OUT.tmp" "$OUT"
ls -1 "$OUT_DIR"/app-*.db | sort -r | tail -n +$((KEEP + 1)) | xargs -r rm --   # 이름 = 시각이라 이름순
echo "백업 완료: $OUT ($(du -h "$OUT" | cut -f1)), 보관 $(ls -1 "$OUT_DIR"/app-*.db | wc -l)개"

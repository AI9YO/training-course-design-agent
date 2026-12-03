"""편성표 직무 적합도 채점 CLI.

    python scripts/eval/score_job_fit.py data/eval/ai_engineer/fixtures/*.json     # 여러 편성표 비교표
    python scripts/eval/score_job_fit.py <편성표.json> --detail                     # 기술별 근거
    python scripts/eval/score_job_fit.py --db data/app.db --project p_xxx [--version N]  # 서비스에서 만든 버전
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.models import Curriculum
from app.eval.job_fit import DEPTH_KO, evaluate


def load_file(p: Path) -> Curriculum:
    d = json.loads(p.read_text(encoding="utf-8"))
    return Curriculum.model_validate(d.get("curriculum", d))


def load_db(db: str, project: str, version: int | None) -> Curriculum:
    con = sqlite3.connect(db)
    q = "select data from versions where project_id=?" + (" and no=?" if version else "") + " order by no desc limit 1"
    row = con.execute(q, (project, version) if version else (project,)).fetchone()
    if not row:
        raise SystemExit(f"버전 없음: {project} {version or ''}")
    return Curriculum.model_validate(json.loads(row[0])["curriculum"])


def detail(name: str, r: dict) -> None:
    print(f"\n## {name} — 직무 적합도(합친 기준) {r['score']} · 대기업 기준 {r['score_large']} · 중소·스타트업 기준 {r['score_sme']}")
    print(f"핵심 기술 {r['core_covered']}/{r['core_total']}개 실습 이상 · 누락 핵심 {r['missing_core'] or '없음'} · 약한 핵심 {r['weak_core'] or '없음'}")
    print(f"관련 없는 교과 시간 비율 {r['unrelated_hours_ratio']:.0%} {r['unrelated_subjects'] or ''}")
    for s in r["skills"]:
        via = f" (대체: {s['via']})" if s["via"] else ""
        print(f"  {s['tier']:7} w {s['weight']:.2f}  {s['name'][:28]:30} {DEPTH_KO[s['depth']]:5} {s['credit']:.2f}{via}  {s['subject'][:30]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--db")
    ap.add_argument("--project")
    ap.add_argument("--version", type=int)
    ap.add_argument("--job", default="ai_engineer")
    ap.add_argument("--detail", action="store_true")
    a = ap.parse_args()
    items = [(Path(f).stem, load_file(Path(f))) for f in a.files]
    if a.db and a.project:
        items.append((f"{a.project}#{a.version or 'latest'}", load_db(a.db, a.project, a.version)))
    if not items:
        ap.error("편성표 파일 또는 --db/--project 를 주세요")
    results = [(n, evaluate(c, a.job)) for n, c in items]
    print(f"{'편성표':16} {'합친기준':>6} {'대기업':>6} {'중소':>6} {'핵심':>5} {'무관시간':>6}  누락 핵심 / 누락 일반(앞 5개)")
    for n, r in results:
        print(f"{n[:16]:16} {r['score']:6.1f} {r['score_large']:6.1f} {r['score_sme']:6.1f} {r['core_covered']:>2}/{r['core_total']:<2} "
              f"{r['unrelated_hours_ratio']:6.0%}  {r['missing_core']} / {r['missing_general'][:5]}")
    if a.detail:
        for n, r in results:
            detail(n, r)


if __name__ == "__main__":
    main()

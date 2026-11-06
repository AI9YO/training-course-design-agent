"""버전 비교와 c8b 잠금 강제 — LLM 없음.

잠금: 운영자가 고른 교과는 수정본에서 이름·주차·시간·내용이 바뀌면 안 된다. 생성기에 지시하고,
그래도 바뀌면 코드가 원래 교과로 되돌린다(되돌린 사실은 기록). 되돌려서 총 시간이 어긋나면 규정 검사가 잡는다.
"""

from __future__ import annotations

from app.core.models import Curriculum, Subject

_FIELDS = ("week_start", "week_end", "objectives", "topics", "assessment", "instructor_type")


def _same(a: Subject, b: Subject) -> bool:
    return a.hours == b.hours and all(getattr(a, f) == getattr(b, f) for f in _FIELDS)


def enforce_locks(new: Curriculum, base: Curriculum, locked: list[str]) -> tuple[Curriculum, list[str]]:
    if not locked:
        return new, []
    out = new.model_copy(deep=True)
    notes = []
    base_by = {s.name: s for c in base.courses for s in c.subjects}
    for course in out.courses:
        names = [s.name for s in course.subjects]
        for name in locked:
            orig = base_by.get(name)
            if orig is None:
                continue
            if name in names:
                i = names.index(name)
                if not _same(course.subjects[i], orig):
                    course.subjects[i] = orig.model_copy(deep=True)
                    notes.append(f"잠금 교과 '{name}'이 바뀌어 원래대로 되돌림")
            else:
                course.subjects.append(orig.model_copy(deep=True))
                notes.append(f"잠금 교과 '{name}'이 빠져 다시 넣음")
        course.subjects.sort(key=lambda s: (s.week_start or 0, s.week_end or 0))
    return out, notes


def diff_versions(a: Curriculum, b: Curriculum) -> dict:
    sa = {s.name: s for c in a.courses for s in c.subjects}
    sb = {s.name: s for c in b.courses for s in c.subjects}
    return {"added": sorted(set(sb) - set(sa)), "removed": sorted(set(sa) - set(sb)),
            "changed": sorted(n for n in set(sa) & set(sb) if not _same(sa[n], sb[n]))}

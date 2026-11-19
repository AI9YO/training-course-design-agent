from app.core.models import Condition, Rule
from app.core.rules.catalog import list_presets, load_preset
from app.core.rules.merge import gate_blockers, groups, merge

EXPECTED = {"ai_campus", "card_general", "kdc", "kdt_regular", "kdt_short", "sandaetuk", "kdt_8"}


def test_presets_load_template_level_unverified():
    # 2026-11-17 근거 보강으로 규칙 단위 '확인됨'은 생겼지만, 템플릿 전체 확인 표시는 아직 없다
    assert set(list_presets()) == EXPECTED | {"knewdeal"}
    for pid in EXPECTED:
        p = load_preset(pid)
        assert p.rules and not p.verified
        assert all(r.origin == "preset" for r in p.rules)
        assert any(not r.verified for r in p.rules)          # 확인 필요 규칙이 남아 있다


def _r(i, metric, op, value, origin="notice", grade="required"):
    return Rule(id=i, item=i, grade=grade, method="compute", origin=origin,
                condition=Condition(metric=metric, op=op, value=value))


def test_merge_four_groups():
    preset = [_r("p1", "total_hours", ">=", 350, "preset"), _r("p2", "daily_hours", "<=", 8, "preset"),
              _r("p3", "project_ratio", ">=", 0.3, "preset"), _r("p4", "total_hours", ">=", 140, "preset", "recommended")]
    notice = [_r("n1", "total_hours", ">=", 800), _r("n2", "daily_hours", "<=", 8), _r("n3", "class_size", "<=", 30)]
    out = {r.id: r for r in merge(preset, notice)}
    assert out["n1"].merge_flag == "conflict" and out["n1"].conflict_with.value == 350   # 공고 우선, 프리셋 값 보존
    assert out["n2"].origin == "both" and out["n2"].merge_flag is None
    assert out["n3"].merge_flag == "notice_only"
    assert out["p3"].merge_flag == "missing_suspect"
    assert out["p4"].merge_flag is None                                                  # 권장은 관문 대상 아님
    assert {r.id for r in gate_blockers(list(out.values()))} == {"n1", "p3"}
    g = groups(list(out.values()))
    assert [r.id for r in g["conflict"]] == ["n1"] and [r.id for r in g["both"]] == ["n2"]


def test_confirmed_rule_no_longer_blocks():
    preset = [_r("p1", "project_ratio", ">=", 0.3, "preset")]
    rules = merge(preset, [])
    rules[0].confirmed_by = "operator"
    assert gate_blockers(rules) == []

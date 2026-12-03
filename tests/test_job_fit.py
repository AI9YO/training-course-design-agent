"""직무 적합도 지표: 좋은 편성표 > 핵심 누락 > 이론만 > 다른 직무 순서가 유지되는지."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.eval.job_fit import EVAL_DIR, Taxonomy, evaluate, score

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (EVAL_DIR / "ai_engineer" / "weights.json").exists(), reason="평가 데이터 없음")


def _module(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "eval" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def fx():
    return _module("build_fixtures")


def test_ordering(fx):
    good = evaluate(fx.curriculum("good", fx.GOOD, fx.GOOD_TARGETS))
    no_dl = evaluate(fx.no_dl_ops())
    theory = evaluate(fx.mention_only())
    web = evaluate(fx.curriculum("web", fx.WEB))
    assert good["score"] > no_dl["score"] > theory["score"] > web["score"]
    assert good["score"] >= 60 and web["score"] <= 20   # 드문 기술까지 분모에 넣은 기준 (good 63.7)
    assert good["core_covered"] == good["core_total"] and not good["missing_core"]
    assert "PyTorch" in no_dl["missing_core"]
    assert theory["core_covered"] == 0  # 실습이 없으면 핵심 기술도 '언급'에 그친다


def test_substitute_only_within_alt_group(fx):
    tax = Taxonomy.load(EVAL_DIR / "ai_engineer" / "skills.json")
    w = json.loads((EVAL_DIR / "ai_engineer" / "weights.json").read_text(encoding="utf-8"))["combined"]
    subj = [fx.subj(1, "딥러닝 실습", "track", 10, 30, 0, ["TensorFlow 모델 학습", "Docker 컨테이너"], ["모델을 학습한다"], "")]
    rows = {r["skill"]: r for r in score(fx.curriculum("t", subj), w, tax)["skills"]}
    assert rows["pytorch"]["match"] == "sibling" and rows["pytorch"]["via"] == "tensorflow"
    assert rows["pytorch"]["credit"] == pytest.approx(0.5 * 0.7)
    assert rows["kubernetes"]["match"] == "none"  # Docker가 있다고 Kubernetes를 대신하지 않는다


def test_alternative_line_credit():
    bw = _module("build_weights")
    group = {"pytorch": "dl_framework", "tensorflow": "dl_framework", "jax": "dl_framework", "python": "lang"}
    c = bw.line_credit({"pytorch", "jax", "python"}, "Python 및 PyTorch 또는 JAX 경험", group)
    assert c == {"pytorch": 0.5, "jax": 0.5, "python": 1.0}
    assert bw.line_credit({"pytorch", "tensorflow"}, "PyTorch, TensorFlow 경험", group) == {"pytorch": 1.0, "tensorflow": 1.0}


def test_implied_python_one_way(fx):
    """Pandas·PyTorch가 나오면 Python을 '언급'으로 인정, 직접 나온 Python은 그대로, 반대 방향은 없음."""
    tax = Taxonomy.load(EVAL_DIR / "ai_engineer" / "skills.json")
    w = json.loads((EVAL_DIR / "ai_engineer" / "weights.json").read_text(encoding="utf-8"))["combined"]
    rows = lambda topics: {r["skill"]: r for r in score(fx.curriculum("t", [
        fx.subj(1, "실습", "track", 10, 30, 0, topics, ["실습한다"], "")]), w, tax)["skills"]}
    by_tool = rows(["Pandas 데이터 처리", "PyTorch 모델 학습"])
    assert by_tool["python"]["depth"] == "implied" and by_tool["python"]["credit"] == pytest.approx(0.3)
    direct = rows(["Python 프로그래밍", "Pandas 데이터 처리"])
    assert direct["python"]["depth"] == "practice"  # 직접 나오면 딸림으로 깎이지 않는다
    only_py = rows(["Python 프로그래밍"])
    assert only_py["pytorch"]["match"] == "none"  # Python만으로 PyTorch를 인정하지 않는다


def test_quiz_not_counted(fx):
    """퀴즈는 커리큘럼이 아니라서 '결과물' 근거로 쓰지 않는다."""
    tax = Taxonomy.load(EVAL_DIR / "ai_engineer" / "skills.json")
    w = json.loads((EVAL_DIR / "ai_engineer" / "weights.json").read_text(encoding="utf-8"))["combined"]
    subj = [fx.subj(1, "배포 실습", "track", 10, 30, 0, ["Docker 컨테이너"], ["배포한다"], "", quiz_topics=["Docker"])]
    rows = {r["skill"]: r for r in score(fx.curriculum("t", subj), w, tax)["skills"]}
    assert rows["docker"]["depth"] == "practice"

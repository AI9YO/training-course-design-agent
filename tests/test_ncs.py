"""NCS 기준표: 생성 에이전트가 계획 전에 보는 레퍼런스 (평가 아님)."""

from app.agents.agentic.generator import GeneratorToolbox
from app.core.ncs import ncs_units
from app.demo import demo_conditions


def test_ncs_units_by_domain():
    units = ncs_units("ai_engineer")
    assert len(units) >= 30 and all(u["classification"]["소분류"] == "인공지능" for u in units)
    assert all(set(u) == {"code", "name", "classification", "goal", "key_terms", "elements"} for u in units)  # notes·source는 빼고 준다
    assert all(e["criteria"] for u in units for e in u["elements"])
    assert ncs_units("game_dev") == [] and ncs_units(None) == []


def test_generator_ncs_tools():
    gen = GeneratorToolbox(demo_conditions(), [], ncs=ncs_units("ai_engineer"))
    names = {t.name for t in gen.tools()}
    assert {"get_ncs_units", "get_ncs_unit"} <= names

    listing = gen.get_ncs_units()
    assert listing["available"] and all(set(u) == {"code", "subdivision", "name", "goal"} for u in listing["units"])
    model = gen.get_ncs_units("인공지능모델링")["units"]
    assert model and all(u["subdivision"] == "인공지능모델링" for u in model)
    assert "있는 세분류" in gen.get_ncs_units("없는세분류")["message"]

    code = model[0]["code"]
    detail = gen.get_ncs_unit([code, "0000000000_00v0"])
    assert detail["units"][0]["code"] == code and detail["units"][0]["elements"][0]["performance_criteria"]
    assert detail["missing"] == ["0000000000_00v0"]


def test_generator_without_ncs():
    gen = GeneratorToolbox(demo_conditions(), [])
    assert gen.get_ncs_units()["available"] is False and gen.get_ncs_unit(["x"])["available"] is False
    assert not {"get_ncs_units", "get_ncs_unit"} & {t.name for t in gen.tools()}   # 기준표가 없으면 도구도 숨긴다


def test_generator_prompt_ncs_span():
    import subprocess

    from app.agents.agentic.generator import generator_prompt

    on, off = generator_prompt(True), generator_prompt(False)
    assert "<ncs>" not in on and "</ncs>" not in on and "get_ncs_unit" in on
    assert "ncs" not in off.lower()
    # NCS를 끄면 NCS를 넣기 전(6548120) 프롬프트와 글자까지 같아야 비교가 공정하다
    before = subprocess.run(["git", "show", "6548120:prompts/generator_agent.md"], check=False, capture_output=True, text=True)
    if before.returncode == 0:
        assert off == before.stdout


def test_ncs_switch_off(monkeypatch):
    from app import config

    monkeypatch.setattr(config, "NCS", False)
    assert ncs_units("ai_engineer") == []

"""채용 관리 서비스(그리팅·ninehire·greenhouse)에서 신입·주니어 AI·ML 엔지니어 공고 수집 (평가 지표용 원자료).

- 각 사이트 robots.txt의 `User-agent: *` 허용 범위 안에서, 정체를 밝힌 User-Agent로 1초 이상 간격으로 공개 공고만 읽는다.
  (그리팅은 이름이 적힌 AI 학습용 수집기만 막고 일반 접근은 허용 + ai-train=no → 학습에 쓰지 않고 기술 집계에만 쓴다)
- 개인정보는 모으지 않는다. 공고 제목·경력 구분·주요업무·자격요건·우대사항 문장만 저장한다.
- 결과: data/eval/ai_engineer/postings_raw_crawl.jsonl (이전 결과에 더함, 마감 공고도 남김),
        crawl_excluded.jsonl (제외된 후보와 이유), company_segments.json (새 회사 구분 추가)

    python scripts/eval/crawl_ats.py            # 전체
    python scripts/eval/crawl_ats.py --segment sme
"""

from __future__ import annotations

import argparse
import html
import json
import re
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

UA = "Mozilla/5.0 (curriculum-eval research; low-rate)"
OUT = Path(__file__).resolve().parents[2] / "data" / "eval" / "ai_engineer"
DELAY = 1.2

# (회사 이름, 구분, 서비스, 주소 이름) — 구분: large = 대기업(연봉 대기업 수준 포함), sme = 중소·스타트업
COMPANIES = [
    # 그리팅
    ("마키나락스", "sme", "greeting", "makinarocks"), ("뷰노", "sme", "greeting", "vunohire"),
    ("뤼이드", "sme", "greeting", "socraai"), ("스트라드비젼", "sme", "greeting", "stradvision"),
    ("딥엑스", "sme", "greeting", "deepx"), ("딥노이드", "sme", "greeting", "deepnoid"),
    ("스캐터랩", "sme", "greeting", "scatterlab"), ("업스테이지", "sme", "greeting", "upstage"),
    ("뤼튼", "sme", "greeting", "wrtn"), ("루닛", "sme", "greeting", "lunit"),
    ("리벨리온", "sme", "greeting", "rebellions"), ("트웰브랩스", "sme", "greeting", "twelvelabs"),
    ("래블업", "sme", "greeting", "lablup"), ("올거나이즈", "sme", "greeting", "allganize"),
    ("콕스웨이브", "sme", "greeting", "coxwave"), ("매스프레소", "sme", "greeting", "mathpresso"),
    ("모레", "sme", "greeting", "moreh"), ("스켈터랩스", "sme", "greeting", "skelterlabs"),
    ("프렌들리AI", "sme", "greeting", "friendliai"), ("포티투마루", "sme", "greeting", "42maru"),
    ("크래프트테크놀로지스", "sme", "greeting", "qraft"), ("마음AI", "sme", "greeting", "maumai"),
    ("노타", "sme", "greeting", "nota"), ("사이오닉AI", "sme", "greeting", "sionic"),
    ("에이아이트릭스", "sme", "greeting", "aitrics"), ("셀렉트스타", "sme", "greeting", "selectstar"),
    ("씨이랩", "sme", "greeting", "xiilab"), ("플리토", "sme", "greeting", "flitto"), ("핀다", "sme", "greeting", "finda"),
    ("BHSN", "sme", "greeting", "bhsn"), ("노타", "sme", "greeting", "https://career.nota.ai"),
    ("사이오닉AI", "sme", "greeting", "https://careers.sionic.ai"), ("뤼튼", "sme", "greeting", "https://career.wrtn.io"),
    ("에누마", "sme", "greeting", "enuma"), ("아크릴", "sme", "greeting", "acryl"), ("트위니", "sme", "greeting", "twinny"),
    ("뉴빌리티", "sme", "greeting", "neubility"), ("하이퍼엑셀", "sme", "greeting", "hyperaccel"),
    ("크라우드웍스", "sme", "greeting", "crowdworks"), ("무신사", "sme", "greeting", "musinsa"),
    ("클래스팅", "sme", "ninehire", "classting"), ("루닛케어", "sme", "ninehire", "lunitcare"),
    ("페르소나AI", "sme", "greeting", "personaai"), ("클라썸", "sme", "greeting", "classum"),
    ("라이너", "sme", "greeting", "liner"), ("데이블", "sme", "greeting", "dable"),
    # ninehire
    ("셀렉트스타", "sme", "ninehire", "selectstar"), ("슈퍼브에이아이", "sme", "ninehire", "superbai"),
    ("에이아이트릭스", "sme", "ninehire", "aitrics"), ("에이모", "sme", "ninehire", "aimmo"),
    ("리빌더에이아이", "sme", "ninehire", "wcn1k5yo"), ("휴이노에임 (휴이노 자회사)", "sme", "ninehire", "huinno"),
    ("피아스페이스", "sme", "ninehire", "piaspace"), ("누리미디어", "sme", "ninehire", "nurimedia"),
    ("플라잎", "sme", "ninehire", "plaif"), ("로보티즈", "sme", "ninehire", "robotisrecruiter"),
    # greenhouse
    ("센드버드", "sme", "greenhouse", "sendbird"), ("퓨리오사AI", "sme", "greenhouse", "furiosaai"),
    # 대기업 (같은 그룹 계열사는 GROUPS로 한 회사로 센다)
    ("당근", "large", "greenhouse", "daangn"), ("LG AI연구원", "large", "greenhouse", "lgairesearch"),
    ("몰로코(Moloco)", "large", "greenhouse", "moloco"), ("쿠팡", "large", "greenhouse", "coupang"),
    ("크래프톤", "large", "greenhouse", "krafton"), ("카카오페이", "large", "greeting", "kakaopay"),
    ("카카오모빌리티", "large", "greeting", "kakaomobility"), ("카카오엔터프라이즈", "large", "greeting", "kakaoenterprise"),
    ("한화비전", "large", "ninehire", "hanwhavision"),
]
GROUPS = {"카카오페이": "카카오", "카카오모빌리티": "카카오", "카카오엔터프라이즈": "카카오", "LG AI연구원": "LG", "한화비전": "한화"}

AI_WORD = re.compile(r"(\bAI\b|\bML\b|머신\s?러닝|machine\s?learning|인공지능|딥\s?러닝|deep\s?learning|\bLLM|MLOps|"
                     r"컴퓨터\s?비전|computer\s?vision|\bvision\b|\bNLP\b|자연어|생성형|추천\s?(시스템|모델)|"
                     r"데이터\s?사이언|data\s?scien|모델\s?(개발|서빙|최적화|경량화)|\bAgent\b|에이전트)", re.IGNORECASE)
ROLE_WORD = re.compile(r"(엔지니어|engineer|개발자|developer|개발|researcher|연구원|사이언티스트|scientist|\bFDE\b)", re.IGNORECASE)
NOT_ROLE = re.compile(r"(영업|세일즈|sales|마케팅|기획|\bPM\b|\bPO\b|디자이너|강사|튜터|라벨|프리랜서|freelanc|"
                      r"business|사업\s?(개발|기획|전략|관리|담당)|전략|\bBD\b|recruit|채용 담당|legal|법무|재무|회계|\bHR\b|인재풀|talent pool|"
                      r"QA\b|CS\b|고객|운영 매니저|pre-?sales|solution architect)", re.IGNORECASE)
SENIOR = re.compile(r"(senior|시니어|\bsr\.?\b|lead\b|리드|head of|principal|staff\b|manager|매니저|팀장|director|\b[3-9]\s*년\s*이상|\b1\d\s*년)",
                    re.IGNORECASE)

SECTION = [  # (구역, 머리말 패턴) — 짧은 줄에서만 찾는다
    ("responsibility", re.compile(r"(주요\s?업무|담당\s?업무|수행\s?업무|주요\s?역할|업무\s?내용|이런 일을|하게 될 일|합류하면|what you('ll| will)|responsibilit|"
                                  r"the role|role overview|업무 소개|직무 내용)", re.IGNORECASE)),
    ("preferred", re.compile(r"(우대|더 좋|가산|preferred|nice to have|bonus|plus|추가로)", re.IGNORECASE)),
    ("qualifications", re.compile(r"(자격\s?요건|필수|지원\s?자격|이런 분을 찾|이런 분과|찾고 있|requirement|qualification|"
                                  r"who you are|must have|we('re| are) looking|필요 역량|요구 역량|자격 사항)", re.IGNORECASE)),
    ("other", re.compile(r"(혜택|복지|전형|절차|채용 과정|근무\s?(조건|환경|지|형태)|기타|참고|benefit|perk|process|"
                         r"about us|회사 소개|팀 소개|소개합니다|함께하게 될|제출 서류|안내|유의)", re.IGNORECASE)),
]


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""
    finally:
        time.sleep(DELAY)


def next_data(page: str) -> dict | None:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    return json.loads(m.group(1)) if m else None


def html_lines(h: str) -> list[str]:
    h = re.sub(r"<(br|/p|/li|/h\d|/div|/tr)[^>]*>", "\n", h or "", flags=re.I)
    t = html.unescape(re.sub(r"<[^>]+>", "", h))
    out = []
    for ln in t.splitlines():
        # 앞 기호·번호('1.', '2)')만 지운다. '2D 입력'의 2처럼 내용인 숫자는 남긴다
        ln = re.sub(r"^(?:[\s•·\-\*▪■□◦●○※>✔✓☑️✅🔹🔸💡📣🧑🏻‍💻👨‍👦‍👦]|\d{1,2}[\.\)](?!\d))+", "", ln).strip()
        ln = re.sub(r"\s+", " ", ln)
        if ln:
            out.append(ln)
    return out


def split_sections(lines: list[str]) -> dict[str, list[str]]:
    out = {"responsibility": [], "qualifications": [], "preferred": []}
    cur = None
    for ln in lines:
        if len(ln) <= 40:
            hit = next((k for k, p in SECTION if p.search(ln)), None)
            if hit:
                cur = hit
                continue
        if cur in out:
            out[cur].append(ln)
    return out


NON_ML_DEV = re.compile(r"(백엔드|backend|프론트|frontend|풀스택|full-?stack|devops|\bSRE\b|인프라|infra|웹 개발|앱 개발|iOS|android)", re.IGNORECASE)
ML_CORE = re.compile(r"(\bML\b|머신\s?러닝|machine\s?learning|딥\s?러닝|deep\s?learning|\bLLM|MLOps|모델|model|vision|\bNLP\b)", re.IGNORECASE)
DEGREE = re.compile(r"(석사|박사|ph\.?\s?d|master'?s|m\.s\.|graduate degree)", re.IGNORECASE)
DEGREE_ALT = re.compile(r"(학사|bachelor|준하는|상응|동등|equivalent|또는\s?(관련\s?)?(경력|경험)|or\s+(relevant\s+)?(experience|equivalent))", re.IGNORECASE)


def needs_grad_degree(qualifications: list[str]) -> str:
    """자격요건에 석사·박사가 필수로 적혀 있으면 그 문장 (학사·동등 경력 대안이 같이 적혀 있으면 필수로 보지 않음)."""
    return next((q for q in qualifications if DEGREE.search(q) and not DEGREE_ALT.search(q)), "")


FOREIGN = re.compile(r"(japan|tokyo|일본|도쿄|\bJP\b|united states|\bUSA?\b|미국|ann arbor|san francisco|bay area|palo alto|"
                     r"mountain view|seattle|new york|california|\bCA\b|singapore|싱가포르|toronto|canada|london|\bUK\b|berlin|"
                     r"germany|india|bangalore|taiwan|taipei|vietnam|hanoi|ho chi minh|beijing|shanghai|china|remote - us)", re.IGNORECASE)
KOREA = re.compile(r"(korea|한국|대한민국|seoul|서울|판교|성남|경기|분당|대전|부산|대구|광주|인천|세종|창원|포항|수원|용인|화성|평택)", re.IGNORECASE)


def is_overseas(title: str, location: str) -> bool:
    """근무지가 해외면 True (국내 지명이 함께 있으면 국내로 봄)."""
    text = f"{title} {location}"
    return bool(FOREIGN.search(text)) and not KOREA.search(location or "")


def is_target(title: str) -> str:
    """'' = 대상, 그 외 = 제외 이유 (제목 기준)."""
    if NOT_ROLE.search(title):
        return "엔지니어 직무 아님(제목)"
    if NON_ML_DEV.search(title) and not ML_CORE.search(title):
        return "AI·ML 아닌 개발 직무(제목)"
    if not AI_WORD.search(title):
        return "AI·ML 직무 아님(제목)"
    if not ROLE_WORD.search(title):
        return "개발·연구 직무 아님(제목)"
    if SENIOR.search(title):
        return "시니어·리드(제목)"
    if re.search(r"scientist", title, re.I) and not re.search(r"engineer|엔지니어", title, re.I):
        return "연구직(Scientist)"
    if re.search(r"(control|제어)", title, re.I) and not ML_CORE.search(title):
        return "로봇 제어 직무(제목)"
    return ""


# ── 서비스별 ──
GREETING_CAREER = {"NEW_COMER": "신입", "NOT_MATTER": "경력 무관", "INTERN": "인턴", "EXPERIENCED": "경력"}


def greeting(name: str, slug: str):
    base = slug.rstrip("/") if slug.startswith("http") else f"https://{slug}.career.greetinghr.com"   # 자체 도메인도 그리팅이면 주소 그대로
    st, page = fetch(base + "/")
    d = next_data(page) if st == 200 else None
    if not d:
        return None
    seen = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get("openingId") and o.get("title"):
                seen.setdefault(int(o["openingId"]), o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(d)
    for oid, o in seen.items():
        jp = ((o.get("openingJobPosition") or {}).get("openingJobPositions") or [{}])[0] or {}
        jc = jp.get("jobPositionCareer") or {}
        place = jp.get("workspacePlace") or {}
        ctype = jc.get("careerType") or ""
        career = GREETING_CAREER.get(ctype, ctype)
        if jc.get("careerFrom"):
            career += f" {jc['careerFrom']}년 이상"
        yield {"key": f"greeting-{re.sub(r'^https?://|[/.]', '', slug)}-{oid}", "title": o["title"], "career_text": career,
               "location": f"{place.get('location') or ''} {place.get('place') or ''}".strip(),
               "url": f"{base}/ko/o/{oid}", "career_block": ctype == "EXPERIENCED" and (jc.get("careerFrom") or 0) > 2}


def greeting_detail(url: str) -> list[str]:
    st, page = fetch(url)
    d = next_data(page) if st == 200 else None
    if not d:
        return []
    for q in d.get("props", {}).get("pageProps", {}).get("dehydratedState", {}).get("queries", []):
        info = (((q.get("state") or {}).get("data") or {}).get("data") or {}).get("openingsInfo")
        if info and info.get("detail"):
            return html_lines(info["detail"])
    return []


def ninehire(name: str, slug: str):
    base = f"https://{slug}.ninehire.site"
    st, page = fetch(base + "/")
    if st != 200:
        return None
    keys = sorted(set(re.findall(r"job_posting/([A-Za-z0-9]+)", page)))
    for k in keys:
        st, p = fetch(f"{base}/job_posting/{k}")
        d = next_data(p) if st == 200 else None
        if not d:
            continue
        pp = d["props"]["pageProps"]
        r = pp.get("recruitment") or {}
        career = r.get("career") or {}
        ctype = career.get("type") if isinstance(career, dict) else None
        ct = {"irrelevant": "경력 무관", "newcomer": "신입", "new": "신입"}.get(ctype or "", "")
        if not ct and career:
            lo = career.get("min") or career.get("from") or career.get("startYear") if isinstance(career, dict) else None
            ct = f"경력 {lo}년 이상" if lo else "경력"
        locs = " ".join(str(x.get("address") or x.get("name") or x) if isinstance(x, dict) else str(x) for x in r.get("jobLocations") or [])
        yield {"location": locs, "key": f"ninehire-{slug}-{k}", "title": (r.get("externalTitle") or r.get("title") or "").strip(),
               "career_text": ct, "url": f"{base}/job_posting/{k}", "career_block": False,
               "_lines": html_lines((pp.get("jobPosting") or {}).get("content") or "")}


def greenhouse(name: str, slug: str):
    st, body = fetch(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    if st != 200:
        return None
    for j in json.loads(body).get("jobs", []):
        yield {"key": f"greenhouse-{slug}-{j['id']}", "title": j["title"], "career_text": "",
               "url": j.get("absolute_url"), "career_block": False,
               "_lines": html_lines(html.unescape(j.get("content") or "")),
               "location": (j.get("location") or {}).get("name", "")}  # noqa


def lever(name: str, slug: str):
    st, body = fetch(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    if st != 200:
        return None
    for j in json.loads(body):
        lines = html_lines(j.get("description") or "")
        for part in j.get("lists") or []:                  # [{"text": "Responsibilities", "content": "<li>…"}]
            lines += [part.get("text") or ""] + html_lines(part.get("content") or "")
        lines += html_lines(j.get("additional") or "")
        yield {"key": f"lever-{slug}-{j['id']}", "title": j.get("text") or "", "career_text": "",
               "url": j.get("hostedUrl"), "career_block": False, "_lines": [ln for ln in lines if ln],
               "location": (j.get("categories") or {}).get("location") or ""}


SOURCES = {"greeting": greeting, "ninehire": ninehire, "greenhouse": greenhouse, "lever": lever}


def career_from_text(lines: list[str]) -> tuple[int | None, str]:
    """본문에서 '경력 N년 이상'을 찾아 최소 경력을 돌려준다."""
    for ln in lines:
        m = re.search(r"(?:경력|experience)[^\d]{0,15}(\d+)\s*(?:년|\+|years?)", ln, re.I) or \
            re.search(r"(\d+)\s*(?:\+|년 이상|years? of)", ln, re.I)
        if m and int(m.group(1)) < 20:
            return int(m.group(1)), ln[:80]
    return None, ""


def dedupe(rows: dict, excluded: list) -> dict:
    """같은 회사에서 자격요건·우대사항이 거의 같은 공고(전문연구요원·인턴 버전 등)는 하나만 남긴다 (제목이 짧은 쪽)."""
    keep: dict = {}
    for r in sorted(rows.values(), key=lambda r: len(r["title"])):
        lines = set(r["qualifications"] + r["preferred"])
        dup = next((k for k in keep.values() if k["company"] == r["company"] and lines and
                    len(lines & set(k["qualifications"] + k["preferred"])) / len(lines | set(k["qualifications"] + k["preferred"])) >= 0.7), None)
        if dup:
            excluded.append({"company": r["company"], "title": r["title"], "url": r["url"], "reason": f"같은 회사 중복 공고 ({dup['title'][:40]})"})
        else:
            keep[r["id"]] = r
    return keep


def collect(rows: dict | None = None, segment: str | None = None, companies: list | None = None,
            target=None) -> tuple[dict, list[dict], list[str], set[str]]:
    """회사 채용 페이지에서 지금 열려 있는 대상 공고를 모은다. rows(이전 결과)가 있으면 그 위에 더하고 마감·제외된 건 뺀다.
    companies: (이름, 구분, 시스템, 주소 이름) 목록 (기본 AI 회사 COMPANIES). target: 제목 → '' 또는 제외 이유 (기본 AI 직무 is_target).
    반환: (공고 {id: row}, 제외 목록, 회사별 보고, 공고가 있던 회사 이름) — 파일에 쓰지 않는다."""
    today = date.today().isoformat()
    rows = dict(rows or {})
    target = target or is_target
    excluded, report, hit = [], [], set()
    for name, seg, src, slug in companies or COMPANIES:
        if segment and seg != segment:
            continue
        gen = SOURCES[src](name, slug)
        if gen is None:
            report.append(f"{name} ({src}:{slug}) 페이지 없음")
            continue
        n_all = n_keep = 0
        for c in gen:
            n_all += 1
            why = target(c["title"]) or ("경력직(경력 구분)" if c.get("career_block") else "") or \
                ("해외 근무" if is_overseas(c["title"], c.get("location", "")) else "")
            if why:
                excluded.append({"company": name, "title": c["title"], "url": c["url"], "reason": why})
                rows.pop(c["key"], None)
                continue
            lines = c.get("_lines") if "_lines" in c else greeting_detail(c["url"])
            mc, mc_text = career_from_text(lines)
            if mc is not None and mc > 2:
                excluded.append({"company": name, "title": c["title"], "url": c["url"], "reason": f"경력 {mc}년 이상"})
                rows.pop(c["key"], None)
                continue
            sec = split_sections(lines)
            if not sec["qualifications"] and not sec["preferred"]:
                excluded.append({"company": name, "title": c["title"], "url": c["url"], "reason": "자격요건 구역을 못 찾음"})
                rows.pop(c["key"], None)
                continue
            if deg := needs_grad_degree(sec["qualifications"]):
                excluded.append({"company": name, "title": c["title"], "url": c["url"], "reason": f"석사 이상 필수: {deg[:60]}"})
                rows.pop(c["key"], None)
                continue
            n_keep += 1
            rows[c["key"]] = {
                "id": c["key"], "source": src, "url": c["url"], "collected": rows.get(c["key"], {}).get("collected", today),
                "company": name, "segment": seg, "title": c["title"], "location": c.get("location", ""),
                "career_text": c["career_text"] or mc_text, "min_career": mc,
                "newcomer": c["career_text"] in ("신입", "경력 무관", "인턴"),
                "responsibility": sec["responsibility"], "qualifications": sec["qualifications"], "preferred": sec["preferred"],
            }
        report.append(f"{name} ({src}:{slug}) 공고 {n_all}건 → 대상 {n_keep}건")
        if n_keep:
            hit.add(name)
        print(report[-1], flush=True)
    return dedupe(rows, excluded), excluded, report, hit


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--segment", choices=["sme", "large"])
    args = ap.parse_args()
    path = OUT / "postings_raw_crawl.jsonl"
    rows = {}
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                rows[r["id"]] = r
    seg_path = OUT / "company_segments.json"
    segs = json.loads(seg_path.read_text(encoding="utf-8"))
    rows, excluded, report, hit = collect(rows, args.segment)
    for name, seg, _src, _slug in COMPANIES:
        if name in hit and name not in segs["companies"]:
            segs["companies"][name] = {"segment": seg, "group": GROUPS.get(name, name)}
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()), encoding="utf-8")
    (OUT / "crawl_excluded.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in excluded),
                                               encoding="utf-8")
    seg_path.write_text(json.dumps(segs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join(r for r in report if "페이지 없음" in r))
    print(f"저장: {path} (전체 {len(rows)}건)")


if __name__ == "__main__":
    main()

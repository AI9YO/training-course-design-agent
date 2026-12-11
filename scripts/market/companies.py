"""채용 시장 수집용 IT 회사 목록 (회사 채용 페이지). 2026-12-10 확인: 공개 공고 목록이 열리는 곳만.

(회사 이름, 구분, 채용 시스템, 주소 이름) — 구분: large = 대기업(연봉 대기업 수준 포함), sme = 중소·스타트업
AI 회사 목록(scripts/eval/crawl_ats.py의 COMPANIES)도 합친다: AI 회사도 백엔드·클라우드 공고를 낸다.
greenhouse의 flex·oasis는 이름이 같은 해외 회사일 수 있어 뺐다.
"""

from crawl_ats import COMPANIES as AI_COMPANIES

_IT = [
    ("컬리", "large", "greeting", "kurly"), ("직방", "sme", "greeting", "zigbang"), ("여기어때", "sme", "greeting", "gccompany"),
    ("마이리얼트립", "sme", "greeting", "myrealtrip"), ("버즈빌", "sme", "greeting", "buzzvil"), ("뤼튼", "sme", "greeting", "wrtn"),
    ("하이브", "large", "greeting", "hybe"), ("카카오페이", "large", "greeting", "kakaopay"), ("무신사", "large", "greeting", "musinsa"),
    ("11번가", "large", "greeting", "11st"), ("스캐터랩", "sme", "greeting", "scatterlab"), ("팀스파르타", "sme", "greeting", "teamsparta"),
    ("핀다", "sme", "greeting", "finda"), ("모두싸인", "sme", "greeting", "modusign"), ("로앤컴퍼니", "sme", "greeting", "lawcompany"),
    ("굿닥", "sme", "greeting", "goodoc"), ("강남언니", "sme", "greeting", "healingpaper"), ("숨고", "sme", "greeting", "soomgo"),
    ("크몽", "sme", "greeting", "kmong"), ("올리브영", "large", "greeting", "oliveyoung"), ("미리디", "sme", "greeting", "miridih"),
    ("캐치테이블", "sme", "greeting", "catchtable"), ("현대오토에버", "large", "greeting", "hyundai-autoever"),
    ("카카오모빌리티", "large", "greeting", "kakaomobility"), ("슈퍼센트", "sme", "greeting", "supercent"),
    ("111퍼센트", "sme", "greeting", "111percent"), ("데이블", "sme", "greeting", "dable"), ("아이디어스", "sme", "greeting", "idus"),
    ("당근서비스", "large", "greeting", "daangnservice"),
    ("코인원", "sme", "ninehire", "coinone"), ("위메이드", "large", "ninehire", "wemade"), ("티빙", "large", "ninehire", "tving"),
    ("페이히어", "sme", "ninehire", "payhere"), ("화해", "sme", "ninehire", "hwahae"),
    ("당근페이", "large", "greenhouse", "daangnpay"), ("센드버드", "sme", "greenhouse", "sendbird"),
    ("몰로코(Moloco)", "large", "greenhouse", "moloco"), ("쿠팡", "large", "greenhouse", "coupang"),
    ("당근", "large", "greenhouse", "daangn"), ("크래프톤", "large", "greenhouse", "krafton"),
]

# 같은 (시스템, 주소)는 한 번만
IT_COMPANIES = list({(c[2], c[3]): c for c in [*AI_COMPANIES, *_IT]}.values())

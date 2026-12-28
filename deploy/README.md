# GCP 서버에 올리기

GCP Compute Engine 무료 서버(e2-micro) 한 대에 앱을 올리는 순서입니다. 처음 한 번 따라 하면 30~40분쯤 걸립니다.

## 준비물

- GCP 계정과 결제 수단(카드). 무료 범위만 쓰면 청구되지 않지만 등록은 필요합니다.
- Anthropic API 키 (console.anthropic.com → API Keys). 생성 한 번에 약 $1.2가 청구됩니다.
- 문 앞 비밀번호로 쓸 아이디와 비밀번호 (영문·숫자)

## 1. 서버 만들기 (GCP 콘솔)

Compute Engine → VM 인스턴스 → **인스턴스 만들기**

| 항목 | 값 | 이유 |
|---|---|---|
| 리전 | `us-central1`, `us-west1`, `us-east1` 중 하나 | 무료 범위는 이 세 곳만 |
| 머신 유형 | `e2-micro` | 무료 범위 |
| 부팅 디스크 | Ubuntu 24.04 LTS, **표준 영구 디스크** 30GB | 무료 범위는 표준 디스크 30GB까지 |
| 방화벽 | **HTTP 트래픽 허용**, **HTTPS 트래픽 허용** 둘 다 체크 | 인증서 발급(80)과 접속(443) |

만든 뒤 목록에서 **외부 IP**를 확인합니다 (예: `34.12.56.78`). 서버를 껐다 켜도 IP가 바뀌지 않게 하려면 VPC 네트워크 → IP 주소에서 **고정 주소로 승격**합니다. 외부 IP 요금 여부는 콘솔에서 한 번 확인해 주세요.

## 2. 주소 정하기

도메인이 없으면 무료 주소 서비스 sslip.io를 씁니다. IP의 점을 `-`로 바꾸고 뒤에 `.sslip.io`를 붙이면 됩니다.

```
34.12.56.78  →  34-12-56-78.sslip.io
```

가입할 필요 없이 바로 그 IP로 연결됩니다. 이 주소로 HTTPS 인증서도 자동 발급됩니다.

## 3. 설치

콘솔의 인스턴스 목록에서 **SSH** 버튼을 누르면 브라우저에 서버 터미널이 열립니다. 아래를 한 줄씩 입력합니다.

```bash
sudo git clone -b feat/agent-pipeline https://github.com/AI9YO/training-course-design-agent.git /opt/uca
sudo bash /opt/uca/deploy/setup.sh 34-12-56-78.sslip.io
```

`-b feat/agent-pipeline`은 받을 브랜치입니다. 빼면 main을 받습니다. 받은 브랜치는 `update.sh`가 계속 따라갑니다. 나중에 main으로 바꾸려면 `sudo -u uca git -C /opt/uca checkout main` 후 `update.sh`를 실행합니다.

`setup.sh`가 하는 일:

1. 스왑 2GB 켜기 (메모리 1GB가 모자랄 때 디스크를 빌려 씀)
2. Python 3.12, git 설치
3. Node.js 22, Claude Code 설치
4. 앱 전용 사용자 `uca` 만들고 파이썬 라이브러리 설치
5. 환경 변수 파일 `/etc/uca.env` 만들기
6. 서버가 켜지면 앱이 자동 실행되게 등록
7. HTTPS(Caddy) 설치와 주소 연결

## 4. API 키와 비밀번호 넣기

```bash
sudo nano /etc/uca.env
```

두 줄을 채웁니다.

```
ANTHROPIC_API_KEY=sk-ant-...
UCA_BASIC_AUTH=myid:mypassword
```

`Ctrl+O` → `Enter`로 저장, `Ctrl+X`로 나옵니다. 그다음 앱을 다시 켭니다.

```bash
sudo systemctl restart uca
```

## 5. 접속 확인

브라우저에서 `https://34-12-56-78.sslip.io`를 엽니다. 아이디·비밀번호 창이 뜨면 4번에서 넣은 값으로 들어갑니다.

처음 접속할 때 인증서 발급에 몇 초~1분 걸릴 수 있습니다.

## 데모 서버와 자동 배포 (dev → feat/agent-pipeline)

작업 흐름:

```
dev에 푸시 → CI(테스트) → 데모 서버(https://dev-…sslip.io)에 자동 배포 → 직접 생성해 보며 확인
→ GitHub에서 dev → feat/agent-pipeline PR → CI 통과 → 병합 → 운영 서버에 자동 배포
```

| | 운영 | 데모 |
|---|---|---|
| 브랜치 | feat/agent-pipeline | dev |
| 폴더 | /opt/uca | /opt/uca-dev |
| 서비스 · 포트 | uca · 8765 | uca-dev · 8766 |
| 환경 변수 | /etc/uca.env | /etc/uca-dev.env |
| LangSmith 프로젝트 | curriculum-agent | curriculum-agent-dev |

처음 한 번, 서버에서:

```bash
sudo -u uca git -C /opt/uca fetch -q origin dev
sudo -u uca git -C /opt/uca show origin/dev:deploy/setup-dev.sh > /tmp/setup-dev.sh
sudo bash /tmp/setup-dev.sh dev-34-12-56-78.sslip.io     # 운영 주소 앞에 'dev-'
```

마지막에 나오는 값 3개를 GitHub 저장소 → Settings → Secrets and variables → Actions → New repository secret에 넣는다:
`DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_SSH_KEY`.

- 자동 배포는 배포 전용 사용자 `uca-deployer`로 접속한다. 이 키로는 `uca-deploy prod|dev` 말고 아무것도 실행할 수 없다.
- 생성 작업이 돌고 있으면 최대 20분 기다렸다가 배포한다. 그래도 안 끝나면 배포를 멈춘다 (Actions에서 다시 실행).
- 손으로 배포: `sudo uca-deploy dev` 또는 `sudo uca-deploy prod`.
- 서버 메모리가 1GB라 데모와 운영에서 동시에 생성을 돌리지 않는다.
- 데모에는 평가 API(`POST /api/eval/judge`)가 켜져 있다 (`/etc/uca-dev.env`의 `UCA_EVAL_API=1`). 운영에는 켜지 않는다.
  2026-12-23 전에 setup-dev.sh를 돌린 서버는 한 번 손으로 넣는다: `echo UCA_EVAL_API=1 | sudo tee -a /etc/uca-dev.env && sudo systemctl restart uca-dev`
- 모델 선정 평가(`POST /api/eval/model_selection`)는 GPT judge를 쓴다. 키는 `/etc/uca-dev.env`에만 넣는다 (저장소·운영에는 넣지 않는다):
  `sudo nano /etc/uca-dev.env` → `OPENAI_API_KEY=...` 한 줄 추가 → `sudo systemctl restart uca-dev`
- 운영 `setup.sh`를 다시 돌리면 Caddyfile이 새로 써져 데모 주소가 빠진다. 그때는 `setup-dev.sh`를 다시 실행한다.
- `uca-deploy.sh`를 고치면 서버의 `/usr/local/sbin/uca-deploy`는 자동으로 바뀌지 않는다. `setup-dev.sh`를 다시 실행한다.

## 자주 쓰는 명령

| 하고 싶은 것 | 명령 |
|---|---|
| 앱이 돌고 있나 | `sudo systemctl status uca` |
| 앱 로그 보기 (실시간) | `sudo journalctl -u uca -f` |
| 앱 다시 켜기 | `sudo systemctl restart uca` |
| 새 코드 반영 | `sudo bash /opt/uca/deploy/update.sh` |
| 메모리·스왑 사용량 | `free -h` |
| HTTPS 로그 | `sudo journalctl -u caddy -f` |
| 모델 바꿔 시험 | `/etc/uca.env`의 `UCA_MODEL_QUICK`(학생)·`UCA_MODEL_DEFAULT`(생성·현업·마무리)를 고치고 `sudo systemctl restart uca` |
| 평가 지표 보기 | `cd /opt/uca && sudo -u uca .venv/bin/python scripts/eval/agent_metrics.py --db data/app.db` |
| 모델별로 비교 | 위 명령 뒤에 `--model claude-sonnet-5-5`처럼 붙임 |
| 코드 수정 전/후 비교 | 위 명령 뒤에 `--commit e974dd6`처럼 붙임 (커밋 번호는 결과의 '대상 → 코드 버전'에 나옴) |

새 코드를 반영하면 앱이 다시 켜집니다. 그때 돌고 있던 생성 작업은 "서버가 다시 시작돼 멈췄어요"로 정리되니, 생성 중이 아닐 때 반영하세요.

## 문제가 생기면

| 증상 | 확인할 것 |
|---|---|
| 접속이 안 됨 | 방화벽에서 HTTP·HTTPS를 허용했나, `sudo systemctl status caddy` |
| 502 오류 | 앱이 꺼져 있음 → `sudo journalctl -u uca -n 50`으로 이유 확인 |
| 앱이 바로 꺼짐 | `/etc/uca.env`에 `ANTHROPIC_API_KEY`가 비어 있으면 앱이 켜지지 않습니다 |
| 생성이 중간에 실패 | `free -h`로 메모리 확인. 부족하면 `/etc/uca.env`의 `UCA_MAX_CONCURRENCY`를 2로 낮추거나 더 큰 서버(e2-small)로 |
| 비용이 걱정됨 | `/etc/uca.env`의 `UCA_PROJECT_BUDGET`, `UCA_RUN_BUDGET`을 낮춤. Anthropic 콘솔에서 월 사용 한도도 걸 수 있습니다 |

## 백업

DB는 **매일 한국 시각 새벽 4시**와 **`update.sh`로 새 코드를 반영하기 직전**에 자동으로 복사됩니다. 최근 10개만 남습니다.

| 하고 싶은 것 | 명령 |
|---|---|
| 백업 목록 | `ls -lh /opt/uca/backups/` |
| 지금 바로 백업 | `sudo -u uca bash /opt/uca/deploy/backup.sh` |
| 자동 백업이 켜져 있나 | `systemctl list-timers uca-backup.timer` |

**되돌리기** (예: 12월 8일 새벽 백업으로):

```bash
sudo systemctl stop uca
sudo -u uca cp /opt/uca/backups/app-2026-12-08-0400.db /opt/uca/data/app.db
sudo systemctl start uca
```

**내 컴퓨터로 내려받기:** 백업도 같은 서버 디스크에 있어서, 서버를 지우면 함께 사라집니다. 중요한 실험이 끝나면 내려받아 두세요. 브라우저 SSH 창 오른쪽 위 **파일 다운로드**를 누르고 경로(예: `/opt/uca/backups/app-2026-12-08-0400.db`)를 넣으면 됩니다.

## LangSmith로 흐름 보기 (선택)

생성 작업 하나가 트레이스 하나로 쌓입니다. 단계마다 걸린 시간·비용·도구 호출을 볼 수 있습니다.

```
생성 작업 · <과정 이름>
├ ① 생성 에이전트            도구 호출, AI 판단, 토큰·비용
├ ③ 검토 1회차               학생 에이전트들 + 현업 에이전트 (동시에)
├ ④ 반려 1회                 반려 사유, 반드시 고칠 교과
├ ① 생성 에이전트 · 반려 뒤 수정
├ ③ 검토 2회차
└ ⑤ 판정 (코드) · 설계 의도 대조 · 수정 지시 정리
```

켜는 법:

1. smith.langchain.com 가입 → Settings → API Keys → 키 만들기
2. `sudo nano /etc/uca.env`에 아래 세 줄 추가 (처음 설치할 때 만든 파일에는 없습니다)
   ```
   LANGSMITH_TRACING=true
   LANGSMITH_API_KEY=lsv2_...
   LANGSMITH_PROJECT=curriculum-agent
   ```
   EU 지역으로 가입했다면 `LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com`도 넣습니다.
3. `sudo systemctl restart uca`

- 키를 지우거나 `LANGSMITH_TRACING=false`로 바꾸면 보내지 않습니다.
- LangSmith에 보내지 못해도 생성은 그대로 진행됩니다.
- 트레이스의 메타데이터에 `code_version`, `models`, `pipeline`이 있어서, LangSmith에서 이 값으로 걸러 볼 수 있습니다.
- ⑤ 의도 대조·수정 지시의 비용은 LangSmith에 나오지 않습니다. 전체 비용은 평가 지표 스크립트로 봅니다.

**평가 점수:** 생성 작업이 끝나면(실패 포함) 그 작업의 평가 지표가 트레이스에 점수로 붙습니다. 트레이스 목록에서 칸으로 보이고, 눌러서 트리로 들어가 원인을 봅니다.

| 점수 | 뜻 |
|---|---|
| 성공, 반려, 개인정보 노출, 비용 상한 도달 | 1 = 그랬음, 0 = 아님 |
| 사실성(주차·시간), 완전성 | 0~1 (높을수록 좋음) |
| 생성/현업/학생 형식 오류율·규칙 거부율·반복률·단계 한도 도달률 | 0~1 (낮을수록 좋음) |
| 생성/학생 회복률 | 0~1 (높을수록 좋음) |
| 지연(초), 비용($), 직무 적합도 | 그 작업의 값. 비용은 ⑤까지 포함 |

통과/주의/실패 판정과 p95는 여러 작업을 모아야 의미가 있어서 평가 지표 스크립트로 봅니다.

## 데이터 위치

| 내용 | 위치 |
|---|---|
| DB (과정, 버전, 작업 기록, 비용 기록) | `/opt/uca/data/app.db` |
| 업로드한 원본 파일 | `/opt/uca/workspace/` |
| DB 백업 | `/opt/uca/backups/` (최근 10개) |
| 비밀번호와 API 키 | `/etc/uca.env` (저장소에 올리지 않음) |

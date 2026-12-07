"""에이전트 평가 지표 7가지 보기. 계산 코드는 app/eval/agent_metrics.py.

  .venv/bin/python scripts/eval/agent_metrics.py [--db data/app.db] [--since 2026-12-01] [--pipeline agent_practitioner]
      [--commit e974dd6] [--model claude-sonnet-5-5] [--json]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.eval.agent_metrics import main

if __name__ == "__main__":
    main()

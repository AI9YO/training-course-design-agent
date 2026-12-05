#!/bin/sh
# 에이전트 SDK가 띄우는 Claude Code CLI 래퍼.
# 구독 모드(기본)에서는 API 키 과금으로 새지 않게 키 환경 변수를 지운 뒤 실행한다.
# (SDK의 env 옵션은 변수를 덮어쓸 뿐 지우지 못한다. 단발 호출 claude_cli.py의 _STRIP_ENV와 같은 목적)
# UCA_CLAUDE_AUTH=api_key(서버 배포)면 ANTHROPIC_API_KEY를 그대로 넘겨 API 키로 과금한다.
if [ "${UCA_CLAUDE_AUTH:-subscription}" != "api_key" ]; then
  unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN OPENAI_API_KEY
fi
exec "${UCA_CLAUDE_BIN:-claude}" "$@"

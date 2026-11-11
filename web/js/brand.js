// 서비스 이름 표시. 별도 로고 없이 글자로만 쓴다(이름은 서버 설정 UCA_BRAND_NAME).
export const DEFAULT_NAME = '훈련과정 설계 에이전트';

export function wordmark(name = DEFAULT_NAME) {
  return `<span class="wordmark"><span class="wm-text">${name}</span></span>`;
}

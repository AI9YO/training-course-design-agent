# 24초 서비스 소개 영상

> 릴스·쇼츠용 9:16 홍보 숏폼은 [`숏폼/`](숏폼/README.md)에 있다(전후 비교 페이지 `숏폼/index.html`).

`서비스소개_24초.mp4` — 1920×1080, 30fps, 24초, 배경음악·효과음 포함(-19 LUFS). 소개 페이지(`/intro`)의 여섯 장면을 영상으로 옮긴 것.
숫자는 모두 `data/samples`의 가상 공고·예시 편성표 값(920시간, 프로젝트 360시간 = 39.1%, 기준 276시간 등).

## 다시 만들기

필요: Chrome, Node 20+, Python(numpy·scipy·soundfile), ffmpeg, [earshot](효과음 모음) CLI.

```
node render.mjs build/frames                     # promo.html을 프레임 720장으로
ffmpeg -framerate 30 -i build/frames/%05d.jpg -pix_fmt yuv420p -c:v libx264 -crf 18 build/video.mp4
python sound.py                                  # 효과음 렌더 + 배경음악 합성 → build/audio/mix.wav
python mux.py                                    # 음량을 -19 LUFS로 맞춰 영상과 합침 → 서비스소개_24초.mp4
```

- 장면 시각은 `promo.html`과 `sound.py`의 `S` 배열이 같아야 한다. 자막·숫자는 `promo.html`, 효과음 시각·음량·음악 화음은 `sound.py`에서 고친다.
- 배경음악은 코드로 합성했다(C장조 90BPM, 9마디). 효과음은 earshot 내장 모음(코드로 만든 소리, CC0 녹음을 코드로 맞춘 소리)이다. 녹음된 실제 음악이 아니라서 earshot 'realness' 점수는 낮다.
- 서비스 이름이 정해지면 `promo.html` 끝 화면의 이름을 바꿔 다시 만든다.

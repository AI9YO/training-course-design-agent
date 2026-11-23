"""나레이션 정리 + 장면 시각 계산.
사용: python prep_vo.py <받은_wav_폴더> <정리본_폴더>
받은 폴더에 vo1.wav~vo7.wav(48kHz, AI 나레이션 원본)를 둔다. 앞뒤 무음을 자르고, 말 사이 0.4초 넘는 쉼은 0.3초로 줄인 뒤(속도는 그대로)
정리본 폴더에 같은 이름으로 쓰고, 그 길이로 장면 시각을 정해 이 폴더의 times.json·times.js를 쓴다(short.html·mix.py가 읽음)."""
import json
import sys
from pathlib import Path
import numpy as np
import soundfile as sf

SRC, OUT = map(Path, sys.argv[1:3]); OUT.mkdir(parents=True, exist_ok=True)
HERE = Path(__file__).parent
SR, W = 48000, 960                                   # 20ms 창


def tighten(x):
    m = x.mean(1); n = len(m) // W
    r = np.sqrt((m[: n * W].reshape(n, W) ** 2).mean(1)); q = 20 * np.log10(r / r.max() + 1e-9) < -32
    keep = np.ones(len(x), bool); j = 0
    while j < n:
        if q[j]:
            k = j
            while k < n and q[k]: k += 1
            if j > 0 and k < n and (k - j) * 0.02 > 0.4:
                keep[j * W + int(0.15 * SR): k * W - int(0.15 * SR)] = False
            j = k
        else:
            j += 1
    return x[keep]


dur = []
for i in range(1, 8):
    x, sr = sf.read(str(SRC / f'vo{i}.wav'), always_2d=True); assert sr == SR, f'vo{i}: {sr} Hz'
    a = np.abs(x).max(1); nz = np.where(a > 0.01)[0]
    y = tighten(x[max(0, nz[0] - int(0.03 * SR)): nz[-1] + int(0.12 * SR)].copy())
    f = int(0.01 * SR); y[:f] *= np.linspace(0, 1, f)[:, None]; y[-f:] *= np.linspace(1, 0, f)[:, None]
    sf.write(str(OUT / f'vo{i}.wav'), y, SR); dur.append(round(len(y) / SR, 3))

# 장면: A(금요일 밤, AI 원본 6.04초까지) → 앱 4장면(띄운 카드가 보일 최소 길이) → B(월요일 회의, 원본 0.9초부터 5.1초) → 끝 화면
vo = [{'t': 0.4, 'd': dur[0]}]
A1 = round(min(6.0, max(4.5, 0.4 + dur[0] + 0.6)), 2)
beats, s = [], A1
for k in range(4):
    t = s + 0.4; e = max(t + dur[k + 1] + 0.6, s + (5.4 if k == 2 else 4.0))
    vo.append({'t': round(t, 2), 'd': dur[k + 1]}); beats.append([round(s, 2), round(e, 2)]); s = e
P1 = beats[-1][1]
vo.append({'t': round(P1 + 0.35, 2), 'd': dur[5]})
B1 = round(min(P1 + 5.1, max(P1 + 3.4, P1 + 0.35 + dur[5] + 0.6)), 2)
vo.append({'t': round(B1 + 0.55, 2), 'd': dur[6]})
END = round(B1 + 0.55 + dur[6] + 1.1, 2)
T = {'A1': A1, 'beats': beats, 'P1': P1, 'B1': B1, 'END': END, 'vo': vo}
assert all(b[1] > b[0] for b in beats) and END > B1 > P1 > A1
(HERE / 'times.json').write_text(json.dumps(T, ensure_ascii=False), encoding='utf-8')
(HERE / 'times.js').write_text('window.T = ' + json.dumps(T) + ';\n', encoding='utf-8')
print('durations', dur); print(json.dumps(T))

"""24초 소개 영상의 소리: earshot 효과음 모음으로 효과음을 렌더하고, 배경음악은 코드로 합성해 섞는다.
사용: python sound.py  → build/audio/sfx/*.wav, music.wav, mix.wav
장면 시각은 promo.html의 S 배열과 같다(바꾸면 여기도 바꾼다)."""
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

HERE = Path(__file__).parent
OUT = HERE / 'build' / 'audio'; SFX = OUT / 'sfx'; SFX.mkdir(parents=True, exist_ok=True)
SR, DUR = 48000, 24.0
N = int(SR * DUR)
S = [0, 3.4, 7.0, 11.0, 14.6, 17.6, 21.2, 24.0]


# ── 효과음 렌더(모델 없이 earshot 내장 모음에서) ──
def render(name, sound, pitch=None, seed=None):
    f = SFX / f'{name}.wav'
    if not f.exists():
        cmd = ['earshot', 'sfx', 'render', sound, '-o', str(f), '--peak', '-1']
        if pitch: cmd += ['--pitch', pitch]
        if seed is not None: cmd += ['--seed', str(seed)]
        subprocess.run(cmd, check=True, capture_output=True)
    x, sr = sf.read(f, always_2d=True)
    assert sr == SR, (f, sr)
    return x.mean(axis=1)


def onset(x):   # 첫 소리 시작(최대의 -30 dB를 처음 넘는 곳)
    return int(np.argmax(np.abs(x) > np.abs(x).max() * 0.0316))


def peak(x):    # 휙 소리는 가장 큰 순간을 화면 동작에 맞춘다
    env = np.convolve(np.abs(x), np.ones(480) / 480, 'same')
    return int(np.argmax(env))


sfx = np.zeros((N, 2))
placed = []


def pan2(p):    # -1 왼쪽 ~ +1 오른쪽, 같은 힘(equal power)
    a = (p + 1) * np.pi / 4
    return np.array([np.cos(a), np.sin(a)]) * np.sqrt(2)


def put(t, x, db, align='onset', label='', pan=0.25):   # 그림은 대부분 화면 오른쪽 절반에 있어 기본을 살짝 오른쪽으로
    i = int(t * SR) - (peak(x) if align == 'peak' else onset(x))
    a, b = max(i, 0), min(i + len(x), N)
    sfx[a:b] += np.outer(x[a - i:b - i] * 10 ** (db / 20), pan2(pan))
    placed.append((round(t, 3), label, db))


# 0: 공고 종이가 들어와 놓임 → 형광펜 네 줄(칼림바 C D E G)
put(0.55, render('swish', 'fit/whoosh.short/bamboo_swish'), -14, 'peak', '종이 등장')
put(0.9, render('land', 'pro_pop_in/deep'), -10, label='종이 놓임')
for i, p in enumerate(['C5', 'D5', 'E5', 'G5']):
    put(1.0 + i * 0.45, render(f'hl_{p}', 'pluck/kalimba_soft', p), -9, label=f'형광펜 {i + 1}')
# 장면이 바뀔 때마다 옅은 바람
air = render('air', 'whoosh_big/swell')
for k in range(1, 6):
    put(S[k] + 0.2, air, -20, 'peak', f'장면 {k + 1} 전환', pan=0)
# 1: 규정 칩 네 개, 운영자 확인
for i, p in enumerate(['E5', 'G5', 'A5', 'C6']):
    put(S[1] + 0.35 + i * 0.3, render(f'pop_{p}', 'ui_pop/soft', p), -9, label=f'칩 {i + 1}')
put(S[1] + 1.75, render('gate', 'mallet/celesta', 'G5'), -10, label='운영자 확인')
# 2: 920 숫자 세기(92시간마다 똑), 막대 세 칸, 30% 기준선
tick = render('tick', 'fit/tick/domino')
ts = np.linspace(S[2] + 0.1, S[2] + 1.5, 2001)
x = np.clip((ts - ts[0]) / 1.4, 0, 1); v = 920 * x * x * (3 - 2 * x)
for m in range(1, 11):
    put(ts[np.argmax(v >= 92 * m)], tick, -16 + m * 0.4, label=f'숫자 {92 * m}')
tb = np.linspace(S[2] + 0.1, S[2] + 1.5, 2001); xb = (tb - tb[0]) / 1.4; rb = xb * xb * (3 - 2 * xb)   # promo.html의 막대 드러남과 같은 곡선
for i, edge in enumerate([0.0, 0.20, 0.609]):
    put(tb[np.argmax(rb >= edge + 0.01)], render(f'bar{i}', 'knock/wood', ['G4', 'A4', 'C5'][i]), -12, label=f'막대 {i + 1}')
put(S[2] + 2.05, render('line', 'tap/knuckle'), -9, label='30% 기준선')
# 3: 16칸이 대각선으로 채워짐, 노란 근거 칸, 원문 인용
glass = render('glass', 'pro_tap/glass')
for d in range(7):
    put(S[3] + 0.42 + d * 0.18, glass, -15 + d * 0.5, label=f'칸 대각선 {d + 1}')
put(S[3] + 0.42 + 2 * 0.18 + 0.02, render('ev', 'mallet/glock', 'E6'), -16, label='근거 칸')
put(S[3] + 1.92, render('quote', 'fit/click/floss_lid'), -11, label='원문 인용')
# 4: 주의 칸 고침 → 승인 도장 쿵
put(S[4] + 0.92, render('fix', 'mallet/celesta', 'C6'), -9, label='주의 칸 고침')
# 도장은 promo.html에서 S4+1.3부터 0.35초 동안 커졌다 줄며, back(x)=1이 되는 x 0.37(S4+1.43초)에 종이에 닿는다
STAMP = S[4] + 1.43
put(STAMP + 0.01, render('stamp', 'cut_hit/punch'), -5, 'peak', '도장')
put(STAMP, render('stamp2', 'knock/desk'), -9, label='도장 종이')
# 5: 서류 다섯 장이 부채꼴로 펼쳐짐
put(S[5] + 0.45, render('fan', 'fit/whoosh.short/bamboo_swish', seed=7), -15, 'peak', '서류 펼침')
for k, p in enumerate(['C5', 'D5', 'E5', 'G5', 'C6']):
    put(S[5] + 0.62 + k * 0.12, render(f'doc_{p}', 'ui_pop/step', p), -12, label=f'서류 {k + 1}', pan=(k - 2) * 0.18 + 0.25)   # 부채꼴 따라 왼쪽→오른쪽
# 끝 화면: 종 하나(C5, 음악의 으뜸음)
END = 21.333
put(END, render('bell', 'notify/m0', 'C5'), -6, label='끝 화면 종', pan=0)


# ── 배경음악: C장조 90BPM, 9마디 = 24초. 패드 + 8분음표 아르페지오 + 베이스 + 옅은 셰이커 ──
rng = np.random.default_rng(3)
beat = 60 / 90; bar = beat * 4
t = np.arange(N) / SR
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
CH = [[48, 55, 64, 71], [45, 52, 60, 67], [41, 53, 57, 64], [43, 50, 59, 62]] * 2 + [[48, 55, 62, 64, 67]]
music = np.zeros((N, 2))


def tone(f, n, harm=(1, .35, .12), det=0.0):
    tt = np.arange(n) / SR
    return sum(a * np.sin(2 * np.pi * f * (h + det * h) * tt + rng.uniform(0, 6.28)) for h, a in enumerate(harm, 1))


def env_adsr(n, a, r):
    e = np.ones(n); na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na) ** 1.5; e[-nr:] *= np.linspace(1, 0, nr) ** 1.5
    return e


for b, ch in enumerate(CH):   # 패드: 마디마다 화음, 앞뒤로 겹쳐 이어짐
    a0 = int(b * bar * SR); n = min(int((bar + 0.9) * SR), N - a0)
    last = b == len(CH) - 1
    for ci, d in enumerate((-0.0015, 0.0015)):   # 왼쪽·오른쪽을 살짝 다르게 조율해 넓게 퍼지게
        seg = sum(tone(hz(m), n, det=d) for m in ch) / len(ch)
        music[a0:a0 + n, ci] += 0.32 * seg * env_adsr(n, 0.7, 2.0 if last else 0.9)
music = sosfilt(butter(2, 1600, 'low', fs=SR, output='sos'), music, axis=0)

arp = np.zeros((N, 2))              # 아르페지오: 2마디부터 8마디까지, 화음 음을 한 옥타브 위로 오르내림
for b in range(1, 8):
    ch = [m + 12 for m in CH[b][:4]]
    pat = [0, 1, 2, 3, 2, 1, 2, 3]
    for s in range(8):
        a0 = int((b * bar + s * beat / 2) * SR); n = int(0.6 * SR)
        e = np.exp(-np.arange(n) / SR / 0.16)
        vel = (0.55 if s % 2 else 0.75) * min(1, 0.5 + 0.25 * b)
        arp[a0:a0 + n] += np.outer(vel * tone(hz(ch[pat[s]]), n, (1, .2, .05)) * e, pan2(0.4 if s % 2 else -0.4))   # 좌우로 오감
music += 0.11 * sosfilt(butter(2, 3200, 'low', fs=SR, output='sos'), arp, axis=0)

for b in range(2, 9):          # 베이스: 3마디부터 1·3박에 으뜸음
    for s in (0, 2):
        if b == 8 and s == 2: continue
        a0 = int((b * bar + s * beat) * SR); n = min(int(1.3 * SR), N - a0)
        e = np.exp(-np.arange(n) / SR / 0.45) * np.minimum(1, np.arange(n) / (0.008 * SR))
        music[a0:a0 + n] += (0.20 * tone(hz(CH[b][0] - 12), n, (1, .25)) * e)[:, None]

sh = sosfilt(butter(2, [5000, 11000], 'band', fs=SR, output='sos'), rng.standard_normal(N))
shk = np.zeros(N)              # 셰이커: 3~8마디 뒷박에 아주 옅게
for b in range(2, 8):
    for s in range(4):
        a0 = int((b * bar + s * beat + beat / 2) * SR); n = int(0.09 * SR)
        shk[a0:a0 + n] += sh[a0:a0 + n] * np.exp(-np.arange(n) / SR / 0.03)
music += 0.05 * np.outer(shk, pan2(0.5))

g = np.ones(N)                 # 시작 0.4초 페이드인, 끝 1.4초 페이드아웃
g[:int(0.4 * SR)] = np.linspace(0, 1, int(0.4 * SR))
g[-int(1.4 * SR):] *= np.linspace(1, 0, int(1.4 * SR)) ** 2
for hit in (STAMP, END):  # 도장·끝 종 직전 0.4초 동안 음악을 8 dB 내렸다가 0.5초에 걸쳐 되돌림
    a, h, r = int((hit - 0.4) * SR), int(hit * SR), int((hit + 0.5) * SR)
    duck = 10 ** (-8 / 20)
    g[a:h] *= np.linspace(1, duck, h - a); g[h:r] *= np.linspace(duck, 1, r - h)
music *= g[:, None]
mid, side = music.mean(1), (music[:, 0] - music[:, 1]) / 2   # 좌우 폭을 절반으로(전문 영상 범위 -14.5~-5 dB 안에 들게)
music = np.stack([mid + 0.5 * side, mid - 0.5 * side], 1)

music *= 10 ** (-20 / 20) / np.sqrt(np.mean(music ** 2))   # 음악은 대략 -20 dBFS RMS로 깔고
mix = music + sfx
mix *= 0.89 / np.abs(mix).max()                           # 피크 -1 dBFS 근처(최종 음량은 ffmpeg loudnorm)
sf.write(OUT / 'music.wav', music, SR, subtype='PCM_24')
sf.write(OUT / 'sfx.wav', sfx, SR, subtype='PCM_24')
sf.write(OUT / 'mix.wav', mix, SR, subtype='PCM_24')
with open(OUT / 'cues.json', 'w', encoding='utf-8') as f:
    json.dump([{'t': p[0], 'label': p[1], 'db': p[2]} for p in placed], f, ensure_ascii=False, indent=1)
assert len(placed) >= 40 and np.isfinite(mix).all()
print(len(placed), 'cues; peak', round(20 * np.log10(np.abs(mix).max()), 2), 'dBFS')

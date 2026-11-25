"""숏폼 v2 소리: 코드로 만든 담백한 피아노 곡 + 작은 전환 효과음 + AI 나레이션 + AI 장면 현장음 → mix.wav, 영상과 합쳐 -16 LUFS.
시각은 times.json(prep_vo3.py가 나레이션 길이로 계산)에서 읽는다. 예전 판은 mix_v1.py.
사용: python mix.py <frames_dir> <sfx_dir> <vo_dir> <out.mp4>"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

FR, SFX, VO, OUT = map(Path, sys.argv[1:5])
D = Path(__file__).parent
T = json.loads((D / 'times.json').read_text(encoding='utf-8'))
A1, P1, B1, END, BEATS, VOS = T['A1'], T['P1'], T['B1'], T['END'], T['beats'], T['vo']
SR = 48000
N = int(SR * END)
A_CLIP = D.parent / '숏폼_시안' / 'A_금요일밤_480p.mp4'
B_CLIP = D.parent / '숏폼_시안' / 'B_월요일회의_480p.mp4'
rng = np.random.default_rng(11)


def load(p):
    x, sr = sf.read(str(p), always_2d=True)
    if sr != SR:
        raise SystemExit(f'{p} sr {sr}')
    return x[:, :2] if x.shape[1] >= 2 else np.repeat(x, 2, axis=1)


def clip_audio(mp4, start, dur):
    r = subprocess.run(['ffmpeg', '-loglevel', 'error', '-ss', str(start), '-t', str(dur), '-i', str(mp4), '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64)


def place(bus, x, t, gain_db=0.0):
    i = int(t * SR); x = x * 10 ** (gain_db / 20)
    if i >= N or i < 0:
        return
    j = min(N, i + len(x)); bus[i:j] += x[: j - i]


# ── 배경음악 v2: 약 92BPM, D장조 3화음(7화음 없음). 펠트 피아노 + 따뜻한 패드 + 아주 작은 저음 박. 재즈 느낌을 내던 전자피아노·하이햇은 뺐다 ──
def note(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def tt(dur):
    return np.arange(int(dur * SR)) / SR


def piano(m, dur=2.2, amp=0.06, pan=0.0):   # 펠트 피아노: 배음이 빨리 사그라들고 몸통만 남는다
    t = tt(dur); f = note(m)
    y = sum(h ** -1.7 * np.sin(2 * np.pi * f * h * (1 + 0.0004 * h * h) * t) * np.exp(-t * (1.3 + 0.9 * h)) for h in range(1, 7))
    y *= np.minimum(1, t / 0.006) * np.minimum(1, (dur - t) / 0.08) * amp
    return np.stack([y * (1 - pan), y * (1 + pan)], 1)


def pad(ms, dur, amp):
    t = tt(dur); env = np.minimum(1, t / 0.9) * np.minimum(1, (dur - t) / 0.9)
    l, r = (sum(np.sin(2 * np.pi * note(m) * (1 + d) * t + ph) for m in ms) for d, ph in ((-0.003, 0), (0.003, 1.7)))
    return np.stack([l, r], 1) / len(ms) * (env * amp)[:, None]


def sub(m, dur, amp):                        # 베이스는 가운데 한 소리(폰 스피커처럼 모노로 들어도 그대로)
    t = tt(dur); y = np.sin(2 * np.pi * note(m) * t) * np.minimum(1, t / 0.3) * np.minimum(1, (dur - t) / 0.3) * amp
    return np.repeat(y[:, None], 2, 1)


def thump(amp=0.09):                         # 킥이 아닌 낮고 둥근 박
    t = tt(0.5); ph = 2 * np.pi * np.cumsum(48 + 30 * np.exp(-t * 20)) / SR
    return np.repeat((np.sin(ph) * np.exp(-t * 6) * amp)[:, None], 2, 1)


def room(x, sec=1.4, wet=0.3):               # 계산으로 만든 잔향, 좌우 다르게
    t = tt(sec); n = 1 << int(np.ceil(np.log2(len(x) + len(t))))
    irs = [rng.standard_normal(len(t)) * np.exp(-t * 4.5) for _ in (0, 1)]
    w = np.stack([np.fft.irfft(np.fft.rfft(x[:, c], n) * np.fft.rfft(ir / np.sqrt((ir ** 2).sum()), n), n)[: len(x)] for c, ir in zip((0, 1), irs)], 1)
    return x + w * wet


def bell(m, dur=1.2, amp=0.035, pan=0.0):   # 맑은 벨(글로켄): 멜로디를 밝게
    t = tt(dur); f = note(m)
    y = np.sin(2 * np.pi * f * t + 1.2 * np.exp(-t * 4) * np.sin(2 * np.pi * f * 4 * t)) * np.exp(-t * 3.2) * np.minimum(1, t / 0.002) * amp
    return np.stack([y * (1 - pan), y * (1 + pan)], 1)


def pluck(m, dur=0.5, amp=0.02):             # 뜯는 줄 소리(밝은 배음이 빨리 사그라듦)
    t = tt(dur); f = note(m)
    y = sum(h ** -1.0 * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (4 + 1.8 * h)) for h in range(1, 11))
    return y * np.minimum(1, t / 0.002) * np.minimum(1, (dur - t) / 0.03) * amp


def strum(ms, up=False, amp=0.02, pan=0.15):  # 기타 스트럼: 줄을 12ms씩 어긋나게
    order = ms[::-1] if up else ms; out = np.zeros(int(0.62 * SR) + int(0.012 * SR) * len(ms))
    for i, m in enumerate(order):
        y = pluck(m, 0.6, amp * (0.75 if up else 1)); j = int(i * 0.012 * SR); out[j:j + len(y)] += y
    return np.stack([out * (1 - pan), out * (1 + pan)], 1)


GTR = {'D': [62, 66, 69, 74], 'G': [55, 59, 62, 67, 71], 'A': [57, 64, 69, 73]}
STRUM = [(0, False), (1, False), (1.5, True), (2.5, True), (3, False), (3.5, True)]   # 다운·다운업·업다운업


def clap(amp=0.03):                          # 가벼운 박수(2·4박): 짧은 노이즈 세 번
    t = tt(0.16); y = np.zeros(len(t))
    for d in (0, 0.009, 0.019):
        i = int(d * SR); n = rng.standard_normal(len(t) - i); n = n - np.convolve(n, np.ones(6) / 6, 'same')
        y[i:] += n * np.exp(-np.arange(len(t) - i) / SR * (90 if d < 0.019 else 28))
    y *= amp / 3
    return np.stack([y * 0.9, y * 1.1], 1)


def shaker(amp=0.012):
    t = tt(0.07); y = np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-t * 55) * np.minimum(1, t / 0.008) * amp
    return np.stack([y * 0.8, y * 1.2], 1)


# v3: 밝게. 단조(Bm) 없이 장조 진행만, 약 112BPM, 짧게 튀는 피아노, 올라가는 벨 멜로디, 2·4박 박수
music, keys = np.zeros((N, 2)), np.zeros((N, 2))
NB = max(1, round((B1 - A1) / (60 / 112)))   # 앱 시작과 끝 화면이 박에 떨어지게
B = (B1 - A1) / NB; bar = 4 * B
TRI = {'D': [62, 66, 69], 'A': [64, 69, 73], 'G': [62, 67, 71], 'Dsus': [62, 64, 69]}
ROOT = {'D': 50, 'A': 45, 'G': 43}
MEL = {'D': [74, 76, 78, 81], 'G': [74, 79, 81, 83], 'A': [76, 81, 83, 85]}   # 모두 올라가는 음형
# 0~A1 금요일 밤: 어둡지 않게 Dsus2 패드 위에 피아노 몇 음(문제 제기지만 슬프지 않게)
place(music, pad([50, 57, 62, 64], A1 + 0.6, 0.055), 0.0)
for k, m in enumerate([69, 66, 64, 69]):
    place(keys, piano(m, 2.2, 0.05, (-0.2, 0.2)[k % 2]), 0.3 + k * 2 * B)
# A1~B1 앱·월요일: D-G-A-D, D-A-G-A … 피아노 8분 분산화음 + 패드 + 베이스 + 낮은 박, 둘째 마디부터 셰이커·벨
prog = ['D', 'G', 'A', 'D', 'D', 'A', 'G', 'A']
k, t0 = 0, A1
while t0 < B1 - 0.01:
    c = prog[k % 8]; nb = min(4, round((B1 - t0) / B))
    place(music, pad([ROOT[c], ROOT[c] + 7, ROOT[c] + 12], nb * B + 0.6, 0.045), t0)
    place(music, sub(ROOT[c] - 12, nb * B + 0.3, 0.075), t0)             # 낮은 베이스로 몸통
    for s in range(nb * 2):                  # 뿌리-3-5-옥타브로 튀어 오르는 짧은 피아노
        m = TRI[c][[0, 1, 2, 1][s % 4]] + (12 if s % 2 else 0)
        place(keys, piano(m, 0.55, 0.034, (-0.25, 0.25)[s % 2]), t0 + s * B / 2)
    for b, up in STRUM:                      # 경쾌한 기타 스트럼(첫 마디부터)
        if b < nb:
            place(music, strum(GTR[c], up, 0.022), t0 + b * B)
    if k >= 1:
        for s in range(nb):
            if s % 2 == 0:
                place(music, thump(0.08), t0 + s * B)
            else:
                place(music, clap(), t0 + s * B)
            place(music, shaker(), t0 + (s + 0.5) * B)
    t0 += nb * B; k += 1
# B1~END 끝 화면: D장조 화음을 굴려 치고 벨 한 줄로 반짝, 패드로 맺는다
for i, m in enumerate([50, 57, 62, 66, 69, 74]):
    place(keys, piano(m, END - B1, 0.05, (i - 2.5) * 0.08), B1 + i * 0.06)
place(music, strum(GTR['D'], False, 0.026), B1)
place(music, pad([50, 57, 62, 66], END - B1 + 0.3, 0.06), B1)
place(music, sub(38, END - B1 + 0.3, 0.11), B1)
music += room(keys, 1.4, 0.35)
fade = np.ones(N); i0 = int((END - 1.4) * SR); fade[i0:] = np.linspace(1, 0, N - i0) ** 1.5
music *= fade[:, None]
sf.write(str(D / 'music.wav'), (music / max(1e-9, np.abs(music).max()) * 0.8).astype(np.float32), SR)   # 음악만 따로(분위기 측정용)
if __import__('os').environ.get('MUSIC_ONLY'):
    raise SystemExit('music only')

# ── 나레이션 ──
vo = np.zeros((N, 2))
for i, v in enumerate(VOS, 1):
    place(vo, load(VO / f'vo{i}.wav'), v['t'])
env = np.abs(vo).max(1); win = int(0.25 * SR)
act = np.convolve((env > 0.02).astype(float), np.ones(win) / win, mode='same')
music *= (10 ** (-7 * np.clip(act * 3, 0, 1) / 20))[:, None]          # 말할 때 음악 7 dB 낮춤

# ── 현장음: AI 장면 소리 ──
amb = np.zeros((N, 2))
place(amb, clip_audio(A_CLIP, 0.0, A1), 0.0, -9)
place(amb, clip_audio(B_CLIP, 0.9, B1 - P1), P1, -11)

# ── 효과음: 장면이 바뀔 때만 작게(폰 등장, 화면 넘김, 월요일 장면) ──
fx = np.zeros((N, 2))
cues = [('slide', A1 + 0.3 - 0.221, -16)] + [('page', s - 0.15, -18) for s, _ in BEATS[1:]]
cues += [('page', (BEATS[2][0] + BEATS[2][1]) / 2 - 0.15, -18), ('whoosh', P1 - 0.249, -15), ('whoosh', B1 - 0.249, -19)]
# 폰 위로 띄우는 설명 카드(short.html과 같은 시각): 카드 톡, 역할 칩, 도장, 서류 다섯 장
mid = (BEATS[2][0] + BEATS[2][1]) / 2
pops = [BEATS[0][0] + 0.7, BEATS[1][0] + 0.7, BEATS[2][0] + 0.7, mid + 0.7, BEATS[3][0] + 0.7]
cues += [('chip1', a - 0.033, -14) for a in pops[:4]]
cues += [('chip2', pops[2] + 0.55 - 0.053, -14), ('chip2', pops[3] + 0.55 - 0.053, -14), ('stamp', pops[3] + 1.0 + 0.11 - 0.058, -8)]
cues += [('file', pops[4] + 0.1 + j * 0.16 + 0.08 - 0.017, -14) for j in range(5)]
for name, t, g in cues:
    place(fx, load(SFX / f'{name}.wav'), t, g)

mix = music + vo + amb + fx
mix /= max(1.0, np.abs(mix).max() / 0.89)
sf.write(str(D / 'mix.wav'), mix.astype(np.float32), SR)

# ── 영상과 합치기: -16 LUFS, 참 피크 -1.5 dBTP(2단계 loudnorm) ──
video = D / 'video.mp4'
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '30', '-i', str(FR / '%05d.jpg'), '-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-crf', '19', str(video)], check=True)
LN = 'loudnorm=I=-16:TP=-1.5:LRA=11'
r = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(D / 'mix.wav'), '-af', LN + ':print_format=json', '-f', 'null', '-'], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
m = json.loads(re.search(r'\{[^{}]*target_offset[^{}]*\}', r.stderr).group(0))
two = f"{LN}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(video), '-i', str(D / 'mix.wav'), '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                '-af', two + ',aresample=48000', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(OUT)], check=True)
print('wrote', OUT, 'mix input', m['input_i'], 'LUFS', 'beat %.3f s' % B)

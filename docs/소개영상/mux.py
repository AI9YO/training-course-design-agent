"""audio/mix.wav를 -19 LUFS(참 피크 -2 dBTP)로 맞춰 영상에 합친다. 사용: python mux.py"""
import json
import re
import subprocess
from pathlib import Path

D = Path(__file__).parent
mix, src, out = D / 'build' / 'audio' / 'mix.wav', D / 'build' / 'video.mp4', D / '서비스소개_24초.mp4'
LN = 'loudnorm=I=-19:TP=-2:LRA=11'   # 사용자 요청(2026-11-17)으로 웹 기준 -16에서 3 dB 낮춤
r = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(mix), '-af', LN + ':print_format=json', '-f', 'null', '-'], check=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
m = json.loads(re.search(r'\{[^{}]*target_offset[^{}]*\}', r.stderr).group(0))
two = f"{LN}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(src), '-i', str(mix), '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                '-af', two + ',aresample=48000', '-c:a', 'aac', '-b:a', '192k', '-shortest', '-movflags', '+faststart', str(out)], check=True)
print('wrote', out.name, 'input', m['input_i'], 'LUFS')

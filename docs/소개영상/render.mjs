// promo.html을 프레임마다 seek(t)로 그려 찍는다. 사용: node render.mjs <outDir> [fps=30] [seconds=24] [times...]
// times를 주면 그 순간들만 찍는다(확인용).
import { spawn } from 'node:child_process';
import { writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const [out, fps = 30, secs = 24, ...only] = process.argv.slice(2);
rmSync(out, { recursive: true, force: true }); mkdirSync(out, { recursive: true });
const chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const port = 9933 + Math.floor(Math.random() * 60);
const proc = spawn(chrome, ['--headless=new', `--remote-debugging-port=${port}`, '--hide-scrollbars', '--allow-file-access-from-files',
  `--user-data-dir=${process.env.TEMP}/uca-promo-${port}`, 'about:blank'], { stdio: 'ignore' });
let target;
for (let i = 0; i < 40 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch {} if (!target) await sleep(250);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const wait = new Map();
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: 'file:///' + join(here, 'promo.html').replace(/\\/g, '/') });
await sleep(1500);
await send('Runtime.evaluate', { expression: 'document.fonts.ready', awaitPromise: true });
const times = only.length ? only.map(Number) : Array.from({ length: Math.round(secs * fps) }, (_, i) => i / fps);
for (let i = 0; i < times.length; i++) {
  await send('Runtime.evaluate', { expression: `seek(${times[i]})` });
  const shot = await send('Page.captureScreenshot', { format: only.length ? 'png' : 'jpeg', quality: 95 });
  writeFileSync(`${out}/${only.length ? 't' + times[i] : String(i).padStart(5, '0')}.${only.length ? 'png' : 'jpg'}`, Buffer.from(shot.result.data, 'base64'));
}
console.log(times.length, 'frames');
ws.close(); proc.kill();

// short.html을 프레임마다 await seek(t)로 그려 찍는다. 사용: node render.mjs <outDir> [fps=30] [seconds=32] [times...]
import { spawn } from 'node:child_process';
import { writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { dirname, join } from 'node:path';

const here = dirname(fileURLToPath(import.meta.url));
const [out, fps = 30, secs = 32, ...only] = process.argv.slice(2);
rmSync(out, { recursive: true, force: true }); mkdirSync(out, { recursive: true });
const chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const port = 9833 + Math.floor(Math.random() * 60);
const proc = spawn(chrome, ['--headless=new', `--remote-debugging-port=${port}`, '--hide-scrollbars', '--allow-file-access-from-files',
  `--user-data-dir=${process.env.TEMP}/uca-short-${port}`, 'about:blank'], { stdio: 'ignore' });
let target;
for (let i = 0; i < 40 && !target; i++) {
  try { target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === 'page'); } catch {} if (!target) await sleep(250);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0; const wait = new Map();
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
await send('Emulation.setDeviceMetricsOverride', { width: 1080, height: 1920, deviceScaleFactor: 1, mobile: false });
await send('Page.navigate', { url: pathToFileURL(join(here, 'short.html')).href });
await sleep(2500);
await send('Runtime.evaluate', { expression: 'document.fonts.ready.then(() => true)', awaitPromise: true });
const times = only.length ? only.map(Number) : Array.from({ length: Math.round(+fps * +secs) }, (_, k) => k / +fps);
for (const [k, t] of times.entries()) {
  const r = await send('Runtime.evaluate', { expression: `seek(${t}).then(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => ok(true)))))`, awaitPromise: true });
  if (r.result?.exceptionDetails) { console.log('error at', t, JSON.stringify(r.result.exceptionDetails).slice(0, 300)); break; }
  const shot = await send('Page.captureScreenshot', { format: 'jpeg', quality: 92 });
  writeFileSync(join(out, only.length ? `t${t}.jpg` : `${String(k).padStart(5, '0')}.jpg`), Buffer.from(shot.result.data, 'base64'));
}
console.log(times.length, 'frames');
ws.close(); proc.kill();

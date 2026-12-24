// Local playback of NUADA labels, not classifier output.
import { readFileSync, readdirSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import { WebSocketServer, WebSocket } from 'ws';
import assert from 'node:assert/strict';

const root = fileURLToPath(new URL('../', import.meta.url));
const [folder = '../../data/s03/session_01', selection = 'all', trial = '1'] =
  process.argv.slice(2).filter(x => x !== '--test');
const test = process.argv.includes('--test');
const names = { rest:'rest', fist:'fist', open_hand:'open_hand', pinch:'pinch_grasp', point:'pointing' };
const frames = [];
const degrees = 180 / Math.PI;
const angles = selection === 'all' ? ['0', '45', '90'] : [selection];
for (const gesture of Object.keys(names)) for (const angle of angles) {
  const dir = join(resolve(root, folder), gesture);
  const matches = readdirSync(dir).filter(f =>
    f.startsWith(gesture + '_deg' + angle + '_trial' + trial + '_') && f.endsWith('.csv'));
  assert.equal(matches.length, 1, dir + ' için tek kayıt gerekli');
  const [head, ...lines] = readFileSync(join(dir, matches[0]), 'utf8').trim().split(/\r?\n/);
  const columns = head.split(',');
  const rows = lines.map(line => line.split(','));
  assert(rows.length >= 200 && rows.every(r => r[columns.indexOf('gesture_label')] === gesture));
  const channels = ['emg1_raw','emg2_raw','emg3_raw','emg4_raw','ax_g','ay_g','az_g'].map(k => columns.indexOf(k));
  for (let i = 200; i <= rows.length; i += 50) {
    const window = rows.slice(i - 200, i);
    const values = channels.map((c,j) => window.reduce((sum,r) =>
      sum + (j < 4 ? (+r[c]) ** 2 : +r[c]), 0) / window.length);
    assert(values.every(Number.isFinite), 'Eksik veya geçersiz sensör değeri');
    const [x,y,z] = values.slice(4);
    frames.push({ gesture, confidence: 1,
      emg: values.slice(0,4).map(v => Math.sqrt(v) / 4095),
      // NUADA mounting: gravity shifts from +Z to -Y as the forearm rises.
      // Estimate tilt from acceleration only; do not infer heading.
      pitch: degrees * Math.atan2(-y, Math.hypot(x,z)),
      roll: degrees * Math.atan2(x,z), yaw: 0 });
  }
}

const host = '127.0.0.1';
const ws = new WebSocketServer({ host, port: 0, maxPayload: 1024,
  verifyClient: ({origin}) => origin === url });
let url;
await new Promise(resolve => ws.once('listening', resolve));
const endpoint = 'ws://' + host + ':' + ws.address().port;
ws.on('connection', socket => {
  const start = performance.now();
  const timer = setInterval(() => {
    const i = Math.floor((performance.now() - start) / (test ? 1 : 50)) % frames.length;
    if (socket.readyState === WebSocket.OPEN)
      socket.send(JSON.stringify({ ...frames[i], timestamp: Date.now() }));
  }, test ? 5 : 50);
  socket.on('close', () => clearInterval(timer));
});
const vite = await createServer({ root, server:{host, port:5173, open:false},
  plugins:[{ name:'nuada-replay', transformIndexHtml(html) {
    return html.replace('<h2>Gesture</h2>', '<h2>CSV • Kayıt etiketi</h2><p>Model kapalı · Güven sabit · Yaw 0°</p>')
      .replace('</main>', `<div id="replay-imu" class="overlay" style="top:88px;left:16px;background:#0d182be8;padding:12px 14px;border:1px solid #385064;border-radius:12px;font-variant-numeric:tabular-nums">
        <small style="color:#9db6cf">IMU · Ön kol</small>
        <div style="font-size:18px;margin:5px 0">Kol açısı <b id="tilt-value">—</b></div>
        <div style="height:4px;background:#365069;border-radius:4px"><div id="tilt-bar" style="height:100%;background:#50e3bb;border-radius:4px"></div></div>
        <div style="margin-top:7px">Dönüş <b id="roll-value">—</b></div>
        <small id="imu-source"></small>
      </div></main>`)
      .replace('</body>', `<script>
        window.addEventListener('load', () => {
          document.querySelector('[data-mode="live"]').click();
          document.getElementById('ws-url').value = '${endpoint}';
          document.getElementById('ws-connect').click();
        });
      </script></body>`);
  }}] });
await vite.listen();
url = new URL(vite.resolvedUrls.local[0]).origin;
console.log(url, folder, angles.join('/') + '°', 'tur', trial, frames.length, 'paket');
if (test) {
  const { VirtualHand } = await vite.ssrLoadModule('/src/hand/VirtualHand.ts');
  const hand = new VirtualHand();
  const arm = hand.root.getObjectByName('Forearm');
  for (const pitch of [0, 45, 90]) {
    hand.setOrientation({ pitch, roll: 12, yaw: 0 }, 3, true);
    const elbow = arm.localToWorld(arm.position.clone().set(0, -1.1, 0));
    const wrist = hand.pivot.getWorldPosition(elbow.clone());
    assert(elbow.distanceTo(hand.root.position) < 1e-6);
    assert(Math.abs(Math.atan2(wrist.y-elbow.y, wrist.x-elbow.x)*degrees - pitch) < 1e-5);
    assert(hand.pivot.quaternion.angleTo(hand.pivot.quaternion.clone().identity()) < 1e-6);
  }
  console.log('OK: fixed elbow, neutral wrist at 0/45/90 degrees');
  const { parseTelemetry } = await vite.ssrLoadModule('/src/data/DataParser.ts');
  const { GestureController, GESTURE_PROFILES } = await vite.ssrLoadModule('/src/hand/GestureController.ts');
  const controller = new GestureController();
  const client = new WebSocket(endpoint, { origin:url });
  const seen = new Set();
  await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error('Eksik hareket')), 5000);
    let now = 0;
    client.on('error',reject);
    client.on('message', raw => {
      const msg = parseTelemetry(raw.toString());
      assert(msg.ok);
      controller.ingest(msg.telemetry, now += 50);
      const id = names[JSON.parse(raw).gesture];
      if (controller.current === id) {
        assert.deepEqual(controller.targets, GESTURE_PROFILES[id].pose);
        seen.add(id);
      }
      if (seen.size === 5) { clearTimeout(timeout); resolve(); }
    });
  });
  console.log('OK', [...seen]);
  client.close();
  ws.close();
  await vite.close();
}

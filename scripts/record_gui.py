#!/usr/bin/env python3
"""
Nuada kayıt arayüzü. Çalıştır: python3 scripts/record_gui.py  (tarayıcıda http://localhost:8767 açılır)

Kaydı, sırayı, dosya adlarını ve sinyal kontrolünü record_live_emg.py yapar; bu dosya onun sorularını
tarayıcıda butona çevirir ve canlı sinyali gösterir. Açı sadece ekrandadır, CSV'ye ham IMU yazılır.
"""
import argparse, csv, glob, json, math, queue, re, subprocess, sys, threading, time, webbrowser
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import record_live_emg as R

ap = argparse.ArgumentParser(description="Nuada kayıt arayüzü")
ap.add_argument("--mock", action="store_true", help="ESP32 olmadan sahte veriyle dene (mock_data'ya yazar)")
ap.add_argument("--data", help="Kayıt klasörü (varsayılan: data, --mock ile mock_data)")
ap.add_argument("--duration", type=float, default=5.0, help="Kayıt süresi (varsayılan 5 sn)")
ap.add_argument("--trials", type=int, default=2, help="Açı başına tur (varsayılan 2)")
ap.add_argument("--port", type=int, default=8767, help="Sayfanın portu")
ap.add_argument("--no-browser", action="store_true")
A = ap.parse_args()
DATA = Path(A.data) if A.data else Path(__file__).resolve().parent.parent / ("mock_data" if A.mock else "data")
TOTAL = len(R.TARGET_ANGLES) * A.trials * len(R.CORE_GESTURES)
OK_RANGE = {0: (0, 15), 45: (25, 55), 90: (59, 95)}   # 0° duruşundan fark; s07 ve s08'e göre, kesin sınır değil
CHECK_LIMIT = 300                                       # sinyal kontrolü en fazla 5 dk yazsın

cmds = queue.Queue()
raw = deque(maxlen=1000)      # son 1 sn: (emg1..4, ax, ay, az)
pts = deque(maxlen=400)       # grafik: 25 ms'lik tepe değerleri
log = deque(maxlen=60)
S = dict(kind="wait", id=0, msg="ESP32 aranıyor", err="", last=0, hz=0, n=0, ref=None, subject="", session=1)
stop_check = False

class Undo(Exception): pass
class Quit(Exception): pass

def state(kind, **kw):
    for k in ("angle", "trial", "gesture", "effort", "desc", "problem", "t0", "dur", "prompt"): S.pop(k, None)
    S.update(kw, kind=kind, id=S["id"] + 1)

def say(*a, **k):
    text = " ".join(str(x) for x in a)
    log.extend(l for l in text.split("\n") if l.strip(" =-#"))
    print(text, flush=True)

class Tap:
    """Seri portu aynen iletir, geçen paketleri canlı ekran için de okur."""
    def __init__(self, ser): self.ser, self.buf, self.n, self.t = ser, [], 0, time.time()
    def __getattr__(self, name): return getattr(self.ser, name)
    def readline(self):
        if stop_check: raise KeyboardInterrupt
        line = self.ser.readline()
        p = line.split(b",")
        if p[0] == b"DATA" and len(p) == 12:
            try: v = [int(x) for x in p[2:9]]
            except ValueError: return line
            raw.append(v); self.buf.append(v); self.n += 1; S["last"] = time.time()
            if len(self.buf) == 25:
                S["n"] += 1; pts.append([max(x[c] for x in self.buf) for c in range(4)]); self.buf.clear()
        now = time.time()
        if now - self.t >= 1: S["hz"] = round(self.n / (now - self.t)); self.n, self.t = 0, now
        return line

def gravity():
    last = list(raw)[-200:]
    return [sum(v[i] for v in last) / len(last) / R.ACCEL_SCALE for i in (4, 5, 6)] if len(last) == 200 else None

def angle_from_ref():
    a, b = gravity(), S["ref"]
    if not a or not b: return None
    n = math.hypot(*a) * math.hypot(*b)
    return round(math.degrees(math.acos(max(-1, min(1, sum(x * y for x, y in zip(a, b)) / n))))) if n else None

def saved_ref(folder):
    """Yarıda kalmış oturumda 0° referansını kayıtlı 0° dosyalarından al."""
    means = []
    for f in folder.glob("*/*_deg0_*.csv"):
        with f.open(encoding="utf8") as h: rows = [[float(r[k]) for k in ("ax_g", "ay_g", "az_g")] for r in csv.DictReader(h)]
        if rows: means.append([sum(c) / len(rows) for c in zip(*rows)])
    return [sum(c) / len(means) for c in zip(*means)] if means else None

def plugged():
    if A.mock: return False
    for d in glob.glob("/sys/class/power_supply/*"):
        try:
            if Path(d, "type").read_text().strip() == "Mains" and Path(d, "online").read_text().strip() == "1": return True
        except OSError: pass
    return False

def folder(): return DATA / S["subject"] / f"session_{S['session']:02d}"
def files(): return sorted(folder().glob("*/*.csv"), key=lambda f: f.name[-19:]) if S["subject"] else []

def wait_cmd(tap):
    """Düğme beklerken seri portu okumaya devam et; eski ekrana ait tıklamaları yok say."""
    while True:
        tap.readline()
        try: c = cmds.get_nowait()
        except queue.Empty: continue
        if c["a"] == "ref": S["ref"] = gravity()
        elif c["id"] == S["id"]: return c

def make_input(tap):
    def ask(prompt=""):
        L = sys._getframe(1).f_locals
        if "BAŞLAMAK" in prompt: return ""
        info = {k: L[k] for k in ("angle", "trial", "gesture", "effort") if k in L}
        if prompt.startswith("Kol "): state("angle", angle=L["angle"], desc=R.ANGLE_DESCRIPTIONS[L["angle"]])
        elif prompt.startswith("»"): state("gesture", desc=L["g_desc"], **info)
        elif prompt.startswith("Tekrar"): state("retake", problem=L["problem"], **info)
        else: state("other", prompt=prompt)
        kind = S["kind"]
        while True:
            c = wait_cmd(tap)
            if c["a"] == "quit": raise Quit
            if c["a"] == "undo" and kind != "retake": raise Undo
            if c["a"] == "keep" and kind == "retake": return "k"
            if c["a"] == "go":
                if kind != "retake" and plugged(): continue
                if kind == "angle" and L["angle"] == 0: S["ref"] = gravity() or S["ref"]
                state("busy", **info); return ""
    return ask

original_record = R.record_trial
def record(ser, path, gesture, duration, **kw):
    state("rec", gesture=gesture, angle=kw.get("angle", 0), trial=kw.get("trial_idx", 1), effort=kw.get("effort"), t0=time.time(), dur=duration)
    return original_record(ser, path, gesture, duration, **kw)

def undo_last():
    f = max(files(), key=lambda f: f.stat().st_mtime, default=None)
    if f:
        f.rename(f"{f}.rejected"); say(f"[GERİ ALINDI] {f.name} -> .rejected, yeniden alınacak.")

def guided(tap):
    while True:
        try:
            R.run_guided_protocol(tap, S["subject"], str(DATA), trials_per_angle=A.trials, trial_duration=A.duration, session=S["session"])
            state("done"); return
        except Undo: undo_last()

def signal_check(tap):
    global stop_check
    path = DATA / f"unlabeled_deg0_trial1_{datetime.now():%Y%m%d_%H%M%S}.csv"
    threading.Thread(target=check_timer, args=(S["id"] + 1,), daemon=True).start()
    state("check", t0=time.time())
    try: original_record(tap, str(path), "unlabeled", 0)
    finally: stop_check = False
    say(f"[SİNYAL KONTROLÜ] kaydedildi: {path.name}")

def check_timer(i):
    global stop_check
    time.sleep(CHECK_LIMIT)
    if S["id"] == i: stop_check = True

def worker():
    R.print, R.record_trial = say, record
    while True:
        tap = None
        try:
            if A.mock: dev = R.MockSerialDevice()
            else:
                port = R.find_serial_port()
                if not port: S["err"] = "ESP32 bağlı değil"; time.sleep(.5); continue
                dev = R.BufferedSerial(R.serial.Serial(port, 115200, timeout=1.0)); time.sleep(1)
            tap = Tap(dev); R.input = make_input(tap); S["err"] = ""; state("start")
            while True:
                c = wait_cmd(tap)
                try:
                    if c["a"] == "check": signal_check(tap); state("start")
                    elif c["a"] == "undo" and S["kind"] == "done": undo_last(); guided(tap)
                    elif c["a"] == "quit": state("start")
                    elif c["a"] == "start" and not plugged():
                        S.update(subject=c["subject"], session=c["session"]); S["ref"] = saved_ref(folder()) or S["ref"]; log.clear(); guided(tap)
                except Quit: say("Oturum durduruldu. Aynı kodla başlatınca kaldığı yerden devam eder."); state("start")
                except SystemExit as e: say(f"[HATA] {e}"); state("start", problem=str(e))
        except Exception as e:
            say(f"[HATA] {type(e).__name__}: {e}"); S["err"] = f"Bağlantı koptu: {e}"; state("wait"); time.sleep(1)
        finally:
            if tap:
                try: tap.close()
                except Exception: pass

def subjects():
    out = {}
    for d in sorted(DATA.glob("s[0-9]*")):
        out[d.name] = {s.name[-2:].lstrip("0"): len(list(s.glob("*/*.csv"))) for s in sorted(d.glob("session_*"))}
    nums = [int(m[1]) for m in (re.fullmatch(r"s(\d+)", k) for k in out) if m]
    return dict(all=out, next=f"s{max(nums, default=1) + 1:02d}", total=TOTAL, mock=A.mock, gestures=R.CORE_GESTURES, angles=R.TARGET_ANGLES, trials=A.trials)

def live(since):
    d = {k: S.get(k) for k in ("kind", "id", "angle", "trial", "gesture", "effort", "desc", "problem", "prompt", "subject", "session", "n", "dur")}
    age = time.time() - S["last"]
    d["err"] = S["err"] or ("Veri gelmiyor" if age > 2 and S["kind"] not in ("busy", "wait") else "")
    d["hz"] = S["hz"]; d["el"] = time.time() - S["t0"] if S.get("t0") else 0
    k = S["n"] - since; d["pts"] = list(pts)[-k:] if 0 < k <= 400 else list(pts) if k else []
    v = list(raw); d["lv"] = None
    if len(v) == 1000:
        d["lv"] = []
        for c in range(4):
            ch = [x[c] for x in v]; ph = [sum(ch[p::20]) / 50 for p in range(20)]; m = sum(ph) / 20
            d["lv"].append([round(math.sqrt(sum((x - ph[i % 20]) ** 2 for i, x in enumerate(ch)) / 1000) * 3300 / 4095, 1),
                            round(math.sqrt(sum((p - m) ** 2 for p in ph) / 20) * 3300 / 4095, 1), round(max(ch) * 3.3 / 4095, 2)])
    d["deg"] = angle_from_ref(); d["range"] = OK_RANGE.get(S.get("angle")); d["plug"] = plugged(); d["log"] = list(log)[-14:]
    d["files"] = [f.name for f in files()]
    return d

PAGE = r'''<!doctype html><html lang=tr><meta charset=utf-8><meta name=viewport content="width=device-width"><title>Nuada kayıt</title><style>
*{box-sizing:border-box}body{font:16px system-ui;margin:0;background:#11151b;color:#e8ecf1}main{max-width:1200px;margin:auto;padding:14px}[hidden]{display:none!important}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.card{background:#1b222c;border-radius:12px;padding:16px;margin:10px 0}
button,input,select{font:inherit;padding:10px 16px;border-radius:8px;border:1px solid #4a586b;background:#232d3a;color:inherit}button{cursor:pointer}button:disabled{opacity:.4}
.big{background:#2b6be0;border:0;font-weight:700;font-size:20px;padding:14px 26px}#st{margin-left:auto}#title{font-size:38px;font-weight:700;line-height:1.15}#desc{font-size:19px;color:#c3cfdd;margin:8px 0 14px}
#plug{background:#8a2626;font-weight:700}#grid{display:grid;grid-template-columns:1fr 290px;gap:12px}@media(max-width:800px){#grid{grid-template-columns:1fr}}
canvas{width:100%;height:84px;background:#171d26;border-radius:8px;display:block;margin:3px 0 9px}#deg{font-size:54px;font-weight:700}table{border-collapse:collapse;font-size:14px}td,th{padding:3px 6px;text-align:center}
pre{white-space:pre-wrap;font-size:13px;color:#b5c2d1;margin:0}.bad{color:#ff8a8a}.ok{color:#6fdc98}.warn{color:#ffc35c}small{color:#9fb0c3}#bar{height:10px;background:#2b3441;border-radius:5px;overflow:hidden}#bar i{display:block;height:100%;background:#ff6b6b}</style>
<main><div class=row><b>Nuada kayıt</b><span id=who></span><span id=st></span></div>
<div id=plug class=card hidden>⚠ Laptop fişte. Pedler takılıyken fişi çek. Çekmeden kayıt başlamaz.</div>
<div class=card><div id=title></div><div id=desc></div><div id=bar hidden><i></i></div>
<div class=row id=form>Denek <input id=sub size=6> Oturum <input id=ses type=number min=1 value=1 style="width:80px"><button class=big id=start>Kayda başla</button><button id=check>Sinyal kontrolü</button></div><p id=info></p>
<div class=row><button class=big id=go></button><button id=keep>Bu kaydı kabul et (K)</button><button id=undo>Son kaydı geri al</button><button id=quit>Oturumdan çık</button></div></div>
<div id=grid><div class=card id=plots></div><div><div class=card><small>Kol açısı (0° duruşundan fark)</small><div id=deg></div><div id=degt></div><button id=ref>Şu anki duruşu 0° say</button></div>
<div class=card><b id=cnt></b><table id=tb></table></div></div></div><div class=card><small>Terminal çıktısı</small><pre id=log></pre></div></main><script>
const $=i=>document.getElementById(i),C=['#4aa3ff','#ffb347','#5fd38a','#e77bd8'],M=['yumruk','başparmak','parmak açma','bilek + serçe'],
G={rest:'DİNLEN',fist:'YUMRUK',open_hand:'PARMAKLARI AÇ',pinch:'BAŞPARMAK + İŞARET SIKIŞTIR',point:'İŞARET PARMAĞINI UZAT'},g2={rest:'din',fist:'yum',open_hand:'aç',pinch:'sık',point:'işa'},
E={moderate:'RAHAT EFOR',strong:'GÜÇLÜ EFOR',natural:'DOĞAL EFOR',none:'eli tamamen gevşet'},P=[];let n=0,D={},I=null;
for(let i=0;i<4;i++){let d=document.createElement('div');d.innerHTML='<span></span><canvas width=1000 height=84></canvas>';$('plots').append(d)}
const post=(a,x={})=>fetch('/cmd',{method:'POST',headers:{'X-Nuada':'1'},body:JSON.stringify({a,id:D.id,...x})});
async function subs(f){I=await(await fetch('/subjects')).json();if(f)$('sub').value=I.next;info()}
function info(){if(!I)return;let s=$('sub').value.trim().toLowerCase(),o=I.all[s],k=$('ses').value,c=o&&o[k]||0,t='',b=false;
if(!/^s\d\d+$/.test(s)||s=='s01'){t='Kod s09 gibi olmalı (s01 pilot).';b=true}else if(!o)t='Yeni kişi, '+I.total+' kayıt alınacak.';
else{t=s+' zaten var ('+Object.entries(o).map(([a,b])=>'oturum '+a+': '+b+'/'+I.total).join(', ')+'). ';if(c>=I.total){t+='Bu oturum tamam.';b=true}else t+=c?'Eksik '+(I.total-c)+' kayıt alınacak.':'Bu oturumda kayıt yok, '+I.total+' kayıt alınacak. Aynı kişi olduğundan emin ol.'}
$('info').textContent=t;$('info').className=b?'bad':o?'warn':'ok';$('start').disabled=b||D.plug||!!D.err}
$('sub').oninput=$('ses').oninput=info;$('start').onclick=()=>post('start',{subject:$('sub').value.trim().toLowerCase(),session:+$('ses').value});$('check').onclick=()=>post('check');
$('go').onclick=()=>D.kind=='check'?post('endcheck'):post('go');$('keep').onclick=()=>post('keep');$('quit').onclick=()=>post('quit');$('ref').onclick=()=>post('ref');
$('undo').onclick=()=>{let f=D.files.at(-1);if(f&&confirm('Geri alınsın mı?\n'+f+'\nDosya silinmez, .rejected olur ve yeniden çekilir.'))post('undo')};
onkeydown=e=>{if(e.repeat||e.target.tagName=='INPUT')return;if(e.key=='Enter'&&['angle','gesture','retake','other'].includes(D.kind)){e.preventDefault();post('go')}if(e.key.toLowerCase()=='k'&&D.kind=='retake')post('keep')};
function screen(){let k=D.kind,t='',s='',go='';
if(k=='start'){t='Yeni oturum';s=D.problem||'Önce sinyal kontrolü, sonra kayıt.'}
if(k=='check'){t='Sinyal kontrolü '+Math.floor(D.el)+' sn';s='Gevşe, yumruk, başparmağı bastır, parmakları aç, bileği avuca bük + serçe, sonra kol 0° / 45° / 90°. Aralarda dinlen.';go='Bitir'}
if(k=='angle'){t='Kolu '+D.angle+'° yap';s=D.desc+(D.angle==0?'. Basınca bu duruş 0° sayılır.':'');go='Kol hazır (Enter)'}
if(k=='gesture'||k=='retake'||k=='rec'||k=='busy')t=(D.gesture?(G[D.gesture]||D.gesture):'Hazırlanıyor')+(D.effort&&D.gesture?' · '+E[D.effort]:'');
if(k=='gesture'){s=D.desc;go='Kaydet (Enter)'}if(k=='rec'){s='KAYIT ALINIYOR, sabit tut  '+Math.max(0,D.dur-D.el).toFixed(1)}if(k=='busy')s='Kontrol ediliyor';
if(k=='retake'){s='⚠ '+D.problem;go='Tekrar al (Enter)'}if(k=='done'){t='Bitti 🎉';s='Pedleri çıkarmadan önce kayıtları kontrol ettir.'}if(k=='wait'){t='Bekleniyor';s=D.err}if(k=='other'){t='Devam';s=D.prompt;go='Devam (Enter)'}
$('title').textContent=t;$('desc').textContent=s;$('desc').className=k=='retake'||D.problem?'warn':'';$('bar').hidden=k!='rec';$('bar').firstChild.style.width=Math.min(100,100*D.el/(D.dur||1))+'%';
$('form').hidden=$('info').hidden=k!='start';$('go').hidden=!go;$('go').textContent=go;$('go').disabled=D.plug&&k!='retake'&&k!='check';$('keep').hidden=k!='retake';
$('undo').hidden=!(['angle','gesture','done'].includes(k)&&D.files.length);$('quit').hidden=!['angle','gesture','retake','done','other'].includes(k);$('ref').hidden=k=='rec'}
async function tick(){try{let o=D.kind;D=await(await fetch('/live?'+n)).json();if(D.n<n)P.length=0;n=D.n;P.push(...D.pts);while(P.length>400)P.shift();
if(D.kind=='start'&&o!='start')subs(!o||o=='wait'||o=='done');screen();info();
$('st').textContent=D.err||'● '+D.hz+' Hz';$('st').className=D.err||D.hz<950?'bad':'ok';$('plug').hidden=!D.plug;$('who').textContent=(I&&I.mock?'SAHTE VERİ  ':'')+(D.kind!='start'&&D.subject?D.subject+' · oturum '+D.session:'');
[...$('plots').children].forEach((e,i)=>{let x=e.lastChild.getContext('2d'),m=Math.max(300,...P.map(p=>p[i])),l=D.lv&&D.lv[i];x.clearRect(0,0,1000,84);x.fillStyle=C[i];P.forEach((p,j)=>x.fillRect(j*2.5,83-p[i]/m*80,2,p[i]/m*80+1));
e.firstChild.innerHTML=`<b style="color:${C[i]}">CH${i+1}</b> ${M[i]} ${l?`· kas <b>${l[0].toFixed(1)} mV</b> · <span class="${l[1]>15?'bad':''}">50 Hz ${l[1].toFixed(1)}</span> · tepe ${l[2].toFixed(2)} V`:''}`});
let r=D.range,d=D.deg;$('deg').textContent=d==null?'–':d+'°';let q=r&&d!=null?(d>=r[0]&&d<=r[1]):null;$('deg').className=q==null?'':q?'ok':'warn';
$('degt').textContent=d==null?'0° duruşu henüz alınmadı':r?(q?'Hedef '+D.angle+'°, normal aralıkta':'Hedef '+D.angle+'°, normali '+r[0]+'-'+r[1]+'°. Kolu ve MPU bandını kontrol et'):'';
if(I){let f=D.files;$('cnt').textContent=f.length+' / '+I.total+' kayıt';let h='<tr><th>'+I.gestures.map(g=>'<th>'+g2[g]).join('');for(let a of I.angles)for(let t=1;t<=I.trials;t++)h+=`<tr><td>${a}° t${t}`+I.gestures.map(g=>'<td>'+(f.some(x=>x.startsWith(`${g}_deg${a}_trial${t}_`))?'✅':D.angle==a&&D.trial==t&&D.gesture==g?'▶':'·')).join('');$('tb').innerHTML=h}
$('log').textContent=D.log.join('\n')}catch(e){console.error(e);$('st').textContent='Program kapalı';$('st').className='bad'}setTimeout(tick,120)}subs(true).then(tick)</script></html>'''

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, b, t="application/json"):
        b = b if isinstance(b, bytes) else json.dumps(b).encode()
        self.send_response(200); self.send_header("Content-Type", t + "; charset=utf-8"); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p, _, q = self.path.partition("?")
        if p == "/": self.out(PAGE.encode(), "text/html")
        elif p == "/subjects": self.out(subjects())
        elif p == "/live": self.out(live(int(q or 0)))
        else: self.send_error(404)
    def do_POST(self):
        global stop_check
        if self.path != "/cmd" or self.headers.get("X-Nuada") != "1": return self.send_error(403)
        c = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if c.get("a") == "start" and (not re.fullmatch(r"s\d{2,}", c.get("subject", "")) or c["subject"] == "s01" or not int(c.get("session") or 0) >= 1):
            return self.send_error(400)
        if c.get("a") == "endcheck": stop_check = S["kind"] == "check"
        else: cmds.put(c)
        self.out({})

if __name__ == "__main__":
    if not A.mock:
        if R.serial is None: sys.exit("pyserial yok: pip install pyserial")
        try: busy = subprocess.run(["pgrep", "-f", "python.*(record_live_emg|kas_testi).py"], capture_output=True, text=True).stdout.strip()
        except OSError: busy = ""
        if busy: sys.exit("Terminal kaydı ya da kas testi açık. Önce onu Ctrl+C ile kapat (aynı portu kullanıyorlar).")
    DATA.mkdir(parents=True, exist_ok=True)
    try: srv = ThreadingHTTPServer(("127.0.0.1", A.port), H)
    except OSError: sys.exit(f"Arayüz zaten açık: http://localhost:{A.port}")
    threading.Thread(target=worker, daemon=True).start()
    print(f"Arayüz: http://localhost:{A.port}   (kapatmak için Ctrl+C)", flush=True)
    if not A.no_browser: webbrowser.open(f"http://localhost:{A.port}")
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nKapatıldı.")

"""Drive a ROM in EmuX (headless Chrome, CDP) through a script of steps and screenshot along the way.
Usage: drive_rom.py <base> <profile> <rom> <out_prefix> <steps.json> [store]
steps: [["wait", seconds], ["press", "start"|"1"|"3"|"up"|..., hold_s, after_s], ["shot", "name"], ["state", "label"],
        ["save", slot], ["load", slot], ["eval", "js"]]
'store' (default yes) fetches /__rom/<rom> into EmuX's DB first; pass 'nostore' to reuse the profile's copy."""
import base64, os
import json
import subprocess
import sys
import time
import urllib.request

import websocket

REPO = os.environ.get('CORE_REPO', 'stable')
RENDER = os.environ.get('RENDER', 'w2d')
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
base, profile, rom, out, steps_path = sys.argv[1:6]
store = (sys.argv[6] if len(sys.argv) > 6 else 'store') == 'store'
steps = json.load(open(steps_path))
port = 9342
proc = subprocess.Popen([CHROME, '--headless=new', f'--remote-debugging-port={port}', f'--user-data-dir={profile}',
                         '--no-first-run', '--window-size=430,932', '--autoplay-policy=no-user-gesture-required', 'about:blank'],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
seq = 0
ws = None


def connect():
    global ws
    for _ in range(50):
        try:
            page = next(t for t in json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json')) if t['type'] == 'page')
            ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=1)
            return
        except Exception:
            time.sleep(0.2)


def handle(msg):
    if msg.get('method') == 'Runtime.exceptionThrown':
        d = msg['params']['exceptionDetails']
        text = (d.get('exception', {}).get('description') or d.get('text'))
        if 'ReferenceError' not in text:
            print('[exception]', text[:300])


def call(method, params=None, limit=900):
    global seq
    seq += 1
    my = seq
    ws.send(json.dumps({'id': my, 'method': method, 'params': params or {}}))
    end = time.time() + limit
    while time.time() < end:
        try:
            msg = json.loads(ws.recv())
        except websocket.WebSocketTimeoutException:
            continue
        handle(msg)
        if msg.get('id') == my:
            return msg.get('result', {})
    return {}


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            handle(json.loads(ws.recv()))
        except websocket.WebSocketTimeoutException:
            pass


def ev(expr, limit=900):
    r = call('Runtime.evaluate', {'expression': expr, 'returnByValue': True, 'awaitPromise': True}, limit)
    return r.get('result', {}).get('value', r.get('exceptionDetails', {}).get('exception', {}).get('description'))


def shot(name):
    data = ev("(() => { try { return canvas.toDataURL('image/png'); } catch (e) { return 'ERR ' + e; } })()")
    if not data or not str(data).startswith('data:image/png'):
        print('[shot fail]', name, str(data)[:120]); return
    open(f'{out}_{name}.png', 'wb').write(base64.b64decode(data.split(',', 1)[1]))
    print('[shot]', name)


STATE = "JSON.stringify({core: isConfig && isConfig.id, running: isRunning, w: canvas.width, h: canvas.height, title0: title0.textContent, log: log.textContent})"

try:
    connect()
    for d in ('Runtime.enable', 'Page.enable'):
        call(d)
    call('Page.navigate', {'url': base + '/'})
    for _ in range(30):
        pump(1)
        if ev('!!navigator.serviceWorker.controller'):
            break
    pump(6)
    call('Runtime.enable')
    pump(2)
    if store:
        print('setup:', ev(f"""(async () => {{
            localStorage.setItem('core_repo', '{REPO}'); localStorage.setItem('render', '{RENDER}');
            const data = await (await fetch('/__rom/{rom}')).arrayBuffer();
            await emuxDB(data, '{rom}');
            return 'stored ' + data.byteLength;
        }})()"""))
    ev("localStorage.setItem('render', '" + RENDER + "'); localStorage.setItem('core_repo', '" + REPO + "'); 1")
    if os.environ.get('LOCAL_CORE'):
        print('local core:', ev("(() => { const f = window.fetch; window.fetch = (u, o) => f(String(u).includes('" + os.environ['LOCAL_CORE'] + "') ? '/__rom/" + os.environ.get('LOCAL_CORE_FILE', os.environ['LOCAL_CORE']) + "' : u, o); return 'on'; })()"))
    ev(f"loadGame('{rom}'); 1")
    for step in steps:
        kind = step[0]
        if kind == 'wait':
            pump(step[1])
        elif kind == 'press':
            hold = step[2] if len(step) > 2 else 0.15
            after = step[3] if len(step) > 3 else 1.0
            ev(f"buttonPress('{step[1]}'); 1"); pump(hold); ev(f"buttonUnpress('{step[1]}'); 1"); pump(after)
        elif kind == 'shot':
            shot(step[1])
        elif kind == 'state':
            print(step[1], ev(STATE))
        elif kind == 'save':
            print('save', step[1], ev(f"(async () => {{ await saveState({step[1]}); return 'ok'; }})()"))
        elif kind == 'load':
            print('load', step[1], ev(f"(async () => {{ await loadState({step[1]}); return 'ok'; }})()"))
        elif kind == 'dumpram':
            data = ev("(() => { const r = new Uint8Array(Module.HEAPU8.buffer, Module._retro_get_memory_data(2), Module._retro_get_memory_size(2)); let s = ''; for (let i = 0; i < r.length; i += 0x8000) s += String.fromCharCode.apply(null, r.subarray(i, i + 0x8000)); return btoa(s); })()")
            open(step[1], 'wb').write(base64.b64decode(data)); print('dumped', step[1])
        elif kind == 'profile':                      # ["profile", "js to run while profiling", "out.json"]
            call('Profiler.enable'); call('Profiler.setSamplingInterval', {'interval': 100}); call('Profiler.start')
            print('profile run', ev(step[1]))
            prof = call('Profiler.stop')['profile']
            json.dump(prof, open(step[2], 'w')); print('profile saved', step[2])
        elif kind == 'pageshot':
            r = call('Page.captureScreenshot', {'format': 'png'})
            open(f'{out}_{step[1]}.png', 'wb').write(base64.b64decode(r['data'])); print('[pageshot]', step[1])
        elif kind == 'eval':
            print('eval', ev(step[1]))
finally:
    proc.terminate()

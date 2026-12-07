"""Drive EmuX in Safari (macOS) through safaridriver (WebDriver on 127.0.0.1:4444).
Usage: safari_drive.py <base_url> <rom> <core_file_or_-> <js_file> [store]
Loads EmuX, optionally stores /__rom/<rom> in its DB, swaps the PS1 core for /__rom/<core_file>, starts the game,
waits 40 s, then runs the async JS in <js_file> (it must evaluate to a promise) and prints the result."""
import json, sys, time, urllib.request

base, rom, core, js_file = sys.argv[1:5]
store = len(sys.argv) > 5 and sys.argv[5] == 'store'
D = 'http://127.0.0.1:4444'


def req(method, path, body=None, timeout=1200):
    r = urllib.request.Request(D + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                               headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(r, timeout=timeout))['value']


sid = req('POST', '/session', {'capabilities': {'alwaysMatch': {'browserName': 'safari'}}})['sessionId']
S = f'/session/{sid}'
try:
    req('POST', S + '/timeouts', {'script': 1200000, 'pageLoad': 120000})
    req('POST', S + '/url', {'url': base + '/'})
    run = lambda js: req('POST', S + '/execute/sync', {'script': js, 'args': []})
    arun = lambda js: req('POST', S + '/execute/async', {'script': 'const done = arguments[arguments.length - 1]; Promise.resolve(' + js + ').then(v => done(String(v)), e => done("ERR " + e));', 'args': []})
    for _ in range(60):
        time.sleep(1)
        try:
            if run('return !!navigator.serviceWorker.controller && typeof loadGame === "function"'): break
        except Exception:
            pass
    time.sleep(4)
    print('ua:', run('return navigator.userAgent'))
    if store:
        print('store:', arun(f"(async () => {{ const d = await (await fetch('/__rom/{rom}')).arrayBuffer(); await emuxDB(d, '{rom}'); return 'stored ' + d.byteLength; }})()"))
    run("localStorage.setItem('render', 'w2d'); localStorage.setItem('core_repo', 'stable'); return 1")
    if core != '-':
        run("const f = window.fetch; window.fetch = (u, o) => f(String(u).includes('ps1.zip') ? '/__rom/" + core + "' : u, o); return 1")
    run(f"loadGame('{rom}'); return 1")
    time.sleep(40)
    print('state:', run("return JSON.stringify({running: isRunning, core: isConfig && isConfig.tag, rec: typeof Module._emux_rec_mode})"))
    print('result:', arun(open(js_file).read().strip().rstrip(';')))
finally:
    req('DELETE', S)

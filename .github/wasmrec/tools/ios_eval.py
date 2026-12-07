"""Evaluate JS in the iPhone EmuX tab through pymobiledevice3's CDP server (127.0.0.1:9222).
Usage: ios_eval.py '<js expression>' [timeout_s]   (promises are awaited)"""
import json, sys, urllib.request
import websocket
expr = sys.argv[1]; limit = float(sys.argv[2]) if len(sys.argv) > 2 else 60
page = next(t for t in json.load(urllib.request.urlopen('http://127.0.0.1:9222/json')) if t['type'] == 'page' and 'emux.io.vn' in t.get('url', ''))
ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=limit)
ws.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate', 'params': {'expression': expr, 'returnByValue': True, 'awaitPromise': True}}))
while True:
    m = json.loads(ws.recv())
    if m.get('id') == 1:
        r = m.get('result', {})
        print(r.get('result', {}).get('value', r))
        break

"""Read the EmuX black box from the Cloudflare worker and summarise it.
Usage: blackbox_read.py [list | <session prefix> | last] [--delete]
Each session is a series of <session>_NNN.json parts (300 one-second samples each): time, average and worst core
time per frame (ms), frames run, requestAnimationFrame count and widest gap (ms), lowest audio backlog and how
often it ran nearly dry, deltas of the PS1 recompiler counters (Module._emux_rec_diag); plus events and JS errors."""
import json, statistics, sys, time, urllib.parse, urllib.request

API = 'https://emux-cloud.hoangtuanson91.workers.dev'
CODE = 'emux-blackbox'


UA = {'User-Agent': 'emux-blackbox-reader'}


def get(path, raw=False):
    with urllib.request.urlopen(urllib.request.Request(API + path, headers=UA), timeout=60) as r:
        data = r.read()
    return data if raw else json.loads(data)


objects = get(f'/list/{CODE}') or []
names = sorted(o['Key'].split('/')[-1] for o in objects)
sessions = {}
for n in names:
    sessions.setdefault(n.rsplit('_', 1)[0], []).append(n)
arg = sys.argv[1] if len(sys.argv) > 1 else 'last'
if arg == 'list' or not sessions:
    for s, parts in sessions.items():
        print(f'{s}  ({len(parts)} parts)')
    sys.exit(0)
pick = [s for s in sessions if s.startswith(arg)] if arg != 'last' else [sorted(sessions)[-1]]
for s in pick:
    samples, events, head = [], [], None
    for part in sessions[s]:
        d = json.loads(get(f'/get/{CODE}/{urllib.parse.quote(part)}', raw=True))
        head = head or d
        samples += d.get('samples', [])
        events += d.get('events', [])
    fields = head.get('fields', ['time', 'avgMs', 'maxMs', 'frames', 'diag'])
    rows = [dict(zip(fields, x)) for x in samples]
    diag_names = head.get('diag', [])
    print(f'== {s}: {head.get("game")} core {head.get("core")} tag {head.get("tag")} repo {head.get("repo")}')
    print(f'   {head.get("ua", "")[:90]}')
    t0 = (rows[0]['time'] if rows else events[0][0] if events else 0)
    if rows:
        run = [r for r in rows if r['frames']]
        avgs = [r['avgMs'] for r in run] or [0]
        med = statistics.median(avgs)
        print(f'   {len(rows)} s from {time.strftime("%H:%M:%S", time.localtime(t0))}: core avg {statistics.mean(avgs):.2f} ms, median {med:.2f}, '
              f'worst frame {max(r["maxMs"] for r in rows):.1f} ms, seconds with a frame >16 ms: {sum(1 for r in rows if r["maxMs"] > 16)}')
        if 'rafs' in fields:
            rafs = [r['rafs'] for r in run] or [0]
            print(f'   rAF per s: median {statistics.median(rafs):.0f} (30 = low power mode), worst gap {max(r["rafGapMs"] for r in rows)} ms, '
                  f'seconds with audio nearly dry: {sum(1 for r in rows if r["audioStarved"])}')
        slow = [r for r in run if r['avgMs'] > max(2 * med, med + 1.5) or r['maxMs'] > 16 or r.get('rafGapMs', 0) > 100 or r.get('audioStarved', 0)]
        print(f'   notable seconds (slow core, frame >16 ms, rAF gap >100 ms, or audio nearly dry): {len(slow)}')
        for r in slow[:40]:
            d = dict(zip(diag_names, r['diag'])) if r.get('diag') else {}
            keep = {k: v for k, v in d.items() if v and k not in ('frame',)}
            extra = f" rafs {r['rafs']} gap {r['rafGapMs']} audioMin {r['audioMin']} dry {r['audioStarved']}" if 'rafs' in r else ''
            print(f"     +{r['time'] - t0:5d}s avg {r['avgMs']:5.2f} max {r['maxMs']:5.1f} frames {r['frames']:3d}{extra} {keep}")
    if events:
        print(f'   events ({len(events)}):')
        for t, name, detail in events[-60:]:
            print(f'     +{t - t0:5d}s {name} {detail}')
    if '--delete' in sys.argv:
        for part in sessions[s]:
            urllib.request.urlopen(urllib.request.Request(f'{API}/delete/{CODE}/{urllib.parse.quote(part)}', method='DELETE', headers=UA), timeout=60)
        print('   deleted')

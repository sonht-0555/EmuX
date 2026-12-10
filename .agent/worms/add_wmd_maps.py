"""Worms World Party (USA) PS1: every Custom Terrain map (WWP's 18 bitmaps + the 22 that add_armageddon_maps.py added)
replaced by a real Worms W.M.D map, rebuilt from its world file. Same files, same size, so the 339-file table is
untouched. Run it last.

Usage: add_wmd_maps.py <in.bin> <out.bin> [--preview DIR]
Needs Pillow, numpy, scipy, texture2ddecoder and the W.M.D app (/Applications/WormsWMD.app).

- WWP custom map (DATAPSX/WATER/W<n>.IMG): "IMG\\x1a", u32 file size, u8 bpp 8, u8 flags 0x80, u16 colours (64),
  64 x RGB, u16 960, u16 348, 960*348 raw indices; index 0 = transparent (sky/water of the chosen theme).
- W.M.D terrain art: wads_iOS/uidata.toc + uidata_0.wad, "tpage_N.tga" atlases (KTX, ETC2 RGBA). Each atlas holds the
  cut-out terrain pieces of one theme plus their flat collision masks (skipped: no colour variance) and pale blue
  background props (skipped: blue cast). Pieces are scaled down and laid out as ground with gaps plus a few floating
  islands, then quantised to 64 colours.
- Real W.M.D maps (MAPS source "*.wld"): the world file is u32 size + zlib JSON; World.scenegraph Node_[n] with
  WS_SGNodeTexture (one image) or WS_SGNodePrefab (a .lnd/.sld/.bld/.drs JSON prefab of image nodes, the copy whose
  themeID matches), placed by m_FinalPos / m_Angle (deg) / m_Scale, sized by m_Bounds. m_ResID = (type << 16) | id
  from reslist.txt ([TEXTURE] id "file.png" = type 3002; [PREFAB] id type theme name "file"). Images come from the
  tpage atlases by name. Drawn by (m_Tier, m_RenderPriority), then fitted into 960x348 standing on the bottom edge.
- FRONT.BIN: add_armageddon_maps.py's name stub (CAVE_CODE, 17 words) is rewritten so all 40 entries send their text
  by pointer (UI message 0x26); 40 pointers + names go in its name cave (CAVE_NAMES) around the format string,
  which stays where its stub expects it. Missions after the 40 keep string id - 22.
"""
import os
import random
import re
import shutil
import struct
import sys

import numpy as np
import texture2ddecoder
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from add_wmd_sfx_music import Image as Disc, find_file, FRONT_BASE   # noqa: E402

WADS = '/Applications/WormsWMD.app/Wrapper/WormsWMD.app/wads_iOS/'
# Custom Terrain list (40 entries, all replaced): 0..17 = DATAPSX/BITMAPS/<file>.IMG (WWP's own bitmaps, alphabetical =
# list order), 18..39 = DATAPSX/WATER/W0..W21.IMG (add_armageddon_maps.py). (list name, W.M.D source): a real map
# "*.wld" or a tpage atlas to compose from. W.M.D's caverns and jw_island_* maps are seeds for its random landscape
# generator (only RandomStart / Exclusion nodes), so only hand-made maps are used.
BITMAPS = ['ARTCLASS', 'BEACH', 'BIRTHDAY', 'CANYONS', 'CARS', 'FISH', 'FRUIT', 'GUNBOX', 'HOLLAND', 'JUNK', 'SPACE',
           'SQUIGGLE', 'STONES', 'T17LOGO', 'TREASURE', 'VILLAGE', 'WINDMILL', 'WITCH']
SLOTS = ['DATAPSX/BITMAPS/%s.IMG' % b for b in BITMAPS] + ['DATAPSX/WATER/W%d.IMG' % k for k in range(22)]
MAPS = [
    ('Russia Fortress', 'adam_russia_boss.wld'), ('Russia Ring', 'adam_russia_medium.wld'),
    ('Russia Outpost', 'gav_level_rus_01.wld'), ('Russia Cathedral', 'gav_level_rus_02.wld'),
    ('Cool As Ice', 'gav_retro_coolasice.wld'), ('Russia Peaks', 'karl_russia_01.wld'),
    ('Mexico Mesas', 'adam_mexico_challenge.wld'), ('Mexico Arches', 'adam_mexico_hard.wld'),
    ('Mexico Canyon', 'gav_level_mex_01.wld'), ('Steeplejack', 'gav_retro_steeplejack.wld'),
    ('Mexico Towers', 'jax_mexico_medium.wld'), ('Mexico Bridges', 'karl_mexico_02.wld'),
    ('China Junk', 'china.wld'), ('China Pagodas', 'jax_china_challenge.wld'),
    ('China Harbour', 'jax_china_veryeasy.wld'), ('China Temple', 'jax_china_veryhard.wld'),
    ('China Lanterns', 'karl_china_02.wld'), ('China Docks', 'karl_china_03.wld'),
    ('England Hills', 'adam_england_challenge.wld'), ('England Six', 'eng6player.wld'),
    ('England Manor', 'england.wld'), ('England Abbey', 'gav_level_eng_01.wld'),
    ('England Castle', 'gav_level_eng_02.wld'), ('England Green', 'jax_england_veryeasy.wld'),
    ('England Hangar', 'karl_england_01.wld'), ('England Airship', 'karl_england_02.wld'),
    ('Jungle Temple', 'gav_level_jungle_01.wld'), ('Jungle Ruins', 'jax_jungle_hard.wld'),
    ('Jungle Ridge', 'jungle.wld'), ('Jungle Pyramid', 'karl_jungle_example_01.wld'),
    ('Jungle Falls', 'gav_challenge_level_02.wld'),
    ('USA Canyon', 'gav_level_usa_01.wld'), ('USA Quarry', 'gav_level_usa_02.wld'),
    ('USA Bunker', 'jax_usa_challenge.wld'), ('USA Mesa', 'jax_usa_easy.wld'),
    ('USA Frontier', 'jax_usa_veryhard.wld'), ('USA Deathmatch', 'unturned_deathmatch.wld'),
    ('Carentan', 'carentan_level_01.wld'), ('Carentan Town', 'carentan_level_05.wld'),
    ('Match Point', 'match4.wld'),
]
assert len(MAPS) == len(SLOTS) == 40
W, H, IMG_SIZE = 960, 348, 334288
CAVE_CODE, CAVE_NAMES, N_NAMES = 0x800864F0, 0x80086910, 22
PTR_TABLE = CAVE_CODE + 17 * 4 + 25 * 4 + 8      # add_armageddon_maps.py: stub1, theme array, MANHAT, then pointers
FMT = b'WATER\\W%ld.IMG\0'


# ---------------------------------------------------------------- W.M.D atlases
def toc():
    d = open(WADS + 'uidata.toc', 'rb').read(); out = {}
    for m in re.finditer(rb'\xc0\x00\x00\x00\x02\x00\x00\x00([ -~]{3,})\x00', d):
        p = m.start(1) + 0x80
        out[m.group(1).decode()] = struct.unpack_from('<IIIIII', d, p)[1]
    return out


def toc_full():
    d = open(WADS + 'uidata.toc', 'rb').read(); out = {}
    for m in re.finditer(rb'\xc0\x00\x00\x00\x02\x00\x00\x00([ -~]{3,})\x00', d):
        p = m.start(1) + 0x80
        size, off = struct.unpack_from('<II', d, p); dims = struct.unpack_from('<6H', d, p + 24)
        out.setdefault(m.group(1).decode().lower(), []).append((off, size, dims))
    return out


def atlas(off):
    f = open(WADS + 'uidata_0.wad', 'rb'); f.seek(off); h = f.read(64)
    assert h[:4] == b'\xabKTX'
    fmt, = struct.unpack_from('<I', h, 28); w, hh = struct.unpack_from('<II', h, 36); kv, = struct.unpack_from('<I', h, 60)
    f.seek(off + 64 + kv); sz, = struct.unpack('<I', f.read(4)); data = f.read(sz)
    dec = {0x9278: texture2ddecoder.decode_etc2a8, 0x9274: texture2ddecoder.decode_etc2}[fmt]
    return Image.frombytes('RGBA', (w, hh), dec(data, w, hh), 'raw', 'BGRA')


def pieces(atl):
    a = np.array(atl); lab, _ = ndimage.label(ndimage.binary_closing(a[:, :, 3] > 128, iterations=2))
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if w * h < 60000 or w < 150:
            continue
        m = lab[sl] == i + 1; arr = a[sl].copy(); arr[:, :, 3] = np.where(m, arr[:, :, 3], 0)
        rgb = arr[:, :, :3][m].astype(int)
        if rgb.std() < 18:                                   # flat collision mask
            continue
        if m.mean() > 0.95:                                  # opaque rectangle: sky / backdrop painting
            continue
        r, g, b = rgb.mean(0)
        if b > r + 15 and rgb.std(0).mean() < 40:            # pale blue background prop
            continue
        out.append(Image.fromarray(arr))
    return out


def compose(parts, seed):
    rnd = random.Random(seed); canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ground = sorted(parts, key=lambda p: -p.width)
    x = rnd.randint(0, 30)
    while x < W - 40:                                         # ground: pieces along the bottom, small gaps
        p = rnd.choice(ground[:max(4, len(ground) // 2)])
        s = rnd.uniform(0.20, 0.30); p = p.resize((max(1, int(p.width * s)), max(1, int(p.height * s))), Image.LANCZOS)
        if rnd.random() < 0.5:
            p = p.transpose(Image.FLIP_LEFT_RIGHT)
        canvas.alpha_composite(p, (x, H - p.height + rnd.randint(0, 25)))
        x += int(p.width * rnd.uniform(0.75, 1.05))
    for _ in range(3):                                        # floating islands
        p = rnd.choice(parts); s = rnd.uniform(0.10, 0.15)
        p = p.resize((max(1, int(p.width * s)), max(1, int(p.height * s))), Image.LANCZOS)
        canvas.alpha_composite(p, (rnd.randint(40, W - p.width - 40), rnd.randint(30, 150)))
    return canvas


# ---------------------------------------------------------------- real W.M.D maps
_CACHE = {}


def render_world(name, scale=0.25):
    import json, math, zlib
    if not _CACHE:
        _CACHE.update(T=toc_full(), wadf=open(WADS + 'uidata_0.wad', 'rb'), atlases={})
    T, wadf, atlases = _CACHE['T'], _CACHE['wadf'], _CACHE['atlases']
    def raw(e):
        wadf.seek(e[0]); return wadf.read(e[1])
    dec = json.JSONDecoder()
    jl = lambda b: dec.raw_decode(b.decode('latin1').lstrip('\ufeff'))[0]
    res = raw(T['reslist.txt'][0]).decode('latin1')
    tex = {3002 << 16 | int(m.group(1)): m.group(2) for m in re.finditer(r'\[TEXTURE\] (\d+) "([^"]+)"', res)}
    pre = {int(m.group(2)) << 16 | int(m.group(1)): (m.group(5), int(m.group(3)))
           for m in re.finditer(r'\[PREFAB\] (\d+) (\d+) (\d+) "([^"]+)" "([^"]+)"', res)}
    def image(fname):
        es = T.get(fname.lower())
        if not es:
            return None
        off, _, (x, y, w, h, _, _) = es[0]
        if off not in atlases:
            atlases[off] = atlas(off)
        return atlases[off].crop((x, y, x + w, y + h))
    def prefab(fname, theme):
        cands = [jl(raw(e)) for e in T.get(fname.lower(), [])]
        return next((j for j in cands if j['prefab'].get('themeID') == theme), cands[0] if cands else None)
    world = json.loads(zlib.decompress(raw(T[name][0])[4:]).decode('latin1'))
    draws = []
    def walk(sg, place):
        for v in sg.values():
            if not isinstance(v, dict) or 'WS_SGNodeBase' not in v:
                continue
            b = v['WS_SGNodeBase']
            if b.get('m_bInvisible') or not b.get('m_bActive', True):
                continue
            p, bd = b['m_FinalPos'], b['m_Bounds']
            node = place(p['x'], p['y'], b.get('m_Angle', 0.0), b['m_Scale']['x'], b['m_Scale']['y'])
            if 'WS_SGNodeTexture' in v and b['m_ResID'] in tex:
                draws.append((b.get('m_Tier', 0), b.get('m_RenderPriority', 0), tex[b['m_ResID']], node,
                              bd['Right'] - bd['Left'], bd['Top'] - bd['Bottom']))
            elif 'WS_SGNodePrefab' in v and b['m_ResID'] in pre:
                j = prefab(*pre[b['m_ResID']])
                if j:
                    x0, y0, a0, sx0, sy0 = node; r = math.radians(a0)
                    walk(j['scenegraph'], lambda x, y, a, sx, sy: (
                        x0 + x * sx0 * math.cos(r) - y * sy0 * math.sin(r),
                        y0 + x * sx0 * math.sin(r) + y * sy0 * math.cos(r), a + a0, sx * sx0, sy * sy0))
    walk(world['World']['scenegraph'], lambda *n: n)
    xs = [d[3][0] for d in draws]; ys = [d[3][1] for d in draws]; pad = 600
    minx, maxy = min(xs) - pad, max(ys) + pad
    canvas = Image.new('RGBA', (int((max(xs) + pad - minx) * scale), int((maxy - min(ys) + pad) * scale)), (0, 0, 0, 0))
    for _, _, fname, (x, y, a, sx, sy), bw, bh in sorted(draws, key=lambda d: (d[0], d[1])):
        im = image(fname)
        if im is None:
            continue
        im = im.resize((max(1, int(abs(bw * sx) * scale)), max(1, int(abs(bh * sy) * scale))), Image.LANCZOS)
        if sx < 0:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        if sy < 0:
            im = im.transpose(Image.FLIP_TOP_BOTTOM)
        if a:
            im = im.rotate(a, expand=True, resample=Image.BICUBIC)
        layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
        layer.paste(im, (int((x - minx) * scale - im.width / 2), int((maxy - y) * scale - im.height / 2)), im)
        canvas.alpha_composite(layer)
    canvas = canvas.crop(canvas.getbbox())
    s = min((W - 12) / canvas.width, (H - 6) / canvas.height)
    canvas = canvas.resize((int(canvas.width * s), int(canvas.height * s)), Image.LANCZOS)
    out = Image.new('RGBA', (W, H), (0, 0, 0, 0)); out.alpha_composite(canvas, ((W - canvas.width) // 2, H - canvas.height))
    return out


def to_img(canvas):
    arr = np.array(canvas); solid = arr[:, :, 3] > 140
    q = Image.fromarray(arr[:, :, :3]).quantize(63, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    idx = np.array(q).astype(np.uint8) + 1; idx[~solid] = 0
    pal = bytes(q.getpalette()[:63 * 3]).ljust(64 * 3, b'\0')
    body = b'\x08\x80' + struct.pack('<H', 64) + pal + struct.pack('<HH', W, H) + idx.tobytes()
    out = b'IMG\x1a' + struct.pack('<I', 8 + len(body)) + body
    assert len(out) == IMG_SIZE
    return out, idx, pal


def preview(idx, pal, path):
    P = np.array([(40, 60, 110)] + [tuple(pal[i * 3:i * 3 + 3]) for i in range(64)], np.uint8)
    Image.fromarray(P[idx]).save(path)


# ---------------------------------------------------------------- disc
def rename(img, names):
    """All 40 list entries get their text by pointer (UI message 0x26); missions after them as before."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('maps', os.path.join(HERE, 'add_armageddon_maps.py'))
    mp = importlib.util.module_from_spec(spec); spec.loader.exec_module(mp)
    flba, fsize = find_file(img, 'FRONT.BIN')
    orig = img.data(flba, (fsize + 2047) // 2048)[:fsize]; front = bytearray(orig)
    off = lambda a: a - FRONT_BASE
    first = struct.unpack_from('<I', front, off(CAVE_CODE))[0]
    assert first in (0x24E9FF0D, 0x24E9FF1F), 'unexpected name stub (%08x)' % first   # addiu t1,a3,-243 / -225
    fmt_at = front.find(FMT, off(CAVE_NAMES), off(CAVE_NAMES) + 796) - off(CAVE_NAMES)
    assert fmt_at > 0
    tail = (fmt_at + len(FMT) + 3) & ~3; ptrs_at = tail; free2 = ptrs_at + 4 * len(names)
    region = [[0, fmt_at], [free2, 796]]
    blob = bytearray(front[off(CAVE_NAMES):off(CAVE_NAMES) + 796])
    for r in region:
        blob[r[0]:r[1]] = bytes(r[1] - r[0])
    ptrs = []
    for n in names:
        b = n.encode() + b'\0'
        r = next(r for r in region if r[1] - r[0] >= len(b))
        blob[r[0]:r[0] + len(b)] = b; ptrs.append(CAVE_NAMES + r[0]); r[0] += len(b)
    struct.pack_into('<%dI' % len(ptrs), blob, ptrs_at, *ptrs)
    front[off(CAVE_NAMES):off(CAVE_NAMES) + 796] = blob
    hp, lp = mp.hi_lo(CAVE_NAMES + ptrs_at)
    stub = mp.assemble(CAVE_CODE, [
        ('addiu', 't1', 'a3', -225),          # t1 = list index
        ('sltiu', 't0', 't1', len(names)),
        ('beqz', 't0', 'missions'),
        ('nop',),
        ('lui', 't2', hp), ('addiu', 't2', 't2', lp),
        ('sll', 't1', 't1', 2), ('addu', 't2', 't2', 't1'),
        ('lw', 'a3', 0, 't2'),
        ('j', mp.UI_SEND),
        ('addiu', 'a1', 'zero', 0x26),        # UI message 0x26: text by pointer
        ('label', 'missions'),
        ('addiu', 'a3', 'a3', -N_NAMES),      # missions sit N_NAMES lower than their string id
        ('j', mp.UI_SEND),
        ('nop',), ('nop',), ('nop',), ('nop',),
    ])
    assert len(stub) == 17 * 4
    front[off(CAVE_CODE):off(CAVE_CODE) + len(stub)] = stub
    for k in range((fsize + 2047) // 2048):
        chunk = bytes(front[k * 2048:(k + 1) * 2048])
        if chunk != orig[k * 2048:(k + 1) * 2048]:
            img.write_data(flba + k, chunk)


def main(src, dst, preview_dir=None):
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    img = Disc(dst); t = None
    for path, (name, source) in zip(SLOTS, MAPS):
        if source.endswith('.wld'):
            canvas = render_world(source)
        else:
            t = t or toc(); canvas = compose(pieces(atlas(t[source])), 1)
        data, idx, pal = to_img(canvas)
        lba, size = find_file(img, path)
        assert size == IMG_SIZE, (path, size)
        blob = data.ljust((size + 2047) // 2048 * 2048, b'\0')
        for k in range(len(blob) // 2048):
            img.write_data(lba + k, blob[k * 2048:(k + 1) * 2048])
        if preview_dir:
            preview(idx, pal, os.path.join(preview_dir, '%02d_%s.png' % (SLOTS.index(path), name.replace(' ', '_'))))
        print('%-28s <- %-17s %s' % (path, name, source), flush=True)
    rename(img, [n for n, _ in MAPS])
    img.f.close()


if __name__ == '__main__':
    a = sys.argv[1:]
    pv = a[a.index('--preview') + 1] if '--preview' in a else None
    main(a[0], a[1], pv)

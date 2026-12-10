"""Worms World Party (USA) PS1: landscapes built from Worms W.M.D terrain art, put in place of Armageddon maps that
add_armageddon_maps.py added (same file, same size, so the 339-file table is untouched). Run it last.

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
- FRONT.BIN: the list names of the replaced maps live in add_armageddon_maps.py's name blob (CAVE_NAMES, pointer table
  after the theme array in CAVE_CODE); the blob is repacked with the new names and the format string stays put.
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
# (W file number it replaces, list name, W.M.D source: a real map "*.wld" or an atlas to compose from, layout seed)
MAPS = [(1, 'WMD Jungle', 'tpage_4.tga', 3), (2, 'WMD Russia', 'gav_level_rus_01.wld', 0),
        (3, 'WMD Mexico', 'tpage_20.tga', 7)]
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
def render_world(name, scale=0.25):
    import json, math, zlib
    T = toc_full(); wadf = open(WADS + 'uidata_0.wad', 'rb')
    def raw(e):
        wadf.seek(e[0]); return wadf.read(e[1])
    dec = json.JSONDecoder()
    jl = lambda b: dec.raw_decode(b.decode('latin1').lstrip('\ufeff'))[0]
    res = raw(T['reslist.txt'][0]).decode('latin1')
    tex = {3002 << 16 | int(m.group(1)): m.group(2) for m in re.finditer(r'\[TEXTURE\] (\d+) "([^"]+)"', res)}
    pre = {int(m.group(2)) << 16 | int(m.group(1)): (m.group(5), int(m.group(3)))
           for m in re.finditer(r'\[PREFAB\] (\d+) (\d+) (\d+) "([^"]+)" "([^"]+)"', res)}
    atlases = {}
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
def rename(img, new):
    flba, fsize = find_file(img, 'FRONT.BIN')
    front = bytearray(img.data(flba, (fsize + 2047) // 2048)[:fsize])
    off = lambda a: a - FRONT_BASE
    ptrs = list(struct.unpack_from('<%dI' % N_NAMES, front, off(PTR_TABLE)))
    names = [bytes(front[off(p):front.index(b'\0', off(p))]).decode() for p in ptrs]
    old_len = front.find(FMT, off(CAVE_NAMES), off(CAVE_NAMES) + 796) - off(CAVE_NAMES)   # room up to the format string
    assert old_len >= sum(len(n) + 1 for n in names), 'name blob layout changed'
    for k, n in new.items():
        names[k] = n
    blob = b''.join(n.encode() + b'\0' for n in names)
    assert len(blob) <= old_len, 'new names longer than the old ones'
    front[off(CAVE_NAMES):off(CAVE_NAMES) + old_len] = blob.ljust(old_len, b'\0')
    p = CAVE_NAMES
    for i, n in enumerate(names):
        struct.pack_into('<I', front, off(PTR_TABLE) + 4 * i, p); p += len(n) + 1
    orig = img.data(flba, (fsize + 2047) // 2048)[:fsize]
    for k in range((fsize + 2047) // 2048):
        chunk = bytes(front[k * 2048:(k + 1) * 2048])
        if chunk != orig[k * 2048:(k + 1) * 2048]:
            img.write_data(flba + k, chunk)
    return names


def main(src, dst, preview_dir=None):
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    img = Disc(dst); t = toc(); new = {}
    for num, name, page, seed in MAPS:
        canvas = render_world(page) if page.endswith('.wld') else compose(pieces(atlas(t[page])), seed)
        data, idx, pal = to_img(canvas)
        lba, size = find_file(img, 'DATAPSX/WATER/W%d.IMG' % num)
        assert size == IMG_SIZE, size
        blob = data.ljust((size + 2047) // 2048 * 2048, b'\0')
        for k in range(len(blob) // 2048):
            img.write_data(lba + k, blob[k * 2048:(k + 1) * 2048])
        new[num] = name
        if preview_dir:
            preview(idx, pal, os.path.join(preview_dir, 'W%d_%s.png' % (num, name.replace(' ', '_'))))
        print('W%d.IMG <- %s (%s)' % (num, name, page))
    print('list:', ', '.join(rename(img, new)))
    img.f.close()


if __name__ == '__main__':
    a = sys.argv[1:]
    pv = a[a.index('--preview') + 1] if '--preview' in a else None
    main(a[0], a[1], pv)

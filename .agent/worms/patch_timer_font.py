"""Worms World Party (PS1): make the turn-timer digit fonts monospace.
The timer uses four 10-glyph digit fonts (FNT blocks inside every GAME*.BIN). Advance = glyph width + 1, and digits 1 and 2
are 7 px wide while the others are 8, so numbers starting with 1/2 shift 1 px. This widens 1 and 2 to 8 px (a background
column on the left, h0 4 like the other digits), clears one faint anti-alias pixel at the top-left of "2", and repacks the
ten glyph bitmaps with overlaps so they still fit in the original 828 bytes. EDC/ECC of touched sectors is recomputed.
Usage: patch_font.py <in.bin> <out.bin> <files.txt>"""
import shutil
import struct
import sys

SECTOR = 2352
BLOCK_SIG = bytes.fromhex('1a000000464e541a8405000008804000')   # FNT header of the digit fonts (size 0x584, 16 px, 64 colours)
CMAP, RECS, BM, BM_LEN = 0xd0, 0x1d4, 0x24c, 828

f_lut = [0] * 256; b_lut = [0] * 256; edc_lut = [0] * 256
for i in range(256):
    j = ((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF
    f_lut[i] = j; b_lut[i ^ j] = i
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    edc_lut[i] = e


def edc(data):
    e = 0
    for x in data:
        e = (e >> 8) ^ edc_lut[(e ^ x) & 0xFF]
    return e


def ecc_block(sec, major_count, minor_count, major_mult, minor_inc, dest):
    src = sec[0xC:]
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = src[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t; b ^= t; a = f_lut[a]
        a = b_lut[f_lut[a] ^ b]
        sec[dest + major] = a
        sec[dest + major + major_count] = a ^ b


def fix_sector(sec):
    struct.pack_into('<I', sec, 0x818, edc(sec[0x10:0x818]))
    addr = bytes(sec[12:16]); sec[12:16] = b'\0\0\0\0'
    ecc_block(sec, 86, 24, 2, 86, 0x81C)
    ecc_block(sec, 52, 43, 86, 88, 0x8C8)
    sec[12:16] = addr


def superstring(datas, last_rec):
    """Order the glyphs to maximise suffix/prefix overlaps. The 2 bytes before the bitmap area are the high half of the
    last record's offset (always 00 00), so the first glyph may start up to 2 bytes early unless it is that record."""
    n = len(datas)
    ov = [[0] * n for _ in range(n)]
    for a in range(n):
        for c in range(n):
            if a != c:
                A, B = datas[a], datas[c]
                ov[a][c] = next((k for k in range(min(len(A), len(B)) - 1, 0, -1) if A[-k:] == B[:k]), 0)
    pre = [0 if j == last_rec else next((k for k in (2, 1) if datas[j][:k] == b'\0' * k), 0) for j in range(n)]
    dp = [[-1] * n for _ in range(1 << n)]; par = [[None] * n for _ in range(1 << n)]
    for i in range(n):
        dp[1 << i][i] = pre[i]
    for m in range(1 << n):
        for i in range(n):
            if dp[m][i] < 0:
                continue
            for j in range(n):
                if not m >> j & 1 and dp[m][i] + ov[i][j] > dp[m | 1 << j][j]:
                    dp[m | 1 << j][j] = dp[m][i] + ov[i][j]; par[m | 1 << j][j] = i
    full = (1 << n) - 1
    end = max(range(n), key=lambda i: dp[full][i])
    order, m, i = [], full, end
    while i is not None:
        order.append(i); p = par[m][i]; m ^= 1 << i; i = p
    order.reverse()
    offs, pos = {}, -pre[order[0]]
    blob = bytearray(datas[order[0]]); offs[order[0]] = pos; cur = pos + len(datas[order[0]])
    for a, c in zip(order, order[1:]):
        offs[c] = cur - ov[a][c]
        blob += datas[c][ov[a][c]:]
        cur = offs[c] + len(datas[c])
    return bytes(blob), offs


def patch_block(data, b):
    recs = [list(struct.unpack_from('<4HI', data, b + RECS + i * 12)) for i in range(10)]
    bm = b + BM
    glyphs = []
    for i, (h0, yoff, w, h, off) in enumerate(recs):
        d = bytes(data[bm + off:bm + off + w * h])
        if i in (1, 2) and w == 7:
            d = b''.join(b'\0' + d[y * w:(y + 1) * w] for y in range(h))
            recs[i][0], recs[i][2] = 4, 8
        glyphs.append(bytearray(d))
    if glyphs[2][1]:
        glyphs[2][1] = 0                       # faint anti-alias pixel, top-left of "2"
    for i in range(10):
        assert recs[i][2] == 8, 'unexpected digit width'
    blob, offs = superstring([bytes(g) for g in glyphs], last_rec=9)
    start = min(offs.values())
    assert start >= -2 and start + len(blob) <= BM_LEN, (start, len(blob))
    assert data[bm + start:bm] == b'\0' * (-start)
    data[bm + start:bm + start + len(blob)] = blob
    data[bm + start + len(blob):bm + BM_LEN] = b'\0' * (BM_LEN - (start + len(blob)))
    for i in range(10):
        recs[i][4] = offs[i] & 0xFFFFFFFF
        struct.pack_into('<4HI', data, b + RECS + i * 12, *recs[i])
    assert data[bm - 2:bm] == b'\0\0', 'last record offset overlap broken'
    # self-check: every glyph reads back as intended
    for i in range(10):
        off = struct.unpack_from('<i', data, b + RECS + i * 12 + 8)[0]
        assert bytes(data[bm + off:bm + off + len(glyphs[i])]) == bytes(glyphs[i]), f'glyph {i} mismatch'


src, dst, listing = sys.argv[1:4]
files = [(int(l.split()[0]), int(l.split()[1]), l.split()[3]) for l in open(listing) if '/GAME' in l and l.strip().endswith('.BIN')]
shutil.copyfile(src, dst)
with open(dst, 'r+b') as f:
    f.seek(16 * SECTOR); s = bytearray(f.read(SECTOR)); orig = bytes(s); fix_sector(s)
    assert bytes(s) == orig, 'EDC/ECC self-check failed'
    for lba, size, name in files:
        nsec = (size + 2047) // 2048
        data = bytearray()
        for k in range(nsec):
            f.seek((lba + k) * SECTOR + 24); data += f.read(2048)
        before = bytes(data)
        blocks = [i for i in range(size) if data.startswith(BLOCK_SIG, i)]
        if len(blocks) != 4:
            print(f'{name}: {len(blocks)} digit fonts, skipped'); continue
        for b in blocks:
            patch_block(data, b)
        changed = sorted({i // 2048 for i in range(size) if data[i] != before[i]})
        for k in changed:
            f.seek((lba + k) * SECTOR); s = bytearray(f.read(SECTOR))
            s[24:24 + 2048] = data[k * 2048:(k + 1) * 2048]
            fix_sector(s)
            f.seek((lba + k) * SECTOR); f.write(s)
        print(f'{name}: 4 fonts patched at {[hex(b) for b in blocks]}, sectors {changed}')

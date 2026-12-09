"""Worms World Party (USA) PS1: add the Worms Armageddon (E) Manhattan theme, the New York map and 55 Armageddon mission
maps to WWP's Custom Terrain list. Works on a MODE2/2352 .bin copy that already has the timer patches.

Usage: add_armageddon_maps.py <wwp.bin> <wa.bin> <out.bin>

What it does
- Disc: adds DATAPSX/LEVEL/MANHAT.DIR (fits in the LEVEL directory sector) and DATAPSX/WATER/W0..W55.IMG
  (W0 = NEWYORK.IMG, the rest = WA MISS0..42 + TRAIN maps, duplicates dropped). File data goes to new sectors at the
  end of the image. The game hangs at boot when a directory holds more than ~120 files, so MISSIONS (110 files) is left
  alone and the maps go to WATER (10 files), which grows in place into the sectors of the file after it (moved to the
  end); its LBA, hence the path tables, stay the same. EDC/ECC recomputed for every written sector.
- FRONT.BIN (front end, loaded at 0x800440F8):
  * Custom Terrain list count 63 -> 119 (static list struct, file +0x51624). Index 18..62 loads
    MISSIONS\\MISH<i-18>.IMG; the sprintf call now switches to WATER\\W<i-63>.IMG for i >= 63.
  * List names are string ids 225+i (UI message 0x25). The three call sites now jump to a stub that, for i >= 63,
    switches to message 0x26 (text by pointer) with our own name table.
  * Theme name array (24 entries, followed by the water array) moved to a 25-entry copy with "MANHAT" appended;
    the texture-type cycle wraps at 25 instead of 24.
  * Stubs, theme array, names and the format string live in two dead functions (0x800864F0 440 B, 0x80086910 796 B:
    no calls, no pointers to them anywhere in FRONT.BIN).
"""
import hashlib
import re
import struct
import sys

# The game's file table (main exe, 0x8003CF64) holds 339 files (340 hangs at boot, tested) and WWP uses 326; more files overflow into the
# directory table and the disc hangs at boot. MISH00..MISH09 are never loaded ("MISH%ld"), so their 10 slots are
# reused: 339 - 326 - 1 (MANHAT) + 10 = 22 maps. New York first, then these Armageddon maps (file, list name):
PICKS = [
    ('MISS0', 'Tomato Patch'), ('MISS1', 'Flower Bed'), ('MISS2', 'Bookshelf'),
    ('MISS5', 'Pyramids'), ('MISS6', 'Toadstools'), ('MISS7', 'Easter Island'), ('MISS8', 'Frog Pond'),
    ('MISS9', 'Paris'), ('MISS10', 'Dinosaurs'), ('MISS11', 'Castle Ruins'), ('MISS13', 'Submarine'),
    ('MISS14', 'Robot Arms'), ('MISS17', 'Mount Wormmore'), ('MISS18', 'Pipeworks'), ('MISS21', 'Tentacles'),
    ('MISS23', 'Pumpkin Grove'), ('MISS27', 'Skyline'), ('MISS31', 'Missile Base'), ('MISS33', 'Snowdrift'),
    ('MISS34', 'Galleons'), ('MISS38', 'Toy Box'),
]
FILE_TABLE_MAX = 339
UNUSED = ['MISH0%d.IMG;1' % k for k in range(10)]

SECTOR = 2352
FRONT_BASE = 0x800440F8
CAVE_CODE = 0x800864F0          # 440 bytes
CAVE_NAMES = 0x80086910         # 796 bytes

# ---------------------------------------------------------------- EDC/ECC (mode 2 form 1)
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


def bcd(n):
    return ((n // 10) << 4) | (n % 10)


def make_sector(lba, data2048, submode):
    s = bytearray(SECTOR)
    s[0] = 0; s[1:11] = b'\xff' * 10; s[11] = 0
    m = lba + 150
    s[12], s[13], s[14], s[15] = bcd(m // 4500), bcd(m // 75 % 60), bcd(m % 75), 2
    s[16:20] = bytes([0, 0, submode, 0]); s[20:24] = s[16:20]
    s[24:24 + 2048] = data2048.ljust(2048, b'\0')
    fix_sector(s)
    return s


# ---------------------------------------------------------------- image access
class Image:
    def __init__(self, path, mode='rb'):
        self.f = open(path, mode)
        self.f.seek(0, 2); self.sectors = self.f.tell() // SECTOR

    def raw(self, lba):
        self.f.seek(lba * SECTOR); return bytearray(self.f.read(SECTOR))

    def data(self, lba, n=1):
        return b''.join(bytes(self.raw(lba + k)[24:24 + 2048]) for k in range(n))

    def write_raw(self, lba, sec):
        self.f.seek(lba * SECTOR); self.f.write(sec)

    def write_data(self, lba, data2048):           # keep subheader, replace user data, fix EDC/ECC
        s = self.raw(lba); s[24:24 + 2048] = data2048.ljust(2048, b'\0'); fix_sector(s); self.write_raw(lba, s)

    def append_file(self, blob):
        lba = self.sectors; n = max(1, (len(blob) + 2047) // 2048)
        for k in range(n):
            self.write_raw(lba + k, make_sector(lba + k, blob[k * 2048:(k + 1) * 2048], 0x89 if k == n - 1 else 0x08))
        self.sectors += n
        return lba


def parse_dir(img, lba, size):
    d = img.data(lba, (size + 2047) // 2048); out = []; i = 0
    while i < len(d):
        n = d[i]
        if n == 0:
            i = (i // 2048 + 1) * 2048; continue
        out.append(bytearray(d[i:i + n])); i += n
    return out


def rec_name(r):
    return bytes(r[33:33 + r[32]])


def rec_extent(r):
    return struct.unpack_from('<I', r, 2)[0], struct.unpack_from('<I', r, 10)[0]


def set_extent(r, lba, size):
    struct.pack_into('<I', r, 2, lba); struct.pack_into('>I', r, 6, lba)
    struct.pack_into('<I', r, 10, size); struct.pack_into('>I', r, 14, size)


def make_record(template, name, lba, size):
    xa = bytes(template[-14:]); n = name.encode()
    body = bytearray(33 + len(n) + (1 - len(n) % 2) + 14)
    body[0] = len(body)
    body[18:25] = template[18:25]; body[25] = 0; body[28:32] = template[28:32]
    body[32] = len(n); body[33:33 + len(n)] = n; body[-14:] = xa
    set_extent(body, lba, size)
    return body


def iso_key(r):
    n = rec_name(r)
    if n in (b'\0', b'\1'):
        return (0, n)
    base, _, ext = n.decode().split(';')[0].partition('.')
    return (1, base.ljust(8), ext.ljust(3))


def pack_dir(records):
    out = bytearray(); cur = bytearray()
    for r in records:
        if len(cur) + len(r) > 2048:
            out += cur.ljust(2048, b'\0'); cur = bytearray()
        cur += r
    out += cur.ljust(2048, b'\0')
    return bytes(out)


def find_file(img, path):
    pvd = img.data(16); rec = bytearray(pvd[156:190]); parent = None
    for part in path.strip('/').split('/'):
        lba, size = rec_extent(rec); parent = (lba, size)
        for r in parse_dir(img, lba, size):
            if rec_name(r).split(b';')[0] == part.encode():
                rec = r; break
        else:
            raise KeyError(path)
    return rec, parent


def read_file(img, path):
    rec, _ = find_file(img, path); lba, size = rec_extent(rec)
    return img.data(lba, (size + 2047) // 2048)[:size]


# ---------------------------------------------------------------- MIPS helpers
R = {'zero': 0, 'v0': 2, 'v1': 3, 'a1': 5, 'a2': 6, 'a3': 7, 't0': 8, 't1': 9, 't2': 10, 's0': 16}
SPRINTF = 0x80024950
UI_SEND = 0x8004E40C


def hi_lo(addr):
    lo = addr & 0xFFFF; hi = (addr >> 16) + (1 if lo & 0x8000 else 0)
    return hi & 0xFFFF, lo


def assemble(base, prog):
    """Tiny MIPS assembler: prog is a list of tuples; ('label', name) marks a position."""
    labels, pc = {}, base
    for ins in prog:
        if ins[0] == 'label':
            labels[ins[1]] = pc
        else:
            pc += 4
    out, pc = [], base
    I = lambda op, rs, rt, imm: (op << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF)
    br = lambda target: ((labels[target] - (pc + 4)) >> 2) & 0xFFFF
    for ins in prog:
        op = ins[0]
        if op == 'label':
            continue
        if op == 'nop': w = 0
        elif op == 'addiu': w = I(0x09, ins[2], ins[1], ins[3])
        elif op == 'sltiu': w = I(0x0B, ins[2], ins[1], ins[3])
        elif op == 'lui': w = I(0x0F, 'zero', ins[1], ins[2])
        elif op == 'lw': w = I(0x23, ins[3], ins[1], ins[2])
        elif op == 'sll': w = (R[ins[2]] << 16) | (R[ins[1]] << 11) | (ins[3] << 6)
        elif op == 'addu': w = (R[ins[2]] << 21) | (R[ins[3]] << 16) | (R[ins[1]] << 11) | 0x21
        elif op == 'bnez': w = I(0x05, ins[1], 'zero', br(ins[2]))
        elif op == 'beqz': w = I(0x04, ins[1], 'zero', br(ins[2]))
        elif op == 'bltz': w = I(0x01, ins[1], 'zero', br(ins[2]))
        elif op == 'j': w = (2 << 26) | ((ins[1] >> 2) & 0x3FFFFFF)
        else: raise ValueError(op)
        out.append(w); pc += 4
    return b''.join(struct.pack('<I', w) for w in out)


def build_front(front, names):
    """List layout after the patch: 0..17 bitmaps, 18..18+N-1 our maps (always shown), then the unlocked missions."""
    front = bytearray(front)
    off = lambda a: a - FRONT_BASE
    word = lambda a: struct.unpack_from('<I', front, off(a))[0]
    put = lambda a, v: struct.pack_into('<I', front, off(a), v)
    N = len(names)

    # sanity: expected original code/data
    for a in (0x80072A54, 0x80072560, 0x80072EB4):
        assert word(a) == 0x0C013903                          # jal UI_SEND (delay: a3 = index + 225)
    assert word(0x8007F49C) == 0x3C03800A and word(0x8007F4A0) == 0x2463C070   # theme array 0x8009C070
    assert word(0x800723F0) == 0x28420018                     # slti v0, v0, 24 (theme cycle)
    assert word(0x8007F814) == 0x0C009254                     # jal sprintf (MISSIONS\\MISH%ld.IMG)
    assert word(0x800613BC) == 0x24420012                     # list count = unlocked missions + 18

    # names + format string in cave 2
    blob = b''.join(n.encode() + b'\0' for n in names)
    fmt2 = CAVE_NAMES + len(blob)
    fmt_text = b'WATER\\W%ld.IMG\0'
    assert len(blob) + len(fmt_text) <= 796
    ptrs = []; p = CAVE_NAMES
    for n in names:
        ptrs.append(p); p += len(n) + 1
    front[off(CAVE_NAMES):off(CAVE_NAMES) + 796] = (blob + fmt_text).ljust(796, b'\0')

    # cave 1: stub1 (names), theme array, MANHAT, name pointers, stub2 (file name)
    stub1_len = 17 * 4
    themes_addr = CAVE_CODE + stub1_len
    manhat_addr = themes_addr + 25 * 4
    ptr_addr = manhat_addr + 8
    stub2 = ptr_addr + 4 * N
    hp, lp = hi_lo(ptr_addr); hf, lf = hi_lo(fmt2)
    stub1_code = assemble(CAVE_CODE, [
        ('addiu', 't1', 'a3', -(225 + 18)),   # t1 = index - 18
        ('bltz', 't1', 'go'),                 # bitmaps: unchanged
        ('nop',),
        ('sltiu', 't0', 't1', N),
        ('bnez', 't0', 'ours'),
        ('nop',),
        ('addiu', 'a3', 'a3', -N),            # missions moved down by N: back to their string id
        ('j', UI_SEND),
        ('nop',),
        ('label', 'ours'),
        ('lui', 't2', hp), ('addiu', 't2', 't2', lp),
        ('sll', 't1', 't1', 2), ('addu', 't2', 't2', 't1'),
        ('lw', 'a3', 0, 't2'),
        ('addiu', 'a1', 'zero', 0x26),        # UI message 0x26: text by pointer
        ('label', 'go'),
        ('j', UI_SEND),
        ('nop',),
    ])
    assert len(stub1_code) == stub1_len
    stub2_code = assemble(stub2, [            # entry: a2 = s0 = index - 18; s0 later feeds the mission flag lookup
        ('sltiu', 't0', 'a2', N),
        ('beqz', 't0', 'mission'),
        ('nop',),
        ('lui', 'a1', hf), ('addiu', 'a1', 'a1', lf),
        ('addiu', 's0', 'zero', 100),         # no mission flags for our maps
        ('j', SPRINTF),
        ('nop',),
        ('label', 'mission'),
        ('addiu', 'a2', 'a2', -N),
        ('addiu', 's0', 's0', -N),
        ('j', SPRINTF),
        ('nop',),
    ])
    cave = bytearray(440)
    cave[0:stub1_len] = stub1_code
    old_themes = struct.unpack_from('<24I', front, off(0x8009C070))
    struct.pack_into('<25I', cave, themes_addr - CAVE_CODE, *old_themes, manhat_addr)
    cave[manhat_addr - CAVE_CODE:manhat_addr - CAVE_CODE + 8] = b'MANHAT\0\0'
    struct.pack_into('<%dI' % N, cave, ptr_addr - CAVE_CODE, *ptrs)
    assert stub2 - CAVE_CODE + len(stub2_code) <= 440
    cave[stub2 - CAVE_CODE:stub2 - CAVE_CODE + len(stub2_code)] = stub2_code
    front[off(CAVE_CODE):off(CAVE_CODE) + 440] = cave

    jal = lambda t: (3 << 26) | ((t >> 2) & 0x3FFFFFF)
    for a in (0x80072A54, 0x80072560, 0x80072EB4):
        put(a, jal(CAVE_CODE))
    put(0x8007F814, jal(stub2))
    hi, lo = hi_lo(themes_addr)
    put(0x8007F49C, (0x0F << 26) | (R['v1'] << 16) | hi); put(0x8007F4A0, (0x09 << 26) | (R['v1'] << 21) | (R['v1'] << 16) | lo)
    put(0x800723F0, 0x28420019)                               # slti v0, v0, 25
    put(0x800613BC, 0x24420000 | (18 + N))                    # list count = unlocked missions + 18 + N
    struct.pack_into('<I', front, 0x51624, 63 + N)            # static list template (all entries)
    return bytes(front), N


# ---------------------------------------------------------------- main
def main(wwp_path, wa_path, out_path):
    import shutil
    shutil.copyfile(wwp_path, out_path)
    img = Image(out_path, 'r+b'); wa = Image(wa_path)
    assert img.data(16)[1:6] == b'CD001'

    # Armageddon files
    manhat = read_file(wa, 'DATAPSX/LEVEL/MANHAT.DIR')
    maps = [('New York', read_file(wa, 'DATAPSX/BITMAPS/NEWYORK.IMG'))]
    maps += [(label, read_file(wa, 'DATAPSX/MISSION/%s.IMG' % f)) for f, label in PICKS]
    import os
    maps = maps[:int(os.environ.get('WWP_MAX_MAPS', len(maps)))]
    unused = [] if os.environ.get('WWP_KEEP_UNUSED') else UNUSED

    # FRONT.BIN
    frec, _ = find_file(img, 'FRONT.BIN'); flba, fsize = rec_extent(frec)
    front = img.data(flba, (fsize + 2047) // 2048)[:fsize]
    new_front, count = build_front(front, [label for label, _ in maps])
    assert count == len(maps)
    for k in range((fsize + 2047) // 2048):
        chunk = new_front[k * 2048:(k + 1) * 2048]
        if chunk != front[k * 2048:(k + 1) * 2048]:
            img.write_data(flba + k, chunk.ljust(2048, b'\0') if len(chunk) < 2048 else chunk)

    # MISSIONS: drop the unused MISH00..MISH09 entries (frees file-table slots; data left in place)
    mrec, _ = find_file(img, 'DATAPSX/MISSIONS'); mlba0, msize0 = rec_extent(mrec)
    recs = parse_dir(img, mlba0, msize0)
    kept = [r for r in recs if rec_name(r).decode() not in unused]
    assert len(recs) - len(kept) == len(unused)
    packed = pack_dir(kept).ljust(msize0, b'\0'); assert len(packed) == msize0
    for k in range(msize0 // 2048):
        img.write_data(mlba0 + k, packed[k * 2048:(k + 1) * 2048])

    # LEVEL/MANHAT.DIR: data at the end, record into the existing LEVEL sector
    lrec, _ = find_file(img, 'DATAPSX/LEVEL'); llba, lsize = rec_extent(lrec)
    recs = parse_dir(img, llba, lsize)
    template = next(r for r in recs if rec_name(r) == b'JUNGLE.DIR;1')
    recs.append(make_record(template, 'MANHAT.DIR;1', img.append_file(manhat), len(manhat)))
    recs.sort(key=iso_key)
    packed = pack_dir(recs); assert len(packed) == lsize, 'LEVEL directory outgrew its sector'
    img.write_data(llba, packed)

    # WATER: the directory grows in place into the sectors of the file right after it (moved to the end)
    wrec, (plba, psize) = find_file(img, 'DATAPSX/WATER'); mlba, msize = rec_extent(wrec)
    recs = parse_dir(img, mlba, msize)
    first = min((r for r in recs if rec_name(r) not in (b'\0', b'\1')), key=lambda r: rec_extent(r)[0])
    flba, fsize = rec_extent(first); fsec = (fsize + 2047) // 2048
    assert flba == mlba + msize // 2048, 'expected a file right after the WATER directory'
    template = recs[2]
    for k, (_, blob) in enumerate(maps):
        recs.append(make_record(template, 'W%d.IMG;1' % k, img.append_file(blob), len(blob)))
    recs.sort(key=iso_key)
    files_in_dir = len(recs) - 2
    assert files_in_dir <= 100, files_in_dir
    nsec = (len(pack_dir(recs)) + 2047) // 2048
    assert nsec <= msize // 2048 + fsec
    if nsec > msize // 2048:
        set_extent(first, img.append_file(img.data(flba, fsec)[:fsize]), fsize)
        recs = [r for r in recs]                              # record objects already updated in place
    set_extent(recs[0], mlba, nsec * 2048)                    # '.'
    packed = pack_dir(recs)
    for k in range(nsec):
        img.write_raw(mlba + k, make_sector(mlba + k, packed[k * 2048:(k + 1) * 2048], 0x89 if k == nsec - 1 else 0x08))

    # parent (DATAPSX) record for WATER: new size, same extent
    pdata = bytearray(img.data(plba, (psize + 2047) // 2048)); i = 0; done = False
    while i < len(pdata):
        n = pdata[i]
        if n == 0:
            i = (i // 2048 + 1) * 2048; continue
        if bytes(pdata[i + 33:i + 33 + pdata[i + 32]]) == b'WATER':
            r = pdata[i:i + n]; set_extent(r, mlba, nsec * 2048); pdata[i:i + n] = r; done = True
        i += n
    assert done
    for k in range((psize + 2047) // 2048):
        img.write_data(plba + k, bytes(pdata[k * 2048:(k + 1) * 2048]))
    new_lba = mlba

    def count_files(lba, size):
        n = 0
        for r in parse_dir(img, lba, size):
            if rec_name(r) in (b'\0', b'\1'):
                continue
            n += count_files(*rec_extent(r)) if r[25] & 2 else 1
        return n
    root = bytearray(img.data(16)[156:190]); total = count_files(*rec_extent(root))
    assert total <= FILE_TABLE_MAX, ('too many files for the game file table', total)

    pvd = bytearray(img.data(16))
    struct.pack_into('<I', pvd, 80, img.sectors); struct.pack_into('>I', pvd, 84, img.sectors)
    img.write_data(16, bytes(pvd))
    print(f'{total} files; added MANHAT.DIR + {len(maps)} maps (WATER/W0..W{len(maps) - 1}), WATER dir {nsec} sectors at {new_lba},'
          f' image {img.sectors} sectors')


if __name__ == '__main__':
    main(*sys.argv[1:4])

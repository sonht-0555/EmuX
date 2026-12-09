"""Worms World Party (USA) PS1: widen the turn-timer box bitmap from 28x22 to 29x22 so the 17 px digits sit 5 px from
every side (inner width 26 -> 27). The HUD creates the box with bitmap_new(a1=w 28, a2=h 22, a3=8bpp) at 0x80085468.
MODE2/2352 .bin copy, all GAME*.BIN languages, EDC/ECC recomputed. Usage: patch_timer_box.py <in.bin> <out.bin> <files.txt>"""
import shutil, struct, sys

SECTOR = 2352
SIG = bytes.fromhex('1c00052416000624')                                # addiu a1,zero,28; addiu a2,zero,22
NEW = bytes.fromhex('1d00052416000624')                                # addiu a1,zero,29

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
        hits = [i for i in range(size) if data.startswith(SIG, i)]
        if len(hits) != 1:
            print(f'{name}: {len(hits)} matches, skipped'); continue
        off = hits[0]
        data[off:off + len(NEW)] = NEW
        for k in sorted({(off) // 2048, (off + len(NEW) - 1) // 2048}):
            f.seek((lba + k) * SECTOR); s = bytearray(f.read(SECTOR))
            s[24:24 + 2048] = data[k * 2048:(k + 1) * 2048]
            fix_sector(s)
            f.seek((lba + k) * SECTOR); f.write(s)
        print(f'{name}: patched at file +0x{off:x}')

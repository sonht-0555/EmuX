"""Worms World Party (USA) PS1: add 20 Worms W.M.D voice banks, picked at random per match via a new "W.M.D Random" entry
(index 35) in the Options speech list. Run it last, on the image the other Worms scripts produced.

Usage: add_wmd_speech.py <in.bin> <out.bin> [<W.M.D Audio/Mobile dir>]
Needs vgmstream-cli and ffmpeg (brew install vgmstream ffmpeg).

Why it is built this way
- WWP PS1 holds ONE speech bank per match: FRONT.BIN 0x8004F060 loads DATAPSX\\SOUND\\<name>.IDX/.SND by the single index
  options+0x39FC (names table 0x8009BB20), uploads the .SND to SPU RAM, then EFFECT.SND. SPU RAM is 512 KB and
  EFFECT.SND takes 271632 B, so a bank stays <= 232864 B (the biggest stock bank, DANISH).
- The game's file table (SLUS 0x8003CF64) is full after add_armageddon_maps.py (339 files), so no new files: the banks
  are raw sectors after the last sector of the image, read by LBA with SLUS 0x8001BF94(buf, lba, size). Buffers come
  from the same allocator the stock loader uses (0x80019990 on heap *0x8003C72C), so nothing else changes.
- IDX = "SNX\\x1A", count 46, 46 x (offset, rate), end offset. The game copies the rate of every line (GAME 0x8004A51C) and
  plays at that rate (EFFECT.IDX already mixes 4000..22050 Hz), so each bank gets its own rate, up to 22050 Hz.
- The 46 slots are the classic Worms list (Amazing, Boring, Bummer, ... Ow, Oops); W.M.D names its lines by event
  (TurnStart, FireWeapon, ...). SLOTS maps one to the other; slots with the same event share one clip (two IDX entries
  can point at the same offset), which is what makes the long W.M.D lines fit.

FRONT.BIN patch (loaded at 0x800440F8)
- code + data in the dead function 0x800879B8..0x80087C33 (636 B; 0x80087C34 is a live helper, keep it)
- 0x8004F104 / 0x8004F1A4 / 0x8004F1C8: jal to our stubs (IDX load, SND size, SND load). Stubs fall through to the
  stock routines unless options+0x39FC == 35. The bank is chosen once, in the IDX stub, from root counters 1 and 2,
  never the same as the previous pick while FRONT.BIN stays in RAM.
- 0x800608C4: speech list count 35 -> 36. 0x80071EA8: list label (msg 0x25, string id 0xB4+i) -> for i == 35 send
  msg 0x26 (text by pointer) with "W.M.D Random".
"""
import array
import glob
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

WMD_DIR = '/Applications/WormsWMD.app/Wrapper/WormsWMD.app/Audio/Mobile'
BANKS = [  # the 16 team voices (add_wmd_teams.py TEAMS), then 4 more for unknown teams / the random pick
    'Chinese_Female', 'FrenchMale', 'ActionHero', 'WildWest', 'RussianFemale', 'SnobbyLady',
    'ItalianFemale', 'PoorRapper', 'ValleyGirl', 'Pathe', 'WiseProphet', 'ClassicMale', 'ClassicFemale',
    'ArcticExplorer', 'SoulMan', 'AngryScott', 'DrillInstructor', 'Bobby', 'Magician', 'Farmer',
]
# WWP slot (Whisper on ENGLISH.SND) -> W.M.D event
SLOTS = [
    ('Amazing', 'BigDamage'), ('Boring', 'NoAction'), ('Bummer', 'Mistake'), ('Bungee', 'UseRope'),
    ('Bye-bye', 'WormDeath'), ('Collect', 'Crate'), ('Come on then', 'EnemyProximity'), ('Coward', 'Skip'),
    ('Dragon punch', 'FirePunch'), ('Special delivery', 'WeaponDrop'), ('Excellent', 'BigDamage'),
    ('Fatality', 'Domination'), ('Fire', 'FireWeapon'), ('Fireball', 'FirePunch'), ('First blood', 'Firstblood'),
    ('Goodnight', 'HighDamageWeaponA'), ('Hello', 'WormSelect'), ('Hurry', 'FiveSecondsLeft'),
    ("I'll get you", 'DamageInflicted'), ('Incoming', 'Airstrike'), ('Jump', 'Jump'),
    ('Just you wait', 'DamageInflicted'), ('Kamikaze', 'Kamikaze'), ('Laugh', 'NoDamage'), ('Missed', 'WeaponMissed'),
    ('Nooo', 'WaterDeath'), ('Oh dear', 'BazookaMiss'), ('Oi nutter', 'FriendlyFire'), ('Surprise', 'TimedWeapon'),
    ('Ouch', 'FireDamage'), ('Perfect', 'Domination'), ('Revenge', 'RevengeHit'), ('Run away', 'GrenadeLanded'),
    ('Stupid', 'WeaponMissed'), ('Take cover', 'HomingWeapon'), ('Traitor', 'Traitor'), ('Victory', 'Victory'),
    ('Watch this', 'WeaponSwap'), ('What the', 'HighDamageWeaponB'), ('Yes sir', 'WormSelect'),
    ("You'll regret that", 'RevengeHit'), ('Oof', 'WormBounce'), ('Oof', 'WormBounce'), ('Ow', 'FireDamage'),
    ('Ow', 'FireDamage'), ('Oops', 'Mistake'),
]
FALLBACK = ['WormSelect', 'Jump', 'FireDamage']
assert len(SLOTS) == 46

BUDGET = 232864              # biggest stock bank (DANISH): known to fit next to EFFECT.SND in SPU RAM
HALF = 114688                # one W.M.D bank per team colour: two halves (56 sectors each) share BUDGET
NSTOCK = 35                  # stock speech banks (options index 0..34)
PAIR_SECTORS = 1 + 2 * HALF // 2048     # pair block: IDX sector + SND of bank A then bank B
MAX_RATE = 22050
MIN_SPEECH_RATE = 5000     # below this a bank cuts its longest lines instead (PoorRapper fell to 1974 Hz)
TARGET_RMS, MAX_PEAK = 4300, 30000   # W.M.D's own mix: speech sits ~4.6 dB under weapon SFX (user wants the W.M.D balance)
RANDOM_INDEX = 35
LABEL = b'W.M.D Random\0'

SECTOR = 2352
FRONT_BASE = 0x800440F8
CAVE, CAVE_END = 0x800879B8, 0x80087C34
UI_SEND = 0x8004E40C
LOAD_FILE, FILE_SIZE = 0x8001A0D8, 0x8001A1CC
HEAP_ALLOC, READ_LBA, HEAP_PTR = 0x80019990, 0x8001BF94, 0x8003C72C

# ---------------------------------------------------------------- PS1 ADPCM
FILTERS = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def adpcm_encode(pcm):
    """Mono s16 -> SPU ADPCM blocks. Last data block flagged end (0x01), then a silent 0x07 block like the stock banks."""
    if len(pcm) % 28:
        pcm = pcm + [0] * (28 - len(pcm) % 28)
    out = bytearray(); s1 = s2 = 0
    nblk = len(pcm) // 28
    for b in range(nblk):
        x = pcm[b * 28:(b + 1) * 28]
        best = None
        for f, (k1, k2) in enumerate(FILTERS):
            # ideal residual -> shift, then quantize with the real decoder state
            p1, p2, peak = s1, s2, 0
            for v in x:
                r = v - ((p1 * k1 + p2 * k2 + 32) >> 6); peak = max(peak, abs(r)); p2, p1 = p1, v
            shift = 12
            while shift > 0 and peak > (7 << (12 - shift)):
                shift -= 1
            for sh in (shift, max(0, shift - 1)):
                p1, p2, err, nib = s1, s2, 0, []
                for v in x:
                    pred = (p1 * k1 + p2 * k2 + 32) >> 6
                    q = (v - pred) * (1 << sh) / 4096.0
                    n = max(-8, min(7, int(math.floor(q + 0.5))))
                    y = max(-32768, min(32767, ((n << 12) >> sh) + pred))
                    err += (y - v) ** 2; nib.append(n & 15); p2, p1 = p1, y
                if best is None or err < best[0]:
                    best = (err, f, sh, nib, p1, p2)
        _, f, sh, nib, s1, s2 = best
        blk = bytearray(16); blk[0] = (f << 4) | sh; blk[1] = 0x01 if b == nblk - 1 else 0
        for i in range(14):
            blk[2 + i] = nib[2 * i] | (nib[2 * i + 1] << 4)
        out += blk
    out += b'\x00\x07' + b'\x00' * 14
    return bytes(out)


# ---------------------------------------------------------------- W.M.D banks -> WWP IDX/SND
def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def trimmed_pcm(wav, rate, loud=False):
    """Trim silence at both ends, resample, return s16 samples. loud: compress + limit first (W.M.D lines are peaky,
    so peak-capped normalising left them ~1.5 dB quieter than the stock banks; measured 2026-12-09)."""
    af = ('silenceremove=start_periods=1:start_threshold=-45dB,areverse,'
          'silenceremove=start_periods=1:start_threshold=-45dB,areverse,highpass=f=70')
    if loud:
        af += ',acompressor=threshold=0.125:ratio=3:attack=4:release=80:makeup=2,alimiter=limit=0.89:attack=2:release=40'

    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', wav, '-af', af, '-ac', '1', '-ar', str(rate), '-f', 's16le', '-'],
                       check=True, capture_output=True)
    return list(array.array('h', r.stdout))


def normalize(pcm):
    if not pcm:
        return [0] * 28
    rms = math.sqrt(sum(v * v for v in pcm) / len(pcm)) or 1
    g = min(TARGET_RMS / rms, MAX_PEAK / max(1, max(abs(v) for v in pcm)))
    return [max(-32768, min(32767, int(v * g))) for v in pcm]


def build_bank(bank_file, tmp):
    d = os.path.join(tmp, os.path.basename(bank_file)); os.makedirs(d, exist_ok=True)
    run(['vgmstream-cli', '-S', '0', '-o', os.path.join(d, '?n.wav'), bank_file])
    lines = {os.path.basename(p)[:-4]: p for p in glob.glob(os.path.join(d, '*.wav'))}
    # one clip per event: the shortest variant after trimming (measured at the source rate)
    clip_of = {}
    for _, ev in SLOTS:
        if ev in clip_of:
            continue
        for e in [ev] + FALLBACK:
            cands = [n for n in lines if re.fullmatch(e + r'(_\d+)?', n)]
            if cands:
                clip_of[ev] = min(cands, key=lambda n: len(trimmed_pcm(lines[n], 32000))); break
        else:
            raise SystemExit('%s: no line for %s' % (bank_file, ev))
    clips = sorted(set(clip_of.values()))
    lens = {c: len(trimmed_pcm(lines[c], 32000)) / 32000.0 for c in clips}
    secs = sum(lens.values())
    # bytes ~ samples/28*16 + one 16-byte block of padding + one terminator per clip
    room = (HALF - 32 * len(clips)) / 16 * 28            # samples that fit
    rate = min(MAX_RATE, int(room / secs))
    cap = None
    if rate < MIN_SPEECH_RATE:                            # long lines (PoorRapper raps): keep the rate, cut the longest
        rate = MIN_SPEECH_RATE; lo, hi = 0.1, max(lens.values())
        for _ in range(30):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if sum(min(v, mid) for v in lens.values()) * rate <= room * 0.97 else (lo, mid)
        cap = lo
    while True:
        snd = bytearray(); off = {}
        for c in clips:
            pcm = trimmed_pcm(lines[c], rate, loud=True)
            if cap and len(pcm) > cap * rate:
                pcm = pcm[:int(cap * rate)]; fo = int(0.06 * rate)
                pcm = pcm[:-fo] + [int(v * (fo - k) / fo) for k, v in enumerate(pcm[-fo:])]
            off[c] = len(snd); snd += adpcm_encode(normalize(pcm))
        if len(snd) <= HALF:
            break
        if cap:
            cap *= 0.97
        else:
            rate -= 250
    entries = [(off[clip_of[ev]], rate) for _, ev in SLOTS]
    return entries, bytes(snd).ljust(HALF, b'\0'), rate, len(clips) if not cap else '%d (cut at %.1f s)' % (len(clips), cap)


def idx92(a, b, end):
    """92-line IDX: lines 0..45 = team colour A (odd team numbers), 46..91 = B (even; GAME adds 46 to their ids)."""
    out = bytearray(b'SNX\x1a') + struct.pack('<I', 92)
    for o, r in a + b:
        out += struct.pack('<II', o, r)
    return bytes(out + struct.pack('<I', end))


# ---------------------------------------------------------------- CD image (MODE2/2352)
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
    src = sec[0xC:]; size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1); a = b = 0
        for _ in range(minor_count):
            t = src[index]; index += minor_inc
            if index >= size:
                index -= size
            a ^= t; b ^= t; a = f_lut[a]
        a = b_lut[f_lut[a] ^ b]
        sec[dest + major] = a; sec[dest + major + major_count] = a ^ b


def fix_sector(sec):
    struct.pack_into('<I', sec, 0x818, edc(sec[0x10:0x818]))
    addr = bytes(sec[12:16]); sec[12:16] = b'\0\0\0\0'
    ecc_block(sec, 86, 24, 2, 86, 0x81C); ecc_block(sec, 52, 43, 86, 88, 0x8C8)
    sec[12:16] = addr


def bcd(n):
    return ((n // 10) << 4) | (n % 10)


class Image:
    def __init__(self, path):
        self.f = open(path, 'r+b'); self.f.seek(0, 2); self.sectors = self.f.tell() // SECTOR

    def raw(self, lba):
        self.f.seek(lba * SECTOR); return bytearray(self.f.read(SECTOR))

    def data(self, lba, n=1):
        return b''.join(bytes(self.raw(lba + k)[24:2072]) for k in range(n))

    def write_data(self, lba, d):
        s = self.raw(lba); s[24:2072] = d.ljust(2048, b'\0'); fix_sector(s); self.f.seek(lba * SECTOR); self.f.write(s)

    def append(self, blob):
        lba = self.sectors; n = max(1, (len(blob) + 2047) // 2048)
        for k in range(n):
            s = bytearray(SECTOR); s[1:11] = b'\xff' * 10; m = lba + k + 150
            s[12:16] = bytes([bcd(m // 4500), bcd(m // 75 % 60), bcd(m % 75), 2])
            s[16:24] = bytes([0, 0, 0x89 if k == n - 1 else 0x08, 0]) * 2
            s[24:2072] = blob[k * 2048:(k + 1) * 2048].ljust(2048, b'\0'); fix_sector(s)
            self.f.seek((lba + k) * SECTOR); self.f.write(s)
        self.sectors += n
        return lba


def find_file(img, path):
    rec = img.data(16)[156:190]
    for part in path.split('/'):
        lba, size = struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]
        d = img.data(lba, (size + 2047) // 2048); i = 0; rec = None
        while i < len(d):
            n = d[i]
            if n == 0:
                i = (i // 2048 + 1) * 2048; continue
            if d[i + 33:i + 33 + d[i + 32]].split(b';')[0] == part.encode():
                rec = d[i:i + n]; break
            i += n
        if rec is None:
            raise KeyError(path)
    return struct.unpack_from('<I', rec, 2)[0], struct.unpack_from('<I', rec, 10)[0]


# ---------------------------------------------------------------- MIPS
REG = {r: i for i, r in enumerate('zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra'.split())}


def hi_lo(a):
    lo = a & 0xFFFF
    return ((a >> 16) + (1 if lo & 0x8000 else 0)) & 0xFFFF, lo


def assemble(base, prog):
    labels, pc = {}, base
    for ins in prog:
        if ins[0] == ':':
            labels[ins[1]] = pc
        else:
            pc += 4
    out, pc = [], base
    I = lambda op, rs, rt, imm: (op << 26) | (REG[rs] << 21) | (REG[rt] << 16) | (imm & 0xFFFF)
    Rr = lambda rs, rt, rd, fn, sa=0: (REG[rs] << 21) | (REG[rt] << 16) | (REG[rd] << 11) | (sa << 6) | fn
    br = lambda t: ((labels[t] - pc - 4) >> 2) & 0xFFFF
    tgt = lambda t: ((labels[t] if isinstance(t, str) else t) >> 2) & 0x3FFFFFF
    for ins in prog:
        o = ins[0]
        if o == ':':
            continue
        if o == 'nop': w = 0
        elif o == 'addiu': w = I(0x09, ins[2], ins[1], ins[3])
        elif o == 'lui': w = I(0x0F, 'zero', ins[1], ins[2])
        elif o == 'lw': w = I(0x23, ins[3], ins[1], ins[2])
        elif o == 'sw': w = I(0x2B, ins[3], ins[1], ins[2])
        elif o == 'beq': w = I(0x04, ins[1], ins[2], br(ins[3]))
        elif o == 'bne': w = I(0x05, ins[1], ins[2], br(ins[3]))
        elif o == 'sll': w = Rr('zero', ins[2], ins[1], 0x00, ins[3])
        elif o == 'addu': w = Rr(ins[2], ins[3], ins[1], 0x21)
        elif o == 'xor': w = Rr(ins[2], ins[3], ins[1], 0x26)
        elif o == 'subu': w = Rr(ins[2], ins[3], ins[1], 0x23)
        elif o == 'ori': w = I(0x0D, ins[2], ins[1], ins[3])
        elif o == 'andi': w = I(0x0C, ins[2], ins[1], ins[3])
        elif o == 'divu': w = Rr(ins[1], ins[2], 'zero', 0x1B)
        elif o == 'mfhi': w = Rr('zero', 'zero', ins[1], 0x10)
        elif o == 'jr': w = Rr(ins[1], 'zero', 'zero', 0x08)
        elif o == 'j': w = (2 << 26) | tgt(ins[1])
        elif o == 'jal': w = (3 << 26) | tgt(ins[1])
        else: raise ValueError(o)
        out.append(w); pc += 4
    return b''.join(struct.pack('<I', w) for w in out), labels


def patch_front(front, n_banks, stock_base, pair_base):
    front = bytearray(front)
    off = lambda a: a - FRONT_BASE
    word = lambda a: struct.unpack_from('<I', front, off(a))[0]
    put = lambda a, v: struct.pack_into('<I', front, off(a), v)
    jal = lambda t: (3 << 26) | ((t >> 2) & 0x3FFFFFF)
    assert word(0x8004F104) == jal(LOAD_FILE) and word(0x8004F1C8) == jal(LOAD_FILE), 'unexpected FRONT.BIN (IDX/SND load)'
    assert word(0x8004F1A4) == jal(FILE_SIZE), 'unexpected FRONT.BIN (SND size)'
    assert word(0x80071EA8) == jal(UI_SEND) and word(0x80071EAC) == 0x260700B4, 'unexpected FRONT.BIN (speech label)'
    assert word(0x800608C4) == 0x24020023, 'unexpected FRONT.BIN (speech list count)'
    assert word(0x8004F068) == 0x0080A021, 'unexpected FRONT.BIN (s4 = a0 in the speech loader)'

    n_pairs = n_banks * n_banks
    data_size = 4 + len(LABEL)                    # LAST (pair picked last time), label
    last = CAVE_END - ((data_size + 3) & ~3); label = last + 4
    lh, ll = hi_lo(last); sh, sl = hi_lo(label)
    sbh, sbl = hi_lo(stock_base); pbh, pbl = hi_lo(pair_base); hh, hl = hi_lo(HEAP_PTR)
    snd_size = 2 * HALF
    idx_size = 8 + 92 * 8 + 4
    speech = [('lw', 't0', 4, 's4'), ('nop',), ('lw', 't0', 0x39FC, 't0'), ('addiu', 't1', 'zero', RANDOM_INDEX)]
    is_random = lambda fallback: speech + [('bne', 't0', 't1', fallback), ('nop',)]
    pair_lba = [  # t6 = pair_base + LAST * PAIR_SECTORS (113 = 128 - 16 + 1)
        ('lui', 't5', lh), ('lw', 't3', ll, 't5'), ('lui', 't6', pbh), ('addiu', 't6', 't6', pbl),
        ('sll', 't4', 't3', 7), ('addu', 't6', 't6', 't4'), ('sll', 't4', 't3', 4), ('subu', 't6', 't6', 't4'),
        ('addu', 't6', 't6', 't3')]
    assert PAIR_SECTORS == 113
    prog = [
        (':', 'load_idx'), *is_random('stock_idx'),
        ('lui', 't2', 0x1F80), ('lw', 't3', 0x1120, 't2'), ('lw', 't4', 0x1110, 't2'), ('nop',), ('xor', 't3', 't3', 't4'),
        ('addiu', 't4', 'zero', n_pairs), ('divu', 't3', 't4'), ('mfhi', 't3'),
        ('lui', 't5', lh), ('lw', 't6', ll, 't5'), ('nop',),
        ('bne', 't3', 't6', 'picked'), ('nop',),
        ('addiu', 't3', 't3', 1),
        ('bne', 't3', 't4', 'picked'), ('nop',),
        ('addiu', 't3', 'zero', 0),
        (':', 'picked'), ('sw', 't3', ll, 't5'),
        *pair_lba, ('j', 'vload'), ('addiu', 't7', 'zero', idx_size),
        (':', 'stock_idx'),  # stock bank: our 92-line copy of its IDX (both team colours = the same lines)
        ('lui', 't6', sbh), ('addiu', 't6', 't6', sbl), ('addu', 't6', 't6', 't0'),
        ('j', 'vload'), ('addiu', 't7', 'zero', idx_size),
        (':', 'size_snd'), *is_random('stock_size'),
        ('lui', 'v0', snd_size >> 16), ('jr', 'ra'), ('ori', 'v0', 'v0', snd_size & 0xFFFF),
        (':', 'load_snd'), *is_random('stock_load'),
        *pair_lba, ('addiu', 't6', 't6', 1), ('lui', 't7', snd_size >> 16), ('ori', 't7', 't7', snd_size & 0xFFFF),
        (':', 'vload'),     # t6 = lba, t7 = size; a1 = name (allocator tag), same calls as the stock loader
        ('addiu', 'sp', 'sp', -0x28), ('sw', 'ra', 0x24, 'sp'), ('sw', 's0', 0x20, 'sp'), ('sw', 's1', 0x1C, 'sp'),
        ('sw', 's2', 0x18, 'sp'), ('addu', 's0', 't6', 'zero'), ('addu', 's1', 't7', 'zero'),
        ('lui', 't0', hh), ('lw', 'a0', hl, 't0'), ('addu', 'a2', 's1', 'zero'), ('lw', 'a3', 0, 'a0'),
        ('jal', HEAP_ALLOC), ('nop',),
        ('addu', 's2', 'v0', 'zero'), ('addu', 'a0', 'v0', 'zero'), ('addu', 'a1', 's0', 'zero'),
        ('jal', READ_LBA), ('addu', 'a2', 's1', 'zero'),
        ('addu', 'v0', 's2', 'zero'),
        ('lw', 'ra', 0x24, 'sp'), ('lw', 's0', 0x20, 'sp'), ('lw', 's1', 0x1C, 'sp'), ('lw', 's2', 0x18, 'sp'),
        ('jr', 'ra'), ('addiu', 'sp', 'sp', 0x28),
        (':', 'stock_load'), ('j', LOAD_FILE), ('nop',),
        (':', 'stock_size'), ('j', FILE_SIZE), ('nop',),
        (':', 'label'),     # a3 = string id 0xB4 + index (set in the delay slot of the patched jal)
        ('addiu', 't0', 'zero', 0xB4 + RANDOM_INDEX),
        ('bne', 'a3', 't0', 'send'), ('nop',),
        ('lui', 'a3', sh), ('addiu', 'a3', 'a3', sl), ('addiu', 'a1', 'zero', 0x26),
        (':', 'send'), ('j', UI_SEND), ('nop',),
    ]
    code, labels = assemble(CAVE, prog)
    assert CAVE + len(code) <= last, ('cave too small', len(code), last - CAVE)
    assert labels['picked'] == 0x80087A14 and CAVE + 24 == 0x800879D0, 'add_wmd_teams.py anchors moved'
    front[off(CAVE):off(CAVE_END)] = code.ljust(CAVE_END - CAVE, b'\0')
    put(0x8004F104, jal(labels['load_idx']))
    put(0x8004F1A4, jal(labels['size_snd']))
    put(0x8004F1C8, jal(labels['load_snd']))
    put(0x80071EA8, jal(labels['label']))
    put(0x800608C4, 0x24020000 | (RANDOM_INDEX + 1))
    struct.pack_into('<I', front, off(last), 0xFFFFFFFF)
    front[off(label):off(label) + len(LABEL)] = LABEL
    return front


# GAME*.BIN (in-match code, loaded at FRONT_BASE): speech id = slot + 0x5F (0x80081C44, a1 = the worm's team number,
# 1-based). Even team numbers get +46, i.e. the second half of the 92-line IDX. The 5-word helper goes where the
# single-track music call 0x8004BE74 was: that one becomes a 3-word tail call.
GAMES = ['GAME.BIN', 'GAMEDA.BIN', 'GAMEDU.BIN', 'GAMEFR.BIN', 'GAMEGR.BIN', 'GAMEIT.BIN', 'GAMESP.BIN', 'GAMESW.BIN',
         'GAMEUK.BIN', 'GAMEUS.BIN']
SPEECH_ID, SINGLE_TRACK, PLAY_TRACK = 0x80081C44, 0x8004BE74, 0x8004BDD4
SINGLE_STOCK = bytes.fromhex('e8ffbd2701000624' '1000bfaf' '752f010c' '840080ac' '1000bf8f' '00000000' '0800e003' '1800bd27')


def patch_game(img):
    helper = SINGLE_TRACK + 12
    tail, _ = assemble(SINGLE_TRACK, [('addiu', 'a2', 'zero', 1), ('j', PLAY_TRACK), ('sw', 'zero', 0x84, 'a0'),
                                      ('addiu', 'v0', 'v0', -1), ('andi', 'v0', 'v0', 46), ('addu', 'v0', 'v0', 'a2'),
                                      ('jr', 'ra'), ('addiu', 'v0', 'v0', 0x5F), ('nop',)])
    hook, _ = assemble(SPEECH_ID, [('j', helper), ('andi', 'v0', 'a1', 1)])
    stock_id = struct.pack('<2I', 0x03E00008, 0x24C2005F)
    for name in GAMES:
        lba, size = find_file(img, name)
        for at, old, new in ((SINGLE_TRACK, SINGLE_STOCK, tail), (SPEECH_ID, stock_id, hook)):
            o = at - FRONT_BASE; first = o // 2048; n = (o + len(old) - 1) // 2048 - first + 1
            blob = bytearray(img.data(lba + first, n)); k = o - first * 2048
            assert bytes(blob[k:k + len(old)]) == old, (name, hex(at))
            blob[k:k + len(new)] = new
            for j in range(n):
                img.write_data(lba + first + j, bytes(blob[j * 2048:(j + 1) * 2048]))


STOCK_NAMES = ['AFRICAAN', 'AMERICAN', 'ANGSCOTS', 'OZ', 'BROOKLYN', 'BRUMMIE', 'CYBER', 'DANISH', 'JAMES007', 'DUTCH',
               'ENGLISH', 'FINNISH', 'FRENCH', 'GERMAN', 'GOOFED', 'GREEK', 'HISPANIC', 'HUNGRY', 'IRISH', 'ITALIAN',
               'KAMIKAZE', 'KIDZ', 'NORWAY', 'PORT', 'REDNECK', 'RUSHKI', 'RUSSIAN', 'SCOUSE', 'SPANISH', 'SPUSA', 'SUL',
               'STOOGES', 'SWEDISH', 'TYKES', 'WIDEBOY']   # FRONT.BIN names table 0x8009BB20, options index 0..34


def main(src, dst, wmd_dir=WMD_DIR):
    for tool in ('vgmstream-cli', 'ffmpeg'):
        assert shutil.which(tool), tool + ' not found'
    shutil.copyfile(src, dst)
    img = Image(dst)
    assert img.data(16)[1:6] == b'CD001'
    flba, fsize = find_file(img, 'FRONT.BIN')
    front = img.data(flba, (fsize + 2047) // 2048)[:fsize]

    # stock banks: their IDX doubled to 92 lines (both team colours speak the same bank), one sector each
    stock_base = img.sectors
    for name in STOCK_NAMES:
        lba, size = find_file(img, 'DATAPSX/SOUND/%s.IDX' % name)
        d = img.data(lba)[:size]
        assert d[:4] == b'SNX\x1a' and struct.unpack_from('<I', d, 4)[0] == 46, name
        e = [struct.unpack_from('<II', d, 8 + 8 * i) for i in range(46)]
        assert img.append(idx92(e, e, struct.unpack_from('<I', d, 8 + 46 * 8)[0])) == stock_base + STOCK_NAMES.index(name)

    halves = []
    with tempfile.TemporaryDirectory() as tmp:
        for name in BANKS:
            entries, snd, rate, nclips = build_bank(os.path.join(wmd_dir, 'Speech_%s.bank' % name), tmp)
            halves.append((entries, snd))
            print(f'{name:22s} {rate:5d} Hz  {nclips} clips  {len(snd):6d} B', flush=True)
    # every (A, B) pair: IDX sector + SND (A then B); pair p = A * n + B at pair_base + p * PAIR_SECTORS
    pair_base = img.sectors; n = len(BANKS)
    for a in range(n):
        for b in range(n):
            ea, sa = halves[a]; eb, sb = halves[b]
            lba = img.append(idx92(ea, [(o + HALF, r) for o, r in eb], 2 * HALF))
            assert lba == pair_base + (a * n + b) * PAIR_SECTORS
            assert img.append(sa + sb) == lba + 1
    new_front = patch_front(front, n, stock_base, pair_base)
    patch_game(img)

    for k in range((fsize + 2047) // 2048):
        chunk = bytes(new_front[k * 2048:(k + 1) * 2048])
        if chunk != front[k * 2048:(k + 1) * 2048]:
            img.write_data(flba + k, chunk)
    pvd = bytearray(img.data(16))
    struct.pack_into('<I', pvd, 80, img.sectors); struct.pack_into('>I', pvd, 84, img.sectors)
    img.write_data(16, bytes(pvd))
    print(f'{n} banks, {n * n} pairs appended, image {img.sectors} sectors')


if __name__ == '__main__':
    main(*sys.argv[1:4])

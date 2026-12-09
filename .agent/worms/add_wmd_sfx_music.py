"""Worms World Party (USA) PS1: replace the sound effects (EFFECT.IDX/.SND) and the music (MUSIC1/2.XA) with
Worms W.M.D audio (iOS app, FMOD .bank). Everything is rewritten in place: no new file, no LBA read, no PVD change.

Usage: add_wmd_sfx_music.py <in.bin> <out.bin> [<W.M.D Audio/Mobile dir>]
Needs vgmstream-cli, ffmpeg (brew) and psxavenc (WonderfulToolchain/psxavenc; not in brew, build with
  cc -O2 -std=c11 -D_POSIX_C_SOURCE=201112L -D_DARWIN_C_SOURCE -include libavutil/mem.h -Ilibpsxav -I<dir with
  config.h: #define VERSION "git"> $(pkg-config --cflags --libs libavformat libavcodec libavutil libswresample libswscale)
  libpsxav/*.c psxavenc/*.c -lm -o psxavenc). Set PSXAVENC=/path/psxavenc if it is not on PATH.

Sound effects
- EFFECT.IDX = "SNX\\x1A", 94, 94 x (offset | 0x80000000 if loop, rate), end offset. GAME 0x8004A51C copies every line
  to soundobj+0x184+id*8 with sound id = line + 1 (speech lines are 96+). The game plays each line at its own rate.
- SPU RAM: EFFECT.SND (271632 B) is uploaded right after the speech bank (biggest 232864 B), so the new data stays
  <= 271632 B; the file keeps its size (zero padded) and IDX end offset 271632.
- Line meanings are not in the code (the play function 0x8004A9E4 is only reached through a vtable); the labels in
  SFX are best guesses from duration / envelope / spectrum against the Worms Armageddon PC effect names.
  Lines marked None keep the stock ADPCM bytes.
- Every line keeps its stock duration ("plan F"); 4000/6000 Hz lines go to 8000 Hz. Explosions get 1.5x their
  stock length when it still fits. Loudness follows the stock line RMS; when the stock peak would be exceeded the clip is soft-clipped (tanh, drive chosen to reach the stock RMS, at most 8x).
- ADPCM flags like the stock file: loop lines 0x06 on the first block, 0x02 inside, 0x03 on the last; one-shot lines
  0x01 on the last; every line is followed by a silent 0x07 block.

Music
- SLUS 0x8001C8C8 play(track): file MUSIC\\MUSIC<track/9+1>.XA, CD-XA filter file 1, channel track%9 (-1 if track < 9).
  Tracks 1 = menu (MUSIC1 ch0), 2..12 = in-game playlist (GAME 0x8004BFC0 cycles a shuffled list), 13/14 = MUSIC2
  ch4/5 (use unknown). XA = 37.8 kHz stereo 4-bit, 8-sector interleave (sector k carries channel k%8, empty slots are
  file 1 / channel 0 / submode 0 fillers). A channel holds at most sectors/8 sectors (MUSIC1 6018 = 320.9 s, MUSIC2
  5596 = 298.4 s): longer W.M.D themes are cut with a fade.
- The game restarts a track after the time in the FRONT.BIN table 0x8009BEAC (15 x ms, track 0..14): rewritten.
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
PSXAVENC = os.environ.get('PSXAVENC') or shutil.which('psxavenc') or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), 'ext/psxavenc/build/psxavenc')

# line -> W.M.D Gameplay.bank clip (None = keep stock). Comment = guessed stock sound (WA PC name).
SFX = [
    'DynamiteFuse',            # 0  FUSE (loop)
    'WalkExpand',              # 1  Walk-Compress
    'WalkExpand',              # 2  Walk-Expand
    'WormDoubleJump_01',       # 3  WormSpring (jump)
    'WormImpact_01',           # 4  WormLanding
    'WormImpact_03',           # 5  WormImpact
    'HudHighlight',            # 6  CursorSelect
    'PowerUpBar',              # 7  ThrowPowerUp
    'GrenadeThrow',            # 8  ThrowRelease
    'TeleportIn',              # 9  Teleport / RocketPowerUp
    'GrenadeImpactSoil_01',    # 10 GrenadeImpact
    None,                      # 11 short low loop (?)
    'CrateImpactWeap_01',      # 12 CrateImpact
    'JetPackThrustLoop',       # 13 JetPackLoop (loop)
    'BazookaFire',             # 14 RocketRelease
    'AirstrikePassBy_LR',      # 15 Airstrike plane
    'SinkBubbles_01',          # 16 UnderWaterLoop (loop)
    'MineArm',                 # 17 MineArm
    'BlowTorchLoop',           # 18 BlowTorch (loop)
    'FireLoop_Small_01',       # 19 FlameThrowerLoop (loop)
    'CratePickUpWeap',         # 20 Collect
    'FireLoop_Med_01',         # 21 Petrol / fire (loop)
    'BunkerBusterDrillLoop',   # 22 Drill (loop)
    'MineImpactSoil_01',       # 23 MineImpact
    'FireHiss_01',             # 24 Sizzle
    'OilDrumImpact',           # 25 OilDrumImpact
    'BaseballBatImpact',       # 26 BaseBallBatImpact
    'NinjaRopeFire',           # 27 NinjaRopeFire
    'NinjaRopeImpact_01',      # 28 NinjaRopeImpact
    'Kamikaze',                # 29 KamikazeRelease
    'ShotgunReload_01',        # 30 ShotgunReload
    'SheepIdleBaa_01',         # 31 SheepBaa
    'SuperSheepFlapping',      # 32 SuperSheepWhoosh
    'HudHighlight',            # 33 KeyClick
    'SplashLarge_01',          # 34 Splash
    'DPB_SparkLoop_01',        # 35 bright loop (fuse spark?)
    'HomingMissileLockOnTelemetryLoop',  # 36 beep loop (homing?)
    None,                      # 37 4 kHz 2 s loop (?)
    'GirderPlace',             # 38 GirderImpact
    None,                      # 39 ?
    'ParachuteOpen',           # 40 TeamDrop / Parachute
    None,                      # 41 ?
    None,                      # 42 tonal loop (?)
    'HHGHallelujah',           # 43 HolyGrenade
    'UziFireAlt',              # 44 UziFire
    'Explosion_01',            # 45 Explosion1
    'Explosion_03',            # 46 Explosion2
    'Explosion_05',            # 47 Explosion3
    None,                      # 48 ?
    'ShotgunFire_01',          # 49 ShotGunFire
    'StaticWeaponSniperFire_01',  # 50 HandgunFire
    None,                      # 51 walk loop (?)
    None,                      # 52 short noise loop (?)
    'StaticWeaponFlameLoop',   # 53 FlameThrower (loop)
    'MineExplosion',           # 54 small explosion
    'SplashSmall_01',          # 55 Splish
    'BananaBombImpact_01',     # 56 BananaImpact
    'BazookaShellTail',        # 57 noise loop (rocket tail?)
    'BulletImpactSoil_01',     # 58 Ricochet
    'TurnTimeLowTick',         # 59 TimerTick
    'FireIgnite_02',           # 60 WormBurned
    'MiniGun',                 # 61 MiniGunFire
    'MineTick',                # 62 MineTick
    'WormDeath',               # 63 WormPop
    'UziFireAlt',              # 64 gun burst
    'WormSelect',              # 65 WormSelect
    'HotSeatTick',             # 66 WarningBeep
    'CrossImpact',             # 67 CrossImpact
    'MingVaseSmash_01',        # 68 VaseSmash
    'ArmageddonExpl_01',       # 69 Armageddon / Nuke
    'HudOut',                  # 70 KeyErase
    'FirePunchImpact',         # 71 FirePunch impact
    'FirePunchThrow',          # 72 DragonBallRelease
    'FirePunchImpact',         # 73 DragonBallImpact
    'BaseballBatHomeRun',      # 74 BaseBallBatJingle
    'TeleportOut',             # 75 RocketPowerDown / Teleport
    'HHGExpl',                 # 76 HolyGrenadeImpact
    'OldLadyMutter_01',        # 77 OldWoman
    'MineImpactMetal_01',      # 78 MineImpact (metal)
    'HudHighlight',            # 79 LoadingTick
    'CrateImpactHealth_01',    # 80 CrateImpact 2
    'WormImpact_02',           # 81 WormImpact (low)
    'BaseballBatThrow',        # 82 BaseBallBatRelease
    None,                      # 83 squeak (?)
    'WormsSelectTab',          # 84 KeyClick 2
    None,                      # 85 ?
    'HudHighlight',            # 86 CursorSelect beep
    'UP_Impact_01',            # 87 TeamBounce
    'TurnTimeLowTick',         # 88 PauseTick
    'TeleportIn',              # 89 Teleport / HolyDonkey
    'MineTick',                # 90 tick
    None,                      # 91 ?
    None,                      # 92 ?
    None,                      # 93 StartRound / SuddenDeath (?)
]
assert len(SFX) == 94
EXTEND = {45: 1.5, 46: 1.5, 47: 1.5, 54: 1.5, 76: 1.5, 69: 1.3}   # optional extra length while it fits
EFFECT_SIZE = 271632
MIN_RATE = 8000

# track -> (bank, stream name); track 0 is unused
MUSIC = {
    1: ('Mus_Frontend', 'WMD'),
    2: ('Mus_China', None), 3: ('Mus_Forts', None), 4: ('Mus_Mexico', None), 5: ('Mus_Russia', None),
    6: ('Mus_England', None), 7: ('Mus_Space', None), 8: ('Mus_Carentan', None),
    9: ('Mus_Jungle', None), 10: ('Mus_Hell', None), 11: ('Mus_Manhattan', None), 12: ('Mus_SuddenDeath', None),
    13: ('Mus_Frontend', 'RoundResultsMarch'), 14: ('Mus_Frontend', 'RoundResultsWithBanner'),
}
XA_SECTORS_PER_S = 37800 * 2 / (18 * 224)   # 18.75 sectors/s for one 37.8 kHz stereo channel (4032 samples/sector)
FADE_S = 6.0
FRONT_DURATIONS = 0x8009BEAC
FRONT_BASE = 0x800440F8

SECTOR = 2352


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
    """Form 1: EDC + ECC."""
    struct.pack_into('<I', sec, 0x818, edc(sec[0x10:0x818]))
    addr = bytes(sec[12:16]); sec[12:16] = b'\0\0\0\0'
    ecc_block(sec, 86, 24, 2, 86, 0x81C); ecc_block(sec, 52, 43, 86, 88, 0x8C8)
    sec[12:16] = addr


def bcd(n):
    return ((n // 10) << 4) | (n % 10)


def msf(lba):
    m = lba + 150
    return bytes([bcd(m // 4500), bcd(m // 75 % 60), bcd(m % 75), 2])


class Image:
    def __init__(self, path):
        self.f = open(path, 'r+b')

    def raw(self, lba):
        self.f.seek(lba * SECTOR); return bytearray(self.f.read(SECTOR))

    def raw_run(self, lba, n):
        self.f.seek(lba * SECTOR); return self.f.read(n * SECTOR)

    def data(self, lba, n=1):
        return b''.join(bytes(self.raw(lba + k)[24:2072]) for k in range(n))

    def write_data(self, lba, d):
        s = self.raw(lba); s[24:2072] = d.ljust(2048, b'\0'); fix_sector(s); self.f.seek(lba * SECTOR); self.f.write(s)

    def write_raw_run(self, lba, blob):
        self.f.seek(lba * SECTOR); self.f.write(blob)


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


# ---------------------------------------------------------------- SPU ADPCM
FILTERS = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]


def adpcm_decode(b):
    s1 = s2 = 0; out = []
    for i in range(0, len(b), 16):
        h, fl = b[i], b[i + 1]; sh = h & 15; k1, k2 = FILTERS[min(h >> 4, 4)]
        if fl == 7:
            break
        for j in range(28):
            n = (b[i + 2 + j // 2] >> ((j & 1) * 4)) & 15
            n = n - 16 if n >= 8 else n
            v = max(-32768, min(32767, ((n << 12) >> sh) + ((s1 * k1 + s2 * k2 + 32) >> 6)))
            out.append(v); s2, s1 = s1, v
        if fl & 1:
            break
    return out


def adpcm_encode(pcm, loop):
    """Mono s16 (multiple of 28) -> blocks with stock-style flags, then a silent 0x07 block."""
    out = bytearray(); s1 = s2 = 0; nblk = len(pcm) // 28
    for b in range(nblk):
        x = pcm[b * 28:(b + 1) * 28]; best = None
        for f, (k1, k2) in enumerate(FILTERS):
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
                    n = max(-8, min(7, int(math.floor((v - pred) * (1 << sh) / 4096.0 + 0.5))))
                    y = max(-32768, min(32767, ((n << 12) >> sh) + pred))
                    err += (y - v) ** 2; nib.append(n & 15); p2, p1 = p1, y
                if best is None or err < best[0]:
                    best = (err, f, sh, nib, p1, p2)
        _, f, sh, nib, s1, s2 = best
        if loop:
            flag = 0x03 if b == nblk - 1 else (0x06 if b == 0 else 0x02)
        else:
            flag = 0x01 if b == nblk - 1 else 0x00
        blk = bytearray(16); blk[0] = (f << 4) | sh; blk[1] = flag
        for i in range(14):
            blk[2 + i] = nib[2 * i] | (nib[2 * i + 1] << 4)
        out += blk
    out += b'\x00\x07' + b'\x00' * 14
    return bytes(out)


def stats(pcm):
    if not pcm:
        return 1.0, 1
    return math.sqrt(sum(v * v for v in pcm) / len(pcm)) or 1.0, max(abs(v) for v in pcm) or 1


# ---------------------------------------------------------------- tools
def run(cmd, **kw):
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)


def load_pcm(wav, rate):
    """Any audio -> mono s16 at rate."""
    r = run(['ffmpeg', '-v', 'error', '-i', wav, '-ac', '1', '-ar', str(rate), '-f', 's16le', '-'])
    return list(array.array('h', r.stdout))


def trim(pcm, rel_db=-40.0):
    """Cut leading/trailing samples quieter than rel_db below the clip peak."""
    if not pcm:
        return pcm
    th = max(abs(v) for v in pcm) * 10 ** (rel_db / 20)
    a = next((i for i, v in enumerate(pcm) if abs(v) > th), 0)
    b = next((i for i in range(len(pcm) - 1, -1, -1) if abs(pcm[i]) > th), len(pcm) - 1)
    return pcm[a:b + 1]


def stream_index(bank, name):
    n = int(re.search(r'stream count: (\d+)', run(['vgmstream-cli', '-m', bank]).stdout.decode()).group(1))
    for s in range(1, n + 1):
        if re.search(r'stream name: (.*)', run(['vgmstream-cli', '-m', '-s', str(s), bank]).stdout.decode()).group(1).strip() == name:
            return s
    raise KeyError(name)


# W.M.D themes are dense (no quiet passages), so at the stock loudness they sit on top of voices and SFX (user, 2026-12-09:
# "âm thanh nền đang to"). Measured: in-game median stock -20.4 LUFS, W.M.D at the same level; menu track -12.7 LUFS.
MUSIC_OFFSET_DB = {0: -3.0, 1: -3.3}     # dB added to the stock-matched target: 0 = default (tracks 2..14), 1 = menu


def mean_db(wav):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', wav, '-af', 'volumedetect', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    return float(re.search(r'mean_volume: (-?[\d.]+) dB', r).group(1)), float(re.search(r'max_volume: (-?[\d.]+) dB', r).group(1))


def duration(wav):
    return float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', wav]).stdout)


# ---------------------------------------------------------------- sound effects
def build_effect(img, wmd, tmp):
    il, isz = find_file(img, 'DATAPSX/SOUND/EFFECT.IDX'); sl, ssz = find_file(img, 'DATAPSX/SOUND/EFFECT.SND')
    assert ssz == EFFECT_SIZE, ssz
    idx = img.data(il)[:isz]; snd = img.data(sl, (ssz + 2047) // 2048)[:ssz]
    assert idx[:4] == b'SNX\x1a' and struct.unpack_from('<I', idx, 4)[0] == 94
    raw = [struct.unpack_from('<II', idx, 8 + 8 * i) for i in range(94)]
    offs = [o & 0x7FFFFFFF for o, _ in raw]; loops = [o >> 31 for o, _ in raw]; rates = [r for _, r in raw]
    ends = [min([x for x in offs if x > o] + [ssz]) for o in offs]

    def stock_bytes(i):        # stock line up to and including its first 0x07 block
        b = snd[offs[i]:ends[i]]
        for k in range(0, len(b), 16):
            if b[k + 1] == 7:
                return b[:k + 16]
        return b

    d = os.path.join(tmp, 'gameplay'); os.makedirs(d, exist_ok=True)
    print('decode Gameplay.bank ...', flush=True)
    run(['vgmstream-cli', '-S', '0', '-o', os.path.join(d, '?n.wav'), os.path.join(wmd, 'Gameplay.bank')])

    def line(i, ext):
        stock = stock_bytes(i)
        if SFX[i] is None:
            return stock, rates[i], 'stock'
        ref = adpcm_decode(stock); ref_rms, ref_peak = stats(ref)
        dur = len(ref) / rates[i] * (1.0 if loops[i] else ext)
        rate = max(MIN_RATE, rates[i])
        pcm = trim(load_pcm(os.path.join(d, SFX[i] + '.wav'), rate))
        n = max(28, int(dur * rate) // 28 * 28)
        if loops[i]:
            xf = min(len(pcm) // 4, n // 4, int(0.08 * rate))
            if len(pcm) >= n + xf:          # take [xf, xf+n), crossfade its tail into the clip start
                seg = pcm[xf:xf + n]
                for k in range(xf):
                    t = k / xf; p = n - xf + k
                    seg[p] = int(seg[p] * (1 - t) + pcm[k] * t)
            else:                           # short clip: repeat it
                seg = (pcm * (n // max(1, len(pcm)) + 1))[:n]
        else:
            seg = pcm[:n]
            if len(pcm) > n:                # cut: fade the tail
                fo = max(1, min(len(seg) // 3, int(0.05 * rate)))
                for k in range(fo):
                    seg[len(seg) - fo + k] = int(seg[len(seg) - fo + k] * (1 - (k + 1) / fo))
            fi = min(len(seg) // 8, int(0.002 * rate))
            for k in range(fi):
                seg[k] = int(seg[k] * k / fi)
            seg += [0] * ((-len(seg)) % 28)
        rms, peak = stats(seg)
        lim = min(30000, max(ref_peak, 8000) * 1.1)
        g = ref_rms / rms
        if g * peak <= lim:
            seg = [int(v * g) for v in seg]
        else:                               # W.M.D clips have more crest: soft-clip (tanh), drive <= 8x the clean gain
            clip = lambda d: [int(lim * math.tanh(v * d / lim)) for v in seg]
            lo, hi = lim / peak, 8 * lim / peak
            for _ in range(12):             # drive that brings the RMS to the stock line
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if stats(clip(mid))[0] < ref_rms else (lo, mid)
            seg = clip(lo)
        return adpcm_encode(seg, loops[i]), rate, SFX[i]

    cache = {}
    for ext_on in (True, False):
        print('encode SFX (extended explosions: %s) ...' % ext_on, flush=True)
        out = bytearray(); table = []; report = []
        for i in range(94):
            ext = EXTEND.get(i, 1.0) if ext_on else 1.0
            key = (i, ext)
            if key not in cache:
                cache[key] = line(i, ext)
            b, rate, src = cache[key]
            table.append((len(out) | (0x80000000 if loops[i] else 0), rate)); out += b
            report.append((i, src, rate, len(b)))
        if len(out) <= EFFECT_SIZE:
            break
    assert len(out) <= EFFECT_SIZE, len(out)
    new_idx = bytearray(b'SNX\x1a') + struct.pack('<I', 94)
    for o, r in table:
        new_idx += struct.pack('<II', o, r)
    new_idx += struct.pack('<I', EFFECT_SIZE)
    assert len(new_idx) == isz
    img.write_data(il, bytes(new_idx))
    blob = bytes(out).ljust(EFFECT_SIZE, b'\0')
    for k in range((EFFECT_SIZE + 2047) // 2048):
        img.write_data(sl + k, blob[k * 2048:(k + 1) * 2048])
    return len(out), ext_on, report


# ---------------------------------------------------------------- music
def build_music(img, wmd, tmp):
    files = {n: find_file(img, 'MUSIC/MUSIC%d.XA' % n) for n in (1, 2)}
    sectors = {n: files[n][1] // 2048 for n in files}           # ISO size counts 2048 per sector
    assert all(sectors[n] % 8 == 0 for n in sectors)
    # stock loudness and a filler sector template
    stock_db = {}; filler = None
    for n, (lba, _) in files.items():
        x = os.path.join(tmp, 'stock%d.xa' % n)
        with open(x, 'wb') as f:
            for k in range(0, sectors[n], 4096):
                f.write(img.raw_run(lba + k, min(4096, sectors[n] - k)))
        if filler is None:
            with open(x, 'rb') as f:
                for k in range(sectors[n]):
                    f.seek(k * SECTOR); s = f.read(SECTOR)
                    if s[18] == 0:
                        filler = bytearray(s); break
        for ch in range(8):
            track = ch + 1 if n == 1 else 9 + ch
            if track not in MUSIC:
                continue
            w = os.path.join(tmp, 'stock_t%d.wav' % track)
            run(['vgmstream-cli', '-s', str(ch + 1), '-o', w, x])
            stock_db[track] = mean_db(w)[0]
        os.remove(x)
    ingame = 10 * math.log10(sum(10 ** (stock_db[t] / 10) for t in range(2, 13)) / 11)

    durations = [0] * 15
    layout = {1: {}, 2: {}}
    for track, (bank, name) in sorted(MUSIC.items()):
        n, ch = (1, track - 1) if track < 9 else (2, track - 9)
        cap = sectors[n] // 8
        bank_path = os.path.join(wmd, bank + '.bank')
        src = os.path.join(tmp, 'src%d.wav' % track)
        s = stream_index(bank_path, name) if name else 1
        run(['vgmstream-cli', '-s', str(s), '-o', src, bank_path])
        sdur = duration(src)
        limit = (cap - 2) / XA_SECTORS_PER_S - 0.5
        t = min(sdur, limit)
        target = (ingame if 2 <= track <= 12 else stock_db[track]) + MUSIC_OFFSET_DB.get(track, MUSIC_OFFSET_DB[0])
        mdb, pdb = mean_db(src)
        gain = target - mdb
        af = ['volume=%.2fdB' % gain]
        if t < sdur:
            af.insert(0, 'afade=t=out:st=%.3f:d=%.1f' % (t - FADE_S, FADE_S))
        if pdb + gain > -1.5:
            af.append('alimiter=limit=0.7:level=disabled')      # -3 dBFS: XA ADPCM adds ~1.5 dB of overshoot (menu track clipped)
        mid = os.path.join(tmp, 'mid%d.wav' % track)
        run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-t', '%.3f' % t, '-af', ','.join(af), '-ac', '2', '-ar', '37800',
             '-c:a', 'pcm_s16le', mid])
        xa = os.path.join(tmp, 'enc%d.xa' % track)
        print('encode track %d (%s %s) %.1f s -> %.1f s, gain %+.1f dB' % (track, bank, name or '', sdur, t, gain), flush=True)
        run([PSXAVENC, '-q', '-t', 'xacd', '-f', '37800', '-c', '2', '-b', '4', '-F', '1', '-C', str(ch), mid, xa])
        data = open(xa, 'rb').read(); ns = len(data) // SECTOR
        assert ns <= cap, (track, ns, cap)
        layout[n][ch] = data
        durations[track] = int(math.ceil(ns / XA_SECTORS_PER_S)) * 1000
        for p in (src, mid, xa):
            os.remove(p)

    for n, (lba, _) in files.items():
        out = bytearray(sectors[n] * SECTOR)
        for k in range(sectors[n]):
            out[k * SECTOR:(k + 1) * SECTOR] = filler
        for ch, data in layout[n].items():
            for j in range(len(data) // SECTOR):
                k = j * 8 + ch
                out[k * SECTOR:(k + 1) * SECTOR] = data[j * SECTOR:(j + 1) * SECTOR]
        for k in range(sectors[n]):
            out[k * SECTOR + 12:k * SECTOR + 16] = msf(lba + k)   # Form 2 EDC does not cover the header
        img.write_raw_run(lba, bytes(out))

    # FRONT.BIN duration table
    fl, _ = find_file(img, 'FRONT.BIN')
    off = FRONT_DURATIONS - FRONT_BASE; sec, pos = fl + off // 2048, off % 2048
    assert pos + 60 <= 2048
    d = bytearray(img.data(sec))
    old = struct.unpack_from('<15i', d, pos)
    assert old[:2] == (0, 130000) and old[14] == 132000, old
    struct.pack_into('<15i', d, pos, *durations)
    img.write_data(sec, bytes(d))
    return durations, {t: (MUSIC[t], durations[t]) for t in MUSIC}


def main(src, dst, wmd=WMD_DIR):
    for tool in ('vgmstream-cli', 'ffmpeg', 'ffprobe'):
        assert shutil.which(tool), tool + ' missing'
    assert os.path.exists(PSXAVENC), 'psxavenc missing (set PSXAVENC)'
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    img = Image(dst)
    # refuse an image this script already patched: the stock music table is the marker (EFFECT gains are measured
    # against the stock lines, so a second pass would drift)
    fl, _ = find_file(img, 'FRONT.BIN'); off = FRONT_DURATIONS - FRONT_BASE
    old = struct.unpack_from('<15i', img.data(fl + off // 2048), off % 2048)
    if old[:2] != (0, 130000) or old[14] != 132000:
        img.f.close()
        sys.exit('already patched (FRONT music table = %r): run it on the image before this script' % (old,))
    with tempfile.TemporaryDirectory() as tmp:
        size, ext, rep = build_effect(img, wmd, tmp)
        print('EFFECT.SND: %d / %d B (explosions extended: %s)' % (size, EFFECT_SIZE, ext))
        for i, s, r, b in rep:
            print('  line %2d id %2d  %-34s %5d Hz %6d B' % (i, i + 1, s, r, b))
        durations, tracks = build_music(img, wmd, tmp)
        print('music durations (ms):', durations)
    img.f.close()


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:4])

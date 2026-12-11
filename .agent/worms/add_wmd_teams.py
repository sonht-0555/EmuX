"""Worms World Party (USA) PS1: 16 default teams named after Worms W.M.D voice banks, and the W.M.D speech option picks
the bank of the first team in the match (random only when that team is not one of these, e.g. Quick Match).
Run it last, on the image add_wmd_speech.py produced.

Usage: add_wmd_teams.py <in.bin> <out.bin>

How it works (FRONT.BIN, loaded at 0x800440F8)
- Default teams (built when the memory card has no WWP options): 0x80065060 copies a 11-entry table at 0x8009BBC4
  (40 B each: name, 4 worm names, cpu flag, cpu skill, 2 ints, 1 byte) into the 16 roster slots (0x394 B each, at
  *(root+4); name at +3, worms at +0x14/+0x25/+0x36/+0x47, max 16 chars). The new 16-entry table and its strings go in
  the zero-filled preview buffer at 0x8009D410 (11.5 KB, only used later when terrain previews are drawn, so it still
  holds our data when the teams are built at start-up); 0x800650A4/A8 point s0 at it and the loop end goes 440 -> 640 B.
  (First try read the table from a raw sector by LBA at that moment: the read resets the CD while the menu music
  streams and the game hangs. Do not read the disc there.)
- Speech: add_wmd_speech.py's IDX stub picks a random bank when options+0x39FC == 35 ("W.M.D Random"). Its first random
  instruction (0x800879D0) now jumps to `teamvoice` (dead functions 0x800929B8..0x80092ADB): the first roster slot with
  in-use (+0) and in-match (+2) bytes set is hashed (h = h*31 + c over the name) and looked up in our 16 hashes; a hit
  stores that bank as the pick (label `picked`, 0x80087A14), a miss runs the random pick as before.
- Quick Match (0x80075020 builds "Player 1" + "Morning Glory"): both teams now come from two different random roster
  slots (picker in the old default team table 0x8009BBC4, rand 0x80023BB0, roster *(*(0x80093488)+4));
  team and worm names are copied from those slots, and QSLOT (player's slot) makes the voice follow the player's team.
  FRONT.BIN is reloaded after every match, so QSLOT is back to -1 for the next menu visit.
"""
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('maps', os.path.join(HERE, 'add_armageddon_maps.py'))
maps = importlib.util.module_from_spec(spec); spec.loader.exec_module(maps)

FRONT_BASE = 0x800440F8
CAVE_VOICE, CAVE_VOICE_END = 0x800929B8, 0x80092ADC
# Quick Match code lives in the old 11-entry default team table (0x8009BBC4, 440 B), unused once the table moved.
# (Statically "dead" functions at 0x8004F620.. and 0x80054E44.. hang the boot when overwritten: the game reads them.)
CAVE_QA, CAVE_QA_END = 0x8009BBC4, 0x8009BC44       # picker part 1 (128 B)
CAVE_QB, CAVE_QB_END = 0x8009BC44, 0x8009BD7C       # part 2, qname, qcheck, QARR, QSLOT
RAND, STRCPY, CTX = 0x80023BB0, 0x80023D50, 0x80093488
RANDOM_AT, PICKED, PICKED_HI = 0x800879D0, 0x80087A14, 0x8008   # add_wmd_speech.py anchors (checked below)

# add_wmd_speech.py BANKS order
BANKS = ['Chinese_Female', 'FrenchMale', 'SpanishMale', 'BrazilPortugueseMale', 'RussianFemale', 'GermanMale',
         'ItalianFemale', 'PoorRapper', 'HatFilms', 'OutsideXbox', 'AchievementHunters', 'ClassicMale', 'ClassicFemale',
         'ActionHero', 'SoulMan', 'AngryScott', 'DrillInstructor', 'Bobby', 'Magician', 'Farmer']
# (team, voice bank, worms, cpu, skill, ints 2/3, byte) - W.M.D's own pun names where it has them (China, Russia, UK)
TEAMS = [
    ('Far East', 'Chinese_Female', ['Ah Mei Zing', 'Fei Ling', 'Ho Li Kau', 'Mi Pun Chu'], 1, -20, 0, 0, 3),
    ('Tanked Up', 'RussianFemale', ['Ivan Tukilyoo', 'Ikan Pullitov', 'Blowya Soxov', 'Yuri Crass'], 1, -40, 0, 0, 6),
    ('Les Escargots', 'FrenchMale', ['Pierre Pressure', 'Jean Poole', 'Hugo First', 'Sacre Bleu'], 1, -60, 2, 2, 8),
    ('Los Gusanos', 'SpanishMale', ['Juan Shot', 'Juan Moore', 'Paco Lunch', 'Don Quixworm'], 1, -80, 3, 3, 9),
    ('Samba Squad', 'BrazilPortugueseMale', ['Pele Mele', 'Ronaldinworm', 'Carnaval', 'Caipirinha'], 1, -100, 4, 4, 6),
    ('Wurm Kommando', 'GermanMale', ['Hans Down', 'Otto Matic', 'Herr Raising', 'Bratwurm'], 1, -40, 1, 5, 5),
    ('La Famiglia', 'ItalianFemale', ['Mama Mia', 'Al Dente', 'Gary Baldi', 'Pasta La Vista'], 1, -60, 3, 6, 2),
    ('Poor Rappers', 'PoorRapper',     ['MC Wriggle', 'Lil Squirm', 'Worm Shady', 'Notorious WORM'], 1, -80, 0, 1, 0),
    ('Tartan Army', 'AngryScott', ['Hamish', 'Haggis', 'Wee Jock', 'Och Aye'], 0, 0, 0, 0, 7),
    ('Brit Squad', 'Bobby', ['Robin Banks', 'Rusty Nale', 'Bill Ding', 'Hugh Midd'], 0, 0, 0, 0, 1),
    ('The Cavalry', 'DrillInstructor', ['Sarge', 'Trooper', 'Private', 'Monty'], 0, 0, 1, 1, 3),
    ('Boffins', 'SoulMan', ['Hawking', 'Einstein', 'Newton', 'Tesla'], 0, 0, 2, 2, 8),
    ('Hat Films', 'HatFilms', ['Ross', 'Alsmiffy', 'Trott', 'Spiffing'], 0, 0, 3, 3, 9),
    ('Outside Xbox', 'OutsideXbox', ['Andy', 'Mike', 'Jane', 'Ellen'], 0, 0, 4, 4, 6),
    ('Achieve Hunters', 'AchievementHunters', ['Geoff', 'Jack', 'Michael', 'Gavin'], 0, 0, 1, 5, 5),
    ('Magic Circle', 'Magician', ['Ali Kazam', 'Hokus Pokus', 'Presto', 'Bunny Hat'], 0, 0, 3, 6, 2),
]


def name_hash(s):
    h = 0
    for c in s.encode():
        h = (h * 31 + c) & 0xFFFFFFFF
    return h


REG = {r: i for i, r in enumerate('zero at v0 v1 a0 a1 a2 a3 t0 t1 t2 t3 t4 t5 t6 t7 s0 s1 s2 s3 s4 s5 s6 s7 t8 t9 k0 k1 gp sp fp ra'.split())}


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
        elif o == 'lbu': w = I(0x24, ins[3], ins[1], ins[2])
        elif o == 'andi': w = I(0x0C, ins[2], ins[1], ins[3])
        elif o == 'bltz': w = I(0x01, ins[1], 'zero', br(ins[2]))
        elif o == 'bgez': w = I(0x01, ins[1], 'at', br(ins[2]))
        elif o == 'mult': w = Rr(ins[1], ins[2], 'zero', 0x18)
        elif o == 'mflo': w = Rr('zero', 'zero', ins[1], 0x12)
        elif o == 'sw': w = I(0x2B, ins[3], ins[1], ins[2])
        elif o == 'beq': w = I(0x04, ins[1], ins[2], br(ins[3]))
        elif o == 'bne': w = I(0x05, ins[1], ins[2], br(ins[3]))
        elif o == 'sll': w = Rr('zero', ins[2], ins[1], 0x00, ins[3])
        elif o == 'addu': w = Rr(ins[2], ins[3], ins[1], 0x21)
        elif o == 'subu': w = Rr(ins[2], ins[3], ins[1], 0x23)
        elif o == 'jr': w = Rr(ins[1], 'zero', 'zero', 0x08)
        elif o == 'j': w = (2 << 26) | tgt(ins[1])
        elif o == 'jal': w = (3 << 26) | tgt(ins[1])
        else: raise ValueError(o)
        out.append(w); pc += 4
    return b''.join(struct.pack('<I', w) for w in out), labels


def hi_lo(a):
    lo = a & 0xFFFF
    return ((a >> 16) + (1 if lo & 0x8000 else 0)) & 0xFFFF, lo


TEAM_DATA = 0x8009D410            # zero-filled preview buffer in FRONT.BIN, 11568 bytes


def team_data():
    """16 x 40 B entries with absolute pointers, then the strings (lives at TEAM_DATA)."""
    assert len(TEAMS) == 16
    strings = bytearray(); offs = {}
    def put(s):
        assert 0 < len(s) <= 16, s
        if s not in offs:
            offs[s] = TEAM_DATA + 640 + len(strings); strings.extend(s.encode() + b'\0')
        return offs[s]
    table = bytearray()
    for name, bank, worms, cpu, skill, i2, i3, b in TEAMS:
        assert bank in BANKS and len(worms) == 4
        table += struct.pack('<5I5i', put(name), *[put(w) for w in worms], cpu, skill, i2, i3, b)
    blob = bytes(table + strings)
    assert len(blob) <= 11568, len(blob)
    return blob


def refs_into(front, lo, hi):
    """Any jump, absolute word or lui/addiu pair in FRONT.BIN pointing into [lo, hi)?"""
    W = struct.unpack_from('<%dI' % (len(front) // 4), front)
    for i, w in enumerate(W):
        a = FRONT_BASE + i * 4
        if w >> 26 in (2, 3) and lo <= ((w & 0x3FFFFFF) << 2 | 0x80000000) < hi and not lo <= a < hi:
            return True
        if lo <= w < hi:
            return True
        op, rt = w >> 26, (w >> 16) & 31
        if op in (4, 5, 6, 7) or (op == 1 and rt in (0, 1, 16, 17)):
            o = w & 0xFFFF
            t = a + 4 + 4 * (o - 0x10000 if o & 0x8000 else o)
            if lo <= t < hi and not lo <= a < hi:
                return True
        if w >> 26 == 15:
            h, rt = (w & 0xFFFF) << 16, (w >> 16) & 31
            for v in W[i + 1:i + 24]:
                if (v >> 21) & 31 == rt and v >> 26 in (9, 13, 0x20, 0x21, 0x23, 0x24, 0x25, 0x28, 0x29, 0x2B):
                    imm = v & 0xFFFF
                    if imm & 0x8000 and v >> 26 != 13:
                        imm -= 0x10000
                    if lo <= (h + imm) & 0xFFFFFFFF < hi:
                        return True
                    break
    return False


def patch_front(front):
    front = bytearray(front)
    off = lambda a: a - FRONT_BASE
    word = lambda a: struct.unpack_from('<I', front, off(a))[0]
    put = lambda a, v: struct.pack_into('<I', front, off(a), v)
    jal = lambda t: (3 << 26) | ((t >> 2) & 0x3FFFFFF)
    # expected code: team builder, loop end, W.M.D stub anchors, untouched caves
    assert word(0x800650A4) == 0x3C02800A and word(0x800650A8) == 0x2450BBC4 and word(0x800650AC) == 0x0200A821
    assert word(0x800651B4) == 0x26A201B8
    assert word(RANDOM_AT) == 0x3C0A1F80 and word(RANDOM_AT + 4) == 0x8D4B1120
    assert word(PICKED) >> 16 == 0xADAB and word(PICKED - 0x24) == 0x3C0D0000 | PICKED_HI
    assert word(CAVE_VOICE - 8) == 0x03E00008

    blob = team_data()
    assert not any(front[off(TEAM_DATA):off(TEAM_DATA) + len(blob)]), 'preview buffer not empty'
    front[off(TEAM_DATA):off(TEAM_DATA) + len(blob)] = blob

    prog_len = 53 * 4
    hashes = CAVE_VOICE + prog_len; bankmap = hashes + 64
    ah, al = hi_lo(hashes); bh, bl = hi_lo(bankmap)
    # first two in-match roster teams -> W.M.D banks a, b -> pair a * 20 + b (team colour A = odd team numbers,
    # B = even; add_wmd_speech.py lays the pairs out that way). First team not ours: random pair, as before.
    voice, labels = assemble(CAVE_VOICE, [
        ('lw', 't0', 4, 's4'), ('addiu', 't1', 'zero', 16), ('addiu', 't9', 'zero', -1),   # roster, 16 slots, a = none
        (':', 'slot'), ('lbu', 't2', 0, 't0'), ('lbu', 't3', 2, 't0'),
        ('beq', 't2', 'zero', 'next'), ('nop',), ('beq', 't3', 'zero', 'next'), ('addiu', 't4', 't0', 3),
        (':', 'hashstart'), ('addu', 't5', 'zero', 'zero'), ('addiu', 't6', 'zero', 17),
        (':', 'hash'), ('lbu', 't7', 0, 't4'), ('nop',), ('beq', 't7', 'zero', 'look'), ('sll', 't8', 't5', 5),
        ('subu', 't5', 't8', 't5'), ('addu', 't5', 't5', 't7'), ('addiu', 't6', 't6', -1),
        ('bne', 't6', 'zero', 'hash'), ('addiu', 't4', 't4', 1),
        (':', 'look'), ('lui', 't4', ah), ('addiu', 't4', 't4', al), ('addu', 't6', 'zero', 'zero'), ('addiu', 't8', 'zero', 16),
        (':', 'cmp'), ('lw', 't7', 0, 't4'), ('nop',), ('beq', 't7', 't5', 'found'), ('addiu', 't4', 't4', 4),
        ('addiu', 't6', 't6', 1), ('bne', 't6', 't8', 'cmp'), ('nop',),
        ('bgez', 't9', 'pair'), ('addu', 't3', 't9', 'zero'),               # not a W.M.D team: 2nd -> both speak a
        (':', 'random'), ('lui', 't2', 0x1F80), ('j', RANDOM_AT + 8), ('lw', 't3', 0x1120, 't2'),   # 1st -> random pair
        (':', 'found'), ('lui', 't4', bh), ('addu', 't4', 't4', 't6'), ('lbu', 't3', bl, 't4'),
        ('bgez', 't9', 'pair'), ('nop',),
        ('addu', 't9', 't3', 'zero'),
        (':', 'next'), ('addiu', 't1', 't1', -1), ('bne', 't1', 'zero', 'slot'), ('addiu', 't0', 't0', 0x394),
        ('bltz', 't9', 'random'), ('addu', 't3', 't9', 'zero'),             # one team only: b = a
        (':', 'pair'), ('sll', 't4', 't9', 4), ('sll', 't5', 't9', 2), ('addu', 't4', 't4', 't5'),
        ('addu', 't3', 't3', 't4'), ('j', PICKED), ('lui', 't5', PICKED_HI),
    ])
    assert len(voice) == prog_len, len(voice)
    hs = [name_hash(t[0]) for t in TEAMS]; assert len(set(hs)) == 16
    data = struct.pack('<16I', *hs) + bytes(BANKS.index(t[1]) for t in TEAMS)
    assert hashes + len(data) <= CAVE_VOICE_END
    front[off(CAVE_VOICE):off(CAVE_VOICE_END)] = (voice + data).ljust(CAVE_VOICE_END - CAVE_VOICE, b'\0')


    th2, tl2 = hi_lo(TEAM_DATA)
    put(0x800650A4, 0x3C020000 | th2); put(0x800650A8, 0x24500000 | tl2)    # builder: s0 = our team table

    # speech default: the game copies speech = LANG_SPEECH[language] (0x80054164) when there are no saved options;
    # every language now starts on "W.M.D Random" (35). English was 30.
    LANG_SPEECH = 0x80098DD4
    assert [word(LANG_SPEECH + 4 * i) for i in range(8)] == [30, 13, 12, 9, 32, 19, 7, 1]
    for i in range(8): put(LANG_SPEECH + 4 * i, 35)

    # ---- Quick Match: both teams are random roster teams, the voice follows the player's team (QSLOT)
    assert word(0x800650A8) == 0x24500000 | tl2, 'team table pointer must be in place first'
    assert not refs_into(front, CAVE_QA, CAVE_QB_END), 'old team table still referenced'
    assert word(0x8007502C) == 0x3C02800A and word(0x80075034) == 0x2457BEE8 and word(0x8007505C) == 0xAFBF005C
    assert word(0x80075078) == 0x1660000C and word(0x800750B0) == jal(STRCPY) and word(0x800750B8) == 0x02E09021
    assert word(0x800750CC) == 0x1660000B
    part2_len, qcode_len = 34 * 4, 17 * 4
    qcode_at = CAVE_QB + part2_len; qarr = qcode_at + qcode_len; qslot = qarr + 40
    assert qslot + 4 <= CAVE_QB_END
    rh, rl = hi_lo(qarr); sh, sl = hi_lo(qslot); ch, cl = hi_lo(CTX)
    part2, _ = assemble(CAVE_QB, [                                        # s0 = roster, s2 = player slot, v1 = cpu slot
        ('lui', 't0', sh), ('sw', 's2', sl, 't0'),
        ('lui', 't3', rh), ('addiu', 't3', 't3', rl), ('addu', 't5', 's2', 'zero'), ('addiu', 't7', 'zero', 2),
        (':', 'team'), ('addiu', 't2', 'zero', 0x394), ('mult', 't5', 't2'), ('mflo', 't1'), ('addu', 't1', 's0', 't1'),
        ('addiu', 't2', 't1', 3), ('sw', 't2', 0, 't3'), ('addiu', 't2', 't1', 0x14), ('sw', 't2', 4, 't3'),
        ('addiu', 't2', 't1', 0x25), ('sw', 't2', 8, 't3'), ('addiu', 't2', 't1', 0x36), ('sw', 't2', 12, 't3'),
        ('addiu', 't2', 't1', 0x47), ('sw', 't2', 16, 't3'),
        ('addiu', 't3', 't3', 20), ('addu', 't5', 'v1', 'zero'), ('addiu', 't7', 't7', -1), ('bne', 't7', 'zero', 'team'), ('nop',),
        ('lw', 't9', 0x1C, 'sp'), ('lw', 's0', 0x18, 'sp'), ('lw', 's1', 0x14, 'sp'), ('lw', 's2', 0x10, 'sp'), ('addiu', 'sp', 'sp', 0x20),
        ('lw', 'ra', 0x5C, 'sp'), ('lui', 's7', rh), ('jr', 't9'), ('addiu', 's7', 's7', rl),   # ra = the builder's own
    ])
    assert len(part2) == part2_len, len(part2)
    part1, _ = assemble(CAVE_QA, [
        ('addiu', 'sp', 'sp', -0x20), ('sw', 'ra', 0x1C, 'sp'), ('sw', 's0', 0x18, 'sp'), ('sw', 's1', 0x14, 'sp'), ('sw', 's2', 0x10, 'sp'),
        ('lui', 't0', ch), ('lw', 't0', cl, 't0'), ('addiu', 's2', 'zero', -1), ('lw', 's0', 4, 't0'),   # roster = *(ctx+4)
        ('addiu', 's1', 'zero', 64),
        (':', 'pick'), ('jal', RAND), ('nop',),
        ('andi', 'v0', 'v0', 15), ('addiu', 't2', 'zero', 0x394), ('mult', 'v0', 't2'), ('mflo', 't1'), ('addu', 't1', 's0', 't1'),
        ('lbu', 't2', 0, 't1'), ('addiu', 's1', 's1', -1),
        ('beq', 't2', 'zero', 'retry'), ('nop',), ('beq', 'v0', 's2', 'retry'), ('nop',),
        ('bltz', 's2', 'seta'), ('nop',),
        ('j', CAVE_QB), ('addu', 'v1', 'v0', 'zero'),
        (':', 'seta'), ('addu', 's2', 'v0', 'zero'),
        (':', 'retry'), ('bne', 's1', 'zero', 'pick'), ('addiu', 'v1', 'zero', 1),          # v1 is set again on success
        ('j', CAVE_QB), ('addiu', 's2', 'zero', 0),                                         # fallback: slots 0 and 1
    ])
    assert CAVE_QA + len(part1) <= CAVE_QA_END, len(part1)
    qcode, ql = assemble(qcode_at, [
        (':', 'qname'), ('addu', 's2', 's7', 'zero'), ('j', STRCPY), ('addiu', 's7', 's7', 20),
        (':', 'qcheck'), ('lui', 't0', sh), ('lw', 't1', sl, 't0'), ('nop',), ('bltz', 't1', 'scan'), ('nop',),
        ('lw', 't0', 4, 's4'), ('addiu', 't2', 'zero', 0x394), ('mult', 't1', 't2'), ('mflo', 't2'), ('addu', 't0', 't0', 't2'),
        ('j', labels['hashstart']), ('nop',),
        (':', 'scan'), ('j', CAVE_VOICE), ('nop',),
    ])
    assert len(qcode) == qcode_len, len(qcode)
    front[off(CAVE_QA):off(CAVE_QA_END)] = part1.ljust(CAVE_QA_END - CAVE_QA, b'\0')
    front[off(CAVE_QB):off(CAVE_QB_END)] = (part2 + qcode + bytes(40) + struct.pack('<i', -1)).ljust(CAVE_QB_END - CAVE_QB, b'\0')
    put(0x8007502C, 0xAFBF005C)                       # sw ra, 0x5c(sp) before our call (picker restores it)
    put(0x80075034, jal(CAVE_QA))                     # s7 = QARR (player team then cpu team)
    put(0x80075078, 0x1000000C)                       # team name: always from the table (no "Player 1")
    put(0x800750B0, jal(ql['qname']))                 # s2 = s7, s7 += 20, then strcpy
    put(0x800750B8, 0)
    put(0x800750CC, 0x1000000B)                       # worm names: always from the table (no "Worm %d")

    put(0x800651B4, 0x26A20280)                                          # loop end: 16 entries
    # both teams now get their own voice (pair a, b in roster order), so Quick Match scans like any match; qcheck unused
    put(RANDOM_AT, (2 << 26) | ((CAVE_VOICE >> 2) & 0x3FFFFFF)); put(RANDOM_AT + 4, 0)
    return bytes(front)


def main(src, dst):
    import shutil
    shutil.copyfile(src, dst)
    img = maps.Image(dst, 'r+b')
    assert img.data(16)[1:6] == b'CD001'
    rec, _ = maps.find_file(img, 'FRONT.BIN'); flba, fsize = maps.rec_extent(rec)
    front = img.data(flba, (fsize + 2047) // 2048)[:fsize]
    new_front = patch_front(front)
    for k in range((fsize + 2047) // 2048):
        chunk = new_front[k * 2048:(k + 1) * 2048]
        if chunk != front[k * 2048:(k + 1) * 2048]:
            img.write_data(flba + k, chunk.ljust(2048, b'\0'))
    pvd = bytearray(img.data(16))
    struct.pack_into('<I', pvd, 80, img.sectors); struct.pack_into('>I', pvd, 84, img.sectors)
    img.write_data(16, bytes(pvd))
    print(f'16 teams in FRONT.BIN at {TEAM_DATA:#x}, image {img.sectors} sectors')
    for name, bank, worms, *_ in TEAMS:
        print(f'  {name:16s} {bank:20s} {", ".join(worms)}')


if __name__ == '__main__':
    main(*sys.argv[1:3])

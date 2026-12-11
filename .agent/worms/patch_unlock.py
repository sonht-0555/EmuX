"""Worms World Party (USA) PS1: everything unlocked, whatever the memory card says.

Usage: patch_unlock.py <in.bin> <out.bin>   (run after add_wmd_teams.py; in == out is fine)

- Mission progress is kept per team: roster slot (16 x 0x394 at *(root+0x140)) + 0xE4 + 12*k, k = 0..44, non-zero =
  mission k passed. FRONT.BIN 0x8006658C counts, for every human team (slot+0 in use, slot+0x84 == 0), how many
  missions in a row it has passed and returns the best; the Custom Terrain list shows that many mission maps
  (add_armageddon_maps.py: list count = that + 18 + its maps). Now it always returns 45.
"""
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from add_wmd_sfx_music import Image, find_file, FRONT_BASE   # noqa: E402

MISSIONS_PASSED = 0x8006658C
STOCK = bytes.fromhex('21480000' '21402001' '21382001' '4001868c')   # move t1,zero; move t0,t1; move a3,t1; lw a2,0x140(a0)
ALL = struct.pack('<2I', 0x03E00008, 0x2402002D)                    # jr ra; addiu v0,zero,45


def main(src, dst):
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    img = Image(dst)
    lba, size = find_file(img, 'FRONT.BIN')
    o = MISSIONS_PASSED - FRONT_BASE; k, n = o // 2048, (o % 2048 + 16 + 2047) // 2048
    blob = bytearray(img.data(lba + k, n)); p = o % 2048
    if bytes(blob[p:p + 8]) == ALL:
        print('already unlocked'); return
    assert bytes(blob[p:p + 16]) == STOCK, blob[p:p + 16].hex()
    blob[p:p + 8] = ALL
    for j in range(n):
        img.write_data(lba + k + j, bytes(blob[j * 2048:(j + 1) * 2048]))
    img.f.close()
    print('missions passed: always 45')


if __name__ == '__main__':
    main(*sys.argv[1:3])

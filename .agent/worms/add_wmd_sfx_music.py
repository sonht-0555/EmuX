"""Worms World Party (USA) PS1: replace the sound effects (EFFECT.IDX/.SND) and the music (MUSIC1/2.XA) with
Worms W.M.D audio (iOS app, FMOD .bank). Everything is rewritten in place: no new file, no LBA read, no PVD change.

Usage: add_wmd_sfx_music.py <in.bin> <out.bin> [<W.M.D Audio/Mobile dir>] [--stock-effect]
  --stock-effect keeps the stock in-match EFFECT.IDX/.SND (only menu sounds and music change).
Needs vgmstream-cli, ffmpeg (brew) and psxavenc (WonderfulToolchain/psxavenc; not in brew, build with
  cc -O2 -std=c11 -D_POSIX_C_SOURCE=201112L -D_DARWIN_C_SOURCE -include libavutil/mem.h -Ilibpsxav -I<dir with
  config.h: #define VERSION "git"> $(pkg-config --cflags --libs libavformat libavcodec libavutil libswresample libswscale)
  libpsxav/*.c psxavenc/*.c -lm -o psxavenc). Set PSXAVENC=/path/psxavenc if it is not on PATH.

Sound effects
- EFFECT.IDX = "SNX\\x1A", 94, 94 x (offset | 0x80000000 if loop, rate), end offset. GAME 0x8004A51C copies every line
  to soundobj+0x184+id*8 with sound id = line + 1 (speech lines are 96+). The game plays each line at its own rate.
- SPU RAM: EFFECT.SND (271632 B) is uploaded right after the speech bank (biggest 232864 B), so the new data stays
  <= 271632 B; the file keeps its size (zero padded) and IDX end offset 271632.
- Line meanings are not in the code (the play function 0x8004A9E4 is only reached through a vtable). They come from a
  runtime log (EmuX, Quick Match: poll the GAME sound object, vtable 0x80128504, 16 voices at obj+4+24*k, low 16 bits
  of the first word = sound id) while each weapon was used. All weapons were unlocked for the log by poking RAM:
  per-team ammo int32[67] at 0x8014E918 + team*0x218 (-1 = infinite), delay int32[67] right after it, and the
  scheme ammo int16[67] at 0x8003004A / 0x80030158; the weapon grid shows weapon k at row k//7, column k%7.
  Lines never heard use the Project X sound list (WA order, matches PS1 lines 30..70) or duration / loop /
  envelope ("guess" in SFX). Every line gets a W.M.D clip, the footsteps (91/92) included.
- Every line keeps its stock duration ("plan F"); 4000/6000 Hz lines go to 8000 Hz. Explosions get 1.5x their
  stock length and very short clicks a few times theirs (EXTEND) when it still fits. Loudness follows the stock line RMS; when the stock peak would be exceeded the clip is soft-clipped (tanh, drive chosen to reach the stock RMS, at most 8x).
- ADPCM flags like the stock file: loop lines 0x06 on the first block, 0x02 inside, 0x03 on the last; one-shot lines
  0x01 on the last; every line is followed by a silent 0x07 block.

Menu sounds
- /SOUND/MENUSND.PSB = "SNDP", 9, data size 257376, 9 x (offset, rate), SPU ADPCM from byte 84 (one-shots, flags as
  EFFECT). Rewritten in place with W.M.D Frontend/Fanfares clips (MENU), same rates and stock durations, zero padded.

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

# line -> W.M.D Gameplay.bank clip, or (clip, pitch factor). Every line is W.M.D (no stock bytes kept).
# Evidence: certain = runtime sound-id log (EmuX Quick Match, every weapon unlocked by RAM poke, id = line + 1);
# likely = log not clean, or the Project X sound list (Steam thread "Project X Sound List", 2017; WA ids, same order
# as PS1 from line 30 to 70 with a growing offset) plus a matching duration; guess = duration / loop / envelope only.
SFX = [
    'HomingMissileLockOnTelemetryLoop',      #  0 match   WA PC: Morse.wav (khớp sóng âm 0.995); trước: loop dưới nước? (PX 4 "Underwater", chưa nghe thấy)
    'WormRecover',                           #  1 match   WA PC: LoadingTick.wav (khớp sóng âm 0.593); trước: tiếng worm (PX 9-14: rơi lộn ngược / hắt hơi?)
    'WormRecover',                           #  2 match   WA PC: Cough2.wav (khớp sóng âm 0.992); trước: tiếng worm (PX 9-14?)
    'WormRecover',                           #  3 match   WA PC: Cough3.wav (khớp sóng âm 0.997); trước: tiếng worm (PX 9-14?)
    'WormImpact_03',                         #  4 match   WA PC: Cough4.wav (khớp sóng âm 0.99); trước: tiếng worm (PX 9-14?)
    'OrcA_02',                               #  5 certain WA PC: COUGH5.WAV (khớp sóng âm 0.995); trước: worm ho (khí Skunk)
    'OrcC_02',                               #  6 certain WA PC: Cough6.wav (khớp sóng âm 0.983); trước: worm ho (khí Skunk)
    'HudIn',                                 #  7 match   WA PC: DonorCardAppears.wav (khớp sóng âm 0.99); trước: ho / thở hắt (PX 15-19, ngay sau 5/6)
    'WantedPosterCollected',                 #  8 match   WA PC: DonorCardCollect.wav (khớp sóng âm 0.996); trước: ho / thở khò khè (PX 15-19)
    'ElectroMagnetPulse',                    #  9 certain WA PC: Freeze.wav (khớp sóng âm 0.991); trước: Freeze
    'BunkerBusterImpact',                    # 10 certain WA PC: NukeFlash.wav (khớp sóng âm 0.999); trước: Nuclear Test bắt đầu (chớp nổ)
    'BlowTorchLoop',                         # 11 certain WA PC: JetPackLoop2.wav (khớp sóng âm 0.999); trước: BlowTorch chạy (loop)
    'WormImpact_02',                         # 12 certain WA PC: WormLanding.wav (khớp sóng âm 0.994); trước: worm chạm đất (sau nhảy, đu dây, rơi)
    'BazookaShellTail',                      # 13 certain WA PC: UnderWaterLoop.wav (khớp sóng âm 0.563); trước: worm bị hất bay / lăn (loop, đổi cao độ)
    'ArmageddonIncoming_03',                 # 14 certain WA PC: Armageddon.wav (khớp sóng âm 0.993); trước: thiên thạch rơi (Armageddon)
    'WormSpawn',                             # 15 match   WA PC: StartRound.wav (khớp sóng âm 0.996); trước: 1.7 s (PX 45 "Round Begins"?)
    'SheepRunSoilAlt',                       # 16 certain WA PC: SkunkWalkLoop.wav (khớp sóng âm 0.99); trước: Mole Bomb / Skunk chạy (loop)
    'MinionsJump',                           # 17 certain WA PC: SkunkSqueak.wav (khớp sóng âm 0.979); trước: Skunk kêu / nhảy
    'GasReleaseLoop',                        # 18 certain WA PC: SkunkGasLoop.wav (khớp sóng âm 0.991); trước: Skunk xả khí (loop)
    'BunkerBusterDrillLoop',                 # 19 match   WA PC: MoleBombDiggingLoop.wav (khớp sóng âm 0.99); trước: loop 1.1 s (chưa nghe thấy)
    'MinionsHit_01',                         # 20 certain WA PC: MoleBombSqueak.wav (khớp sóng âm 0.979); trước: Mole Bomb kêu
    'FireLoop_Med_01',                       # 21 certain WA PC: CrowdPart1.wav (khớp sóng âm 0.987); trước: loop khi trận kết thúc (đội thua hết worm / đầu hàng)
    'ArmageddonRumbleLoop',                  # 22 certain WA PC: NUKEPART1.WAV (khớp sóng âm 1.0); trước: Earthquake rung (loop; cả Nuclear Test)
    'NinjaRopeStress_01',                    # 23 match   WA PC: TWANG1.WAV (khớp sóng âm 0.994); trước: 0.24 s (chưa nghe thấy)
    'NinjaRopeStress_02',                    # 24 match   WA PC: TWANG2.WAV (khớp sóng âm 0.988); trước: 1 s (PX 60 "Tss"?)
    'NinjaRopeStress_03',                    # 25 match   WA PC: TWANG3.WAV (khớp sóng âm 0.993); trước: 0.26 s (chưa nghe thấy)
    'NinjaRopeStress_04',                    # 26 match   WA PC: TWANG4.WAV (khớp sóng âm 0.999); trước: 0.78 s (chưa nghe thấy)
    'NinjaRopeStress_01',                    # 27 match   WA PC: TWANG5.WAV (khớp sóng âm 0.993); trước: 0.23 s (chưa nghe thấy)
    'NinjaRopeStress_01',                    # 28 match   WA PC: TWANG6.WAV (khớp sóng âm 0.993); trước: 0.70 s (chưa nghe thấy)
    'DonkeyBray',                            # 29 match   WA PC: CowMoo.wav (khớp sóng âm 0.989); trước: 0.77 s (chưa nghe thấy)
    'SheepIdleBaa_01',                       # 30 certain WA PC: SHEEPBAA.WAV (khớp sóng âm 0.975); trước: cừu kêu (Sheep, Sheep Launcher, Super/Aqua Sheep)
    'SheepIdleBaa_05',                       # 31 certain WA PC: PIGEONCOO.WAV (khớp sóng âm 0.999); trước: Homing Pigeon (PX 51 Pigeon Coo)
    'AirStrikeWhistle',                      # 32 certain WA PC: Airstrike.wav (khớp sóng âm 0.988); trước: máy bay (Air/Mine/Mail/Sheep Strike, Carpet, Mole Squadron; thả thùng)
    'CratePickUpUtil',                       # 33 match   WA PC: cratepop.wav (khớp sóng âm 0.999); trước: tiếng "pop" (PX 54)
    'SplashLarge_01',                        # 34 certain WA PC: SIZZLE.WAV (khớp sóng âm 0.99); trước: rơi xuống nước
    'FreedomStrikeAnthem',                   # 35 certain WA PC: SALVATIONARMY.WAV (khớp sóng âm 0.976); trước: Salvation Army (loop nhạc)
    'HomingReleaseLoop_02',                  # 36 certain WA PC: MAGICBULLET.WAV (khớp sóng âm 1.0); trước: Magic Bullet bay (loop bíp)
    'OldLadyMutter_05',                      # 37 certain WA PC: OLDWOMAN.WAV (khớp sóng âm 0.996); trước: Old Woman lẩm bẩm (loop)
    'WormDoubleJump_02',                     # 38 certain WA PC: TWANG3.WAV (khớp sóng âm 0.997); trước: nhảy lộn ngược (backflip)
    'BBSplat_01',                            # 39 match   WA PC: SNOTPLOP.WAV (khớp sóng âm 0.999); trước: 0.42 s (chưa nghe thấy)
    'WormImpact_03',                         # 40 match   WA PC: Splash.wav (khớp sóng âm 0.995); trước: worm bị hất văng chạm đất (đi trước loop 13)
    'SplashSmall_02',                        # 41 match   WA PC: Splish.wav (khớp sóng âm 0.983); trước: 0.29 s (nghe 1 lần trong chuỗi nổ Banana)
    'DynamiteFuse',                          # 42 certain WA PC: FUSE.WAV (khớp sóng âm 0.992); trước: ngòi Dynamite cháy (loop)
    'TeleportOut',                           # 43 certain WA PC: TELEPORT.WAV (khớp sóng âm 0.999); trước: Teleport: worm hiện ra (PX 67)
    'TeleportAccept',                        # 44 certain WA PC: Communicator.wav (khớp sóng âm 0.998); trước: Teleport: chọn chỗ (PX 68)
    'Explosion_01',                          # 45 certain WA PC: Explosion1.wav (khớp sóng âm 0.993); trước: nổ
    'Explosion_03',                          # 46 certain WA PC: Explosion2.wav (khớp sóng âm 0.993); trước: nổ, biến thể 2
    'Explosion_05',                          # 47 certain WA PC: Explosion3.WAV (khớp sóng âm 0.988); trước: nổ, biến thể 3
    'PowerUpBar',                            # 48 certain WA PC: THROWPOWERUP.WAV (khớp sóng âm 0.999); trước: nạp lực khi giữ ✕ (PX 72)
    'BazookaFire',                           # 49 certain WA PC: ROCKETRELEASE.WAV (khớp sóng âm 0.99); trước: phóng: Bazooka, Mortar, Homing, Magic Bullet, Pigeon, Sheep Launcher
    'SheepLaunch_01',                        # 50 certain WA PC: SUPERSHEEPRELEASE.WAV (khớp sóng âm 0.991); trước: Super Sheep / Aqua Sheep cất cánh (PX 76)
    'SuperSheepFlapping',                    # 51 certain WA PC: SUPERSHEEPWHOOSH.WAV (khớp sóng âm 0.998); trước: Super Sheep bay (loop, PX 77)
    'UziFireAlt',                            # 52 certain WA PC: UZIFIRE.WAV (khớp sóng âm 0.992); trước: Uzi (loop)
    'MiniGun',                               # 53 certain WA PC: MiniGunFire.wav (khớp sóng âm 0.996); trước: Minigun (loop)
    'ShotgunFire_01',                        # 54 certain WA PC: ShotGunFire.wav (khớp sóng âm 0.995); trước: Shotgun bắn
    'ShotgunReload_01',                      # 55 certain WA PC: SHOTGUNRELOAD.WAV (khớp sóng âm 0.985); trước: Shotgun lên đạn
    'StaticWeaponSniperFire_02',             # 56 certain WA PC: HANDGUNFIRE.WAV (khớp sóng âm 0.996); trước: Handgun mỗi phát
    'BunkerBusterDrillLoop',                 # 57 certain WA PC: DRILL.WAV (khớp sóng âm 0.992); trước: Pneumatic Drill (loop)
    'BulletImpactSoil_01',                   # 58 match   WA PC: DrillImpact.wav (khớp sóng âm 0.994); trước: đạn nảy / đất vỡ (PX 83-85)
    'NinjaRopeFire',                         # 59 certain WA PC: NinjaRopeFire.wav (khớp sóng âm 0.992); trước: Ninja Rope phóng dây
    'NinjaRopeImpact_01',                    # 60 certain WA PC: NinjaRopeImpact.wav (khớp sóng âm 0.997); trước: Ninja Rope dây bám
    'MineArm',                               # 61 certain WA PC: MineArm.wav (khớp sóng âm 0.997); trước: mìn kích hoạt
    'MineTick',                              # 62 certain WA PC: MINETICK.WAV (khớp sóng âm 0.997); trước: mìn tích tắc
    'MineDud',                               # 63 match   WA PC: MINEDUD.WAV (khớp sóng âm 0.992); trước: lửa tắt (PX 90)
    'HomingMissileLockOnOneShot',            # 64 match   WA PC: WEAPONHOMING.WAV (khớp sóng âm 0.998); trước: bíp tên lửa dẫn đường (PX 91)
    'HotSeatTick',                           # 65 certain WA PC: PAUSETICK.WAV (khớp sóng âm 1.0); log: 4 tiếng cách 1 s ở đầu mỗi lượt = đếm hot-seat (người dùng nghe ra, 2026-12-10)
    'TurnTimeLowTick',                       # 66 certain WA PC: TIMERTICK.WAV (khớp sóng âm 0.998); trước: bíp 5 giây cuối lượt
    'GrenadeThrow',                          # 67 certain WA PC: BaseBallBatRelease.wav (khớp sóng âm 0.993); trước: ném / vung (Grenade, Cluster, Banana, Holy, Axe, Bat)
    'BaseballBatImpact',                     # 68 match   WA PC: BaseBallBatImpact.wav (khớp sóng âm 0.99); trước: gậy bóng chày trúng (PX 97)
    'BaseballBatHomeRun',                    # 69 match   WA PC: BaseBallBatJingle.wav (khớp sóng âm 0.991); trước: nhạc home run (PX 98)
    'FirePunchThrow',                        # 70 certain WA PC: DragonBallRelease.wav (khớp sóng âm 0.975); trước: Dragon Ball phóng (PX 99)
    'FirePunchImpact',                       # 71 match   WA PC: DragonBallImpact.wav (khớp sóng âm 0.998); trước: Dragon Ball / Fire Punch trúng? (đứng sau 70)
    'Kamikaze',                              # 72 certain WA PC: FirePunchImpact.wav (khớp sóng âm 0.986); trước: Kamikaze lao đi
    'FirePunchHeadband',                     # 73 certain WA PC: KAMIKAZERELEASE.WAV (khớp sóng âm 0.996); trước: Kamikaze lao đi (đi cùng 72)
    'MingVaseSmash_01',                      # 74 certain WA PC: VASESMASH.WAV (khớp sóng âm 0.992); trước: Ming Vase vỡ
    'DonkeySmash_01',                        # 75 certain WA PC: HOLYDONKEYIMPACT.WAV (khớp sóng âm 0.992); trước: Concrete Donkey dập xuống
    'HHGHallelujah',                         # 76 certain WA PC: HOLYGRENADE.WAV (khớp sóng âm 0.994); trước: Hallelujah (Holy Grenade, Donkey, Scales of Justice)
    'HHGImpactSoil_01',                      # 77 certain WA PC: HOLYGRENADEIMPACT.WAV (khớp sóng âm 0.99); trước: Holy Grenade nảy
    'WormImpact_02',                         # 78 match   WA PC: WORMIMPACT.WAV (khớp sóng âm 0.998); trước: 0.10 s (chưa nghe thấy)
    'MineImpactSoil_01',                     # 79 certain WA PC: MINEIMPACT.WAV (khớp sóng âm 0.991); trước: mìn / mảnh nhỏ rơi nảy (Mine Strike, sau nổ)
    'SinkBubbles_03',                        # 80 certain WA PC: CrossImpact.wav (khớp sóng âm 0.999); trước: sủi bọt khi worm chìm
    'CrateImpactWeap_01',                    # 81 match   WA PC: CrateImpact.wav (khớp sóng âm 0.999); trước: vật rơi chạm đất (thùng, thư Mail Strike, đá Earthquake)
    'BananaBombImpact_01',                   # 82 certain WA PC: BananaImpact.wav (khớp sóng âm 0.994); trước: Banana nảy
    'GirderPlace',                           # 83 match   WA PC: GIRDERIMPACT.WAV (khớp sóng âm 0.994); trước: 0.36 s (chưa nghe thấy)
    'GrenadeImpactSoil_01',                  # 84 certain (đúng tiếng W.M.D; làm sáng bằng SFX_FILTER, người dùng chọn 2026-12-10) WA PC: GRENADEIMPACT.WAV (khớp sóng âm 0.991); trước: lựu đạn / dynamite / vase nảy
    'OilDrumImpact',                         # 85 match   WA PC: OilDrumImpact.wav (khớp sóng âm 0.995); trước: đất đá rơi (Earthquake)
    'WormSelect',                            # 86 match   WA PC: WORMSELECT.WAV (khớp sóng âm 0.972); trước: 0.02 s click (chưa nghe thấy)
    'GrenadeEquip',                          # 87 certain WA PC: CursorSelect.wav (khớp sóng âm 0.997); trước: chọn vũ khí
    'GirderPlace',                           # 88 certain WA PC: WARNINGBEEP.WAV (khớp sóng âm 0.991); trước: đặt Girder / bấm chọn vị trí
    'WormDeath',                             # 89 certain WA PC: TeamDrop.wav (khớp sóng âm 0.993); trước: worm chết (chìm, tự nổ, đầu hàng)
    'MineImpactMetal_02',                    # 90 match   WA PC: MINEIMPACT.WAV (khớp sóng âm 0.994); trước: 0.03 s tick nhỏ (chưa nghe thấy)
    ('WalkExpand', 0.92),                    # 91 certain WA PC: Walk-Compress.wav (khớp sóng âm 0.992); trước: bước chân
    'WalkExpand',                            # 92 certain WA PC: Walk-Expand.wav (khớp sóng âm 0.999); trước: bước chân
    'SuddenDeathAlert',                      # 93 match   WA PC: SUDDENDEATH.WAV (khớp sóng âm 0.992); trước: Sudden Death bắt đầu? (PX 94; 1.1 s to)
]
assert len(SFX) == 94
# optional extra length (x stock), tried in this order while the total fits: very short stock clicks first (so the
# W.M.D clip can ring), then the explosions
EXTEND = {87: 5.0, 88: 6.0, 86: 3.0, 33: 2.0, 65: 4.0, 84: 2.0, 82: 2.0, 77: 2.0, 45: 1.5, 46: 1.5, 47: 1.5, 54: 1.5, 76: 1.5, 69: 1.3}
EFFECT_SIZE = 271632

# MENUSND.PSB (front end): "SNDP", 9, data size, 9 x (offset, rate), data from byte 84; one-shot SPU ADPCM lines.
# Line meanings are guesses from duration / envelope (not logged); every line keeps its stock length and rate.
MENU_SIZE, MENU_HEAD, MENU_DATA = 257460, 84, 257376
MENU = [
    ('Frontend', 'UI_Tab'),                  # 0  0.38 s 11 kHz short click (cursor move?); UI_Highlight is only ~20 ms
    ('Frontend', 'UI_Reject'),               # 1  0.42 s 11 kHz = WA FESfx increaseiconnumber (increase / toggle on)
    ('Frontend', 'UI_Generic_Pos'),          # 2  0.84 s bright swell (confirm / open?)
    ('Frontend', 'UI_Select'),               # 3  0.61 s loud low hit (select)
    ('Gameplay', 'HudIn'),                   # 4  0.22 s tick = WA FESfx negative-soft (decrease / toggle off)
    ('Fanfares', 'Worms'),                   # 5  4.6 s loud jingle
    ('Frontend', 'UI_Armageddon_Fanfare'),   # 6  3.7 s loud jingle
    ('Fanfares', 'AveyardRiff'),             # 7  5.5 s loud jingle
    ('Frontend', 'UI_Rank_Up'),              # 8  4.5 s loud jingle
]
MIN_RATE = 8000
# per-line ffmpeg filter before resampling. 84: W.M.D's soil thud is ~0.7 kHz and 11 ms, lost on phone speakers when a
# grenade rolls (user, 2026-12-10): cut the low end, lift the 2-4 kHz click.
SFX_FILTER = {84: 'highpass=f=200,treble=g=12:f=2200'}
SFX_GAIN_DB = {84: 3.0, 91: 1.6, 92: 1.6}   # after fit(): over the stock RMS (peak capped at 30000); 91/92 walking x1.2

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


def load_pcm(wav, rate, af=None):
    """Any audio -> mono s16 at rate (af: optional ffmpeg filter first)."""
    r = run(['ffmpeg', '-v', 'error', '-i', wav] + (['-af', af] if af else []) + ['-ac', '1', '-ar', str(rate), '-f', 's16le', '-'])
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
MUSIC_OFFSET_DB = {0: -4.4, 1: -4.7}     # W.M.D balance: music ~12 dB under weapon SFX (MusicVolume 0.6); 0 = tracks 2..14, 1 = menu


def mean_db(wav):
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', wav, '-af', 'volumedetect', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    return float(re.search(r'mean_volume: (-?[\d.]+) dB', r).group(1)), float(re.search(r'max_volume: (-?[\d.]+) dB', r).group(1))


def duration(wav):
    return float(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', wav]).stdout)


# tanh drive cap over the clean (peak-limited) gain. Was 8x: 48/94 lines ran 3-13 dB into the clipper and the user
# heard it as muddy / buzzy (2026-12-10). 1.26x = 2 dB; lines that still miss the stock RMS just stay a bit quieter.
MAX_DRIVE = 1.26


# Option (not used): in-match SFX all at one loudness, the speech level (user, 2026-12-10, then too loud overall: walking / jumping were quieter than the
# voices because each line copied its stock level). RMS over the sounding part only (|x| > 5 % of the peak), so short
# ticks and long loops compare fairly. Speech: TARGET_RMS 4300 over whole trimmed lines ~ 5000 over their sounding part.
SFX_TARGET_RMS = 5000


def active_rms(x):
    if not x:
        return 1.0
    th = max(abs(v) for v in x) * 0.05
    a = [v for v in x if abs(v) > th] or x
    return math.sqrt(sum(v * v for v in a) / len(a)) or 1.0


def fit(pcm, ref, rate, dur, loop, target=None):
    """Cut / loop a W.M.D clip to dur seconds; loudness = the stock line ref (decoded PCM), or active RMS = target."""
    ref_rms, ref_peak = stats(ref)
    n = max(28, int(dur * rate) // 28 * 28)
    if loop:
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
    if target:
        measure, ref_rms, lim = active_rms, target, 30000
        rms = active_rms(seg)
    else:
        measure, lim = (lambda x: stats(x)[0]), min(30000, max(ref_peak, 8000) * 1.1)
    g = ref_rms / rms
    if g * peak <= lim:
        return [int(v * g) for v in seg]
    clip = lambda d: [int(lim * math.tanh(v * d / lim)) for v in seg]   # W.M.D clips have more crest: soft-clip (tanh)
    lo, hi = lim / peak, MAX_DRIVE * lim / peak                          # gentle only: more drive = audible buzz
    for _ in range(12):                 # drive that brings the RMS to the stock line
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if measure(clip(mid)) < ref_rms else (lo, mid)
    return clip(lo)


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
        name, pitch = SFX[i] if isinstance(SFX[i], tuple) else (SFX[i], 1.0)
        ref = adpcm_decode(stock)
        dur = len(ref) / rates[i] * (1.0 if loops[i] else ext)
        rate = max(MIN_RATE, rates[i])
        pcm = trim(load_pcm(os.path.join(d, name + '.wav'), int(round(rate / pitch)), SFX_FILTER.get(i)))
        out = fit(pcm, ref, rate, dur, loops[i])        # stock level (SFX_TARGET_RMS for all was too loud)
        if i in SFX_GAIN_DB:
            g = min(10 ** (SFX_GAIN_DB[i] / 20), 30000 / max(1, max(abs(v) for v in out)))
            out = [int(v * g) for v in out]
        return adpcm_encode(out, loops[i]), rate, name + ('' if pitch == 1.0 else ' x%.2f' % pitch)

    # every line at its stock length, then the EXTEND lines one by one (dict order) while the total still fits
    lines = [line(i, 1.0) for i in range(94)]
    total = sum(len(x[0]) for x in lines); ext_on = []
    for i, e in EXTEND.items():
        cand = line(i, e)
        if total - len(lines[i][0]) + len(cand[0]) <= EFFECT_SIZE:
            total += len(cand[0]) - len(lines[i][0]); lines[i] = cand; ext_on.append(i)
    out = bytearray(); table = []; report = []
    for i, (b, rate, src) in enumerate(lines):
        table.append((len(out) | (0x80000000 if loops[i] else 0), rate)); out += b
        report.append((i, src, rate, len(b)))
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


# ---------------------------------------------------------------- front-end menu sounds
def bank_streams(bank):
    """name -> stream index (first one wins) for an FMOD bank."""
    n = int(re.search(r'stream count: (\d+)', run(['vgmstream-cli', '-m', bank]).stdout.decode()).group(1)); names = {}
    for k in range(1, n + 1):
        m = re.search(r'stream name: (.*)', run(['vgmstream-cli', '-m', '-s', str(k), bank]).stdout.decode())
        names.setdefault(m.group(1).strip(), k)
    return names


def build_menu(img, wmd, tmp):
    lba, size = find_file(img, 'SOUND/MENUSND.PSB')
    assert size == MENU_SIZE, size
    d = img.data(lba, (size + 2047) // 2048)[:size]
    assert d[:4] == b'SNDP' and struct.unpack_from('<II', d, 4) == (9, MENU_DATA)
    offs = [struct.unpack_from('<I', d, 12 + 8 * i)[0] for i in range(9)] + [MENU_DATA]
    rates = [struct.unpack_from('<I', d, 16 + 8 * i)[0] for i in range(9)]
    data = d[MENU_HEAD:]
    streams = {}; out = bytearray(); table = []; report = []
    for i, (bank, name) in enumerate(MENU):
        stock = data[offs[i]:offs[i + 1]]
        # loop flag (0x02) on a data block; the trailing silent 0x07 block also has bit 1 set, so skip it
        loop = any(stock[k + 1] & 2 and stock[k + 1] != 7 for k in range(0, len(stock), 16))
        ref = adpcm_decode(stock)
        bank_path = os.path.join(wmd, bank + '.bank')
        if bank not in streams:
            streams[bank] = bank_streams(bank_path)
        wav = os.path.join(tmp, 'menu%d.wav' % i)
        run(['vgmstream-cli', '-s', str(streams[bank][name]), '-o', wav, bank_path])
        pcm = trim(load_pcm(wav, rates[i])); os.remove(wav)
        b = adpcm_encode(fit(pcm, ref, rates[i], len(ref) / rates[i], loop), loop)
        table.append((len(out), rates[i])); out += b; report.append((i, bank + '/' + name, rates[i], len(b), len(stock)))
    assert len(out) <= MENU_DATA, len(out)
    head = bytearray(d[:MENU_HEAD])
    for i, (o, r) in enumerate(table):
        struct.pack_into('<II', head, 12 + 8 * i, o, r)
    blob = (bytes(head) + bytes(out)).ljust(size, b'\0')
    for k in range((size + 2047) // 2048):
        img.write_data(lba + k, blob[k * 2048:(k + 1) * 2048])
    return len(out), report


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


# ---------------------------------------------------------------- in-game playlist start
# GAME*.BIN (loaded at FRONT_BASE too) 0x8004BE14 set_playlist(obj, list, n): copies the 11-track in-game list (always the
# same order, 6 7 5 4 3 8 11 9 2 12 10) and plays list[0], so every match opened with the same theme (user, 2026-12-10).
# Rewritten in place (24 words): same copy, then start at index = root counter 1 (0x1F801110) % n and tail-jump to
# play(obj, track, 0) 0x8004BDD4. The playlist then cycles on from there as before.
PLAYLIST_FN, PLAY_FN = 0x8004BE14, 0x8004BDD4
PLAYLIST_STOCK = bytes.fromhex(
    'e8ffbd270300c0141000bfaf992f0108211000000900c01821180000213880000000a28c0400a524010063240400e2ac'
    '2a106600faff40140400e7240400858c840086ac21300000752f010c880080ac1000bf8f000000000800e0031800bd27')


def playlist_code():
    R = dict(zero=0, v0=2, v1=3, a0=4, a1=5, a2=6, a3=7, t0=8, t1=9, t2=10, ra=31)
    i_ = lambda op, rs, rt, imm: (op << 26) | (R[rs] << 21) | (R[rt] << 16) | (imm & 0xFFFF)
    r_ = lambda rs, rt, rd, sh, fn: (R[rs] << 21) | (R[rt] << 16) | (R[rd] << 11) | (sh << 6) | fn
    w = [
        i_(4, 'a2', 'zero', 20 - 1),        # 0  beq a2,zero,out
        r_('zero', 'zero', 'v1', 0, 0x21),  # 1  move v1,zero
        r_('a0', 'zero', 'a3', 0, 0x21),    # 2  move a3,a0
        i_(0x23, 'a1', 'v0', 0),            # 3  loop: lw v0,0(a1)
        i_(9, 'a1', 'a1', 4),               # 4  addiu a1,a1,4
        i_(0x2B, 'a3', 'v0', 4),            # 5  sw v0,4(a3)
        i_(9, 'v1', 'v1', 1),               # 6  addiu v1,v1,1
        i_(5, 'v1', 'a2', 3 - 8),           # 7  bne v1,a2,loop
        i_(9, 'a3', 'a3', 4),               # 8  addiu a3,a3,4
        i_(0xF, 'zero', 't0', 0x1F80),      # 9  lui t0,0x1f80
        i_(0x23, 't0', 't1', 0x1110),       # 10 lw t1,0x1110(t0)   root counter 1 (hblank; counter 2 read 0 here)
        i_(0x2B, 'a0', 'a2', 0x84),         # 11 sw a2,0x84(a0)     count
        r_('t1', 'a2', 'zero', 0, 0x1B),    # 12 divu t1,a2
        r_('zero', 'zero', 't1', 0, 0x10),  # 13 mfhi t1
        r_('zero', 't1', 't2', 2, 0x00),    # 14 sll t2,t1,2
        r_('a0', 't2', 't2', 0, 0x21),      # 15 addu t2,a0,t2
        i_(0x23, 't2', 'a1', 4),            # 16 lw a1,4(t2)        track = list[idx]
        i_(0x2B, 'a0', 't1', 0x88),         # 17 sw t1,0x88(a0)     idx
        (2 << 26) | ((PLAY_FN >> 2) & 0x3FFFFFF),  # 18 j play
        r_('zero', 'zero', 'a2', 0, 0x21),  # 19 move a2,zero       (not single-track)
        r_('ra', 'zero', 'zero', 0, 0x08),  # 20 out: jr ra
        r_('zero', 'zero', 'v0', 0, 0x21),  # 21 move v0,zero
        0, 0,
    ]
    return struct.pack('<24I', *w)


def patch_playlist(img):
    off = PLAYLIST_FN - FRONT_BASE; done = []
    for name in ('GAME.BIN', 'GAMEDA.BIN', 'GAMEDU.BIN', 'GAMEFR.BIN', 'GAMEGR.BIN', 'GAMEIT.BIN', 'GAMESP.BIN',
                 'GAMESW.BIN', 'GAMEUK.BIN', 'GAMEUS.BIN'):
        lba, size = find_file(img, name)
        first, last = off // 2048, (off + 96 - 1) // 2048
        blob = bytearray(img.data(lba + first, last - first + 1)); k = off - first * 2048
        assert blob[k:k + 96] == PLAYLIST_STOCK, name + ': set_playlist not stock'
        blob[k:k + 96] = playlist_code()
        for j in range(last - first + 1):
            img.write_data(lba + first + j, bytes(blob[j * 2048:(j + 1) * 2048]))
        done.append(name)
    return done


def main(src, dst, wmd=WMD_DIR, stock_effect=False):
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
        if stock_effect:
            print('EFFECT.IDX/.SND: stock (--stock-effect)')
        else:
            size, ext, rep = build_effect(img, wmd, tmp)
            print('EFFECT.SND: %d / %d B (extended lines: %s)' % (size, EFFECT_SIZE, ext))
            for i, s, r, b in rep:
                print('  line %2d id %2d  %-34s %5d Hz %6d B' % (i, i + 1, s, r, b))
        size, rep = build_menu(img, wmd, tmp)
        print('MENUSND.PSB: %d / %d B' % (size, MENU_DATA))
        for i, s, r, b, sb in rep:
            print('  menu %d  %-34s %5d Hz %6d B (stock %d B)' % (i, s, r, b, sb))
        durations, tracks = build_music(img, wmd, tmp)
        print('music durations (ms):', durations)
        print('random first in-game track:', ', '.join(patch_playlist(img)))
    img.f.close()


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--stock-effect']
    if len(args) < 2:
        sys.exit(__doc__)
    main(*args[:3], stock_effect='--stock-effect' in sys.argv)

# Worms WWP PS1: EFFECT (94 dòng) và MENUSND → W.M.D

Nguồn:
- Log id âm thanh lúc chạy (EmuX headless, Quick Match, sound id = line + 1). Mở khoá mọi vũ khí bằng cách sửa RAM (đạn int32[67] ở 0x8014E918 + đội×0x218, delay ngay sau; scheme int16[67] ở 0x8003004A/0x80030158). Đã thử 57 vũ khí và sự kiện (đi, nhảy, lộn ngược, rơi nước, chìm, đầu hàng, hết giờ, teleport, dây ninja…).
- Danh sách số âm thanh Project X: https://steamcommunity.com/app/217200/discussions/0/1470841715980479275/ (Jimmy NoShoes, 2017). Thứ tự khớp PS1 từ dòng 30 đến 70 (dòng 42 = PX 66 … dòng 70 = PX 99; WWP bỏ bớt vài tiếng nên độ lệch tăng dần). Dùng cho các dòng ghi "PX n".
- Danh sách file Wav/Effects của WA PC (gogdb manifest) chỉ để đối chiếu tên.

Số dòng: 60 chắc chắn, 13 khá chắc, 21 đoán.

| line | stock (s, Hz, loop) | sự kiện | mức | clip W.M.D mới |
|---|---|---|---|---|
| 0 | 1.540 s, 4000, loop | loop dưới nước? (PX 4 "Underwater", chưa nghe thấy) | đoán (neo để thử) | SinkBubbles_02 |
| 1 | 0.356 s, 11025, - | tiếng worm (PX 9-14: rơi lộn ngược / hắt hơi?) | đoán (neo để thử) | WormDoubleJump_03 |
| 2 | 0.584 s, 11025, - | tiếng worm (PX 9-14?) | đoán (neo để thử) | WormDoubleJump_02 |
| 3 | 0.546 s, 11025, - | tiếng worm (PX 9-14?) | đoán (neo để thử) | WormDoubleJump_01 |
| 4 | 0.163 s, 11025, - | tiếng worm (PX 9-14?) | đoán (neo để thử) | WormImpact_01 |
| 5 | 0.602 s, 11025, - | worm ho (khí Skunk) | chắc chắn | OrcA_02 |
| 6 | 0.325 s, 11025, - | worm ho (khí Skunk) | chắc chắn | OrcC_02 |
| 7 | 0.697 s, 8000, - | ho / thở hắt (PX 15-19, ngay sau 5/6) | khá chắc | OrcA_01 |
| 8 | 0.168 s, 8000, - | ho / thở khò khè (PX 15-19) | khá chắc | OrcC_01 |
| 9 | 1.341 s, 8000, - | Freeze | chắc chắn | ElectroMagnetPulse |
| 10 | 0.277 s, 8000, - | Nuclear Test bắt đầu (chớp nổ) | chắc chắn | BunkerBusterImpact |
| 11 | 0.277 s, 8000, loop | BlowTorch chạy (loop) | chắc chắn | BlowTorchLoop |
| 12 | 0.089 s, 6000, - | worm chạm đất (sau nhảy, đu dây, rơi) | chắc chắn | WormImpact_02 |
| 13 | 0.885 s, 8000, loop | worm bị hất bay / lăn (loop, đổi cao độ) | chắc chắn | BazookaShellTail |
| 14 | 0.704 s, 8000, - | thiên thạch rơi (Armageddon) | chắc chắn | ArmageddonIncoming_03 |
| 15 | 1.703 s, 6000, - | 1.7 s (PX 45 "Round Begins"?) | đoán (neo để thử) | WormSpawn |
| 16 | 0.602 s, 6000, loop | Mole Bomb / Skunk chạy (loop) | chắc chắn | SheepRunSoilAlt |
| 17 | 0.163 s, 6000, - | Skunk kêu / nhảy | chắc chắn | MinionsJump |
| 18 | 1.003 s, 11025, loop | Skunk xả khí (loop) | chắc chắn | GasReleaseLoop |
| 19 | 1.145 s, 8000, loop | loop 1.1 s (chưa nghe thấy) | đoán (neo để thử) | FireLoop_Small_01 |
| 20 | 0.193 s, 8000, - | Mole Bomb kêu | chắc chắn | MinionsHit_01 |
| 21 | 1.109 s, 8000, loop | loop khi trận kết thúc (đội thua hết worm / đầu hàng) | chắc chắn | FireLoop_Med_01 |
| 22 | 1.547 s, 4000, loop | Earthquake rung (loop; cả Nuclear Test) | chắc chắn | ArmageddonRumbleLoop |
| 23 | 0.238 s, 8000, - | 0.24 s (chưa nghe thấy) | đoán (neo để thử) | BulletDebris_05 |
| 24 | 1.008 s, 8000, - | 1 s (PX 60 "Tss"?) | đoán (neo để thử) | FireHiss_01 |
| 25 | 0.256 s, 8000, - | 0.26 s (chưa nghe thấy) | đoán (neo để thử) | OilDrumImpact |
| 26 | 0.784 s, 6000, - | 0.78 s (chưa nghe thấy) | đoán (neo để thử) | BaseballBatImpactMetal |
| 27 | 0.234 s, 8000, - | 0.23 s (chưa nghe thấy) | đoán (neo để thử) | TeleportAccept |
| 28 | 0.704 s, 8000, - | 0.70 s (chưa nghe thấy) | đoán (neo để thử) | NinjaRopeStress_01 |
| 29 | 0.770 s, 6000, - | 0.77 s (chưa nghe thấy) | đoán (neo để thử) | FirePunchImpact |
| 30 | 0.709 s, 6000, - | cừu kêu (Sheep, Sheep Launcher, Super/Aqua Sheep) | chắc chắn | SheepIdleBaa_01 |
| 31 | 0.777 s, 4000, - | Homing Pigeon (PX 51 Pigeon Coo) | chắc chắn | SheepIdleBaa_05 |
| 32 | 1.901 s, 8000, - | máy bay (Air/Mine/Mail/Sheep Strike, Carpet, Mole Squadron; thả thùng) | chắc chắn | AirStrikeWhistle |
| 33 | 0.045 s, 8000, - | tiếng "pop" (PX 54) | khá chắc | MingVaseImpact_05 |
| 34 | 1.481 s, 22050, - | rơi xuống nước | chắc chắn | SplashLarge_01 |
| 35 | 0.548 s, 16000, loop | Salvation Army (loop nhạc) | chắc chắn | FreedomStrikeAnthem |
| 36 | 0.259 s, 8000, loop | Magic Bullet bay (loop bíp) | chắc chắn | HomingReleaseLoop_02 |
| 37 | 2.058 s, 4000, loop | Old Woman lẩm bẩm (loop) | chắc chắn | OldLadyMutter_05 |
| 38 | 0.266 s, 8000, - | nhảy lộn ngược (backflip) | chắc chắn | WormDoubleJump_02 |
| 39 | 0.420 s, 8000, - | 0.42 s (chưa nghe thấy) | đoán (neo để thử) | StickGrenadeImpact |
| 40 | 0.644 s, 6000, - | worm bị hất văng chạm đất (đi trước loop 13) | khá chắc | WormImpact_03 |
| 41 | 0.287 s, 8000, - | 0.29 s (nghe 1 lần trong chuỗi nổ Banana) | đoán (neo để thử) | BulletDebris_02 |
| 42 | 0.493 s, 11025, loop | ngòi Dynamite cháy (loop) | chắc chắn | DynamiteFuse |
| 43 | 1.917 s, 11025, - | Teleport: worm hiện ra (PX 67) | chắc chắn | TeleportOut |
| 44 | 0.297 s, 8000, - | Teleport: chọn chỗ (PX 68) | chắc chắn | TeleportAccept |
| 45 | 1.078 s, 8000, - | nổ | chắc chắn | Explosion_01 |
| 46 | 1.246 s, 8000, - | nổ, biến thể 2 | chắc chắn | Explosion_03 |
| 47 | 0.956 s, 8000, - | nổ, biến thể 3 | chắc chắn | Explosion_05 |
| 48 | 1.506 s, 14000, - | nạp lực khi giữ ✕ (PX 72) | chắc chắn | PowerUpBar |
| 49 | 0.626 s, 8000, - | phóng: Bazooka, Mortar, Homing, Magic Bullet, Pigeon, Sheep Launcher | chắc chắn | BazookaFire |
| 50 | 0.467 s, 6000, - | Super Sheep / Aqua Sheep cất cánh (PX 76) | chắc chắn | SheepLaunch_01 |
| 51 | 1.433 s, 6000, loop | Super Sheep bay (loop, PX 77) | chắc chắn | SuperSheepFlapping |
| 52 | 0.238 s, 8000, loop | Uzi (loop) | chắc chắn | UziFireAlt |
| 53 | 0.759 s, 8000, loop | Minigun (loop) | chắc chắn | MiniGun |
| 54 | 0.728 s, 8000, - | Shotgun bắn | chắc chắn | ShotgunFire_01 |
| 55 | 0.472 s, 8000, - | Shotgun lên đạn | chắc chắn | ShotgunReload_01 |
| 56 | 0.210 s, 8000, - | Handgun mỗi phát | chắc chắn | StaticWeaponSniperFire_02 |
| 57 | 0.854 s, 8000, loop | Pneumatic Drill (loop) | chắc chắn | BunkerBusterDrillLoop |
| 58 | 0.182 s, 8000, - | đạn nảy / đất vỡ (PX 83-85) | khá chắc | BulletImpactSoil_01 |
| 59 | 0.154 s, 6000, - | Ninja Rope phóng dây | chắc chắn | NinjaRopeFire |
| 60 | 0.341 s, 6000, - | Ninja Rope dây bám | chắc chắn | NinjaRopeImpact_01 |
| 61 | 0.224 s, 8000, - | mìn kích hoạt | chắc chắn | MineArm |
| 62 | 0.028 s, 4000, - | mìn tích tắc | chắc chắn | MineTick |
| 63 | 0.507 s, 16000, - | lửa tắt (PX 90) | khá chắc | FireHiss_02 |
| 64 | 0.389 s, 8000, - | bíp tên lửa dẫn đường (PX 91) | khá chắc | HomingMissileLockOn |
| 65 | 0.042 s, 4000, - | bíp trầm: chỗ đặt không hợp lệ (PX 92; CPU lặp mỗi 1 s) | khá chắc | Crafting_Reject |
| 66 | 0.070 s, 8000, - | bíp 5 giây cuối lượt | chắc chắn | TurnTimeLowTick |
| 67 | 0.193 s, 8000, - | ném / vung (Grenade, Cluster, Banana, Holy, Axe, Bat) | chắc chắn | GrenadeThrow |
| 68 | 0.409 s, 8000, - | gậy bóng chày trúng (PX 97) | khá chắc | BaseballBatImpact |
| 69 | 2.307 s, 8000, - | nhạc home run (PX 98) | khá chắc | BaseballBatHomeRun |
| 70 | 0.206 s, 8000, - | Dragon Ball phóng (PX 99) | chắc chắn | FirePunchThrow |
| 71 | 0.301 s, 8000, - | Dragon Ball / Fire Punch trúng? (đứng sau 70) | đoán (neo để thử) | FirePunchImpact |
| 72 | 0.441 s, 8000, - | Kamikaze lao đi | chắc chắn | Kamikaze |
| 73 | 0.448 s, 8000, - | Kamikaze lao đi (đi cùng 72) | chắc chắn | FirePunchHeadband |
| 74 | 0.882 s, 8000, - | Ming Vase vỡ | chắc chắn | MingVaseSmash_01 |
| 75 | 0.761 s, 6000, - | Concrete Donkey dập xuống | chắc chắn | DonkeySmash_01 |
| 76 | 1.810 s, 8000, - | Hallelujah (Holy Grenade, Donkey, Scales of Justice) | chắc chắn | HHGHallelujah |
| 77 | 0.556 s, 8000, - | Holy Grenade nảy | chắc chắn | HHGImpactSoil_01 |
| 78 | 0.103 s, 6000, - | 0.10 s (chưa nghe thấy) | đoán (neo để thử) | MineImpactMetal_01 |
| 79 | 0.035 s, 8000, - | mìn / mảnh nhỏ rơi nảy (Mine Strike, sau nổ) | chắc chắn | MineImpactSoil_01 |
| 80 | 0.098 s, 8000, - | sủi bọt khi worm chìm | chắc chắn | SinkBubbles_03 |
| 81 | 0.116 s, 8000, - | vật rơi chạm đất (thùng, thư Mail Strike, đá Earthquake) | khá chắc | CrateImpactWeap_01 |
| 82 | 0.350 s, 6000, - | Banana nảy | chắc chắn | BananaBombImpact_01 |
| 83 | 0.357 s, 8000, - | 0.36 s (chưa nghe thấy) | đoán (neo để thử) | MingVaseImpact_01 |
| 84 | 0.073 s, 8000, - | lựu đạn / dynamite / vase nảy | chắc chắn | GrenadeImpactSoil_01 |
| 85 | 0.364 s, 8000, - | đất đá rơi (Earthquake) | khá chắc | BulletDebris_01 |
| 86 | 0.018 s, 8000, - | 0.02 s click (chưa nghe thấy) | đoán (neo để thử) | WormsSelectTab |
| 87 | 0.052 s, 8000, - | chọn vũ khí | chắc chắn | GrenadeEquip |
| 88 | 0.042 s, 6000, - | đặt Girder / bấm chọn vị trí | chắc chắn | GirderPlace |
| 89 | 0.942 s, 11025, - | worm chết (chìm, tự nổ, đầu hàng) | chắc chắn | WormDeath |
| 90 | 0.028 s, 8000, - | 0.03 s tick nhỏ (chưa nghe thấy) | đoán (neo để thử) | MineTick |
| 91 | 0.178 s, 8000, - | bước chân | chắc chắn | WalkExpand (cao độ x0.92) |
| 92 | 0.161 s, 8000, - | bước chân | chắc chắn | WalkExpand |
| 93 | 1.103 s, 8000, - | Sudden Death bắt đầu? (PX 94; 1.1 s to) | khá chắc | SuddenDeathAlert |

## MENUSND.PSB (9 dòng; menu không dùng đối tượng âm thanh của trận nên chưa log được: tất cả là đoán)

| line | stock (s, Hz) | đặc điểm | đoán dùng cho | clip W.M.D mới |
|---|---|---|---|---|
| 0 | 0.38 s, 11025 | click ngắn tắt nhanh | di chuyển con trỏ | Frontend/UI_Tab (UI_Highlight chỉ ~20 ms, quá ngắn) |
| 1 | 0.42 s, 11025 | ngắn trầm | quay lại / hủy | Frontend/UI_Reject |
| 2 | 0.84 s, 22050 | sáng, phồng lên rồi tắt | xác nhận / mở mục | Frontend/UI_Generic_Pos |
| 3 | 0.61 s, 22050 | cú đánh trầm to | chọn | Frontend/UI_Select |
| 4 | 0.22 s, 22050 | tick | đổi tab / bật tắt | Gameplay/HudIn |
| 5 | 4.65 s, 22050 | đoạn nhạc to 3 s rồi tắt dần | jingle | Fanfares/Worms |
| 6 | 3.70 s, 22050 | đoạn nhạc to | jingle | Frontend/UI_Armageddon_Fanfare |
| 7 | 5.51 s, 22050 | đoạn nhạc to, sáng | jingle | Fanfares/AveyardRiff |
| 8 | 4.49 s, 22050 | đoạn nhạc to | jingle | Frontend/UI_Rank_Up |

## Dung lượng
- EFFECT.SND: 271264 / 271632 B. Kéo dài thêm: 87, 88, 86, 33, 65, 84, 82, 77, 45, 54, 69. Không vừa: 46, 47, 76.
- MENUSND.PSB: 188496 / 257376 B. File vẫn 257460 B (đệm số 0), EDC/ECC tính lại. 9 dòng là one-shot, không phải loop.

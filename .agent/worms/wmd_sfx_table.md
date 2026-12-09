# Worms WWP PS1: EFFECT (94 dòng) và MENUSND → W.M.D

Nguồn bằng chứng: log id âm thanh lúc chạy (EmuX, Quick Match, từng vũ khí từ savestate), sound id = line + 1.

| line | stock (s, Hz, loop) | sự kiện | mức | clip W.M.D mới |
|---|---|---|---|---|
| 0 | 1.540 s, 4000, loop | loop trầm 4 kHz 1.5 s (chưa bắt được; có thể napalm/động cơ) | đoán (neo để thử) | ArmageddonRumbleLoop |
| 1 | 0.356 s, 11025, - | tiếng ngắn 0.36 s 11 kHz sáng | đoán (neo để thử) | BulletDebris_03 |
| 2 | 0.584 s, 11025, - | 0.58 s 11 kHz (nhảy lộn ngược / lò xo?) | đoán (neo để thử) | WormDoubleJump_02 |
| 3 | 0.546 s, 11025, - | 0.55 s 11 kHz (WormSpring?) | đoán (neo để thử) | WormDoubleJump_01 |
| 4 | 0.163 s, 11025, - | 0.16 s 11 kHz (va chạm worm?) | đoán (neo để thử) | WormImpact_01 |
| 5 | 0.602 s, 11025, - | 0.60 s 11 kHz (worm bị hất văng?) | đoán (neo để thử) | WormImpact_03 |
| 6 | 0.325 s, 11025, - | 0.33 s nhỏ (con trỏ / HUD?) | đoán (neo để thử) | HudIn |
| 7 | 0.697 s, 8000, - | 0.70 s (ThrowPowerUp?) - giữ ✕ nạp lực không phát nó | đoán (neo để thử) | PowerUpBar |
| 8 | 0.168 s, 8000, - | 0.17 s (ThrowRelease?) | đoán (neo để thử) | GrenadeThrow |
| 9 | 1.341 s, 8000, - | 1.34 s (tên lửa dẫn đường / RocketPowerUp?) | đoán (neo để thử) | HomingMissileFire |
| 10 | 0.277 s, 8000, - | 0.28 s cộp trầm (GrenadeImpact?) | đoán (neo để thử) | GrenadeImpactSoil_03 |
| 11 | 0.277 s, 8000, loop | BlowTorch chạy (loop) | chắc chắn | BlowTorchLoop |
| 12 | 0.089 s, 6000, - | worm tiếp đất sau nhảy; cũng lặp khi đu dây ninja | chắc chắn | WormImpact_02 |
| 13 | 0.885 s, 8000, loop | loop 0.9 s (JetPack?) | đoán (neo để thử) | JetPackThrustLoop |
| 14 | 0.704 s, 8000, - | 0.70 s tiếng vút (RocketRelease / SuperSheep?) | đoán (neo để thử) | SheepLaunch_01 |
| 15 | 1.703 s, 6000, - | 1.7 s (máy bay Air Strike?) | đoán (neo để thử) | AirstrikePassBy_LR |
| 16 | 0.602 s, 6000, loop | loop rất nhỏ (dưới nước?) | đoán (neo để thử) | SinkBubbles_01 |
| 17 | 0.163 s, 6000, - | 0.16 s | đoán (neo để thử) | AirplaneHatch |
| 18 | 1.003 s, 11025, loop | loop ồn 1 s 11 kHz (lửa / súng phun lửa?) | đoán (neo để thử) | FireLoop_Lrg_01 |
| 19 | 1.145 s, 8000, loop | loop 1.1 s (lửa nhỏ?) | đoán (neo để thử) | FireLoop_Small_01 |
| 20 | 0.193 s, 8000, - | 0.19 s nhỏ (nhặt thùng - Collect?) | đoán (neo để thử) | CratePickUpWeap |
| 21 | 1.109 s, 8000, loop | loop đổi cao độ liên tục sau khi thắng / đầu hàng | khá chắc | FireLoop_Med_01 |
| 22 | 1.547 s, 4000, loop | loop trầm 4 kHz 1.5 s | đoán (neo để thử) | ElectroMagnetLoop |
| 23 | 0.238 s, 8000, - | 0.24 s (mìn rơi chạm đất?) | đoán (neo để thử) | MineImpactSoil_01 |
| 24 | 1.008 s, 8000, - | 1 s (xèo lửa - Sizzle?) | đoán (neo để thử) | FireHiss_01 |
| 25 | 0.256 s, 8000, - | 0.26 s (thùng dầu bị va?) | đoán (neo để thử) | OilDrumImpact |
| 26 | 0.784 s, 6000, - | 0.78 s (gậy bóng chày trúng worm?) | đoán (neo để thử) | BaseballBatImpact |
| 27 | 0.234 s, 8000, - | 0.23 s (vài giây sau dịch chuyển) | đoán (neo để thử) | TeleportAccept |
| 28 | 0.704 s, 8000, - | 0.70 s (dây ninja?) | đoán (neo để thử) | NinjaRopeStress_01 |
| 29 | 0.770 s, 6000, - | 0.77 s (Fire Punch trúng?) | đoán (neo để thử) | FirePunchImpact |
| 30 | 0.709 s, 6000, - | cừu kêu khi chạy (Sheep) | chắc chắn | SheepIdleBaa_01 |
| 31 | 0.777 s, 4000, - | 0.78 s 4 kHz (cừu khác / Super Sheep?) | đoán (neo để thử) | SheepIdleBaa_05 |
| 32 | 1.901 s, 8000, - | 1.9 s khi thùng hàng thả dù xuống | khá chắc | AirStrikeWhistle |
| 33 | 0.045 s, 8000, - | 0.045 s click (vài giây sau dịch chuyển) | đoán (neo để thử) | WormsSelectTab |
| 34 | 1.481 s, 22050, - | rơi xuống nước (mảnh vụn / worm) | khá chắc | SplashLarge_01 |
| 35 | 0.548 s, 16000, loop | loop sáng 16 kHz | đoán (neo để thử) | DPB_SparkLoop_01 |
| 36 | 0.259 s, 8000, loop | loop bíp (khóa mục tiêu homing?) | đoán (neo để thử) | HomingMissileLockOnTelemetryLoop |
| 37 | 2.058 s, 4000, loop | loop 4 kHz 2 s | đoán (neo để thử) | MechIdleLoop |
| 38 | 0.266 s, 8000, - | 0.27 s | đoán (neo để thử) | GirderRotate |
| 39 | 0.420 s, 8000, - | 0.42 s xung trầm | đoán (neo để thử) | StickGrenadeImpact |
| 40 | 0.644 s, 6000, - | 0.64 s (mở dù?) | đoán (neo để thử) | ParachuteOpen |
| 41 | 0.287 s, 8000, - | 0.29 s nhỏ (Communicator?) | đoán (neo để thử) | ReplayConfirm |
| 42 | 0.493 s, 11025, loop | ngòi Dynamite cháy (loop) | chắc chắn | DynamiteFuse |
| 43 | 1.917 s, 11025, - | Teleport: tiếng dịch chuyển chính | chắc chắn | TeleportOut |
| 44 | 0.297 s, 8000, - | Teleport: bắt đầu (0.4 s trước 43) | khá chắc | TeleportAccept |
| 45 | 1.078 s, 8000, - | nổ (mọi vụ nổ) | chắc chắn | Explosion_01 |
| 46 | 1.246 s, 8000, - | nổ, biến thể 2 (đi cùng 45) | khá chắc | Explosion_03 |
| 47 | 0.956 s, 8000, - | nổ, biến thể 3 (đi cùng 45) | khá chắc | Explosion_05 |
| 48 | 1.506 s, 14000, - | bắn / ném (Bazooka, Mortar, Grenade, Cluster) | chắc chắn | BazookaFire |
| 49 | 0.626 s, 8000, - | đạn Bazooka/Mortar chạm đất ngay trước vụ nổ | khá chắc | GrenadeImpactSoil_02 |
| 50 | 0.467 s, 6000, - | 0.47 s 6 kHz to (Longbow?) | đoán (neo để thử) | StaticWeaponSniperFire_01 |
| 51 | 1.433 s, 6000, loop | loop đi bộ 1.4 s (Skunk / Mole?) | đoán (neo để thử) | SheepRunSoilAlt (cao độ x1.00) |
| 52 | 0.238 s, 8000, loop | Uzi bắn (loop) | chắc chắn | UziFireAlt |
| 53 | 0.759 s, 8000, loop | loop to 0.76 s (súng phun lửa?) | đoán (neo để thử) | StaticWeaponFlameLoop |
| 54 | 0.728 s, 8000, - | Shotgun: phát bắn (0.9 s sau 55) | chắc chắn | ShotgunFire_01 |
| 55 | 0.472 s, 8000, - | Shotgun: lên đạn trước khi bắn; cũng nghe lúc thùng rơi | chắc chắn | ShotgunReload_01 |
| 56 | 0.210 s, 8000, - | Handgun mỗi phát | chắc chắn | StaticWeaponSniperFire_02 |
| 57 | 0.854 s, 8000, loop | Pneumatic Drill (loop) | chắc chắn | BunkerBusterDrillLoop |
| 58 | 0.182 s, 8000, - | 0.18 s (đạn nảy - Ricochet?) | đoán (neo để thử) | BulletImpactSoil_01 |
| 59 | 0.154 s, 6000, - | Ninja Rope: phóng dây | khá chắc | NinjaRopeFire |
| 60 | 0.341 s, 6000, - | Ninja Rope: dây bám | khá chắc | NinjaRopeImpact_01 |
| 61 | 0.224 s, 8000, - | mìn kích hoạt | chắc chắn | MineArm |
| 62 | 0.028 s, 4000, - | mìn đếm tích tắc | chắc chắn | MineTick |
| 63 | 0.507 s, 16000, - | worm chết (sau Kamikaze) | khá chắc | WormDeath |
| 64 | 0.389 s, 8000, - | 0.39 s xung to (Minigun?) | đoán (neo để thử) | MiniGun |
| 65 | 0.042 s, 4000, - | 0.04 s (đổi worm?) | đoán (neo để thử) | WormSelect |
| 66 | 0.070 s, 8000, - | bíp 5 giây cuối lượt | chắc chắn | TurnTimeLowTick |
| 67 | 0.193 s, 8000, - | vung đòn (Battle Axe, Baseball Bat; cũng khi lựu đạn chạm lần đầu) | khá chắc | BaseballBatThrow |
| 68 | 0.409 s, 8000, - | 0.41 s | đoán (neo để thử) | MingVaseSmash_01 |
| 69 | 2.307 s, 8000, - | 2.3 s (Armageddon / Nuke?) | đoán (neo để thử) | ArmageddonExpl_01 |
| 70 | 0.206 s, 8000, - | Dragon Ball phóng | khá chắc | FirePunchThrow |
| 71 | 0.301 s, 8000, - | 0.30 s (đấm trúng?) | đoán (neo để thử) | FirePunchImpact |
| 72 | 0.441 s, 8000, - | Kamikaze lao đi | khá chắc | Kamikaze |
| 73 | 0.448 s, 8000, - | Kamikaze lao đi (đi cùng 72) | khá chắc | FirePunchHeadband |
| 74 | 0.882 s, 8000, - | 0.88 s (BaseBallBatJingle?) | đoán (neo để thử) | BaseballBatHomeRun |
| 75 | 0.761 s, 6000, - | 0.76 s tăng dần (RocketPowerDown?) | đoán (neo để thử) | TelepoterIn |
| 76 | 1.810 s, 8000, - | 1.8 s nổ to (Holy Grenade?) | đoán (neo để thử) | HHGExpl |
| 77 | 0.556 s, 8000, - | 0.56 s (Old Woman?) | đoán (neo để thử) | OldLadyMutter_01 |
| 78 | 0.103 s, 6000, - | 0.10 s | đoán (neo để thử) | MineImpactMetal_01 |
| 79 | 0.035 s, 8000, - | mảnh vụn rơi, lặp dày sau nổ / đạn | khá chắc | BulletDebris_10 |
| 80 | 0.098 s, 8000, - | 0.10 s | đoán (neo để thử) | CrateImpactHealth_01 |
| 81 | 0.116 s, 8000, - | thùng hàng tiếp đất | khá chắc | CrateImpactWeap_01 |
| 82 | 0.350 s, 6000, - | 0.35 s tiếng vút | đoán (neo để thử) | ProdThrow |
| 83 | 0.357 s, 8000, - | 0.36 s (squeak?) | đoán (neo để thử) | MingVaseImpact_01 |
| 84 | 0.073 s, 8000, - | lựu đạn / dynamite nảy | chắc chắn | GrenadeImpactSoil_01 |
| 85 | 0.364 s, 8000, - | 0.36 s trầm nhỏ | đoán (neo để thử) | CrateImpactUtil_01 |
| 86 | 0.018 s, 8000, - | 0.02 s click to | đoán (neo để thử) | WormsSelectTab |
| 87 | 0.052 s, 8000, - | chọn vũ khí trong bảng | chắc chắn | GrenadeEquip |
| 88 | 0.042 s, 6000, - | đặt Girder | chắc chắn | GirderPlace |
| 89 | 0.942 s, 11025, - | khi đầu hàng / thắng trận | khá chắc | Crafting_Complete |
| 90 | 0.028 s, 8000, - | 0.03 s tick nhỏ | đoán (neo để thử) | MineTick |
| 91 | 0.178 s, 8000, - | bước chân (xen kẽ với 92) | chắc chắn | WalkExpand (cao độ x0.92) |
| 92 | 0.161 s, 8000, - | bước chân (xen kẽ với 91) | chắc chắn | WalkExpand |
| 93 | 1.103 s, 8000, - | 1.1 s to (StartRound / Sudden Death?) | đoán (neo để thử) | ArmageddonSiren |

## MENUSND.PSB (/SOUND/MENUSND.PSB, 9 dòng, không log được id: tất cả là neo để thử)

| line | stock (s, Hz) | đặc điểm | đoán dùng cho | clip W.M.D mới |
|---|---|---|---|---|
| 0 | 0.38 s, 11025 | click ngắn tắt nhanh | di chuyển con trỏ | Frontend/UI_Highlight |
| 1 | 0.42 s, 11025 | ngắn trầm | quay lại / hủy | Frontend/UI_Reject |
| 2 | 0.84 s, 22050 | sáng, phồng lên rồi tắt | xác nhận / mở mục | Frontend/UI_Generic_Pos |
| 3 | 0.61 s, 22050 | cú đánh trầm to | chọn | Frontend/UI_Select |
| 4 | 0.22 s, 22050 | tick | đổi tab / bật tắt | Frontend/UI_Tab |
| 5 | 4.65 s, 22050 | đoạn nhạc to 3 s rồi tắt dần | jingle | Fanfares/Worms |
| 6 | 3.70 s, 22050 | đoạn nhạc to | jingle | Frontend/UI_Armageddon_Fanfare |
| 7 | 5.51 s, 22050 | đoạn nhạc to, sáng | jingle | Fanfares/AveyardRiff |
| 8 | 4.49 s, 22050 | đoạn nhạc to | jingle | Frontend/UI_Rank_Up |

## Dung lượng
- EFFECT.SND: 269920 / 271632 B (kéo dài thêm: 87, 88, 86, 33, 65, 84, nổ 45/46/47/54/69; 76 không vừa).
- MENUSND.PSB: 257360 / 257376 B, file giữ 257460 B, EDC/ECC tính lại.
- Mức bằng chứng: 20 chắc chắn, 17 khá chắc, 57 đoán.

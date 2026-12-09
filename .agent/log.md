# Nhật ký EmuX

Mỗi dòng ghi một việc, mới nhất ở trên cùng.
Ghi cả việc thành công lẫn việc thất bại hay bỏ dở, kèm lý do và đầu mối để làm tiếp.
Trạng thái hiện tại của dự án nằm ở [context.md](context.md).

Ký hiệu: `✓` xong · `✗` thất bại hoặc bỏ · `~` gác lại, có thể làm tiếp · `?` câu hỏi còn mở

Mẫu: `ngày | ký hiệu | mảng | việc gì, kết quả, lý do, đầu mối | commit/tag`

```
2026-12-09 | ✓ | worms    | gộp bản WWP: iCloud/Worm_WP.chd = Worm_WP_maps_wmd.chd (đồng hồ + map Armageddon/Manhattan + giọng W.M.D). So FRONT.BIN: W.M.D chỉ sửa 0x8004F104/1A4/1C8, 0x800608C4, 0x80071EA8, vùng 0x800879B8.. — không đụng chỗ vá map. Test Chrome: khởi động, danh sách map mới, Quick Game vào trận. Bản Worm_WP cũ (chỉ đồng hồ) còn ở ~/Downloads/Worm_WP.chd | —
2026-12-09 | ✓ | worms    | ROM Worms Armageddon (E) PS1 (từ .bin.ecm, giải bằng unecm tự viết): đồng hồ dính đúng lỗi WWP (font số cùng byte, '1','2' rộng 7; khung 28px; lệch dọc 4/6). Áp 3 bản vá WWP lên GAMEENG.BIN (patch_timer_position.py thêm mẫu cho WA: 'and v0,a3,v0'). Đo Chrome: số thứ 2 đứng yên, lề 5/5/5/5. File: iCloud/Worm_WA.chd. Bản PAL 320×256, khung ở y≈224 | —
2026-12-09 | ~ | worms    | ROM Worms PS1: chạy add_wmd_speech.py lên Worm_WP.chd (đồng hồ) → iCloud/Worm_WP_wmd.chd, và lên bản map của phiên kia → iCloud/Worm_WP_maps_wmd.chd (224867 sector). Test EmuX Chrome headless: đường giọng thường qua stub vẫn vào trận; bản ép luôn random vào trận, RAM có IDX W.M.D (46 câu, 22050 Hz) cạnh EFFECT.IDX và bảng âm thanh game nhận 22050. Chưa test: nhãn "W.M.D Random" trong menu Options (script không điều hướng tới được), nghe thật trên iPhone. Lưu ý test: drive_rom.py cố định cổng CDP 9342, hai phiên chạy cùng lúc sẽ dính nhau → dùng cổng khác | —
2026-12-09 | ~ | worms    | ROM Worms PS1: thêm theme Manhattan + map New York + 21 map Worms Armageddon (E) vào danh sách Custom Terrain của WWP. File: iCloud/Worm_WP_maps.chd. Script .agent/worms/add_armageddon_maps.py (chạy sau 3 bản vá đồng hồ). Đã test Chrome: khởi động, tên map mới hiện ngay sau 18 map gốc, chọn được; bảng file RAM có đủ mục mới đúng LBA. Chưa test: ảnh xem trước, vào trận trên map mới, đổi sang theme Manhattan (không thoát được màn chọn khi chạy headless) | —
2026-12-09 | ✗ | worms    | thêm đủ 55 map WA: không được, bảng file của game (SLUS 0x8003CF64) chỉ chứa 339 file (340 là treo lúc khởi động), WWP dùng 326. Đã bỏ MISH00..09 (không dùng) để lấy chỗ. Thư mục MISSIONS đầy nên map mới để ở DATAPSX/WATER/W*.IMG. Đầu mối nếu muốn thêm: dời bảng file sang vùng RAM trống + sửa code SLUS 0x8001C2B0/0x8001C680 | —
2026-12-09 | ✗ | worms    | các lần đen màn hình khi thêm map đều do tràn bảng file, không phải do dời thư mục hay sửa path table | —
2026-12-09 | ~ | worms    | ROM Worms PS1: script cắm .agent/worms/add_wmd_speech.py thêm 20 bộ giọng W.M.D (8 nước + 12 tiếng Anh, từ app iOS Mobilize, FMOD .bank → vgmstream) + mục "W.M.D Random" (chỉ số 35) trong Options/Speech: mỗi trận bốc 1 bộ. WWP chỉ nạp 1 bộ giọng/trận (FRONT 0x8004F060, SPU 512 KB: EFFECT 265 KB + bộ ≤232864 B) nên không làm được mỗi đội 1 giọng. Bảng tệp game đã đầy 339 (script map) → không thêm tệp: dữ liệu là sector thô cuối đĩa, đọc bằng LBA (SLUS 0x8001BF94). Game dùng tần số từng câu (GAME 0x8004A51C) nên bộ giọng 10–22 kHz. Build thử trên đĩa gốc: 20 bộ vừa, Whisper nghe lại đúng ô. Chưa chạy thử trong emulator; chờ script map xong rồi chạy sau cùng | —
2026-12-09 | ✗ | n64      | bàn hướng làm core N64 (nhẹ nhất: ParaLLEl-N64 + Rice, thông dịch; vẫn nặng hơn PS1 có bộ dịch ~5–10 lần). Người dùng bỏ: ít game đáng chơi trên mobile. Chưa build gì | —
2026-12-09 | ✓ | upload   | file đẩy lên > 150MB (mọi loại, trước là 200MB) chỉ lưu vào IndexedDB, không tự mở; file lớn lưu thẳng File (không đọc cả vào RAM). Sửa quickHash sao lưu cloud: Blob trước bị băm thành mảng rỗng → giờ băm theo size. Test Chrome: 160MB chd/cbz không mở, 100MB vẫn mở | EmuX_9.87
2026-12-09 | ✓ | worms    | ROM Worms PS1: khung đồng hồ 28×22 → 29×22 (lòng 26→27px) để số cách đều 5px cả 4 phía (trước trái 5 phải 4). Khung là bitmap 8bpp HUD tự vẽ lúc chạy (bitmap_new a1=28 a2=22 tại 0x80085468, lưu HUD+0x238), không phải ảnh trên đĩa. Đo 45–40: L5 R5 T5 B5, góc bo ổn. File: Worm_WP.chd (iCloud + Downloads). Script: .agent/worms/patch_timer_box.py (chạy sau position + font) | —
2026-12-09 | ✓ | worms    | ROM Worms PS1: số đếm ngược lệch 1px ở 20–29 (và 10–19) do font số của đồng hồ (4 font FNT id 8–11 trong mỗi GAME*.BIN, RAM 0x80122CEC..) có '1','2' rộng 7 còn số khác 8, bước nhảy = rộng+1. Nới '1','2' lên 8 (thêm cột nền trái, h0 5→4), xoá 1 điểm AA mờ góc trên trái '2', xếp lại bitmap chồng nhau cho vừa 828 byte. File: ~/Downloads/Worms World Party (USA) [timer fixed].chd. Script: .agent/worms/patch_timer_font.py (chạy trên bin đã vá vị trí bằng patch_timer_position.py) | —
2026-12-09 | ✗ | worms    | thử sửa rung số đồng hồ bằng làm tròn X nguyên px / ép độ rộng ảnh chữ lẻ / đổi font 7px: không ăn, gốc là độ rộng glyph số trong font riêng của đồng hồ | —
2026-12-09 | ✓ | color    | filter wful đậm hơn: saturate 0.8 → 0.9, sepia giữ 0.2 (đã so thêm 1.0) | EmuX_9.86
2026-12-09 | ✗ | color    | thử sepia 0.2 → 0.25 cho ấm hơn: hiểu sai ý, người dùng muốn đậm hơn chứ không phải ấm (sepia làm nhạt) | EmuX_9.85
2026-12-09 | ✓ | loading  | sửa đôi khi đứng không vào được game: switch0 nằm trong page00 nên bấm đổi bộ vẽ 2 lần liền lúc đang tải bị hiểu là 'chạm 2 lần để chơi tiếp' → resumeGame chạy vòng lặp khi core chưa nạp game. Chặn lan sự kiện ở switch0 + cờ window.gameLoading (initCore) để page00 bỏ qua chạm 2 lần khi đang tải; giữ 1 giây gameBack vẫn dùng được. Test Chrome với Worms: trước sửa có lỗi resumeGame, sau sửa 6/6 vào game, pause/chạm 2 lần vẫn chạy. Safari Mac không mở được phiên tự động (safaridriver hết thời gian) | EmuX_9.84
2026-12-09 | ✓ | color    | bỏ bộ màu GBA LCD dùng chung; wful dựng lại filter CSS [fil] của người dùng (contrast 1.2, saturate 0.8, sepia 0.2) + gamma: console/arcade/máy khác 1.25, GBA 1.5; GBC giữ GBC LCD (SkyEmu), NDS và GB giữ gốc. Chỉ áp trong wful.js. Đã thử 3 bộ khác (Gốc / CRT NTSC-U / NTSC-J, GBA SP, GBC dịu, bảng màu DMG/Pocket/Light): người dùng chọn filter của mình | EmuX_9.83
2026-12-08 | ✓ | shader   | Royale đổi thành: vạch quét CRT y nguyên + mặt nạ sọc dọc RGB (người dùng thích kiểu sọc của Royale, không cần tia béo); bỏ tia đổi độ rộng; GPU ngang CRT (0,128 so với 0,125 ms) | EmuX_9.99
2026-12-08 | ✓ | shader   | thêm shader Guest (tự viết theo phong cách crt-guest-advanced, không chép code GPL), tắt hết hiệu ứng mờ: tia quét đầu phẳng exp(-x^4) béo theo độ sáng, mặt nạ slot, giảm mặt nạ ở chỗ rất sáng; GPU Mac ~0,20 so với CRT ~0,13 ms (~1,5 lần). Menu Shader: CRT / Royale / Guest | EmuX_9.98
2026-12-08 | ✓ | shader   | Royale: độ rộng tia một giá trị/dòng theo kênh sáng nhất thay vì 3 kênh; GPU Mac 0,178 so với CRT 0,126 ms (~1,4 lần), hình lệch trung bình <2/255 | EmuX_9.97
2026-12-08 | ✓ | shader   | Royale bỏ quầng sáng (người dùng thấy chói) và bỏ luôn 2 lượt làm mờ; GPU Mac 0,26 so với CRT 0,125 ms (~2,1 lần). Menu Shader thêm ô trống cho đủ 3 ô | EmuX_9.96
2026-12-08 | ✓ | shader   | thêm shader Royale (tự viết theo ý tưởng crt-royale: tia quét đổi độ rộng theo độ sáng, sọc dọc RGB, quầng sáng làm mờ ở độ phân giải gốc), chọn ở menu Shader (CRT/Royale, tự chuyển sang bộ vẽ wful); GPU nặng hơn CRT ~2,4 lần (Mac 0,31 so với 0,13 ms). Chờ người dùng test nhiệt trên iPhone | EmuX_9.95
2026-12-08 | ✓ | agent    | thêm context.md + log.md + CLAUDE.md: quy ước ghi nhật ký mỗi lần cập nhật | 29f08bb
2026-12-08 | ✓ | blackbox | thêm phép đo hạ xung (probeUs/30s), số lần bấm, renderMs, hitches, slowFrames, heapMb, sự kiện settings/turbo/renderer/orientation; gửi 10 phút/lần, chia tệp ≤250 mẫu dưới hạn mức keepalive | a01b4c4, EmuX_9.94
2026-12-08 | ✓ | shader   | wful mức 3: lấy 2 dòng thay 3, HARD_SCAN -10, BRIGHT 1.06, sd tính trên CPU | d909994, EmuX_9.93
2026-12-08 | ✗ | shader   | thử lưới LCD / điểm ảnh sắc nét / CRT sọc dọc+glow / chỉ vạch quét: người dùng chọn giữ CRT lottes | —
2026-12-08 | ? | shader   | máy console đang dùng bộ màu GBA (COLOR_OTHER), hình tối và nhạt; chưa quyết có đổi không | —
2026-12-08 | ✓ | ps1      | test = bản 2 + unai + emux_rec_diag (nhánh ps1-v2-unai); giữ song song với bản phân tầng để test lâu dài | 08ff
2026-12-08 | ? | ps1      | phân tầng sinh ~41 MB WebAssembly / 12 phút, bản 2 ~8,9 MB, mà chỉ nhanh hơn 3–5%; nghi Safari dịch WebAssembly ở luồng nền gây ấm khi chơi lâu. Chờ đo Warcraft II (cảnh đông AI) | 936b vs 08ff
2026-12-08 | ✓ | ps1      | đưa bộ dịch phân tầng + unai lên stable và lated (cấu hình giống bản test) | a9cd0b7
2026-12-08 | ✓ | ps1      | đổi bộ vẽ neon → unai ở cả 3 yml: neon là thủ phạm làm iPhone nóng (phân tầng+neon ấm, phân tầng+unai mát lạnh) | 9f2ca8a
2026-12-08 | ✗ | ps1      | ms core trong hộp đen không phản ánh nhiệt; màn hình chờ và cảnh trong trận không so được với nhau | —
2026-12-07 | ✗ | ps1      | PS1 Lite (bản siêu nhẹ cho game 2D): tuỳ chọn core nhẹ đã có trong loader.js, phần còn lại không đáng làm | —
2026-12-07 | ✗ | ps1      | PSXRecomp (dịch tĩnh sang C): phải làm riêng từng game, mất nhiều tuần, bản web chưa vào mã chính | —
2026-12-07 | ~ | rewind   | bản mẫu 10 giây lưu một lần, giữ góc dưới trái 2 giây để tua; người dùng thấy quá thưa. Nằm ở git stash "rewind 10s prototype" | stash@{0}
2026-12-07 | ~ | ngage    | EKA2L1 dịch được sang wasm (49 thư viện); gác vì quá nặng (chỉ có dyncom), thiếu EGL/WebGL2/âm thanh/pthreads, firmware QD không khớp với game N-Gage 2.0 | —
2026-12-07 | ✓ | ps1      | ghim pcsx_rearmed ở commit đã kiểm chứng (22/22 mốc giống trình thông dịch) | f8f3926
2026-12-07 | ✓ | ps1      | bỏ qua vòng chờ + bộ dịch MIPS→WebAssembly (xem .github/wasmrec/README.md), hộp đen bản đầu, sửa vòng lặp game | 42c753f
2026-12-05 | ✓ | j2me     | core J2ME (.j2w) | 36b375b
2026-12-01 | ✓ | vb       | Virtual Boy (Beetle VB, NEED_BPP=16) | 5d659a0
```

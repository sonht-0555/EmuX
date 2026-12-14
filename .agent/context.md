# EmuX: bối cảnh cho AI làm tiếp

Tệp này tóm tắt những gì đã làm và đã quyết định từ ngày 2026-12-05 đến 2026-12-08, để AI khác (hoặc một phiên mới) làm tiếp mà không cần đọc lại cuộc trò chuyện cũ.
Kỹ thuật sâu về recompiler PS1 nằm ở [`.github/wasmrec/README.md`](../.github/wasmrec/README.md). Tệp này không lặp lại phần đó.

Cập nhật lần cuối: 2026-12-08, bản web `EmuX_9.86`.

Tệp này chỉ ghi trạng thái hiện tại: khi có gì thay đổi thì sửa đè cho đúng. Lịch sử từng việc, kể cả việc thất bại, ghi ở [log.md](log.md), mỗi việc một dòng.

---

## 1. Dự án và cách làm việc

- **EmuX:** trình giả lập chạy trên web, dạng PWA. Bản chạy thật ở `emux.io.vn`, phục vụ từ thư mục `docs/`.
  - `docs/` do `build.sh` sinh ra: script này tăng phiên bản `EmuX_x.xx` trong `sw.js`, chép mã nguồn sang `docs/` rồi nén JS/CSS/HTML.
  - **Chỉ sửa trong `src/`, không sửa tay `docs/`.**
  - `build.sh` bỏ qua `.agent`, `.github`, `station`, nên tệp này không bị đưa lên web.
- **Bộ nén của `build.sh`:**
  - Xoá mọi đoạn `//...` tới cuối dòng, rồi nối tất cả thành một dòng.
  - Không viết `//` bên trong chuỗi hay template string, kể cả chú thích trong WGSL.
  - Sau khi build, kiểm tra lại cú pháp: `node -e "require('vm').createScript(require('fs').readFileSync('docs/src/core/<f>.js','utf8'))"`.
- **Người dùng:**
  - Nói tiếng Việt, muốn câu trả lời ngắn gọn.
  - Test trên iPhone 13 Pro (iOS 26), hay bật chế độ Tiết kiệm pin. Khi đó nhịp vẽ chỉ còn 30 lần mỗi giây.
- **Quy tắc người dùng đã đặt:**
  - Hỏi trước khi đổi tính năng của EmuX.
  - Build và đẩy thì được tự làm: tự chạy `build.sh`, commit, push `main`, chạy workflow core.
  - Với tính năng mới, người dùng có lúc muốn test trước rồi mới build. Hỏi nếu không rõ.
  - Không sửa ROM hay tệp gốc trong `~/Downloads`; chép ra chỗ khác rồi làm trên bản sao.
  - Test xong trên iPhone hoặc Safari thì tự dừng các server thử: CDP, safaridriver, `serve_coep`.
  - Không force-push.
- **Chú thích code:** viết bằng tiếng Việt, theo phong cách đang có trong repo.

## 2. Core và các nhánh build

Có 3 bộ core, mỗi bộ do một workflow trong `.github/workflows/` build. Tất cả chạy bằng `workflow_dispatch` (chạy tay).

| Nhánh core | Workflow | emsdk | Ghi chú |
|---|---|---|---|
| `stable` | `build-all-cores.yml` | 3.1.46 | Build lại cả 17 core, mất khoảng 25–35 phút vì FBNeo và MAME rất lâu |
| `lated` | `build-all-cores-latest.yml` | bản mới nhất | Dùng `em++`, có thêm `GROWABLE_ARRAYBUFFERS=0` |
| `test` | `build-core-test.yml` | 3.1.46 | Chỉ build các core đang thử. Hệ máy nào không có trên `test` thì EmuX lấy từ `stable` |

- **Chạy workflow từ một nhánh khác `main`:**
  - Lệnh: `gh workflow run build-core-test.yml --ref <nhánh>`.
  - Cách này dùng được cấu hình thử mà không đụng `main`.
- **Mã hash trong hộp đen:** là 4 ký tự cuối của commit trên nhánh đích (`git ls-remote origin test`), ví dụ `08ff`.
- **Cấu hình PS1 hiện tại:**
  - Giống hệt nhau ở cả 3 tệp yml: bản vá `retro/pcsx_wasmrec.patch` (bộ dịch phân tầng), pcsx_rearmed ghim ở commit `739260736b4d…`, và `BUILTIN_GPU=unai`.
  - Giữ cấu hình PS1 trong 3 tệp giống nhau.
- **Nhánh `test` hiện chứa bản 2 + unai có bộ đếm (`08ff`),** build từ nhánh `ps1-v2-unai`.
  - Nếu chạy lại `build-core-test.yml` từ `main`, core test sẽ bị ghi đè thành bản phân tầng.
  - Người dùng muốn giữ cả hai bản để test lâu dài.

## 3. PS1: chuyện máy nóng (đã giải quyết)

1. **Triệu chứng:** core PS1 làm iPhone ấm dần, còn FBNeo ép xung 200% thì không.
2. **Đã thử:**
   - Bộ dịch phân tầng + neon (`a0ea`): ấm.
   - Bản 2 + unai (`ca49`): mát.
   - Bản 3 + unai (`2459`): mát.
   - Bộ dịch phân tầng + unai (`85c0`): "mát lạnh".
3. **Kết luận:** thủ phạm là **bộ vẽ neon**, không phải bộ dịch. Đã chuyển cả 3 bộ core sang unai và đưa bộ dịch phân tầng lên `stable` và `lated`.
   - Không quay lại dùng neon.
   - Ghi chú cũ trong `wasmrec/README.md` nói đổi sang unai không giúp gì: đúng về thời gian xử lý mỗi khung, nhưng sai về nhiệt.
4. **Phát hiện phụ:** thời gian core trong hộp đen **không phản ánh nhiệt**. Bản `85c0` vẫn tăng dần thời gian core mà máy lại mát. Màn hình chờ và cảnh trong trận cũng không so được với nhau.
5. **Còn mở:**
   - Bộ dịch phân tầng + unai chơi rất lâu vẫn hơi ấm lên; để yên thì mát.
   - Hộp đen sau 12 phút chơi Worms:

     | | Phân tầng | Bản 2 |
     |---|---|---|
     | WebAssembly sinh ra | ~41 MB (13,1 nghìn khối + 481 vùng) | ~8,9 MB (13,7 nghìn khối) |
     | Thời gian core so với bản 2 | thấp hơn chỉ ~3–5% | — |

   - Nghi do Safari phải dịch số WebAssembly đó sang mã máy ở luồng nền. Chưa chứng minh.
   - Người dùng vẫn cần một bản mạnh cho cảnh đông, ví dụ Warcraft II nhiều AI bị lag, nên **không bỏ bộ dịch phân tầng**.
   - Khi có dữ liệu Warcraft trên cả hai bản thì so lại.
6. **Các nhánh thử:**
   - `ps1-v2-unai`: bản vá `pcsx_wasmrec_v2.patch`, có `emux_rec_diag`.
   - `ps1-v3-unai`: dịch theo vùng + biên dịch nền, tag `d7b8`.
   - `ps1-tiered-unai`.
   - Nhánh sao lưu cục bộ: `backup-before-squash-20261207`.

## 4. Hộp đen (`src/core/cloud.js`)

- **Nơi lưu:** gửi lên Cloudflare Worker `https://emux-cloud.hoangtuanson91.workers.dev`, mã `emux-blackbox`.
  - Liệt kê: `GET /list/emux-blackbox`.
  - Đọc: `GET /get/emux-blackbox/<phiên>_NNN.json`.
- **Mã phiên:** dạng `20261208-081821-ftsb`, **theo giờ UTC**. Người dùng ở UTC+7, nên "15:18" ứng với `0818`.
  - Mở lại app là sang phiên mới. Ghép các phiên liền nhau theo giờ.
- **Khi nào gửi:** 10 phút một lần, và mỗi khi app bị ẩn.
  - Dữ liệu chia thành nhiều tệp, mỗi tệp tối đa 250 mẫu.
  - Tổng dữ liệu gửi bằng keepalive giữ dưới 60 KB.
- **Mỗi giây ghi:** `time, avgMs, maxMs, frames, rafs, rafGapMs, audioMin, audioStarved, diag, renderMs, hitches, slowFrames, inputs, heapMb, probeUs`.
  - `diag`: bộ đếm của bộ dịch PS1, đọc từ `Module._emux_rec_diag`. Tên các cột nằm trong `BB_DIAG`.
  - `probeUs`: cứ 30 giây chơi lại chạy một phép tính cố định. Bỏ lần đầu (JIT chưa khởi động xong). Nếu số này tăng dần thì máy đang bị hạ xung vì nóng.
- **Sự kiện:** load, settings (repo, bộ vẽ, tua nhanh, kích thước khung nhìn, tuỳ chọn core), `core|<tag>`, renderer, switchRenderer, turbo, orientation, pause/resume, hidden/visible, saveState/loadState, error/reject.
- **Không đo được:**
  - Nhiệt độ thật và pin.
  - Thời gian GPU.
  - Việc Safari dịch WebAssembly ở luồng nền.
  - Hình vẽ sai.
  - Độ trễ nút bấm.
  - 10 phút cuối nếu Safari sập đột ngột.
- **Cách làm việc với người dùng:** khi có lỗi, người dùng chỉ báo giờ (giờ Việt Nam) và tên game; AI tự tìm phiên rồi đọc quanh mốc đó.

Đoạn đọc nhanh mỗi phút:
```python
import json, urllib.request, urllib.parse, statistics
API='https://emux-cloud.hoangtuanson91.workers.dev'; UA={'User-Agent':'emux-blackbox-reader'}
get=lambda p: json.loads(urllib.request.urlopen(urllib.request.Request(API+p,headers=UA),timeout=60).read())
s='20261208-081821-ftsb'
parts=sorted(o['Key'].split('/')[-1] for o in get('/list/emux-blackbox') if o['Key'].split('/')[-1].startswith(s))
rows=[]; events=[]
for p in parts:
    d=get('/get/emux-blackbox/'+urllib.parse.quote(p)); rows+=[dict(zip(d['fields'],x)) for x in d['samples']]; events+=d.get('events',[])
# gom theo phút: (r['time']-rows[0]['time'])//60, bỏ các mẫu frames == 0 (đang pause hoặc app bị ẩn)
```

## 5. Shader `src/core/video/wful.js`

- **Nền:** CRT kiểu crt-lottes, chạy trên WebGPU, vẽ ở độ phân giải thật của màn hình.
- **Đã thử các kiểu khác:** lưới LCD, điểm ảnh sắc nét, CRT sọc dọc + glow, chỉ vạch quét. Người dùng thấy **bản hiện tại vẫn đẹp nhất**.
- **Chỉnh ở mức 3 (đã lên ở `EmuX_9.93`):**
  - Mỗi điểm chỉ lấy 2 dòng gần nhất thay vì 3.
  - `HARD_SCAN` đổi từ -8 thành -10, sáng bù `BRIGHT = 1.06`.
  - `sd` tính sẵn trên CPU (uniform 32 byte).
- **Chọn shader (từ `EmuX_9.95`):** menu Cài đặt có nhóm *Shader.* (CRT / Royale / Guest), lưu ở `local('shader')`.
  - Chọn shader thì tự chuyển sang bộ vẽ `wful`. Có hiệu lực từ lần mở game sau.
  - Royale: vạch quét CRT y nguyên, chỉ thay mặt nạ chấm chéo bằng sọc dọc RGB kiểu Trinitron (người dùng thích kiểu sọc này). GPU ngang CRT. Các bản Royale trước (tia béo theo độ sáng, quầng sáng) đã bỏ, xem log.
  - Guest tự viết (không chép code GPL) theo phong cách crt-guest-advanced, người dùng muốn tắt hết hiệu ứng mờ: tia quét đầu phẳng exp(-x^4) béo theo độ sáng, mặt nạ slot, giảm mặt nạ ở chỗ rất sáng. GPU ~1,5 lần CRT. (Shader Xeno thử thay Guest ở 6.13 đã bỏ ở 6.39 vì người dùng thấy không hợp; `local('shader')` = 'xeno' tự về 'crt'.)
- **Bộ màu (từ `EmuX_9.83`, chỉ trong `wful.js`):**
  - GBA và mọi máy console/arcade dùng filter của người dùng dựng lại trong shader (giống CSS `[fil]`: contrast 1.2, sepia 0.2, nhưng saturate 0.9 thay 0.8 cho màu đậm hơn chút), thêm gamma: console 1,25, GBA 1,5.
  - GBC giữ bộ chỉnh màu GBC LCD của SkyEmu. NDS và Game Boy đen trắng giữ màu gốc.
  - Các bộ màu đã thử và bị loại nằm trong log.

## 5b. Game giải đố trong thư viện (nhóm Puzzle)

- Thư viện (`src/interface/page01.js`, `listGame`) có một dòng nhóm **Puzzle** `_Games` (cùng cơ chế nhóm G01): bấm vào thì hiện Klotski, Shikaku, Xenospore.
- Klotski, Shikaku: game tự viết trong `src/utils/wsg/` (bảng màu theo Klotski).
- **Xenospore** (Aviv Levy, itch.io, Godot 3.5, bản HTML5 có threads): `src/utils/wsg/xenospore/`, chơi riêng (người dùng xác nhận EmuX là dự án cá nhân).
  - Gói đang dùng: `Xenospore_v20.pck` (`mainPack` trong `GODOT_CONFIG`) = gói gốc + `window/size/width` 320→390 (iPhone 13 Pro dọc = đúng ×3, kín ngang) + 40 màn tự sinh Level41-80 + bản mobile (script .gd thay .gdc qua `.remap`, nguồn ở `~/Downloads/Xenospore_mod/patch`, build bằng `tools/build_mobile.sh`):
    - Chế độ chạm có sẵn của game (chạm chọn ô → bấm nút hành động) bật cả trên web có màn cảm ứng (`Menu.os_has_touch`).
    - Màn dọc: mọi thứ ở 4 px thật mỗi pixel game (`PORTRAIT_PX`; người dùng thấy ×6 to quá): HUD, màn thắng, menu phóng 4/3 trên nền ×3 (thanh trên/dưới, tránh tai thỏ qua `xenoInsets()` trong index.html; mép trên làm tròn `grid_snap` để vị trí × 3 chia hết cho 4 px, không thì pixel chữ/icon lệch pha với vạch CRT); chọn level là lưới cuộn dọc; nút UIButton kéo >6px thì cuộn, không bấm. Bàn cờ ×4 nếu vừa, không thì ×3. Màn dọc theo ảnh thiết kế của người dùng (`~/Downloads/Xenospore_mod/design/*_292x633.png`, 1 px ảnh = 1 đơn vị HUD = 4 px thật): HUD ẩn icon nhà, số nhà ở x=5; dòng "LV.05 07/02 - 05/05" = lượt tối thiểu/lượt đã đi - nhà còn/tổng nhà (`LevelInterface.refresh_status`, không còn số nhà ở trên; xám tối 0.2 như chữ nút tắt) thay chữ nút khi nút không có việc (Select Tiles/No Action); Destroy/Cleanse/Activate… vẫn hiện trên nút; dòng mô tả ô x=2. Đã bỏ chạm 2 lần để phá ô (người dùng thấy khó dùng), phá ô bằng nút Destroy như gốc. Thắng màn thì tự sang màn sau, không hiện màn tổng kết (`ScoreInterface.gd`, vẫn lưu điểm). Menu: nền đen đặc, nút quay về (dùng chung mọi màn menu) đặt cố định đúng ô 20×20 của nút menu HUD (góc dưới phải từ v17) (không theo tỉ lệ chiều cao màn), mũi tên vẽ lại theo lưới pixel game cùng vị trí texture như icon menu → thân mũi tên trùng gạch giữa ở mọi chiều cao màn, tiêu đề "SELECT LEVEL"/"SETTINGS"/"CREDITS" viết hoa ở góc trên trái (`header_label`, y=2), chân trang chỉ còn link "avivlevy.itch.io" căn giữa màu xám tối, cùng hàng với dòng level/Turns trong game (đỡ giật khi chuyển); 3 icon rộng 44 + khe 4 (lưới 3 cột, ẩn các cột Gap) nên cách đều 48 và giữa màn; vùng bấm nút nhỏ (chơi lại, menu, back, mũi tên màn) nới bằng `res://emux/HitPad.gd` (override has_point, icon không dời); icon menu/Settings/Levels/Credits lấy từ ảnh thiết kế (lưới pixel game). Chọn level: tiêu đề "SELECT LEVEL" nhỏ ở chỗ số nhà, lưới 4 cột thẻ (ảnh bàn cờ + "Level N | số lượt tốt nhất", màn chưa chơi ảnh mờ), ẩn thanh cuộn. Bỏ nền sao; màn tải: ẩn thanh loading HTML, chỉ hiện vòng quay Godot (`#status-indeterminate`) thu nhỏ còn 1/2, cả lúc tải gói; vòng quay có CRT giả bằng CSS (`#crt-lines` vạch 2/3 px thật như shader, drop-shadow xanh trái/tím phải 1 px thật).
    - Chữ: Micro 5 (OFL, Google Fonts) thay W95FA, cỡ 11 (đúng lưới pixel, chữ hoa 5px) cho mọi chữ, tiêu đề 22; `use_font_oversampling = false`. W95FA không có lưới pixel ở 5–7px (nhòe); 3x3 bị bỏ. Nút menu vẽ lại 11×11 bằng nút chơi lại (`patch/icons`, WebP nhét lại vào header .stex gốc: ô độ dài = 4 + cỡ WebP).
    - CRT (`effects/crt/crt.shader` + `Crt.gd`): 1 vạch tối mỗi pixel icon (pixel nhỏ nhất: icon 2 texel/pixel game) → `px` = dọc 2, ngang 3, đếm hàng từ mép trên; vạch nhạt hơn khi px=2 (`dark`); camera dời bàn cờ theo số px chẵn để bàn cờ cùng lưới (Crt.gd cập nhật khi đổi cỡ), tách màu lệch đúng 1 px, lấy mẫu giữa pixel.
    - Icon: bộ SVG 24px của người dùng (`~/Downloads/Xenospore_mod/icons/svg`) → `patch/icons24` (raster 24×24, ruột trắng/xám hover/đỏ pressed, viền đen 1px, ảnh 80×80 trong .stex với cỡ hiển thị khai báo 40×40 = 2 texel mỗi pixel game, nên 1 pixel icon = 3 px thật trên iPhone dọc/ngang). Ghép: reload, menu→burger_menu, setting→cog, Credit→credits, out→exit, letter-m-circle→level_selection, back→return, back map/next map→previous/next, audio, chevron-right-2→play; close và undo chưa dùng. Bộ icon gốc xuất ở `icons/xenospore_icons.png`.
  - Hard Mode (Settings, dòng cuối, lưu ở `user://emux.cfg`): mất nhà nào là thua, bắt đầu lượt vượt lượt tối thiểu là thua (`AIManager.gd`). Bảng lượt tối thiểu `res://emux/Hard.gd` sinh từ `~/Downloads/Xenospore_mod/par.jsonl` bằng `tools/make_hard.py`: màn 41–80 lấy từ lúc sinh màn (`tools`… pool), màn gốc từ `tools/par.js` (8 tiến trình; màn gốc khó rất lâu, còn thiếu thì hiện "--" và Hard chỉ áp luật mất nhà).
  - Màn tự sinh 41–80 dễ hơn màn gốc cuối (bộ giải giải nhanh, 4–10 lượt) vì bộ sinh chỉ giữ màn giải được trong ngân sách; muốn khó hơn thì sinh lại nhắm 9–14 lượt và nhiều trạng thái.
  - Bố cục v19 (theo ảnh 292×633 người dùng, đã đo khớp pixel): chỉ còn màn chơi. Hàng dưới: Undo (trái), dòng "LV.01 | T.02.04 | H.01.03" (T = lượt tối thiểu.lượt đã đi xong — vào màn là 00, H = nhà còn.tổng nhà), Map (phải, icon sóng âm từ `icons/svg2/map.svg` người dùng gửi: lưới 12, đầu nét dọc lệch nửa ô → vẽ 2 texel/px game, trắng); chọn ô thì giữa hiện tên hành động viết hoa (DESTROY…; Hard Mode thêm "/05" = lượt còn lại, màu xám như chữ tag ô, bằng 2 Label đè lên nút) và trên đó dòng ô "Plateau 0/1 Destructible", không chọn thì không có dòng ô. Undo: chạm 1 = lùi 1 lượt (`AIManager.emux_undo` + `TileManager.emux_snapshot/emux_restore`, chụp bàn đầu mỗi lượt), chạm 2 (≤0,35 s) = confirm "Restart this map?". Map: chạm 1 = prompt số map, chạm 2 = confirm Hard (OK) / Normal (Cancel). Hộp thoại là confirm/prompt của trình duyệt qua `JavaScript.eval`. Menu/Settings/Levels/Credits/Map không còn lối vào (`Menu.start` không làm gì), cài đặt cố định: CRT bật, nhạc bật, hiệu ứng âm thanh tắt, nền lượt máy/người đen, không fast turns.
  - `index.html`: bỏ script itch, `canvasResizePolicy` 0, tự đặt cỡ canvas theo số nguyên kiểu EmuX với nền 390×180 (cạnh hẹp = 390k hoặc 180k, cạnh dài lấp đầy vì game dùng aspect expand), `viewport-fit=cover`, `navigator.audioSession.type = 'playback'` (nút im lặng iPhone không tắt tiếng) và resume AudioContext ở lần chạm; trang ẩn (`visibilitychange`/`pagehide`) thì suspend mọi AudioContext + về 'ambient', hiện lại thì 'playback' + resume (không thì tiếng chạy nền khi chuyển app). Không dùng `//` trong HTML (build nén một dòng).
  - `.wasm`/`.pck` ở cache riêng `EmuX_games` trong `sw.js` (lấy cache trước, không xoá khi đổi revision; tải .pck mới thì tự xoá .pck cũ cùng thư mục): **đổi nội dung pck thì đổi tên file** (v3...) và sửa `mainPack` + `fileSizes`.
  - Công cụ mod ở `~/Downloads/Xenospore_mod/tools`: `sim.js` (luật game, đã đối chiếu game thật: màn tự sinh và màn 80 thắng Perfect đúng số lượt dự đoán), `gen.js` (sinh màn, giữ màn bộ giải chứng minh cứu được 100% nhà), `pack_levels.js`, `pck.py`, `gdc2gd.py`. Độ khó = số lượt tối thiểu để cứu hết nhà (màn 41: 4 lượt … màn 80: 10 lượt).

## 6. Việc đã gác lại (đừng làm lại khi chưa được yêu cầu)

- **N-Gage qua EKA2L1:**
  - Đã dịch được sang wasm, cả 49 thư viện đều biên dịch xong.
  - Gác lại vì:
    - quá nặng, chỉ có trình thông dịch dyncom;
    - còn thiếu EGL/WebGL2, âm thanh Web Audio, pthreads;
    - firmware không khớp: người dùng có firmware N-Gage QD, còn bản game Worms World Party là gói N-Gage 2.0 cho Symbian 9.
  - Các sửa lỗi lúc dịch chỉ nằm ở thư mục tạm, đã mất.
- **N64:** người dùng thấy không đáng (ít game hay, chơi được trên điện thoại). Chưa build gì.
  - Nếu làm lại: nhẹ nhất là ParaLLEl-N64 + bộ vẽ Rice/gln64, CPU thông dịch, RSP HLE. Vẫn nặng hơn PS1 hiện tại nhiều (ước 5–10 lần) vì chưa có bộ dịch VR4300 → wasm.
  - Frontend còn thiếu: `SET_HW_RENDER` (lệnh 14, WebGL2), cần analog (`RETRO_DEVICE_ANALOG`), cờ link riêng từng core trong workflow.
- **Rewind (tua lại):**
  - Bản mẫu (10 giây lưu một lần, giữ 30 bản, giữ góc dưới trái 2 giây để tua) nằm trong `git stash` với tên `rewind 10s prototype (chưa dùng)`.
  - Người dùng thấy 10 giây quá thưa, không giống rewind thật.
- **PS1 Lite (tắt bớt cho game 2D):** các tuỳ chọn core nhẹ đã có trong `loader.js`. Phần còn lại không đáng làm.
- **PSXRecomp (dịch tĩnh game PS1 sang C):** phải làm riêng cho từng game, tốn nhiều tuần, và bản web chưa được đưa vào mã chính. Không khả thi cho Worms lúc này.

## 7. Các việc từ ngày 2026-12-05 đến 2026-12-07 (trước đợt trên)

- `36b375b`: core J2ME, dùng tệp `.j2w`.
- `5d659a0`: Virtual Boy (Beetle VB, `NEED_BPP=16`).
- `42c753f`:
  - Tăng tốc PS1: bỏ qua vòng chờ, rồi bộ dịch MIPS sang WebAssembly. Xem `wasmrec/README.md`.
  - Thêm hộp đen lần đầu.
  - Sửa vòng lặp game.
- `f8f3926`: ghim pcsx_rearmed ở commit đã kiểm chứng (22/22 mốc giống hệt trình thông dịch).

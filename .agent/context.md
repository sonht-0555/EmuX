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
  - Liệt kê: `GET /list/emux-blackbox`. **Bị cắt ở 725 tệp đầu** (mới nhất 20261211), không có phân trang; tệp mới vẫn lên nhưng không liệt kê được, tên phiên có 4 ký tự ngẫu nhiên nên không đoán được. Mã nguồn worker không có trong repo. Người dùng chưa muốn sửa.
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

## 4b. Ẩn trang khi đang chơi, tải core

- **Ẩn trang / máy đóng băng khi đang chơi** (`src/interface/page02.js` `autoPause`): bật màn pause y như kéo màn hình pause lên (`pauseGame`: lưu state, dừng game, `audioPauseSession`). Kích hoạt khi `visibilitychange` hidden, `pagehide`, và khi trang chạy lại (`pageshow`, `resume`, visible) mà `lastRafTime` đã đứng > 10 s. Bỏ qua khi chưa nạp game xong, đang pause sẵn, PICO-8. Người dùng đã bỏ cách fade/suspend kiểu Xenospore (`1ea5b49`, revert).
- **Tải core** (`loader.js` + `sw.js`): theo tên nhánh, jsDelivr `@<nhánh>` rồi GitHub raw; **không hỏi GitHub API**. `sw.js` `coreFromCache`: luôn lấy trong cache `EmuX_cores`, mỗi bản gắn header `X-EmuX-Revision`; revision đổi thì lần mở game kế tiếp tải lại một lần, tải lỗi thì dùng bản cũ (offline vẫn chạy). 404 (core không có ở nhánh test) cũng được lưu theo revision, để Test về stable không phải hỏi mạng. Ba workflow core có lại bước xoá cache jsDelivr của nhánh sau khi build. Hệ quả: core mới build chỉ tới máy khi build EmuX (đổi revision).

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
- **Xenospore** (Aviv Levy): `src/utils/wsg/xenospore/`, chơi riêng (người dùng xác nhận EmuX là dự án cá nhân). Đang dùng **bản Demo Steam 1.2.4** (người dùng tải `Xenospore.exe`), chạy trên engine web chính thức Godot **3.6.2** (bản threads, chỉ lấy phần web trong gói template bằng HTTP range).
  - File: `Xenospore36.js/.wasm/.worker.js/.audio.worklet.js` (đổi tên khỏi `Xenospore.*` vì `.wasm` nằm ở cache `EmuX_games` theo tên), gói `Xenospore_demo_v11.pck` (33 MB; v2 là bản mở khoá người dùng tự đẩy rồi bỏ). `sw.js`: tải `.pck`/`.wasm` mới thì xoá file cùng đuôi cũ trong thư mục. **Đổi nội dung phải đổi tên file** (v2, v3…).
  - Chơi cả 54 màn: vẫn chế độ `DEMO` (`disable_world_map`, `skip_main_menu`, file lưu `XenosporeDemo_0.save` giữ tiến độ cũ), `patch/data/levels/level_groups/demo_levels.tres` = 16 màn Demo → 20 màn còn lại theo thứ tự `old_levels.tres` → 18 màn ngoài danh sách theo ABC (gồm 2 màn test `rolling_pastures`, `sunlit_meadows`). Giống hệt bản v2 người dùng từng tự đẩy. Ảnh preview của mọi màn thay bằng ảnh 1×1 (chỉ bản đồ đảo/chọn level dùng, đều tắt) → gói 97 → 33 MB.
  - Nguồn mod: `~/Downloads/Xenospore_demo_mod` (`base/demo_base.pck` = gói tách khỏi exe, offset trong exe là tuyệt đối; `src/` = 144 script dịch ngược bằng `tools/gdc2gd.py`; `ex/` = file gốc; `patch/` = file thay; build `tools/build.sh` → `build/Xenospore_demo.pck`, .gd tự thêm `.remap`).
  - Patch: `GlobalSettings` đặt stretch số nguyên (dọc: `index.html` cho canvas bằng nửa độ phân giải màn, trình duyệt phóng ×2 pixelated, Godot 2 pixel canvas/pixel game = 4 px thật, chỉ vẽ 1/4 số điểm ảnh để đỡ nóng; ngang: canvas đủ độ phân giải, 3 px/pixel game; `index.html` `fit()` làm canvas chia hết); `main_scene` vào thẳng màn chơi; `Menu.os_has_touch` bật chế độ chạm trên web cảm ứng; sửa 2 lỗi nhánh chạm của Demo (`action.mobile_action_request` gọi hàm không có, `touch_indicate_tile` đọc `tile.hoverable`); `mouse_input` tính lại ô dưới ngón tay lúc chạm; chữ hướng dẫn chuột → chạm. **Font: Micro 5** (`emux/font.gd` `micro5()`, cỡ 11 = 1 pixel font mỗi pixel game) cho HUD, chữ hướng dẫn (`tutorial_label.gd`), lời nhà nói trên ô (`tile_message.gd`, viền đen 1) và mọi `interface/fonts/*.tres` (cỡ 11, huge 22, `font_types/regular.tres` trỏ sang Micro5, tắt antialias). Đã thử DoomBeta (font gốc, lưới 16 px/em) ở bản v10 rồi quay lại; CRT: chỉ còn vạch tối, vẽ một lần lên canvas phủ `#scan` trong `index.html` theo hàng điểm thật (dọc: 1 hàng/2, tối 0.76; ngang: 1/3, 0.66); shader `emux/crt.shader` (có viền màu, cần chép cả màn mỗi khung hình) tắt hẳn trong `crt.gd`; SFX bật cùng độ to với nhạc (`hud.gd` ép `volume/sfx` = 1.0 và bỏ mute bus 2, mặc định sfx trong `settings.gd` = 1.0), nền lượt đen, bỏ nền sao.
  - HUD (`patch/emux/hud.gd`, đọc trạng thái từ GameInterface gốc đã ẩn) theo ảnh 292×633 như bản cũ: vùng bấm Undo/Map 64×56 quanh icon, chữ giữa cao 32; highlights vùng nguy hiểm bật sẵn; Undo trái (chạm = lùi lượt, chạm 2 lần = confirm chơi lại), "LV.01 | T.04.00 | H.03.03" giữa (T = lượt tối thiểu.lượt đã đi; game gốc không có lượt tối thiểu, bảng `PAR` trong hud.gd do bộ giải `tools/sim_demo.js`+`exact.js` tính, có cả 54 màn), Map phải (chạm = prompt số màn 1–54, chạm 2 lần = confirm Hard), dòng ô khi chọn, chữ hành động viết hoa bấm được. Hard (`emux/hard.gd`, `user://emux.cfg`): mất nhà là chơi lại màn, bắt đầu lượt khi đã đi đủ số lượt tối thiểu mà chưa thắng cũng chơi lại; nút hành động hiện "DESTROY/03" (lượt còn lại, xám). PAR = 0 → T.-- và chỉ luật mất nhà. HUD ở layer 11 (trên màn đen chuyển cảnh 10): hàng dưới không nháy khi tải màn, không có chữ "Loading...". Boot splash engine để đen (vẽ trước CRT), logo pixel của game hiện 1,5 s khi vào game. Thắng tự sang màn sau (màn 16 → màn 1), ẩn màn điểm; màn kế tiếp được lưu ngay lúc thắng (game gốc chỉ lưu khi màn bắt đầu tải).
  - Âm thanh (`index.html`): bọc `AudioContext` để giữ context Godot tạo; ẩn trang thì suspend + phiên 'ambient', hiện lại thì resume + 'playback'. Lớp bọc chèn GainNode trước loa (`destination` trả về nút này): ẩn thì fade về 0 rồi suspend, resume thì giữ 0 thêm 0,15 s rồi fade lên, chống tiếng "độp" khi mở lại. Ẩn > 10 s: làm như `cycleAudioSession` (0,5 s, 'auto' → 'playback', suspend/resume), đồng hồ vẫn đứng thì tải lại trang.
  - Bản mod cũ 1.1 (80 màn, bảng lượt tối thiểu, bộ sinh màn) vẫn ở `~/Downloads/Xenospore_mod`, không còn dùng trên EmuX.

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

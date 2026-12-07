# Tăng tốc core libretro trên web: kinh nghiệm từ PS1 (pcsx_rearmed)

Tài liệu ghi lại cách core PS1 của EmuX được làm nhanh gấp khoảng 4,8 lần và mát hơn hẳn trên iPhone.
Mục đích là để áp dụng lại cho các core khác.
Bản vá thật nằm ở [`../workflows/retro/pcsx_wasmrec.patch`](../workflows/retro/pcsx_wasmrec.patch).
Công cụ đo và kiểm chứng nằm trong [`tools/`](tools/).

---

## 1. Kết quả

Đo trong trận Worms World Party trên Mac, Chrome, với cùng một save state:

| Bước | ms/khung | So với ban đầu |
|---|---|---|
| Core gốc (interpreter, `DYNAREC=""`) | ~4,1 | 1× |
| + Bỏ qua vòng chờ (idle-loop skip) | ~2,5 | 1,6× |
| + Recompiler MIPS→wasm theo từng block | ~1,27 | 3,2× |
| + Gộp cả trang 4 KB thành một hàm wasm (region) | ~0,86 | 4,8× trên Mac; bản đầu nóng và giật trên iPhone |
| + Region kèm 3 biện pháp chống khựng (mục 3.2b) | ~0,81–0,99 | iPhone: hết sột khi dịch nền, nhưng ấm hơn bản block |
| + **Phân tầng** interpreter → block → region (mục 3.5) | **~0,83–0,9** | Lần vào đầu: khung chậm nhất 9 ms (region: 42 ms), dịch ít hơn gần một nửa |

- **Bản đang dùng:** phân tầng (mục 3.5). Bản theo block kèm chống khựng (`3e81`) được giữ ở `experiments/emux_wasmrec_block.c` để quay lại nếu cần.
- **Độ đúng:** RAM giống hệt từng byte so với interpreter suốt 5500 khung, từ BIOS qua phim, menu rồi vào trận (22/22 mốc).
- **iPhone (iOS 26):** người dùng xác nhận máy "mát hơn nhiều, không nóng dần lên".
- **Shader CRT của `wful.js`:** tối ưu riêng ở lượt prep (mục 6), GPU giảm từ ~0,68 xuống ~0,15 ms/khung ở 1290×968.

---

## 2. Quy trình: luôn đo trước, sửa sau

1. **Build core tại máy, giữ tên hàm** (`--profiling-funcs`, không `--strip-all`). Xem [`tools/build_pcsx_local.sh`](tools/build_pcsx_local.sh).
2. **Profile trong trận thật**, không đo lúc boot. Dùng `["profile", js, out.json]` của [`tools/drive_rom.py`](tools/drive_rom.py), rồi tổng hợp bằng [`tools/prof_sum.py`](tools/prof_sum.py).
   - Với PS1, CPU giả lập chiếm khoảng 95% mỗi khung, GPU khoảng 3%.
   - Vì vậy đổi bộ vẽ (unai) không giúp được gì, còn recompiler thì đáng làm.
3. **Điều kiện dừng:** nếu CPU chiếm dưới khoảng 50% khung thì recompiler không đáng công.
4. **Đếm đích lệnh nhảy** (histogram target của branch) để tìm vòng chờ rỗi. Ở Worms, 58% số lần nhảy rơi vào một vòng 4 lệnh `lbu; nop; bnez; nop`.
5. **Mỗi thay đổi đều phải qua bài so khác biệt** (mục 5) trước khi đẩy lên nhánh `test`.

---

## 3. Các kỹ thuật, xếp theo lợi ích trên công sức

### 3.1 Bỏ qua vòng chờ (rẻ nhất, nên làm trước cho mọi core)

Khi gặp một vòng lặp ngắn nhảy lùi (≤ 8 lệnh) thỏa các điều kiện dưới đây, ta nhảy thẳng `cycle` tới sự kiện kế tiếp:
- chỉ có ALU, load, và lệnh branch cuối;
- không store;
- không có giá trị nào truyền từ vòng trước sang vòng sau (thanh ghi nào được đọc thì phải được ghi trước đó trong cùng vòng; lưu ý trễ của lệnh load);
- mọi load đều đọc RAM hoặc scratchpad, **không bao giờ** đọc thanh ghi phần cứng, vì timer hay GPU status tự đổi theo thời gian.

Sự kiện kế tiếp là giá trị nhỏ nhất giữa `event_cycles[]` của các sự kiện đang chờ và root counter.

- Trong pcsx, phần này nằm trong `doBranch()`, dùng hàm `idleSkip()`.
- Kết quả game y hệt, chỉ là bớt việc. Worms giảm 43% CPU.
- Nhiều core đã có sẵn tùy chọn tương tự, ví dụ mGBA có `idle optimization`. Hãy kiểm tra trước khi tự viết.

### 3.2 Recompiler sang wasm (lõi của kiểu Flycast WASM)

**Cắm vào đâu:** pcsx có interface `R3000Acpu`, gồm `Execute`, `ExecuteBlock`, `Clear`, `Notify`…
- Tạo `psxWasmRec`, được chọn khi build emscripten (`r3000a.h` tự define `EMUX_WASMREC`).
- Mọi thứ không dịch đều gọi lại interpreter.
- File được `#include` ở cuối `psxinterpreter.c` để dùng thẳng các hàm `static` như `execI_`, `psxBSC[]`, `idleSkip`.

**Sinh module wasm tại chỗ** (EM_JS):
```js
var mod = new WebAssembly.Module(HEAPU8.subarray(p, p + n));
var inst = new WebAssembly.Instance(mod, {e: {m: wasmMemory, t: wasmTable}});
var idx = free.length ? free.pop() : wasmTable.grow(1);
wasmTable.set(idx, inst.exports.f);          // từ C gọi: ((void(*)(u32))idx)(entry)
```
- Module import chính `memory` và `table` của core, nên code sinh ra đọc ghi thẳng vào RAM của core.
- Code sinh ra gọi helper C qua `call_indirect` với hằng số là con trỏ hàm C (chính là chỉ số trong bảng hàm).
- Link core cần có `-s ALLOW_TABLE_GROWTH=1`.

**Phân loại lệnh:**
- **NATIVE**, dịch thẳng: ALU, lệnh immediate, LUI, các load `lb/lbu/lh/lhu/lw`, các store `sb/sh/sw`. Riêng `ADD`, `ADDI`, `SUB` có ngoại lệ tràn số nên không thuộc nhóm này.
- **BRANCH** cùng delay slot: dịch nếu delay slot là NATIVE, ngược lại để interpreter chạy lệnh branch đó.
- **INTERP**, tức mọi lệnh còn lại (mult/div, GTE, COP0, lwl/lwr, syscall…): code sinh ra gọi `psxBSC[op](&psxRegs, code)`. Sau đó, nếu `pc` khác `pc+4` hoặc đang có load chờ (`dloadReg`), thì `return` về dispatcher. Hai trường hợp đó là ngoại lệ, HLE, hoặc lệnh load của coprocessor.

**Phải khớp interpreter từng chi tiết:**
- **Đếm chu kỳ:** interpreter cộng `subCycleStep` trước mỗi lệnh. Code sinh ra dồn lại và chỉ "flush" trước mỗi lần gọi C (để C thấy đúng `cycle` và `pc`) và ở cuối block. Biến cục bộ `done` lưu số lệnh đã flush lúc chạy, vì nhánh nhanh và nhánh chậm flush khác nhau.
- **Trễ của lệnh load (load delay slot):** giá trị load được giữ trong biến cục bộ và chỉ ghi vào thanh ghi sau lệnh kế tiếp. Nếu lệnh kế tiếp ghi cùng thanh ghi, hoặc load lại thanh ghi đó, thì bỏ giá trị cũ. Nếu block kết thúc khi load còn treo, thì ghi giá trị vào `dloadReg/dloadVal[dloadSel^1]` đúng định dạng interpreter để nó tiếp quản.
- **Kiểm tra sự kiện chỉ ở lệnh nhảy**, giống interpreter: `psxBranchTest`.

**Đọc ghi bộ nhớ ngay trong wasm:**
- Load: `p = memRLUT[addr>>19]`. Nếu `p != -1` thì đọc `p+addr`, ngược lại gọi `psxMemRead*`.
- Store: tra `memWLUT` tương tự, cộng thêm kiểm tra bit "ô nhớ này là code đã dịch". Có bit thì gọi C để xóa code đã dịch.

### 3.2b Chống khựng: dịch lúc chạy không được chen vào khung hình

Dịch là việc đồng bộ trên luồng chính (`new WebAssembly.Module`), nên nếu dồn nhiều sẽ thấy giật và tiếng rè:
lúc nạp save state, lúc gặp code mới như hiệu ứng nổ lần đầu. Ba biện pháp:
- **Giữ code qua lần nạp state:** lưu bản sao (`recShadow`) các word đã dịch. Sau `AFTER_LOAD_STATE`, chỉ xóa trang có
  word đã dịch khác bản sao. Trước đó cứ nạp state là xóa sạch rồi dịch lại khoảng 3000 block.
- **Chỉ dịch block "nóng":** một block phải được ghé đủ `REC_HOT` (4) lần mới dịch, trước đó interpreter chạy nguyên
  block (`recInterpBlock`, tới hết lệnh nhảy). Code chạy một lần rồi thôi thì không tốn công dịch.
- **Ngân sách dịch mỗi khung** (`REC_BUDGET_MS` = 2 ms): hết ngân sách thì các block mới chạy bằng interpreter tới khung sau.

Đo trên Mac, nạp lại state: khung chậm nhất giảm từ ~30 ms xuống ~2 ms, số block phải dịch lại giảm từ 2963 xuống
12–86. Lần chạy lạnh: khung chậm nhất giảm từ ~69 ms xuống ~9 ms.

**Dịch nền (`WebAssembly.compile` không đồng bộ):** C sinh bytecode rồi trả cho trình duyệt biên dịch ở luồng khác.
Bản cũ của trang (nếu có) vẫn chạy, entry mới chạy bằng interpreter, dịch xong mới đổi sang bản mới, giữa hai khung
(`emux_rec_ready`). Bảng entry có hai bản (`entry` và `entryNext`). Số thế hệ `gen` để bỏ kết quả của trang đã bị xóa
trong lúc đang dịch. Trên Chrome Mac việc này **không** giảm giật, vì V8 vẫn biên dịch từng hàm ở lần gọi đầu
(lazy compilation). Mục tiêu là Safari/JSC, vốn biên dịch hẳn ở luồng nền. Bộ thử phải nhường luồng sau mỗi khung
(`MessageChannel`), nếu không thì kết quả dịch nền không bao giờ về.

### 3.3 Code tự sửa (SMC) và DMA

- Giữ một bitmap 1 bit cho mỗi word RAM đã được dịch.
- Chỉ xóa code khi một lần ghi trúng word có bit. Đừng xóa cả trang chỉ vì ghi vào trang đó, vì code và dữ liệu thường nằm chung trang (lần đầu làm sai chỗ này, chạy chậm tới 67 ms/khung).
- Mọi đường ghi RAM đều phải báo về:
  - với build `DRC_DISABLE`, sửa `psxmem.c` để `psxMemWrite*` vẫn gọi `psxCpu->Clear`;
  - DMA và CD gọi `Clear(addr, words)`.
- Cờ `recDirty`: được đặt khi một region bị xóa trong lúc code của nó có thể đang chạy (DMA kích hoạt từ helper). Lệnh nhảy nội bộ trong region kiểm tra cờ này để thoát ra.

### 3.4 Region: cả trang 4 KB thành một hàm wasm (đã thử, đã bỏ)

Trên Mac (Chrome/V8) bước này giảm từ 1,27 xuống 0,86 ms/khung. **Trên iPhone (Safari/JavaScriptCore) thì nóng và giật
hơn bản theo block**, nên đã quay lại bản theo block. Nghi ngờ: JSC biên dịch các hàm rất lớn (cả trang, nhiều nghìn
lệnh wasm) chậm và có thể không đưa chúng lên tầng tối ưu cao nhất. Mỗi lần gặp entry mới phải dịch lại cả trang, cũng
làm khựng. Bài học: **mọi tối ưu ở phía code sinh ra phải đo trên iPhone, không chỉ trên Chrome Mac.** Mã nguồn bản
region được giữ ở [`experiments/emux_wasmrec_region.c`](experiments/emux_wasmrec_region.c), để thay thế
`libpcsxcore/emux_wasmrec.c`, nếu muốn thử lại theo hướng khác, ví dụ region nhỏ hơn hoặc dịch nền.

**Cấu trúc hàm:**
```
(func (param $e i32)
  loop
    block … block            ; mỗi entry một block lồng nhau
      local.get $e  br_table 0 1 … N-1
    end  <code block 0>      ; kết thúc bằng: br về loop với $e mới, hoặc return
    end  <code block 1>      ; rơi thẳng từ block i sang i+1 thì không cần br
    …
  end)
```

**Dò điểm vào (entry):**
- pc được dispatcher yêu cầu;
- đích của branch, jump, `jal` trong trang;
- lệnh sau delay slot, với branch có điều kiện, `jal` và `jalr` (đây là địa chỉ trả về);
- "gợi ý" từ trang khác: một lệnh nhảy sang trang chưa dịch sẽ ghi sẵn điểm vào cho trang đó.

Gặp pc mới chưa phải entry thì dịch lại cả trang và giữ các entry cũ.

**Nhảy nội bộ chỉ khi chắc chắn đúng:**
- Phải có `pc == đích` lúc chạy. Kiểm tra sự kiện có thể đổi `pc` sang vector ngoại lệ, đây là lỗi đã gặp khiến game đứng hình.
- Và `recDirty == 0`.
- Với `jr` hoặc `jalr`, tra bảng entry của chính trang lúc chạy.

**Kiểm tra sự kiện ngay trong wasm:**
- Cập nhật `Cause.IP2` từ `I_STAT & I_MASK`.
- Chỉ gọi C (`recBranchSlow`) khi có ít nhất một điều kiện sau: root counter đến hạn, `cycle >= next_interupt`, có ngắt cần nhận, `pc == biosBranchCheck`, hoặc `jr` vào hàm BIOS đã hook.
- `next_interupt` được giữ là cận dưới của mọi sự kiện. `set_event` chỉ hạ nó xuống. Sau mỗi `irq_test` và sau khi nạp state thì tính lại.

**Mỗi phân vùng địa chỉ ảo (kuseg, kseg0, kseg1) có bản dịch riêng.** Cùng một trang RAM chạy qua các phân vùng khác nhau sẽ làm dịch lại liên tục: từng đo được 48 nghìn lần dịch trong 600 khung.

### 3.5 Phân tầng: interpreter → block → region (bản đang dùng)

Giống V8 hay JSC, mỗi đoạn code đi lên tầng cao hơn khi nó chạy đủ nhiều:

| Tầng | Code nào | Cách chạy |
|---|---|---|
| 0 | Lạnh: chạy chưa tới `REC_HOT` (4) lần | Interpreter (`recInterpBlock`) |
| 1 | Ấm | Một block = một module nhỏ, dịch **đồng bộ** ngay (vài trăm byte). Vòng lặp tự nhảy về chính nó vẫn chạy trọn trong wasm |
| 2 | Trang nóng: các block trong trang đã chạy `REC_HEAT` (2048) lần | Cả trang dịch **ở nền**, lấy các block tầng 1 làm entry; xong thì thay thế |

- Trang đã ở tầng 2 mà gặp entry mới thì tầng 1 lo ngay. Trang chỉ được dựng lại khi đủ nhiệt lần nữa và đã qua
  `REC_COOLDOWN` (90) khung kể từ lần dịch trước, nên các entry mới được gom lại thay vì dịch lại cả trang mỗi lần.
- Một block tầng 1 được dịch bằng chính bộ sinh code của region (`recBuildModule`), với đúng một entry và không dò thêm.
- Đo lần vào đầu (600 khung), so với bản region-only:
  - khung chậm nhất: 42 → 9,4 ms;
  - số khung vượt 8 ms: 16 → 2;
  - tổng bytecode: 15,3 → 8,7 MB;
  - tốc độ ổn định bằng nhau (~0,85 ms).

---

## 4. Những gì đã thử mà không có lợi (đừng làm lại)

| Thử | Kết quả | Vì sao |
|---|---|---|
| Bộ vẽ `BUILTIN_GPU=unai` thay cho neon | Như nhau | GPU chỉ chiếm khoảng 3% khung |
| Nối thẳng các block bằng tail call (`return_call_indirect`) | Gần như không lợi | Nhảy chéo giữa các instance tốn ngang dispatcher; cái đắt là module quá nhỏ |
| Coi mọi `addiu sp,sp,-N` là entry | Chậm đi (0,86 → 1,22 ms) | Block bị cắt vụn, module phình to |
| Cho HLE `ExecuteBlock` chạy bằng code đã dịch | Như nhau | Các hàm xử lý ngắt quá ngắn |
| Giữ GPR trong biến cục bộ, nạp đủ 31 thanh ghi khi vào hàm | **Chậm hơn** (1,15 ms) | Hàm region rất lớn, thêm biến cục bộ làm V8 phải spill |
| Giữ GPR trong biến cục bộ theo từng block | Như nhau | Block ngắn (~7 lệnh), `psxRegs` luôn nằm trong L1 |
| Region: cả trang 4 KB thành một hàm (mục 3.4) | Mac nhanh hơn 30%, **iPhone nóng và giật hơn** | JSC xử lý hàm wasm rất lớn kém hơn V8; dịch lại cả trang mỗi khi có entry mới |

---

## 5. Kiểm chứng: bài so khác biệt

Core có hook `emux_rec_mode(0|1)` để chuyển giữa interpreter và recompiler lúc đang chạy.

**Bài 1: cùng state, so RAM sau N khung.** Phải dùng `retro_serialize`/`retro_unserialize`. `loadState()` của EmuX chỉ áp dụng trong game loop, nên khi đã dừng loop thì nó không có tác dụng.
```js
window.gameLoop(false);
const size = Module._retro_serialize_size(), buf = Module._malloc(size); Module._retro_serialize(buf, size);
for (const mode of [0, 1]) {
  Module._emux_rec_mode(mode); Module._retro_unserialize(buf, size);
  for (let i = 0; i < 600; i++) Module._retro_run();
  // hash 2 MB RAM: Module._retro_get_memory_data(2) — hai mode phải ra cùng hash
}
```
- Chuyển về interpreter **trước** khi nạp state. Nếu recompiler hỏng thì 3 giây chạy thật trước khi chụp state đã làm hỏng máy giả lập, và cả hai mode chỉ phát lại một state hỏng.

**Bài 2: chạy dài từ lúc reset.** `_retro_reset()`, rồi 5500 khung với nút bấm theo số thứ tự khung. So hash RAM mỗi 250 khung, cuối cùng so toàn bộ save state. Chỉ được phép lệch `regs->code` và `next_interupt`.

**Khi lệch:** khoanh vùng bằng công tắc tắt dần từng tính năng (ví dụ `recNoGoto` từng tìm ra lỗi `pc` bị đổi sau kiểm tra sự kiện).

**Bộ đếm** `emux_rec_stats()`: số lần dịch, số lệnh, số lần gọi dispatcher, số lần interpreter chạy thay, số lần xóa code, số byte wasm. Số lần dịch tăng mãi nghĩa là đang dịch lại liên tục.

---

## 6. Phía EmuX

- **Shader CRT (`src/core/video/wful.js`):** lượt `fsPrep` chỉnh màu và đổi sang ánh sáng tuyến tính cho mỗi điểm ảnh gốc đúng một lần (texture `rgba16float` cỡ game). Lượt CRT chỉ đọc lại. Số phép `pow` cho mỗi điểm ảnh màn hình giảm từ khoảng 57 xuống 3, hình lệch tối đa 1/255.
- **Nhịp vẽ:** `gameLoop` chỉ chạy core khi đến lượt khung mới, `wful` chỉ vẽ khi khung bẩn. Máy 120 Hz không làm GPU vẽ gấp đôi.
- **Biết core nào đang chạy:** cuối dòng trạng thái trong log có `|xxxx`, là 4 ký tự cuối mã commit của core (`coreTag` trong `loader.js`). Hiện `?` nghĩa là core được tải theo tên nhánh.

---

## 7. Quy trình phát hành core thử

0. pcsx_rearmed được ghim ở commit `739260736b4d` (07/12/2026), đã kiểm chứng cùng bản vá (trường `fetch` của dòng `ps1`).
   Upstream cập nhật gần như hằng ngày. Muốn nâng: đổi sha, build tại máy, chạy lại các bài so khác biệt ở mục 5, rồi mới đẩy lên.
1. Sửa `.github/workflows/build-core-test.yml`: một dòng matrix cho core cần thử, với `patch: "git apply …/retro/<file>.patch"` nếu có. Dùng EMSDK 3.1.46 và cờ link giống hệt stable, để so sánh chỉ khác ở phần core.
2. Push lên main, chạy workflow. File zip được đẩy vào nhánh `test` (`clean: false`).
3. Trong EmuX chọn **Test**. Hệ nào nhánh `test` không có core thì tự lấy core stable.
4. Tắt hẳn app rồi mở lại để nhận mã commit mới. Kiểm tra `|xxxx` trong log.
5. Ổn định rồi mới thêm bản vá vào `build-all-cores.yml` và `build-all-cores-latest.yml`.

**Đo trên iPhone thật:**
- Cắm cáp, bật *Cài đặt → Ứng dụng → Safari → Nâng cao → Web Inspector*.
- Chạy `pip install pymobiledevice3` rồi `pymobiledevice3 webinspector cdp` (mở cổng 127.0.0.1:9222).
- Chạy đo bằng `ios_eval.py "$(sed 's/SECONDS/20/' ios_measure.js)"`, rồi đọc `window.__m`.
- Đổi core mà không cần build: đặt `localStorage.core_repo` bằng một mã commit của nhánh `test`, rồi gọi `gameBack()`.
- Sau khi tải lại trang, kiểm tra game đã chạy chưa (`mainRafId`, `page02.hidden`) rồi mới đo.
- Bật Chế độ nguồn điện thấp thì Safari giới hạn `requestAnimationFrame` ở 30 Hz; core vẫn chạy 60 khung PS1, mỗi lần vẽ 2 khung.
- Đo xong nhớ tắt máy chủ CDP.

**Hộp đen (theo dõi lâu dài khi người dùng chơi thật):**
- Core xuất `Module._emux_rec_diag()`, mảng bộ đếm luôn bật: số lần chạy ở mỗi tầng, số block và region đã dịch, số
  byte, dịch nền xong / bị bỏ / lỗi, số trang đang chờ và thời gian chờ lâu nhất, số khung hết ngân sách, số lần
  xóa trang, số khung, số lệnh interpreter chạy lẻ.
- `src/core/cloud.js` (`blackboxTick`, gọi mỗi giây từ `timer`) ghi thời gian core trung bình và chậm nhất trong
  giây đó (đo trong `gameLoop`), kèm mức thay đổi của bộ đếm. Cứ 300 mẫu thì gửi lên Worker Cloudflare dưới mã
  `emux-blackbox`, và gửi nốt khi ẩn trang. Tắt bằng `localStorage.blackbox = 'off'`.
- Đọc từ Mac: `python3 .github/wasmrec/tools/blackbox_read.py list | last | <phiên> [--delete]`. Công cụ in các giây
  bị chậm (trung bình > 2 lần trung vị, hoặc có khung > 16 ms) cùng bộ đếm lúc đó.

**Bẫy hay gặp khi thử:**
- **Service worker cache theo URL:** muốn thử file mới trên server ở máy thì **đổi tên file**. Code EmuX đổi thì phải đổi `revision`, nếu không profile cũ cứ giữ JS cũ.
- **Giới hạn 60 lượt/giờ của GitHub API** khi không đăng nhập, tính theo IP: test nhiều sẽ làm iPhone cùng Wi-Fi tạm dùng mã commit cũ đã lưu.
- **EMSDK 3.1.46 không có `-s GROWABLE_ARRAYBUFFERS`.** Đừng copy cờ đó từ cấu hình EMSDK mới.
- **`EM_JS` dùng được `HEAPU8`, `wasmMemory`, `wasmTable`** ở cả 3.1.46 lẫn bản mới, nhưng phải kiểm tra lại khi đổi EMSDK.

---

## 8. Áp dụng cho core khác: checklist

1. **Đo:** CPU giả lập chiếm bao nhiêu % khung? Có vòng chờ rỗi chiếm nhiều không (dùng histogram đích lệnh nhảy)?
2. **Idle skip trước:** core có sẵn tùy chọn chưa? Nếu chưa, áp đúng điều kiện ở mục 3.1. Không đọc thanh ghi phần cứng, không truyền giá trị giữa các vòng.
3. **Tìm chỗ cắm:** core có interface CPU tách riêng không? Có sẵn một dynarec cho ARM hay x86 không (nếu có thì interface đã sẵn và biết chỗ gọi `Clear`/SMC)? Sự kiện được kiểm tra ở đâu (mỗi lệnh, mỗi lệnh nhảy, hay theo timeslice)?
4. **Liệt kê điểm phải khớp:** đếm chu kỳ, pipeline hay delay slot, ngoại lệ, đường ghi bộ nhớ, DMA, và mọi chỗ gọi lại CPU (HLE, BIOS).
5. **Bắt đầu theo từng block và kiểm chứng.** Ghi lại mọi lần dịch bằng bộ đếm để phát hiện dịch lại liên tục.
   Đừng gộp region nếu chưa đo được trên iPhone (mục 3.4).
6. **Đo trên iPhone thật trước khi giữ một tối ưu.** Chrome trên Mac có thể cho kết quả ngược với Safari.
7. **Ghi kết quả vào bảng ở mục 1** và các thử nghiệm thất bại vào mục 4.

**Gợi ý theo core trong EmuX** (chưa đo, cần xác nhận bằng bước 1):

| Core | CPU | Ghi chú |
|---|---|---|
| fbneo (Neo Geo: Metal Slug lag) | 68000 + Z80 | 68k qua Musashi hoặc C68k: interpreter dạng bảng, có chỗ cắm; nhiều game ngồi chờ vblank |
| genesis (PicoDrive?) | 68000 + Z80 | Tương tự fbneo |
| snes (snes9x) | 65816 | Lệnh độ dài thay đổi, theo dõi chu kỳ chặt; idle skip có thể lợi lớn |
| gba (mGBA) | ARM7 | Đã có idle-loop optimization; ARM/Thumb dễ dịch hơn |
| vb (Beetle VB) | V810 | RISC giống MIPS, khá giống trường hợp PS1 |
| nds (melonDS 2021) | ARM9 + ARM7 | Nặng nhất, nhưng phải đồng bộ hai CPU |

---

## 9. Bản đồ file

| File | Nội dung |
|---|---|
| `.github/workflows/retro/pcsx_wasmrec.patch` | Recompiler + idle skip (`emux_wasmrec.c`, `psxinterpreter.c`, `r3000a.[ch]`, `psxmem.c`) |
| `.github/workflows/retro/pcsx_idle_skip.patch` | Chỉ idle skip (đã gộp vào bản trên) |
| `.github/wasmrec/experiments/emux_wasmrec_region.c` | Bản region đầu tiên (chưa chống khựng) |
| `.github/wasmrec/experiments/emux_wasmrec_block.c` | Bản theo block kèm chống khựng (tag `3e81`) |
| `.github/wasmrec/experiments/emux_wasmrec_region_sync.c` | Bản region kèm chống khựng, dịch đồng bộ (tag `2b72`) |
| `.github/wasmrec/experiments/emux_wasmrec_region_async.c` | Bản region dịch nền (tag `d7b8`) |
| `.github/workflows/build-core-test.yml` | Build một core thử lên nhánh `test` |
| `src/core/loader.js` | Tải core theo mã commit, Test tự lấy stable khi thiếu core, `coreTag` |
| `src/core/video/wful.js` | Shader CRT hai lượt |
| `.github/wasmrec/tools/build_pcsx_local.sh` | Build PS1 tại máy (giữ tên hàm, bộ đếm, hook `emux_rec_mode`) |
| `.github/wasmrec/tools/serve_coep.py` | Server tĩnh có COOP/COEP và `/__rom/<file>` |
| `.github/wasmrec/tools/drive_rom.py` | Chạy EmuX headless: bấm nút, chụp màn hình, `eval`, profile, dump RAM; biến môi trường `CORE_REPO`, `RENDER`, `LOCAL_CORE`/`LOCAL_CORE_FILE` để thay core bằng file ở máy |
| `.github/wasmrec/tools/prof_sum.py` | Cộng self time theo hàm và theo phân hệ từ CPU profile của Chrome |
| `.github/wasmrec/tools/ios_eval.py` | Chạy JS trong tab EmuX trên iPhone qua máy chủ CDP của `pymobiledevice3` (cắm cáp, bật Web Inspector, chạy `pymobiledevice3 webinspector cdp`). Chỉ chọn đúng tab `emux.io.vn` |
| `.github/wasmrec/tools/ios_measure.js`, `ios_fair.js`, `ios_loadtest.js` | Bài đo trên iPhone: thời gian `retro_run` khi chạy đều (thay `SECONDS`), đo cùng một cảnh từ slot 5 sau khi chạy nóng máy, và 5 giây ngay sau khi nạp state. Kết quả ghi vào `window.__m` / `__f` / `__l` để đọc lại, vì cầu nối không chờ được Promise |
| `.github/wasmrec/tools/safari_drive.py` | Chạy EmuX trong Safari trên Mac qua `safaridriver` (cùng engine JSC với iPhone). Cần bật *Allow remote automation*, chạy `safaridriver --enable` một lần, rồi `nohup safaridriver -p 4444 &`. Hợp để so các bản với nhau; số tuyệt đối chậm hơn thực tế |

Ví dụ một vòng thử ở máy:
```bash
T=.github/wasmrec/tools
$T/build_pcsx_local.sh /tmp/pcsx ps1_try1.zip
python3 $T/serve_coep.py "$PWD" ~/roms 8765 &          # ~/roms chứa game và ps1_try1.zip
LOCAL_CORE=ps1.zip LOCAL_CORE_FILE=ps1_try1.zip python3 $T/drive_rom.py http://127.0.0.1:8765 /tmp/prof game.bin /tmp/out steps.json
```
`steps.json`, ví dụ:
```json
[["wait",50],["eval","Module._emux_rec_mode(0); 'i'"],["load",3],["wait",3],["eval","<bài so khác biệt ở mục 5>"]]
```

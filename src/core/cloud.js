// ===== Cloud System =====
const API_URL = 'https://emux-cloud.hoangtuanson91.workers.dev';
const cloudCache = (key, value) => (value !== undefined) ? local(key, JSON.stringify(value)) : JSON.parse(local(key) || "null");
const api = {
    put: (code, file, data) => fetch(`${API_URL}/put/${encodeURIComponent(code)}/${encodeURIComponent(file)}`, {method: 'PUT', body: data}).then(r => r.ok || Promise.reject()),
    get: (code, file) => fetch(`${API_URL}/get/${encodeURIComponent(code)}/${encodeURIComponent(file)}`).then(r => r.ok ? r.arrayBuffer() : null),
    list: (code) => fetch(`${API_URL}/list/${encodeURIComponent(code)}`).then(r => r.ok ? r.json() : []).catch(() => []),
    del: (code, file) => fetch(`${API_URL}/delete/${encodeURIComponent(code)}/${encodeURIComponent(file)}`, {method: 'DELETE'})
};
// ===== quickHash =====
function quickHash(buffer) {
    if (buffer instanceof Blob) return 'b' + buffer.size;
    let hash = 2166136261, bytes = new Uint8Array(buffer), step = bytes.length > 65536 ? Math.floor(bytes.length / 1024) : 1;
    for (let i = 0; i < bytes.length; i += step) hash = Math.imul(hash ^ bytes[i], 16777619);
    return (hash >>> 0).toString(36) + bytes.length;
}
// ===== cloudBackup =====
async function cloudBackup() {
    const backupCode = prompt("Enter backup code");
    if (!backupCode) return;
    showNotification(" pa", "use.", "", "Connecting...");
    try {
        const databaseStores = await listStore(), fileList = [], oldHashes = cloudCache('chash_' + backupCode) || {}, newHashes = {}, PARALLEL = 5;
        let uploadedCount = 0;
        Object.entries(databaseStores).forEach(([storeName, keys]) => keys.forEach(key => fileList.push({storeName, key})));
        for (let i = 0; i < fileList.length; i += PARALLEL) {
            const batch = fileList.slice(i, i + PARALLEL);
            await Promise.all(batch.map(async ({storeName, key}) => {
                const buffer = await emuxDB(key);
                if (!buffer) return;
                const fileKey = `${storeName}__${key}`, hash = quickHash(buffer);
                newHashes[fileKey] = hash;
                if (oldHashes[fileKey] === hash) return;
                showNotification(" pa", "use.", "", `Sync|Up: ${++uploadedCount}/${fileList.length}`);
                await api.put(backupCode, fileKey, buffer);
            }));
        }
        const cloudObjects = await api.list(backupCode);
        for (const object of cloudObjects) {
            const fileName = object.Key.split('/').pop();
            if (fileName.includes('__') && !newHashes[fileName]) await api.del(backupCode, fileName);
        }
        cloudCache('chash_' + backupCode, newHashes);
    } catch (e) { }
    page00.hidden = true;
}
// ===== cloudRestore =====
async function cloudRestore() {
    const restoreCode = prompt("Enter restore code");
    if (!restoreCode) return;
    showNotification(" pa", "use.", "", "Scanning...");
    try {
        const cloudObjects = await api.list(restoreCode);
        if (!cloudObjects.length) return (page00.hidden = true, message("#code_not_found"));
        const validFiles = cloudObjects.filter(object => object.Key.includes('__')), PARALLEL = 5;
        let restoredCount = 0;
        for (let i = 0; i < validFiles.length; i += PARALLEL) {
            const batch = validFiles.slice(i, i + PARALLEL);
            await Promise.all(batch.map(async (object) => {
                const fileName = object.Key.split('/').pop(), key = fileName.split('__')[1];
                showNotification(" pa", "use.", "", `Sync|In: ${++restoredCount}/${validFiles.length}`);
                const data = await api.get(restoreCode, fileName);
                if (data) await emuxDB(new Uint8Array(data), key);
            }));
        }
    } catch (e) { }
    page00.hidden = true;
}// ===== blackbox =====
// Hộp đen: mỗi giây ghi thời gian core (trung bình/chậm nhất), nhịp requestAnimationFrame (số lần, khoảng hở lớn nhất),
// âm thanh (lượng tiếng thấp nhất trong bộ đệm, số lần gần cạn) và bộ đếm của recompiler PS1 (Module._emux_rec_diag);
// kèm sự kiện (nạp/lưu state, pause, ẩn trang, các bước tải core) và lỗi JS. Cứ 600 mẫu (10 phút) gửi phần mới lên
// Cloudflare dưới mã 'emux-blackbox', và gửi nốt khi ẩn trang. Tắt: local('blackbox', 'off').
// Thêm mỗi giây: thời gian vẽ (phần CPU của bộ vẽ), số lần nhịp vẽ bị trễ (hitch), số khung core chạy quá hạn, số lần bấm nút,
// bộ nhớ wasm (MB), và cứ 30 giây một phép đo cố định (probeUs): cùng một việc mà chạy chậm dần là máy đang nóng, bị hạ xung.
// Sự kiện thêm: cài đặt lúc mở game, bộ vẽ, đổi bộ vẽ, tua nhanh, xoay màn hình.
const BB_CODE = 'emux-blackbox', BB_KEEP = 1800, BB_EVERY = 600, BB_CHUNK = 250, BB_STARVED = 200, BB_PROBE_EVERY = 30, BB_PROBE_LOOPS = 150000;
const BB_DIAG = ['tier0', 'tier1', 'tier2', 'blocks', 'regions', 'bytes', 'ready', 'dropped', 'failed', 'pending', 'pendingAge', 'budget', 'invalid', 'frame', 'steps',
    'blockMax', 'regionMax', 'installMax', 'compileUs'];   // *Max: lần dịch/sinh code/cài chậm nhất trong giây đó, đơn vị 0,1 ms
const BB_ABSOLUTE = [9, 10, 13, 15, 16, 17];
const bb = {samples: [], sent: 0, events: [], eventsSent: 0, last: null, session: null, part: 0,
    ms: 0, max: 0, runs: 0, rafs: 0, rafGap: 0, rafLast: 0, audioMin: Infinity, starved: 0,
    renderMs: 0, renders: 0, hitches: 0, slow: 0, inputs: 0, rafExpect: 16.7, ticks: 0, probeSink: 0};
const bbOn = () => local('blackbox') !== 'off';
const bbSession = () => bb.session || (bb.session = new Date().toISOString().slice(0, 19).replace(/[-:]/g, '').replace('T', '-') + '-' + Math.random().toString(36).slice(2, 6));
function blackboxFrame(ms) { bb.ms += ms; bb.runs++; if (ms > bb.max) bb.max = ms; if (ms > 1000 / (gameFps || 60)) bb.slow++; }
// phần CPU của bộ vẽ mỗi khung (video.js); GPU chạy song song nên không tính được ở đây
function blackboxRender(ms) { bb.renderMs += ms; bb.renders++; }
// một lần bấm nút mới (cảm ứng, bàn phím hoặc tay cầm), để biết lúc nào đang chơi, lúc nào để yên
function blackboxInput() { bb.inputs++; }
// phép đo cố định ~1-2 ms: xorshift nguyên, kết quả cộng dồn vào probeSink để JIT không bỏ vòng lặp
// chạy 4 lượt ngắn, lấy lượt nhanh nhất: lượt nào bị luồng khác chen vào thì bị loại, nên số đo ổn định hơn
function blackboxProbe() {
    let x = 2463534242, best = Infinity;
    for (let round = 0; round < 4; round++) {
        const start = performance.now();
        for (let i = 0; i < BB_PROBE_LOOPS; i++) {x ^= x << 13; x ^= x >>> 17; x ^= x << 5;}
        best = Math.min(best, performance.now() - start);
    }
    bb.probeSink = (bb.probeSink + x) | 0;
    return Math.round(best * 1000);
}
// mỗi lần requestAnimationFrame của gameLoop: nhịp vẽ và lượng tiếng còn chờ (biến backlog của audio.js)
function blackboxRaf(now) {
    bb.rafs++;
    const gap = bb.rafLast ? now - bb.rafLast : 0;
    if (gap > bb.rafGap) bb.rafGap = gap;
    if (gap > bb.rafExpect * 1.5) bb.hitches++;
    bb.rafLast = now;
    if (typeof backlog === 'number' && audioContext?.state === 'running') {
        if (backlog < bb.audioMin) bb.audioMin = backlog;
        if (backlog < BB_STARVED) bb.starved++;
    }
}
function blackboxEvent(name, detail) {
    if (!bbOn()) return;
    bbSession();
    bb.events.push([Math.floor(Date.now() / 1000), name, detail === undefined ? '' : String(detail).slice(0, 600)]);
    if (bb.events.length > 500) {bb.events.shift(); bb.eventsSent = Math.max(0, bb.eventsSent - 1);}
}
function blackboxTick() {
    if (!bbOn()) return;
    bbSession();
    const diag = window.Module?._emux_rec_diag ? Array.from(new Uint32Array(Module.HEAPU8.buffer, Module._emux_rec_diag(), BB_DIAG.length)) : null;
    if (diag && bb.last && diag.length !== bb.last.length) bb.last = null;
    const reset = !diag || !bb.last || diag[13] < bb.last[13];
    const delta = diag && diag.map((value, i) => BB_ABSOLUTE.includes(i) || reset ? value : value - bb.last[i]);
    bb.last = diag;
    // chỉ đo khi game đang chạy, để các lần đo so được với nhau
    const probe = bb.runs && ++bb.ticks % BB_PROBE_EVERY === 0 ? blackboxProbe() : 0;
    const heapMb = window.Module?.HEAPU8 ? Math.round(Module.HEAPU8.length / 1048576) : 0;
    bb.samples.push([Math.floor(Date.now() / 1000), +(bb.runs ? bb.ms / bb.runs : 0).toFixed(2), +bb.max.toFixed(1), bb.runs,
        bb.rafs, Math.round(bb.rafGap), bb.audioMin === Infinity ? -1 : bb.audioMin, bb.starved, delta,
        +(bb.renders ? bb.renderMs / bb.renders : 0).toFixed(2), bb.hitches, bb.slow, bb.inputs, heapMb, probe]);
    // nhịp vẽ 60 hay 30 lần/giây (chế độ tiết kiệm pin); trễ quá 1,5 nhịp tính là một lần hitch
    if (bb.rafs >= 20) bb.rafExpect = bb.rafs > 45 ? 1000 / 60 : 1000 / 30;
    bb.ms = bb.max = bb.runs = bb.rafs = bb.rafGap = bb.starved = 0; bb.audioMin = Infinity;
    bb.renderMs = bb.renders = bb.hitches = bb.slow = bb.inputs = 0;
    if (bb.samples.length > BB_KEEP) {bb.samples.shift(); bb.sent = Math.max(0, bb.sent - 1);}
    if (bb.samples.length - bb.sent >= BB_EVERY) blackboxSend();
}
function blackboxSend(keepalive) {
    const fresh = bb.samples.slice(bb.sent), events = bb.events.slice(bb.eventsSent);
    if ((!fresh.length && !events.length) || !bb.session || !bbOn()) return;
    bb.sent = bb.samples.length; bb.eventsSent = bb.events.length;
    // chia thành từng tệp tối đa 250 mẫu (~30 KB). Lần gửi lúc ẩn trang dùng keepalive để không bị huỷ, nhưng mọi yêu cầu keepalive
    // đang bay cộng lại chỉ được 64 KB: tệp nào vượt ngưỡng thì gửi thường (iOS treo trang sau vài giây, đủ để gửi xong)
    let keepaliveBytes = 0;
    for (let index = 0; index === 0 || index < fresh.length; index += BB_CHUNK) {
        const body = JSON.stringify({game: gameName, core: window.isConfig?.tag, tag: window.coreTag, repo: local('core_repo'), ua: navigator.userAgent,
            fields: ['time', 'avgMs', 'maxMs', 'frames', 'rafs', 'rafGapMs', 'audioMin', 'audioStarved', 'diag', 'renderMs', 'hitches', 'slowFrames', 'inputs', 'heapMb', 'probeUs'],
            diag: BB_DIAG, samples: fresh.slice(index, index + BB_CHUNK), events: index ? [] : events});
        const file = `${bb.session}_${String(++bb.part).padStart(3, '0')}.json`;
        const useKeepalive = !!keepalive && keepaliveBytes + body.length < 60000;
        if (useKeepalive) keepaliveBytes += body.length;
        fetch(`${API_URL}/put/${BB_CODE}/${encodeURIComponent(file)}`, {method: 'PUT', body, keepalive: useKeepalive}).catch(() => { });
    }
}
document.addEventListener('visibilitychange', () => {
    blackboxEvent(document.hidden ? 'hidden' : 'visible');
    if (document.hidden) blackboxSend(true);
});
matchMedia('(orientation: portrait)').addEventListener('change', event => blackboxEvent('orientation', event.matches ? 'portrait' : 'landscape'));
window.addEventListener('error', event => blackboxEvent('error', `${event.message} @${(event.filename || '').split('/').pop()}:${event.lineno}`));
window.addEventListener('unhandledrejection', event => blackboxEvent('reject', event.reason?.message || event.reason));

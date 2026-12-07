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
// kèm sự kiện (nạp/lưu state, pause, ẩn trang, các bước tải core) và lỗi JS. Cứ 300 mẫu (5 phút) gửi phần mới lên
// Cloudflare dưới mã 'emux-blackbox', và gửi nốt khi ẩn trang. Tắt: local('blackbox', 'off').
const BB_CODE = 'emux-blackbox', BB_KEEP = 1800, BB_EVERY = 300, BB_STARVED = 200;
const BB_DIAG = ['tier0', 'tier1', 'tier2', 'blocks', 'regions', 'bytes', 'ready', 'dropped', 'failed', 'pending', 'pendingAge', 'budget', 'invalid', 'frame', 'steps',
    'blockMax', 'regionMax', 'installMax', 'compileUs'];   // *Max: lần dịch/sinh code/cài chậm nhất trong giây đó, đơn vị 0,1 ms
const BB_ABSOLUTE = [9, 10, 13, 15, 16, 17];
const bb = {samples: [], sent: 0, events: [], eventsSent: 0, last: null, session: null, part: 0,
    ms: 0, max: 0, runs: 0, rafs: 0, rafGap: 0, rafLast: 0, audioMin: Infinity, starved: 0};
const bbOn = () => local('blackbox') !== 'off';
const bbSession = () => bb.session || (bb.session = new Date().toISOString().slice(0, 19).replace(/[-:]/g, '').replace('T', '-') + '-' + Math.random().toString(36).slice(2, 6));
function blackboxFrame(ms) { bb.ms += ms; bb.runs++; if (ms > bb.max) bb.max = ms; }
// mỗi lần requestAnimationFrame của gameLoop: nhịp vẽ và lượng tiếng còn chờ (biến backlog của audio.js)
function blackboxRaf(now) {
    bb.rafs++;
    if (bb.rafLast && now - bb.rafLast > bb.rafGap) bb.rafGap = now - bb.rafLast;
    bb.rafLast = now;
    if (typeof backlog === 'number' && audioContext?.state === 'running') {
        if (backlog < bb.audioMin) bb.audioMin = backlog;
        if (backlog < BB_STARVED) bb.starved++;
    }
}
function blackboxEvent(name, detail) {
    if (!bbOn()) return;
    bbSession();
    bb.events.push([Math.floor(Date.now() / 1000), name, detail === undefined ? '' : String(detail).slice(0, 200)]);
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
    bb.samples.push([Math.floor(Date.now() / 1000), +(bb.runs ? bb.ms / bb.runs : 0).toFixed(2), +bb.max.toFixed(1), bb.runs,
        bb.rafs, Math.round(bb.rafGap), bb.audioMin === Infinity ? -1 : bb.audioMin, bb.starved, delta]);
    bb.ms = bb.max = bb.runs = bb.rafs = bb.rafGap = bb.starved = 0; bb.audioMin = Infinity;
    if (bb.samples.length > BB_KEEP) {bb.samples.shift(); bb.sent = Math.max(0, bb.sent - 1);}
    if (bb.samples.length - bb.sent >= BB_EVERY) blackboxSend();
}
function blackboxSend(keepalive) {
    const fresh = bb.samples.slice(bb.sent), events = bb.events.slice(bb.eventsSent);
    if ((!fresh.length && !events.length) || !bb.session || !bbOn()) return;
    bb.sent = bb.samples.length; bb.eventsSent = bb.events.length;
    const body = JSON.stringify({game: gameName, core: window.isConfig?.tag, tag: window.coreTag, repo: local('core_repo'), ua: navigator.userAgent,
        fields: ['time', 'avgMs', 'maxMs', 'frames', 'rafs', 'rafGapMs', 'audioMin', 'audioStarved', 'diag'], diag: BB_DIAG, samples: fresh, events});
    const file = `${bb.session}_${String(++bb.part).padStart(3, '0')}.json`;
    fetch(`${API_URL}/put/${BB_CODE}/${encodeURIComponent(file)}`, {method: 'PUT', body, keepalive: !!keepalive}).catch(() => { });
}
document.addEventListener('visibilitychange', () => {
    blackboxEvent(document.hidden ? 'hidden' : 'visible');
    if (document.hidden) blackboxSend(true);
});
window.addEventListener('error', event => blackboxEvent('error', `${event.message} @${(event.filename || '').split('/').pop()}:${event.lineno}`));
window.addEventListener('unhandledrejection', event => blackboxEvent('reject', event.reason?.message || event.reason));

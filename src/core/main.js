// ===== logHook =====
var logMessages = [""];
const originalLog = console.log, originalError = console.error;
const logToScreen = (msg) => {
    const render = () => window.log && isConfig?.id !== 'pico8' && (log.textContent = logMessages.filter(m => m !== "").join('\n'));
    const now = new Date(), time = `${now.getHours().toString().padStart(2, '0')}.${now.getMinutes().toString().padStart(2, '0')}.${now.getSeconds().toString().padStart(2, '0')}`;
    logMessages.splice(1, 0, `${time} | ${msg}`);
    if (logMessages.length > 12) logMessages.pop();
    render();
};
console.log = (...args) => {originalLog(...args); logToScreen(args.join(' '));};
console.error = (...args) => {originalError(...args); logToScreen('🍖 | ' + args.join(' '));};
// ===== findCore =====
function findCore(name, data) {
    const nameLower = name.toLowerCase(), getExtension = fileName => fileName.endsWith('.p8.png') ? '.p8.png' : '.' + fileName.split('.').pop().toLowerCase();
    const tryMatch = (core, ext, fileName, list) => (core.ext && core.ext.split(',').includes(ext) && (core.match ? core.match(data, fileName, list) : true));
    if (!nameLower.endsWith('.zip')) {
        const extension = getExtension(nameLower), config = CORE_CONFIG.find(core => tryMatch(core, extension, nameLower));
        return {config, data, name};
    }
    const filenames = [];
    fflate.unzipSync(data, {filter: (file) => {filenames.push(file.name); return false;}});
    for (const fileName of filenames) {
        const extension = getExtension(fileName), consoleCore = CORE_CONFIG.find(core => core.ext !== '.zip' && tryMatch(core, extension, fileName, filenames));
        if (consoleCore) {
            if (extension === '.bin' && filenames.length > 5) continue;
            if (!['.bin', '.img', '.cue'].includes(extension)) {
                const unzipped = fflate.unzipSync(data, {filter: (file) => file.name === fileName});
                return {config: consoleCore, data: unzipped[fileName], name: fileName};
            }
            return {config: consoleCore, data, name};
        }
    }
    const id = local(name) === 'mame' ? 'mame' : 'fbneo';
    return {config: CORE_CONFIG.find(c => c.id === id), data, name};
}
const AUTO_OPEN_MAX = 150 * 1024 * 1024;
// ===== inputGame =====
async function inputGame(event) {
    const file = event.target.files[0], storeName = storeForFilename(file.name);
    if (file.name.toLowerCase().endsWith('.link')) return window.Link?.openLinkFile(file);
    const autoOpen = file.size <= AUTO_OPEN_MAX;
    if (file.name.toLowerCase().endsWith('.cbz')) {
        await emuxDB(file, file.name);
        if (typeof view === 'function') view('cbz');
        else if (typeof listGame === 'function') listGame();
        if (autoOpen) await initCore(file);
        return;
    }
    if (!autoOpen) {
        await emuxDB(file, file.name);
        if (typeof listGame === 'function') listGame();
        return;
    }
    await emuxDB(await file.arrayBuffer(), file.name);
    if (storeName === 'games') await initCore(file);
}
// ===== loadGame =====
async function loadGame(name) {
    const gameData = await emuxDB(name);
    if (name.toLowerCase().endsWith('.cbz')) {
        return initCore({name, arrayBuffer: async () => gameData instanceof ArrayBuffer ? gameData : (gameData.arrayBuffer ? await gameData.arrayBuffer() : gameData)});
    }
    const gameFile = new File([gameData], name);
    await initCore(gameFile);
}
// ===== saveState =====
async function saveState(slot = 1) {
    if (slot !== 1) blackboxEvent('saveState', slot);
    if (!isRunning || isConfig.id === 'pico8' || isConfig.id === 'cbz' || isConfig.id === 'j2me') return;
    const size = Module?._retro_get_memory_size?.(0) || 0, pointer = Module?._retro_get_memory_data?.(0) || 0;
    if (size > 0 && pointer > 0) {
        const bytes = new Uint8Array(Module.HEAPU8.buffer, pointer, size).slice();
        await emuxDB(bytes, `${gameName}.sav`);
    }
    const stateSize = Module._retro_serialize_size(), statePointer = Module._malloc(stateSize);
    if (Module._retro_serialize(statePointer, stateSize)) {
        const stateData = new Uint8Array(Module.HEAPU8.buffer, statePointer, stateSize).slice();
        await emuxDB(stateData, `${gameName}.ss${slot}`);
        if (slot !== 1) await message(`#${slot}_recored`);
    }
    Module._free(statePointer);
}
// ===== gameBack =====
// Khởi động lại sạch như kill app (làm mới cả phiên âm thanh iOS) rồi vào lại đúng game: lưu trạng thái, nhớ tên game trong
// sessionStorage, tải lại trang; page01.js gọi resumeGameBack để mở lại game. Đang gán vào chạm 3 lần ở màn pause (page02.js).
async function gameBack() {
    if (!gameName || isConfig?.id === 'pico8' || isConfig?.id === 'cbz' || isConfig?.id === 'j2me') return;
    blackboxEvent('gameBack'); blackboxSend(true);
    await saveState();
    window.gameLoop?.(false);
    sessionStorage.setItem('emux_resume', gameName);
    location.reload();
}
// ===== resumeGameBack =====
// Sau gameBack: loadGame tự tải bản lưu rồi chạy tiếp luôn; tiếng bật ở lần bấm nút đầu tiên (gamepad.js gọi resume).
// Màn chính bị ẩn từ đầu bằng thuộc tính gameback trên <html> (index.html), bỏ đi khi game đã vào.
async function resumeGameBack() {
    const name = sessionStorage.getItem('emux_resume');
    if (!name) return;
    sessionStorage.removeItem('emux_resume');
    try {
        await loadGame(name);
    } finally {
        document.documentElement.removeAttribute('gameback');
    }
}
// ===== loadState =====
async function loadState(slot = 1) {
    blackboxEvent('loadState', slot);
    if (!isRunning || isConfig.id === 'pico8' || isConfig.id === 'cbz' || isConfig.id === 'j2me') return;
    const data = await emuxDB(`${gameName}.sav`);
    if (data) {
        const bytes = data instanceof Uint8Array ? data : new Uint8Array(data), size = Module?._retro_get_memory_size?.(0) || 0, ptr = Module?._retro_get_memory_data?.(0) || 0, len = Math.min(size, bytes.length);
        Module.HEAPU8.set(bytes.subarray(0, len), ptr);
        if (len < size) Module.HEAPU8.fill(0, ptr + len, ptr + size);
    }
    const stateData = await emuxDB(`${gameName}.ss${slot}`);
    if (stateData) {
        const statePointer = Module._malloc(stateData.length);
        Module.HEAPU8.set(stateData, statePointer);
        Module._retro_unserialize(statePointer, stateData.length);
        Module._free(statePointer);
        if (slot !== 1) await message(`#${slot}_loaded`);
    }
}
// ===== timer =====
async function timer(isStart) {
    if (isStart && !timerId) {
        timerId = setInterval(() => {
            seconds++;
            if (seconds === 60) {seconds = 0; minutes++;}
            if (minutes === 60) {minutes = 0; hours++;}
            const rendered = frameCount - skippedFrames;
            const timeStr = hours > 0 ? `${hours}|${minutes.toString().padStart(2, '0')}|${seconds.toString().padStart(2, '0')}` : `${minutes.toString().padStart(2, '0')}|${seconds.toString().padStart(2, '0')}`;
            const audioP = Math.round((backlog / (audioTargetLimit || 1)) * 100);
            logMessages[0] = `${local('core_repo') === 'stable' ? 'W' : 'M'}${rendered.toString().padStart(2, '0')} ${timeStr} 0${runs}|${audioP}${coreTag ? '|' + coreTag : ''}"`;
            if (window.log && isConfig?.id !== 'pico8') log.textContent = logMessages.filter(m => m !== "").join('\n');
            window._runCount = 0; frameCount = skippedFrames = 0;
            blackboxTick();
            if (++count1 === 60) {saveState(); count1 = 0;}
        }, 1000);
    } else if (!isStart && timerId) {
        clearInterval(timerId); timerId = null;
    }
}
// ===== resumeGame =====
async function resumeGame() {
    blackboxEvent('resume');
    if (isConfig.id === 'j2me') {j2meResume(); timer(true); message("#resume_"); return;}
    if (isConfig.id === 'pico8' || isConfig.id === 'cbz') return;
    audioResumeSession();
    window.gameLoop?.(true);
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'playing';
    timer(true); message("#resume_");
}
// ===== pauseGame =====
async function pauseGame() {
    blackboxEvent('pause');
    if (isConfig.id === 'j2me') {j2mePause(); timer(false); message("#pause_"); return;}
    if (isConfig.id === 'pico8' || isConfig.id === 'cbz') return;
    saveState();
    window.gameLoop?.(false);
    audioPauseSession();
    if ('mediaSession' in navigator) navigator.mediaSession.playbackState = 'paused';
    timer(false); message("#pause_");
}
// ===== transGame =====
async function transGame() {
    const geminiKey = local('gemini_key');
    if (!geminiKey) return message("#need_key_");
    message("#trans_", 4000);
    try {
        const response = await fetch(`https://generativelanguage.googleapis.com/v1/models/gemini-2.5-flash:generateContent?key=${geminiKey}`, {
            method: "POST",
            body: JSON.stringify({
                contents: [{
                    parts: [{text: "Dịch sang tiếng Việt, chỉ trả về kết quả."},
                    {
                        inline_data: {
                            mime_type: "image/jpeg",
                            data: canvas.toDataURL('image/jpeg', 0.1).split(',')[1]
                        }
                    }]
                }]
            })
        });
        const result = await response.json();
        message(result?.candidates?.[0]?.content?.parts?.[0]?.text || "#error_", 60000);
    } catch (e) {
        message("#ai_error_");
    }
}
// ===== toggleTurbo =====
function toggleTurbo() {
    window._turbo = (window._turbo === 1.0 || !window._turbo) ? 2.0 : 1.0;
    blackboxEvent('turbo', window._turbo);
    message(window._turbo === 2.0 ? "#fast_" : "#normal_");
}
// ===== rebootGame =====
async function rebootGame() {Module?._retro_reset?.();}
// ===== Pico8 =====
async function pico8(config, romName, raw) {
    const proto = XMLHttpRequest.prototype, _open = proto.open;
    proto.open = function (method, url) {
        this._url = url.includes('/bbs/') ? "https://emux-cors.hoangtuanson91.workers.dev/https://www.lexaloffle.com" + url.substring(url.indexOf('/bbs/')) : url;
        return _open.call(this, method, this._url, true);
    };
    Object.assign(window, {pico8_buttons: [0, 0, 0, 0, 0, 0, 0, 0], pico8_gpio: new Uint8Array(128)});
    Object.assign(window, {Module: {canvas: document.getElementById("canvas"), arguments: [URL.createObjectURL(new Blob([raw]))], print: () => { }, printErr: () => { }}});
    document.body.appendChild(Object.assign(document.createElement('script'), {src: config.script}));
    updateButtons(config.btns); await delay(200); await gameView(romName); await timer(true);
    return (gameName = romName);
}
// ===== openJ2w =====
// Game J2ME biên dịch sẵn sang JS (.j2w, j2me2web/TeaVM) chạy thẳng trên trang như pico8: src/utils/j2w/j2me.js chạy game,
// emux-j2me.js nối với EmuX (nút, save RMS trong emuxDB, nhạc); hai file chỉ nạp khi mở .j2w lần đầu.
const loadScript = src => new Promise((resolve, reject) => document.body.appendChild(Object.assign(document.createElement('script'), {src, onload: resolve, onerror: reject})));
async function openJ2w(config, romName, raw) {
    if (!window.J2ME) await loadScript('./src/utils/j2w/j2me.js');
    if (typeof j2me !== 'function') await loadScript('./src/utils/j2w/emux-j2me.js');
    j2meUnload();
    try {
        return await j2me(config, romName, raw);
    } catch (error) {
        // canvas đã bị một core libretro (WebGL/WebGPU) chiếm trong phiên này: tải lại trang rồi mở game; nếu vừa tải lại
        // mà vẫn lỗi (đang có thuộc tính gameback) thì báo lỗi thay vì tải lại mãi
        if (/another context/.test(error.message) && !document.documentElement.hasAttribute('gameback')) return reopenFresh(romName);
        message(`#j2w_error`); throw error;
    }
}
// ===== reopenFresh =====
// Tải lại trang rồi mở thẳng game (resumeGameBack, màn chính ẩn nhờ thuộc tính gameback): dùng khi canvas đang bị một
// kiểu vẽ khác chiếm (core libretro ↔ game .j2w)
function reopenFresh(name) {
    window.j2meUnload?.();
    sessionStorage.setItem('emux_resume', name);
    location.reload();
}
// ===== applyCheat =====
async function applyCheat(rawText = null) {
    if (rawText !== null) local(`cht_${gameName}`, String(rawText));
    const raw = local(`cht_${gameName}`) || "", lines = raw ? raw.split(", ") : [];
    if (!Module?._retro_cheat_set) return 0;
    Module._retro_cheat_reset();
    for (let i = 0; i < lines.length; ++i) {
        const line = lines[i], pointer = Module._malloc(line.length + 1);
        Module.stringToUTF8(line, pointer, line.length + 1);
        Module._retro_cheat_set(i, 1, pointer);
        Module._free(pointer);
    }
}
// ===== setMute =====
function setMute(toggle) {
    let current = local('core_audio');
    if (current && current.endsWith('_mute')) {
        local('core_audio', current.replace('_mute', ''));
        message("#unmuted");
    } else if (current) {
        local('core_audio', current + '_mute');
        message("#muted");
    }
}
// ===== CBZ =====
async function cbz(config, romName, raw) {
    if (!window.extractCBZ) await import(new URL(config.script, window.location.href).href);
    await showNotification("", "#", "--", "", true);
    const images = window.extractCBZ(raw, romName);
    return images;
}
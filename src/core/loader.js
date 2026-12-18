// ===== LibEnvironment =====
var activeVars = {};
var POINTER_CACHE = {};
// ===== getPointer =====
const getPointer = (string, pointer) => {
    if (POINTER_CACHE[string]) {
        return POINTER_CACHE[string];
    }
    pointer = Module._malloc(string.length + 1);
    Module.stringToUTF8(string, pointer, string.length + 1);
    POINTER_CACHE[string] = pointer;
    return pointer;
};
// ===== env_cb =====
function env_cb(command, data) {
    const data32 = Number(data) >> 2;
    switch (command) {
        case 1: return (Module.pixelFormat = Module.HEAP32[data32], 1);
        case 3: return (data && (Module.HEAP8[data] = 1), 1);
        case 27: return window._logFnPtr ? (Module.HEAP32[data32] = window._logFnPtr, 1) : 0;
        case 9: case 31: return (Module.HEAP32[data32] = getPointer('.'), 1);
        case 15:
            const key = Module.UTF8ToString(Module.HEAP32[data32]),
                val = activeVars[key] || (key.includes('skip_disclaimer') ? "enabled" : (key.includes('sample_rate') ? "48000" : (key.includes('brightness') || key.includes('gamma') ? "1.0" : "")));
            return val ? (Module.HEAP32[data32 + 1] = getPointer(val), 1) : 0;
    }
    return command === 10;
}
// ===== CORE_CONFIG =====
// Core tải qua CDN jsDelivr (nhanh hơn GitHub raw nhiều, có sẵn CORS/CORP cho chế độ cách ly), theo mã commit của nhánh
// (@<sha>, nội dung không bao giờ đổi) chứ không theo tên nhánh: jsDelivr theo tên nhánh có thể trả bản cũ tới 12 giờ sau
// khi build. Mỗi nhánh hỏi GitHub API một lần mỗi phiên (mở lại app là nhận core mới) và nhớ sha vào localStorage.
// API lỗi (mất mạng, hết 60 lượt/giờ) thì dùng sha đã nhớ: link @sha đó đã nằm trong cache của sw.js nên offline vẫn chạy.
// Chưa nhớ sha nào thì dùng tên nhánh. jsDelivr lỗi thì tải lại từ GitHub raw. Nhánh test chỉ chứa core đang thử: hệ nào không có thì lấy từ stable.
// Mạng chập chờn thì API có thể treo rất lâu (không lỗi hẳn) làm màn tải đứng dù core đã nằm trong cache: đã nhớ sha thì chỉ
// chờ API tối đa 2 giây rồi dùng sha đã nhớ (core lấy từ cache); chưa nhớ sha nào thì vẫn chờ như cũ.
const coreBranch = () => local('core_repo') || 'stable';
const coreRefs = {};
const isSha = sha => /^[0-9a-f]{40}$/.test(sha || '');
const CORE_REF_TIMEOUT = 2000;
const coreRef = (branch = coreBranch()) => coreRefs[branch] || (coreRefs[branch] = (() => {
    const abort = new AbortController();
    if (isSha(local('core_sha_' + branch))) setTimeout(() => abort.abort(), CORE_REF_TIMEOUT);
    return fetch(`https://api.github.com/repos/sonht-0555/EmuX/commits/${branch}`, {headers: {Accept: 'application/vnd.github.sha'}, signal: abort.signal});
})()
    .then(response => response.ok ? response.text() : '').catch(() => '').then(sha => {
        sha = sha.trim();
        if (isSha(sha)) return (local('core_sha_' + branch, sha), sha);
        const saved = local('core_sha_' + branch);
        return isSha(saved) ? saved : branch;
    }));
const getCoreFallbackUrl = (name, branch = coreBranch()) => `https://raw.githubusercontent.com/sonht-0555/EmuX/${branch}/${name}`;
// coreTag: 4 ký tự cuối sha của core đang chạy, hiện cuối dòng trạng thái trong log (tải theo tên nhánh thì là '?')
var coreTag = '';
const loadCoreFrom = async (name, branch) => {
    const ref = await coreRef(branch);
    let buffer = await fetchCore(`https://cdn.jsdelivr.net/gh/sonht-0555/EmuX@${ref}/${name}`).catch(() => null);
    if (!buffer) buffer = await fetchCore(getCoreFallbackUrl(name, branch)).catch(() => null);
    if (buffer) coreTag = isSha(ref) ? ref.slice(-4) : '?';
    return buffer;
};
// ===== fetchCore =====
async function fetchCore(url) {
    const response = await fetch(url);
    if (!response.ok) return null;
    const total = Number(response.headers.get('content-length')) || 0;
    if (!response.body) return response.arrayBuffer();
    const reader = response.body.getReader(), chunks = [], megabytes = bytes => Math.round(bytes / 1048576), start = performance.now();
    let loaded = 0, shown = false;
    while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        chunks.push(value);
        loaded += value.length;
        // chỉ hiện khi tải quá 0,3 giây: core có sẵn trong cache lấy ra gần như tức thì nên không bao giờ hiện
        if (!shown && performance.now() - start < 300) continue;
        shown = true;
        message0.textContent = ` Loading core...|${megabytes(loaded)}${total ? '.' + megabytes(total) : ''}|`;
    }
    if (shown) message0.textContent = '';
    const data = new Uint8Array(loaded);
    let offset = 0;
    for (const chunk of chunks) {data.set(chunk, offset); offset += chunk.length;}
    return data.buffer;
}
window.CORE_CONFIG = [
    {tag: 'nes', ext: '.nes,.fds,.unif', script: 'nes.zip', btns: {'btn-1': ['A', 8], 'btn-3': ['B', 0], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'neop', ext: '.ngp,.ngc', script: 'ngp.zip', btns: {'btn-1': ['A', 0], 'btn-3': ['B', 8], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'gbc', ext: '.gbc,.gb', script: 'gba.zip', btns: {'btn-1': ['A', 8], 'btn-3': ['B', 0], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'gba', ext: '.gba', script: 'gba.zip', btns: {'btn-1': ['A', 8], 'btn-3': ['B', 0], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'pce', ext: '.pce,.sgx,.chd,.cue', script: 'pce.zip', btns: {'btn-1': [' I', 0], 'btn-3': [' II', 8], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}, bios: ['./src/utils/bios/syscard3.pce'], match: (data) => data.length < 100 * 1024 * 1024},
    {tag: 'gene', ext: '.md,.gen,.smd,.sms,.gg', script: 'genesis.zip', btns: {'btn-1': ['A', 1], 'btn-3': ['B', 0], 'btn-4': ['C', 8], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'a26', ext: '.a26', script: 'a26.zip', btns: {'btn-1': ['F', 0], 'btn-3': ['S', ''], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'swan', ext: '.ws,.wsc', script: 'wswan.zip', btns: {'btn-1': ['A', 0], 'btn-3': ['B', 8], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', ''], 'btn-start': [' st.', 3]}},
    // Virtual Boy (Beetle VB): mặc định hiện một hình đỏ đen; D-pad phải (L2/R2/L3/R3) chưa gán, X là bật/tắt báo pin yếu nên không gán
    {tag: 'vb', ext: '.vb,.vboy', script: 'vb.zip', btns: {'btn-1': ['A', 8], 'btn-3': ['B', 0], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'snes', ext: '.smc,.sfc,.fig,.swc', script: 'snes.zip', btns: {'btn-1': ['A', 8], 'btn-2': ['X', 9], 'btn-3': ['B', 0], 'btn-4': ['Y', 1], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'fneo', ext: '.zip', id: 'fbneo', isMame: true, isFbneo: true, script: 'fbneo.zip', testVars: {'fbneo-cpu-speed-adjust': '200%'}, btns: {'btn-1': ['A', 0], 'btn-3': ['B', 8], 'btn-2': ['C', 1], 'btn-4': ['D', 9], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' cn.', 2], 'btn-start': [' st.', 3]}, bios: ['./src/utils/bios/neogeo.zip']},
    {tag: 'mame', ext: '.zip', id: 'mame', isMame: true, isFbneo: true, script: 'mame.zip', btns: {'btn-1': ['A', 0], 'btn-3': ['B', 8], 'btn-2': ['C', 1], 'btn-4': ['D', 9], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' cn.', 2], 'btn-start': [' st.', 3]}, bios: ['./src/utils/bios/neogeo.zip']},
    {tag: 'nds', ext: '.nds', isNDS: true, script: 'nds2021.zip', btns: {'btn-1': ['A', 8], 'btn-2': ['X', 9], 'btn-3': ['B', 0], 'btn-4': ['Y', 1], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}, bios: ['./src/utils/bios/bios7.bin', './src/utils/bios/bios9.bin', './src/utils/bios/firmware.bin'], vars: {melonds_touch_mode: 'Touch'}},
    {tag: 'ps1', ext: '.bin,.iso,.img,.pbp,.chd,.cue', script: 'ps1.zip', fullpath: true, vars: {'pcsx_rearmed_icache_emulation': 'disabled', 'pcsx_rearmed_spu_reverb': 'disabled', 'pcsx_rearmed_spu_interpolation': 'off', 'pcsx_rearmed_dithering': 'disabled'}, btns: {'btn-1': ['O', 8], 'btn-2': ['A', 9], 'btn-3': ['X', 0], 'btn-4': ['B', 1], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}, bios: ['./src/utils/bios/scph5501.bin']},
    {tag: 'mini', ext: '.min', script: 'pokemini.zip', btns: {'btn-1': ['A', 8], 'btn-3': ['B', 0], 'btn-l': [' bc.', 1], 'btn-r': [' br.', 2], 'btn-select': [' sc.', ''], 'btn-start': [' st.', 3]}},
    {tag: 'lynx', ext: '.lnx', script: 'lynx.zip', btns: {'btn-1': ['A', 0], 'btn-3': ['B', 8], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}, bios: ['./src/utils/bios/lynxboot.img']},
    {tag: 'j2me', ext: '.j2w', id: 'j2me', btns: {'btn-1': ['A', 8], 'btn-2': ['X', 9], 'btn-3': ['B', 0], 'btn-4': ['Y', 1], 'btn-l': [' bl.', 10], 'btn-r': [' br.', 11], 'btn-select': [' sc.', 2], 'btn-start': [' st.', 3]}},
    {tag: 'pico', ext: '.p8.png,.p8,.png', id: 'pico8', script: './src/core/pico8.js', btns: {'btn-1': ['O', 8], 'btn-3': ['X', 9], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', ''], 'btn-start': [' st.', 3]}},
    {tag: 'cbz', ext: '.cbz', id: 'cbz', script: './src/core/cbz.js', btns: {'btn-1': ['O', ''], 'btn-3': ['X', ''], 'btn-l': [' bl.', ''], 'btn-r': [' br.', ''], 'btn-select': [' sc.', ''], 'btn-start': [' st.', '']}}
];
var isRunning = false, isConfig;
// ===== initCore ====
// gameLoading: bật suốt lúc tải game, page02.js dựa vào đây để bỏ qua 'chạm 2 lần để chơi tiếp'
async function initCore(romFile) {
    window.gameLoading = true;
    try {return await initCoreSteps(romFile);} finally {window.gameLoading = false;}
}
async function initCoreSteps(romFile) {
    // Step 1: Identify core and start parallel loading
    isRunning = true, switch0.hidden = false;
    await showNotification("", "", "---", "", true);
    coreTag = '';
    const loadStart = performance.now(), stage = name => blackboxEvent(name, Math.round(performance.now() - loadStart) + 'ms');
    blackboxEvent('load', romFile.name);
    let rawData = new Uint8Array(await romFile.arrayBuffer());
    const {config, data: finalRomData, name: finalRomName} = findCore(romFile.name, rawData); isConfig = config;
    local('tags_' + romFile.name, config.tag || config.script.split('.')[0]);
    // Pico8
    if (config.id === 'pico8') return pico8(config, finalRomName, rawData);
    if (config.id === 'cbz') return cbz(config, finalRomName, rawData);
    if (config.id === 'j2me') return openJ2w(config, finalRomName, rawData);
    if (window.j2meGame) return reopenFresh(finalRomName);
    rawData = null;
    const coreFetch = loadCoreFrom(config.script, coreBranch())
        .then(buffer => buffer || (coreBranch() === 'test' ? loadCoreFrom(config.script, 'stable') : null));
    const biosFetches = config.bios ? config.bios.map(url => fetch(url).then(response => response.ok ? response.arrayBuffer() : null).catch(() => null)) : [];
    // Step 2: Setup State
    // PS1 (chỉ chơi game 2D): vars tắt giả lập cache lệnh, vang và làm mượt tiếng, dithering để nhẹ CPU; xung CPU để auto
    // testVars: tuỳ chọn core chỉ bật khi đang chọn Test (FBNeo: ép xung 68000 200% cho đỡ chậm ở cảnh đông quái/boss)
    activeVars = {...(config.vars || {}), ...(config.testVars && coreBranch() === 'test' ? config.testVars : {})};
    blackboxEvent('settings', JSON.stringify({repo: coreBranch(), render: local('render') || 'wgpu', shader: local('shader') || 'crt', turbo: window._turbo || 1,
        view: `${innerWidth}x${innerHeight}@${devicePixelRatio}`, vars: activeVars}));
    updateButtons(config.btns);
    const isMame = config.isMame, isFbneo = config.isFbneo, isNDS = config.isNDS;
    // Disc-based cores read the game from the MEMFS path, so a second copy in the wasm heap is wasted.
    const isFullpath = config.fullpath || isMame;
    let scriptSource = config.script;
    // Step 3: Prepare Core Engine
    await showNotification("", "#", "--", "", true);
    if (scriptSource.endsWith('.zip')) {
        const coreBuffer = await coreFetch;
        stage(coreBuffer ? 'core|' + coreTag : 'core|failed');
        if (!coreBuffer) return;
        const coreFiles = fflate.unzipSync(new Uint8Array(coreBuffer));
        let jsFile, wasmFile;
        for (const name of Object.keys(coreFiles)) {if (name.endsWith('.js')) jsFile = name; if (name.endsWith('.wasm')) wasmFile = name;}
        if (!jsFile || !wasmFile) return;
        scriptSource = URL.createObjectURL(new Blob([coreFiles[jsFile]], {type: 'application/javascript'}));
        window.wasmUrl = URL.createObjectURL(new Blob([coreFiles[wasmFile]], {type: 'application/wasm'}));
    }
    // Step 4: Initialize emulator module
    return new Promise(async (resolve) => {
        stage('##');
        await showNotification("", "##", "-", "", true);
        window.Module = {
            isFbneo, isNDS, canvas: document.getElementById("canvas"),
            print: () => { }, printErr: () => { },
            locateFile: path => path.endsWith('.wasm') ? (window.wasmUrl || path) : path,
            async onRuntimeInitialized() {
                stage('runtime');
                // Step 5: Core engine setup
                let romPointer = 0;
                if (!isFullpath) romPointer = Module._malloc(finalRomData.length);
                const infoPointer = Module._malloc(16);
                window._logFnPtr = Module.addFunction((_, f) => {
                    const msg = Module.UTF8ToString(f);
                    if (msg.includes('is required') && config.id === 'fbneo') {
                        local(finalRomName, 'mame'), location.reload();
                    }
                    return 0;
                }, "viii");
                if (Module._retro_set_environment) Module._retro_set_environment(Module.addFunction(env_cb, "iii"));
                if (Module._retro_set_video_refresh) Module._retro_set_video_refresh(Module.addFunction(video_cb, "viiii"));
                if (Module._retro_set_audio_sample) Module._retro_set_audio_sample(Module.addFunction((l, r) => { }, "vii"));
                if (Module._retro_set_audio_sample_batch) Module._retro_set_audio_sample_batch(Module.addFunction(audio_batch_cb, "iii"));
                if (Module._retro_set_input_poll) Module._retro_set_input_poll(Module.addFunction(input_poll_cb, "v"));
                if (Module._retro_set_input_state) Module._retro_set_input_state(Module.addFunction(input_state_cb, "iiiii"));
                Module._retro_init();
                // Step 6: BIOS management
                if (biosFetches.length > 0) {
                    const biosBuffers = await Promise.all(biosFetches);
                    config.bios.forEach((url, index) => biosBuffers[index] && Module.FS.writeFile('/' + url.split('/').pop(), new Uint8Array(biosBuffers[index])));
                }
                if (isNDS && Module._retro_set_controller_port_device) Module._retro_set_controller_port_device(0, 6);
                // Step 7: ROM mapping and game load
                await showNotification("", "###", "", "", true);
                let romPath = isFbneo ? `/${finalRomName}` : (isNDS ? '/game.nds' : `/game.${finalRomName.toLowerCase().split('.').pop()}`);
                Module.FS.writeFile(romPath, finalRomData);
                const loadInfo = [getPointer(romPath), 0, 0, 0];
                if (!isFullpath && romPointer) {
                    Module.HEAPU8.set(finalRomData, romPointer);
                    loadInfo[1] = romPointer;
                    loadInfo[2] = finalRomData.length;
                }
                Module.HEAPU32.set(loadInfo, Number(infoPointer) >> 2);
                Module._retro_load_game(infoPointer);
                stage('started');
                const audioVideoPointer = Module._malloc(120);
                Module._retro_get_system_av_info(audioVideoPointer);
                initAudio(audioVideoPointer);
                audioContext.resume();
                Module._free(audioVideoPointer);
                window.currentSessionId = Math.random();
                window.gameLoop?.(true);
                await delay(200);
                await loadState();
                await applyCheat();
                await message(romFile.name);
                await timer(true);
                if (window.wasmUrl && window.wasmUrl.startsWith('blob:')) URL.revokeObjectURL(window.wasmUrl);
                resolve();
            }
        };
        // Step 9: Inject script to start engine
        const script = document.createElement('script');
        script.src = scriptSource;
        script.onload = () => {if (scriptSource.startsWith('blob:')) URL.revokeObjectURL(scriptSource);};
        document.body.appendChild(script);
        gameName = romFile.name;
    });
}
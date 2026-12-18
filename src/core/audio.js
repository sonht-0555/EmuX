// ===== Audio System =====
const audio_batch_cb = (pointer, frames) => writeAudio(pointer, frames), audio_cb = () => { };
var audioContext, audioWorkletNode, audioGainNode, totalSamplesSent = 0, audioStartTime = 0, gameFps = 60, lastRafTime = 0, acc = 0, sDrift = 1, lastLogTime = 0, sabL, sabR, sabIndices, sabViewLeft, sabViewRight, sabViewIndices, wasmOutL = 0, wasmOutR = 0, sabBufSize = 0, sabMask = 0, activeSession = null, audioBurstLimit = 10000, audioMaxWrite = 4000, audioTargetLimit = 3000, skip_frame = 0, time = 0, drift = 1.0, backlog = 0, runs = 1, audioOptimizerContext, keepAliveAudio;
const workletCode = `class P extends AudioWorkletProcessor{constructor(o){super();const{sabL,sabR,sabIndices,bufSize}=o.processorOptions;this.L=new Float32Array(sabL);this.R=new Float32Array(sabR);this.I=new Uint32Array(sabIndices);this.S=bufSize;this.M=bufSize-1}process(_,o){const u=o[0],l=u[0],r=u[1],n=l.length,w=Atomics.load(this.I,0),k=Atomics.exchange(this.I,2,0);let i=Atomics.load(this.I,1);if(k&&((w-i+this.S)&this.M)>k-1){i=(w-k+1+this.S)&this.M;Atomics.store(this.I,1,i)}if(((w-i+this.S)&this.M)<n){l.fill(0);if(r)r.fill(0);return true}const s=this.S-i;if(n<=s){l.set(this.L.subarray(i,i+n));if(r)r.set(this.R.subarray(i,i+n))}else{l.set(this.L.subarray(i,i+s));l.set(this.L.subarray(0,n-s),s);if(r){r.set(this.R.subarray(i,i+s));r.set(this.R.subarray(0,n-s),s)}}Atomics.store(this.I,1,(i+n)&this.M);return true}}registerProcessor('p',P)`;
// ===== initAudio =====
async function initAudio(avInfoPointer) {
    const p = Number(avInfoPointer);
    gameFps = Module.HEAPF64[(p + 24) >> 3] || 60;
    const coreRate = Module.HEAPF64[(p + 32) >> 3] || 48000;
    audioBurstLimit = (48000 / gameFps) * 8.0;
    audioMaxWrite = (48000 / gameFps) * 6.0;
    audioTargetLimit = (48000 / gameFps) * 4.0;
    // console.log(`${gameFps.toFixed(2)} | ${audioBurstLimit.toFixed(0)} | ${audioMaxWrite.toFixed(0)} | ${audioTargetLimit.toFixed(0)}`);
    if (audioContext) return audioContext.resume();
    applyAudioSessionType();
    audioContext = new (window.AudioContext || window.webkitAudioContext)({sampleRate: 48000});
    const context = audioContext;
    sabBufSize = 16384;
    sabMask = sabBufSize - 1;
    sabL = new SharedArrayBuffer(sabBufSize * 4);
    sabR = new SharedArrayBuffer(sabBufSize * 4);
    sabIndices = new SharedArrayBuffer(12);
    sabViewLeft = new Float32Array(sabL);
    sabViewRight = new Float32Array(sabR);
    sabViewIndices = new Uint32Array(sabIndices);
    wasmOutL = Module._emux_audio_get_buffer_l();
    wasmOutR = Module._emux_audio_get_buffer_r();
    Module._emux_audio_set_core_rate(coreRate);
    if (Module._emux_audio_reset) Module._emux_audio_reset();
    await connectAudio(context);
    audioStartTime = audioContext.currentTime;
    totalSamplesSent = 0;
    // sync: dùng navigator.audioSession.type = 'playback' (iOS 17+) thay mẹo keepAliveAudio + syncGame (thử resume liên tục
    // trong lúc iOS đang ngắt tiếng có thể làm hỏng đường ra loa dùng chung của WebKit); chỉ dùng mẹo cũ khi không có API này
    if (local('core_audio') === 'sync' && !navigator.audioSession) {initAudioOptimizer(audioContext);}
}
// ===== connectAudio =====
// Nạp worklet và nối worklet -> gain -> fade -> loa cho một AudioContext; ring buffer (SAB) dùng chung nên dựng lại không mất tiếng đang chờ.
// gain: writeAudio chặn tiếng lúc mới vào / tua nhanh / tắt tiếng; fade: chỉ dùng khi ẩn trang mà chưa pause (xem audioHide).
// Context dựng lại trong lúc đang chờ mở tiếng (audioQuiet) thì fade bắt đầu ở 0, audioWake sẽ tăng dần lên.
async function connectAudio(context) {
    await context.audioWorklet.addModule(URL.createObjectURL(new Blob([workletCode], {type: 'application/javascript'})));
    const node = new AudioWorkletNode(context, 'p', {processorOptions: {sabL, sabR, sabIndices, bufSize: sabBufSize}});
    const gain = context.createGain();
    gain.gain.value = 1;
    const fade = context.createGain();
    fade.gain.value = audioQuiet ? 0 : 1;
    node.connect(gain).connect(fade).connect(context.destination);
    audioWorkletNode?.disconnect();
    audioWorkletNode = node; audioGainNode = gain; audioFadeNode = fade;
}
// ===== checkAudio =====
// iOS tắt màn hình lâu có thể làm AudioContext chết hẳn: kẹt ở 'interrupted'/'suspended', hoặc báo 'running' mà đồng hồ
// đứng yên. Khi mở lại: thử resume, nếu đồng hồ vẫn không chạy thì bỏ context cũ, dựng context mới. Context mới tạo ngoài
// thao tác chạm sẽ ở 'suspended', lần bấm nút kế tiếp (gamepad.js gọi resume) sẽ bật tiếng lại.
let audioChecking = false;
async function checkAudio() {
    if (!audioContext || !audioWorkletNode || audioChecking || document.hidden) return;
    audioChecking = true;
    try {
        if (audioContext.state !== 'running') await audioContext.resume().catch(() => { });
        const before = audioContext.currentTime;
        await delay(500);
        if (audioContext.state === 'running' && audioContext.currentTime > before) return;
        const oldContext = audioContext;
        audioContext = new (window.AudioContext || window.webkitAudioContext)({sampleRate: 48000});
        await connectAudio(audioContext);
        audioStartTime = audioContext.currentTime;
        oldContext.close().catch(() => { });
        if (audioOptimizerContext) {
            keepAliveAudio?.pause(); audioOptimizerContext = keepAliveAudio = null;
            initAudioOptimizer(audioContext);
        }
        audioContext.resume().catch(() => { });
    } finally {
        audioChecking = false;
    }
}
// ===== audioSession =====
// sync: 'playback' (giữ tiếng, dừng nhạc app khác, nút im lặng không tắt); còn lại: 'ambient' (trộn với nhạc app khác).
// Đang pause (màn "double tap to resume") thì 'ambient' để iOS gỡ bảng phát nhạc trên màn hình khoá (xem audioPauseSession).
function applyAudioSessionType() {
    try { if (navigator.audioSession) navigator.audioSession.type = local('core_audio') === 'sync' && isRunning ? 'playback' : 'ambient'; } catch (error) { }
    setupMediaSession();
}
// ===== audioPauseSession =====
// Thử ẩn bảng phát nhạc khi pause: tạm dừng tiếng và hạ kiểu phiên xuống 'ambient' (bảng chỉ hiện với 'playback').
function audioPauseSession() {
    if (!audioContext) return;
    audioContext.suspend().catch(() => { });
    try { if (navigator.audioSession && local('core_audio') === 'sync') navigator.audioSession.type = 'ambient'; } catch (error) { }
}
// ===== audioResumeSession =====
// Chạm 2 lần để chơi tiếp (đang trong thao tác chạm): sync thì đặt lại 'playback' và dựng context mới ngay trong lần chạm,
// như cycleAudioSession, để phiên được dựng sạch, không hồi lại phiên cũ; còn lại chỉ resume.
function audioResumeSession() {
    if (!audioContext) return;
    if (local('core_audio') !== 'sync' || !navigator.audioSession || !audioWorkletNode) return audioContext.resume().catch(() => { });
    try { navigator.audioSession.type = 'auto'; } catch (error) { }
    const oldContext = audioContext;
    audioWorkletNode.disconnect();
    audioWorkletNode = null;
    oldContext.close().catch(() => { });
    try { navigator.audioSession.type = 'playback'; } catch (error) { }
    audioContext = new (window.AudioContext || window.webkitAudioContext)({sampleRate: 48000});
    audioContext.resume().catch(() => { });
    audioStartTime = audioContext.currentTime;
    connectAudio(audioContext).catch(() => { });
}
// ===== setupMediaSession =====
// Kiểu 'playback' làm iOS hiện bảng phát nhạc trên màn hình khoá (như Spotify) và không ẩn được; cho nó hiện tên game + icon
// EmuX, nút play/pause trên màn hình khoá gọi tiếp tục/tạm dừng game (main.js cập nhật playbackState).
function setupMediaSession() {
    if (!('mediaSession' in navigator) || !gameName) return;
    try {
        navigator.mediaSession.metadata = new MediaMetadata({
            title: gameName.replace(/\.[^.]+$/, ''),
            artist: 'EmuX',
            artwork: [{src: './src/assets/img/icon.png', sizes: '576x576', type: 'image/png'}]
        });
        navigator.mediaSession.playbackState = isRunning ? 'playing' : 'paused';
        updateMediaPosition();
        navigator.mediaSession.setActionHandler('play', async () => {await resumeGame(); page00.hidden = true;});
        navigator.mediaSession.setActionHandler('pause', () => {page00.hidden = false; showNotification(" pa", "use.", "", " double tap to resume."); pauseGame();});
    } catch (error) { }
}
// ===== updateMediaPosition =====
// Thanh thời gian trên bảng màn hình khoá: chỉ để có số ở hai đầu thay cho "...", không cần đúng. Đặt vị trí ở cuối
// (position = duration) để thanh đứng yên, không chạy hay đếm ngược.
function updateMediaPosition() {
    if (!('mediaSession' in navigator) || !navigator.mediaSession.setPositionState) return;
    try { navigator.mediaSession.setPositionState({duration: 600, playbackRate: 1, position: 600}); } catch (error) { }
}
// ===== cycleAudioSession =====
// Sau khi khoá máy/ẩn app lâu, WebKit có thể giữ cờ "phiên đang hoạt động" đã cũ nên không xin iOS kích hoạt lại phiên
// (tiếng mất hoặc trễ). Chờ 0,5 giây cho iOS xong việc, đảo kiểu phiên sang 'auto', đóng context cũ, đặt lại kiểu phiên rồi tạo
// context mới. Context tạo ngoài thao tác chạm ở 'suspended', lần bấm nút kế tiếp (gamepad.js gọi resume) bật tiếng.
let audioHiddenAt = 0;
// ===== audioHide / audioWake =====
// Tắt màn hay chuyển app mà chưa vào màn pause (game vẫn chạy): làm như trang Xenospore. Ẩn: hạ fade về 0 thật nhanh rồi
// 60 ms sau mới suspend (dừng giữa chừng sóng âm sẽ nghe "bộp"), 'sync' thì hạ phiên xuống 'ambient' để iOS ngắt hẳn luồng
// playback và gỡ bảng phát nhạc. Hiện lại: bỏ mẫu cũ còn trong ring buffer (phát tiếp đoạn cụt nghe "teng"), giữ fade ở 0
// tới khi context chạy lại thật (có thể phải đợi lần chạm kế tiếp), đợi thêm 0,15 s rồi tăng dần lên 1.
// Đang pause (isRunning = false) thì không làm gì: màn pause tự lo phiên âm thanh như cũ (audioPauseSession / audioResumeSession).
var audioFadeNode = null, audioQuiet = false, audioWakeToken = 0;
function audioHide() {
    if (!audioContext || !audioFadeNode || !isRunning) return;
    audioQuiet = true; audioWakeToken++;
    const fade = audioFadeNode.gain, context = audioContext;
    fade.cancelScheduledValues(0);
    fade.setTargetAtTime(0, context.currentTime, 0.008);
    setTimeout(() => {if (document.hidden && context === audioContext) context.suspend().catch(() => { });}, 60);
    try { if (navigator.audioSession && local('core_audio') === 'sync') navigator.audioSession.type = 'ambient'; } catch (error) { }
}
async function audioWake() {
    if (!audioQuiet || !audioContext) return;
    const token = ++audioWakeToken;
    // context đang dừng nên worklet không đọc: dời chỗ đọc tới chỗ ghi = bỏ hết tiếng cũ
    if (sabViewIndices) {Atomics.store(sabViewIndices, 1, Atomics.load(sabViewIndices, 0)); Atomics.store(sabViewIndices, 2, 0);}
    audioFadeNode?.gain.cancelScheduledValues(0);
    audioFadeNode?.gain.setValueAtTime(0, audioContext.currentTime);
    while (token === audioWakeToken && (document.hidden || audioContext?.state !== 'running' || audioChecking)) await delay(50);
    if (token !== audioWakeToken || !audioFadeNode) return;
    const fade = audioFadeNode.gain, now = audioContext.currentTime;
    fade.cancelScheduledValues(0);
    fade.setValueAtTime(0, now);
    fade.setTargetAtTime(1, now + 0.15, 0.03);
    audioQuiet = false;
}
async function cycleAudioSession() {
    if (!audioContext || !audioWorkletNode || audioChecking) return;
    audioChecking = true;
    try {
        await delay(500);
        if (document.hidden) return;
        try { if (navigator.audioSession) navigator.audioSession.type = 'auto'; } catch (error) { }
        const oldContext = audioContext;
        audioWorkletNode.disconnect();
        audioWorkletNode = null;
        await oldContext.close().catch(() => { });
        applyAudioSessionType();
        audioContext = new (window.AudioContext || window.webkitAudioContext)({sampleRate: 48000});
        await connectAudio(audioContext);
        audioStartTime = audioContext.currentTime;
        audioContext.resume().catch(() => { });
    } finally {
        audioChecking = false;
    }
}
document.addEventListener('visibilitychange', () => {
    if (document.hidden) { setupMediaSession(); audioHide(); return audioHiddenAt = performance.now(); }
    // ẩn lâu > 10s; iOS có thể đóng băng trang trước khi kịp báo 'hidden', nên xét cả khung hình cuối của vòng lặp game
    const now = performance.now();
    const long = (audioHiddenAt && now - audioHiddenAt > 10000) || (lastRafTime && now - lastRafTime > 10000);
    // bị đóng băng trước khi kịp báo 'hidden' thì audioHide chưa chạy: vẫn mở tiếng từ từ
    if (isRunning && audioFadeNode && !audioQuiet) audioQuiet = true;
    if (audioQuiet) audioWake();
    if (long) cycleAudioSession();
    else { if (audioQuiet) applyAudioSessionType(); checkAudio(); }
    audioHiddenAt = 0;
});
window.addEventListener('pageshow', checkAudio);
document.addEventListener('pointerdown', () => audioContext && audioContext.state !== 'running' && checkAudio(), true);
// ===== writeAudio =====
function writeAudio(pointer, frames) {
    if (!audioWorkletNode || !isRunning || !Module._emux_audio_process) return frames;
    const count = Module._emux_audio_process(pointer, frames);
    if (count > audioMaxWrite) return frames;
    if (count > 0) {
        const writeIndex = Atomics.load(sabViewIndices, 0);
        const readIndex = Atomics.load(sabViewIndices, 1);
        const used = (writeIndex - readIndex + sabBufSize) & sabMask;
        const free = sabBufSize - used - 1;
        if (count > free) return frames;
        const left = new Float32Array(Module.HEAPU8.buffer, wasmOutL, count);
        const right = new Float32Array(Module.HEAPU8.buffer, wasmOutR, count);
        const space = sabBufSize - writeIndex;
        if (count <= space) {
            sabViewLeft.set(left, writeIndex);
            sabViewRight.set(right, writeIndex);
        } else {
            sabViewLeft.set(left.subarray(0, space), writeIndex);
            sabViewLeft.set(left.subarray(space), 0);
            sabViewRight.set(right.subarray(0, space), writeIndex);
            sabViewRight.set(right.subarray(space), 0);
        }
        Atomics.store(sabViewIndices, 0, (writeIndex + count) & sabMask);
        totalSamplesSent += count;
        const isGating = (totalSamplesSent < audioBurstLimit) || (window._turbo > 1.0);
        const isMuted = String(local('core_audio')).endsWith('_mute');
        audioGainNode.gain.setTargetAtTime(isMuted ? 0 : (isGating ? 0 : 1), audioContext.currentTime, isGating ? 0.001 : 0.01);
    }
    return frames;
}
// ===== getAudioSync =====
window.getAudioSync = () => {
    const now = performance.now();
    const delta = now - lastRafTime; lastRafTime = now;
    if (skip_frame > 0) skip_frame--;
    if (audioContext && audioContext.state === 'running' && sabViewIndices && gameFps && delta > 0 && delta < 100 && skip_frame === 0) {
        // Đo độ trễ bằng lượng tiếng thật đang chờ trong ring buffer, không suy từ đồng hồ: sau khi iOS ngủ/ngắt tiếng,
        // đồng hồ AudioContext lệch với số mẫu đã phát nên ring có thể đầy (~0.34s) mà vẫn tưởng là đủ -> tiếng chậm hơn hình.
        backlog = (Atomics.load(sabViewIndices, 0) - Atomics.load(sabViewIndices, 1) + sabBufSize) & sabMask;
        if (window._turbo > 1.0 || backlog > audioBurstLimit) {
            // nhờ worklet bỏ phần tiếng cũ, chỉ giữ lại audioTargetLimit mẫu mới nhất (ô 2 của sabIndices)
            Atomics.store(sabViewIndices, 2, Math.round(audioTargetLimit) + 1);
            backlog = audioTargetLimit;
        }
        drift = 1.0 + (audioTargetLimit - backlog) / 200000;
    } else if (!audioContext || audioContext.state !== 'running') {
        // tiếng chưa chạy (vừa mở chưa chạm, iOS ngắt tiếng): chạy theo đồng hồ thật, không giữ drift cũ làm game nhanh/chậm
        drift = 1.0;
    }
    let fairDelta = (delta <= 0 || delta > 100) ? (1000 / gameFps) : delta;
    const expected = (gameFps * fairDelta / 1000) * (sDrift = sDrift * 0.9 + drift * 0.1) * (window._turbo || 1.0);
    if (expected < 0.75) {
        // màn hình nhanh gấp đôi game trở lên (120 Hz): tích luỹ rồi chạy khi đủ một khung (đều 0/1/0/1)
        acc += expected; runs = Math.floor(acc); acc -= runs;
    } else {
        // mỗi lần vẽ chạy đúng số khung nguyên gần nhất (30 Hz: luôn 2 khung); phần lệch dồn vào acc, chỉ khi lệch
        // đủ một khung mới chạy thêm/bớt đúng 1 khung rồi về 0, tránh kiểu 1 khung rồi 3 khung khi phần lẻ nằm sát mép
        runs = Math.round(expected);
        acc += expected - runs;
        if (acc >= 1) {runs++; acc -= 1;} else if (acc <= -1) {runs--; acc += 1;}
    }
    return Math.max(0, Math.min(4, runs));
};
// ===== gameLoop =====
window.gameLoop = (isLooping) => {
    if (isLooping === false) return isRunning = false;
    if (isLooping === true) {isRunning = true; activeSession = window.currentSessionId; if (window.mainRafId) cancelAnimationFrame(window.mainRafId);}
    if (!isRunning || window.currentSessionId !== activeSession) return window.mainRafId = 0;
    window.mainRafId = requestAnimationFrame(window.gameLoop);
    const targetRuns = window.getAudioSync?.() ?? 1;
    blackboxRaf(performance.now());
    for (let index = 0; index < targetRuns; index++) {
        window.skipRender = (index < targetRuns - 1);
        if (window.Module && Module._retro_run) {const start = performance.now(); Module._retro_run(); blackboxFrame(performance.now() - start);}
        window._runCount = (window._runCount || 0) + 1;
    }
    window.skipRender = false;
};
// ===== syncGame =====
async function syncGame() {
    if (!audioOptimizerContext || audioOptimizerContext.state == 'running') return;
    try {
        if (keepAliveAudio) keepAliveAudio.play().catch(() => { });
        await audioOptimizerContext.suspend().catch(() => { });
        await audioOptimizerContext.resume();
        if (window.totalSamplesSent != undefined) audioStartTime = audioOptimizerContext.currentTime - totalSamplesSent / audioOptimizerContext.sampleRate + 0.04;
        message("#syncing_");
    } catch (error) {setTimeout(syncGame, 500);}
}
// ===== initAudioOptimizer =====
async function initAudioOptimizer(audioCtx) {
    if (!audioCtx || audioOptimizerContext) return; audioOptimizerContext = audioCtx;
    try {
        const destination = audioOptimizerContext.createMediaStreamDestination(), oscillator = audioOptimizerContext.createOscillator(), silentGain = audioOptimizerContext.createGain();
        silentGain.gain.value = 0.001; oscillator.connect(silentGain).connect(destination); oscillator.start();
        keepAliveAudio = new Audio(); keepAliveAudio.srcObject = destination.stream; keepAliveAudio.play();
    } catch (error) { }
    audioOptimizerContext.onstatechange = () => (audioOptimizerContext.state == 'suspended' || audioOptimizerContext.state == 'interrupted') && setTimeout(syncGame, 1000);
}
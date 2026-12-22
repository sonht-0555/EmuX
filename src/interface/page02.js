// ===== Page02 Logic =====
let brightnessValue = 5, swipeStartY = 0, isSwiping = false;
const activePointers = new Map();
// ===== handleButton =====
const handleButton = (pressed, element) => (element?.getAttribute('data')?.split('-').slice(1) || []).forEach(part => pressed ? buttonPress(part) : buttonUnpress(part));
// ===== setPointerState =====
function setPointerState(pointerId, element) {
    const current = activePointers.get(pointerId);
    if (element === current) return;
    if (current) handleButton(false, current);
    if (element) {activePointers.set(pointerId, element); handleButton(true, element);}
    else activePointers.delete(pointerId);
}
// ===== autoPause =====
// Giống hệt kéo màn hình pause lên (invis.onpointermove), dùng khi trang bị ẩn hoặc bị đóng băng. Chỉ khi đang chơi thật: đã nạp
// game xong, chưa ở màn pause; PICO-8 không có màn pause này.
function autoPause() {
    if (!window.isConfig || !gameName || window.gameLoading || !isRunning || isConfig.id === 'pico8' || !page00.hidden) return;
    page00.hidden = false;
    showNotification(" pa", "use.", "", " double tap to resume.");
    pauseGame();
}
function pauseIfFrozen() {
    if (lastRafTime && performance.now() - lastRafTime > 10000) autoPause();
}
// ===== Event Listeners =====
document.addEventListener("DOMContentLoaded", () => {
    document.onpointerdown = event => setPointerState(event.pointerId, event.target.closest('[data]'));
    let lastMove = 0;
    document.onpointermove = event => {
        const now = performance.now();
        if (now - lastMove < 16) return;
        lastMove = now;
        const current = activePointers.get(event.pointerId);
        if (!current) return;
        const target = document.elementFromPoint(event.clientX, event.clientY)?.closest('[data]');
        if (target && target !== current && current.getAttribute('data').split('-')[0] === target.getAttribute('data').split('-')[0]) setPointerState(event.pointerId, target);
    };
    let rect;
    canvas.onpointerdown = event => {
        rect = canvas.getBoundingClientRect();
        const touchX = event.clientX - rect.left, touchY = event.clientY - rect.top;
        click(null, () => {
            if (touchX < rect.width / 2) touchY < rect.height / 2 ? loadState(3) : loadState(2);
            else touchY < rect.height / 2 ? saveState(3) : saveState(2);
        });
        swipeStartY = event.clientY;
        isSwiping = event.clientX > (rect.right - 20);
    };
    canvas.onpointermove = event => {
        if (!isSwiping || !rect) return;
        const distance = Math.abs(swipeStartY - event.clientY);
        if (distance >= 20) {
            brightnessValue = Math.max(0, Math.min(10, brightnessValue + (swipeStartY - event.clientY > 0 ? 1 : -1)));
            dpad.style.opacity = brightnessValue / 10;
            bpad.style.opacity = brightnessValue / 10;
            //message(`#${brightnessValue}0_Brightness`);
            swipeStartY = event.clientY;
        }
    };
    let bottomRect;
    canvasBottom.onpointerdown = canvasBottom.onpointermove = event => {
        if (!Module.isNDS) return;
        if (event.type === "pointerdown" || !bottomRect) bottomRect = canvasBottom.getBoundingClientRect();
        window._pD = 1;
        window._pX = Math.floor((event.clientX - bottomRect.left) / bottomRect.width * 65535 - 32768);
        window._pY = Math.floor((event.clientY - bottomRect.top) / bottomRect.height * 32767);
        event.preventDefault();
    };
    canvasBottom.onpointerup = canvasBottom.onpointercancel = () => {window._pD = 0; isSwiping = false;};
    // switch0 nằm trong page00: chặn lan lên page00, nếu không bấm 2 lần liền sẽ bị hiểu là 'chạm 2 lần để chơi tiếp' khi game còn đang tải
    switch0.onpointerdown = event => {event.stopPropagation(); switchRenderer();};
    ['pointerup', 'pointercancel'].forEach(type => addEventListener(type, event => {setPointerState(event.pointerId, null); isSwiping = false; joy.style.opacity = "0";}));
    joy.onpointerdown = () => joy.style.opacity = "1";
    log.onpointerdown = () => log.style.opacity = log.style.opacity == "1" ? "0" : "1";
    // pointermove bắn liên tục khi ngón tay còn di chuyển: chỉ pause ở lần đầu (màn pause đã hiện thì bỏ qua), tránh lưu state nhiều lần
    invis.onpointermove = () => {if (isConfig.id === 'pico8' || !page00.hidden) return; page00.hidden = false; showNotification(" pa", "use.", "", " double tap to resume."); pauseGame();};
    // Tắt màn / chuyển app / máy đóng băng trang khi đang chơi: bật màn pause y như kéo màn hình pause lên (lưu state, dừng game,
    // dừng tiếng, phiên 'ambient'); chạm 2 lần để chơi tiếp như thường. iOS có thể đóng băng trang trước khi kịp báo 'hidden':
    // khi trang chạy lại mà vòng lặp game đã đứng > 10 giây (lastRafTime, audio.js) thì cũng pause.
    document.addEventListener('visibilitychange', () => document.hidden ? autoPause() : pauseIfFrozen());
    addEventListener('pagehide', () => autoPause());
    addEventListener('pageshow', () => pauseIfFrozen());
    document.addEventListener('resume', () => pauseIfFrozen());
    // màn pause: chạm 2 lần để chơi tiếp, giữ 1 giây để gameBack (khởi động lại sạch rồi vào lại game, main.js)
    page00.onpointerdown = () => {
        // đang tải game thì không 'chơi tiếp' (core chưa nạp game, chạy vòng lặp lúc này làm đứng); giữ 1 giây để gameBack vẫn dùng được khi kẹt
        click(null, async () => {if (window.gameLoading) return; await resumeGame(); await delay(100); page00.hidden = true;});
        clearTimeout(page00.holdTimer);
        page00.holdTimer = setTimeout(gameBack, 1000);
    };
    page00.onpointerup = page00.onpointercancel = page00.onpointerleave = () => clearTimeout(page00.holdTimer);
    menu.onpointerdown = () => click(transGame, toggleTurbo, rebootGame);
    cheats.onpointerdown = () => click(null, setMute, async () => {
        const raw = prompt('Add cheat code', String(local(`cht_${gameName}`) || ''));
        if (raw === null) return;
        await applyCheat(raw);
    });
    title1.onpointerdown = () => title1.textContent = "";
});
// ===== Video System =====
var rendererReady = false, renderFunction = null, frameCount = 0, skippedFrames = 0, scriptName = '';
var cachedWidth = 0, cachedHeight = 0, cachedPitch = 0, cachedBuffer = null, cachedPointer = 0, ndsPointer = 0;
var lookupTable565 = new Uint32Array(65536);
for (let i = 0; i < 65536; i++) {
    lookupTable565[i] = 0xFF000000 | (((i & 0x001F) << 3) << 16) | (((i & 0x07E0) >> 3) << 8) | ((i & 0xF800) >> 8);
}
// ===== video_cb =====
function video_cb(pointer, width, height, pitch) {
    if (!pointer) return 0;
    if (window.skipRender) {
        frameCount++;
        skippedFrames++;
        return 1; 
    }
    if (renderFunction) {
        if (window.Perf) window.Perf.beginGpu();
        const start = performance.now();
        const result = renderFunction(pointer, width, height, pitch);
        blackboxRender(performance.now() - start);
        if (window.Perf) window.Perf.endGpu();
        return result;
    }
    if (rendererReady) return;
    rendererReady = true;
    scriptName = local('render') || 'wgpu';
    blackboxEvent('renderer', scriptName);
    const script = document.createElement('script');
    script.src = `./src/core/video/${scriptName}.js`;
    script.onload = () => {
        renderFunction = window.activeRenderFn;
        renderFunction?.(pointer, width, height, pitch);
    };
    document.body.appendChild(script);
}
// ===== switchRenderer =====
function switchRenderer() {
    const list = ['w2d', 'wgl', 'wgpu', 'wful'], next = list[(list.indexOf(local('render')) + 1) % list.length];
    local('render', next);
    blackboxEvent('switchRenderer', next);
    switch0.textContent = next;
    window._loadDelay = (window._loadDelay || 0) + 1000;
}
let revision = 'EmuX_6.69';
// git add . && git commit --amend --no-edit && git push -f && clear
// git reset --hard b4e3b92 && git push -f && clear
// git add .github/workflows/build-pico.yml && git commit --amend --no-edit && git push -f && clear
var urlsToCache = [
    './',
    './index.html',
    './manifest.json',
    './src/assets/css/main.css',
    './src/assets/img/icon.png',
    './src/assets/img/texture00.png',
    './src/assets/img/texture01.png',
    './src/assets/img/texture02.png',
    './src/assets/img/texture03.png',
    './src/assets/font/04bf.woff',
    './src/assets/font/3x3.ttf',
    './src/assets/font/afacad.ttf',
    './src/utils/zip.js',
    './src/utils/j2w/j2me.js',
    './src/utils/j2w/emux-j2me.js',
    './src/utils/links/cuutruyen.link',
    './src/utils/links/moetruyen.link',
    './src/utils/imgx/client.js',
    './src/utils/imgx/worker.js',
    './src/utils/wsg/wsg.html',
    './src/utils/wsg/style.css',
    './src/utils/wsg/app.js',
    './src/utils/wsg/index.js',
    './src/utils/wsg/klotski.html',
    './src/utils/wsg/shikaku.html',
    './src/utils/wsg/shikaku.js',
    './src/utils/wsg/3x3.ttf',
    './src/utils/wsg/xenospore/index.html',
    './src/utils/wsg/xenospore/Xenospore36.js',
    './src/utils/wsg/xenospore/Xenospore36.worker.js',
    './src/utils/wsg/xenospore/Xenospore36.audio.worklet.js',
    './src/utils/wsg/xenospore/Xenospore.png',
    './src/utils/wsg/xenospore/Xenospore.icon.png',
    './src/core/loader.js',
    './src/core/link.js',
    './src/core/audio.js',
    './src/core/video.js',
    './src/core/pico8.js',
    './src/core/cbz.js',
    './src/core/cbz/zip.js',
    './src/core/cbz/layout.js',
    './src/core/cbz/reader.js',
    './src/core/cbz/trans.js',
    './src/core/cbz/level.js',
    './src/core/cbz/scan.js',
    './src/core/cbz/enhance.js',
    './src/core/video/w2d.js',
    './src/core/video/wgl.js',
    './src/core/video/wgpu.js',
    './src/core/video/wful.js',
    './src/core/gamepad.js',
    './src/core/storage.js',
    './src/core/cloud.js',
    './src/core/main.js',
    './src/interface/global.js',
    './src/interface/page01.js',
    './src/interface/page02.js'
];
self.addEventListener('install', function (event) {
    let current = 0, total = urlsToCache.length;
    event.waitUntil(
        caches.open(revision).then((newCache) => {
            return Promise.all(
                urlsToCache.map(url => newCache.add(url + '?ver=' + revision).then(() => {
                    current++;
                    postMsg({msg: 'progress', current, total});
                }))
            ).then(() => {
                self.skipWaiting();
            });
        })
    );
});
// Core (.zip từ jsDelivr/GitHub raw) để ở cache riêng, không xoá khi đổi revision: trước đây mỗi lần build là mất hết core,
// offline không mở được game. Link jsDelivr theo mã commit (@<sha>) không bao giờ đổi nội dung nên lấy cache trước;
// mỗi core giữ 3 bản mới nhất. Link theo tên nhánh (GitHub raw, jsDelivr @nhánh) có thể đổi nên tải mạng trước,
// mất mạng mới lấy cache. Chỉ cache phản hồi ok.
const coreCache = 'EmuX_cores';
const isCoreUrl = url => /^https:\/\/(cdn\.jsdelivr\.net\/gh|raw\.githubusercontent\.com)\/sonht-0555\/EmuX[@/]/.test(url);
const isPinnedCore = url => /cdn\.jsdelivr\.net\/gh\/sonht-0555\/EmuX@[0-9a-f]{40}[/]/.test(url);
// Dữ liệu nặng của game web (Xenospore .wasm/.pck, 24 MB) để ở cache riêng như core: tải một lần khi chơi lần đầu,
// không mất khi đổi revision. Đổi nội dung thì đổi tên file.
const gameCache = 'EmuX_games';
const isGameData = url => /\/src\/utils\/wsg\/[^?]+\.(wasm|pck)(\?|$)/.test(url);
function putCore(request, response) {
    const name = request.url.split('/').pop();
    return caches.open(coreCache).then(cache => cache.put(request, response).then(() => cache.keys()).then(keys => {
        const same = keys.filter(key => isPinnedCore(key.url) && key.url.split('/').pop() === name);
        return Promise.all(same.slice(0, Math.max(0, same.length - 3)).map(key => cache.delete(key)));
    }));
}
function fetchCore(request) {
    return fetch(request).then(res => {
        if (res.ok) putCore(request, res.clone());
        return res;
    });
}
self.addEventListener('fetch', function (event) {
    const url = event.request.url;
    if (url.includes('api.github.com')) return;
    if (url.includes('/proxy?')) return;
    if (isCoreUrl(url)) {
        event.respondWith(isPinnedCore(url)
            ? caches.match(event.request, {cacheName: coreCache}).then(response => response || fetchCore(event.request))
            : fetchCore(event.request).catch(() => caches.match(event.request, {cacheName: coreCache}).then(response => response || Response.error())));
        return;
    }
    if (isGameData(url)) {
        event.respondWith(caches.match(event.request, {cacheName: gameCache}).then(response => response || fetch(event.request).then(res => {
            if (res.ok) {
                const copy = res.clone();
                // Gói .pck hoặc engine .wasm mới (đổi tên v2 → v3…) thì xoá các file cùng đuôi cũ trong cùng thư mục.
                const dir = url.split('?')[0].replace(/[^/]+$/, '');
                const ext = (url.split('?')[0].match(/\.(pck|wasm)$/) || [])[1];
                caches.open(gameCache).then(cache => cache.put(event.request, copy).then(() => ext && cache.keys().then(keys =>
                    Promise.all(keys.filter(key => key.url.split('?')[0].replace(/[^/]+$/, '') === dir && key.url.split('?')[0].endsWith('.' + ext) && key.url.split('?')[0] !== url.split('?')[0]).map(key => cache.delete(key))))));
            }
            return res;
        })).then(res => addHeaders(res, url)));
        return;
    }
    if (url.match(/\.(zip|bin|pce|img|wasm|png)$/i) || url.match(/(workers\.dev|pico-8\.com|lexaloffle\.com|\/anime4k\/)/)) {
        event.respondWith(
            caches.match(event.request).then(response => {
                return response || fetch(event.request).then(res => {
                    const cacheRes = res.clone();
                    caches.open(revision).then(cache => cache.put(event.request, cacheRes));
                    return res;
                });
            })
        );
        return;
    }
    event.respondWith(
        caches.match(event.request, {ignoreSearch: true}).then(function (response) {
            if (response) return addHeaders(response, event.request.url);
            return fetch(event.request).then(function (res) {
                return addHeaders(res, event.request.url);
            }).catch(function () {
                return new Response("Offline", {status: 503});
            });
        })
    );
});
function addHeaders(response, url) {
    if (!response || response.status === 0 || response.status === 304 || response.type === 'opaque' || !url.startsWith(self.location.origin)) {
        return response;
    }
    const newHeaders = new Headers(response.headers);
    newHeaders.set("Cross-Origin-Embedder-Policy", "require-corp");
    newHeaders.set("Cross-Origin-Opener-Policy", "same-origin");
    newHeaders.set("Cross-Origin-Resource-Policy", "cross-origin");
    return response.blob().then(blob => {
        return new Response(blob, {
            status: response.status,
            statusText: response.statusText,
            headers: newHeaders,
        });
    });
}
self.addEventListener('activate', function (event) {
    var cacheAllowlist = [revision, coreCache, gameCache];
    event.waitUntil(
        Promise.all([
            self.clients.claim(),
            caches.keys().then(function (cacheNames) {
                return Promise.all(
                    cacheNames.map(function (cacheName) {
                        if (cacheAllowlist.indexOf(cacheName) === -1) {
                            return caches.delete(cacheName);
                        }
                    })
                );
            })
        ]).then(() => postMsg({msg: 'done'}))
    );
});
function postMsg(obj) {
    clients.matchAll({includeUncontrolled: true, type: 'window'}).then((arr) => {
        for (const client of arr) {
            client.postMessage(obj);
        }
    });
}

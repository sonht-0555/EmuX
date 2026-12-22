let revision = 'EmuX_6.71';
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
// Core (.zip từ jsDelivr/GitHub raw, theo tên nhánh) để ở cache riêng 'EmuX_cores': luôn lấy trong cache, không hỏi mạng xem có
// bản mới không. Mỗi bản lưu kèm revision lúc tải (header X-EmuX-Revision); revision EmuX đổi (build mới) thì lần mở game kế
// tiếp tải lại core một lần. Tải lại lỗi (mất mạng) thì vẫn dùng bản cũ trong cache nên offline vẫn chạy. Lưu cả 404 (core không có ở nhánh test), lỗi khác không lưu.
const coreCache = 'EmuX_cores';
const isCoreUrl = url => /^https:\/\/(cdn\.jsdelivr\.net\/gh|raw\.githubusercontent\.com)\/sonht-0555\/EmuX[@/]/.test(url);
const isPinnedCore = url => /cdn\.jsdelivr\.net\/gh\/sonht-0555\/EmuX@[0-9a-f]{40}[/]/.test(url);
function coreFromCache(request) {
    return caches.open(coreCache).then(cache => cache.match(request).then(cached => {
        if (cached && cached.headers.get('X-EmuX-Revision') === revision) return cached;
        return fetch(request).then(res => {
            // Nhánh test chỉ có vài core: 404 cũng lưu theo revision, để lần sau không phải hỏi mạng rồi mới về stable
            if (res.status === 404) {
                const headers = new Headers({'X-EmuX-Revision': revision});
                cache.put(request, new Response(null, {status: 404, headers}));
                return new Response(null, {status: 404, headers});
            }
            if (!res.ok) return cached || res;
            return res.blob().then(blob => {
                const headers = new Headers(res.headers);
                headers.set('X-EmuX-Revision', revision);
                const init = {status: res.status, statusText: res.statusText, headers};
                cache.put(request, new Response(blob, init));
                return new Response(blob, init);
            });
        }).catch(() => cached || Response.error());
    }));
}
// Dữ liệu nặng của game web (Xenospore .wasm/.pck, 24 MB) để ở cache riêng như core: tải một lần khi chơi lần đầu,
// không mất khi đổi revision. Đổi nội dung thì đổi tên file.
const gameCache = 'EmuX_games';
const isGameData = url => /\/src\/utils\/wsg\/[^?]+\.(wasm|pck)(\?|$)/.test(url);
self.addEventListener('fetch', function (event) {
    const url = event.request.url;
    if (url.includes('api.github.com')) return;
    if (url.includes('/proxy?')) return;
    if (isCoreUrl(url)) {
        event.respondWith(coreFromCache(event.request));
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
            // bỏ các core tải theo mã commit (@<sha>) của cách cũ, giờ không dùng nữa
            caches.open(coreCache).then(cache => cache.keys().then(keys => Promise.all(keys.filter(key => isPinnedCore(key.url)).map(key => cache.delete(key))))),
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

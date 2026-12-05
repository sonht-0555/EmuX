let revision = 'EmuX_9.83';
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
self.addEventListener('fetch', function (event) {
    const url = event.request.url;
    if (url.includes('api.github.com')) return;
    if (url.includes('/proxy?')) return;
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
    var cacheAllowlist = [revision];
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

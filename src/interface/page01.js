// ===== view (Navigation Manager) =====
let libraryMode = local('library_mode') === 'cbz' ? 'cbz' : 'home';

function view(name) {
    if (name === 'home' || name === 'cbz') {
        libraryMode = name;
        local('library_mode', name);
    }
    const isHome = name === 'home';
    const isCbz = name === 'cbz';
    const isLibrary = isHome || isCbz;
    list.hidden = !isLibrary;
    list01.hidden = name !== 'details';
    list02.hidden = name !== 'settings';
    logo.setAttribute('base', isHome ? 'em' : isCbz ? 'in' : 'ba');
    logo.innerText = isHome ? 'ux' : isCbz ? 'kx' : 'ck';
    if (isLibrary) listGame();
}
// ===== downloadMangaLink =====
let mangaLinkBusy = false;
async function downloadMangaLink() {
    if (mangaLinkBusy) return;
    mangaLinkBusy = true;
    try {
        const choice = prompt("MoeTruyen [1] CuuTruyen [2]", "1");
        if (choice === null) return;
        const selection = choice.trim();
        const source = selection === '1' ? 'moetruyen' : selection === '2' ? 'cuutruyen' : null;
        if (!source) {
            alert("Enter 1 for MoeTruyen or 2 for CuuTruyen.");
            return;
        }
        if (!window.Link?.openLinkFile) throw new Error("Manga download is not ready yet.");
        const response = await fetch(`./src/utils/links/${source}.link`, {cache: 'no-store'});
        if (!response.ok) throw new Error(`Cannot load the manga adapter: HTTP ${response.status}`);
        const code = await response.text();
        await window.Link.openLinkFile(new File([code], `${source}.link`, {type: 'text/plain'}));
    } catch (error) {
        console.error('Download manga:', error);
        await message(error.message || "Cannot open the manga source.", 4000);
    } finally {
        mangaLinkBusy = false;
    }
}
// ===== showFileGroups =====
async function showFileGroups(gameName) {
    const isCbzMode = libraryMode === 'cbz';
    const stores = isCbzMode ? ["games"] : ["saves", "states", "games"];
    const results = await Promise.all(stores.map(type => listStore(type)));
    const fileGroups = stores.map((store, index) => ({
        store,
        title: isCbzMode ? 'books' : store,
        files: results[index].filter(file => isCbzMode
            ? file.toLowerCase() === `${gameName}.cbz`.toLowerCase()
            : file === gameName || file.startsWith(gameName + ".")),
    }));
    list01.innerHTML = fileGroups.map(group => group.files.length ? group.files.map(file => `<file data="${group.store}"><name>${file}</name><down></down><dele></dele></file>`).join('') + `<titl>${group.title}.</titl>` : '').join('');
    list01.querySelectorAll('down').forEach(button => button.onclick = async () => {
        const name = button.parentElement.querySelector('name').textContent;
        if (confirm(`Download this file? ${name}`)) {await downloadFromStore(name); showFileGroups(gameName);}
    });
    list01.querySelectorAll('name').forEach(button => button.onclick = async () => {
        const oldName = button.parentElement.querySelector('name').textContent;
        const newName = prompt("Rename this file", oldName);
        if (newName && newName !== oldName && await renameFromStore(oldName, newName)) {
            showFileGroups(newName.substring(0, newName.lastIndexOf('.')) || newName);
        }
    });
    list01.querySelectorAll('dele').forEach(button => button.onclick = async () => {
        const name = button.parentElement.querySelector('name').textContent;
        if (confirm(`Delete this file? ${name}`)) {await deleteFromStore(name); showFileGroups(gameName);}
    });
}
// listStore returns files in the order they were added, oldest first.
function groupCbzVersions(files) {
    const groups = new Map();
    for (const file of files) {
        const match = /^(.*)'(\d+(?:[~.]\d+)?)[.]cbz$/i.exec(file);
        const key = match ? 'series:' + match[1].toLowerCase() : 'file:' + file;
        // A series keeps the position of its first added file.
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(file);
    }
    // Within a series, the highest number leads and the rest follow in ascending order.
    const number = file => Number(/'(\d+(?:[~.]\d+)?)[.]cbz$/i.exec(file)?.[1].replace('~', '.'));
    return [...groups.values()].map(versions => {
        const files = versions.length > 1 ? [...versions].sort((a, b) => number(a) - number(b)) : versions;
        return { latest: files[files.length - 1], files };
    });
}
// ===== groupGameFolders =====
// Game đặt tên kiểu G1"abc.gba, G1"acd.gbc được gom vào một dòng G01_Games; nhóm giữ vị trí của game thêm vào đầu tiên.
const GAME_GROUP = /^G(\d+)"(.+)$/i;
function groupGameFolders(files) {
    const groups = new Map();
    for (const file of files) {
        const match = GAME_GROUP.exec(file);
        const key = match ? 'group:' + Number(match[1]) : 'file:' + file;
        if (!groups.has(key)) groups.set(key, {number: match ? Number(match[1]) : null, files: []});
        groups.get(key).files.push(file);
    }
    return [...groups.values()];
}
// ===== listGame =====
async function listGame() {
    const isCbzMode = libraryMode === 'cbz';
    const matchesMode = path => path.toLowerCase().endsWith('.cbz') === isCbzMode;
    const localGames = (await listStore('games')).filter(matchesMode);
    list.innerHTML = isCbzMode ? '' : `
        <rom class="info" style="flex-shrink:0; padding: 17px;">
            <input id="romsearch" placeholder="find games_" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false">
        </rom>
    `;

    const render = (searchQuery) => {
        const query = searchQuery.toLowerCase().trim();
        const maxItems = Math.floor((list.clientHeight - 80) / 40);
        const items = query ? storeList
            .filter(item => matchesMode(item.path) && item.path.toLowerCase().includes(query))
            .sort((a, b) => {
                const pathA = a.path.toLowerCase(), pathB = b.path.toLowerCase();
                const indexA = pathA.indexOf(query), indexB = pathB.indexOf(query);
                if (indexA !== indexB) return indexA - indexB;
                return pathA.length - pathB.length;
            })
            .slice(0, maxItems) : localGames;

        const supportedExtensions = window.CORE_CONFIG?.flatMap(config => config.ext?.split(',').map(ext => ext.trim())).sort((a, b) => b.length - a.length) || [];

        while (list.children.length > (isCbzMode ? 0 : 1)) list.removeChild(list.lastChild);

        const escape = value => String(value).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        const renderRom = (item, reveal = null, version = null, member = null) => {
            const isLocal = typeof item === 'string', path = isLocal ? item : item.path;
            const fileExtension = supportedExtensions.find(extension => path.toLowerCase().endsWith(extension.toLowerCase())) || ('.' + path.split('.').pop().toLowerCase());
            const fileName = path.split('/').pop();
            const displayName = fileName.toLowerCase().endsWith(fileExtension.toLowerCase()) ? fileName.slice(0, -fileExtension.length) : (fileName.lastIndexOf('.') > 0 ? fileName.substring(0, fileName.lastIndexOf('.')) : fileName);
            const coreConfiguration = window.CORE_CONFIG?.find(config => config.ext?.split(',').map(ext => ext.trim()).includes(fileExtension));
            const gameTag = isLocal ? (local('tags_' + path) || coreConfiguration?.tag || fileExtension.slice(1)).slice(0, 4) : path.split('/')[0].slice(0, 4);
            const attrs = reveal ? ` data-reveal="${reveal}"` : version ? ` data-version="${version}" hidden` : member ? ` data-member="${member}" data-base="${escape(displayName)}" hidden` : '';
            // game trong nhóm (G1"abc.gba) chỉ hiện "abc"; data-base giữ tên thật cho màn chi tiết
            const shownName = member ? displayName.replace(GAME_GROUP, '$2') : displayName;
            return `<rom data-${isLocal ? 'full' : 'url'}="${escape(isLocal ? path : rawContentBase + encodeURIComponent(path))}"${attrs}><name>${escape(shownName)}</name><tag>_${escape(gameTag)}</tag><dot></dot></rom>`;
        };
        const rows = isCbzMode && !query ? groupCbzVersions(items).map((group, index) => {
            if (group.files.length === 1) return renderRom(group.latest);
            const id = `cbz-group-${index}`;
            // list is rotated 180deg: the latest stays at the bottom, older versions read ascending above it.
            return renderRom(group.latest, id)
                + group.files.filter(file => file !== group.latest).reverse().map(file => renderRom(file, null, id)).join('');
        }).join('') : !isCbzMode && !query ? groupGameFolders(items).map(group => {
            if (group.number === null) return renderRom(group.files[0]);
            const id = `game-group-${group.number}`;
            // bấm dòng nhóm thì dòng nhóm biến mất và các game trong nhóm hiện ra đúng chỗ đó
            return `<rom data-group="${id}"><name>G${String(group.number).padStart(2, '0')}</name><tag>_Games</tag></rom>`
                + group.files.map(file => renderRom(file, null, null, id)).join('');
        }).join('') : items.map(item => renderRom(item)).join('');
        // các game giải đố gom vào một dòng nhóm Puzzle (cùng cơ chế nhóm G01), bấm vào mới hiện từng game
        const puzzles = [['Klotski', './src/utils/wsg/klotski.html'], ['Shikaku', './src/utils/wsg/shikaku.html'], ['Xenospore', './src/utils/wsg/xenospore/index.html']];
        const puzzleRows = `<rom data-group="puzzle-group"><name>Puzzle</name><tag>_Games</tag></rom>`
            + puzzles.map(([name, link]) => `<rom data-link="${link}" data-member="puzzle-group" hidden><name>${name}</name><tag>_game</tag></rom>`).join('');
        const html = (isCbzMode ? `<rom data-action="download-manga"><name>MoeCuu</name><tag>_link</tag></rom>` : puzzleRows) + rows;

        list.insertAdjacentHTML('beforeend', html);

        Array.from(list.children).slice(isCbzMode ? 0 : 1).forEach(romElement => {
            const link = romElement.getAttribute('data-link'), fullName = romElement.getAttribute('data-full'), url = romElement.getAttribute('data-url'), displayName = romElement.querySelector('name').textContent;
            const group = romElement.getAttribute('data-group');
            if (group) {
                romElement.onclick = () => {
                    list.querySelectorAll(`rom[data-member="${group}"]`).forEach(row => row.hidden = false);
                    romElement.hidden = true;
                };
            } else if (romElement.getAttribute('data-action') === 'download-manga') {
                romElement.onclick = downloadMangaLink;
            } else if (link) {
                romElement.onclick = () => window.location.href = link;
            } else if (fullName) {
                romElement.querySelectorAll('name, tag').forEach(element => element.onclick = () => loadGame(fullName));
                romElement.querySelector('dot').onclick = () => {
                    // Lần đầu bấm dot của bản mới nhất thì hiện các bản cũ, lần sau mới vào tuỳ chọn.
                    const reveal = romElement.getAttribute('data-reveal');
                    if (reveal) {
                        list.querySelectorAll(`rom[data-version="${reveal}"]`).forEach(row => row.hidden = false);
                        romElement.removeAttribute('data-reveal');
                        return;
                    }
                    showFileGroups(romElement.getAttribute('data-base') || displayName); view('details');
                };
            } else romElement.onclick = async () => {
                const pathParts = decodeURIComponent(url).split('/');
                const fileName = pathParts[pathParts.length - 1];
                if (!confirm(`Download [${fileName}] and start?`)) return;
                try {
                    const response = await fetch(url);
                    if (!response.ok) throw new Error();
                    const data = await response.arrayBuffer();
                    await emuxDB(data, fileName);
                    loadGame(fileName);
                } catch (e) {
                    alert("Error: Cannot connect to Store!");
                }
            };
        });
    };
    const searchInput = document.getElementById('romsearch');
    if (searchInput) {
        searchInput.onfocus = () => list.classList.add('searching');
        searchInput.onblur = () => list.classList.remove('searching');
        searchInput.oninput = event => {
            const query = event.target.value.trim();
            if (query) {
                logo.setAttribute('base', 'ba');
                logo.innerText = 'ck';
            } else {
                logo.setAttribute('base', 'em');
                logo.innerText = 'ux';
            }
            render(event.target.value);
        };
    }
    render("");
}
// ===== verticalSetting =====
async function verticalSetting(values) {
    const list = Array.isArray(values) ? values : [80, 160, 0];
    if (current >= list.length) current = 0;
    page02.style.paddingTop = `calc(env(safe-area-inset-top) + ${list[current]}px)`;
    list.forEach((value, index) => {
        const el = document.getElementById(`k${value}`);
        if (el) el.style.stroke = index === current ? "var(--profile-base)" : "var(--profile-3)";
    });
    local('vertical', current);
    current = (current + 1) % list.length;
}
// ===== optionState & optionStyle =====
const optionState = {};
const clearOptionMarks = selector => {
    document.querySelectorAll(selector).forEach(el => {
        el.textContent = el.textContent.trim().replace(/_$/, '');
    });
};
const optionStyle = (selector, value, group = 'default') => {
    const next = (value || '').toLowerCase();
    const prev = optionState[group];
    document.querySelectorAll(selector).forEach(el => {
        const text = el.textContent.trim().replace(/_$/, '');
        const key = text.toLowerCase();
        if (key !== prev && key !== next) return;
        el.textContent = key === next ? text + '_' : text;
    });
    optionState[group] = next;
};
// ===== optionClick =====
const optionClick = text => ({
    'Cloud': () => {const api = prompt("Enter API key"); local('gemini_key', api);},
    'Restore': () => cloudRestore(),
    'Backup': () => cloudBackup(),
    'Lated': () => {local('core_repo', 'lated'); optionStyle('opti', 'lated', 'repo');},
    'Stable': () => {local('core_repo', 'stable'); optionStyle('opti', 'stable', 'repo');},
    'Test': () => {local('core_repo', 'test'); optionStyle('opti', 'test', 'repo');},
    // shader chỉ có ở bộ vẽ wful, nên chọn shader thì chuyển luôn sang wful; có hiệu lực từ lần mở game sau
    'CRT': () => {local('shader', 'crt'); local('render', 'wful'); switch0.textContent = 'wful'; optionStyle('opti', 'crt', 'shader');},
    'Royale': () => {local('shader', 'royale'); local('render', 'wful'); switch0.textContent = 'wful'; optionStyle('opti', 'royale', 'shader');},
    'Xeno': () => {local('shader', 'xeno'); local('render', 'wful'); switch0.textContent = 'wful'; optionStyle('opti', 'xeno', 'shader');},
    'Sync': () => {local('core_audio', 'sync'); optionStyle('opti', 'sync', 'audio');},
    'Async': () => {local('core_audio', 'async'); optionStyle('opti', 'async', 'audio');},
    'Mute': () => {setMute(); optionStyle('opti', 'mute', 'audio');},
    'Add Oklch...': () => {
        const defaultTheme = 'oklch(0.7649 0.0494 76.31)', theme = prompt("Enter Oklch", local('core_theme') || defaultTheme);
        if (theme !== null) {
            const finalTheme = theme.trim() || defaultTheme;
            local('core_theme', finalTheme);
            document.documentElement.style.setProperty('--profile-base', finalTheme);
        }
    },
}[text]?.());
// ===== Event Listeners =====
document.addEventListener("DOMContentLoaded", () => {
    if ('serviceWorker' in navigator) {
        window.addEventListener('load', () => navigator.serviceWorker.register('./sw.js').then(registration => registration.active && !navigator.serviceWorker.controller && location.reload()));
        navigator.serviceWorker.addEventListener('message', event => {
            if (event.data.msg === "progress") {
                showNotification(" Up", "date.", "", ` Please wait in...|${event.data.current}.${event.data.total}|`);
            } else if (event.data.msg === "done") {
                setTimeout(() => location.reload(), 2000);
            }
        });
    }
    fetch('./sw.js').then(r => r.text()).then(t => ver.textContent = t.match(/revision = '(.*?)'/)[1]);
    switch0.textContent = local('render') || 'WGPU';
    setTimeout(() => {
        view(libraryMode); verticalSetting(); initStore();
        clearOptionMarks('opti');
        optionStyle('opti', local('core_repo') || 'lated', 'repo');
        if (local('shader') === 'guest') local('shader', 'xeno');   // Guest đã được thay bằng Xeno
        optionStyle('opti', local('shader') || 'crt', 'shader');
        const audioMode = (local('core_audio') || 'sync');
        optionStyle('opti', audioMode.endsWith('_mute') ? 'mute' : audioMode, 'audio');
    }, 2000);
    // gameBack: vào lại game ngay, không chờ 2 giây dựng màn chính (chạy sau các handler DOMContentLoaded khác)
    setTimeout(resumeGameBack, 0);
    romInput.onchange = event => inputGame(event);
    logo.onpointerdown = () => click(() => view(libraryMode),
        () => {
            view(libraryMode === 'cbz' ? 'home' : 'cbz');
        });
    vertical.onpointerdown = () => verticalSetting();
    setting.onpointerdown = () => view(list02.hidden ? 'settings' : 'home');
    document.querySelectorAll('opti').forEach(element => element.onclick = () => optionClick(element.textContent.trim()));
});

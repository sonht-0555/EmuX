// j2me.js: runs a .j2w game (tools/j2me2web.py) in the browser. One file, no dependencies.
//
//   const game = await J2ME.load(fileOrUrlOrBytes, canvas, { onExit, storage, audioContext });
//   game.start();                         // in a user gesture (audio)
//   game.key(J2ME.KEY.FIRE, true);        // phone keys: press / release
//   game.pause(); game.resume(); game.setVolume(0..1);
//   game.exportSave() -> string; game.importSave(string)   // the record stores (the game's own saves)
//   game.destroy();
//
// The game: manifest.json (name, screen, properties, images, songs), game.js (TeaVM: the game's classes + the MIDP
// runtime, calls window.J2MEHost), res/ (resources with PNGs: decoded here before the game starts, the runtime finds
// them by the hash of their bytes), music/ (the game's MIDI songs pre-rendered, found by the hash of the MIDI bytes).
// One game runs at a time (window.J2MEHost is the running one).
'use strict';

(function (global) {
  const KEY = {
    UP: -1, DOWN: -2, LEFT: -3, RIGHT: -4, FIRE: -5, SOFT_LEFT: -6, SOFT_RIGHT: -7, CLEAR: -8,
    NUM0: 48, NUM1: 49, NUM2: 50, NUM3: 51, NUM4: 52, NUM5: 53, NUM6: 54, NUM7: 55, NUM8: 56, NUM9: 57,
    STAR: 42, POUND: 35,
  };

  // ---- zip (stored or deflated entries; the central directory)

  async function inflate(bytes) {
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  async function unzip(data) {
    const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
    let end = data.length - 22;
    while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
    if (end < 0) throw new Error('not a .j2w (zip) file');
    const count = view.getUint16(end + 10, true);
    let p = view.getUint32(end + 16, true);
    const files = new Map();
    const pending = [];
    const decoder = new TextDecoder();
    for (let i = 0; i < count; i++) {
      if (view.getUint32(p, true) !== 0x02014b50) throw new Error('bad zip directory');
      const method = view.getUint16(p + 10, true);
      const size = view.getUint32(p + 20, true);
      const nameLength = view.getUint16(p + 28, true);
      const extra = view.getUint16(p + 30, true);
      const comment = view.getUint16(p + 32, true);
      const local = view.getUint32(p + 42, true);
      const name = decoder.decode(data.subarray(p + 46, p + 46 + nameLength));
      p += 46 + nameLength + extra + comment;
      const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
      const raw = data.subarray(start, start + size);
      if (method === 0) files.set(name, raw);
      else if (method === 8) pending.push(inflate(raw).then(b => files.set(name, b)));
      else throw new Error('unsupported zip method ' + method + ' (' + name + ')');
    }
    await Promise.all(pending);
    return files;
  }

  // ---- images

  function fnv(bytes, from, to) {
    let h = 0x811C9DC5;
    for (let i = from; i < to; i++) {
      h ^= bytes[i];
      h = Math.imul(h, 0x01000193);
    }
    return (h >>> 0).toString(16) + ':' + (to - from);
  }

  function pngEnd(bytes, from, to) {
    for (let i = from + 8; i + 8 <= to; i++) {
      if (bytes[i] === 0x49 && bytes[i + 1] === 0x45 && bytes[i + 2] === 0x4E && bytes[i + 3] === 0x44) return i + 8;
    }
    return to;
  }

  async function decodePng(bytes) {
    const bitmap = await createImageBitmap(new Blob([bytes], {type: 'image/png'}),
      {premultiplyAlpha: 'none', colorSpaceConversion: 'none'});
    const c = document.createElement('canvas');
    c.width = bitmap.width;
    c.height = bitmap.height;
    const g = c.getContext('2d', {willReadFrequently: true});
    g.drawImage(bitmap, 0, 0);
    const rgba = g.getImageData(0, 0, c.width, c.height).data;
    const argb = new Int32Array(c.width * c.height);
    for (let i = 0, p = 0; i < argb.length; i++, p += 4) {
      argb[i] = (rgba[p + 3] << 24) | (rgba[p] << 16) | (rgba[p + 1] << 8) | rgba[p + 2];
    }
    return {w: c.width, h: c.height, argb};
  }

  /** Every PNG in the files (whole files or packed in data files), keyed like the runtime (web.Host.hash). */
  async function decodeImages(files, names, progress) {
    const images = new Map();
    const jobs = [];
    for (const name of names) {
      const bytes = files.get(name);
      if (!bytes) continue;
      for (let i = 0; i + 8 <= bytes.length; i++) {
        if (bytes[i] === 0x89 && bytes[i + 1] === 0x50 && bytes[i + 2] === 0x4E && bytes[i + 3] === 0x47 &&
          bytes[i + 4] === 0x0D && bytes[i + 5] === 0x0A) {
          const end = pngEnd(bytes, i, bytes.length);
          const key = fnv(bytes, i, end);
          if (!images.has(key)) {
            images.set(key, null);
            jobs.push(decodePng(bytes.subarray(i, end)).then(img => images.set(key, img), () => images.delete(key)));
          }
          i = end - 1;
        }
      }
    }
    let done = 0;
    await Promise.all(jobs.map(j => j.then(() => progress?.(++done / jobs.length))));
    return images;
  }

  // ---- music: songs hold the song plus a little of its own start; a looping song plays [loopStart, loopStart +
  // length] over and over (seamless whatever delay the decoder adds at the start)

  class Music {
    constructor(files, info, context) {
      this.files = files;
      this.info = info;
      this.ctx = context || null;
      this.gain = null;
      this.level = 1;
      this.master = 1;
      this.buffers = new Map();
      this.current = null;
      this.want = {song: -1, loops: 0};
      this.keys = new Map(info.songs.map((s, i) => [s.key, i]));
    }
    unlock() {
      if (!this.ctx) {
        const AC = global.AudioContext || global.webkitAudioContext;
        if (!AC) return;
        this.ctx = new AC();
      }
      if (!this.gain) {
        this.gain = this.ctx.createGain();
        this.gain.connect(this.ctx.destination);
        this.applyVolume();
      }
      if (this.ctx.state === 'suspended') this.ctx.resume?.();
      if (!this.current) this.start();  // never restart a song already playing (keys call unlock)
    }
    load(song) {
      if (!this.buffers.has(song)) {
        const bytes = this.files.get(this.info.songs[song].file);
        this.buffers.set(song, this.ctx.decodeAudioData(bytes.slice().buffer));
      }
      return this.buffers.get(song);
    }
    stopCurrent() {
      if (!this.current) return;
      const {source, fade} = this.current;
      fade.gain.setTargetAtTime(0, this.ctx.currentTime, 0.08);
      source.stop(this.ctx.currentTime + 0.4);
      this.current = null;
    }
    async start() {
      const {song, loops} = this.want;
      if (!this.ctx || !this.gain) return;
      this.stopCurrent();
      if (song < 0) return;
      let buffer;
      try {buffer = await this.load(song);} catch (e) {return;}
      if (this.want.song !== song || this.want.loops !== loops || this.current) return;
      const source = this.ctx.createBufferSource();
      source.buffer = buffer;
      const fade = this.ctx.createGain();
      source.connect(fade).connect(this.gain);
      const length = this.info.songs[song].length;
      if (loops < 0 || loops > 1) {
        source.loop = true;
        source.loopStart = this.info.loopStart;
        source.loopEnd = this.info.loopStart + length;
        source.start();
        if (loops > 1) source.stop(this.ctx.currentTime + this.info.loopStart + length * loops);
      } else {
        source.start(0, 0, length + 0.05);
      }
      this.current = {source, fade};
    }
    play(key, loops) {
      const song = this.keys.get(key);
      if (song === undefined) return;
      clearTimeout(this.stopTimer);
      this.stopTimer = 0;
      // games stop their player and start a new one on the same song when a screen closes: a looping song that is
      // already playing goes on instead of starting over (no cut, no click)
      if (this.current && this.want.song === song && this.want.loops === loops && (loops < 0 || loops > 1)) return;
      this.want = {song, loops};
      this.current && this.stopCurrent();
      this.start();
    }
    stop() {
      if (this.stopTimer) return;
      this.stopTimer = setTimeout(() => this.stopNow(), 150);   // a play() of the same song in time cancels it
    }
    stopNow() {
      clearTimeout(this.stopTimer);
      this.stopTimer = 0;
      this.want = {song: -1, loops: 0};
      this.stopCurrent();
    }
    applyVolume() {
      if (this.gain) this.gain.gain.value = this.level * this.master;
    }
    setGameVolume(level) {this.level = level; this.applyVolume();}
    setVolume(level) {this.master = level; this.applyVolume();}
    suspend() {this.ctx?.suspend?.();}
    resume() {if (this.ctx && this.ctx.state === 'suspended') this.ctx.resume?.();}
    close() {this.stopNow();}
  }

  // ---- storage: record stores as text (default: localStorage "j2w:<game id>:<store>")

  function localStorage(prefix) {
    const ls = (() => {try {return global.localStorage;} catch (e) {return null;} })();
    const memory = new Map();
    return {
      get(name) {
        try {const v = ls?.getItem(prefix + name); if (v !== null && v !== undefined) return v;} catch (e) { }
        return memory.has(name) ? memory.get(name) : null;
      },
      set(name, value) {
        if (value === null) memory.delete(name); else memory.set(name, value);
        try {if (value === null) ls?.removeItem(prefix + name); else ls?.setItem(prefix + name, value);} catch (e) { }
      },
      names() {
        const out = new Set(memory.keys());
        try {
          for (let i = 0; ls && i < ls.length; i++) {
            const k = ls.key(i);
            if (k.startsWith(prefix)) out.add(k.slice(prefix.length));
          }
        } catch (e) { }
        return [...out];
      },
    };
  }

  // ---- a game

  class Game {
    constructor(files, manifest, canvas, options) {
      this.files = files;
      this.manifest = manifest;
      this.width = manifest.width;
      this.height = manifest.height;
      this.canvas = canvas;
      this.options = options;
      this.storage = options.storage || localStorage('j2w:' + manifest.id + ':');
      this.music = new Music(files, manifest.music || {loopStart: 1, songs: []}, options.audioContext);
      this.images = null;
      this.keyHandler = null;
      this.started = false;
      this.paused = false;
      this.destroyed = false;
      this.waiting = [];
      this.held = new Set();
      canvas.width = this.width;
      canvas.height = this.height;
      this.ctx = canvas.getContext('2d');
      if (!this.ctx) throw new Error('J2ME: the canvas already has another context (WebGL?): give it a fresh canvas');
      this.frameImage = this.ctx.createImageData(this.width, this.height);
    }

    async preload(progress) {
      this.images = await decodeImages(this.files, this.manifest.images, progress);
    }

    /** The object game.js calls (web.Host in the runtime). */
    host() {
      const game = this;
      const m = this.manifest;
      return {
        width: m.width,
        height: m.height,
        properties: Object.assign({}, m.properties, game.options.properties || {}),
        attributes: m.attributes || {},
        setKeyHandler(handler) {game.keyHandler = handler;},
        present(pixels, width, height) {
          if (game.destroyed) return;
          const out = game.frameImage.data;
          for (let i = 0, p = 0; i < width * height; i++, p += 4) {
            const c = pixels[i];
            out[p] = (c >> 16) & 255;
            out[p + 1] = (c >> 8) & 255;
            out[p + 2] = c & 255;
            out[p + 3] = 255;
          }
          game.ctx.putImageData(game.frameImage, 0, 0);
          game.options.onFrame?.();
        },
        frame(callback) {
          if (game.destroyed) return;
          if (game.paused) game.waiting.push(callback);
          else (game.options.requestFrame || requestAnimationFrame)(callback);
        },
        imageWidth(key) {
          const img = game.images.get(key);
          if (!img) console.error('J2ME: image not decoded ' + key);
          return img?.w ?? 0;
        },
        imageHeight(key) {return game.images.get(key)?.h ?? 0;},
        imagePixels(key, target) {const img = game.images.get(key); if (img) target.set(img.argb);},
        storeGet(name) {return game.storage.get(name);},
        storeSet(name, value) {game.storage.set(name, value); game.options.onSave?.(name);},
        storeNames() {return game.storage.names();},
        musicStart(key, loops) {game.music.play(key, loops);},
        musicStop() {game.music.stop();},
        musicVolume(level) {game.music.setGameVolume(level / 100);},
        vibrate(ms) {if (ms > 0) navigator.vibrate?.(Math.min(ms, 1000));},
        exit() {game.music.stopNow(); game.options.onExit?.();},
      };
    }

    /** Runs the game (call it in a user gesture: it unlocks the audio). */
    start() {
      if (this.started) return;
      this.started = true;
      this.music.unlock();
      global.J2MEHost = this.host();
      const exports = {};
      new Function('exports', 'define', new TextDecoder().decode(this.files.get('game.js')))(exports, undefined);
      exports.main([]);
    }

    key(code, down) {
      if (!this.started || this.destroyed) return;
      if (down) {
        if (this.held.has(code)) return;
        this.held.add(code);
      } else {
        if (!this.held.has(code)) return;
        this.held.delete(code);
      }
      this.music.unlock();
      this.keyHandler?.(code, down);
    }

    releaseKeys() {for (const code of [...this.held]) this.key(code, false);}

    pause() {
      if (this.paused) return;
      this.releaseKeys();
      this.paused = true;
      this.music.suspend();
    }

    resume() {
      if (!this.paused) return;
      this.paused = false;
      this.music.resume();
      const waiting = this.waiting.splice(0);
      for (const callback of waiting) (this.options.requestFrame || requestAnimationFrame)(callback);
    }

    setVolume(level) {this.music.setVolume(level);}

    /** The record stores (the game's own saves) as one string: {"store": "records" ...}. */
    exportSave() {
      const out = {};
      for (const name of this.storage.names()) out[name] = this.storage.get(name);
      return JSON.stringify(out);
    }

    /** Replaces the record stores (takes effect when the game next reads them: usually a restart). */
    importSave(text) {
      const data = JSON.parse(text);
      for (const name of this.storage.names()) this.storage.set(name, null);
      for (const [name, value] of Object.entries(data)) this.storage.set(name, value);
    }

    destroy() {
      this.destroyed = true;
      this.music.close();
      this.waiting = [];
      if (global.J2MEHost && this.started) global.J2MEHost = null;
    }
  }

  async function readSource(source) {
    if (source instanceof Uint8Array) return source;
    if (source instanceof ArrayBuffer) return new Uint8Array(source);
    if (typeof Blob !== 'undefined' && source instanceof Blob) return new Uint8Array(await source.arrayBuffer());
    if (typeof source === 'string' || source instanceof URL) {
      const response = await fetch(source);
      if (!response.ok) throw new Error('cannot load ' + source + ': ' + response.status);
      return new Uint8Array(await response.arrayBuffer());
    }
    throw new Error('J2ME.load: a URL, File / Blob, ArrayBuffer or Uint8Array');
  }

  /**
   * Loads a .j2w and decodes its images; the game starts with game.start().
   * options: onProgress(0..1), onExit(), onSave(store), onFrame(), storage {get, set, names}, audioContext,
   * properties (system properties over the manifest's, e.g. {'microedition.locale': 'vi-VN'}),
   * requestFrame(callback) (the host's frame clock; default requestAnimationFrame).
   */
  async function load(source, canvas, options = {}) {
    const files = await unzip(await readSource(source));
    const manifest = JSON.parse(new TextDecoder().decode(files.get('manifest.json')));
    if (!files.has('game.js')) throw new Error('not a .j2w: no game.js');
    const game = new Game(files, manifest, canvas, options);
    await game.preload(options.onProgress);
    return game;
  }

  /** The manifest alone (name, screen, icon bytes): for a game list. */
  async function info(source) {
    const files = await unzip(await readSource(source));
    const manifest = JSON.parse(new TextDecoder().decode(files.get('manifest.json')));
    return {manifest, icon: manifest.icon ? files.get(manifest.icon) : null};
  }

  global.J2ME = {load, info, KEY, version: 1};
})(typeof window !== 'undefined' ? window : globalThis);

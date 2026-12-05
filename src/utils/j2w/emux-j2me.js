// emux-j2me.js: reference bridge between EmuX and a .j2w game (J2ME, built by j2me2web). Load j2me.js first.
//
// Uses EmuX globals (src/core/gamepad.js, main.js, storage.js, interface/global.js): pollPads, touchMask, padMask,
// keyMask, updateButtons, gameView, timer, emuxDB, audioContext, gameName. Adapt names if they change.
//
// Wiring in EmuX: CORE_CONFIG 'j2me' (src/core/loader.js, holds the button labels), initCore -> openJ2w (src/core/main.js,
// loads src/utils/j2w/j2me.js then this file on the first .j2w), pauseGame / resumeGame -> j2mePause / j2meResume.
'use strict';

// EmuX buttons (libretro joypad ids) -> phone keys. A = select/fire, B = right soft key (back / items),
// Start = left soft key (menu), X = 0 (maps), Y = *, L / R = 1 / 3, Select = #.
const J2ME_PHONE_KEYS = {
  4: J2ME.KEY.UP, 5: J2ME.KEY.DOWN, 6: J2ME.KEY.LEFT, 7: J2ME.KEY.RIGHT,
  8: J2ME.KEY.FIRE, 0: J2ME.KEY.SOFT_RIGHT, 3: J2ME.KEY.SOFT_LEFT, 9: J2ME.KEY.NUM0,
  1: J2ME.KEY.STAR, 10: J2ME.KEY.NUM1, 11: J2ME.KEY.NUM3, 2: J2ME.KEY.POUND,
};

window.j2meGame = null;

/** Runs a .j2w (raw: its bytes). Like pico8(): returns the game name. */
async function j2me(config, romName, raw) {
  const canvas = document.getElementById('canvas');
  // the game's own saves (record stores), kept as one JSON text in EmuX's DB like a .sav
  const saveName = `${romName}.sav`;
  const stores = new Map();
  try {
    const saved = await emuxDB(saveName);
    if (saved) for (const [k, v] of Object.entries(JSON.parse(new TextDecoder().decode(saved)))) stores.set(k, v);
  } catch (e) { /* no save yet */ }
  let writeTimer = 0;
  const storage = {
    get: name => stores.has(name) ? stores.get(name) : null,
    set: (name, value) => {
      if (value === null) stores.delete(name); else stores.set(name, value);
      clearTimeout(writeTimer);         // the game writes a store record by record: one DB write after
      writeTimer = setTimeout(() => {
        emuxDB(new TextEncoder().encode(JSON.stringify(Object.fromEntries(stores))), saveName);
      }, 300);
    },
    names: () => [...stores.keys()],
  };

  const game = await J2ME.load(raw, canvas, {
    storage,
    audioContext: window.audioContext || undefined,   // share EmuX's (already unlocked on iOS)
    onExit: () => { window.j2meGame = null; },
  });
  window.j2meGame = game;
  updateButtons(config.btns);
  await gameView(romName);              // canvas.width / height are the phone's screen (game.width x height)
  game.start();                         // initCore runs from a tap: audio may start
  await timer(true);

  // input: EmuX's masks (touch, gamepad, keyboard), polled every frame, changes -> phone key presses / releases
  let previous = 0;
  const poll = () => {
    if (window.j2meGame !== game) return;
    pollPads();
    const mask = touchMask | padMask | keyMask;
    const changed = mask ^ previous;
    if (changed) {
      for (let id = 0; id < 16; id++) {
        if ((changed >> id) & 1 && J2ME_PHONE_KEYS[id] !== undefined) {
          game.key(J2ME_PHONE_KEYS[id], ((mask >> id) & 1) === 1);
        }
      }
      previous = mask;
    }
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);
  return (gameName = romName);
}

// pause / resume from EmuX's menu (main.js pauseGame / resumeGame)
function j2mePause() { window.j2meGame?.pause(); }
function j2meResume() { window.j2meGame?.resume(); }
function j2meUnload() { window.j2meGame?.destroy(); window.j2meGame = null; }

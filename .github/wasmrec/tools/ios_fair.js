(function () {
  window.__f = 'warming';
  loadState(5);
  setTimeout(function () {
    loadState(5);
    setTimeout(function () {
      const orig = Module._retro_run, t = [];
      Module._retro_run = function () { const a = performance.now(); orig(); t.push(performance.now() - a); };
      window.__f = 'measuring';
      setTimeout(function () {
        Module._retro_run = orig;
        const s = t.slice().sort((a, b) => a - b), avg = t.reduce((a, b) => a + b, 0) / t.length;
        window.__f = 'core ' + coreTag + ' | frames ' + t.length + ' | avg ' + avg.toFixed(2) + ' ms | p50 ' + s[s.length >> 1].toFixed(2) + ' | p95 ' + s[Math.floor(s.length * .95)].toFixed(2) +
          ' | max ' + s[s.length - 1].toFixed(1) + ' | >8ms ' + t.filter(x => x > 8).length + ' | >16ms ' + t.filter(x => x > 16).length + ' | first 30 avg ' + (t.slice(0, 30).reduce((a, b) => a + b, 0) / 30).toFixed(2);
      }, 15000);
    }, 300);
  }, 15000);
  return 'started';
})()

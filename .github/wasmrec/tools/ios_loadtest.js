(function () {
  window.__l = 'running';
  const orig = Module._retro_run, t = [];
  Module._retro_run = function () { const a = performance.now(); orig(); t.push(performance.now() - a); };
  loadState(1);
  setTimeout(function () {
    Module._retro_run = orig;
    const s = t.slice().sort((a, b) => a - b), avg = t.reduce((a, b) => a + b, 0) / t.length;
    window.__l = 'after loadState: frames ' + t.length + ' | avg ' + avg.toFixed(2) + ' ms | max ' + s[s.length - 1].toFixed(1) +
      ' | >8ms ' + t.filter(x => x > 8).length + ' | >16ms ' + t.filter(x => x > 16).length + ' | first 30 avg ' + (t.slice(0, 30).reduce((a, b) => a + b, 0) / 30).toFixed(2);
  }, 5000);
  return 'started';
})()

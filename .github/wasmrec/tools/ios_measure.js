(function (seconds) {
  window.__m = 'running';
  const orig = Module._retro_run, t = [], gaps = []; let last = 0;
  Module._retro_run = function () { const a = performance.now(); if (last) gaps.push(a - last); last = a; orig(); t.push(performance.now() - a); };
  setTimeout(function () {
    Module._retro_run = orig;
    const s = t.slice().sort((a, b) => a - b), g = gaps.slice().sort((a, b) => a - b), avg = t.reduce((a, b) => a + b, 0) / t.length;
    window.__m = 'core ' + coreTag + ' | frames ' + t.length + ' | avg ' + avg.toFixed(2) + ' ms | p50 ' + s[s.length >> 1].toFixed(2) + ' | p95 ' + s[Math.floor(s.length * .95)].toFixed(2) +
      ' | max ' + s[s.length - 1].toFixed(1) + ' | >8ms ' + t.filter(x => x > 8).length + ' | >16ms ' + t.filter(x => x > 16).length +
      ' | gap p95 ' + g[Math.floor(g.length * .95)].toFixed(1) + ' max ' + g[g.length - 1].toFixed(1);
  }, seconds * 1000);
  return 'started';
})(SECONDS)

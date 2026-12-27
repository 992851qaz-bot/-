/* 3D 演示：捲動 = 鏡頭往前飛；每個 .sc 是一個場景，場景內的按鈕會隨捲動依序切換，全部看完才飛到下一個。 */
(function () {
  var root = document.documentElement, $ = function (q, e) { return (e || document).querySelector(q); }, $$ = function (q, e) { return [].slice.call((e || document).querySelectorAll(q)); };
  var T = function (zh, en) { return root.getAttribute('data-lang') === 'en' ? en : zh; };
  var IMG = 'img/hud3d/' + T('', 'en/'); // 英文版圖檔放在 en/，檔名相同；切換語言時整頁重載
  var scenes = $$('.sc'), fly = $('#fly'), stage = $('#stage'), dots = $('.dots'), by = {};
  var saved; try { saved = localStorage.getItem('gamezh.flat'); } catch (e) {}
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches, is3d = saved ? saved === '0' : !reduce;
  var MOVE = .5, S = [], total = 0, H = 1, cur = -1;
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function ease(x) { return x * x * (3 - 2 * x); }
  function css(e, k, v) { e.style.setProperty(k, v); }
  function load(sc) { $$('[data-src]', sc).forEach(function (m) { var en = T('', m.getAttribute('data-en-data-src')); m.src = en || m.getAttribute('data-src'); m.removeAttribute('data-src'); m.removeAttribute('data-en-data-src'); }); }

  scenes.forEach(function (sc, i) {
    by[sc.getAttribute('data-id')] = sc; sc.i = i; sc.btn = $$('.pills button', sc); sc.idx = -1;
    var a = document.createElement('span'); a.className = 'mark'; a.id = sc.getAttribute('data-id'); sc.mark = a; fly.insertBefore(a, stage);
    var d = document.createElement('a'); d.href = '#' + a.id; d.textContent = sc.getAttribute('data-name'); d.setAttribute('data-en', sc.getAttribute('data-name-en')); dots.appendChild(d);
    sc.btn.forEach(function (b, n) { b.addEventListener('click', function () { if (is3d) scrollTo(0, (S[i].a + S[i].L * (n + .45) / sc.btn.length) * H); else step(sc, n); }); });
  });
  function step(sc, n) { // 切到第 n 個按鈕
    if (n === sc.idx) return; var old = sc.idx; sc.idx = n;
    sc.btn.forEach(function (b, j) { b.setAttribute('aria-pressed', j === n); });
    if (sc.on) sc.on(n, old); videos();
  }

  function layout() {
    root.classList.toggle('fly', is3d); H = innerHeight; var at = 0;
    scenes.forEach(function (sc, i) { var n = sc.btn.length, L = +sc.getAttribute('data-len') || (n ? .2 + n * (+sc.getAttribute('data-per') || .5) : .55); S[i] = { a: at, L: L }; at += L + MOVE; });
    total = at - MOVE; fly.style.height = is3d ? (total + 1) * H + 'px' : '';
    scenes.forEach(function (sc, i) { sc.mark.style.top = is3d ? (S[i].a + (i ? .04 : 0)) * H + 'px' : ''; if (!is3d) { sc.classList.add('on', 'live'); sc.insertBefore(sc.mark, sc.firstChild); if (sc.btn.length && sc.idx < 0) step(sc, sc.first || 0); } else if (sc.mark.parentNode !== fly) fly.insertBefore(sc.mark, stage); });
    draw();
  }
  function draw() {
    if (!is3d) return;
    var y = scrollY / H, best = 0;
    root.classList.toggle('past', y > total + .35); root.classList.toggle('moved', y > .12);
    scenes.forEach(function (sc, i) {
      var x = y - S[i].a, L = S[i].L, z = 0, o = 1, on = true, n = sc.btn.length;
      if (x < 0 && i > 0) { var e = clamp(-x / MOVE, 0, 1); z = -2600 * ease(e); o = clamp(1.25 - e * 1.7, 0, 1); on = e < 1; }
      else if (x > L && i < scenes.length - 1) { var g = clamp((x - L) / MOVE, 0, 1); z = 1250 * ease(g); o = clamp(1 - g * 2.6, 0, 1); on = g < .5; }
      if (x > -MOVE * .5) best = i;
      if (x > -1.8 && x < L + 3) load(sc);
      sc.classList.toggle('on', on); sc.live = on && o > .7; sc.classList.toggle('live', sc.live);
      if (!on) { if (sc.off && sc.idx >= 0) sc.off(); if (n && x < 0) sc.idx = -1; return; }
      css(sc, '--z', z.toFixed(1)); css(sc, '--o', o.toFixed(3));
      var k = clamp(x / L, 0, 1), sub = k;
      if (n) { var f = Math.min(k * n, n - .001), id = Math.floor(f); sub = f - id; if (x > -.22 || sc.idx < 0) step(sc, id); css(sc, '--s', sub.toFixed(3)); }
      if (sc.live) chase(sc, sub);
      if (sc.tick) sc.tick(k, sub);
    });
    if (best !== cur) { cur = best; $$('a', dots).forEach(function (d, i) { i === cur ? d.setAttribute('aria-current', 'true') : d.removeAttribute('aria-current'); }); }
    videos();
  }
  // ---------- 影片：看得到的才播；data-seg 是每個按鈕要循環的片段 ----------
  var vs = $$('.sc video'); vs.forEach(function (v) { v.sc = v.closest('.sc'); v.box = v.closest('.shot'); var g = v.getAttribute('data-seg'); v.segs = g ? g.split(';').map(function (t) { return t.split(',').map(Number); }) : null; v.at = 0; });
  function seg(v) { return v.segs && v.segs[Math.min(v.at, v.segs.length - 1)]; }
  function videos() {
    vs.forEach(function (v) { var ok = (is3d ? v.sc.live : v.seen) && (!v.box.hasAttribute('data-p') || v.box.getAttribute('data-p') === '0') && !(v.box.hasAttribute('data-far')); if (ok && v.paused) { var p = v.play(); if (p) p.catch(function () {}); } else if (!ok && !v.paused) v.pause(); });
  }
  var flow = 0; // 最近的捲動速度（螢幕高／秒）
  function chase(sc, sub) { // 滑得快就加速播，讓這一站的操作在離開前看得到結果；停下來恢復正常速度
    if (!is3d || flow < .25) return; vs.forEach(function (v) { if (v.sc !== sc || v.paused || !v.duration || v.box.hasAttribute('data-far')) return; var q = seg(v) || [0, v.duration], to = q[0] + (q[1] - q[0]) * Math.min(.97, sub * 1.25), d = to - v.currentTime; v.playbackRate = d > .25 ? clamp(1 + d * 2.2, 1, 8) : 1; v.fast = d > .25; if (d > 4.5) v.currentTime = to - 2; });
  }
  function seek(v, n) { v.at = n; var g = seg(v), go = function () { try { v.currentTime = g ? g[0] : 0; } catch (e) {} }; v.readyState ? go() : v.addEventListener('loadedmetadata', go, { once: true }); }

  // ---------- 沉浸模式 ----------
  var im = by.immersive, imRig = $('.duo', im);
  im.on = function (i) { var n = [6, 2, 1][i]; $('.game', imRig).src = IMG + 'game' + n + 'c.webp'; $('.hud', imRig).src = IMG + 'hud' + n + 'c.webp' + (n === 6 ? '?v=2' : ''); };
  im.tick = function (k, sub) { var t = ease(clamp(sub * 2.2, 0, 1)); css(imRig, '--gap', (330 * (1 - t) + 4).toFixed(0)); css(im, '--ry', (-20 + 20 * t).toFixed(1) + 'deg'); };

  // ---------- 開孔：用光線和節奏說話，不用大字 ----------
  var fg = by.forge, box = $('.forge', fg), say = $('.say', fg), slots = $('#slots'), hudImg = $('.b img', box), fx = $('#fx'), g3 = fx.getContext('2d'), motes = [], want = 0, tmr, roll;
  var ROLL = [[T('暴擊', 'Crit. Rate'), 9.3, '%', 'good'], [T('重擊傷害加成', 'Heavy DMG'), 7.1, '%', 'miss'], [T('防禦', 'DEF'), 40, '', 'low'], [T('暴擊傷害', 'Crit. DMG'), 21, '%', 'peak'], [T('攻擊', 'ATK'), 10.9, '%', 'end']];
  var SAY = [['', '新胚子，先開開看。', 'A fresh Echo.'], ['ok', '開局暴擊。值得繼續。', 'Crit Rate to start. Worth going on.'], ['dim', '重擊。用不到。', 'Heavy Attack. Not useful.'], ['no', '防禦。只剩 1.8% 能贏過現裝，建議換胚。', 'DEF. 1.8% left to beat your current one. Up to you.'], ['gold', '暴擊傷害 21.0%，這個詞條的最高檔。', 'CRIT DMG 21.0%, the highest roll there is.'], ['gold', 'S 畢業，贏過 95.3% 的玩家。', 'Grade S. Better than 95.3% of players.']];
  var HEAD = [['先開一孔，<br><em>看看手氣</em>', 'Open one slot.<br><em>See how it goes</em>'], ['第一孔就暴擊，<br><em>開門紅</em>', 'Crit first.<br><em>Good start</em>'], ['歪了一孔，<br><em>還有救</em>', 'One miss.<br><em>Still alive</em>'], ['連歪兩孔，<br><em>還要賭嗎？</em>', 'Two in a row.<br><em>Still in?</em>'], ['暴傷拉滿，<br><em>賭對了</em>', 'Max CRIT DMG.<br><em>It paid off</em>'], ['S 畢業，<br><em>可以收工了</em>', 'Grade S.<br><em>You’re done</em>']], headEl = $('h2', fg);
  function head(n) { headEl.innerHTML = T(HEAD[n][0], HEAD[n][1]); headEl.classList.remove('swap'); void headEl.offsetWidth; headEl.classList.add('swap'); }
  function show(v, u) { return (u === '%' ? v.toFixed(1) : Math.round(v)) + u; }
  fg.on = function (n, old) {
    var up = is3d && !reduce && old >= 0 && n > old, m = n ? ROLL[n - 1][3] : '', peak = up && m === 'peak';
    clearTimeout(tmr); cancelAnimationFrame(roll);
    $('#lvl').textContent = '+' + n * 5;
    slots.innerHTML = ROLL.map(function (r, i) { return i < n ? '<li class="' + r[3] + (up && i === n - 1 ? ' new' : '') + '"><span>' + r[0] + '</span><b>' + show(r[1], r[2]) + '</b></li>' : '<li class="off">+' + (i + 1) * 5 + '</li>'; }).join('');
    function land() { stage.setAttribute('data-mood', m); box.className = 'rig forge ' + m; hudImg.src = IMG + 'e' + n * 5 + '.webp'; say.className = 'say ' + SAY[n][0]; say.textContent = T(SAY[n][1], SAY[n][2]); head(n); want = m === 'peak' ? 46 : m === 'end' ? 30 : 0; if (up) { void box.offsetWidth; box.classList.add('hit'); tone(m); } }
    if (!up) return land();
    var li = $('li.new b', slots), r = ROLL[n - 1], len = peak ? 1150 : 420, t0 = performance.now();
    if (peak) { stage.setAttribute('data-mood', 'hold'); box.className = 'rig forge hold'; say.className = 'say'; say.textContent = '\u00a0'; tone('hold'); } else land();
    (function run(t) { var k = clamp((t - t0) / len, 0, 1); li.textContent = show(r[1] * (1 - Math.pow(1 - k, peak ? 4 : 2)), r[2]); if (k < 1) roll = requestAnimationFrame(run); })(t0);
    if (peak) tmr = setTimeout(land, len);
  };
  setTimeout(function () { [5, 10, 15, 20, 25].forEach(function (n) { new Image().src = IMG + 'e' + n + '.webp'; }); }, 1500);
  fg.off = function () { stage.setAttribute('data-mood', ''); want = 0; clearTimeout(tmr); };
  function particles(dt) { // 光裡的微塵，慢慢往上飄
    if (motes.length < want && Math.random() < .3) motes.push({ x: fx.width * (.08 + Math.random() * .55), y: fx.height * (.45 + Math.random() * .5), v: .12 + Math.random() * .3, l: 0, s: .6 + Math.random() * 1.7, p: Math.random() * 6 });
    if (!motes.length) { if (fx.used) { g3.clearRect(0, 0, fx.width, fx.height); fx.used = 0; } return; }
    fx.used = 1; g3.clearRect(0, 0, fx.width, fx.height); g3.fillStyle = '#ffe9b8'; var q = dt / 16.7;
    motes = motes.filter(function (b) { b.l += .0032 * q * (want ? 1 : 3); b.y -= b.v * q; b.x += Math.sin(b.l * 9 + b.p) * .14 * q; if (b.l >= 1) return false; g3.globalAlpha = Math.sin(b.l * Math.PI) * .75; g3.beginPath(); g3.arc(b.x, b.y, b.s, 0, 7); g3.fill(); return true; }); g3.globalAlpha = 1;
  }
  // 音效預設關閉，按了才有
  var snd = $('.snd', fg), ac = null, loud = false; function sl() { snd.textContent = loud ? T('音效：開', 'Sound: on') : T('音效：關', 'Sound: off'); snd.setAttribute('aria-pressed', loud); } sl();
  snd.addEventListener('click', function () { loud = !loud; if (loud && !ac) { var A = window.AudioContext || window.webkitAudioContext; ac = A ? new A() : null; } if (ac && loud) { ac.resume(); tone('good'); } sl(); });
  function tone(m) {
    if (!loud || !ac) return; var t = ac.currentTime + .02;
    function note(f, at, len, vol, slow) { var o = ac.createOscillator(), a = ac.createGain(), l = ac.createBiquadFilter(); l.type = 'lowpass'; l.frequency.value = 1500; o.type = slow ? 'triangle' : 'sine'; o.frequency.value = f; a.gain.setValueAtTime(.0001, t + at); a.gain.exponentialRampToValueAtTime(vol, t + at + (slow || .012)); a.gain.exponentialRampToValueAtTime(.0001, t + at + len); o.connect(l); l.connect(a); a.connect(ac.destination); o.start(t + at); o.stop(t + at + len + .05); }
    if (m === 'good') { note(659, 0, 1.6, .12); note(988, .09, 1.5, .06); } else if (m === 'miss') note(220, 0, 1.6, .1); else if (m === 'low') { note(147, 0, 2.4, .13); note(174.6, .02, 2.2, .06); }
    else if (m === 'hold') note(73.4, 0, 1.5, .16, 1.0); else if (m === 'peak') { [146.8, 220, 293.7, 370, 440].forEach(function (f, i) { note(f, i * .03, 4.5, .06, .25); }); note(1174.7, .1, 2.6, .04); } else if (m === 'end') { note(587, 0, 2.4, .08); note(880, .16, 2.6, .07); note(1174.7, .34, 3, .05); }
  }

  // ---------- 開滿落點：真實機率的 3D 曲線 ----------
  var fc = by.forecast, cv = $('#ridge'), g = cv.getContext('2d'), data = null, lv = 0, mix = [], yaw = -.26, yawT = -.26, tier = $('#tier');
  var COL = [['C', 0, '#8d93a6'], ['B', 49.1, '#3fe0a4'], ['A', 57, '#b98cff'], ['S', 69.9, '#ffc94d'], ['SS', 79.5, '#ff9a4d'], ['SSS', 86.4, '#ff5d6c']];
  function smooth(b) { var r = []; for (var i = 0; i <= 100; i++) { var s = 0; for (var j = 0; j < b.length; j++) { var d = (i - (j * 2.5 + 1.25)) / 3; s += b[j] * Math.exp(-.5 * d * d); } r.push(s); } var m = Math.max.apply(0, r); return r.map(function (v) { return v / m; }); }
  fetch('assets/hud3d/dist.json?v=2').then(function (r) { return r.json(); }).then(function (d) { data = d; d.rows.forEach(function (r, i) { r.c = smooth(r.bins); mix[i] = i ? 0 : 1; }); fc.on(Math.max(0, fc.idx)); }).catch(function () {});
  function P(x, h, z, w, hh) { var c = Math.cos(yaw), s = Math.sin(yaw), X = x * c - z * s, Z = x * s + z * c + 2.7, Y = .62 - h, tilt = .42, YY = Y * Math.cos(tilt) - (Z - 2.7) * Math.sin(tilt) * .8, ZZ = Z + Y * .15, f = w * .98 / ZZ; return [w * .54 + X * f, hh * .3 + YY * f]; }
  function ridge() {
    if (!data) return; var dpr = Math.min(2, devicePixelRatio || 1), w = cv.clientWidth, h = cv.clientHeight; if (!w) return;
    if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr); } g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
    COL.forEach(function (t, i) { if (!i) return; var x = t[1] / 50 - 1, a = P(x, 0, .9, w, h), b = P(x, 0, -.78, w, h); g.strokeStyle = t[2] + '55'; g.lineWidth = 1; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); g.fillStyle = t[2]; g.font = '700 ' + Math.max(11, w / 50) + 'px sans-serif'; g.textAlign = 'center'; g.fillText(t[0], b[0], b[1] + w / 34); });
    for (var i = 0; i < data.rows.length; i++) {
      var z = .85 - i * .3, m = mix[i], al = .2 + .8 * m, c = data.rows[i].c, hgt = .3 + .55 * m, p, k;
      for (var t = 0; t < COL.length; t++) { var a0 = COL[t][1], a1 = t < 5 ? COL[t + 1][1] : 100, q = function (v) { var j = Math.floor(v), u = v - j; return c[j] * (1 - u) + (c[j + 1] || 0) * u; }, pts = [a0]; for (k = Math.floor(a0) + 1; k < a1; k++) pts.push(k); pts.push(a1);
        g.beginPath(); p = P(a0 / 50 - 1, 0, z, w, h); g.moveTo(p[0], p[1]); pts.forEach(function (v) { p = P(v / 50 - 1, q(v) * hgt, z, w, h); g.lineTo(p[0], p[1]); }); p = P(a1 / 50 - 1, 0, z, w, h); g.lineTo(p[0], p[1]); g.closePath(); g.globalAlpha = al * .5; g.fillStyle = COL[t][2]; g.fill();
        g.beginPath(); pts.forEach(function (v, j) { p = P(v / 50 - 1, q(v) * hgt, z, w, h); j ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); }); g.globalAlpha = al; g.strokeStyle = COL[t][2]; g.lineWidth = 1 + 2.4 * m; g.stroke(); }
      p = P(-1.08, 0, z, w, h); g.fillStyle = '#fff'; g.globalAlpha = .35 + .65 * m; g.textAlign = 'right'; g.font = '700 ' + Math.max(11, w / 46) + 'px sans-serif'; g.fillText('+' + data.rows[i].lv, p[0], p[1]); g.globalAlpha = 1;
    }
  }
  fc.on = function (i, old) { lv = i; if (!data) return; var r = data.rows[i], was = tier.textContent; $('#nE').textContent = r.exp.toFixed(1); $('#nA').textContent = r.A + '%'; $('#nS').textContent = r.S + '%'; tier.textContent = r.tier; tier.setAttribute('data-t', r.tier); if (was !== r.tier) { tier.classList.remove('pop'); void tier.offsetWidth; tier.classList.add('pop'); } };
  drag(cv, function (dx) { yawT = clamp(yawT + dx * .006, -1.05, .5); });
  function drag(el, fn, end) { var x = null; el.addEventListener('pointerdown', function (e) { x = e.clientX; }); addEventListener('pointermove', function (e) { if (x === null) return; fn(e.clientX - x); x = e.clientX; }); ['pointerup', 'pointercancel'].forEach(function (n) { addEventListener(n, function () { if (x !== null && end) end(); x = null; }); }); }

  // ---------- 疊起來的視窗：傷害表、編隊排行、自訂匯出 ----------
  $$('.deck').forEach(function (dk) {
    var c = $$('.shot', dk), sc = dk.closest('.sc');
    sc.on = function (n) { c.forEach(function (s, j) { s.setAttribute('data-p', (j - n + c.length) % c.length); }); var v = $('video', c[n]); if (v) seek(v, 0); };
    c.forEach(function (s, i) { s.setAttribute('data-p', i); s.addEventListener('click', function () { sc.btn[i].click(); }); });
  });

  // ---------- 開調統計：每一孔掉進視窗 ----------
  var tn = by.tune, tv = $('video', tn), drops = $('.drops', tn), marks = [], ti = 0, lastT = 0;
  fetch(T('assets/hud3d/tune.json', 'assets/hud3d/tune-en.json')).then(function (r) { return r.json(); }).then(function (d) { marks = d; }).catch(function () {});
  tn.on = function (n) { seek(tv, n); }; by.custom.on = function (n) { seek($('video', by.custom), n); }; by.planner.on = function (n) { seek($('video', by.planner), n); };
  function rain() {
    if (tn.idx > 0 || tv.paused) return; var t = tv.currentTime; if (t < lastT) ti = 0; lastT = t;
    while (ti < marks.length && marks[ti][0] <= t) { var m = marks[ti++]; if (t - m[0] > 1.6 || drops.childElementCount > 14) continue; var e = document.createElement('i'); e.className = 'd' + m[3]; e.textContent = m[1].replace('百分比', '%').replace('傷害加成', '') + ' ' + m[2] + (/^(攻擊|生命|防禦|ATK|HP|DEF)$/.test(m[1]) ? '' : '%'); css(e, '--dx', (Math.random() * 90 - 45).toFixed(0) + '%'); drops.appendChild(e); e.addEventListener('animationend', function () { this.remove(); }); }
  }

  // ---------- 抽卡海報環 ----------
  var ring = $('.ring'), spin = $('.spin', ring), items = $$('.shot', ring), ang = 0, aim = 0, held = false, gc = by.gacha;
  items.forEach(function (s, i) { css(s, '--i', i); s.addEventListener('click', function () { if (!ring.moved) gc.btn[i].click(); }); });
  gc.on = function (n) { aim = -60 * n; aim += Math.round((ang - aim) / 360) * 360; var v = $('video', items[n]); v && seek(v, 0); far(); };
  function far() { var f = ((Math.round(-ang / 60) % 6) + 6) % 6; items.forEach(function (s, i) { var d = Math.min((i - f + 6) % 6, (f - i + 6) % 6); is3d && d > 1 ? s.setAttribute('data-far', '') : s.removeAttribute('data-far'); }); }
  ring.addEventListener('pointerdown', function () { held = true; ring.moved = false; }); drag(ring, function (dx) { if (Math.abs(dx) > 1) ring.moved = true; ang += dx * .28; aim = ang; }, function () { held = false; aim = Math.round(ang / 60) * 60; far(); });

  // ---------- 全角色成果 ----------
  var rs = by.results, sheets = $$('.sheet > .shot', rs), sync = $('.sync', rs);
  rs.on = function (n) { sync.classList.toggle('in', n === 0); sync.classList.toggle('gone', n > 0); sheets.forEach(function (s, i) { s.classList.toggle('show', i === n - 1); s.classList.toggle('was', i < n - 1); }); };
  rs.tick = function (k, sub) { css(rs, '--p', sub.toFixed(3)); };

  // ---------- 外觀換裝 ----------
  var sk = by.skins, looks = $$('.skins .shot', sk), AMB = ['#ebd08f18', '#f2ca6838', '#dfe8ff40', '#a878ff66', '#4a5cff77', '#ff3b4f66'];
  sk.on = function (n) { looks.forEach(function (s, i) { css(s, '--q', i - n); s.classList.toggle('now', i === n); }); css(stage, '--amb', AMB[n]); };
  sk.off = function () { css(stage, '--amb', '#0000'); };

  // ---------- 出圖長廊、直播 ----------
  var hall = $('.hall'), hs = by.share, hn = $$('.shot', hall).length;
  $$('.shot', hall).forEach(function (s, i) { css(s, '--x', i % 2 ? 1 : -1); css(s, '--y', [-.8, .5, .7, -.6, -.2, .3][i % 6]); css(s, '--d', 150 + i * 330); });
  hs.tick = function (k) { css(hall, '--go', (k * 300 * hn).toFixed(0)); };
  by.live.on = function (n) { $('.two').classList.toggle('hide', !n); };

  // ---------- 星空與動畫迴圈 ----------
  var sky = $('#sky'), k2 = sky.getContext('2d'), st = [], lastY = scrollY, sp = 0, mx = 0, my = 0, tx = 0, ty = 0, last = 0;
  for (var i = 0; i < 230; i++) st.push([Math.random() * 2 - 1, Math.random() * 2 - 1, Math.random(), Math.random() < .12 ? '#ebd08f' : '#aebbe0']);
  function size() { sky.width = innerWidth; sky.height = innerHeight; fx.width = innerWidth; fx.height = innerHeight; } size();
  addEventListener('pointermove', function (e) { if (e.pointerType === 'mouse') { tx = (e.clientX / innerWidth - .5) * 12; ty = -(e.clientY / innerHeight - .5) * 8; } });
  function loop(now) {
    requestAnimationFrame(loop); if (document.hidden) return; var dt = Math.min(50, now - last); last = now;
    var y = scrollY; flow += (Math.abs(y - lastY) / H / Math.max(.004, dt / 1000) - flow) * .12; if (flow < .2) vs.forEach(function (v) { if (v.fast) { v.fast = false; v.playbackRate = 1; } }); sp += ((y - lastY) / H - sp) * .2; lastY = y;
    if (is3d && y < (total + 1.2) * H) {
      var W = sky.width, Q = sky.height; k2.clearRect(0, 0, W, Q); for (var i = 0; i < st.length; i++) { var s = st[i]; s[2] -= .000035 * dt + sp * .55; if (s[2] <= .03) s[2] += .97; if (s[2] > 1) s[2] -= .97; var f = .5 / s[2], px = W / 2 + s[0] * W * f, py = Q / 2 + s[1] * Q * f, f2 = .5 / (s[2] + .006 + Math.abs(sp) * .9); k2.globalAlpha = (1 - s[2]) * .8; k2.strokeStyle = s[3]; k2.lineWidth = (1 - s[2]) * 2.2; k2.beginPath(); k2.moveTo(px, py); k2.lineTo(W / 2 + s[0] * W * f2, Q / 2 + s[1] * Q * f2); k2.stroke(); }
      mx += (tx - mx) * .07; my += (ty - my) * .07; css(stage, '--mx', mx.toFixed(2)); css(stage, '--my', my.toFixed(2));
      if (scenes[0].classList.contains('on')) css($('.duo', scenes[0]), '--gap', (130 + 34 * Math.sin(now / 1300)).toFixed(0));
      if (gc.classList.contains('on')) { if (!held && Math.abs(aim - ang) > .02) { ang += (aim - ang) * Math.min(1, dt * .006); far(); videos(); } css(spin, '--a', ang.toFixed(2)); items.forEach(function (s, i) { var c = Math.cos((ang + i * 60) * Math.PI / 180); css(s, '--k', ((1 - c) * .36).toFixed(2)); css(s, '--f', Math.max(0, c * 6 - 5).toFixed(2)); }); }
      particles(dt);
    }
    if (tn.classList.contains('on')) rain();
    vs.forEach(function (v) { var q = seg(v); if (q && !v.paused && v.currentTime > q[1]) v.currentTime = q[0]; });
    if (fc.classList.contains('on')) { yaw += (yawT - yaw) * .1; mix.forEach(function (m, i) { mix[i] += ((i === lv ? 1 : 0) - m) * .1; }); ridge(); }
  }

  // ---------- 功能牆、教學影片 ----------
  var lb = $('.lb'), back;
  $$('.wall button').forEach(function (b) {
    b.addEventListener('pointermove', function (e) { if (e.pointerType !== 'mouse' || reduce) return; var r = b.getBoundingClientRect(); css(b, '--c', ((e.clientX - r.left) / r.width - .5) * 16); css(b, '--b', -((e.clientY - r.top) / r.height - .5) * 14); });
    b.addEventListener('pointerleave', function () { css(b, '--c', 0); css(b, '--b', 0); });
    b.addEventListener('click', function () { back = b; var m = $('img', b); $('img', lb).src = b.getAttribute('data-full') || m.src; $('img', lb).alt = m.alt; lb.classList.add('open'); $('button', lb).focus(); });
  });
  function shut() { lb.classList.remove('open'); if (back) back.focus(); }
  lb.addEventListener('click', function (e) { if (e.target.tagName !== 'IMG') shut(); }); addEventListener('keydown', function (e) { if (e.key === 'Escape' && lb.classList.contains('open')) shut(); });
  var yt = $('.yt'); yt.addEventListener('click', function () { var f = document.createElement('iframe'); f.src = 'https://www.youtube-nocookie.com/embed/' + yt.getAttribute('data-yt') + '?autoplay=1&rel=0&playsinline=1'; f.title = T('GameZH HUD 教學影片', 'GameZH HUD tutorial video'); f.allow = 'accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture'; f.allowFullscreen = true; var d = document.createElement('div'); d.className = 'yt'; d.appendChild(f); yt.replaceWith(d); });

  // ---------- 模式切換 ----------
  var md = $('.mode'); function label() { md.textContent = is3d ? T('改成一般頁面（關閉 3D）', 'Switch to simple page (3D off)') : T('開啟 3D 演示', 'Turn on 3D'); } label();
  md.addEventListener('click', function () { is3d = !is3d; try { localStorage.setItem('gamezh.flat', is3d ? '0' : '1'); } catch (e) {} label(); layout(); scrollTo(0, 0); });
  document.addEventListener('gz:lang', function () { label(); sl(); if (fg.idx >= 0) head(fg.idx); if (fg.idx >= 0) say.textContent = T(SAY[fg.idx][1], SAY[fg.idx][2]); });
  if ('IntersectionObserver' in window) { var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting && !is3d) load(e.target); $$('video', e.target).forEach(function (v) { v.seen = e.isIntersecting; }); if (!is3d) videos(); }); }, { rootMargin: '200px' }); scenes.forEach(function (s) { io.observe(s); }); }
  addEventListener('scroll', draw, { passive: true }); var rw = innerWidth; addEventListener('resize', function () { size(); if (innerWidth !== rw || Math.abs(innerHeight - H) > 130) { rw = innerWidth; layout(); } });
  layout(); requestAnimationFrame(loop);
  function hash() { var e = location.hash && document.getElementById(location.hash.slice(1)); if (e) { e.scrollIntoView(); draw(); } } if (location.hash) setTimeout(hash, 60);
})();

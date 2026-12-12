/* GAMEZH 鳴潮 4.0 開服慶抽獎頁
 * - 背景放射線（canvas）、卡片 3D 傾斜＋全息反光、倒數翻牌、捲動淡入
 * - 抽獎次數計算＋中獎率模擬（Web Worker 背景跑 20 萬場，照實際開獎規則）
 * - 回報表單：送到 Cloudflare Worker /api/lottery，由伺服器轉給 Discord；Webhook 只在伺服器上，網頁看不到
 *   右側即時預覽主辦在 Discord 會收到的樣子；送出成功放彩帶
 */
(function () {
  'use strict';
  var onWorker = /(^|\.)992851qaz\.workers\.dev$/.test(location.hostname);
  var API = onWorker ? '/api/lottery' : 'https://www.992851qaz.workers.dev/api/lottery';
  var T = function (s) { return Date.parse(s); };
  var OPEN_AT = T('2026-12-12T00:00:00+08:00');
  var CLOSE_AT = T('2027-01-01T00:00:00+08:00');
  var MILESTONES = [
    [T('2026-12-12T00:00:00+08:00'), '距離活動開跑'],
    [T('2026-12-20T00:00:00+08:00'), '第一波（MyCard）截止倒數'],
    [T('2026-12-20T21:00:00+08:00'), 'MyCard 開獎倒數'],
    [T('2027-01-01T00:00:00+08:00'), '第二波（鍵帽、徽章）截止倒數'],
    [T('2027-01-02T21:00:00+08:00'), '鍵帽開獎倒數']
  ];
  var REDUCED = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var $ = function (id) { return document.getElementById(id); };
  var qa = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function ls(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function pad(n) { return String(n).padStart(2, '0'); }
  function pct(x) { return x >= 0.1 ? (x * 100).toFixed(1) + '%' : x > 0 ? (x * 100).toFixed(2) + '%' : '0%'; }

  /* ---------- 1. 背景放射線 ---------- */
  function rays() {
    var c = $('rays'); if (!c) return;
    var g = c.getContext('2d'), dpr = Math.min(2, window.devicePixelRatio || 1), w, h, rot = 0, raf = 0, visible = true;
    function size() { w = c.clientWidth; h = c.clientHeight; c.width = w * dpr; c.height = h * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0); draw(); }
    function draw() {
      g.clearRect(0, 0, w, h);
      var cx = w > 880 ? w * 0.72 : w * 0.5, cy = w > 880 ? h * 0.45 : h * 0.3, R = Math.hypot(w, h), n = 22, step = Math.PI * 2 / n;
      g.fillStyle = '#1e2639';
      for (var i = 0; i < n; i++) {
        var a = rot + i * step;
        g.beginPath(); g.moveTo(cx, cy);
        g.arc(cx, cy, R, a, a + step * 0.42); g.closePath(); g.fill();
      }
      var grd = g.createRadialGradient(cx, cy, 0, cx, cy, Math.min(w, h) * 0.5);
      grd.addColorStop(0, 'rgba(245,196,81,.16)'); grd.addColorStop(1, 'rgba(245,196,81,0)');
      g.fillStyle = grd; g.fillRect(0, 0, w, h);
    }
    function loop() { rot += 0.0009; draw(); raf = visible && !document.hidden ? requestAnimationFrame(loop) : 0; }
    size(); window.addEventListener('resize', size);
    if (REDUCED) return;
    new IntersectionObserver(function (es) { visible = es[0].isIntersecting; if (visible && !raf) raf = requestAnimationFrame(loop); }).observe(c);
    document.addEventListener('visibilitychange', function () { if (!document.hidden && visible && !raf) raf = requestAnimationFrame(loop); });
  }

  /* ---------- 2. 捲動淡入 ---------- */
  function reveal() {
    var els = qa('.reveal');
    if (!('IntersectionObserver' in window) || REDUCED) { els.forEach(function (e) { e.classList.add('in'); }); return; }
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px' });
    els.forEach(function (e, i) { e.style.transitionDelay = (i % 4) * 70 + 'ms'; io.observe(e); });
  }

  /* ---------- 3. 卡片 3D 傾斜＋全息反光 ---------- */
  function tilt() {
    if (REDUCED) return;
    qa('[data-tilt]').forEach(function (el) {
      var raf = 0, ev = null;
      function apply() {
        raf = 0; if (!ev) return;
        var r = el.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width, y = (ev.clientY - r.top) / r.height;
        el.style.setProperty('--ry', ((x - 0.5) * 16).toFixed(2) + 'deg');
        el.style.setProperty('--rx', ((0.5 - y) * 14).toFixed(2) + 'deg');
        el.style.setProperty('--mx', (x * 100).toFixed(1) + '%'); el.style.setProperty('--my', (y * 100).toFixed(1) + '%');
        el.style.setProperty('--hx', (x * 100).toFixed(1) + '%'); el.style.setProperty('--hy', (y * 100).toFixed(1) + '%');
      }
      el.addEventListener('pointermove', function (e) { ev = e; el.classList.add('hover'); if (!raf) raf = requestAnimationFrame(apply); });
      el.addEventListener('pointerleave', function () { ev = null; el.classList.remove('hover'); ['--rx', '--ry'].forEach(function (p) { el.style.setProperty(p, '0deg'); }); });
    });
  }

  /* ---------- 4. 倒數翻牌 ---------- */
  function countdown() {
    var lab = $('cdLab'), cells = {}; qa('#cd [data-u]').forEach(function (b) { cells[b.getAttribute('data-u')] = b; });
    function tick() {
      var now = Date.now(), m = null;
      for (var i = 0; i < MILESTONES.length; i++) if (MILESTONES[i][0] > now) { m = MILESTONES[i]; break; }
      if (!m) { lab.textContent = '活動已結束，感謝參加！'; ['d', 'h', 'm', 's'].forEach(function (k) { cells[k].textContent = '00'; }); return; }
      lab.textContent = m[1];
      var s = Math.floor((m[0] - now) / 1000), v = { d: Math.floor(s / 86400), h: Math.floor(s % 86400 / 3600), m: Math.floor(s % 3600 / 60), s: s % 60 };
      Object.keys(v).forEach(function (k) {
        var t = pad(v[k]);
        if (cells[k].textContent !== t) {
          cells[k].textContent = t;
          if (!REDUCED) { cells[k].classList.remove('flip'); void cells[k].offsetWidth; cells[k].classList.add('flip'); }
        }
      });
    }
    tick(); setInterval(tick, 1000);
  }

  /* ---------- 5. 主視覺上的評分小卡：模擬 HUD 出分 ---------- */
  function scorePop() {
    var el = $('popScore'); if (!el) return;
    function roll() {
      var target = 62 + Math.random() * 30, start = performance.now(), from = parseFloat(el.textContent) || 0;
      var tier = target >= 85 ? 'SS 級' : target >= 75 ? 'S 級' : 'A 級';
      el.nextElementSibling.textContent = tier;
      (function step(t) {
        var k = Math.min(1, (t - start) / 900), e = 1 - Math.pow(1 - k, 3);
        el.textContent = (from + (target - from) * e).toFixed(1);
        if (k < 1) requestAnimationFrame(step);
      })(start);
    }
    roll(); if (!REDUCED) setInterval(function () { if (!document.hidden) roll(); }, 3800);
  }

  /* ---------- 6. 人數解鎖進度（主辦更新 lottery-stats.json） ---------- */
  function bonus() {
    fetch('lottery-stats.json?t=' + Math.floor(Date.now() / 300000), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (s) {
        var n = s && typeof s.participants === 'number' ? s.participants : null;
        if (n === null) return;
        $('bonusTxt').textContent = n >= 1000 ? '已解鎖！目前 ' + n + ' 人' : '目前 ' + n + ' / 1000 人，還差 ' + (1000 - n) + ' 人';
        setTimeout(function () { $('bonusBar').style.width = Math.min(100, n / 10) + '%'; }, 300);
        if (n >= 1000) $('bonusCard').classList.add('unlocked');
        var simN = $('simN'); if (simN) { simN.value = Math.max(5, Math.min(2000, Math.ceil(n / 5) * 5)); simN.dispatchEvent(new Event('input')); }
      })
      .catch(function () { /* 沒有統計時維持「人數統計中」 */ });
  }

  /* ---------- 7. 抽獎次數＋中獎率模擬 ---------- */
  var SIM_SRC = [
    'onmessage = function (e) {',
    '  var N = e.data.N, k = e.data.k, a = e.data.a, rounds = e.data.rounds, id = e.data.id;',
    '  var p = Math.max(0, Math.min(1, (a - 1) / 4)), base = [0, 0, 0, 0, 0, 0], C = [1, 4, 6, 4, 1];',
    '  for (var v = 1; v <= 5; v++) base[v] = Math.round((N - 1) * C[v - 1] * Math.pow(p, v - 1) * Math.pow(1 - p, 5 - v));',
    '  var prizes = ["mycard", "keycap", "badge", "badge"]; if (N >= 1000) prizes.push("bonus");',
    '  var win = { mycard: 0, keycap: 0, badge: 0, bonus: 0 }, any = 0, t0 = Date.now(), done = 0, chunk = 10000;',
    '  while (done < rounds) {',
    '    for (var r = 0; r < chunk; r++) {',
    '      var c = base.slice(), alive = true;',
    '      for (var i = 0; i < prizes.length && alive; i++) {',
    '        var pz = prizes[i], others = 0, ppl = 0;',
    '        for (v = 1; v <= 5; v++) { others += v * c[v]; ppl += c[v]; }',
    '        if (ppl === 0) { win[pz]++; any++; alive = false; break; }',
    '        var pYou = pz === "bonus" ? 1 / (ppl + 1) : k / (others + k);',
    '        if (Math.random() < pYou) { win[pz]++; any++; alive = false; break; }',
    '        if (pz === "bonus") { var q = Math.floor(Math.random() * ppl); for (v = 1; v <= 5; v++) { if (q < c[v]) { c[v]--; break; } q -= c[v]; } }',
    '        else { var w = Math.random() * others; for (v = 1; v <= 5; v++) { if (w < v * c[v]) { c[v]--; break; } w -= v * c[v]; } }',
    '      }',
    '    }',
    '    done += chunk;',
    '    postMessage({ id: id, done: done, rounds: rounds, ms: Date.now() - t0, any: any / done, mycard: win.mycard / done, keycap: win.keycap / done, badge: win.badge / done, bonus: win.bonus / done, hasBonus: N >= 1000 });',
    '  }',
    '};'
  ].join('\n');

  function calc() {
    var boxes = qa('.tasks input[data-t]'), invited = $('invited'), inv = 0, row = $('tixRow'), tixN = $('tixN'), tip = $('tixTip');
    for (var i = 0; i < 5; i++) { var t = document.createElement('span'); t.className = 'tk5'; t.textContent = i + 1; row.appendChild(t); }
    var tks = qa('.tk5', row);
    var worker = null, jobId = 0, timer = 0;
    try { worker = new Worker(URL.createObjectURL(new Blob([SIM_SRC], { type: 'text/javascript' }))); } catch (e) { worker = null; }
    if (worker) worker.onmessage = function (e) { if (e.data.id === jobId) paintSim(e.data); };

    // 第 4 項（邀請）：邀請人數＋被邀請的 1 抽，合計最多 3
    function invItem() { return Math.min(3, inv + (invited.checked ? 1 : 0)); }
    function tickets() { var n = 0; boxes.forEach(function (b) { if (b.checked) n++; }); return Math.min(5, n + invItem()); }
    function update() {
      var n = tickets();
      tks.forEach(function (t, i) { t.classList.toggle('on', i < n); });
      tixN.textContent = n;
      tip.textContent = n >= 5 ? '已經滿 5 次，中獎率拉到最高了！' : '再多 ' + (5 - n) + ' 次就滿了，每多 1 次中獎率都會提高。';
      $('invN').textContent = inv;
      $('invMinus').disabled = inv <= 0; $('invPlus').disabled = invItem() >= 3;
      qa('.task.inv')[0].classList.toggle('on', inv > 0);
      invited.closest('.task').classList.toggle('off', !invited.checked && inv >= 3);
      invited.disabled = !invited.checked && inv >= 3;
      clearTimeout(timer); timer = setTimeout(runSim, 160);
    }
    function runSim() {
      var N = +$('simN').value, a = +$('simA').value, k = tickets();
      $('simNOut').textContent = N; $('simAOut').textContent = a.toFixed(1);
      if (!worker) { $('simMeta').textContent = '這個瀏覽器不支援 Web Worker，無法模擬。'; return; }
      jobId++; worker.postMessage({ id: jobId, N: N, a: a, k: k, rounds: 200000 });
      $('simMeta').textContent = '模擬中…';
    }
    boxes.forEach(function (b) { b.addEventListener('change', update); });
    $('invMinus').addEventListener('click', function () { if (inv > 0) { inv--; update(); } });
    $('invPlus').addEventListener('click', function () { if (invItem() < 3) { inv++; update(); } });
    invited.addEventListener('change', update);
    $('simN').addEventListener('input', function (e) { if (e.isTrusted) $('simSrc').textContent = '（自訂）'; });
    ['simN', 'simA'].forEach(function (id) { $(id).addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(runSim, 120); $('simNOut').textContent = $('simN').value; $('simAOut').textContent = (+$('simA').value).toFixed(1); }); });
    update();
  }
  function paintSim(d) {
    $('pAny').textContent = pct(d.any);
    $('ringFg').style.strokeDashoffset = (326.7 * (1 - Math.min(1, d.any))).toFixed(1);
    qa('#bars li').forEach(function (li) {
      var k = li.getAttribute('data-k'), v = d[k], na = k === 'bonus' && !d.hasBonus;
      li.classList.toggle('na', na);
      li.querySelector('b').textContent = na ? '未解鎖' : pct(v);
      li.querySelector('s').style.width = na ? '0' : Math.max(1.5, Math.min(100, v / Math.max(d.any, 1e-9) * 100)) + '%';
    });
    $('simMeta').textContent = 'Web Worker：已模擬 ' + d.done.toLocaleString('en-US') + ' / ' + d.rounds.toLocaleString('en-US') + ' 場開獎，耗時 ' + d.ms + ' ms';
  }

  /* ---------- 8. 時程進度條 ---------- */
  function track() {
    var items = qa('#track li'), now = Date.now(), idx = -1;
    items.forEach(function (li, i) { if (T(li.getAttribute('data-at')) <= now) idx = i; });
    items.forEach(function (li, i) { li.classList.toggle('done', i < idx); li.classList.toggle('now', i === idx); });
    var frac = 0;
    if (idx >= 0 && idx < items.length - 1) {
      var a = T(items[idx].getAttribute('data-at')), b = T(items[idx + 1].getAttribute('data-at'));
      frac = (idx + Math.min(1, (now - a) / (b - a))) / (items.length - 1);
    } else if (idx >= items.length - 1) frac = 1;
    var fill = $('railFill'), go = function () { fill.style.width = (frac * 100).toFixed(2) + '%'; fill.style.setProperty('--fill', (frac * 100).toFixed(2) + '%'); };
    if ('IntersectionObserver' in window) { var io = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { go(); io.disconnect(); } }); io.observe($('track')); } else go();
  }

  /* ---------- 9. 燈箱 ---------- */
  /* ---------- 懶人包輪播：一排橫向，JS 慢慢自動捲（可滑、可按箭頭），複製一份做無縫循環 ---------- */
  function kit() {
    var box = $('kitList'), track = $('kitTrack'); if (!track) return;
    var originals = qa('button', track);
    originals.forEach(function (b) {
      var c = b.cloneNode(true); c.setAttribute('data-clone', ''); c.setAttribute('aria-hidden', 'true'); c.tabIndex = -1; track.appendChild(c);
    });
    var firstClone = track.querySelector('[data-clone]');
    var pos = 0, paused = false, resumeT = 0, visible = true, speed = REDUCED ? 0.25 : 0.5;
    function period() { return firstClone.offsetLeft - originals[0].offsetLeft; }
    function wrap() { var p = period(); if (p <= 0) return; if (box.scrollLeft >= p) box.scrollLeft -= p; else if (box.scrollLeft <= 0) box.scrollLeft += p; pos = box.scrollLeft; }
    function pause(ms) { paused = true; clearTimeout(resumeT); if (ms) resumeT = setTimeout(function () { paused = false; pos = box.scrollLeft; }, ms); }
    (function loop() {
      if (!paused && visible && !document.hidden) {
        if (Math.abs(box.scrollLeft - pos) > 3) pos = box.scrollLeft; // 使用者剛滑過，從目前位置接著捲
        pos += speed; box.scrollLeft = pos;
        if (pos >= period()) { pos -= period(); box.scrollLeft = pos; }
      }
      requestAnimationFrame(loop);
    })();
    box.addEventListener('scroll', function () { if (paused) wrap(); }, { passive: true });
    box.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') pause(); });
    box.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') pause(600); });
    box.addEventListener('touchstart', function () { pause(); }, { passive: true });
    box.addEventListener('touchend', function () { pause(2500); }, { passive: true });
    box.addEventListener('focusin', function () { pause(); });
    box.addEventListener('focusout', function () { pause(1500); });
    function step(dir) {
      pause(3000);
      var w = originals[0].offsetWidth + 16;
      if (dir < 0 && box.scrollLeft < w) box.scrollLeft += period();
      box.scrollBy({ left: dir * w, behavior: REDUCED ? 'auto' : 'smooth' });
    }
    $('kitPrev').addEventListener('click', function () { step(-1); });
    $('kitNext').addEventListener('click', function () { step(1); });
    if ('IntersectionObserver' in window) new IntersectionObserver(function (es) { visible = es[0].isIntersecting; }).observe(box);
  }

  function lightbox() {
    var dlg = $('lb'); if (!dlg || !dlg.showModal) return;
    qa('#kitList button').forEach(function (b) {
      b.addEventListener('click', function () {
        $('lbImg').src = b.getAttribute('data-src'); $('lbImg').alt = b.getAttribute('data-name');
        $('lbDl').href = b.getAttribute('data-src'); $('lbDl').setAttribute('download', '鳴潮4.0抽獎_' + b.getAttribute('data-name') + '.webp');
        dlg.showModal();
      });
    });
    $('lbClose').addEventListener('click', function () { dlg.close(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
  }

  /* ---------- 10. 彩帶 ---------- */
  function confetti() {
    if (REDUCED) return;
    var c = $('confetti'), g = c.getContext('2d'), dpr = Math.min(2, window.devicePixelRatio || 1);
    c.width = innerWidth * dpr; c.height = innerHeight * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0);
    var cols = ['#f5c451', '#ee5a52', '#5ad1d8', '#f4a7c8', '#ffffff'], ps = [];
    for (var i = 0; i < 170; i++) ps.push({ x: innerWidth / 2, y: innerHeight * 0.6, vx: (Math.random() - 0.5) * 16, vy: -Math.random() * 16 - 6, r: Math.random() * Math.PI, vr: (Math.random() - 0.5) * 0.4, w: 6 + Math.random() * 6, h: 8 + Math.random() * 8, c: cols[i % cols.length] });
    var t0 = performance.now();
    (function f(t) {
      g.clearRect(0, 0, innerWidth, innerHeight);
      ps.forEach(function (p) { p.vy += 0.42; p.vx *= 0.99; p.x += p.vx; p.y += p.vy; p.r += p.vr; g.save(); g.translate(p.x, p.y); g.rotate(p.r); g.fillStyle = p.c; g.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); g.restore(); });
      if (t - t0 < 2800) requestAnimationFrame(f); else g.clearRect(0, 0, innerWidth, innerHeight);
    })(t0);
  }

  /* ---------- 11. 回報表單 ---------- */
  var PROFILE_KEY = 'gamezh.lottery.profile', SENT_KEY = 'gamezh.lottery.sent';
  var TYPES = {
    basic: { label: '① 基本參加', shot: true, color: '#f5c451', hint: '聲骸評分截圖，要看得到工具介面和遊戲 UID' },
    share: { label: '② 社群分享', shot: true, color: '#5cc8ff', hint: '貼文截圖，要看得到讚數（滿 20 讚）' },
    survey: { label: '③ 填寫問卷', shot: true, color: '#3fd28c', hint: '問卷填完後的完成畫面' },
    other: { label: '⑤ 其他／補件', shot: false, color: '#a3a6b6', hint: '依公告需要的截圖（選填）' }
  };
  var ERR = {
    closed: '目前不在網站回報開放時間（12/12 00:00 ～ 12/31 23:59）。', captcha: '人機驗證沒有通過，請重新驗證後再送出。',
    rate: '送出太頻繁了，請等 30 秒再試。', daily: '今天的送出次數已達上限，請明天再試，或改到 Discord 留言回報。',
    image: '只接受 JPG、PNG、WebP 圖片。', files: '最多 2 張圖片。', 'file size': '圖片太大了，請換一張或裁切後再上傳。',
    'too large': '圖片太大了，請換一張或裁切後再上傳。', origin: '請從 GAMEZH 官方網站送出。'
  };
  var FIELD = {
    nickname: '請填群組暱稱（32 字以內）。', discord: '請填 Discord 帳號。', uid: 'UID 要是 8～10 位數字。', inviter: '邀請人暱稱太長了。', joined: '被邀請要 12/12（含）以後入群才算，請勾選確認；不是的話請把邀請人清空。',
    platform: '請選擇發文平台。', post_url: '貼文連結要是 https:// 開頭的網址。', note: '備註太長了（300 字以內）。', shot: '這一項需要附上截圖。', type: '請選擇回報項目。'
  };
  var form, files = [], openedAt = Date.now(), tsWidget = null, tsToken = '', needCaptcha = false, sending = false;

  function curType() { var r = form.querySelector('input[name=type]:checked'); return r ? r.value : 'basic'; }
  function setMsg(t, k) { var m = $('msg'); m.textContent = t || ''; m.className = 'msg' + (k ? ' ' + k : ''); }
  function canSubmit() { $('submit').disabled = sending || !$('agree').checked || (needCaptcha && !tsToken); }
  function applyType() {
    var t = curType();
    qa('[data-for]', form).forEach(function (b) { b.hidden = b.getAttribute('data-for') !== t; });
    $('shotReq').hidden = !TYPES[t].shot; $('shotHint').textContent = TYPES[t].hint;
    preview();
  }

  function preview() {
    var t = curType(), v = function (id) { return $(id).value.trim(); };
    var ph = function (s, p) { return s ? esc(s) : '<span class="ph">' + p + '</span>'; };
    $('pvEmbed').style.borderLeftColor = TYPES[t].color;
    $('pvTitle').textContent = TYPES[t].label + '｜' + (v('nickname') || '（群組暱稱）');
    var f = [['群組暱稱', ph(v('nickname'), '未填')], ['Discord', ph(v('discord'), '未填')], ['UID', v('uid') ? '<code>' + esc(v('uid')) + '</code>' : '<span class="ph">未填</span>']];
    if (t === 'basic') f.push(['邀請人', v('inviter') ? esc(v('inviter')) : '（無）']);
    var nt = noteText(t);
    if (t === 'share') { f.push(['平台', ph(v('platform'), '未選')]); f.push(['貼文連結', ph(v('post_url'), '（未附）'), 1]); }
    if (nt) f.push(['備註', esc(nt), 1]);
    f.push(['國家', '<span class="ph">自動</span>']); f.push(['來源代碼', '<span class="ph">自動產生</span>']);
    $('pvFields').innerHTML = f.map(function (x) { return '<div' + (x[2] ? ' class="wide"' : '') + '><b>' + x[0] + '</b><span>' + x[1] + '</span></div>'; }).join('');
    $('pvImg').innerHTML = files.length ? '<img src="' + files[0].preview + '" alt="">' : '<span>' + (TYPES[t].shot ? '截圖會顯示在這裡' : '（這項可以不附圖）') + '</span>';
    var d = new Date(); $('pvTime').textContent = '今天 ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  // 圖片：縮到長邊 2000px、轉 JPEG（同時去掉 EXIF 拍攝資訊）
  function compress(file) {
    return new Promise(function (resolve) {
      if (!/^image\/(jpeg|png|webp)$/.test(file.type)) return resolve(null);
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () {
        var k = Math.min(1, 2000 / Math.max(img.naturalWidth, img.naturalHeight)), c = document.createElement('canvas');
        c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
        var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (b) { resolve(b && b.size < file.size * 1.2 ? b : file); }, 'image/jpeg', 0.88);
      };
      img.onerror = function () { URL.revokeObjectURL(url); resolve(null); };
      img.src = url;
    });
  }
  function renderThumbs() {
    var box = $('thumbs'); box.innerHTML = '';
    files.forEach(function (f, i) {
      var d = document.createElement('div'), im = document.createElement('img'), b = document.createElement('button');
      im.src = f.preview; im.alt = '截圖 ' + (i + 1);
      b.type = 'button'; b.textContent = '×'; b.setAttribute('aria-label', '移除截圖 ' + (i + 1));
      b.onclick = function () { URL.revokeObjectURL(f.preview); files.splice(i, 1); renderThumbs(); };
      d.appendChild(im); d.appendChild(b); box.appendChild(d);
    });
    preview();
  }
  function addFiles(list) {
    var arr = Array.prototype.slice.call(list || []).filter(function (f) { return f && /^image\//.test(f.type); });
    if (!arr.length) return;
    var room = 2 - files.length;
    if (room <= 0) { setMsg('最多 2 張圖片。', 'err'); return; }
    setMsg('處理圖片中…');
    Promise.all(arr.slice(0, room).map(compress)).then(function (out) {
      var bad = 0;
      out.forEach(function (b) { if (!b || b.size > 4 * 1024 * 1024) { bad++; return; } files.push({ blob: b, preview: URL.createObjectURL(b) }); });
      renderThumbs();
      setMsg(bad ? '有 ' + bad + ' 張圖片格式不支援或太大，已略過（只收 JPG、PNG、WebP）。' : (arr.length > room ? '最多 2 張，多的已略過。' : ''), bad || arr.length > room ? 'err' : '');
    });
  }

  function sentList() { try { return JSON.parse(ls(SENT_KEY) || '[]'); } catch (e) { return []; } }
  function renderSent() {
    var list = sentList(), ul = $('sent');
    if (!list.length) { ul.innerHTML = '<li><span>還沒有回報紀錄</span></li>'; return; }
    ul.innerHTML = list.slice(-8).reverse().map(function (r) {
      var d = new Date(r.at);
      return '<li>' + esc((TYPES[r.type] || {}).label || r.type) + '<span>UID ' + esc(r.uid) + '・' + (d.getMonth() + 1) + '/' + d.getDate() + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes()) + '</span></li>';
    }).join('');
  }

  // 被邀請者的入群聲明放進備註，主辦在 Discord 一眼看到（Worker 不用改）
  function noteText(t) {
    var n = $('note').value.trim();
    if (t === 'basic' && $('inviter').value.trim() && $('joined').checked) n = ('【被邀請・12/12 後入群】' + n).slice(0, 300);
    return n;
  }
  function syncJoined() { $('joinedRow').hidden = !$('inviter').value.trim(); }

  function validate() {
    var t = curType(), bad = null, v = function (id) { return $(id).value.trim(); };
    ['nickname', 'discord', 'uid', 'platform', 'post_url'].forEach(function (k) { $(k).classList.remove('bad'); });
    if (!v('nickname') || v('nickname').length > 32) bad = 'nickname';
    else if (v('discord').length < 2) bad = 'discord';
    else if (!/^\d{8,10}$/.test(v('uid'))) bad = 'uid';
    else if (t === 'share' && !v('platform')) bad = 'platform';
    else if (t === 'share' && v('post_url') && !/^https?:\/\/\S+$/i.test(v('post_url'))) bad = 'post_url';
    else if (t === 'basic' && v('inviter') && !$('joined').checked) bad = 'joined';
    else if (TYPES[t].shot && !files.length) bad = 'shot';
    if (!bad) return true;
    if (bad === 'shot') $('drop').scrollIntoView({ block: 'center', behavior: REDUCED ? 'auto' : 'smooth' });
    else { $(bad).classList.add('bad'); $(bad).focus(); }
    setMsg(FIELD[bad], 'err');
    return false;
  }

  function submit(e) {
    e.preventDefault();
    if (sending || !validate()) return;
    var t = curType(), fd = new FormData(), v = function (id) { return $(id).value.trim(); };
    fd.append('type', t); fd.append('nickname', v('nickname')); fd.append('discord', v('discord')); fd.append('uid', v('uid'));
    if (t === 'basic') fd.append('inviter', v('inviter'));
    if (t === 'share') { fd.append('platform', v('platform')); fd.append('post_url', v('post_url')); }
    fd.append('note', noteText(t));
    fd.append('website', form.querySelector('[name=website]').value);
    fd.append('elapsed', String(Date.now() - openedAt));
    if (tsToken) fd.append('cf-turnstile-response', tsToken);
    files.forEach(function (f, i) { fd.append('shot', f.blob, 'shot' + (i + 1) + '.jpg'); });

    sending = true; canSubmit(); setMsg('送出中…');
    fetch(API, { method: 'POST', body: fd, mode: 'cors', credentials: 'omit' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, j: j }; }); })
      .then(function (res) {
        if (res.status === 200 && res.j.ok) {
          ls(PROFILE_KEY, JSON.stringify({ nickname: v('nickname'), discord: v('discord'), uid: v('uid') }));
          var list = sentList(); list.push({ type: t, uid: v('uid'), at: Date.now() }); ls(SENT_KEY, JSON.stringify(list.slice(-30)));
          renderSent();
          files.forEach(function (f) { URL.revokeObjectURL(f.preview); }); files = []; renderThumbs();
          ['note', 'inviter', 'post_url'].forEach(function (id) { $(id).value = ''; }); $('joined').checked = false; syncJoined();
          preview(); confetti();
          setMsg('已送出「' + TYPES[t].label + '」！主辦核對後會在群內公布，同一項不用重複回報。', 'ok');
        } else {
          var j = res.j || {};
          setMsg((j.error === 'field' ? FIELD[j.field] : ERR[j.error]) || '目前無法送出，請稍後再試，或改到 Discord 活動貼文留言回報。', 'err');
        }
      })
      .catch(function () { setMsg('連線失敗，請檢查網路後再試，或改到 Discord 活動貼文留言回報。', 'err'); })
      .then(function () {
        sending = false;
        if (tsWidget !== null && window.turnstile) { tsToken = ''; window.turnstile.reset(tsWidget); } // token 只能用一次
        canSubmit();
      });
  }

  function loadTurnstile(sitekey) {
    needCaptcha = true; canSubmit();
    window.gzTurnstileReady = function () {
      tsWidget = window.turnstile.render('#ts', {
        sitekey: sitekey, action: 'lottery', theme: 'light', language: 'zh-tw',
        callback: function (tok) { tsToken = tok; canSubmit(); },
        'expired-callback': function () { tsToken = ''; canSubmit(); },
        'error-callback': function () { tsToken = ''; canSubmit(); setMsg('人機驗證載入失敗，請重新整理頁面。', 'err'); }
      });
    };
    var s = document.createElement('script');
    s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=gzTurnstileReady';
    s.async = true; s.defer = true; document.head.appendChild(s);
  }
  function closeForm(text) {
    $('formSlot').innerHTML = '<div class="closed">' + esc(text) + '<br><br><a href="https://discord.gg/WWewHKwMwa" target="_blank" rel="noopener">前往 Discord 活動貼文 →</a></div>';
  }

  function formInit() {
    form = $('lf'); if (!form) return;
    renderSent();
    try { var p = JSON.parse(ls(PROFILE_KEY) || '{}'); ['nickname', 'discord', 'uid'].forEach(function (k) { if (p[k]) $(k).value = p[k]; }); } catch (e) { /* 沒存過 */ }
    applyType();
    qa('input[name=type]', form).forEach(function (r) { r.addEventListener('change', function () { applyType(); setMsg(''); }); });
    form.addEventListener('input', preview);
    form.addEventListener('change', preview);
    $('inviter').addEventListener('input', syncJoined);
    $('agree').addEventListener('change', canSubmit);
    $('shot').addEventListener('change', function () { addFiles(this.files); this.value = ''; });
    var drop = $('drop');
    ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (e) { addFiles(e.dataTransfer && e.dataTransfer.files); });
    drop.setAttribute('tabindex', '0');
    drop.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('shot').click(); } });
    document.addEventListener('paste', function (e) {
      if (!form.isConnected || !e.clipboardData) return;
      var imgs = Array.prototype.slice.call(e.clipboardData.files || []);
      if (imgs.length) { e.preventDefault(); addFiles(imgs); }
    });
    $('uid').addEventListener('input', function () { this.value = this.value.replace(/\D/g, '').slice(0, 10); });
    form.addEventListener('submit', submit);

    var now = Date.now();
    if (now < OPEN_AT) return closeForm('網站回報會在 12/12 00:00 開放。');
    if (now >= CLOSE_AT) return closeForm('網站回報已在 12/31 23:59 截止，感謝參加！');
    // 先問伺服器；回報功能還沒上線或連不到時，收起表單請大家改用 Discord 留言
    var slot = $('formSlot'); slot.style.visibility = 'hidden';
    fetch(API, { method: 'GET', mode: 'cors', credentials: 'omit' })
      .then(function (r) { if (!r.ok) throw new Error('http ' + r.status); return r.json(); })
      .then(function (c) {
        slot.style.visibility = '';
        if (!c || c.open !== true) return closeForm('網站回報目前沒有開放。');
        if (c.sitekey) loadTurnstile(c.sitekey);
      })
      .catch(function () { slot.style.visibility = ''; closeForm('網站回報準備中，現在請先到 Discord 活動貼文留言回報（方式 A），一樣算數。'); });
  }

  /* ---------- 邀請訊息：複製或用系統分享 ---------- */
  function invite() {
    var nick = $('invNick'); if (!nick) return;
    var url = 'https://992851qaz-bot.github.io/-/lottery.html';
    try { var p = JSON.parse(ls(PROFILE_KEY) || '{}'); if (p.nickname) nick.value = p.nickname; } catch (e) { /* 沒存過 */ }
    function text() {
      var n = nick.value.trim() || '（你的群組暱稱）';
      return '鳴潮 4.0 開服慶抽獎！截一張聲骸評分圖就能抽愛彌絲 2 週年官方限量鍵帽，還有鎖暝徽章、MyCard 150 點，完全免費。\n' +
        '進群開通 GameZH HUD 後回報時寫「邀請人：' + n + '」，我們兩個都多 1 抽 🎁（限 12/12 以後新入群）\n' + url;
    }
    function paint() { $('invMsg').textContent = text(); }
    nick.addEventListener('input', paint); paint();
    $('invCopy').addEventListener('click', function () {
      var done = function () { $('invOk').textContent = '已複製！貼給朋友就可以了。'; };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text()).then(done, fallback); else fallback();
      function fallback() { var t = document.createElement('textarea'); t.value = text(); document.body.appendChild(t); t.select(); try { document.execCommand('copy'); done(); } catch (e) { $('invOk').textContent = '複製失敗，請手動選取上面的文字。'; } t.remove(); }
    });
    if (navigator.share) {
      $('invShare').hidden = false;
      $('invShare').addEventListener('click', function () { navigator.share({ title: '鳴潮 4.0 開服慶抽獎', text: text() }).catch(function () {}); });
    }
  }

  function init() {
    invite(); kit(); rays(); reveal(); tilt(); countdown(); scorePop(); calc(); track(); lightbox(); bonus(); formInit();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

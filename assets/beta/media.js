/* 圖片與 GIF：直接畫在 canvas，不靠截圖。每種圖都是「畫第 t 刻的樣子」的函式（t 從 0 到 1），
   靜態圖就是 t = 1，GIF 就是把 0 到 1 逐格畫出來再編碼。編碼器在這個檔案裡，不用另外下載程式 */
(function () {
  'use strict';
  const { T, ui } = GZ;
  const { esc, $, icon, fmt, roleName, stat, statKey, splitCost, grade, grades, isWw, totalNum, totalText, echoText, evaluate, echoPct, tier, toast } = ui;
  const INK = '#14161b';
  const set = Object.assign({ name: true, uid: false, kind: 'card', gif: false, look: 'dark', fx: 'burst' }, GZ.read('gzbeta_share', {}));
  const keep = () => GZ.write('gzbeta_share', set);
  let backdrop = null; // 使用者自己選的背景圖，只留在記憶體，不存也不上傳

  /* ---- 素材 ---- */
  const pics = new Map();
  const direct = (url) => new Promise((resolve, reject) => { const im = new Image(), timer = setTimeout(() => { im.src = ''; reject(new Error('Timeout')); }, 6000); im.crossOrigin = 'anonymous'; im.onload = () => { clearTimeout(timer); resolve(im); }; im.onerror = () => { clearTimeout(timer); reject(new Error('Load fail')); }; im.src = url; });
  const pic = (url) => { if (!url) return Promise.resolve(null); if (!pics.has(url)) pics.set(url, direct(url).catch(() => loadImage(url)).catch(() => { pics.delete(url); return null; })); return pics.get(url); };
  const first = async (urls) => { for (const u of urls) { const p = await pic(u); if (p) return p; } return null; };
  function colors(look) { // 直接讀樣式表的變數，圖片配色才會和網站一致
    const el = document.createElement('i'); el.dataset.theme = look; el.hidden = true; document.body.append(el);
    const css = getComputedStyle(el), out = {}; for (const k of ['bg', 'p1', 'p2', 'p3', 'line', 't', 't2', 't3', 'ac', 'you', 'warn', 'good', 'mute', 'g0', 'g1', 'g2', 'g3', 'g4', 'g5']) out[k] = css.getPropertyValue('--' + k).trim();
    el.remove(); return out;
  }

  /* ---- 動畫特效：只影響 GIF 和預覽，t = 1 時一定和靜態圖相同 ---- */
  const FX = [['burst', '抽卡光效', 'Pull reveal'], ['flip', '翻牌', 'Card flip'], ['fade', '淡入', 'Fade in']], INTRO = 1.3;

  /* ---- 畫筆 ---- */
  const clamp = (v) => Math.max(0, Math.min(1, v)), ease = (v) => 1 - (1 - clamp(v)) ** 3, part = (t, a, b) => ease((t - a) / (b - a));
  const FONT = '"Microsoft JhengHei UI","PingFang TC","Noto Sans TC",sans-serif';
  function pen(canvas, W, H, scale, look, fx = 'fade') {
    const w = Math.round(W * scale), h = Math.round(H * scale);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const c = canvas.getContext('2d', { willReadFrequently: scale < 1 }), col = colors(look);
    c.setTransform(scale, 0, 0, scale, 0, 0); c.globalAlpha = 1;
    c.fillStyle = col.bg; c.fillRect(0, 0, W, H);
    if (backdrop) { const k = Math.max(W / backdrop.width, H / backdrop.height), bw = backdrop.width * k, bh = backdrop.height * k; c.drawImage(backdrop, (W - bw) / 2, (H - bh) / 2, bw, bh); c.globalAlpha = .55; c.fillRect(0, 0, W, H); c.globalAlpha = 1; }
    const p = {
      c, col, W, H,
      text(s, x, y, size, color, { w: weight = 400, a = 'left', max } = {}) { c.font = `${weight} ${size}px ${FONT}`; c.fillStyle = color; c.textAlign = a; let t = String(s); if (max && c.measureText(t).width > max) { while (t.length > 1 && c.measureText(t + '…').width > max) t = t.slice(0, -1); t += '…'; } c.fillText(t, x, y); return c.measureText(t).width; },
      box(x, y, bw, bh, r, color) { if (bw <= 0 || bh <= 0) return; c.fillStyle = color; c.beginPath(); c.roundRect(x, y, bw, bh, Math.min(r, bw / 2, bh / 2)); c.fill(); },
      panel(x, y, bw, bh, r) { const a = c.globalAlpha; if (backdrop) c.globalAlpha = a * .84; p.box(x, y, bw, bh, r, col.p1); c.globalAlpha = a; },
      face(im, x, y, s, r, name) { p.box(x, y, s, s, r, col.p3); if (!im) return p.text(String(name || '?').slice(0, 1), x + s / 2, y + s * .66, s * .45, col.t3, { w: 700, a: 'center' }); c.save(); c.beginPath(); c.roundRect(x, y, s, s, r); c.clip(); c.drawImage(im, x, y, s, s); c.restore(); },
      badge(g, x, y, bw, bh, size, label = g.letter) { p.box(x, y, bw, bh, bh * .22, col[g.cls]); p.text(label, x + bw / 2, y + bh * .5 + size * .36, size, INK, { w: 800, a: 'center' }); },
      bands(x0, x1, y, h2, pct, size) {
        const gr = grade(pct), list = [...grades()].reverse(), at = (v) => x0 + (x1 - x0) * v / 100;
        list.forEach(([min, letter, zh], i) => { const a = at(min), z = at(i < list.length - 1 ? list[i + 1][0] : 100) - 3, on = min === gr.min; c.fillStyle = on ? col[gr.cls] : col.p3; c.fillRect(a, y, z - a, h2); p.text(isWw() || z - a < size * 3.4 ? letter : T(zh, letter), (a + z) / 2, y + h2 / 2 + size * .36, size, on ? INK : col.t2, { a: 'center', w: on ? 700 : 400 }); });
        const x = at(pct); c.fillStyle = col.t; c.beginPath(); c.moveTo(x, y - 2); c.lineTo(x - 11, y - 20); c.lineTo(x + 11, y - 20); c.fill();
      },
      score(pct, x, y, size) { const unit = p.text(isWw() ? ' / 250' : '%', x, y, size * (isWw() ? .3 : .42), col.t2, { w: 700, a: 'right' }); p.text(totalNum(pct), x - unit - 6, y, size, col.t, { w: 800, a: 'right' }); },
      sub(s, ev, x, y, bw, size, show) {
        const key = statKey(s), live = !ev.weights || ev.weights[key] > 0, t = tier(key, s.val), color = live ? col.t : col.t3, gap = 3, one = t.of ? (bw - gap * (t.of - 1)) / t.of : 0;
        p.text(stat(key), x, y, size, color, { max: bw - size * 4 }); p.text(s.val, x + bw, y, size, color, { a: 'right', w: 600 });
        for (let q = 0; q < t.of; q++) { c.fillStyle = col.p3; c.fillRect(x + q * (one + gap), y + size * .46, one, 6); if (q < t.at * show) { c.fillStyle = live ? col.you : col.mute; c.fillRect(x + q * (one + gap), y + size * .46, one, 6); } }
      },
      foot(note = '') { p.text(`GAMEZH 鳴潮聲骸分析　${T('評分標準', 'Scoring')}：${isWw() ? 'WWUID' : 'GAME ZH'}${note}`, 40, H - 28, 22, backdrop ? col.t : col.t3); p.text('992851qaz-bot.github.io/-/', W - 40, H - 28, 22, backdrop ? col.t : col.t3, { a: 'right' }); },
      /* 一張卡進場。v：0 到 1；翻牌時前半段是卡背，後半段才是內容 */
      enter(v, x, y, bw, bh, draw) {
        if (fx !== 'flip') return p.fade(v, 40, draw);
        if (v <= 0) return;
        const turn = Math.cos(Math.PI * (1 - v)), cx = x + bw / 2;
        c.save(); c.translate(cx, 0); c.scale(Math.max(.01, Math.abs(turn)), 1); c.translate(-cx, 0);
        if (turn > 0) draw(); else { p.box(x, y, bw, bh, 18, col.p3); c.strokeStyle = col.ac; c.lineWidth = 3; c.beginPath(); c.roundRect(x + 12, y + 12, bw - 24, bh - 24, 12); c.stroke(); p.star(cx, y + bh / 2, Math.min(bw, bh) * .2, col.ac); }
        c.restore();
      },
      star(x, y, r, color) { c.fillStyle = color; c.beginPath(); for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4 - Math.PI / 2, k = i % 2 ? r * .28 : r; c.lineTo(x + Math.cos(a) * k, y + Math.sin(a) * k); } c.fill(); },
      /* 一道光掃過面板，放在動畫快結束的時候 */
      shine(t, x, y, bw, bh, r) {
        const v = (t - .68) / .3; if (fx === 'fade' || v <= 0 || v >= 1) return;
        const at = x - 260 + (bw + 520) * v, g = c.createLinearGradient(at - 130, 0, at + 130, 0); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(.5, 'rgba(255,255,255,.34)'); g.addColorStop(1, 'rgba(255,255,255,0)');
        c.save(); c.beginPath(); c.roundRect(x, y, bw, bh, r); c.clip(); c.transform(1, 0, -.35, 1, (y + bh / 2) * .35, 0); c.fillStyle = g; c.fillRect(at - 130, y - 20, 260, bh + 40); c.restore();
      },
      /* 抽卡開場：流星落到中央、光圈炸開，顏色是這次的等級色 */
      intro(v, color) {
        const cx = W / 2, cy = H / 2, R = Math.hypot(W, H) / 2, fall = clamp(v / .5), boom = ease((v - .5) / .5);
        c.fillStyle = '#0a0c12'; c.fillRect(0, 0, W, H);
        for (let i = 0; i < 70; i++) { c.globalAlpha = .25 + .5 * ((i * 37) % 10) / 10; c.fillStyle = '#cfd8ea'; const s = 2 + (i % 3); c.fillRect((i * 397) % W, (i * 613) % H, s, s); }
        c.globalAlpha = 1;
        if (v < .55) {
          const k = fall * fall, x = W * .95 + (cx - W * .95) * k, y = -H * .05 + (cy + H * .05) * k, tx = x + W * .3 * (1 - k * .4), ty = y - H * .36 * (1 - k * .4), g = c.createLinearGradient(x, y, tx, ty);
          g.addColorStop(0, color); g.addColorStop(1, 'rgba(10,12,18,0)'); c.strokeStyle = g; c.lineWidth = 16; c.lineCap = 'round'; c.beginPath(); c.moveTo(x, y); c.lineTo(tx, ty); c.stroke(); p.star(x, y, 46, '#ffffff');
        }
        if (boom > 0) {
          for (let i = 0; i < 16; i++) { const a = i * Math.PI / 8 + boom * .35, w = i % 2 ? .035 : .075; c.globalAlpha = .55 * (1 - boom * .3); c.fillStyle = color; c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(a - w) * R * boom, cy + Math.sin(a - w) * R * boom); c.lineTo(cx + Math.cos(a + w) * R * boom, cy + Math.sin(a + w) * R * boom); c.fill(); }
          c.globalAlpha = 1; c.fillStyle = color; c.beginPath(); c.arc(cx, cy, R * boom * boom, 0, 7); c.fill(); c.globalAlpha = .55; c.fillStyle = '#ffffff'; c.beginPath(); c.arc(cx, cy, R * boom ** 4, 0, 7); c.fill(); c.globalAlpha = 1;
        }
      },
      sparks(v, color) {
        if (v <= 0 || v >= 1) return; const R = Math.hypot(W, H) * .55;
        for (let i = 0; i < 46; i++) { const a = i * 2.39996, d = R * (.25 + .75 * ((i * 53) % 46) / 46) * ease(v); c.globalAlpha = (1 - v) ** 1.5; p.star(W / 2 + Math.cos(a) * d, H / 2 + Math.sin(a) * d + 120 * v * v, 10 + (i % 5) * 5, i % 3 ? color : '#ffffff'); }
        c.globalAlpha = 1;
      },
      fade(v, dy, draw) { if (v <= 0) return; c.save(); c.globalAlpha = v; c.translate(0, dy * (1 - v)); draw(); c.restore(); },
    };
    return p;
  }
  const custom = (ev) => (ev.build && ev.build.isCustom ? T('（自訂權重）', ' (custom weights)') : '');
  const whoText = (g) => [set.name && g.player, set.uid && g.uid && 'UID ' + g.uid].filter(Boolean).join('　');
  const chainText = (n) => T(`${n} 鏈`, `S${n}`);
  const cardArt = async (item) => { const [face, ...sets] = await Promise.all([first(ui.roleUrls(item.global.role)), ...item.echoes.map((e) => first(ui.setUrls(splitCost(e).set)))]); return { face, sets }; };

  /* ---- 橫式角色卡 ---- */
  const card = {
    size: () => [1600, 900], secs: 2, load: cardArt,
    draw(p, item, art, t) {
      const { c, col } = p, ev = evaluate(item), g = item.global, pct = ev.pct * part(t, 0, .6), gr = grade(pct);
      p.panel(40, 40, 1520, 330, 24); p.face(art.face, 70, 70, 270, 24, g.role);
      p.text(roleName(g.role), 380, 140, 62, col.t, { w: 800, max: 560 });
      p.text(`${g.weapon || ''}　${chainText(ev.chain)}`, 382, 192, 28, col.t2, { max: 560 });
      const who = whoText(g); if (who) p.text(who, 382, 236, 24, col.t3, { max: 560 });
      p.score(pct, 1520, 168, 132); p.badge(gr, 1330, 192, 190, 46, 26, `${gr.letter}　${gr.name}`); p.bands(382, 1520, 306, 34, pct, 19); p.shine(t, 40, 40, 1520, 330, 24);
      const n = item.echoes.length || 1, gap = 16, cw = Math.min(400, (1520 - gap * (n - 1)) / n), weak = GZ.weakest(ev);
      item.echoes.forEach((e, i) => p.enter(part(t, .2 + i * .1, .5 + i * .1), 40 + i * (cw + gap), 394, cw, 436, () => {
        const x = 40 + i * (cw + gap), top = 394, r = ev.echoes[i], k = splitCost(e), im = art.sets[i], show = part(t, .35 + i * .1, .6 + i * .1); p.panel(x, top, cw, 436, 18);
        if (im) c.drawImage(im, x + 18, top + 18, 34, 34); p.text(sonataName(k.set), x + (im ? 60 : 20), top + 42, 20, col.t2, { max: cw - 130 }); p.text(k.cost + 'C', x + cw - 18, top + 43, 24, col.t, { a: 'right', w: 800 });
        p.text(stat(GZ.mainKey(e)), x + 20, top + 92, 27, col.t, { w: 700, max: cw - 40 });
        (e.subs || []).slice(0, 5).forEach((s, j) => p.sub(s, ev, x + 20, top + 136 + j * 47, cw - 38, 21, show));
        if (r) { p.text(echoText(r), x + 20, top + 412, 30, col.t, { w: 700 }); p.badge(grade(echoPct(r)), x + cw - 66, top + 382, 48, 38, 24); if (i === weak && n > 1) { c.strokeStyle = col.warn; c.lineWidth = 2; c.beginPath(); c.roundRect(x + 1, top + 1, cw - 2, 434, 18); c.stroke(); } }
      }));
      p.foot(custom(ev));
    },
  };
  /* ---- 直式角色卡：手機限時動態的比例 ---- */
  const tall = {
    size: () => [1080, 1920], secs: 2, load: cardArt,
    draw(p, item, art, t) {
      const { c, col } = p, ev = evaluate(item), g = item.global, pct = ev.pct * part(t, 0, .6), gr = grade(pct);
      p.panel(40, 40, 1000, 440, 28); p.face(art.face, 72, 72, 230, 26, g.role);
      p.text(roleName(g.role), 334, 134, 58, col.t, { w: 800, max: 670 }); p.text(`${g.weapon || ''}　${chainText(ev.chain)}`, 336, 184, 28, col.t2, { max: 670 });
      const who = whoText(g); if (who) p.text(who, 336, 226, 24, col.t3, { max: 670 });
      p.score(pct, 1006, 356, 116); p.badge(gr, 336, 300, 210, 52, 28, `${gr.letter}　${gr.name}`); p.bands(72, 1006, 412, 38, pct, 21); p.shine(t, 40, 40, 1000, 440, 28);
      const weak = GZ.weakest(ev), n = item.echoes.length;
      item.echoes.slice(0, 5).forEach((e, i) => p.enter(part(t, .2 + i * .1, .5 + i * .1), 40, 500 + i * 270, 1000, 254, () => {
        const y = 500 + i * 270, r = ev.echoes[i], k = splitCost(e), im = art.sets[i], show = part(t, .35 + i * .1, .6 + i * .1); p.panel(40, y, 1000, 254, 22);
        p.text(k.cost + 'C', 72, y + 62, 40, col.t, { w: 800 }); if (im) c.drawImage(im, 150, y + 26, 44, 44);
        p.text(stat(GZ.mainKey(e)), 72, y + 116, 30, col.t, { w: 700, max: 290 }); p.text(sonataName(k.set), 72, y + 154, 22, col.t2, { max: 290 });
        if (r) { p.text(echoText(r), 72, y + 218, 40, col.t, { w: 800 }); p.badge(grade(echoPct(r)), 270, y + 184, 62, 44, 27); }
        (e.subs || []).slice(0, 5).forEach((s, j) => p.sub(s, ev, 396, y + 42 + j * 45, 612, 24, show));
        if (r && i === weak && n > 1) { c.strokeStyle = col.warn; c.lineWidth = 2; c.beginPath(); c.roundRect(41, y + 1, 998, 252, 22); c.stroke(); }
      }));
      p.text(`GAMEZH　${isWw() ? 'WWUID' : 'GAME ZH'}${custom(ev)}`, 40, 1892, 24, backdrop ? col.t : col.t3); p.text('992851qaz-bot.github.io/-/', 1040, 1892, 24, backdrop ? col.t : col.t3, { a: 'right' });
    },
  };
  /* ---- 全角色總表 ---- */
  const COL = 4, CELL = 136;
  const team = () => GZ.roster(GZ.uid()).map((h) => ({ h, ev: evaluate(h) })).filter((x) => !x.ev.missing).sort((a, b) => b.ev.pct - a.ev.pct).slice(0, 60);
  const roster = {
    size: () => [1600, 200 + Math.ceil(team().length / COL) * CELL + 74], secs: 2, load: async () => ({ faces: await Promise.all(team().map((x) => first(ui.roleUrls(x.h.global.role)))) }),
    ok: () => team().length > 0, why: () => T('先載入 UID，才有角色可以排', 'Load your UID first'),
    draw(p, item, art, t) {
      const { col } = p, list = team(), g = list[0].h.global, avg = list.reduce((n, x) => n + x.ev.pct, 0) / list.length;
      p.text(set.name && g.player ? T(`${g.player} 的角色`, `${g.player}’s characters`) : T('我的角色', 'My characters'), 40, 96, 54, col.t, { w: 800, max: 900 });
      p.text([set.uid && g.uid && 'UID ' + g.uid, T(`${list.length} 個角色`, `${list.length} characters`), new Date().toLocaleDateString()].filter(Boolean).join('　'), 42, 146, 26, col.t2);
      p.text(T('平均', 'Average'), 1560, 60, 24, col.t2, { a: 'right' }); p.score(avg * part(t, 0, .7), 1560, 146, 80);
      const cw = (1520 - 16 * (COL - 1)) / COL;
      list.forEach(({ h, ev }, i) => { const row = Math.floor(i / COL), at = (i / list.length) * .5; p.enter(part(t, at, at + .25), 40 + (i % COL) * (cw + 16), 190 + row * CELL, cw, CELL - 16, () => {
        const x = 40 + (i % COL) * (cw + 16), y = 190 + row * CELL, gr = grade(ev.pct), show = part(t, at + .1, at + .5); p.panel(x, y, cw, CELL - 16, 18); p.face(art.faces[i], x + 14, y + 14, 92, 14, h.global.role);
        p.text(roleName(h.global.role), x + 122, y + 44, 27, col.t, { w: 700, max: cw - 190 }); p.badge(gr, x + cw - 58, y + 16, 44, 34, 20);
        p.text(totalText(ev.pct * show), x + 122, y + 80, 27, col.t, { w: 700 }); p.text(chainText(ev.chain), x + cw - 16, y + 79, 21, col.t3, { a: 'right' });
        p.box(x + 122, y + 94, cw - 138, 9, 5, col.p3); p.box(x + 122, y + 94, (cw - 138) * ev.pct / 100 * show, 9, 5, col[gr.cls]);
      }); });
      p.foot();
    },
  };
  /* ---- 成長：同一個角色歷次紀錄 ---- */
  const past = (item) => { const ev = evaluate(item); return GZ.history().filter((h) => !GZ.isLocal(h) && GZ.timeOf(h) && h.global.role === item.global.role && String(h.global.uid) === String(item.global.uid)).sort((a, b) => GZ.timeOf(a) - GZ.timeOf(b)).slice(-40).map((h) => ({ day: new Date(GZ.timeOf(h)).toLocaleDateString(), pct: evaluate(h, ev.index).pct })); };
  const growth = {
    size: () => [1600, 900], secs: 3.2, load: async (item) => ({ face: await first(ui.roleUrls(item.global.role)) }),
    ok: (item) => past(item).length > 1, why: () => T('這個角色要有兩筆以上的紀錄', 'Needs at least two records'),
    draw(p, item, art, t) {
      const { c, col } = p, g = item.global, pts = past(item), n = pts.length - 1, at = clamp(t / .92) * n, i = Math.min(n - 1, Math.floor(at)), f = at - i, now = pts[i].pct + (pts[i + 1].pct - pts[i].pct) * f, gr = grade(now);
      p.panel(40, 40, 1520, 780, 24); p.face(art.face, 76, 76, 170, 22, g.role);
      p.text(roleName(g.role), 280, 140, 56, col.t, { w: 800, max: 640 }); p.text([T('成長紀錄', 'Progress'), whoText(g)].filter(Boolean).join('　'), 282, 190, 26, col.t2, { max: 640 }); p.text(pts[Math.round(at)].day, 282, 234, 26, col.t3);
      p.score(now, 1524, 190, 126); p.badge(gr, 1334, 208, 190, 44, 25, `${gr.letter}　${gr.name}`);
      const vals = pts.map((x) => x.pct), pad = Math.max(3, (Math.max(...vals) - Math.min(...vals)) * .15), lo = Math.max(0, Math.min(...vals) - pad), hi = Math.min(100, Math.max(...vals) + pad), X = (k) => 100 + (k / n) * 1400, Y = (v) => 740 - ((v - lo) / (hi - lo)) * 430;
      for (const [min, letter] of grades()) if (min > lo && min < hi) { c.fillStyle = col.line; c.fillRect(76, Y(min), 1448, 2); p.text(`${letter} ${totalText(min, 0)}`, 76, Y(min) - 8, 20, col.t3); }
      c.strokeStyle = col.you; c.lineWidth = 5; c.lineJoin = c.lineCap = 'round'; c.beginPath(); c.moveTo(X(0), Y(pts[0].pct)); for (let k = 1; k <= i; k++) c.lineTo(X(k), Y(pts[k].pct)); c.lineTo(X(at), Y(now)); c.stroke();
      const dot = (x, y, r, color) => { c.beginPath(); c.arc(x, y, r + 4, 0, 7); c.fillStyle = col.p1; c.fill(); c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = color; c.fill(); };
      for (let k = 0; k <= i; k++) dot(X(k), Y(pts[k].pct), 8, col.you); dot(X(at), Y(now), 13, col.t);
      p.text(pts[0].day, 76, 798, 22, col.t3); p.text(pts[n].day, 1524, 798, 22, col.t3, { a: 'right' });
      p.foot(custom(evaluate(item)));
    },
  };
  const KINDS = { card: [card, '橫式角色卡', 'Card'], tall: [tall, '直式（限時動態）', 'Story'], roster: [roster, '全角色總表', 'Roster'], growth: [growth, '成長紀錄', 'Progress'] };
  const kindFor = (item) => { const k = KINDS[set.kind] ? set.kind : 'card'; return !KINDS[k][0].ok || KINDS[k][0].ok(item) ? k : 'card'; };

  /* ---- 頁面 ---- */
  let run = 0; // 每次重畫頁面加 1，舊的動畫和編碼看到不同就停
  const HOLD = 2.4; // 播完停在最後一格幾秒
  function page(item) {
    const id = ++run, kind = kindFor(item), art = KINDS[kind][0], [W, H] = art.size(item);
    setTimeout(() => preview(item, art, id), 0);
    const seg = (act, list, cur) => `<div class="seg2 wrap" role="group">${list.map(([v, label, why]) => `<button type="button" data-act="${act}" data-v="${v}" aria-pressed="${v === cur}"${why ? ` disabled title="${esc(why)}"` : ''}>${label}</button>`).join('')}</div>`;
    const more = `<div class="fld"><span>${T('配色', 'Colours')}</span>${seg('mk-look', [['dark', T('深色', 'Dark')], ['light', T('淺色', 'Light')]], set.look === 'light' ? 'light' : 'dark')}</div>
      <div class="fld"><span>${T('背景', 'Background')}</span><div class="b-row"><button type="button" class="btn" data-act="mk-bg">${icon('image')}${backdrop ? T('換一張', 'Change') : T('放自己的圖', 'Use my image')}</button>${backdrop ? `<button type="button" class="btn" data-act="mk-nobg">${T('拿掉', 'Remove')}</button>` : ''}</div></div>
      <div><label class="ck"><input type="checkbox" id="share-name"${set.name ? ' checked' : ''}>${T('顯示玩家名稱', 'Show player name')}</label><br><label class="ck"><input type="checkbox" id="share-uid"${set.uid ? ' checked' : ''}>${T('顯示 UID', 'Show UID')}</label></div>`;
    return `<div class="mk"><section class="mkset"><div class="fld"><span>${T('內容', 'Content')}</span>${seg('mk-kind', Object.entries(KINDS).map(([k, [a, zh, en]]) => [k, T(zh, en), a.ok && !a.ok(item) ? a.why() : '']), kind)}${Object.values(KINDS).filter(([a]) => a.ok && !a.ok(item)).map(([a, zh, en]) => `<small class="b-mut">${T(zh, en)}：${a.why()}</small>`).join('')}</div>
      <div class="fld"><span>${T('格式', 'Format')}</span>${seg('mk-gif', [['0', T('圖片', 'Image')], ['1', T('GIF 動畫', 'Animated GIF')]], set.gif ? '1' : '0')}</div>
      ${set.gif ? `<div class="fld"><span>${T('動畫', 'Animation')}</span>${seg('mk-fx', FX.filter(([v]) => v !== 'flip' || kind !== 'growth').map(([v, zh, en]) => [v, T(zh, en)]), kind === 'growth' && set.fx === 'flip' ? 'fade' : set.fx)}</div>` : ''}
      <div class="mkgo"><div class="b-row"><button type="button" class="btn pri" data-act="mk-save">${set.gif ? T('下載 GIF', 'Download GIF') : T('下載圖片', 'Download image')}</button>${set.gif ? '' : `<button type="button" class="btn" data-act="mk-copy">${T('複製圖片', 'Copy image')}</button>`}${canSend() ? `<button type="button" class="btn" data-act="mk-send">${T('傳給朋友', 'Share')}</button>` : ''}</div><p class="b-mut" id="mk-st" role="status">${T('正在載入圖片…', 'Loading artwork…')}</p></div>
      ${innerWidth > 960 ? more : `<details class="mkmore"${moreOpen ? ' open' : ''}><summary>${T('配色、背景、名稱', 'Colours, background, name')}</summary><div>${more}</div></details>`}</section>
      <div class="mkview"><canvas id="share-cv" width="${W}" height="${H}" class="${H > W ? 'up' : ''}" role="img" aria-label="${T('預覽', 'Preview')}"></canvas></div></div>`;
  }
  let moreOpen = false;
  addEventListener('toggle', (e) => { if (e.target.className === 'mkmore') moreOpen = e.target.open; }, true);
  const lasts = (art) => art.secs + (set.fx === 'burst' ? INTRO : 0);
  const say = (text) => { const el = $('#mk-st'); if (el) el.textContent = text; };
  function paint(canvas, art, item, mats, t, scale, fx = set.fx, look = set.look) {
    const [W, H] = art.size(item), p = pen(canvas, W, H, scale, look === 'light' ? 'light' : 'dark', fx);
    if (fx !== 'burst' || t >= 1) return art.draw(p, item, mats, t);
    const cut = INTRO / (art.secs + INTRO), list = art === roster ? team() : null, pct = list ? list.reduce((n, x) => n + x.ev.pct, 0) / list.length : evaluate(item).pct, cls = grade(pct).cls, color = cls === 'g4' ? '#8fb0f5' : p.col[cls]; // 最低等級的灰色當光效太悶，改用藍光
    if (t < cut) return p.intro(t / cut, color);
    const rest = (t - cut) / (1 - cut), flash = 1 - rest / .16;
    art.draw(p, item, mats, rest);
    if (flash > 0) { p.c.globalAlpha = flash; p.c.fillStyle = color; p.c.fillRect(0, 0, W, H); p.c.globalAlpha = flash * .55; p.c.fillStyle = '#ffffff'; p.c.fillRect(0, 0, W, H); p.c.globalAlpha = 1; }
    p.sparks(rest / .5, color);
  }
  async function preview(item, art, id) {
    try {
      const mats = await art.load(item), cv = $('#share-cv');
      if (id !== run || !cv) return;
      say(set.gif ? T('預覽會重複播放，下載的 GIF 也一樣', 'Loops like the preview') : '');
      if (!set.gif || matchMedia('(prefers-reduced-motion: reduce)').matches) return paint(cv, art, item, mats, 1, set.gif ? .5 : 1);
      const t0 = performance.now(), secs = lasts(art); let last = -1, told = 0;
      const tick = (now) => {
        if (id !== run || !cv.isConnected) return;
        const t = Math.min(1, Math.max(0, ((now - t0) / 1000) % (secs + HOLD)) / secs);
        if (t !== last && !busy && (now - told > 30 || t === 1)) { last = t; told = now; paint(cv, art, item, mats, t, .5); }
        requestAnimationFrame(tick);
      };
      tick(t0);
    } catch (e) { say(T('圖片產生失敗：', 'Could not draw: ') + e.message); }
  }
  const pngBlob = async (item) => { const art = KINDS[kindFor(item)][0], mats = await art.load(item), cv = document.createElement('canvas'); paint(cv, art, item, mats, 1, 1); return new Promise((resolve, reject) => cv.toBlob((b) => (b ? resolve(b) : reject(new Error('blob'))), 'image/png')); };

  /* ---- GIF 編碼：在背景執行緒跑。整支動畫共用一組 255 色，每格只存有變的範圍 ---- */
  function gifWorker() {
    let W, H, pal, look, prev, chunks, heads;
    const key = (r, g, b) => ((r >> 2) << 12) | ((g >> 2) << 6) | (b >> 2);
    /* 中位切割：從幾格樣本統計顏色，再切成最多 255 群 */
    function palette(samples) {
      const map = new Map();
      for (const d of samples) for (let i = 0; i < d.length; i += 4) { const k = key(d[i], d[i + 1], d[i + 2]); let v = map.get(k); if (!v) map.set(k, v = [0, 0, 0, 0]); v[0]++; v[1] += d[i]; v[2] += d[i + 1]; v[3] += d[i + 2]; }
      const make = (list) => { let n = 0, best = 0, axis = 1; const lo = [0, 255, 255, 255], hi = [0, 0, 0, 0]; for (const v of list) { n += v[0]; for (let a = 1; a < 4; a++) { const x = v[a] / v[0]; if (x < lo[a]) lo[a] = x; if (x > hi[a]) hi[a] = x; } } for (let a = 1; a < 4; a++) if (hi[a] - lo[a] > best) { best = hi[a] - lo[a]; axis = a; } return { list, n, axis, rank: list.length > 1 ? best * Math.sqrt(n) : 0 }; };
      const boxes = [make([...map.values()])];
      while (boxes.length < 255) {
        let at = 0; boxes.forEach((b, i) => { if (b.rank > boxes[at].rank) at = i; });
        const b = boxes[at]; if (!b.rank) break;
        b.list.sort((p, q) => p[b.axis] / p[0] - q[b.axis] / q[0]);
        let half = b.n / 2, cut = 0; while (cut < b.list.length - 1 && half > 0) half -= b.list[cut++][0];
        cut = Math.max(1, Math.min(b.list.length - 1, cut));
        boxes.splice(at, 1, make(b.list.slice(0, cut)), make(b.list.slice(cut)));
      }
      /* 最大量的那個顏色直接用原色，底色才不會偏掉 */
      return boxes.map((b) => { let top = b.list[0]; const s = [0, 0, 0]; for (const v of b.list) { if (v[0] > top[0]) top = v; for (let a = 0; a < 3; a++) s[a] += v[a + 1]; } return top[0] > b.n * .5 ? [1, 2, 3].map((a) => Math.round(top[a] / top[0])) : s.map((x) => Math.round(x / b.n)); });
    }
    function nearest(r, g, b) { let best = 0, low = 1e9; for (let i = 0; i < pal.length; i++) { const p = pal[i], x = p[0] - r, y = p[1] - g, z = p[2] - b, d = 2 * x * x + 4 * y * y + 3 * z * z; if (d < low) { low = d; best = i; } } return best; }
    function lzw(px) {
      const out = []; let cur = 0, bits = 0, size = 9, next = 258, dict = new Map();
      const put = (code) => { cur |= code << bits; bits += size; while (bits >= 8) { out.push(cur & 255); cur >>>= 8; bits -= 8; } };
      put(256); let pre = px[0];
      for (let i = 1; i < px.length; i++) {
        const k = (pre << 8) | px[i], hit = dict.get(k);
        if (hit !== undefined) { pre = hit; continue; }
        put(pre);
        if (next < 4096) { dict.set(k, next++); if (next > (1 << size) && size < 12) size++; } else { put(256); dict = new Map(); next = 258; size = 9; }
        pre = px[i];
      }
      put(pre); if (next + 1 > (1 << size) && size < 12 && next < 4096) size++; put(257); if (bits) out.push(cur & 255);
      const body = new Uint8Array(out.length + Math.ceil(out.length / 255) + 2); let o = 0; body[o++] = 8;
      for (let i = 0; i < out.length; i += 255) { const n = Math.min(255, out.length - i); body[o++] = n; for (let j = 0; j < n; j++) body[o++] = out[i + j]; }
      body[o++] = 0; return body.subarray(0, o);
    }
    const w16 = (n) => [n & 255, n >> 8];
    onmessage = ({ data }) => {
      try {
        if (data.start) {
          ({ W, H } = data.start); pal = palette(data.start.samples); look = new Int16Array(1 << 18).fill(-1); prev = null; chunks = []; heads = [];
          const table = new Uint8Array(768); pal.forEach((c, i) => table.set(c, i * 3));
          heads = [new Uint8Array([71, 73, 70, 56, 57, 97, ...w16(W), ...w16(H), 0xf7, 0, 0]), table, new Uint8Array([0x21, 0xff, 11, 78, 69, 84, 83, 67, 65, 80, 69, 50, 46, 48, 3, 1, 0, 0, 0])];
        } else if (data.frame) {
          const d = data.frame, now = new Uint8Array(W * H);
          for (let i = 0, j = 0; i < now.length; i++, j += 4) { const k = key(d[j], d[j + 1], d[j + 2]); let v = look[k]; if (v < 0) v = look[k] = nearest(d[j], d[j + 1], d[j + 2]); now[i] = v; }
          let x0 = 0, y0 = 0, x1 = W - 1, y1 = H - 1;
          if (prev) { x0 = W; y0 = H; x1 = y1 = -1; for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) if (now[i] !== prev[i]) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; y1 = y; } }
          if (x1 < 0) { chunks.at(-1).delay += data.delay; }
          else {
            const w = x1 - x0 + 1, h = y1 - y0 + 1, px = new Uint8Array(w * h);
            for (let y = 0, o = 0; y < h; y++) for (let x = 0; x < w; x++, o++) { const i = (y + y0) * W + x + x0; px[o] = prev && now[i] === prev[i] ? 255 : now[i]; } // 255＝透明，沿用上一格
            chunks.push({ delay: data.delay, clear: prev ? 1 : 0, desc: [0x2c, ...w16(x0), ...w16(y0), ...w16(w), ...w16(h), 0], body: lzw(px) });
          }
          prev = now; postMessage({ next: 1 });
        } else {
          const parts = [...heads]; for (const f of chunks) parts.push(new Uint8Array([0x21, 0xf9, 4, 4 | f.clear, ...w16(f.delay), 255, 0, ...f.desc]), f.body);
          parts.push(new Uint8Array([0x3b])); postMessage({ blob: new Blob(parts, { type: 'image/gif' }) });
        }
      } catch (e) { postMessage({ error: String((e && e.message) || e) }); }
    };
  }
  const FPS = 20;
  async function gifBlob(item, onStep, alive) {
    const art = KINDS[kindFor(item)][0], mats = await art.load(item), cv = document.createElement('canvas'), n = Math.round(lasts(art) * FPS), url = URL.createObjectURL(new Blob([`(${gifWorker})()`], { type: 'text/javascript' })), worker = new Worker(url);
    const shot = (t) => { paint(cv, art, item, mats, t, .5); return cv.getContext('2d').getImageData(0, 0, cv.width, cv.height).data; };
    const reply = () => new Promise((resolve, reject) => { worker.onmessage = ({ data }) => (data.error ? reject(new Error(data.error)) : resolve(data)); worker.onerror = (e) => reject(new Error(e.message || 'Worker error')); });
    try {
      const samples = [shot(.12), shot(.3), shot(.65), shot(1), shot(1)]; worker.postMessage({ start: { W: cv.width, H: cv.height, samples } });
      /* 從完成的畫面開始播：聊天軟體的縮圖只取第一格，才不會是一張空白卡 */
      for (let i = 0; i <= n; i++) {
        if (!alive()) return null;
        const done = reply(), frame = shot(i ? (i - 1) / n : 1); worker.postMessage({ frame, delay: i ? 100 / FPS : HOLD * 100 }, [frame.buffer]); await done; onStep(i / n);
      }
      const end = reply(); worker.postMessage({ end: 1 }); return (await end).blob;
    } finally { worker.terminate(); URL.revokeObjectURL(url); }
  }

  /* ---- 按鈕 ---- */
  let busy = false;
  const canSend = () => { try { return !!navigator.canShare && navigator.canShare({ files: [new File(['x'], 'x.png', { type: 'image/png' })] }); } catch (e) { return false; } };
  const nameOf = (item) => { const k = kindFor(item); return `GAMEZH-${k === 'roster' ? T('全角色', 'roster') : item.global.role}${k === 'growth' ? T('-成長', '-progress') : ''}.${set.gif ? 'gif' : 'png'}`; };
  async function build(item) {
    if (busy) return null;
    const id = run, buttons = [...document.querySelectorAll('.mkset button, .mkset input')].filter((b) => !b.disabled);
    busy = true; buttons.forEach((b) => { b.disabled = true; });
    try {
      const blob = set.gif ? await gifBlob(item, (p) => say(T(`正在產生 GIF ${Math.round(p * 100)}%`, `Making the GIF ${Math.round(p * 100)}%`)), () => id === run && !!$('#share-cv')) : await pngBlob(item);
      if (blob) say(T(`完成，${fmt(blob.size / 1048576, 1)} MB`, `Done, ${fmt(blob.size / 1048576, 1)} MB`));
      return blob;
    } finally { busy = false; buttons.forEach((b) => { b.disabled = false; }); }
  }
  function save(blob, name) { const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 20000); }
  const fail = (e) => { say(''); toast(T('產生失敗：', 'Failed: ') + e.message, 'bad'); };
  const acts = {
    'mk-kind': (b) => { set.kind = b.dataset.v; keep(); }, 'mk-gif': (b) => { set.gif = b.dataset.v === '1'; keep(); }, 'mk-look': (b) => { set.look = b.dataset.v; keep(); }, 'mk-fx': (b) => { set.fx = b.dataset.v; keep(); },
    'mk-nobg': () => { backdrop = null; },
    'mk-bg': () => { const f = document.createElement('input'); f.type = 'file'; f.accept = 'image/*'; f.onchange = async () => { if (!f.files[0]) return; try { backdrop = await createImageBitmap(f.files[0]); GZ.hooks.refresh(); } catch (e) { toast(T('這張圖讀不出來，請換一張 JPG 或 PNG', 'Could not read that image. Try a JPG or PNG.'), 'bad'); } }; f.click(); return false; },
    async 'mk-save'(b, item) { try { const name = nameOf(item), blob = await build(item); if (blob) save(blob, name); } catch (e) { fail(e); } },
    async 'mk-copy'(b, item) { try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': pngBlob(item) })]); toast(T('已複製，可以直接貼上', 'Copied'), 'ok'); } catch (e) { toast(T('這個瀏覽器不能複製圖片，請改用下載', 'Copying is not supported here. Please download instead.'), 'bad'); } },
    async 'mk-send'(b, item) {
      const name = nameOf(item); let blob = null;
      try { blob = await build(item); if (blob) await navigator.share({ files: [new File([blob], name, { type: blob.type })] }); }
      catch (e) { if (e.name === 'AbortError') return; if (blob) { save(blob, name); toast(T('改成下載了，可以從相簿或檔案傳出去', 'Downloaded instead'), 'ok'); } else fail(e); }
    },
    'mk-roster': (b) => { set.kind = 'roster'; keep(); location.hash = `#/c/${b.dataset.id}/share`; return false; },
    'mk-growth': (b) => { set.kind = 'growth'; keep(); location.hash = `#/c/${b.dataset.id}/share`; return false; },
  };
  function change(e) { const { id, checked } = e.target; if (id !== 'share-name' && id !== 'share-uid') return false; set[id.slice(6)] = checked; keep(); return true; }
  /* 首頁展示：用範例角色循環播放，看不到的時候不畫 */
  async function demo(cv, item) {
    const mats = await cardArt(item); if (!cv.isConnected) return;
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return paint(cv, card, item, mats, 1, .5, 'burst', document.documentElement.dataset.theme);
    let seen = true, last = -1, told = 0; const t0 = performance.now(), secs = card.secs + INTRO;
    const watch = new IntersectionObserver(([x]) => { seen = x.isIntersecting; }); watch.observe(cv);
    const tick = (now) => {
      if (!cv.isConnected) return watch.disconnect();
      const t = Math.min(1, Math.max(0, ((now - t0) / 1000) % (secs + HOLD)) / secs);
      if (seen && t !== last && (now - told > 30 || t === 1)) { last = t; told = now; paint(cv, card, item, mats, t, .5, 'burst', document.documentElement.dataset.theme); }
      requestAnimationFrame(tick);
    };
    tick(t0);
  }
  GZ.media = { page, change, acts, demo };
})();

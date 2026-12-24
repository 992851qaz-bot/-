/* 主畫面。資料與判斷都由 App 提供（Bridge.kt），這裡只排版、畫圖，並排隊請引擎算傷害。 */
'use strict';
(() => {
const EC = { 導電: '186,140,255', 衍射: '240,217,153', 熱熔: '255,140,96', 冷凝: '120,196,255', 氣動: '104,226,176', 湮滅: '232,120,190' }, GOLD = '240,217,153', GREY = '110,118,150';
const app = document.getElementById('app'), still = matchMedia('(prefers-reduced-motion:reduce)').matches;
const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';');
const NAME = (k) => String(k).replace('百分比', '%').replace('傷害加成', '傷害'), pct = (v, d = 1) => (v >= 0 ? '+' : '−') + Math.abs(v * 100).toFixed(d) + '%', p0 = (v) => v > 0 && v < .01 ? '<1%' : Math.round(v * 100) + '%';
const FLAT = ['攻擊', '生命', '防禦'], val = (k, v) => FLAT.includes(k) ? Math.round(v) : v + '%', num = (t) => parseFloat(String(t).replace(',', '')) || 0;
const MAIN = (m) => { const k = String(m).split(' ')[0]; return FLAT.includes(k) ? k + '%' : NAME(k); };
const official = (n) => n === '麗貝卡' ? '蕾貝卡' : n, show = (n) => esc(official(n));
const store = { get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* 沒有也能用 */ } } };

/* ---- 和 App 溝通 ---- */
let seq = 0; const wait = {};
const api = (m, a = {}) => new Promise((ok, no) => { wait[++seq] = [ok, no]; Native.call(seq, m, JSON.stringify(a)); });
const act = (what, a = {}) => Native.call(0, 'act', JSON.stringify({ do: what, ...a }));

let S = null, hist = [], cur = { page: 'home' }, st = {}, fx = [], bg = null, roles = {}, log = {}, charts = {};
const own = (n) => S.mine.find((r) => r.name === n), info = (n) => S.all.find((r) => r.name === n) || own(n) || { name: n, el: '', img: '' };
const col = (n) => EC[info(n).el] || GOLD, W = () => app.clientWidth;
const img = (n, cls = '') => { const i = typeof n === 'string' ? info(n).img : n[1]; const t = official(typeof n === 'string' ? n : n[0]); return i ? `<img class="${cls}" src="heads/${esc(i)}.webp" alt="" loading="lazy">` : `<i class="noimg ${cls}">${esc(t.split('·').pop()[0])}</i>`; };

/* ---- 傷害引擎：一次一位，算過的存在 App 裡 ---- */
const E = { w: null, ready: false, busy: null, queue: [], fail: {}, roles: null, error: '' };
function engine() {
  if (E.w || !S.engine || !window.Worker) return;
  E.w = new Worker('engine.js');
  E.w.onmessage = ({ data }) => {
    if (data.ready) { E.ready = true; E.roles = data.ready; return pump(); }
    if (data.fatal) { E.error = data.error; E.w.terminate(); E.w = null; E.queue = []; E.busy = null; return paint(); }
    const job = E.busy; E.busy = null; clearTimeout(E.late);
    if (job) { if (data.ok) { job.done(data.ok); } else E.fail[job.name] = data.error || '算不出來'; }
    pump(); if (job && (cur.page === 'home' || cur.arg === job.name)) paint();
  };
  E.w.onerror = (e) => { E.error = e.message || '計算引擎打不開'; E.w = null; E.busy = null; paint(); };
  E.w.postMessage({ boot: S.runtime });
}
function pump() {
  if (!E.ready || E.busy || !E.queue.length) return;
  const job = E.busy = E.queue.shift();
  api('calcInput', { name: job.name }).then((input) => {
    if (E.roles && !E.roles.includes(job.name)) { E.fail[job.name] = '傷害資料還沒有這位角色'; E.busy = null; return pump(); }
    job.key = input.stamp; job.done = (data) => { const r = own(job.name); if (r) r.calc = data; if (roles[job.name]) roles[job.name].calc = data; api('saveCalc', { name: job.name, stamp: input.stamp, data }); };
    clearTimeout(E.late); E.late = setTimeout(() => { E.fail[job.name] = '算太久，已略過'; E.w?.terminate(); E.w = null; E.ready = false; E.busy = null; if (E.queue.length) engine(); if (cur.arg === job.name) paint(); }, 120000);
    E.w.postMessage({ id: 1, input });
  }).catch(() => { E.busy = null; pump(); });
}
function want(name, first) {
  if (E.busy?.name === name) return;
  E.queue = E.queue.filter((j) => j.name !== name); E.queue[first ? 'unshift' : 'push']({ name, key: name }); engine(); pump();
}
/** 還沒有傷害結果時要說什麼。 */
function waiting(n) {
  if (!S.engine) return `<p class="lead">還差傷害資料</p><p class="sub">第一次要下載約 10 MB，之後沒有網路也能算。</p><button class="lnk" data-a="act" data-v="update">現在下載</button>`;
  if (E.error) return `<p class="lead">計算引擎打不開</p><p class="sub">${esc(E.error)}</p><button class="lnk" data-a="retry">再試一次</button>`;
  if (E.roles && !E.roles.includes(n)) return '<p class="lead">還沒有這位角色的傷害資料</p><p class="sub">新角色要等傷害引擎更新，App 會自動抓。攻略仍可照常看。</p>';
  if (E.fail[n]) return `<p class="lead">這位算不出來</p><p class="sub">${esc(E.fail[n])}</p>`;
  if (!st['asked' + n]) { st['asked' + n] = 1; want(n, true); }
  return '<p class="lead">正在計算…</p><p class="sub">第一次要十幾秒，算好會自動出現，之後會記住。</p>';
}

/* ---- 一句結果 ---- */
const best = (c) => c?.slots?.length ? c.slots.reduce((a, b) => b.gain > a.gain ? b : a) : null;
const panel = (r, k) => r.panel?.[k] ?? (r.count === 5 && r.calc ? num(r.calc.panel[k]) || undefined : undefined);
const gaps = (r) => Object.entries(r.want).map(([k, v]) => [k, v, panel(r, k)]).filter((a) => a[2] !== undefined);
function say(n) {
  const r = own(n); if (!r) return { c: 'dim', o: -1, t: info(n).el };
  if (!r.count) return { c: 'dim', o: 2, t: '進遊戲看一遍聲骸就能分析' };
  if (r.count < 5) return { c: 'dim', o: 3, t: `還有 ${5 - r.count} 顆聲骸沒看過` };
  const b = !r.support && !E.fail[n] && best(r.calc), g = gaps(r).map(([k, v, x]) => [k, v - x]).filter((a) => a[1] > .5).sort((x, y) => y[1] - x[1])[0];
  if (b && b.gain > .05) return { c: 'bad', o: 100 + b.gain * 100, t: `先換 ${b.slot} 號位，傷害 ${pct(b.gain, 0)}` };
  if (g) return { c: '', o: 50 + Math.min(40, g[1]), t: `${NAME(g[0])}還差 ${g[1].toFixed(1)}${FLAT.includes(g[0]) ? '' : '%'}` };
  if (b && b.gain > .02) return { c: '', o: 40, t: `${b.slot} 號位還能再好一點，${pct(b.gain)}` };
  if (!r.calc && !r.support) return { c: 'dim', o: 10, t: S.engine && !E.error && !E.fail[n] ? '傷害計算中…' : '五顆都看過了' };
  return { c: 'good', o: 0, t: '可以畢業了' };
}
const isPin = (n) => S.pin.includes(n), isOff = (n) => S.off.includes(n);
const rank = () => S.mine.map((r) => r.name).filter((n) => !isOff(n)).sort((a, b) => isPin(b) - isPin(a) || say(b).o - say(a).o);

/* ---- 圖示（自己畫的線條） ---- */
const G = { scan: '<path d="M4 8.500V6a2 2 0 0 1 2-2h2.500M15.500 4H18a2 2 0 0 1 2 2v2.500M20 15.500V18a2 2 0 0 1-2 2h-2.500M8.500 20H6a2 2 0 0 1-2-2v-2.500"/><path d="M7 12.500c1.200 0 1.200-3.500 2.500-3.500s1.300 6 2.600 6 1.200-4 2.400-4 1.200 1.500 2.500 1.500"/>', play: '<path d="M8.500 5.500v13l10-6.500z"/>', go: '<path d="M9 5l7 7-7 7"/>', role: '<circle cx="12" cy="8.500" r="4"/><path d="M4 20c1.500-4 4.500-5.500 8-5.500s6.500 1.500 8 5.500"/>', log: '<path d="M12 3a9 9 0 1 1-8.500 6"/><path d="M3 4v5h5M12 7.500V12l3 2"/>', guide: '<circle cx="12" cy="12" r="9"/><path d="M15.500 8.500 13.400 13.400 8.500 15.500 10.600 10.600z"/>', tool: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><path d="M15 4.800 17.200 7 15 9.200 12.800 7zM9 14.800 11.200 17 9 19.200 6.800 17z"/>', set: '<path d="M12 2.800 20 7.400v9.200l-8 4.600-8-4.600V7.400z"/><circle cx="12" cy="12" r="3"/>', pin: '<path d="M8 3h8l-1 6 3 4H6l3-4zM12 13v8"/>',
  shot: '<path d="M4 9V5h4M16 5h4v4M20 15v4h-4M8 19H4v-4"/><path d="M12 8.500 15.500 12 12 15.500 8.500 12z"/>', photo: '<path d="M4 8h4l1.500-2.500h5L16 8h4v11H4z"/><circle cx="12" cy="13" r="3.500"/>', live: '<path d="M3 12h3l2-6 3.500 13 3-10 1.800 3H21"/>', rank: '<path d="M4 20V13M12 20V4M20 20V9"/><path d="M9.500 6.500 12 4l2.500 2.500"/>', star: '<path d="M12 2.500 14 10l7.500 2-7.500 2-2 7.500L10 14l-7.500-2L10 10z"/>', card: '<path d="M7 3h11v15H7z"/><path d="M4 6.500V21h11"/>', talk: '<path d="M4 5h16v11h-9l-4 4v-4H4z"/>', dice: '<path d="M12 2.800 20 7.400v9.200l-8 4.600-8-4.600V7.400zM4 7.400l8 4.600 8-4.600M12 12v9.200"/>', hand: '<path d="M4 20l1-4L16 5l3 3L8 19zM14 7l3 3"/>', panel: '<path d="M4 6h10M4 12h16M4 18h7"/><path d="M17 4.500v3M14 16.500v3"/>', cloud: '<path d="M7 18h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 9.500 4.300 4.300 0 0 0 7 18z"/>', sword: '<path d="M20 4 9 15M20 4l-4 .5L7.500 13M20 4l-.5 4L11 16.500M5 13l6 6M8 16l-4 4"/>', gear: '<path d="M12 3v18M5 7l14 10M19 7 5 17"/><circle cx="12" cy="12" r="4"/>' };
const ic = (k, z = 24) => `<svg class="g" width="${z}" height="${z}" viewBox="0 0 24 24" aria-hidden="true">${G[k]}</svg>`, DOT = '<svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><circle cx="10" cy="4" r="1.700"/><circle cx="10" cy="10" r="1.700"/><circle cx="10" cy="16" r="1.700"/></svg>';
const GO = `<i class="go">${ic('go', 18)}</i>`;
const SHORT = (k) => k.replace('暴擊傷害', '暴傷').replace('共鳴效率', '共效').replace('共鳴技能傷害', '技能').replace('共鳴解放傷害', '解放').replace('傷害', '').replace('攻擊', '攻').replace('生命', '生').replace('防禦', '防').replace('普攻', '普攻').replace('治療效果加成', '治療');
const dots = (n, c = '') => `<button class="dots ${c}" data-a="menu" data-r="${esc(n)}" aria-label="${show(n)}的選項">${DOT}</button>`;
const weapon = (n) => `<span class="wi" data-w="${esc(n)}">${ic('sword', 26)}</span>`;

/* ---- 有格線的量尺：只給副詞條用，一格一個檔位，看得出開得高還是低 ---- */
const tier = (t, n) => t > 0 ? `<b class="tr" role="img" aria-label="${n} 檔中的第 ${t} 檔" style="--n:${n};--t:${t}"></b>` : '';
const line = (left, right, cls = '') => `<div class="ln ${cls}"><div><span>${left}</span><b>${right}</b></div></div>`;

/* ---- 畫波紋 ---- */
const soft = {};
function load(n) {
  const i = info(n).img; if (!i || soft[n] !== undefined) return; soft[n] = null;
  const im = new Image; im.src = `heads/${i}.webp`; im.onload = () => { const c = document.createElement('canvas'); c.width = c.height = 512; const y = c.getContext('2d'); y.drawImage(im, 0, 0, 512, 512); y.globalCompositeOperation = 'destination-in'; for (const q of [[0, 270, 0, 490, 1, 0], [0, 0, 150, 0, 0, 1]]) { const g = y.createLinearGradient(q[0], q[1], q[2], q[3]); g.addColorStop(0, q[4] ? '#000' : '#0000'); g.addColorStop(1, q[5] ? '#000' : '#0000'); y.fillStyle = g; y.fillRect(0, 0, 512, 512); } soft[n] = c; if (still) draw(1); };
}
const cv = (c, w, h) => { const r = Math.min(3, devicePixelRatio || 1); c.width = w * r; c.height = h * r; c.style.width = w + 'px'; c.style.height = h + 'px'; const x = c.getContext('2d'); x.scale(r, r); return x; };
function wave(x, f, c, a, w, R = W()) { const g = x.createLinearGradient(0, 0, R, 0); g.addColorStop(0, `rgba(${c},0)`); g.addColorStop(.2, `rgba(${c},${a})`); g.addColorStop(.8, `rgba(${c},${a})`); g.addColorStop(1, `rgba(${c},0)`); x.beginPath(); for (let i = 0; i <= R; i += 4) x.lineTo(i, f(i)); x.strokeStyle = g; x.lineWidth = w; x.stroke(); }
const flow = (x, T, y, c, a, n) => { for (let m = 0; m < n; m++) wave(x, (i) => y + m * 6 + Math.sin(i / 58 + T * .9 + m * .32) * a + Math.sin(i / 23 - T * .7 + m) * a * .18, c, (m ? .45 : 1) * (1 - m / n * .7), m ? 1 : 1.8); };
const face = (x, n, px, py, z) => { load(n); const g = x.createRadialGradient(px + z / 2, py + z / 2, 10, px + z / 2, py + z / 2, z * .62); g.addColorStop(0, `rgba(${col(n)},.22)`); g.addColorStop(1, `rgba(${col(n)},0)`); x.fillStyle = g; x.fillRect(0, 0, W(), 330); if (soft[n]) x.drawImage(soft[n], px, py, z, z); };
const FONT = '500 12.5px "Noto Sans CJK TC","Noto Sans TC",sans-serif';
/** 分布波形。sets：[bins, 顏色]；marks：{v 0～1, t, c} */
function dist(x, h, sets, marks, T, ends) {
  const w = W(), L = 20, R = w - 20, base = h - 20, X = (v) => L + v * (R - L), n = sets[0][0].length, k = n * 1.6 / 25;
  x.clearRect(0, 0, w, h);
  const curve = sets.map(([b]) => { const out = []; for (let i = L; i <= R; i += 3) { const p = (i - L) / (R - L) * n - .5; let v = 0, s = 0; for (let j = Math.max(0, p - 5 | 0); j < Math.min(n, p + 6); j++) { const q = Math.exp(-((p - j) ** 2) / (k * k)); v += b[j] * q; s += q; } out.push(s ? v / s : 0); } return out; });
  const top = Math.max(1e-9, ...curve.flat());
  sets.forEach(([, c], z) => { for (let m = 4; m >= 0; m--) { x.beginPath(); curve[z].forEach((v, a) => { const i = L + a * 3; x.lineTo(i, base - (v / top * (h - 62) - Math.sin(i / 30 + T * 1.5 + z) * 1.2) * (1 - m * .17)); }); x.strokeStyle = `rgba(${c},${m ? .34 - m * .05 : 1})`; x.lineWidth = m ? 1 : 2; x.stroke(); } });
  x.font = FONT; x.textAlign = 'center';
  const at = marks.map((m) => ({ ...m, p: X(Math.min(1, m.v)) })).sort((a, b) => a.p - b.p);
  at.forEach((m, i) => { const y = i && m.p - at[i - 1].p < 74 ? 28 : 12; x.strokeStyle = m.c; x.setLineDash([3, 3]); x.beginPath(); x.moveTo(m.p, y + 5); x.lineTo(m.p, base); x.stroke(); x.setLineDash([]); x.fillStyle = m.c; x.fillText(m.t, Math.max(44, Math.min(w - 44, m.p)), y); });
  x.fillStyle = '#9a9dac'; x.textAlign = 'left'; x.fillText(ends[0], L, h - 3); x.textAlign = 'right'; x.fillText(ends[1], R, h - 3);
}
/** 熱力圖：每列一個分布，越亮越常見。marks 每列各自的白線。 */
const HEAT_ROW = 26;
function heat(x, rows, c, marks, ends) {
  const w = W(), L = 78, R = w - 20, h = rows.length * HEAT_ROW + 40; x.clearRect(0, 0, w, h); x.font = FONT;
  rows.forEach(([name, bins, color], r) => {
    const y = 18 + r * HEAT_ROW, n = bins.length, cw = (R - L) / n, top = Math.max(1e-9, ...bins);
    x.fillStyle = '#c9c8c2'; x.textAlign = 'right'; x.fillText(name, L - 8, y + HEAT_ROW / 2 + 3);
    bins.forEach((v, i) => { x.fillStyle = `rgba(${color || c},${v > 0 ? .07 + .93 * Math.sqrt(v / top) : .04})`; x.fillRect(L + i * cw, y, cw - 1, HEAT_ROW - 3); });
  });
  marks.forEach((m) => { const p = L + Math.min(.995, m.v) * (R - L), y0 = 18 + (m.r ?? 0) * HEAT_ROW, y1 = m.r === undefined ? 18 + rows.length * HEAT_ROW - 3 : y0 + HEAT_ROW - 3; x.fillStyle = m.c; x.fillRect(p - 1, y0 - 2, 2, y1 - y0 + 4); if (m.t) { x.textAlign = 'center'; x.fillText(m.t, Math.max(L + 20, Math.min(R - 16, p)), 11); } });
  x.fillStyle = '#9a9dac'; x.textAlign = 'left'; x.fillText(ends[0], L, h - 4); x.textAlign = 'right'; x.fillText(ends[1], R, h - 4);
}
/** 波形與熱力圖共用的框，右上角切換，會記住選哪一種。 */
const isHeat = () => store.get('heat') === '1';
const chartBox = (id) => `<div class="wv wvs"><button class="tog" data-a="heat">${isHeat() ? '看波形' : '看熱力圖'}</button><canvas data-c="${id}"></canvas></div>`;

/* ---- 頁面 ---- */
const P = {
  home() {
    if (!S.mine.length) return P.empty();
    const [a, ...r] = rank(), off = S.mine.map((m) => m.name).filter(isOff), q = a && say(a), pin = (n) => isPin(n) ? `<span class="pin">${ic('pin', 16)}</span>` : '';
    const row = (n, o) => { const s = say(n); return `<div class="r ${o ? 'off' : ''}"><button data-a="go" data-p="role" data-r="${esc(n)}">${img(n)}<span><b>${show(n)}${pin(n)}</b><span class="${o ? 'dim' : s.c}">${o ? '不追蹤' : esc(s.t)}</span></span></button>${dots(n)}</div>`; };
    return `<canvas class="bg" data-h="330"></canvas><div class="in home">${ver()}${a ? `<div class="top"><button class="hero" data-a="go" data-p="role" data-r="${esc(a)}"><b>${show(a)}${pin(a)}</b><span class="${q.c}">${esc(q.t)}</span></button>${dots(a)}</div>` : '<div style="height:96px"></div>'}
      ${S.pending.map((p) => `<button class="ask" data-a="go" data-p="slot" data-r="${esc(p.id)}">${img(p.role)}<span><b>這顆在幾號位？</b><span>${show(p.role)}・${esc(p.name)}</span></span>${GO}</button>`).join('')}
      ${r.map((n) => row(n)).join('')}${off.length ? `<div class="sec">不追蹤</div>${off.map((n) => row(n, 1)).join('')}` : ''}
      <div class="sx">${S.signedIn ? `<p class="note">${S.synced ? `攻略站 ${esc(S.synced)} 同步` : '已登入攻略站'}</p><button class="lnk" data-a="act" data-v="sync">重新同步</button>` : '<p class="note">登入攻略站，會自動帶入你的角色、武器、命座和面板。</p><button class="lnk" data-a="act" data-v="login">登入攻略站</button>'}</div></div>`;
  },
  empty() {
    const s = S.status, on = s.sync && S.signedIn;
    return `<canvas class="bg" data-h="400"></canvas><div class="in">${ver()}<div class="em">${on ? `<b>正在帶入你的角色</b><p>${s.done}／${s.total} 位　${esc(s.name)}</p>` : `<b>登入一次，<br>角色就都進來了</b><p>自動帶入你的角色、武器、命座和目前面板。帳號密碼只在官方網頁輸入，App 看不到。</p><button class="big" data-a="act" data-v="login">登入攻略站</button><button class="lnk" data-a="go" data-p="site">先不登入，只看攻略</button><button class="lnk" data-a="act" data-v="restore">找回舊資料</button><p class="note">不登入也能用：在遊戲裡開著沉浸式看聲骸，角色會自動出現在這裡。</p>`}</div></div>`;
  },
  role(n) {
    const r = roles[n]; if (!r) { api('role', { name: n }).then((d) => { roles[n] = d; if (own(n)?.calc) d.calc = own(n).calc; if (cur.arg === n) paint(); }); return '<div class="in"></div>'; }
    const tabs = r.own ? ['配裝', '傷害', '武器命座', '攻略'] : ['攻略', '武器命座'], t = tabs[Math.min(cur.tab || 0, tabs.length - 1)], q = say(n);
    return `<canvas class="bg" data-h="240"></canvas><div class="in"><button class="bk" data-a="back">返回</button>${r.own ? dots(n, 'rm') : ''}<div class="ch"><b>${show(n)}</b><span class="${q.c}">${esc(q.t)}</span></div><div class="tb" role="tablist">${tabs.map((z, i) => `<button role="tab" data-a="tab" data-i="${i}" aria-selected="${z === t}">${z}</button>`).join('')}</div><div class="sx">${{ 配裝: gear, 傷害: damage, 武器命座: grow, 攻略: tips }[t](r)}</div></div>`;
  },
  site() {
    const el = st.el || '全部', l = S.all.filter((r) => el === '全部' || r.el === el).sort((a, b) => (b.st === 3) - (a.st === 3) || (b.st === 2) - (a.st === 2) || b.own - a.own), any = S.all.some((r) => r.own);
    return `<div class="in"><div class="ti">攻略站</div><div class="q"><input placeholder="找角色" aria-label="找角色" value="${esc(st.q || '')}"></div><div class="fl">${['全部', ...Object.keys(EC)].map((e) => `<button data-a="st" data-k="el" data-v="${e}" aria-pressed="${e === el}">${e}</button>`).join('')}</div>
      <div class="gr">${l.map((r) => `<button data-a="go" data-p="role" data-r="${esc(r.name)}" data-i="${r.own ? 3 : 0}" class="${any && !r.own && !r.st ? 'no' : ''}"><i class="hd">${img(r.name)}${r.st ? `<em class="${r.st === 3 ? 'up' : 'new'}">${r.st === 3 ? 'UP' : 'NEW'}</em>` : ''}</i>${show(r.name)}${r.own ? '<small>已擁有</small>' : ''}</button>`).join('')}</div>
      <div class="sx"><p class="note">共 ${S.all.length} 位，資料來自庫洛官方攻略站${S.synced ? `，${esc(S.synced)} 更新` : '（內附版本）'}。</p>${S.signedIn ? '' : '<button class="lnk" data-a="act" data-v="login">登入帶入我的角色</button>'}<button class="lnk" data-a="act" data-v="sync">現在重新同步</button></div></div>`;
  },
  log() { const T = ['建議', '頻整', '機率'], t = cur.tab || 0; return `<div class="in"><div class="ti">紀錄</div><div class="tb" role="tablist">${T.map((z, i) => `<button role="tab" data-a="tab" data-i="${i}" aria-selected="${i === t}">${z}</button>`).join('')}</div>${[advice, fixes, odds][t]()}</div>`; },
  tools() {
    const T = [['set', '設定', '評分標準、PR 標示、截圖記錄', 'settings'], ['shot', '截圖分析', '沒開沉浸式時，用截圖評分並記下來', 'analyze'], ['photo', '拍照分析', 'PS5、電腦玩家拍螢幕', 'photo'], ['live', '錄影模式', '鏡頭對著電視或電腦，換一顆就更新', 'live'], ['hand', '手動評分', '自己選詞條，馬上算', 'manual'], ['panel', '面板分析', '雙暴、共效和推薦值差多少', 'panel'], ['gear', '完整傷害表', '每一招、每個乘區的細節', 'damage'], ['rank', '查排行', '和全服玩家比', 'rank'], ['card', '出圖分享', '全角色總覽、戰力卡', 'share'], ['star', '星聲計算', '幾抽能到手', 'planner'], ['dice', '開調統計', '每一孔的紀錄與手氣', 'tuning'], ['cloud', '帳號與備份', S.settings.account ? '已登入' : '訪客', 'backup'], ['talk', '建議與回報', '可以附截圖', 'feedback']];
    return `<div class="in"><div class="ti" style="padding-bottom:8px">工具</div>${T.map((t) => `<button class="tl" ${t[3] === 'settings' ? 'data-a="go" data-p="settings"' : t[3] === 'share' ? 'data-a="act" data-v="share"' : `data-a="open" data-v="${t[3]}"`}>${ic(t[0])}<span><b>${t[1]}</b><span>${t[2]}</span></span></button>`).join('')}<p class="sy">${esc(S.version)}</p><div class="sx"><button class="lnk" data-a="open" data-v="about">關於與隱私</button></div></div>`;
  },
  /** 看不出號位的那顆：有存當時的畫面就看著選。 */
  slot(id) {
    const p = S.pending.find((x) => x.id === id); if (!p) return '<div class="in"><button class="bk" data-a="back">返回</button><div class="sx" style="padding-top:64px"><p class="lead">這顆已經處理好了</p></div></div>';
    const r = own(p.role);
    return `<div class="in"><button class="bk" data-a="back">返回</button><div class="ti" style="padding-top:52px">這顆在幾號位？</div><div class="sx"><p class="sub">${show(p.role)}裝備中・${esc(p.name)}・COST ${p.cost}・${esc(MAIN(p.main))}</p>
      ${p.img ? `<button class="scr" data-a="big"><img src="/pending/${esc(id)}" alt="當時的遊戲畫面"><span>點一下全螢幕看</span></button>` : `<p class="note">${S.settings.shots ? '這顆沒有存到當時的畫面。' : '到設定開啟聲骸截圖記錄，下次就能看著當時的畫面選。'}</p>`}
      <div class="sl">${[1, 2, 3, 4, 5].map((i) => `<button data-a="place" data-v="${i}"><b>${i}</b><small>${r?.scores?.[i - 1] != null ? '現在 ' + r.scores[i - 1].toFixed(0) + ' 分' : '還沒記'}</small></button>`).join('')}</div>${subs(p.subs)}<button class="lnk" data-a="place" data-v="0">不用記這顆</button></div></div>`;
  },
  tour() {
    const T = tour.steps(), i = Math.min(tour.i, T.length - 1), t = T[i];
    return `<div class="in tour">${i ? '<button class="bk" data-a="prev">上一步</button>' : ''}${i < T.length - 1 ? '<button class="skip" data-a="endtour">略過</button>' : ''}<div class="st0">${T.map((_, k) => `<i class="${k <= i ? 'on' : ''}"></i>`).join('')}</div><h2>${t.t}</h2><div class="tx">${t.b}</div>${t.play ? BALL() : ''}<div class="ft">${t.f || '<button class="big" data-a="next">下一步</button>'}</div></div>`;
  },
  settings() {
    const s = S.settings, mb = (b) => (b / 1048576).toFixed(1), sw = (k, t, h) => `<button class="set" role="switch" aria-checked="${s[k]}" data-a="sw" data-k="${k}"><span>${t}<small>${h}</small></span><i class="sw2"></i></button>`;
    const pick = (k, l, now) => `<div class="op">${l.map(([v, t]) => `<button data-a="opt" data-k="${k}" data-v="${v}" aria-pressed="${v === now}">${t}</button>`).join('')}</div>`;
    return `<div class="in"><button class="bk" data-a="back">返回</button><div class="ti" style="padding-top:52px">設定</div><div class="sx"><h3>評分標準</h3>${pick('standard', s.standards, s.standard)}<p class="note">${esc(s.standards.find((a) => a[0] === s.standard)[2])}</p>
      <h3>沉浸式與錄影模式</h3>${sw('pr', '標示 PR', 'PR 97＝贏過 97% 同樣開到這裡的聲骸，只看副詞條')}${sw('auto', '自動辨識', '手機橫放、出現聲骸就標註；低電量時暫停')}${sw('follow', '自動切換角色', '看到「X 裝配中」就改用 X 的權重')}${sw('users', '顯示適合誰用', '換給別的角色更好時列出來')}${sw('charts', '多放幾張圖', '預設只放最有用的一張；打開後機率、傷害、適合誰都會畫')}${sw('mask', '遮住特徵碼', '沉浸式執行時蓋住遊戲右下角的 UID，錄影或直播也看不到')}${sw('haptic', '震動回饋', '點懸浮球辨識完成時輕震')}
      <h3>聲骸截圖記錄</h3>${sw('shots', '存下聲骸小圖', '在紀錄裡直接看到是哪一顆')}${s.shots ? `<p class="sub" style="margin-top:10px">最多存幾張</p>${pick('limit', s.limits.map((v) => [v, v + ' 張']), s.limit)}` : ''}<p class="note">${s.shotCount ? `現在 ${s.shotCount} 張，${mb(s.shotBytes)} MB。` : ''}存名稱到套裝那一欄，不含特徵碼。看不出號位時會暫存當時畫面讓你對照（特徵碼已蓋掉），選好就刪。圖片只存在手機，不會上傳。滿了先刪沒人需要的舊圖。</p>${s.shotCount ? '<button class="lnk" data-a="wipe">清除所有截圖</button>' : ''}
      <h3>止損難度</h3>${pick('level', s.levels, s.level)}<p class="note">沉浸式說「不要繼續」的嚴格程度，老玩家最嚴。</p>
      <h3>資料</h3>${sw('update', '自動在背景更新', '接上 Wi-Fi 時更新權重、傷害資料與攻略站')}<button class="lnk" data-a="act" data-v="update">現在更新</button><button class="lnk" data-a="open" data-v="weights">自訂權重</button><button class="lnk" data-a="open" data-v="settings">更多設定</button><button class="lnk" data-a="go" data-p="tour">重看教學</button>
      <h3>GAMEZH</h3><button class="set" data-a="act" data-v="site"><span>聲骸分析網站<small>用瀏覽器打開，上傳圖卡看全服排名</small></span>${GO}</button></div></div>`;
  },
};
/* 新手教學：四頁，第三頁可以直接練習小圓鈕 */
const tour = { i: 0, did: {}, steps: () => [
  { t: '每顆聲骸該留還是該換，<br>直接告訴你', b: '<p><b>在遊戲裡</b>，分數和建議會標在聲骸旁邊。</p><p><b>在 App 裡</b>，看每位角色先換哪個號位、傷害會多多少。</p><p class="note">看過的聲骸會自動記下來，不用自己輸入。</p><div class="demo"><div><span>暴擊傷害　<b>17.4%</b></span><em>+9.1</em></div><div><span>暴擊　<b>8.1%</b></span><em>+8.4</em></div><div class="no"><span>防禦　<b>50</b></span><em>沒用</em></div><strong>換 5 號位・整體傷害 +8%</strong><small>遊戲裡會看到的樣子</small></div>' },
  { t: '怎麼開始', b: `<ol><li>按下方的<b>開始沉浸式</b></li><li>${S.one ? '系統問要分享什麼時，保持<b>單一應用程式</b>，再選<b>鳴潮</b>。其他 App 都不會被看到' : '允許螢幕擷取，App 會幫你打開鳴潮'}</li><li>手機橫放，打開角色的聲骸，把<b>五個號位各點開一次</b></li></ol><p class="note">五顆都記到後，傷害和建議就會自己算好。</p>` },
  { t: '小圓鈕怎麼用', b: '<p>它會停在遊戲畫面邊上。在這裡試一次：</p>', play: 1 },
  { t: '要存下聲骸的截圖嗎？', b: '<p>紀錄裡會多一張小圖，一眼看出是哪一顆；看不出號位時，也能看著當時的畫面選。</p><p class="note">特徵碼不會存進去。圖片只放在手機，不上傳，最多 300 張（約 10 MB）。隨時可以到設定關閉或清除。</p>', f: '<button class="big" data-a="shots" data-v="1">好，存下來</button><button class="lnk wide" data-a="shots" data-v="0">先不用</button>' }] };
const TRY = [['tap', '點一下', '重新辨識；標註還在時點一下會重讀'], ['hold', '按住不放', '打開選單：換角色、換評分標準、回 App'], ['drag', '按住拖曳', '換到不擋畫面的位置'], ['five', '連點五下', '關閉沉浸式']];
const BALL = () => `<div class="yard"><i class="ball">${ic('scan', 26)}</i><span class="msg"></span></div><ul class="tries">${TRY.map(([k, a, b]) => `<li data-t="${k}" class="${tour.did[k] ? 'ok' : ''}"><b>${a}</b><span>${b}</span></li>`).join('')}</ul>`;
function practice() {
  const y = $('.yard'), b = $('.ball'); if (!y) return;
  let x0, y0, l, t, hold, moved, held, taps = [];
  const did = (k, m) => { tour.did[k] = 1; $(`[data-t="${k}"]`)?.classList.add('ok'); $('.msg').textContent = m; };
  b.onpointerdown = (e) => { b.setPointerCapture(e.pointerId); x0 = e.clientX; y0 = e.clientY; l = b.offsetLeft; t = b.offsetTop; moved = held = false; hold = setTimeout(() => { held = true; did('hold', '選單打開了'); }, 450); };
  b.onpointermove = (e) => { if (x0 === undefined || held) return; const dx = e.clientX - x0, dy = e.clientY - y0; if (!moved && Math.hypot(dx, dy) < 8) return; moved = true; clearTimeout(hold); b.style.left = Math.max(0, Math.min(y.clientWidth - 56, l + dx)) + 'px'; b.style.top = Math.max(0, Math.min(y.clientHeight - 56, t + dy)) + 'px'; };
  b.onpointerup = b.onpointercancel = () => { clearTimeout(hold); if (x0 === undefined) return; x0 = undefined; if (moved) { b.style.left = (b.offsetLeft + 28 < y.clientWidth / 2 ? 0 : y.clientWidth - 56) + 'px'; return did('drag', '放開後會靠到邊上'); } if (held) return; const n = Date.now(); taps = taps.filter((v) => n - v < 2200).concat(n); if (taps.length >= 5) { taps = []; return did('five', '關閉了，遊戲畫面恢復乾淨'); } if (taps.length >= 3) return void ($('.msg').textContent = `再點 ${5 - taps.length} 下就會關閉`); did('tap', '辨識完成，分數會標在聲骸旁'); };
}
const ver = () => `<div class="ver">${esc(S.version).replace('・', '<br>')}</div>`;

/* 配裝 */
const subs = (list, lock) => `<div class="sub2">${list.map((s) => `<i class="${lock ? (lock.includes(s[0]) ? 'hi' : 'no') : s[2] ? '' : 'no'}"><em>${NAME(esc(s[0]))}<span>${val(s[0], s[1])}</span></em>${tier(s[3], s[4] || 8)}</i>`).join('')}</div>`;
const pic = (e, who) => e.shot ? `<div class="cap">${who ? `${img(who)}<span>${show(who)}${e.worn ? ` ${e.worn} 號位` : '用'}</span>` : ''}<span>${esc(e.set || '套裝沒讀到')}</span></div><img class="shot" src="/shot/${esc(e.id)}" alt="這顆的截圖">` : '';
function goals(r) {
  const l = Object.entries(r.want); if (!l.length) return '';
  const est = !r.panel && r.calc;
  return `<h3>面板目標</h3>${l.map(([k, v]) => { const x = panel(r, k), d = x === undefined ? null : v - x, u = FLAT.includes(k) ? '' : '%'; const m = Math.max(v, x || 0) * 1.12; return `<div class="ln"><div><span>${NAME(k)} ${x === undefined ? '' : `${+x.toFixed(1)}${u} <small>／ ${v}${u}</small>`}</span><b class="${d === null ? 'dim' : d <= 0 ? 'good' : ''}">${d === null ? v + u : d <= 0 ? '達標' : '差 ' + d.toFixed(1) + u}</b></div><i class="gm ${d !== null && d <= 0 ? 'ok' : ''}" style="--v:${(x || 0) / m * 100}%;--w:${v / m * 100}%"></i></div>`; }).join('')}${r.check?.length ? r.check.map((c) => `<p class="dg ${c[0]}">${esc(c[1])}</p>`).join('') : ''}<p class="note">${est ? '目前數值由傷害引擎推算；在遊戲打開「屬性詳情」就會換成實際的。' : r.panel ? `目前數值來自${esc(r.panelFrom)}，${esc(r.panelTime)}。` : '在遊戲打開「屬性詳情」，或登入攻略站，就會知道還差多少。'}</p>`;
}
function gear(r) {
  if (!r.count) return `<p class="lead">還沒看過${show(r.name)}的聲骸</p><p class="sub">按下方「開始」，進遊戲把五顆聲骸各點開一次就會記下來。攻略站不提供聲骸資料。</p><button class="lnk" data-a="open" data-v="loadout" data-r="${esc(r.name)}">從電腦版匯入</button>${goals(r)}`;
  const b = best(r.calc), low = r.scores.reduce((a, v, i) => v !== null && (a < 0 || v < r.scores[a]) ? i : a, -1), i = +(st['s' + r.name] ?? -1), e = r.echoes[i], hot = b && !r.support && b.gain > .02 ? b.slot - 1 : r.count > 1 ? low : -1, s = r.calc?.slots.find((x) => x.slot === i + 1);
  later((x) => peaks(x, r, i), '.pk canvas', 196);
  const head = i < 0 ? (b && !r.support ? (b.gain > .02 ? `<p class="lead">先換 ${b.slot} 號位，傷害 <span class="good">${pct(b.gain)}</span></p>` : '<p class="lead">五顆都不用急著換</p>') : r.support ? '<p class="lead">先把面板目標補滿，再看分數</p>' : `<p class="lead">${low + 1} 號位最低，${r.scores[low].toFixed(1)} 分</p>`) + '<p class="sub">點號位看那一顆的細節</p>' : !e ? `<p class="lead">${i + 1} 號位還沒看過</p><p class="sub">在遊戲裡點開它就會記住。</p>` : r.support ? `<p class="lead">${i + 1} 號位・${e.points.toFixed(1)} 分</p><p class="sub">先把面板目標補滿，再看分數。</p>` : s ? (s.gain > .02 ? `<p class="lead">換掉 ${i + 1} 號位，傷害 <span class="good">${pct(s.gain)}</span></p><p class="sub">找有 ${r.calc.wanted.slice(0, 3).map(NAME).join('、')} 的</p>` : `<p class="lead">${i + 1} 號位不用換</p><p class="sub">普通的好聲骸換上去也不會更痛。</p>`) : `<p class="lead">${i + 1} 號位・${e.points.toFixed(1)} 分${i === low && r.count > 1 ? '，記過的裡面最低' : ''}</p>`;
  return `<div class="pk"><canvas></canvas>${[0, 1, 2, 3, 4].map((k) => `<button data-a="st" data-k="s${esc(r.name)}" data-v="${k === i ? -1 : k}" style="left:${10 + k * 20}%" aria-pressed="${k === i}"><span>${r.scores[k]?.toFixed(1) ?? '—'}<small>${k + 1} 號位</small></span></button>`).join('')}</div>
    <div class="five">${r.echoes.map((x, k) => `<button data-a="st" data-k="s${esc(r.name)}" data-v="${k === i ? -1 : k}" aria-pressed="${k === i}" class="${k === hot ? 'hot' : ''}">${x ? `<b>C${x.cost}</b><b class="m">${esc(SHORT(MAIN(x.main)))}</b>${x.subs.map((q) => `<span class="${q[2] ? '' : 'no'}"><i>${SHORT(NAME(q[0]))}</i>${q[1]}</span>`).join('')}` : '<b class="dim">沒看過</b>'}</button>`).join('')}</div>${head}
    ${e ? `<p class="sub" style="margin-top:10px">${esc(e.name)}・COST ${e.cost}・${esc(MAIN(e.main))}${e.level < 25 ? `・+${e.level}` : ''}<br><span class="${e.set ? 'dim' : 'gold'}">${esc(e.set) || '套裝沒讀到，傷害會偏低，請到編輯配裝選一下'}</span></p>${subs(e.subs)}${pic(e, r.name)}` : ''}
    <button class="lnk" data-a="open" data-v="loadout" data-r="${esc(r.name)}">編輯配裝</button><button class="lnk" data-a="share" data-r="${esc(r.name)}">出圖分享</button>${goals(r)}`;
}
function peaks(k, r, sel) {
  const w = W(), u = w / 5, s = r.scores, full = r.full, lo = best(r.calc) && !r.support && best(r.calc).gain > .02 ? best(r.calc).slot - 1 : -1, amp = (v) => v == null ? 0 : 14 + Math.max(0, v / full - .2) * 170, spans = $$('.pk span');
  const f = (i, q, T) => { let v = 0; for (let j = 0; j < 5; j++) v += Math.exp(-((i - (j + .5) * u) ** 2) / (u * u * .067)) * amp(s[j]); return 184 - v * q + Math.sin(i / 34 + T * 1.5) * 2 * q; };
  return (T) => { k.clearRect(0, 0, w, 196); for (let m = 5; m >= 0; m--) for (let j = 0; j < 5; j++) { k.beginPath(); for (let i = j * u; i <= (j + 1) * u + 1; i += 2.5) k.lineTo(i, f(i, 1 - m * .15, T)); k.strokeStyle = `rgba(${j === lo ? '255,138,120' : col(r.name)},${(j === sel ? 1 : .5) * (m ? .5 - m * .06 : 1)})`; k.lineWidth = m ? 1 : j === sel ? 2.6 : 1.5; k.stroke(); }
    spans.forEach((e, j) => { e.style.top = f((j + .5) * u, 1, T) - 46 + 'px'; if (j === lo) e.style.color = '#ff8a78'; }); };
}

/* 傷害 */
const teamPick = (r, c) => c.teams.length ? `<h3>和誰一隊</h3><div class="tm"><button data-a="team" data-v="" aria-pressed="${!c.team}"><div>${img(r.name)}</div>單人</button>${c.teams.map((t) => `<button data-a="team" data-v="${esc(t.key)}" aria-pressed="${c.team === t.key}"><div>${t.who.map((n) => img(n)).join('')}</div>${t.who.map((n) => show(n).replace('漂泊者·', '漂')).join('＋')}</button>`).join('')}</div>` : '';
function damage(r) {
  const c = r.calc; if (!c) return waiting(r.name);
  const k = 'k' + r.name, z = +(st[k] ?? -1), sk = c.skills[z], g = sk ? sk[2] : c.gain, on = g.filter((a) => a[2] > .0005), top = on[0], over = c.crit > 1.0005, dead = g.filter((a) => a[2] <= .0005), any = c.teams.length > 0;
  const bad = c.slots.filter((s) => s.miss.length && s.have.length < Math.min(2, c.top.length) || s.have.length < 2 && s.gain > .02);
  const lead = !top ? '<p class="lead">再刷詞條也不會更痛</p>' : `<p class="lead">現在最該刷 <span class="good">${NAME(top[0])}</span></p>`;
  const critLine = over ? `<p class="sub"><b class="bad">暴擊溢出 ${((c.crit - 1) * 100).toFixed(1)}%</b>：${c.team ? '這一隊的加成算進來，' : ''}戰鬥中暴擊已滿，多的可以換成暴擊傷害。</p>` : c.crit ? `<p class="sub">戰鬥中暴擊 ${(c.crit * 100).toFixed(1)}%${c.team ? '（含隊友加成）' : ''}，還沒溢出。</p>` : '';
  return `${teamPick(r, c)}${r.support ? '<p class="note">他是輔助，先看面板目標。下面只算他自己打的傷害。</p>' : ''}${lead}${critLine}${any && !c.team ? '<p class="note">有固定隊伍的話先在上面選，隊友給的暴擊也要算，才不會刷過頭。</p>' : ''}${r.count < 5 ? `<p class="note gold">只記到 ${r.count}／5 顆聲骸，數字會偏低。</p>` : ''}
    <div style="margin-top:8px">${on.map((a, i) => line(`${NAME(a[0])} <small>多 ${val(a[0], a[1])}</small>`, pct(a[2]), i ? '' : 'first')).join('')}${dead.map((a) => `<div class="ln z"><div><span>${NAME(a[0])}</span><b>沒用</b></div></div>`).join('')}</div><p class="note">都以一條中間檔位的詞條來比。</p>
    <h3>${sk ? '只看這一招' : '點一招，只看那一招要刷什麼'}</h3>${c.skills.map((s, i) => `<button class="ln sk" data-a="st" data-k="${esc(k)}" data-v="${z === i ? -1 : i}" aria-pressed="${z === i}"><div><span>${esc(s[0])}</span><b>${s[1].toLocaleString()}</b></div></button>`).join('')}<p class="note">一招平均打多少，已含暴擊機率${c.team ? '和隊友加成' : ''}。</p>
    ${r.count ? `<h3>哪幾個號位該換</h3>${bad.length ? bad.map((s, i) => `<button class="ln ${i ? '' : 'first'}" data-a="slot" data-v="${s.slot - 1}"><div><span>${s.slot} 號位 <small>${s.have.length ? `只有 ${s.have.map(NAME).join('、')}` : '三條都沒有'}</small></span><b>${s.gain > .0005 ? pct(s.gain) : '先不急'}</b></div></button>`).join('') + `<p class="note">前三有用的詞條是 ${c.top.map(NAME).join('、')}。右邊是換成一顆普通好聲骸後的傷害。</p>` : `<p class="sub">每個號位都有帶到 ${c.top.map(NAME).join('、')}，不用急著換。</p>`}` : ''}`;
}

/* 武器與命座 */
function grow(r) {
  const c = r.calc; if (!c) return waiting(r.name);
  const now = c.chain, key = c.keys.find((x) => x > now), z = +(st['c' + r.name] ?? key ?? now), ch = c.chains, mx = Math.max(...ch) + 1, b = best(c);
  const step = r.own ? [b && !r.support && r.count === 5 && [`換 ${b.slot} 號位聲骸`, b.gain], now < 6 && [`抽到 ${now + 1} 鏈`, ch[now + 1]], c.rank < 5 && [`武器疊到 ${c.rank + 1} 階`, c.ranks[c.rank]]].filter((a) => a && a[1] > .001).sort((x, y) => y[1] - x[1]) : [];
  later((x) => { const w = W(), u = w / 7, X = (i) => (i + .5) * u, Y = (i) => 132 - (ch[i] + 1) / mx * 100; return (T) => { x.clearRect(0, 0, w, 176); const f = (p) => { const i = Math.max(0, Math.min(5.999, p / u - .5)), a = i | 0, t = i - a, s = t * t * (3 - 2 * t); return Y(a) + (Y(a + 1) - Y(a)) * s; }; for (let m = 5; m >= 0; m--) wave(x, (p) => 140 - (140 - f(p)) * (1 - m * .15) + Math.sin(p / 34 + T * 1.4 + m * .3) * 1.8, col(r.name), m ? .4 - m * .05 : 1, m ? 1 : 2.2); for (let i = 0; i < 7; i++) { const k = c.keys.includes(i), q = i === z ? 6 : k ? 5 : 3; x.save(); x.translate(X(i), Y(i)); x.rotate(Math.PI / 4); x.fillStyle = i === z ? '#fff' : k ? '#f0d999' : `rgb(${col(r.name)})`; x.fillRect(-q, -q, q * 2, q * 2); x.restore(); } x.font = '700 14px "Noto Sans CJK TC",sans-serif'; x.textAlign = 'center'; x.fillStyle = '#fff'; x.fillText(z === now ? (r.own ? '現在' : '0 鏈') : pct(ch[z], 0), Math.max(26, Math.min(w - 26, X(z))), Y(z) - 14); }; }, '.cu canvas', 176);
  const top = 1 + Math.max(...c.weapons.map((w) => w[3])), why = c.why[z];
  return `${c.team ? `<p class="note">以${esc(c.team)}的隊伍計算。</p>` : ''}${step.length ? `<h3>下一步比一比</h3>${step.map((a, i) => line(a[0], pct(a[1]), i ? '' : 'first')).join('')}` : ''}
    <p class="lead">${key ? `命座的關鍵是 ${key} 鏈` : now === 6 ? '已經滿鏈' : '後面的鏈提升都不大'}</p><div class="cu"><canvas></canvas>${ch.map((v, i) => `<button data-a="st" data-k="c${esc(r.name)}" data-v="${i}" style="left:${(i + .5) / 7 * 100}%" aria-pressed="${i === z}"><span>${i} 鏈</span></button>`).join('')}</div>
    <p class="sub">${z === now ? (r.own ? `你現在 ${now} 鏈` : '從 0 鏈開始算') : `${z} 鏈比${r.own ? '現在' : ' 0 鏈'} ${pct(ch[z])}`}${why ? `，${esc(why)}` : ''}</p>${r.own && z !== now ? `<button class="lnk" data-a="put" data-k="chain" data-v="${z}">我其實是 ${z} 鏈</button>` : ''}
    ${r.own ? '<h3>你的武器</h3>' : ''}${r.own ? `<button class="wp" data-a="weapons">${weapon(c.weapon)}<span>${esc(c.weapon)}<br><span class="dim" style="font-size:14px">${c.weapon_known ? '點這裡換一把' : '不知道你用哪把，先用推薦的；點這裡選'}</span></span></button><div class="op">${[1, 2, 3, 4, 5].map((i) => `<button data-a="put" data-k="rank" data-v="${i}" aria-pressed="${i === c.rank}">${i} 階</button>`).join('')}</div><p class="note">攻略站沒有疊階資料，選一次就會記住。疊到 5 階比 1 階 ${pct((1 + c.ranks[4]) / (1 + c.ranks[0]) - 1)}。</p>` : ''}
    <h3>武器比較</h3>${c.weapons.map((w) => `<div class="wp">${weapon(w[0])}<div class="ln"><div><span>${esc(w[0])} <small>${w[1]} 星・${w[2]} 階</small></span><b class="${w[4] ? 'gold' : w[3] > .001 ? 'good' : 'dim'}">${w[4] ? (r.own ? '現在用的' : '推薦') : Math.abs(w[3]) < .001 ? '一樣' : pct(w[3])}</b></div></div></div>`).join('')}<p class="note">數字是整體傷害差多少。5 星算 1 階、4 星算 5 階；只算角色自己打的傷害${r.support ? '，輔助請以攻略為準' : ''}。</p>`;
}

/* 攻略 */
function tips(r) {
  const kv = (a, b) => `<div class="kv"><span>${a}</span><span>${b}</span></div>`, m = Object.entries(r.mains).sort((a, b) => b[0] - a[0]);
  return `${r.sets ? `<h3>刷這套</h3><div class="g3">${esc(r.sets)}</div>${r.mainEcho ? `<p class="sub">首位放 ${esc(r.mainEcho)}</p>` : ''}` : '<p class="sub" style="padding-top:18px">官方攻略站還沒有這位角色的套裝資料。</p>'}
    ${m.length ? `<h3>主詞條</h3>${m.map(([c, l]) => kv(`COST ${c}`, l.map((k) => NAME(k).replace('屬性', r.el)).map(esc).join('、'))).join('')}` : ''}${r.top.length ? `<h3>副詞條先看</h3><div class="g3">${r.top.map(NAME).map(esc).join(' ＞ ')}</div>` : ''}
    ${r.own ? goals(r) : Object.keys(r.want).length ? `<h3>面板目標</h3>${Object.entries(r.want).map(([k, v]) => kv(NAME(k), v + (FLAT.includes(k) ? '' : '%'))).join('')}` : ''}
    ${r.guideWeapons?.length ? `<h3>推薦武器</h3>${r.guideWeapons.map((w, i) => `<div class="wp">${weapon(w)}<span>${esc(w)}${i ? '' : '<br><span class="gold" style="font-size:14px">首選</span>'}</span></div>`).join('')}` : ''}
    ${r.skills ? `<h3>技能先點</h3><p class="sub">${esc(r.skills).replace(/ &#62; /g, ' ＞ ')}</p>` : ''}
    ${r.mates?.length ? `<h3>隊友</h3>${r.mates.map((g) => `<div class="mt">${g.slice(0, 5).map((z) => `<button data-a="go" data-p="role" data-r="${esc(z[0])}">${img(z)}${show(z[0]).replace('漂泊者·', '')}</button>`).join('')}</div>`).join('')}` : ''}<p class="note">來源：庫洛官方攻略站${r.guideTime ? `，${esc(r.guideTime)} 更新` : ''}；主詞條與副詞條依角色權重。</p>`;
}

/* 紀錄 */
const fetchLog = (k) => { if (!log[k] && !log[k + '?']) { log[k + '?'] = 1; api(k).then((d) => { log[k] = d; delete log[k + '?']; if (cur.page === 'log') paint(); }, () => { log[k] = k === 'odds' ? { roles: [], luck: { count: 0 } } : []; paint(); }); } return log[k]; };
const LOADING = '<div class="sx"><p class="lead">整理中…</p></div>';
const NONE = '<div class="sx"><p class="lead">還沒有紀錄</p><p class="sub">按下方「開始」，在遊戲裡打開聲骸，看過的就會自動記下來並給建議。</p></div>';
const chart = (e, fix) => { const k = e.id + e.role + !!fix; if (charts[k] === undefined) { charts[k] = null; api('chart', { id: e.id, role: e.role, fix: !!fix }).then((d) => { charts[k] = d || 0; paint(); }); } return charts[k]; };
function chartOf(e, fix) {
  const d = chart(e, fix); if (!d) return d === 0 ? '' : '<div style="height:158px"></div>';
  const m = [{ v: d.now / d.full, t: d.end ? '目前' : '這顆', c: '#fff' }], ends = ['0 分', d.full + ' 分']; if (d.worn) m.push({ v: d.worn / d.full, t: '現裝', c: '#ff8a78' });
  if (isHeat()) { const rows = fix ? [['新聲骸', d.fresh, GREY], ['頻整後', d.after, GOLD]] : d.heat; later((x) => { heat(x, rows, col(e.role), m, ends); return null; }, `[data-c="${e.id}"]`, rows.length * HEAT_ROW + 40); }
  else later((x) => (T) => dist(x, 132, fix ? [[d.after, GOLD]] : d.end ? [[d.fresh, GREY], [d.end, col(e.role)]] : [[d.fresh, col(e.role)]], m, T, ends), `[data-c="${e.id}"]`, 132);
  const words = isHeat() ? (fix ? '越亮越常落在那個分數。' : '每多開一孔，最後會落在幾分；越亮越可能。') : fix ? '鎖住兩條後，洗出來的分數分布。' : d.end ? '亮色是開滿後的分布，灰色是全新聲骸。' : ((q) => `PR ${q}：贏過 ${q}% 的新聲骸。`)(Math.max(1, Math.min(99, Math.floor(d.rank * 100))));
  return chartBox(e.id) + `<p>${words}</p>`;
}
const more = (l, k) => { const n = +(st['n' + k] || 40); return [l.slice(0, n), l.length > n ? `<div class="sx"><button class="lnk" data-a="st" data-k="n${k}" data-v="${n + 60}">還有 ${l.length - n} 顆，再看更多</button></div>` : '']; };
const hint = () => S.settings.shots ? '' : '<div class="sx"><button class="lnk" data-a="go" data-p="settings">想看聲骸圖片？到設定開啟截圖記錄</button></div>';
const meta = (e) => `COST ${e.cost}・${esc(MAIN(e.main))}・+${e.level}${e.set ? '・' + esc(e.set) : ''}`;
function advice() {
  const l = fetchLog('advice'); if (!l) return LOADING; if (!l.length) return NONE;
  const word = (e) => ({ wear: [e.breaks ? 'gold' : 'good', e.breaks ? `給${show(e.role)}，但會拆 ${e.breaks} 件套` : `給${show(e.role)}換上`, e.gain !== undefined ? `傷害 ${pct(e.gain)}` : `多 ${(e.points || 0).toFixed(1)} 分`], open: ['gold', '值得繼續開', e.chance ? `${p0(e.chance)} 贏過現裝` : ''], try: ['', '再開一孔看看', `${p0(e.chance)} 贏過現裝`], stop: ['bad', '停手，別再開', e.chance !== undefined ? (e.chance < .001 ? '贏不了現裝' : `${p0(e.chance)} 贏過現裝`) : '開歪了'], fix: ['gold', '值得頻整，別當素材', ''], maybe: ['', `${show(e.role)}可以帶`, '他的現裝還沒看過'], none: ['dim', '沒人需要', '可以當素材'] })[e.kind];
  const open = st.open, [some, rest] = more(l, 'a');
  return some.map((e) => { const [c, a, b] = word(e), o = open === e.id; return `<div class="it"><button data-a="unfold" data-v="${e.id}" aria-expanded="${o}"><h4><div class="${c}">${a}</div><span>${b}</span>${GO}</h4><p>${e.kind === 'none' ? '' : `${show(e.role)}${e.slot ? ` ${e.slot} 號位` : ''}・`}${meta(e)}</p></button>${o ? `${chartOf(e)}${subs(e.subs)}${pic(e, e.kind === 'none' ? '' : e.role)}${e.kind === 'stop' && e.fresh > e.chance ? `<p style="margin-top:8px">拿一顆新的開滿，有 ${p0(e.fresh)} 贏過現裝，比繼續開這顆划算。</p>` : ''}${e.breaks ? '<p style="margin-top:8px" class="gold">這個傷害沒算套裝效果，拆了可能反而變低。</p>' : ''}${e.others?.length ? `<p style="margin-top:8px">也適合 ${e.others.map(show).join('、')}</p>` : ''}<button class="lnk" data-a="forget" data-v="${e.id}">從紀錄刪除</button>` : ''}</div>`; }).join('') + `<div class="sx"><p class="note">身上穿的不列在這裡。</p></div>` + rest + hint();
}
function fixes() {
  const l = fetchLog('fixes'); if (!l) return LOADING;
  const intro = '<p class="sub" style="padding:14px 20px 4px">兩條重要詞條開得很高、其他歪掉的，會自動收進這裡。用最少頻整器的排前面。</p>';
  if (!l.length) return intro + '<div class="sx"><p class="lead">目前沒有適合頻整的</p></div>';
  const open = st.fix, [some, rest] = more(l, 'f');
  return intro + some.map((e) => { const o = open === e.id; return `<div class="it"><button data-a="unfix" data-v="${e.id}" aria-expanded="${o}"><h4><div class="${e.worth ? 'gold' : 'dim'}">${e.worth ? '值得頻整' : '先收著'}</div><span>平均 ${e.tuners < 10 ? e.tuners.toFixed(1) : Math.round(e.tuners).toLocaleString()} 個頻整器</span>${GO}</h4><p>${show(e.role)}${e.worn ? ` ${e.worn} 號位正在穿` : '用'}・${e.lock.length ? `鎖 ${e.lock.map(NAME).join('＋')}` : '不用鎖'}</p></button>${o ? `${chartOf(e, true)}<p>洗一次用 ${e.cost1} 個，${p0(e.improve)} 會變好；${esc(e.target)}平均花 ${e.tuners.toFixed(1)} 個。</p><p>${meta(e)}</p>${subs(e.subs, e.lock)}${pic(e, e.role)}` : ''}</div>`; }).join('') + '<div class="sx"><p class="note">建議最多花 3 個。頻整器很難拿，超過的先收著。</p></div>' + rest + hint();
}
function odds() {
  const d = fetchLog('odds'); if (!d) return LOADING; const l = d.roles, k = d.luck;
  const pick = l.find((r) => r.role === st.odds) || l[0], n = (c) => c > .66 ? '1 到 2 顆' : c > 1e-4 ? `平均 ${Math.round(1 / c).toLocaleString()} 顆` : '幾乎不可能';
  let a = '<p class="lead">再開幾顆會有更好的？</p><p class="sub">記過配裝的角色會列在這裡。</p>', b = '';
  if (l.length) {
    if (isHeat()) later((x) => { heat(x, l.map((r) => [official(r.role).split('·').pop().slice(0, 5), r.bins, col(r.role)]), GOLD, l.map((r, i) => ({ r: i, v: r.now / r.full, c: '#fff' })), ['0 分', '滿分']); return null; }, '[data-c="odds"]', l.length * HEAT_ROW + 40);
    else later((x) => (T) => dist(x, 132, [[pick.bins, col(pick.role)]], [{ v: pick.now / pick.full, t: '現裝', c: '#ff8a78' }], T, ['0 分', pick.full + ' 分']), '[data-c="odds"]', 132);
    a = `<p class="lead">再開幾顆會有更好的？</p>${chartBox('odds')}<p class="note">${isHeat() ? '每列是一位角色，越亮的分數越常開到；白線是現裝。' : `${show(pick.role)} ${pick.slot} 號位：一般人開滿後的分數分布。`}</p>${l.map((r) => `<button class="ln ${r === pick ? 'first' : ''}" data-a="st" data-k="odds" data-v="${esc(r.role)}"><div><span>${show(r.role)} ${r.slot} 號位</span><b>${n(r.chance)}</b></div></button>`).join('')}<p class="note">以同主詞條、開滿的新聲骸計算。</p>`;
  }
  if (!k.count) b = '<p class="lead" style="margin-top:28px">你的手氣</p><p class="sub">強化聲骸時開著沉浸式，每開一孔就會記下來，和官方機率比。</p>';
  else {
    const t = k.percentile > .53 ? '比平均好' : k.percentile < .47 ? '比平均差一點' : '和平均差不多';
    if (isHeat()) later((x) => { const rows = k.stats.map((s) => { const c = s[3].map((q) => q[1]), w = 8; return [NAME(s[0]).replace('共鳴', '').replace('效率', '共效').slice(0, 5), Array.from({ length: w }, (_, i) => c[Math.floor(i * c.length / w)] || 0), GOLD]; }); heat(x, rows, GOLD, [], ['低檔', '高檔']); return null; }, '[data-c="luck"]', k.stats.length * HEAT_ROW + 40);
    else later((x) => (T) => dist(x, 132, [[k.fair, GREY], [k.mine, GOLD]], [], T, ['數值低', '數值高']), '[data-c="luck"]', 132);
    const ln = (q, x, y) => `<div class="ln"><div><span>${q}</span><b class="${x >= y ? 'good' : ''}">${(x * 100).toFixed(1)}% <small>／ 官方 ${(y * 100).toFixed(1)}%</small></b></div></div>`;
    b = `<p class="lead" style="margin-top:28px">你的手氣${t}</p>${chartBox('luck')}<p class="note">${isHeat() ? '每列是一種詞條，越亮的檔位你開到越多次。' : `金色是你的 ${k.count} 孔，灰色是官方機率。`}</p>${ln('開到雙暴', k.crit, k.critOdds)}${k.usefulTotal ? ln('開到有用的詞條', k.useful, k.usefulOdds) : ''}<p class="note">${k.enough ? '' : '紀錄還不夠多，先參考就好。'}</p>${k.pending ? `<button class="lnk" data-a="open" data-v="tuning">有 ${k.pending} 孔待確認</button>` : ''}`;
  }
  return `<div class="sx">${a}${b}</div>`;
}

/* ---- 換頁與互動 ---- */
const $ = (s) => app.querySelector(s), $$ = (s) => [...app.querySelectorAll(s)];
let after = []; const later = (make, sel, h) => after.push([make, sel, h]);
const NAV = [['role', '角色', 'home'], ['log', '紀錄', 'log'], 0, ['guide', '攻略站', 'site'], ['tool', '工具', 'tools']];
function paint(top) {
  if (!S) return;
  const y = top ? 0 : $('.sc')?.scrollTop || 0, x0 = $$('.tm,.fl').map((e) => e.scrollLeft), typing = document.activeElement?.matches?.('.q input'), sheet = $('.sheet'), said = $('.toast');
  after = []; fx = []; app.classList.toggle('full', cur.page === 'tour');
  const tab = { home: 0, role: cur.from === 'site' ? 2 : 0, log: 1, site: 2, tools: 3, settings: 3, slot: 0 }[cur.page]; let i = -1;
  app.innerHTML = `<div class="sc" style="--el:${cur.page === 'role' ? col(cur.arg) : GOLD}">${P[cur.page](cur.arg)}</div><div class="toast" role="status"></div>${S.running ? '<div class="on2"><span>沉浸式執行中</span><button data-a="act" data-v="stop">結束</button></div>' : ''}<div class="nv">${NAV.map((a) => a ? (i++, `<button data-a="root" data-p="${a[2]}" class="${i === tab ? 'on' : ''}">${ic(a[0])}${a[1]}</button>`) : `<button class="st ${S.running ? 'run' : ''}" data-a="act" data-v="start"><i>${ic(S.running ? 'play' : 'scan', 30)}</i>${S.running ? '回到遊戲' : '開始沉浸式'}</button>`).join('')}</div><button class="strip" data-a="act" data-v="update"></button>`;
  if (sheet) app.append(sheet); if (said) $('.toast').replaceWith(said);
  const c = $('canvas.bg'); bg = c && cv(c, W(), +c.dataset.h);
  for (const [make, sel, h] of after) { const e = $(sel); if (e) { const f = make(cv(e, W(), h)); if (f) fx.push(f); } }
  $$('.tm,.fl').forEach((e, k) => { e.scrollLeft = top ? 0 : x0[k] || 0; }); pictures(); strip(); practice(); $('.sc').scrollTop = y;
  const q = $('.q input'); if (q) { const f = () => { st.q = q.value; $$('.gr button').forEach((b) => { b.style.display = (b.dataset.r + official(b.dataset.r)).includes(q.value.trim()) ? '' : 'none'; }); }; q.oninput = f; f(); if (typing) { q.focus(); q.setSelectionRange(99, 99); } }
  draw(still ? 1 : performance.now() / 1000);
}
/** 武器圖要從攻略站抓，抓不到就留線條圖示。 */
const noPic = new Map();
/** 抓不到圖多半是剛好沒網路：過一會再試，不要一直當成沒有圖。 */
let again;
function pictures() { [].forEach((e) => { const n = e.dataset.w; if (Date.now() - (noPic.get(n) || 0) < 15000) return; const im = new Image; im.alt = ''; im.onload = () => e.isConnected && e.replaceWith(im); im.onerror = () => { noPic.set(n, Date.now()); clearTimeout(again); again = setTimeout(pictures, 16000); }; im.src = '/weapon/' + encodeURIComponent(n) + (noPic.has(n) ? '?' + Date.now() : ''); }); }
function strip() { const s = S.status, e = $('.strip'); if (!e) return; const on = s.state !== 'IDLE'; e.classList.toggle('on', on); if (on) { e.style.setProperty('--c', { DONE: 'var(--ok)', ERROR: 'var(--bad)' }[s.state] || 'var(--gold)'); e.innerHTML = `<i style="width:${Math.round(s.progress * 100)}%"></i>${esc(s.text)}`; e.disabled = !['ERROR', 'NOTICE'].includes(s.state); } }
let timer; function toast(t) { const e = $('.toast'); e.textContent = t; e.classList.add('on'); clearTimeout(timer); timer = setTimeout(() => $('.toast')?.classList.remove('on'), 2400); }
function go(page, arg, tab = 0) { hist.push({ ...cur, y: $('.sc')?.scrollTop || 0 }); cur = { page, arg, tab, from: page === 'role' ? (cur.page === 'role' ? cur.from : cur.page) : undefined }; paint(true); }
function back() { if ($('.sheet')) { $('.sheet').remove(); return true; } const p = hist.pop(); if (cur.page === 'tour' && tour.i > 0) { tour.i--; if (p) hist.push(p); paint(true); return true; } if (!p) { if (cur.page === 'home' || cur.page === 'tour') return false; cur = { page: 'home' }; paint(true); return true; } cur = p; paint(true); $('.sc').scrollTop = p.y; return true; }
const sheet = (html) => { $('.sheet')?.remove(); app.insertAdjacentHTML('beforeend', `<div class="sheet" data-a="shut"><div>${html}</div></div>`); };
const item = (a, d, t, s = '') => `<button class="m" data-a="${a}" ${d}>${t}${s ? `<small>${s}</small>` : ''}</button>`;
async function reload() { S = await api('state'); roles = {}; log = {}; charts = {}; clearTimeout(soon); soon = setTimeout(ahead, 600); }
let soon;
/** 不等人點開：有配裝的角色依首頁順序在背景先算好傷害，紀錄的建議也先整理好。 */
function ahead() {
  if (S.engine && !E.error) rank().map(own).filter((r) => r.count && !r.calc).forEach((r) => { if (!st['asked' + r.name]) { st['asked' + r.name] = 1; want(r.name); } });
  ['advice', 'fixes', 'odds'].reduce((p, k) => p.then(() => new Promise((ok) => { fetchLog(k); setTimeout(ok, 400); })), Promise.resolve());
}
const change = (key, value) => { const n = cur.arg; api('loadout', { name: n, key, value }).then(async () => { S = await api('state'); delete roles[n]; delete st['asked' + n]; delete st['c' + n]; delete st['k' + n]; E.fail = {}; log = {}; paint(); }); };
const DO = {
  go: (d) => go(d.p, d.r, +d.i || 0), back, root: (d) => { hist = []; cur = { page: d.p, tab: 0 }; paint(true); }, tab: (d) => { const y = $('.sc').scrollTop; cur.tab = +d.i; paint(cur.page !== 'role'); if (cur.page === 'role') $('.sc').scrollTop = Math.min(y, 170); },
  st: (d) => { st[d.k] = d.v; paint(); }, slot: (d) => { st['s' + cur.arg] = d.v; cur.tab = 0; paint(true); }, unfold: (d) => { st.open = st.open === d.v ? '' : d.v; paint(); }, unfix: (d) => { st.fix = st.fix === d.v ? '' : d.v; paint(); },
  place: (d) => { const p = S.pending.find((x) => x.id === cur.arg); api('place', { id: cur.arg, slot: +d.v }).then(async () => { await reload(); hist = []; cur = { page: 'home' }; paint(true); toast(+d.v ? `已放到${official(p.role)} ${d.v} 號位` : '這顆不記'); }); },
  big: () => app.insertAdjacentHTML('beforeend', `<div class="sheet big2" data-a="shutbig"><img src="/pending/${esc(cur.arg)}" alt="當時的遊戲畫面"></div>`), shutbig: (d, e, t) => t.remove(),
  next: () => { tour.i++; paint(true); }, prev: () => { tour.i--; paint(true); }, endtour: () => { api('setting', { key: 'tour', value: true }).then((s) => { S.settings = s; S.tour = false; tour.i = 0; hist = []; cur = { page: 'home' }; paint(true); }); },
  shots: (d) => { api('setting', { key: 'shots', value: d.v === '1' }).then((s) => { S.settings = s; DO.endtour(); }); },
  heat: () => { store.set('heat', isHeat() ? '0' : '1'); paint(); }, act: (d) => act(d.v), open: (d) => act('open', { page: d.v, name: d.r || (cur.page === 'role' && own(cur.arg) ? cur.arg : '') }), share: (d) => act('share', { name: d.r }),
  team: (d) => change('team', d.v), put: (d) => { $('.sheet')?.remove(); change(d.k, d.k === 'weapon' ? d.v : +d.v); },
  weapons: () => sheet(`<b>${show(cur.arg)}用哪把武器</b>${roles[cur.arg].weapons.map((w) => `<button class="wp" data-a="put" data-k="weapon" data-v="${esc(w)}">${weapon(w)}<span>${esc(w)}</span></button>`).join('')}`) || pictures(),
  menu: (d) => { const n = esc(d.r), p = isPin(d.r), o = isOff(d.r); sheet(`<b>${show(d.r)}</b>${item('pin', `data-r="${n}"`, p ? '取消置頂' : '置頂', p ? '回到自動排序' : '固定排在最前面')}${item('off', `data-r="${n}"`, o ? '重新追蹤' : '不追蹤', o ? '恢復排序與建議' : '排到名單最後，不再出現在建議裡')}${S.character === d.r ? '' : item('use', `data-r="${n}"`, '沉浸式用這位評分', '遊戲畫面看不出是誰時，用這位的權重')}`); },
  pin: (d) => flip('pin', d.r, !isPin(d.r)), off: (d) => flip('off', d.r, !isOff(d.r)), use: (d) => { $('.sheet').remove(); S.character = d.r; api('setting', { key: 'character', value: d.r }); toast(`沉浸式會用${official(d.r)}的權重`); },
  shut: (d, e, t) => { if (e.target === t) t.remove(); }, retry: () => { E.error = ''; E.fail = {}; Object.keys(st).filter((k) => k.startsWith('asked')).forEach((k) => delete st[k]); paint(); },
  sw: (d) => put(d.k, !S.settings[d.k]), opt: (d) => put(d.k, d.k === 'limit' ? +d.v : d.v), wipe: () => sheet(`<b>清除 ${S.settings.shotCount} 張截圖？</b><p class="sub">只刪圖片，紀錄和分數不受影響。刪了無法復原。</p>${item('wiped', '', '<span class="bad">清除</span>')}${item('hide', '', '取消')}`), hide: () => $('.sheet').remove(),
  wiped: () => { $('.sheet').remove(); api('clearShots').then((s) => { S.settings = s; log = {}; roles = {}; paint(); toast('截圖都清掉了'); }); },
  forget: (d) => sheet(`<b>刪除這筆紀錄？</b><p class="sub">之後再看到這顆，會重新記下來。</p>${item('forgot', `data-v="${esc(d.v)}"`, '<span class="bad">刪除</span>')}${item('hide', '', '取消')}`), forgot: (d) => { $('.sheet').remove(); api('forget', { id: d.v }).then(() => { log = {}; st.open = undefined; paint(); }); },
};
function flip(k, n, on) { $('.sheet')?.remove(); api(k, { name: n, on }).then(async () => { S = await api('state'); log = {}; paint(); toast(k === 'pin' ? (on ? `${official(n)}已置頂` : `${official(n)}取消置頂`) : on ? `${official(n)}移到名單最後，也不再給建議` : `重新追蹤${official(n)}`); }); }
function put(key, value) { api('setting', { key, value }).then(async (s) => { S.settings = s; if (key === 'standard' || key === 'level') await reload(); paint(); if (key === 'shots') toast(value ? '之後看到的聲骸會存一張小圖' : '不再存新的截圖'); }); }
app.addEventListener('click', (e) => { const t = e.target.closest('[data-a]'); if (t) DO[t.dataset.a]?.(t.dataset, e, t); });

function draw(T) {
  const x = bg;
  if (x) { const w = W(); x.clearRect(0, 0, w, 500); if (cur.page === 'home' && S.mine.length) { const a = rank()[0]; if (a) { flow(x, T, 168, col(a), 12, 8); face(x, a, w - 264, 26, 264); } } else if (cur.page === 'role') { flow(x, T, 92, col(cur.arg), 8, 5); face(x, cur.arg, w - 224, 14, 218); } else flow(x, T, 140, GOLD, S.status.sync ? 34 : 20, 9); }
  fx.forEach((f) => f(T));
}
let last = 0; const loop = (n) => { requestAnimationFrame(loop); if (n - last < 32 || document.hidden || !S) return; last = n; draw(n / 1000); };
let size = 0; addEventListener('resize', () => { if (S && W() !== size) { size = W(); paint(); } });

window.GZ = {
  reply(id, data, error) { const w = wait[id]; delete wait[id]; if (w) error ? w[1](new Error(error)) : w[0](data); },
  async on(what, data) {
    if (what === 'status') { if (!S) return; const was = S.status; S.status = data; if (was.sync !== data.sync || was.state !== data.state && data.state === 'DONE') { await reload(); E.fail = {}; if (S.engine) E.error = ''; paint(); } else if (!S.mine.length && cur.page === 'home') paint(); else strip(); }
    if (what === 'goto') { if (!S || !info(data).name) return; hist = []; cur = { page: 'home' }; go('role', data); }
    if (what === 'change' && S) { await reload(); Object.keys(st).filter((k) => k.startsWith('asked')).forEach((k) => delete st[k]); paint(); }
  }, back,
};
reload().then(() => { size = W(); if (S.tour) cur = { page: 'tour' }; paint(true); if (!still) requestAnimationFrame(loop); }, (e) => { app.innerHTML = `<div class="em"><b>畫面打不開</b><p>${esc(e.message)}</p></div>`; });
})();

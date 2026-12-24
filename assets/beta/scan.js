/* 圖片辨識的補強，以及自動補上缺少的圖示。
   core.js 照正式版的流程讀完一次後，這裡再檢查一遍：角色名比字形、套裝比顏色與圖案、主詞條對照數值、武器名找最接近的。
   圖示：資料庫沒有的角色、套裝、武器、聲骸，向公開圖庫要最新清單補上；角色的各國名稱來自官方攻略站（names.json）。 */
(function () {
  'use strict';
  const { read, write, T } = GZ, DAY = 864e5, SRC = 'https://static.nanoka.cc/';
  const WWSET = 'https://cdn.jsdelivr.net/gh/MoonShadow1976/WutheringWavesUID@master/WutheringWavesUID/utils/texture2d/attribute_effect/attr_';
  const getJson = async (url) => { const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 12e3); try { const r = await fetch(url, { signal: stop.signal }); if (!r.ok) throw new Error('HTTP ' + r.status); return await r.json(); } finally { clearTimeout(timer); } };
  const canvas = (w, h) => { const c = document.createElement('canvas'); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h)); return c; };
  const pen = (c) => c.getContext('2d', { willReadFrequently: true });
  const alive = (url) => new Promise((done) => { const i = new Image(); i.onload = () => done(true); i.onerror = () => done(false); i.src = url; });

  /* ---- 名稱與缺少的圖示 ---- */
  let names = null, extra = read('gzbeta_icons', null), job = null;
  if (extra && extra.schema !== 2) extra = null;
  const loadNames = async () => names || (names = await getJson('assets/beta/names.json?v=1'));
  const trad = (s) => { const t = names.map || (names.map = new Map([...names.t[0]].map((c, i) => [c, [...names.t[1]][i]]))); return [...s].map((c) => t.get(c) || c).join(''); };
  async function fetchIcons() {
    await loadNames();
    if (extra && Date.now() - extra.ts < DAY) return;
    const version = (await getJson(SRC + 'manifest.json')).ww.live;
    if (extra && extra.version === version && Date.now() - extra.ts < 7 * DAY) { extra.ts = Date.now(); write('gzbeta_icons', extra); return; }
    const pic = (v) => SRC + 'assets/ww/' + v.icon.replace('/Game/Aki/UI/', '').split('.')[0] + '.webp', rows = [];
    const lists = await Promise.all(['character', 'sonata', 'weapon', 'echo'].map((k) => getJson(`${SRC}ww/${version}/${k}.json`)));
    for (const [k, type] of [[0, '角色 Character'], [1, '套裝 Echo Set'], [2, '武器 Weapon'], [3, '聲骸 Echo']]) for (const [id, v] of Object.entries(lists[k])) {
      const sc = String(k === 1 ? v.name.zh : v.zh || '').replace(/[「」]/g, ''); if (!sc || !v.icon) continue;
      const known = k === 0 && names.roles[id];
      rows.push([type, (k === 1 ? v.name.en : v.en) || '', known ? known[1] : trad(sc), sc, v.rank && !Array.isArray(v.rank) ? v.rank : '', pic(v), k === 2 ? v.type : 0, k === 0 ? [v.element, v.weapon] : 0]);
    }
    extra = { schema: 2, ts: Date.now(), version, rows }; write('gzbeta_icons', extra);
  }
  /* 只補資料庫沒有的，已經有的一律以資料庫為準 */
  function extend() {
    const icons = g_zhDbSheetsData['圖示索引 Icons']; if (!extra || !icons) return;
    const key = (r) => r[0].slice(0, 2) + r[3], have = new Set(icons.rows.map(key)), file = new Set(icons.rows.map((r) => String(r[5]).split('/').pop())), add = extra.rows.filter((r) => !have.has(key(r)) && !(r[0].startsWith('角色') && file.has(r[5].split('/').pop())));
    if (!add.length) return;
    g_zhDbSheetsData = { ...g_zhDbSheetsData, '圖示索引 Icons': { ...icons, rows: icons.rows.concat(add.map((r) => r.slice(0, 6))) } };
    for (const r of add) if (r[0].startsWith('套裝') && !SONATA_ZH_TO_EN[r[2]]) SONATA_ZH_TO_EN[r[2]] = r[1];
  }
  async function fill() {
    await fetchIcons();
    /* 圖庫有名字但圖還沒上架的套裝，改用 WWUID 的圖 */
    for (const r of extra.rows) if (r[0].startsWith('套裝') && !r.ok && !ATTRIBUTES_PROFILE_PICTURE[r[2]] && !r[5].startsWith(WWSET) && !(await alive(r[5]))) { r[5] = WWSET + encodeURIComponent(r[3]) + '.png'; write('gzbeta_icons', extra); }
    extend(); syncProfilePicturesFromZHDatabase();
    const pic = RESONATORS_PROFILE_PICTURE; for (const [mine, from] of [['露西爾', '露希爾'], ['秧秧(舊)', '秧秧'], ['漂泊者熱熔', '漂泊者光']]) if (!pic[mine] && pic[from]) pic[mine] = pic[from];
    const mark = ATTRIBUTES_PROFILE_PICTURE; for (const [mine, from] of [['沈日劫明', '沉日劫明'], ['絕空冥雷', '徹空冥雷'], ['聽取語意之願', '聽喚語義之願']]) if (!mark[mine] && mark[from]) mark[mine] = mark[from]; // 同一套的不同寫法
  }
  const ready = () => job || (job = fill().catch(() => { job = null; }));

  /* ---- 角色名：把名單上的每個名字畫出來，和圖片上的字比形狀 ---- */
  const H = 32;
  const bounds = (at, w, h, lim) => { let l = w, r = -1, t = h, b = -1; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (at(x, y) > lim) { if (x < l) l = x; if (x > r) r = x; if (y < t) t = y; if (y > b) b = y; } return r < 0 ? null : { x: l, y: t, w: r - l + 1, h: b - t + 1 }; };
  const ink = (c) => { const d = pen(c).getImageData(0, 0, c.width, c.height).data; return (x, y) => { const o = (y * c.width + x) * 4; return Math.min(d[o], d[o + 1], d[o + 2]); }; };
  const unit = (v) => { const m = v.reduce((s, e) => s + e, 0) / v.length; let q = 0; for (let i = 0; i < v.length; i++) { v[i] -= m; q += v[i] ** 2; } q = Math.sqrt(q) || 1; for (let i = 0; i < v.length; i++) v[i] /= q; return v; };
  const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
  function shape(src, a, w) { const c = canvas(w, H), x = pen(c); x.filter = 'blur(1px)'; x.drawImage(src, a.x, a.y, a.w, a.h, 0, 0, w, H); const d = x.getImageData(0, 0, w, H).data, out = new Float32Array(w * H); for (let i = 0; i < out.length; i++) out[i] = d[i * 4]; return unit(out); }
  /* 名單：網站用的名字 → 圖片上可能出現的寫法（官方繁中、其他語言） */
  function spellings() {
    const site = GZ.ui.roleList(), out = new Map(site.map((n) => [n, n]));
    for (const [mine, ...all] of Object.values((names || { roles: {} }).roles)) for (const n of all) out.set(n, mine);
    if (site.includes('露西爾')) for (const n of ['露希爾', 'Lucielle', '露希尔']) out.set(n, '露西爾');
    out.set('漂泊者', '漂泊者'); // 有的圖不寫屬性，再看旁邊圖示的顏色
    return out;
  }
  /* 名字左邊屬性圖示的顏色 → 漂泊者是哪一種 */
  function rover(image) {
    const k = image.width / 1920, c = canvas(44, 44); pen(c).drawImage(image, 18 * k, 28 * k, 44 * k, 44 * k, 0, 0, 44, 44); const d = pen(c).getImageData(0, 0, 44, 44).data, votes = {};
    for (let i = 0; i < d.length; i += 4) { const [R, G, B] = [d[i], d[i + 1], d[i + 2]], hi = Math.max(R, G, B), lo = Math.min(R, G, B); if (hi < 110 || hi - lo < 60) continue; const h = (hi === R ? ((G - B) / (hi - lo) + 6) % 6 : hi === G ? (B - R) / (hi - lo) + 2 : (R - G) / (hi - lo) + 4) * 60, n = h < 30 || h > 350 ? '熱熔' : h < 75 ? '光' : h > 130 && h < 175 ? '風' : h > 255 && h < 290 ? '電' : h >= 290 ? '暗' : ''; if (n) votes[n] = (votes[n] || 0) + 1; }
    const [best] = Object.entries(votes).sort((a, b) => b[1] - a[1]); return best && best[1] > 150 ? '漂泊者' + best[0] : '';
  }
  const plain = (s) => String(s || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  function name(image, ocr = '') {
    const k = image.width / 1920, W = 520, T0 = 74, cut = canvas(W, T0); pen(cut).drawImage(image, 66 * k, 10 * k, W * k, T0 * k, 0, 0, W, T0); // 再往下會切到立繪
    /* 名字右邊是金色的等級標籤，標籤以後都不算 */
    const d = pen(cut).getImageData(0, 0, W, T0).data; let end = W;
    for (let x = 60, run = 0; x < W; x++) { let gold = 0; for (let y = 20; y < 70; y++) { const o = (y * W + x) * 4; if (d[o] > 150 && d[o] - d[o + 2] > 60 && d[o + 1] > 110) gold++; } run = gold > 10 ? run + 1 : 0; if (run === 4) { end = x - 4; break; } }
    const at = ink(cut), a = bounds((x, y) => (x < end ? at(x, y) : 0), W, T0, 190), none = { name: '', list: [], score: [0, 0], pic: cut.toDataURL() };
    const text = plain(ocr), all = spellings(); let said = '';
    if (text) for (const [n, mine] of all) if (plain(n) === text) said = mine;
    if (!a || a.h < 20) return { ...none, name: said === '漂泊者' ? rover(image) : said };
    const w = Math.round(H * a.w / a.h), mine = shape(cut, a, w), t = canvas(640, 90), x = pen(t), best = new Map();
    x.font = '50px "Noto Sans TC","Noto Sans CJK TC","PingFang TC","Microsoft JhengHei",sans-serif';
    for (const [n, role] of all) {
      if (Math.abs(x.measureText(n).width / a.w - 1) > .22) continue;
      x.fillStyle = '#000'; x.fillRect(0, 0, 640, 90); x.fillStyle = '#fff'; x.fillText(n, 10, 62);
      const b = bounds(ink(t), 640, 90, 120); if (!b) continue;
      const s = dot(mine, shape(t, b, w)); if (s > (best.get(role) || 0)) best.set(role, s);
    }
    const list = [...best].sort((p, q) => q[1] - p[1]), p = list[0] || ['', 0], q = list[1] || ['', 0];
    const done = (n) => (n === '漂泊者' ? rover(image) : n), sure = p[1] > .45 && p[1] - q[1] > .08, agree = said && said === p[0]; // 兩種讀法一致時不用那麼高的把握
    const other = list.find((e) => !e[0].startsWith('漂泊者')) || ['', 0]; // 漂泊者幾種寫法很像，屬性交給顏色決定
    if (p[0].startsWith('漂泊者') && p[1] > .4 && p[1] - other[1] > .08) return { ...none, list: list.map((e) => e[0]).filter((n) => n !== '漂泊者'), score: [p[1], other[1]], name: rover(image) || (sure && p[0] !== '漂泊者' ? p[0] : '') };
    const picked = sure || agree ? p[0] : said && (best.get(said) || 0) > p[1] - .08 ? said : p[1] < .3 ? said : '';
    return { ...none, list: list.map((e) => e[0]).filter((n) => n !== '漂泊者'), score: [p[1], q[1]], name: done(picked) };
  }

  /* ---- 套裝：連顏色一起比，不再只看白色的地方有沒有蓋到 ---- */
  const N = 25; let marks = null, marksOf = null;
  function patch(src, sx, sy, sw, sh) { const c = canvas(N, N), x = pen(c); x.fillStyle = '#120e1a'; x.fillRect(0, 0, N, N); x.imageSmoothingQuality = 'high'; x.drawImage(src, sx, sy, sw, sh, 0, 0, N, N); const d = x.getImageData(0, 0, N, N).data, out = []; for (let i = 0; i < N * N; i++) if ((i % N - 12) ** 2 + (Math.floor(i / N) - 12) ** 2 < 150) out.push(d[i * 4], d[i * 4 + 1], d[i * 4 + 2]); return unit(Float32Array.from(out)); }
  async function loadMarks() {
    const rows = (g_zhDbSheetsData['圖示索引 Icons'] || { rows: [] }).rows.filter((r) => r[0].startsWith('套裝') && r[5]);
    if (marks && marksOf === rows.length && marks.length === rows.length) return marks;
    const got = await Promise.all(rows.map((r) => new Promise((done) => { const i = new Image(); i.crossOrigin = 'anonymous'; const stop = setTimeout(() => done(null), 8e3); i.onload = () => { clearTimeout(stop); try { done([r[2], patch(i, 0, 0, i.naturalWidth, i.naturalHeight)]); } catch (e) { done(null); } }; i.onerror = () => { clearTimeout(stop); done(null); }; i.src = r[5]; })));
    marksOf = rows.length; return (marks = got.filter(Boolean));
  }
  function set(image, i) {
    const k = image.width / 1920, [x, y, w, h] = SUIT_COORDS[i]; let best = ['', 0], next = 0;
    const score = new Map();
    for (const dx of [-2, 0, 2]) for (const dy of [-2, 0, 2]) { const p = patch(image, (x + dx) * k, (y + dy) * k, w * k, h * k); for (const [n, m] of marks) score.set(n, Math.max(score.get(n) || 0, dot(p, m))); }
    for (const [n, s] of score) if (s > best[1]) { next = best[1]; best = [n, s]; } else if (s > next) next = s;
    return { name: best[1] > .7 ? best[0] : '', score: best[1], next };
  }

  /* ---- 主詞條：金色字單獨取出來重讀，再用數值確認 ---- */
  const FULL = { 4: { 暴擊: 22, 暴擊傷害: 44, 攻擊: 33, 防禦: 41.8, 治療效果加成: 26.4 }, 3: { 攻擊: 30, 防禦: 38, 共鳴效率: 32 }, 1: { 攻擊: 18, 生命: 22.8 } };
  function gold(image, x, y, w, h) { const k = image.width / 1920, c = canvas(w * 3, h * 3), p = pen(c); p.imageSmoothingQuality = 'high'; p.drawImage(image, x * k, y * k, w * k, h * k, 0, 0, c.width, c.height); const im = p.getImageData(0, 0, c.width, c.height), d = im.data; for (let i = 0; i < d.length; i += 4) { const v = 255 - Math.max(0, Math.min(255, (d[i] - 60) * 1.8)) * (d[i] - d[i + 2] > 35 ? 1 : 0); d[i] = d[i + 1] = d[i + 2] = v; } p.putImageData(im, 0, 0); return c; }
  /* 英文圖卡的詞條先換成中文，後面的流程就能共用 */
  const EN = [[/res\w*\s*lib/i, '共鳴解放傷害加成'], [/res\w*\s*sk/i, '共鳴技能傷害加成'], [/basic/i, '普攻傷害加成'], [/heavy/i, '重擊傷害加成'], [/energy|regen/i, '共鳴效率'], [/crit\W*dmg/i, '暴擊傷害'], [/crit\W*r/i, '暴擊'], [/glacio/i, '冷凝傷害加成'], [/fusion/i, '熱熔傷害加成'], [/electro/i, '導電傷害加成'], [/aero/i, '氣動傷害加成'], [/spectro/i, '衍射傷害加成'], [/havoc/i, '湮滅傷害加成'], [/heal/i, '治療效果加成'], [/\batk/i, '攻擊'], [/\bdef/i, '防禦'], [/\bhp/i, '生命']];
  const fromEn = (line) => (EN.find(([re]) => re.test(line)) || [])[1] || '';
  function tidy(text) {
    return String(text || '').split('\n').map((line) => {
      const en = /[a-z]{2}/i.test(line) && fromEn(line), nums = en && line.replace(/,/g, '.').match(/\d+(?:\.\d+)?\s*%?/g);
      if (en) return nums ? `${en} ${nums.pop()}` : '';
      return line;
    }).map((line) => (/[防禦御]|效率/.test(line) ? line.replace(/(^|[^\d.])10[09](\s*%\S*)\s*$/, '$110$2') : line)).join('\n'); // 「10%」的 % 常被多讀出一個 9 或 0
  }
  const statOf = (text) => { if (/[a-z]{2}/i.test(text) && fromEn(text)) return fromEn(text); const s = String(text || '').replace(/\s/g, '').replace(/爆/g, '暴').replace(/[撃繫]/g, '擊').replace(/御/g, '禦'); return ['暴擊傷害', '暴擊', '攻擊', '生命', '防禦', '共鳴效率', '治療效果加成', '冷凝傷害加成', '熱熔傷害加成', '導電傷害加成', '氣動傷害加成', '衍射傷害加成', '湮滅傷害加成'].find((n) => s.includes(n)) || ''; };
  /* 各 Cost 可能出現的主詞條；讀到不可能的就重讀 */
  const CAN = { 4: /^(暴擊|暴擊傷害|攻擊|生命|防禦|治療效果加成)$/, 3: /^(攻擊|生命|防禦|共鳴效率|(冷凝|熱熔|導電|氣動|衍射|湮滅)傷害加成)$/, 1: /^(攻擊|生命|防禦)$/ };
  async function main(image, i, e) {
    const cost = String(e.cost).slice(0, 1), odd = CAN[cost] && !CAN[cost].test(e.main1), clear = statOf(e.rawMain1);
    if (e.main1 && /^\d+$/.test(e.main2 || '')) e.main2 = (cost === '1' ? '生命' : '攻擊') + e.main2;
    if (e.main1 && clear && clear !== e.main1) e.main1 = clear;
    if (!e.main1 || (clear === e.main1 && !odd && !(cost === '4' && clear === '攻擊'))) return;
    const right = 376 + i * 374, worker = await getTesseractWorker(), say = async (y, h, w) => (await worker.recognize(gold(image, right - w, y, w, h), { tessedit_pageseg_mode: '7' })).data.text;
    const again = statOf(await say(720, 32, 150)); if (again && !(CAN[cost] && !CAN[cost].test(again))) { e.main1 = again; return; }
    const m = /(\d{2}(?:\.\d+)?)\s*%/.exec((await say(752, 38, 74)).replace(/\s/g, '')), v = m && parseFloat(m[1]);
    const fit = v && Object.entries(FULL[cost] || {}).filter(([, x]) => Math.abs(x - v) < .35);
    if (fit && fit.length === 1) e.main1 = fit[0][0];
  }
  /* 圖上實際有幾條副詞條：數每一行前面的星號 */
  function rows(image, i) {
    const k = image.width / 1920, c = canvas(22, 170); pen(c).drawImage(image, (41 + i * 374) * k, 879 * k, 22 * k, 170 * k, 0, 0, 22, 170);
    const d = pen(c).getImageData(0, 0, 22, 170).data; let n = 0;
    for (let y = 0; y < 170; y += 34) { let on = 0; for (let p = y * 88; p < (y + 34) * 88; p += 4) if (Math.min(d[p], d[p + 1], d[p + 2]) > 130) on++; if (on >= 10) n++; }
    return n;
  }
  /* 副詞條有讀不出來的，或比圖上的少，就整塊放大再讀，讀得比較多才換。還是少的補一格空的，請玩家檢查後才上傳 */
  async function subs(image, i, e) {
    if (!e.main1) return;
    const total = rows(image, i), good = (list) => list.filter((s) => s.valid).length, done = () => good(e.subs) === e.subs.length && e.subs.length >= total;
    if (done()) return;
    const k = image.width / 1920, d = COORDS.echoes[i].sub, worker = await getTesseractWorker();
    for (const zoom of [2, 3]) { const now = parseSubStats((await worker.recognize(cropAndScale(image, d.x * k, d.y * k, d.w * k, d.h * k, zoom), { tessedit_pageseg_mode: '6' })).data.text); if (good(now) > good(e.subs) || (good(now) === good(e.subs) && now.length < e.subs.length && now.length >= total)) e.subs = now; if (done()) return; }
    while (e.subs.length < total) e.subs.push({ name: '', val: '', valid: false });
  }

  /* ---- 武器名：逐字對齊找最接近的，不夠像就交給玩家選 ---- */
  const lcs = (a, b) => { let row = new Array(b.length + 1).fill(0); for (const c of a) { const next = [0]; for (let j = 1; j <= b.length; j++) next[j] = c === b[j - 1] ? row[j - 1] + 1 : Math.max(row[j], next[j - 1]); row = next; } return row[b.length]; };
  const KIND = ['', 'Broadblade', 'Sword', 'Pistols', 'Gauntlets', 'Rectifier'];
  const EL = ['', 'Glacio', 'Fusion', 'Electro', 'Aero', 'Spectro', 'Havoc'], ELZH = { 冷凝: 'Glacio', 熱熔: 'Fusion', 導電: 'Electro', 氣動: 'Aero', 衍射: 'Spectro', 湮滅: 'Havoc' }, ROVER = { 風: 'Aero', 光: 'Spectro', 暗: 'Havoc', 電: 'Electro', 熱熔: 'Fusion' };
  /* 角色的屬性和武器類型：先看圖庫清單，沒有再看資料庫和 WWUID */
  function about(role) {
    if (!role) return { element: '', weapon: '' };
    if (role.startsWith('漂泊者')) return { element: ROVER[role.slice(3)] || '', weapon: 'Sword' };
    const id = Object.keys((names || { roles: {} }).roles).find((k) => names.roles[k][0] === role), bare = role === '露西爾' ? '露希爾' : role.replace('(舊)', '');
    const alike = new Set([bare, ...(id ? names.roles[id] : [])].map(plain)), same = (r, i) => alike.has(plain(r[i]));
    const row = ((g_zhDbSheetsData['角色 Characters'] || {}).rows || []).find((r) => same(r, 1) || same(r, 2)) || [], more = extra && extra.rows.find((r) => r[7] && (same(r, 2) || same(r, 3)));
    const ww = WW.roles[ww_role(role)] || {};
    return { element: (more && EL[more[7][0]]) || row[4] || ELZH[ww.el] || '', weapon: (more && KIND[more[7][1]]) || row[5] || '' };
  }
  function weapons(raw, role) {
    const text = plain(raw), type = about(role).weapon, all = new Map();
    for (const r of (g_zhDbSheetsData['武器 Weapons'] || { rows: [] }).rows) all.set(r[1], { zhName: r[1], sc: r[2], enName: r[0], type: r[4], rank: +r[3] || 0, icon: r[10] });
    for (const r of extra ? extra.rows : []) if (r[0].startsWith('武器')) { const w = all.get(r[2]) || [...all.values()].find((x) => plain(x.sc) === plain(r[3]) || plain(x.zhName) === plain(r[2])); if (w) { w.enName = w.enName || r[1]; w.type = KIND[r[6]] || w.type; } else all.set(r[2], { zhName: r[2], sc: r[3], enName: r[1], type: KIND[r[6]] || '', rank: +r[4] || 0, icon: r[5] }); }
    const like = (n) => { const s = [...plain(n)], t = [...text]; return s.length ? 2 * lcs(t, s) / (t.length + s.length) : 0; };
    return [...all.values()].map((w) => ({ ...w, text: Math.max(like(w.zhName), like(w.enName)), score: Math.max(like(w.zhName), like(w.enName)) + (type && w.type === type ? .12 : 0) })).sort((a, b) => b.score - a.score);
  }
  function weapon(raw, role) { const [a, b] = weapons(raw, role); return a && a.score >= .5 && a.score - b.score > .08 && !(a.type && about(role).weapon && a.type !== about(role).weapon) ? a.zhName : ''; } // 角色拿不了的武器類型，代表其中一個讀錯，交給玩家確認

  /* ---- 同時讀兩格：開兩個讀字引擎，先把整張圖要讀的格子排進去，核心流程讀到同一格就直接拿結果 ----
     每一格的讀取互不影響，所以結果和一格一格讀完全相同。裝置核心或記憶體太少時只開一個。 */
  const LANES = (navigator.hardwareConcurrency || 2) >= 4 && !(navigator.deviceMemory < 4) ? 2 : 1, ONLY = { text: true, blocks: false, hocr: false, tsv: false };
  const lanes = [], queue = []; let opening = null, more = null, ahead = new Map(), idle = 0;
  /* 一個引擎一次只能讀一格（同時丟兩格會卡住），所以排成一列，誰有空誰領下一格 */
  async function work(lane) {
    if (lane.busy) return; lane.busy = true;
    for (let job; (job = queue.shift());) { try { job.ok(await lane.w.recognize(job.canvas, job.opts, ONLY)); } catch (e) { job.fail(e instanceof Error ? e : new Error(String(e))); } }
    lane.busy = false;
  }
  const openLane = async () => { const lane = { w: await Tesseract.createWorker('chi_tra'), busy: false }; lanes.push(lane); work(lane); };
  function engines() { // 第一個好了再開第二個，語言檔才不會重複下載
    clearTimeout(idle);
    if (!opening) opening = openLane().catch((e) => { opening = null; throw e instanceof Error ? e : new Error(String(e)); });
    return opening.then(() => { if (LANES > 1 && !more) more = openLane().catch(() => {}); });
  }
  async function run(canvas, opts) { await engines(); return new Promise((ok, fail) => { queue.push({ canvas, opts: opts || {}, ok, fail }); lanes.forEach(work); }); }
  function keyOf(c, opts) { const d = new Uint32Array(c.getContext('2d').getImageData(0, 0, c.width, c.height).data.buffer); let a = 2166136261, b = 5381; for (let i = 0; i < d.length; i++) { a = Math.imul(a ^ d[i], 16777619); b = (Math.imul(b, 33) + d[i]) | 0; } return `${c.width},${c.height},${a},${b},${JSON.stringify(opts || {})}`; }
  const desk = { recognize: (c, opts) => ahead.get(keyOf(c, opts)) || run(c, opts) };
  getTesseractWorker = async () => { await engines(); return desk; }; // eslint-disable-line no-global-assign
  /* 裁切方式和 core.js 的 processImage 相同；有出入時那一格只是照舊重讀，不會讀錯 */
  function readAhead(image) {
    ahead = new Map(); if (LANES < 2) return;
    const k = image.width / 1920, cut = (d, big) => (big ? cropAndScale : crop)(image, d.x * k, d.y * k, d.w * k, d.h * k);
    const put = (c, opts) => { const job = run(c, opts); job.catch(() => {}); ahead.set(keyOf(c, opts), job); return job; };
    for (const d of COORDS.global) put(cut(d, ['role', 'weapon', 'player'].includes(d.id)), d.numeric ? { tessedit_char_whitelist: '0123456789' } : {});
    for (const e of COORDS.echoes) put(cut(e.main2), { tessedit_pageseg_mode: '7' }).then(({ data }) => {
      if (!/\d|攻擊|生命|治療|加成/.test(cleanText(data.text))) return; // 沒裝聲骸的格子
      put(cut(e.sub), { tessedit_pageseg_mode: '6' }); put(cut(e.main1, true), { tessedit_pageseg_mode: '7' }); put(cut(e.cost), { tessedit_char_whitelist: '134', tessedit_pageseg_mode: '10' });
    }, () => {});
  }
  const readAll = processImage;
  processImage = async (image) => { readAhead(image); try { return await readAll(image); } finally { ahead = new Map(); } }; // eslint-disable-line no-global-assign
  /* 用完一分鐘後關掉第二個引擎，把記憶體還給手機 */
  function rest() { clearTimeout(idle); idle = setTimeout(() => { if (lanes.length > 1 && !queue.length && !lanes.some((l) => l.busy)) { lanes.pop().w.terminate(); more = null; } }, 6e4); }

  const parse = parseSubStats; parseSubStats = (text) => parse(tidy(text)); // eslint-disable-line no-global-assign
  /* 核心流程裡的兩個步驟換掉：套裝範本改由這裡載入；武器等角色確定後再決定，不要中途跳視窗 */
  buildTemplates = async () => {}; // eslint-disable-line no-global-assign
  matchAndCorrectWeapon = async (ocr, role) => weapon(ocr, role) || ocr; // eslint-disable-line no-global-assign

  async function refine(image, g, echoes) {
    await ready(); await loadMarks();
    await Promise.all(echoes.map(async (e, i) => {
      if (!e.main1) return;
      const s = marks.length ? set(image, i) : { name: '' }; if (s.name) e.cost = String(e.cost).split('-')[0] + '-' + s.name;
      await main(image, i, e); await subs(image, i, e);
    }));
    /* 被立繪蓋到的 UID 重讀後只當預填，還是要玩家確認；英文圖卡只是位置不同，可以直接用 */
    if (String(g.uid || '').length !== 9) { const worker = await getTesseractWorker(), u = (await worker.recognize(gold(image, 8, 111, 209, 25), { tessedit_pageseg_mode: '7' })).data.text.replace(/\s/g, ''), m = /[1-9]\d{8}(?!\d)/.exec(u.replace(/^.*[:：碼]/, '')); if (m) { g.uid = m[0]; g._uidGuess = !/uid/i.test(u); } }
    { const k = image.width / 1920, c = canvas(420, 160); pen(c).drawImage(image, 1448 * k, 436 * k, 420 * k, 160 * k, 0, 0, 420, 160); g._weaponPic = c.toDataURL('image/jpeg', .85); }
    const seen = name(image, (g._ocrRaw || {}).role); if (seen.name) g.role = seen.name;
    rest(); return seen;
  }
  GZ.scan = { rows, ready, warm: () => engines().catch(() => {}), about, extend, refine, name, set, weapon, weapons, loadMarks, spellings };
})();

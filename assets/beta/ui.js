/* 共用元件：圖示、提示、對話框、評分計算（全部呼叫 core.js 的函式，不另外算） */
(function () {
  'use strict';
  const { T } = GZ;
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const $ = (sel, root = document) => root.querySelector(sel);
  const PATHS = {
    users: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c.4-3.6 3-5.5 6.500-5.500s6.100 1.900 6.500 5.500M16 4.500a3.200 3.200 0 0 1 0 6M18 14.800c2 .7 3.200 2.500 3.500 5.200',
    pals: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c.4-3.600 3-5.500 6.500-5.500s6.100 1.900 6.500 5.500M19 7v7M15.500 10.500h7',
    trophy: 'M7 4h10v5a5 5 0 0 1-10 0V4ZM7 5.500H3.500c0 3 1.300 5 3.800 5.300M17 5.500h3.500c0 3-1.300 5-3.800 5.300M12 14v3.500M8 20h8',
    grid: 'M4 4h6.500v6.500H4zM13.500 4H20v6.500h-6.500zM4 13.500h6.500V20H4zM13.500 13.500H20V20h-6.500z',
    more: 'M4 7h16M4 12h16M4 17h10',
    search: 'M10.500 17a6.500 6.500 0 1 0 0-13 6.500 6.500 0 0 0 0 13ZM15.500 15.500 20 20',
    team: 'M12 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM5 19a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM19 19a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM12 10v5M8 16h8', dice: 'M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM8.500 8.500v.1M15.500 8.500v.1M12 12v.1M8.500 15.500v.1M15.500 15.500v.1', flag: 'M5 21V4h12l-2 4 2 4H5', bolt: 'M13 3 5 14h6l-1 7 8-11h-6l1-7Z', clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7v5l3.500 2', image: 'M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 4M15.500 9v.1', bars: 'M5 20V10M12 20V4M19 20v-7',
    cloud: 'M7 19h10a4.500 4.500 0 0 0 .6-8.960 6 6 0 0 0-11.500-1.200A5.100 5.100 0 0 0 7 19Z', coin: 'M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17ZM12 8l1.200 2.800L16 12l-2.800 1.200L12 16l-1.200-2.800L8 12l2.800-1.200L12 8Z', medal: 'M12 15a5.500 5.500 0 1 0 0-11 5.500 5.500 0 0 0 0 11ZM8.500 14 7 21l5-2.500L17 21l-1.500-7', lock: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3', target: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 16.500a4.500 4.500 0 1 0 0-9 4.500 4.500 0 0 0 0 9ZM12 12v.1', swap: 'M4 8.500h15M15 4.500l4 4-4 4M20 15.500H5M9 11.500l-4 4 4 4', sliders: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM9 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z',
    back: 'M14.500 5 8 12l6.500 7', next: 'm9.500 5 6.500 7-6.500 7', close: 'M6 6l12 12M18 6 6 18', edit: 'M4 20h4L19 9l-4-4L4 16v4Z', trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13',
    check: 'm5 12.500 4.500 4.500L19 7.500', warn: 'M12 4 2.500 20h19L12 4ZM12 10v5M12 17.500v.5', up: 'M12 19V5M6 11l6-6 6 6', out: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6', sync: 'M19.500 9A8 8 0 0 0 5 8M4.500 15A8 8 0 0 0 19 16M5 4v4h4M19 20v-4h-4',
  };
  const icon = (name) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[name]}"/></svg>`;
  const fmt = (n, d = 1) => (Number.isFinite(+n) ? (+n).toFixed(d) : '–');
  const int = (n) => Math.round(+n || 0).toLocaleString('en-US');
  /* 英文名：先查固定表，再查資料庫的英文欄（WWUID 沒有英文）。不用 lookupRoleEN 的模糊比對，「心」會被當成「鑒心」 */
  function roleName(r) {
    if (g_lang !== 'en') return r;
    if (ROLE_ZH_TO_EN[r]) return ROLE_ZH_TO_EN[r];
    const row = ((g_zhDbSheetsData && g_zhDbSheetsData['角色 Characters']) || { rows: [] }).rows.find((x) => x[1] === r || x[2] === r);
    return (row && row[0]) || r;
  }
  const STAT_SHORT = { 普攻傷害加成: '普攻加成', 重擊傷害加成: '重擊加成', 共鳴技能傷害加成: '技能加成', 共鳴解放傷害加成: '解放加成', 攻擊百分比: '攻擊%', 生命百分比: '生命%', 防禦百分比: '防禦%' };
  const stat = (k) => (g_lang === 'en' ? statLabel(k) : STAT_SHORT[k] || k);
  const mainStat = (k) => stat(/^(攻擊|生命|防禦)$/.test(k) ? k + '百分比' : k);
  const statKey = (s) => (/^(攻擊|生命|防禦)$/.test(s.name) && String(s.val).includes('%') ? s.name + '百分比' : s.name);
  const isPct = (k) => !/^(攻擊|生命|防禦)$/.test(k);
  const statVal = (k, v) => fmt(v, isPct(k) ? 1 : 0) + (isPct(k) ? '%' : '');

  /* backup：GAME ZH 沒有圖、或圖載不到時改用 WWUID 的圖 */
  const img = (own, cls, alt = '', backup = '') => { const url = own || backup; return /^https:\/\//.test(url) ? `<img class="${cls}" src="${esc(url)}"${backup && backup !== url ? ` data-backup="${esc(backup)}"` : ''} alt="${esc(alt)}" loading="lazy" decoding="async">` : `<span class="${cls} noimg" aria-hidden="true">${esc(alt.slice(0, 1))}</span>`; };
  const avatar = (role, cls = 'b-av') => img([role, role.replace('里', '裡'), role.replace('裡', '里')].map(getRoleAvatarUrl).find(Boolean), cls, role, GZ.ww.avatar(role));
  const roleUrls = (role) => [[role, role.replace('里', '裡')].map(getRoleAvatarUrl).find(Boolean), GZ.ww.avatar(role)];
  const setUrls = (set) => [ATTRIBUTES_PROFILE_PICTURE[set], GZ.ww.setIcon(set)];
  /* 同一套裝／武器的簡體與繁體名稱視為同一個（資料庫裡兩種都有） */
  let canonFrom = null, canonWw = null, canonMap = {};
  function aliases() {
    if (canonFrom !== g_zhDbSheetsData || canonWw !== WW) {
      canonFrom = g_zhDbSheetsData || {}; canonWw = WW; canonMap = {};
      for (const list of [WW.sets, WW.weapons]) for (const sc in list) if (list[sc] !== sc) canonMap[sc] = list[sc]; // 先放 WWUID 的，資料庫有的再蓋過去
      for (const [sheet, tc] of [['套裝 Echo Sets', 0], ['武器 Weapons', 1]]) for (const r of (canonFrom[sheet] || {}).rows || []) if (r[tc] && r[tc + 1] && r[tc] !== r[tc + 1]) canonMap[r[tc + 1]] = r[tc];
    }
    return canonMap;
  }
  const canon = (name) => aliases()[name] || name;
  const setIcon = (set) => (set ? img(ATTRIBUTES_PROFILE_PICTURE[set], 'seti', set, GZ.ww.setIcon(set)) : '');
  const splitCost = (echo) => { const [c, ...s] = String(echo.cost || '').split('-'); return { cost: c.trim() || '?', set: canon(s.join('-').trim()) }; };

  /* 等級：和舊版同一套門檻 */
  const GRADES = [[90, 'S+', '傳家寶', 'Heirloom'], [80, 'S', '大畢業', 'Grand'], [65, 'A', '中畢業', 'Solid'], [50, 'B', '小畢業', 'Basic'], [0, 'C', '未畢業', 'Not yet']];
  /* WWUID 的級距另外一套：門檻來自 wwuid.json（SSS 84%、SS 78%、S 70%、A 60%、B 48%），名稱和 HUD 相同 */
  const WW_NAMES = [['SSS', '傳說', 'Legendary'], ['SS', '頂級畢業', 'Top'], ['S', '畢業', 'Grand'], ['A', '好用', 'Solid'], ['B', '過渡', 'Basic'], ['C', '待換', 'Replace']];
  const isWw = () => GZ.ww.mode === 'ww';
  let wwGrades = null;
  function grades() {
    if (!isWw()) return GRADES;
    if (!wwGrades && WW.grades.length) wwGrades = WW_NAMES.map((n, i) => [WW.grades[5 - i], ...n]);
    return wwGrades || GRADES;
  }
  function grade(pct) {
    const list = grades(), last = list.length - 1, at = list.findIndex((g) => pct >= g[0] - 1e-9), i = at < 0 ? last : at, g = list[i], up = list[i - 1];
    return { letter: g[1], name: T(g[2], g[3]), min: g[0], cls: gradeCls(i), next: up ? { min: up[0], name: T(up[2], up[3]) } : null };
  }
  const gradeCls = (i) => 'g' + (isWw() ? (i ? i - 1 : 5) : i);
  /* 分數的寫法：GAME ZH 用 %，WWUID 用分（單顆滿分 50、總分 250）。內部一律用 0–100 的 pct */
  const floor2 = (n) => (Math.floor(n * 100 + 1e-6) / 100).toFixed(2);
  const totalNum = (pct, d) => (isWw() ? (d === 0 ? fmt(pct * 2.5, 0) : floor2(pct * 2.5)) : fmt(pct, d));
  const totalText = (pct, d) => totalNum(pct, d) + (isWw() ? '' : '%');
  const totalUnit = () => (isWw() ? '<small> / 250</small>' : '<small>%</small>');
  const deltaText = (d) => (d > 0 ? '+' : '') + fmt(isWw() ? d * 2.5 : d) + (isWw() ? T(' 分', ' pts') : '%');
  const echoText = (r) => (!r ? '–' : isWw() ? r.points.toFixed(2) : fmt(echoPct(r)) + '%');
  const goalText = (pct) => (isWw() ? fmt(pct / 2, 0) + T(' 分', ' pts') : pct + '%');
  const buildsOf = (role) => g_currentWeights[role] || [];
  const majorSet = (echoes) => { const n = {}; for (const e of echoes) { const s = splitCost(e).set; if (s) n[s] = (n[s] || 0) + 1; } return Object.keys(n).sort((a, b) => n[b] - n[a])[0] || ''; };
  /* 可選的角色：GAME ZH 有權重的，加上只有 WWUID 才有的 */
  function roleList() { const known = new Set(g_weightNames.map(ww_role)); return [...g_weightNames, ...Object.keys(WW.roles).filter((r) => !known.has(r))]; }
  const canScore = (role) => (isWw() ? GZ.ww.has(role) : buildsOf(role).length > 0);
  /* 單顆評分。calc 是 WWUID 的權重；兩種結果都有 score（尚未乘上 ev.k）、maxTheoretical、totalPercentage、validCount */
  function wwEcho(e, calc) {
    if (!(e.subs || []).length && !e.main1) return null;
    const r = ww_score(splitCost(e).cost, fixMainStatName(e.main1), (e.subs || []).filter((s) => s.valid).map((s) => [statKey(s), parseFloat(s.val) || 0]), calc);
    return { score: r.points, points: r.points, main: r.main, maxTheoretical: 50, totalPercentage: r.pct, validCount: r.count };
  }
  /* 用某個角色的標準評一顆聲骸（聲骸庫、模擬用） */
  function scorer(role, chain = 0, set = '', build = null) {
    if (isWw()) { const calc = ww_calc(role, chain, set); return calc && { weights: calc.sub, calc, run: (e) => wwEcho(e, calc) }; }
    const list = buildsOf(role), b = list[build == null ? autoSelectBuild(role, chain) : build] || list[0];
    return b ? { weights: b.weights, run: (e) => calculateEchoScore(e, b.weights) } : null;
  }
  const picks = new Map(); // 使用者在這次瀏覽改選的流派
  /* k：score 換成顯示分數的倍率；unit：一條副詞條貢獻多少 score */
  function evaluate(item, forceBuild) {
    if (!isWw()) return evaluateZh(item, forceBuild);
    const chain = item.chains.filter(Boolean).length, calc = ww_calc(item.global.role, chain, majorSet(item.echoes));
    if (!calc) return { builds: [], chain, k: 1, echoes: item.echoes.map(() => null), pct: 0, score: 0, max: 0, missing: true };
    const echoes = item.echoes.map((e) => wwEcho(e, calc)), raw = echoes.reduce((n, r) => n + (r ? r.points : 0), 0);
    return { builds: [], build: { name: calc.name }, index: 0, weights: calc.sub, calc, chain, echoes, raw, score: raw, max: 250, k: 1, pct: Math.min(100, raw / 2.5), unit: (key, val, e) => ((calc.sub[key] || 0) * val / (calc.max[splitCost(e).cost] || calc.max[1])) * 50 };
  }
  function evaluateZh(item, forceBuild) {
    const role = item.global.role, builds = buildsOf(role), chain = item.chains.filter(Boolean).length;
    if (!builds.length) return { builds, chain, k: 1.25, echoes: item.echoes.map(() => null), pct: 0, score: 0, max: 0, missing: true };
    const own = GZ.custom.active(role), index = forceBuild != null ? forceBuild : picks.has(role) ? picks.get(role) : own >= 0 ? own : autoSelectBuild(role, chain);
    const build = builds[index] || builds[0], echoes = item.echoes.map((e) => calculateEchoScore(e, build.weights));
    const raw = echoes.reduce((n, r) => n + (r ? r.score : 0), 0), max = echoes.reduce((n, r) => n + (r ? r.maxTheoretical : 0), 0);
    return { builds, build, index, weights: build.weights, chain, echoes, raw, score: raw * 1.25, max, k: 1.25, unit: (key, val) => (build.weights[key] || 0) * val, pct: max ? Math.min(100, (raw / max) * 125) : 0 };
  }
  const echoPct = (r) => (r ? Math.min(100, r.totalPercentage) : 0);

  /* 詞條檔位：這個數值是第幾檔（共幾檔） */
  const COLS = { 攻擊: 0, 攻擊百分比: 1, 生命: 2, 生命百分比: 3, 防禦: 4, 防禦百分比: 5, 暴擊: 6, 暴擊傷害: 7, 普攻傷害加成: 8, 重擊傷害加成: 9, 共鳴技能傷害加成: 10, 共鳴解放傷害加成: 11, 共鳴效率: 12 };
  const tiersOf = (key) => (key in COLS ? [...new Set(LOOKUP_ROWS.map((r) => r[COLS[key]]).filter(Boolean))].sort((a, b) => parseFloat(a) - parseFloat(b)) : []);
  function tier(key, val) {
    const list = tiersOf(key), v = parseFloat(val);
    let at = 0;
    list.forEach((x, i) => { if (v >= parseFloat(x) - .05) at = i + 1; });
    return { at, of: list.length };
  }
  const pips = (t, live) => `<span class="pips${live ? '' : ' off'}" role="img" aria-label="${T(`第 ${t.at} 檔，共 ${t.of} 檔`, `Roll ${t.at} of ${t.of}`)}">${Array.from({ length: t.of }, (_, i) => `<i${i < t.at ? ' class="b-on"' : ''}></i>`).join('')}</span>`;

  function toast(text, kind = '') {
    const el = document.createElement('div');
    el.className = 'toast t-' + kind; el.textContent = text;
    document.querySelectorAll('.toast').forEach((t) => t.remove());
    $('#toasts').append(el);
    setTimeout(() => el.remove(), kind === 'bad' ? 7000 : 3500);
  }
  /* 對話框：用瀏覽器內建 dialog，Esc、返回鍵、點背景都能關，焦點會自己回來 */
  const stack = [];
  function dialog(title, body, { cls = '', onOpen } = {}) {
    const el = document.createElement('dialog');
    el.className = 'dlg ' + cls;
    el.setAttribute('aria-label', title);
    el.innerHTML = `<header><h2>${esc(title)}</h2><button type="button" class="ib" data-close aria-label="${T('關閉', 'Close')}">${icon('close')}</button></header><div class="dlg-body">${body}</div>`;
    document.body.append(el);
    let popped = false;
    const done = new Promise((resolve) => el.addEventListener('close', () => { removeEventListener('popstate', pop); el.remove(); let over = false; const end = () => { if (over) return; over = true; removeEventListener('popstate', end); stack.splice(stack.indexOf(el), 1); resolve(el.returnValue); }; /* 等「返回」完成再繼續，之後的跳轉才不會被蓋掉 */ if (!popped && history.state && history.state.dlg) { addEventListener('popstate', end, { once: true }); setTimeout(end, 800); /* 有些 App 內建瀏覽器不發 popstate，不能一直等 */ history.back(); } else end(); }, { once: true }));
    stack.push(el);
    const pop = () => { if (stack[stack.length - 1] !== el) return; popped = true; el.close(''); }; // 視窗疊視窗時，返回只關最上面那個
    history.pushState({ dlg: 1 }, '');
    addEventListener('popstate', pop);
    el.addEventListener('click', (e) => { if (e.target === el || e.target.closest('[data-close]')) el.close(''); const b = e.target.closest('[data-value]'); if (b) el.close(b.dataset.value); });
    el.showModal();
    if (onOpen) onOpen(el);
    return Object.assign(done, { el });
  }
  const confirmBox = (title, text, yes, danger) => dialog(title, `<p>${esc(text)}</p><div class="b-row end"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button type="button" class="btn ${danger ? 'danger' : 'pri'}" data-value="yes">${esc(yes)}</button></div>`, { cls: 'small' }).then((v) => v === 'yes');

  /* 滑鼠或鍵盤移到有 data-tip 的圖形上時顯示數值 */
  const tip = document.createElement('div');
  tip.id = 'tip'; tip.hidden = true; document.body.append(tip);
  function showTip(e) {
    const el = e.target.closest && e.target.closest('[data-tip]');
    if (!el) { tip.hidden = true; return; }
    tip.textContent = el.dataset.tip; tip.hidden = false;
    const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + 'px';
    tip.style.top = (r.top - h - 8 < 4 ? r.bottom + 8 : r.top - h - 8) + 'px';
  }
  addEventListener('pointerover', showTip); addEventListener('focusin', showTip); addEventListener('scroll', () => { tip.hidden = true; }, { passive: true, capture: true });
  addEventListener('error', (e) => { const el = e.target; if (el.tagName !== 'IMG') return; if (el.dataset.backup) { el.src = el.dataset.backup; delete el.dataset.backup; } else if (el.alt) { const s = document.createElement('span'); s.className = el.className + ' noimg'; s.title = el.alt; s.setAttribute('aria-hidden', 'true'); s.textContent = el.alt.slice(0, 1); el.replaceWith(s); } else el.classList.add('broken'); }, true);

  GZ.ui = { aliases, canon, esc, $, icon, fmt, int, roleName, stat, mainStat, statKey, statVal, isPct, avatar, setIcon, splitCost, grade, grades, gradeCls, isWw, totalNum, totalText, totalUnit, deltaText, echoText, goalText, roleUrls, setUrls, canScore, scorer, majorSet, roleList, buildsOf, picks, evaluate, evaluateZh, echoPct, tiersOf, tier, pips, toast, dialog, confirmBox, COLS };
  GZ.hooks.toast = toast;
})();

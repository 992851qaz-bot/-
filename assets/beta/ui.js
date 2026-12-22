/* 共用元件：圖示、提示、對話框、評分計算（全部呼叫 core.js 的函式，不另外算） */
(function () {
  'use strict';
  const { T } = GZ;
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const $ = (sel, root = document) => root.querySelector(sel);
  const PATHS = {
    users: 'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20c.4-3.6 3-5.5 6.500-5.500s6.100 1.900 6.500 5.500M16 4.500a3.200 3.200 0 0 1 0 6M18 14.800c2 .7 3.200 2.500 3.500 5.200',
    trophy: 'M7 4h10v5a5 5 0 0 1-10 0V4ZM7 5.500H3.500c0 3 1.300 5 3.800 5.300M17 5.500h3.500c0 3-1.300 5-3.800 5.300M12 14v3.500M8 20h8',
    grid: 'M4 4h6.500v6.500H4zM13.500 4H20v6.500h-6.500zM4 13.500h6.500V20H4zM13.500 13.500H20V20h-6.500z',
    more: 'M4 7h16M4 12h16M4 17h10',
    search: 'M10.500 17a6.500 6.500 0 1 0 0-13 6.500 6.500 0 0 0 0 13ZM15.500 15.500 20 20',
    back: 'M14.500 5 8 12l6.500 7', next: 'm9.500 5 6.500 7-6.500 7', close: 'M6 6l12 12M18 6 6 18', edit: 'M4 20h4L19 9l-4-4L4 16v4Z', trash: 'M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13',
    check: 'm5 12.500 4.500 4.500L19 7.500', warn: 'M12 4 2.500 20h19L12 4ZM12 10v5M12 17.500v.5', up: 'M12 19V5M6 11l6-6 6 6', out: 'M14 4h6v6M20 4l-9 9M18 14v6H4V6h6', sync: 'M19.500 9A8 8 0 0 0 5 8M4.500 15A8 8 0 0 0 19 16M5 4v4h4M19 20v-4h-4',
  };
  const icon = (name) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[name]}"/></svg>`;
  const fmt = (n, d = 1) => (Number.isFinite(+n) ? (+n).toFixed(d) : '–');
  const int = (n) => Math.round(+n || 0).toLocaleString('en-US');
  const roleName = (r) => (g_lang === 'en' ? lookupRoleEN(r) || r : r);
  const STAT_SHORT = { 普攻傷害加成: '普攻加成', 重擊傷害加成: '重擊加成', 共鳴技能傷害加成: '技能加成', 共鳴解放傷害加成: '解放加成', 攻擊百分比: '攻擊%', 生命百分比: '生命%', 防禦百分比: '防禦%' };
  const stat = (k) => (g_lang === 'en' ? statLabel(k) : STAT_SHORT[k] || k);
  const mainStat = (k) => stat(/^(攻擊|生命|防禦)$/.test(k) ? k + '百分比' : k);
  const statKey = (s) => (/^(攻擊|生命|防禦)$/.test(s.name) && String(s.val).includes('%') ? s.name + '百分比' : s.name);
  const isPct = (k) => !/^(攻擊|生命|防禦)$/.test(k);
  const statVal = (k, v) => fmt(v, isPct(k) ? 1 : 0) + (isPct(k) ? '%' : '');

  const img = (url, cls, alt = '') => (/^https:\/\//.test(url || '') ? `<img class="${cls}" src="${esc(url)}" alt="${esc(alt)}" loading="lazy" decoding="async">` : `<span class="${cls} noimg" aria-hidden="true">${esc(alt.slice(0, 1))}</span>`);
  const avatar = (role, cls = 'b-av') => img([role, role.replace('里', '裡'), role.replace('裡', '里')].map(getRoleAvatarUrl).find(Boolean), cls, role);
  /* 同一套裝／武器的簡體與繁體名稱視為同一個（資料庫裡兩種都有） */
  let canonFrom = null, canonMap = {};
  function aliases() {
    if (canonFrom !== g_zhDbSheetsData) {
      canonFrom = g_zhDbSheetsData; canonMap = {};
      for (const [sheet, tc] of [['套裝 Echo Sets', 0], ['武器 Weapons', 1]]) for (const r of (canonFrom[sheet] || {}).rows || []) if (r[tc] && r[tc + 1] && r[tc] !== r[tc + 1]) canonMap[r[tc + 1]] = r[tc];
    }
    return canonMap;
  }
  const canon = (name) => aliases()[name] || name;
  const setIcon = (set) => (set ? img(ATTRIBUTES_PROFILE_PICTURE[set], 'seti', set) : '');
  const splitCost = (echo) => { const [c, ...s] = String(echo.cost || '').split('-'); return { cost: c.trim() || '?', set: canon(s.join('-').trim()) }; };

  /* 等級：和正式版同一套門檻 */
  const GRADES = [[90, 'S+', '傳家寶', 'Heirloom'], [80, 'S', '大畢業', 'Grand'], [65, 'A', '中畢業', 'Solid'], [50, 'B', '小畢業', 'Basic'], [0, 'C', '未畢業', 'Not yet']];
  function grade(pct) {
    const i = GRADES.findIndex((g) => pct >= g[0]), g = GRADES[i < 0 ? 4 : i];
    return { letter: g[1], name: T(g[2], g[3]), min: g[0], cls: 'g' + (i < 0 ? 4 : i), next: i > 0 ? { min: GRADES[i - 1][0], name: T(GRADES[i - 1][2], GRADES[i - 1][3]) } : null };
  }
  const buildsOf = (role) => g_currentWeights[role] || [];
  const picks = new Map(); // 使用者在這次瀏覽改選的流派
  function evaluate(item, forceBuild) {
    const role = item.global.role, builds = buildsOf(role), chain = item.chains.filter(Boolean).length;
    if (!builds.length) return { builds, chain, echoes: item.echoes.map(() => null), pct: 0, score: 0, max: 0, missing: true };
    const index = forceBuild != null ? forceBuild : picks.has(role) ? picks.get(role) : autoSelectBuild(role, chain);
    const build = builds[index] || builds[0], echoes = item.echoes.map((e) => calculateEchoScore(e, build.weights));
    const raw = echoes.reduce((n, r) => n + (r ? r.score : 0), 0), max = echoes.reduce((n, r) => n + (r ? r.maxTheoretical : 0), 0);
    return { builds, build, index, weights: build.weights, chain, echoes, raw, score: raw * 1.25, max, pct: max ? Math.min(100, (raw / max) * 125) : 0 };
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
  function dialog(title, body, { cls = '', onOpen } = {}) {
    const el = document.createElement('dialog');
    el.className = 'dlg ' + cls;
    el.setAttribute('aria-label', title);
    el.innerHTML = `<header><h2>${esc(title)}</h2><button type="button" class="ib" data-close aria-label="${T('關閉', 'Close')}">${icon('close')}</button></header><div class="dlg-body">${body}</div>`;
    document.body.append(el);
    let popped = false;
    const done = new Promise((resolve) => el.addEventListener('close', () => { removeEventListener('popstate', pop); el.remove(); const end = () => resolve(el.returnValue); /* 等「返回」完成再繼續，之後的跳轉才不會被蓋掉 */ if (!popped && history.state && history.state.dlg) { addEventListener('popstate', end, { once: true }); history.back(); } else end(); }, { once: true }));
    const pop = () => { popped = true; el.close(''); };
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
  addEventListener('error', (e) => { if (e.target.tagName === 'IMG') e.target.classList.add('broken'); }, true);

  GZ.ui = { aliases, canon, esc, $, icon, fmt, int, roleName, stat, mainStat, statKey, statVal, isPct, avatar, setIcon, splitCost, grade, GRADES, buildsOf, picks, evaluate, echoPct, tiersOf, tier, pips, toast, dialog, confirmBox, COLS };
  GZ.hooks.toast = toast;
})();

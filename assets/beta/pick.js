/* 選角色／選武器的視窗：有圖示、可搜尋，角色按屬性分類、武器按類型分類。分析時確認和「檢查並上傳」都用這一個。 */
(function () {
  'use strict';
  const { T } = GZ, { esc, dialog, avatar, roleName, icon } = GZ.ui;
  const PIC = 'https://static.nanoka.cc/assets/ww/UIResources/Common/Image/IconElement/T_IconElement', KIND = 'https://cdn.jsdelivr.net/gh/MoonShadow1976/WutheringWavesUID@master/WutheringWavesUID/utils/texture2d/weapon_type/weapon_type_';
  const ELS = [['冷凝', 'Glacio', 'Ice'], ['熱熔', 'Fusion', 'Fire'], ['導電', 'Electro', 'Thunder'], ['氣動', 'Aero', 'Wind'], ['衍射', 'Spectro', 'Light'], ['湮滅', 'Havoc', 'Dark']].map(([zh, en, f]) => ({ id: en, zh, en, pic: `${PIC}${f}1.webp` }));
  const TYPES = [['長刃', 'Broadblade', '长刃'], ['迅刀', 'Sword', '迅刀'], ['佩槍', 'Pistols', '佩枪'], ['臂鎧', 'Gauntlets', '臂铠'], ['音感儀', 'Rectifier', '音感仪']].map(([zh, en, f]) => ({ id: en, zh, en, pic: KIND + encodeURIComponent(f) + '.png' }));
  const OTHER = { id: '', zh: '其他', en: 'Other', pic: '' };
  const plain = (s) => String(s || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  const mark = (g) => (g.pic ? `<img src="${g.pic}" alt="" width="20" height="20" loading="lazy" onerror="this.remove()">` : '');

  /* items：{ value, label, keys, group, html, rank }；first：排在最前面的 value；group：一開始只看哪一類 */
  function open({ title, intro, items, groups, first = [], group = null, now = '' }) {
    let only = group, word = '';
    const tile = (x) => `<button type="button" class="pk${x.value === now ? ' on' : ''}" data-value="${esc(x.value)}"${x.rank ? ` data-rank="${x.rank}"` : ''}>${x.html}<span>${esc(x.label)}</span></button>`;
    const box = dialog(title, `${intro || ''}<div class="pk-top"><input class="in" type="search" placeholder="${T('搜尋名稱', 'Search')}" aria-label="${T('搜尋名稱', 'Search')}"><div class="pk-tabs" role="group" aria-label="${T('分類', 'Category')}"></div></div><div class="pk-list"></div>`, { cls: 'pick', onOpen(el) {
      const tabs = el.querySelector('.pk-tabs'), list = el.querySelector('.pk-list');
      const has = groups.concat(OTHER).filter((g) => items.some((x) => x.group === g.id));
      const draw = () => {
        tabs.innerHTML = [{ id: null, zh: '全部', en: 'All', pic: '' }, ...has].map((g) => `<button type="button" data-tab="${g.id === null ? '*' : g.id}" aria-pressed="${only === g.id}">${mark(g)}${T(g.zh, g.en)}</button>`).join('');
        const fit = items.filter((x) => (only === null || x.group === only) && (!word || x.keys.some((k) => plain(k).includes(word))));
        const near = word ? [] : first.map((v) => items.find((x) => x.value === v)).filter(Boolean);
        const part = (g, xs) => (xs.length ? `<h3>${mark(g)}${T(g.zh, g.en)}<small>${xs.length}</small></h3><div class="pk-grid">${xs.map(tile).join('')}</div>` : '');
        list.innerHTML = (near.length ? part({ zh: '最像的', en: 'Best matches', pic: '' }, near).replace(/<small>.*?<\/small>/, '') : '') + (has.map((g) => part(g, fit.filter((x) => x.group === g.id))).join('') || `<p class="b-mut" style="padding:20px 0">${T('找不到，換個名稱或分類試試', 'Nothing found. Try another name or category.')}</p>`);
      };
      tabs.onclick = (e) => { const b = e.target.closest('[data-tab]'); if (b) { only = b.dataset.tab === '*' ? null : b.dataset.tab; draw(); el.querySelector('.dlg-body').scrollTop = 0; } };
      el.querySelector('input').oninput = (e) => { word = plain(e.target.value); if (word) only = null; draw(); };
      draw();
    } });
    return box.then((v) => v || '');
  }

  function role({ title, intro, first, now } = {}) {
    const all = new Map(); for (const [n, mine] of GZ.scan.spellings()) all.set(mine, (all.get(mine) || []).concat(n));
    const items = GZ.ui.roleList().map((n) => ({ value: n, label: roleName(n), keys: [n, roleName(n), ...(all.get(n) || [])], group: GZ.scan.about(n).element, html: avatar(n, 'b-av') }));
    return open({ title: title || T('選擇角色', 'Choose a character'), intro, items, groups: ELS, first, now });
  }
  function weapon({ title, intro, raw = '', of = '', now = '' } = {}) {
    const list = GZ.scan.weapons(raw, of), type = GZ.scan.about(of).weapon, near = raw ? list.filter((w) => w.text >= .3).slice(0, 4) : [];
    const items = list.slice().sort((a, b) => (b.rank || 0) - (a.rank || 0)).map((w) => ({ value: w.zhName, label: T(w.zhName, w.enName || w.zhName), keys: [w.zhName, w.enName, w.sc], group: w.type || '', rank: w.rank, html: w.icon ? `<img class="b-av" src="${esc(w.icon)}" alt="" loading="lazy">` : `<span class="b-av noimg" aria-hidden="true">${esc(w.zhName.slice(0, 1))}</span>` }));
    return open({ title: title || T('選擇武器', 'Choose a weapon'), intro, items, groups: TYPES, first: near.map((w) => w.zhName), group: type || null, now });
  }
  GZ.pick = { role, weapon };
})();

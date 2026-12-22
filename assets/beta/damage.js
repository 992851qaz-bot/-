/* 傷害表分頁：和 GameZH HUD 的傷害表同款（基本／進階）。
   計算在 damage-worker.js（WWUID 原版引擎），這裡只負責畫面與把網頁的分析結果轉成引擎的格式。 */
(function () {
  'use strict';
  const VERSION = '3';
  /* 新版用的介面；引擎、資料和樣式仍共用 assets/damage/ */
  const BASE = new URL('../damage/', document.currentScript.src).href;
  const REPO = 'https://github.com/MoonShadow1976/WutheringWavesUID';
  const TIER = { SSS: '#f43f5e', SS: '#ff7a3d', S: '#f5c542', A: '#b98cff', B: '#34d399', C: '#8b97a8' };
  const EXTRAS = [['percent', '攻擊', 100], ['crit_rate', '暴擊', 40], ['crit_dmg', '暴擊傷害', 100],
    ['dmg_bonus', '增傷', 100], ['dmg_deepen', '加深', 100], ['defense_reduction', '減防', 40]];
  const LEVELS = ['角色', '普攻', '技能', '回路', '解放', '變奏'];

  let root, worker, ready = false, roles = [], matched = {}, info = {};
  let role = '', source = null, sourceText = '', loaded = null, state = null, view = null, seq = 0, sent = 0;
  let retried = false, watching = 0, wantRole = '', checking = false;

  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const $ = (s) => root.querySelector(s);
  const pct = (v) => (Math.max(0, Math.min(1, v)) * 100).toFixed(2) + '%';
  const bar = (ratio, color) => `<span class="bar"><i style="width:${pct(ratio)}${color ? `;--c:${color}` : ''}"></i></span>`;
  const seg = (act, items, on, keys = [], name = '') => `<div class="seg" role="group" aria-label="${name}">${items.map((t, i) =>
    `<button type="button" data-act="${act}" data-v="${i}" aria-pressed="${i === on}" class="${keys.includes(i) ? 'key' : ''}">${t}</button>`).join('')}</div>`;
  const RANKS = ['1', '2', '3', '4', '5'], CHAINS = ['0', '1', '2', '3', '4', '5', '6'];

  /* ---- 網頁的分析結果 → 引擎格式 ---- */
  const STAT = { 爆擊: '暴擊', 爆擊率: '暴擊', 暴擊率: '暴擊', 爆擊傷害: '暴擊傷害', 防御: '防禦', 生命值: '生命', 攻擊力: '攻擊' };
  /* 網頁的 main2 是固定副屬性（攻擊150、生命2280），不是主詞條的數值；主詞條數值依 COST 查滿級表（wwuid.js 的 WW_MAIN），固定副屬性由引擎補上 */
  function mainStats(cost, raw) {
    const name = String(STAT[raw] || raw || '').replace(/百分比|%/g, '');
    if (cost === 3 && name.endsWith('傷害加成')) return [`${/^(冷凝|熱熔|導電|氣動|衍射|湮滅)/.test(name) ? name : '屬性傷害加成'} 30%`];
    const value = (WW_MAIN[cost] || {})[name];
    return value ? [`${name} ${value}%`] : [];
  }
  function toEcho(echo) {
    const [cost, ...suit] = String(echo.cost || '').split('-');
    const c = parseInt(cost, 10) || 1;
    return {
      name: echo.echoName || '', cost: c, level: 25, sonata_name: suit.join('-').trim(),
      main_stats: mainStats(c, echo.main1),
      substats: (echo.subs || []).filter((s) => s && s.name && s.valid !== false && parseFloat(s.val)).map((s) => {
        let name = STAT[s.name] || s.name;
        if (['攻擊', '生命', '防禦'].includes(name) && String(s.val).includes('%')) name += '百分比';
        return { name, val: parseFloat(s.val) };
      }),
    };
  }
  function toSource(global, chains, echoes) {
    const slots = {};
    (echoes || []).slice(0, 5).forEach((e, i) => { if (e && (e.main1 || (e.subs || []).length)) slots[i + 1] = toEcho(e); });
    return { weapon: global.weapon || '', chain: (chains || []).filter(Boolean).length, echoes: slots };
  }
  /* 目前畫面上的角色用畫面資料（含離線編輯），其他角色用同一個 UID 最新一筆歷史紀錄 */
  function records() {
    const found = new Map();
    const now = typeof g_globalData === 'object' && g_globalData;
    if (now && now.role && typeof g_echoesData !== 'undefined' && g_echoesData.length) found.set(now.role, () => toSource(now, g_chains, g_echoesData));
    const uid = String((now && now.uid) || (typeof g_currentUserUid !== 'undefined' && g_currentUserUid) || '');
    let history = [];
    try { history = JSON.parse(localStorage.getItem('ww_history') || '[]'); } catch (e) { /* 紀錄壞掉就當沒有 */ }
    for (const item of Array.isArray(history) ? history : []) {
      const g = item && item.global;
      if (!g || !g.role || found.has(g.role) || (uid && g.uid && String(g.uid) !== uid)) continue;
      found.set(g.role, () => toSource(g, item.chains, item.echoes));
    }
    return found;
  }
  const currentRole = () => (typeof g_globalData === 'object' && g_globalData && g_globalData.role) || '';
  function sourceFor(name) {
    for (const [raw, make] of records()) if (matched[raw] === name) return make();
    return null;
  }

  /* ---- 計算執行緒 ---- */
  /* 直接開啟本機檔案（file://）時，瀏覽器不讓網頁讀旁邊的檔案，改用 build_damage.py 打包好的 offline.js */
  let pack = null;
  function loadPack() {
    message('正在讀取本機的傷害表檔案…');
    const js = document.createElement('script');
    js.src = `${BASE}offline.js`;
    js.onload = () => { pack = window.GZDamagePack; start(); };
    js.onerror = () => message('直接開啟檔案時需要 assets/damage/offline.js，請先執行 python tools/build_damage.py --offline', true);
    document.head.append(js);
  }
  function start(overlay = true) {
    if (location.protocol === 'file:' && !pack) return loadPack();
    if (worker) worker.terminate();
    ready = false; loaded = null; view = null; checking = false;
    const url = pack ? URL.createObjectURL(new Blob([Uint8Array.from(atob(pack['damage-worker.js']), (c) => c.charCodeAt(0))], { type: 'text/javascript' }))
      : `${BASE}damage-worker.js?v=${VERSION}`;
    worker = new Worker(url);
    worker.onmessage = ({ data }) => on[data.type](data);
    worker.onerror = (e) => { e.preventDefault(); on.error({ stage: 'boot', text: e.message || '無法啟動計算引擎' }); };
    worker.postMessage({ type: 'boot', overlay, pack });
  }
  const on = {
    status: ({ text }) => { if (ready) status(text); else message(text); },
    ready: (data) => {
      ready = true; roles = data.roles; info = data.info;
      status();
      worker.postMessage({ type: 'match', names: [...records().keys()] });
      worker.postMessage({ type: 'check', force: false });
    },
    match: ({ names }) => {
      Object.assign(matched, names);
      if (role && roles.includes(role) && !wantRole) return pick(role);
      const target = wantRole || currentRole();
      wantRole = '';
      if (target && !matched[target] && target in matched) note = `WWUID 還沒有「${target}」的傷害表，先顯示其他角色。`;
      pick(matched[target] || role || [...records().keys()].map((n) => matched[n]).find(Boolean) || roles[0]);
    },
    load: (data) => {
      if (data.seq !== seq) return;
      loaded = data.data;
      reset();
    },
    view: (data) => {
      if (data.seq !== sent) return;
      view = data.view;
      root.classList.remove('wait');
      if (view.error) return message(view.error);
      state.row = view.row;
      render();
    },
    checked: (data) => {
      checking = false; info = data.info; $('.sync').disabled = false;
      if (data.changed) { status('WWUID 有新資料，正在重新載入…'); return start(); }
      status(data.error ? `檢查更新失敗：${data.error}` : '');
    },
    forgotten: () => start(false),
    error: ({ stage, text }) => {
      console.warn('[傷害表]', stage, text);
      if (stage === 'boot' && !retried) { // 新資料載不起來：丟掉更新檔，退回網站內建的版本
        retried = true;
        return worker.postMessage({ type: 'forget' });
      }
      root.classList.remove('wait');
      message(stage === 'boot' ? `計算引擎載入失敗：${text}` : `計算失敗：${text}`, true);
    },
  };

  let note = '';
  function status(text) {
    const checked = info.checked ? `　·　${new Date(info.checked).toLocaleDateString('zh-TW')} 檢查過` : '';
    $('.st').textContent = text || note || (ready ? `資料更新：${info.updated}${checked}` : '');
  }
  function message(text, retry) {
    $('.gzd-body').innerHTML = `<div class="gzd-msg" role="status"><div>${esc(text)}</div>${retry ? '<button type="button" class="ghost" data-act="retry">再試一次</button>' : ''}</div>`;
    painted = '';
  }

  /* ---- 角色與條件 ---- */
  function pick(name) {
    if (!name) return message('WWUID 沒有回傳角色資料', true);
    role = name; source = sourceFor(name); sourceText = JSON.stringify(source);
    const own = new Set([...records().keys()].map((n) => matched[n]).filter(Boolean));
    const option = (n) => `<option${n === name ? ' selected' : ''}>${esc(n)}</option>`;
    $('.role').innerHTML = own.size ? `<optgroup label="分析過的角色">${roles.filter((r) => own.has(r)).map(option).join('')}</optgroup>
      <optgroup label="其他角色">${roles.filter((r) => !own.has(r)).map(option).join('')}</optgroup>` : roles.map(option).join('');
    root.classList.add('wait');
    worker.postMessage({ type: 'load', seq: ++seq, name, source });
  }
  function reset() {
    const r = loaded.record;
    const mode = state ? state.mode : (localStorage.getItem('gz_damage_mode') === '1' ? 1 : 0);
    state = { mode, chart: state ? state.chart : 0, row: -1, overall: true, chain: r.chain, weapon: r.weapon, rank: r.rank, first: r.first, level: r.level,
      skills: r.skills.slice(), enemy_level: 90, enemy_res: 10, extras: {}, removed: [], pin: null };
    refresh();
  }
  function refresh(quick) {
    sent += 1;
    root.classList.add('wait');
    worker.postMessage({ type: 'view', state: { ...state, seq: sent, quick: !!quick } });
  }
  function changed() {
    const r = loaded.record;
    return state.chain !== r.chain || state.weapon !== r.weapon || state.rank !== r.rank || state.first !== r.first || state.level !== r.level
      || state.enemy_level !== 90 || state.enemy_res !== 10 || state.removed.length || state.pin
      || state.skills.some((v, i) => v !== r.skills[i]) || Object.values(state.extras).some(Boolean);
  }
  const ownRank = (w) => (w.id === loaded.record.weapon ? loaded.record.rank : w.star >= 5 ? 1 : 5);

  /* ---- 畫面 ---- */
  function avatar(name) {
    const rover = { 衍射: '光', 湮滅: '暗', 氣動: '風', 導電: '電' };
    const key = name.startsWith('漂泊者·') ? '漂泊者' + (rover[name.slice(4)] || '') : name.replace(/·/g, '');
    let url = '';
    // 站內頭像表有幾個名字用了另一個異體字
    try { url = [name, key, key.replace('里', '裡'), key.replace('鑒', '鑑')].map(getRoleAvatarUrl).find(Boolean) || ''; } catch (e) { /* 頭像還沒載入 */ }
    return url ? `<img class="av" src="${esc(url)}" alt="" loading="lazy">` : `<span class="av" aria-hidden="true">${esc(name[0])}</span>`;
  }
  const firstBox = () => {
    if (!loaded.firsts.length) return '';
    const option = (c) => `<option${c.name === state.first ? ' selected' : ''}>${esc(c.name)}</option>`;
    const same = loaded.firsts.filter((c) => c.same), rest = loaded.firsts.filter((c) => !c.same);
    const guess = loaded.first_known ? '' : loaded.record.first ? '角色卡沒有聲骸名稱，先用推薦的，不同請改' : '角色卡沒有聲骸名稱，請選一顆';
    return `<label class="v" style="gap:3px"><span class="mut">首位聲骸${guess ? `（${guess}）` : ''}</span><select data-set="first"><option value=""${state.first ? '' : ' selected'}>不計首位效果</option>
      ${same.length ? `<optgroup label="同套裝">${same.map(option).join('')}</optgroup>` : ''}<optgroup label="其他">${rest.map(option).join('')}</optgroup></select></label>`;
  };
  const who = (w) => `<div class="gzd-who" title="${esc('合鳴：' + w.sets)}">${avatar(w.name)}<div><b>${esc(w.name)}</b><span>${esc(w.line)}</span><span>${esc(w.score)}</span></div></div>
    ${w.notes.length ? `<div class="mut">${w.notes.map(esc).join('<br>')}</div>` : ''}`;

  function basic(v) {
    const b = v.big, c = v.chart;
    const chart = c.columns ? `<div class="columns">${c.columns.map((k, i) => `<button type="button" data-act="${c.kind ? 'rank' : 'chain'}" data-v="${i}" title="${esc(k.tip)}"
        aria-label="${esc(k.tip)}" class="${k.key ? 'key ' : ''}${k.on ? 'on' : ''}">${k.gain}<i style="height:${(k.ratio * 74).toFixed(1)}px"></i>${k.label}</button>`).join('')}</div>`
      : `<div class="rows weps">${c.weapons.map((w) => `<button type="button" class="row${w.on ? ' on' : ''}" data-act="weapon" data-v="${w.id}" title="${esc(w.tip)}">
        <span class="n">${esc(w.text)}</span>${bar(w.ratio, w.mine ? 'var(--ac)' : 'rgba(255,255,255,.35)')}<span class="r">${w.value}</span></button>`).join('')}</div>`;
    return `<div class="gzd-cols"><div class="gzd-stack">
      <div class="card v">${who(v.who)}</div>
      <div class="card v grow"><h3>如果我有…</h3><span class="mut">幾鏈？</span>${seg('chain', CHAINS, state.chain, v.keys, '共鳴鏈')}
        <span class="mut">武器 ${esc(v.weapon_name)} 疊幾階？</span>${seg('rank', RANKS, state.rank - 1, [], '武器階數')}${firstBox()}
        <div class="tabs">${['鏈數', '武器階數', '換武器'].map((t, i) => `<button type="button" data-act="chart" data-v="${i}" aria-pressed="${i === c.kind}">${t}</button>`).join('')}</div>
        <div class="gzd-chart">${chart}<div class="cnote">${c.note.map(([k, t]) => `${k ? `<b>${esc(k)}</b> ` : ''}${esc(t)}`).join('<br>')}</div></div>
        <span class="mut">面板</span><div class="gzd-panel">${v.panel.map(([n, x]) => `<div><span>${esc(n)}</span><b>${esc(x)}</b></div>`).join('')}</div></div>
    </div><div class="gzd-stack">
      <div class="card gzd-big"><div class="main"><span>${esc(b.caption)}</span><b>${esc(b.value)}</b></div>${b.crit ? `<div><span>${b.crit_title}</span><b>${esc(b.crit)}</b></div>` : ''}
        ${b.versus ? `<div class="vs"><span>比我現在</span><b class="${b.good ? '' : 'bad'}">${b.versus}</b></div>` : ''}</div>
      <div class="gzd-two"><div class="card v"><div class="hd"><h3>哪一招最痛？</h3><span class="mut">${v.skill_hint}</span></div><div class="rows skills">${v.skills.map((s) => `<button type="button" class="row${s.on ? ' on' : ''}" aria-pressed="${s.on}" data-act="skill" data-v="${s.row}" title="${esc(s.tip)}">
          <span class="n">${esc(s.text)}${s.sub ? `<small>${esc(s.sub)}</small>` : ''}</span>${bar(s.ratio, s.alt ? 'var(--alt)' : '')}<span class="r">${esc(s.value)}</span></button>`).join('')}</div>
        ${v.type_note ? `<div class="mut">${esc(v.type_note)}</div>` : ''}
        ${v.teams.length ? `<h3>${esc(v.team_title)}</h3><div class="rows teams">${v.teams.map((t) => `<button type="button" class="row${t.on ? ' on' : ''}" data-act="row" data-v="${t.row}" title="${esc(t.tip)}">
          <span class="n">${t.avatars.map(avatar).join('')}<span>${esc(t.text)}</span></span><span class="r">${esc(t.value)}${t.note ? `<small>${t.note}</small>` : ''}</span></button>`).join('')}</div>` : ''}</div>
      <div class="gzd-stack"><div class="card v tight"><div class="hd"><h3>接下來做什麼最有感？</h3><span class="scope" title="${esc(v.advice_scope)}">${esc(v.advice_scope)}</span></div><div class="gzd-adv">${v.advice.map((a) => `<div><span class="chip${a.tag === '要抽' ? ' pull' : ''}">${a.tag}</span>
          <div>${esc(a.title)}<small>${esc(a.detail)}</small></div><strong>${a.gain}</strong></div>`).join('')}</div>${v.advice_note ? `<div class="mut">${esc(v.advice_note)}</div>` : ''}
        </div>${v.pool.rows.length || v.pending ? `<div class="card v tight${v.echoes.length ? '' : ' grow'}"><div class="hd"><h3>${v.pool.title}</h3>${seg('scope', v.pool.tabs.map(esc), v.overall ? 0 : 1, [], '副詞條比較範圍')}</div>
          <div class="rows subs">${v.pool.rows.map((x) => `<div><span class="n">${esc(x.text)}</span>${bar(x.ratio)}<span class="r">${x.value}</span></div>`).join('')}</div><div class="mut">${esc(v.pool.note)}</div></div>` : ''}
        ${v.echoes.length ? `<div class="card v tight grow"><div class="hd"><h3>我的聲骸</h3><span class="mut">整體評分，和選哪一招無關</span></div><div class="rows echoes">${v.echoes.map((e) => { const k = TIER[e.grade.replace(/\+/g, '')] || TIER.C;
          return `<div><span class="n">${esc(e.text)}</span>${bar(e.ratio, k)}<span class="r" style="color:${k}">${e.value}</span></div>`; }).join('')}</div></div>` : ''}</div></div></div></div>`;
  }

  const slider = (id, name, low, high, value, base, suffix, plus, hint) => `<label class="sl${value !== base ? ' ch' : ''}"><span>${name}${hint ? ` <span class="mut">${hint}</span>` : ''}</span>
    <output>${plus ? '+' : ''}${value}${suffix}</output><input type="range" data-slide="${id}" min="${low}" max="${high}" value="${value}"></label>`;
  function advancedForm(v) {
    return `<div class="card v"><label class="v" style="gap:3px"><span class="mut">招式</span><select data-set="row">${v.rows.map((r, i) => `<option value="${i}"${i === state.row ? ' selected' : ''}>${esc(r)}</option>`).join('')}</select></label>
      <span class="mut">共鳴鏈</span>${seg('chain', CHAINS, state.chain, [], '共鳴鏈')}
      <label class="v" style="gap:3px"><span class="mut">武器與階數</span><select data-set="weapon">${loaded.weapons.map((w) => `<option value="${w.id}"${w.id === state.weapon ? ' selected' : ''}>${esc(w.name)}（${w.star}★）</option>`).join('')}</select></label>
      ${seg('rank', RANKS, state.rank - 1, [], '武器階數')}${firstBox()}<span class="mut">等級</span>
      <div class="gzd-lv">${LEVELS.map((n, i) => `<span class="mut">${n}</span><input type="number" inputmode="numeric" aria-label="${n}等級" data-level="${i}" min="1" max="${i ? 10 : 90}" value="${i ? state.skills[i - 1] : state.level}">`).join('')}</div>
      ${slider('enemy_level', '怪物等級', 1, 120, state.enemy_level, 90, '', false, 'WWUID 預設 90')}${slider('enemy_res', '怪物抗性', -20, 100, state.enemy_res, 10, '%', false, 'WWUID 預設 10%')}
      ${v.splittable ? `<h3 style="margin-top:6px">額外增益（隊友、食物）</h3>${EXTRAS.map(([k, n, max]) => slider(k, k === 'percent' ? v.source : n, 0, max, state.extras[k] || 0, 0, '%', true)).join('')}` : ''}</div>`;
  }
  function advancedMain(v) {
    const b = v.big;
    return `<div class="card gzd-big"><div class="main"><span>${esc(b.caption)}</span><b>${esc(b.value)}</b></div>${b.crit ? `<div><span>暴擊時</span><b>${esc(b.crit)}</b></div>` : ''}
        <div class="vs"><span>${esc(b.against)}</span><b class="${b.good ? '' : 'bad'}">${b.versus}</b></div><button type="button" class="ghost" data-act="pin" title="把現在這個數字記下來，之後的調整都和它比">設為對照</button></div>
      <div class="card v"><h3>這個數字怎麼來的</h3>${v.splittable ? `<div class="gzd-steps">${v.steps.map((s) => `<div><span>${s.name}</span><b>${s.factor}</b><div title="${esc(s.from)}"><span class="bar" style="display:block">${s.after < s.before
        ? `<i class="cut" style="width:${pct(s.before)}"></i><i style="width:${pct(s.after)};background:var(--ac)"></i>`
        : `<i style="width:${pct(s.after)};background:var(--ac)"></i>${s.before ? `<i class="old" style="width:${pct(s.before)}"></i>` : ''}`}</span><small>${esc(s.from)}</small></div><b>${s.value}</b></div>`).join('')}</div>`
        : '<div class="mut">這一項是治療、護盾或好幾段相加的合計，沒有單一的乘法公式可以拆，也不能套用額外增益。鏈數、武器、等級和怪物的調整仍然有效。</div>'}</div>
      <div class="card v grow"><h3>${v.sub_title}</h3><div class="rows subs">${v.substats.map((s) => `<div><span class="n">${esc(s.text)}</span>${bar(s.ratio)}<span class="r">${s.value}</span></div>`).join('')}</div>${v.pending ? '<div class="mut">正在計算…</div>' : ''}</div>`;
  }
  const advancedBuffs = (v) => `<h3>${v.buff_title}</h3><span class="mut">${v.splittable ? '關掉就能看少了它剩多少' : '這一項不能逐個關掉增益'}</span><div class="gzd-buffs">${v.buffs.map((b, i) => (b.id
    ? `<button type="button" data-act="buff" data-v="${i}" aria-pressed="${!b.off}"><span class="sw"></span><b>${esc(b.name)}</b><em>${esc(b.parts.join('\n'))}</em><small>${esc(b.text)}</small></button>`
    : `<div><b>${esc(b.name)}</b><small>${esc(b.text)}</small></div>`)).join('')}</div>`;

  let painted = '', dragging = false;
  function render() {
    const body = $('.gzd-body'), focus = document.activeElement;
    // 重畫後把鍵盤焦點放回同一個控制項
    const mark = body.contains(focus) ? ['act', 'v', 'set', 'slide', 'level'].filter((k) => focus.dataset[k] != null).map((k) => `[data-${k}="${focus.dataset[k]}"]`).join('') : '';
    if (state.mode === 1) {
      const frame = body.querySelector('.gzd-cols.adv');
      if (dragging && frame && painted === 'adv') { // 拖拉桿時不重建左欄，手指才不會被打斷
        frame.children[1].innerHTML = advancedMain(view);
        frame.children[2].innerHTML = advancedBuffs(view);
      } else {
        body.innerHTML = `<div class="gzd-cols adv"><div>${advancedForm(view)}</div><div class="gzd-stack">${advancedMain(view)}</div><div class="card v" style="gap:3px">${advancedBuffs(view)}</div></div>`;
      }
      painted = 'adv';
    } else {
      body.innerHTML = basic(view);
      painted = 'basic';
    }
    if (mark && !dragging) { const el = body.querySelector(mark); if (el) el.focus({ preventScroll: true }); }
    $('.modes').innerHTML = seg('mode', ['基本', '進階'], state.mode, [], '顯示方式');
    $('.reset').hidden = !changed();
    if (!checking) status();
  }

  /* ---- 操作 ---- */
  function click(event) {
    const el = event.target.closest('[data-act]');
    if (!el || !root.contains(el)) return;
    const v = Number(el.dataset.v), act = el.dataset.act;
    if (act === 'retry') { retried = false; message('正在重新載入…'); return start(); }
    if (act === 'sync') {
      if (!ready || checking) return;
      checking = true; el.disabled = true; status('正在向 WWUID 檢查更新…');
      return worker.postMessage({ type: 'check', force: true });
    }
    if (!ready || !state || !loaded) return;
    if (act === 'reset') return reset();
    if (act === 'mode') { state.mode = v; try { localStorage.setItem('gz_damage_mode', v); } catch (e) { /* 無痕模式 */ } }
    else if (act === 'chain') state.chain = v;
    else if (act === 'rank') state.rank = v + 1;
    else if (act === 'chart') state.chart = v;
    else if (act === 'row') { state.row = v; state.overall = false; }
    else if (act === 'skill') { // 點一招只看那一招；再點一次取消選取，改看總攬
      state.overall = !state.overall && el.classList.contains('on') && state.row === v;
      state.row = v;
    } else if (act === 'scope') state.overall = v === 0;
    else if (act === 'weapon') setWeapon(el.dataset.v);
    else if (act === 'pin') state.pin = { row: state.row, value: view.now };
    else if (act === 'buff') {
      const id = JSON.stringify(view.buffs[v].id), left = state.removed.filter((r) => JSON.stringify(r) !== id);
      state.removed = left.length < state.removed.length ? left : [...left, view.buffs[v].id];
    }
    refresh();
  }
  function setWeapon(id) {
    const weapon = loaded.weapons.find((w) => w.id === id);
    if (weapon) { state.weapon = id; state.rank = ownRank(weapon); }
  }
  function change(event) {
    const el = event.target;
    if (el.classList.contains('role')) { note = ''; return pick(el.value); }
    if (!state) return;
    if (el.dataset.slide) { dragging = false; return refresh(); }
    if (el.dataset.set === 'weapon') setWeapon(el.value);
    else if (el.dataset.set === 'row') state.row = Number(el.value);
    else if (el.dataset.set === 'first') state.first = el.value;
    else if (el.dataset.level) {
      const i = Number(el.dataset.level), value = Math.max(1, Math.min(i ? 10 : 90, parseInt(el.value, 10) || 1));
      if (i) state.skills[i - 1] = value; else state.level = value;
    } else return;
    refresh();
  }
  let queued = 0;
  function slide(event) {
    const id = event.target.dataset.slide;
    if (!id || !state) return;
    const value = Number(event.target.value), extra = EXTRAS.some(([k]) => k === id), row = event.target.closest('.sl');
    if (extra) state.extras[id] = value; else state[id] = value;
    row.querySelector('output').textContent = `${extra ? '+' : ''}${value}${id === 'enemy_level' ? '' : '%'}`;
    row.classList.toggle('ch', value !== (extra ? 0 : id === 'enemy_level' ? 90 : 10));
    dragging = true;
    if (!queued) queued = requestAnimationFrame(() => { queued = 0; if (dragging) refresh(true); });
  }

  /* 分頁開著時，分析新角色卡、切換歷史紀錄或離線編輯都會自動帶入 */
  let seenRole = '';
  function watch() {
    if (!ready || document.hidden || !root.offsetParent) return;
    const now = currentRole();
    const unknown = [...records().keys()].filter((n) => !(n in matched));
    if (unknown.length) {
      if (now !== seenRole) { wantRole = now; seenRole = now; }
      return worker.postMessage({ type: 'match', names: unknown });
    }
    if (now !== seenRole) {
      seenRole = now;
      if (matched[now]) { note = ''; return pick(matched[now]); }
    }
    if (role && loaded && JSON.stringify(sourceFor(role)) !== sourceText) pick(role);
  }

  function open(element) {
    if (!root) {
      root = element;
      root.classList.add('gzd');
      root.innerHTML = `<div class="gzd-top"><h2>傷害表</h2><select class="role" aria-label="角色"></select><span class="st mut" role="status"></span>
          <button type="button" class="ghost reset" data-act="reset" hidden title="把鏈數、武器與所有試算條件還原成這個角色的紀錄">回到我的紀錄</button><div class="modes"></div>
          <button type="button" class="ghost sync" data-act="sync" title="立刻向 WWUID 檢查更新">檢查更新</button></div>
        <div class="gzd-body"></div>
        <div class="gzd-foot mut">計算：<a href="${REPO}" target="_blank" rel="noopener">MoonShadow1976/WutheringWavesUID</a>　·　只算角色自己打出的傷害，不含輔助幫隊友提升的部分</div>`;
      root.addEventListener('click', click);
      root.addEventListener('change', change);
      root.addEventListener('input', slide);
      seenRole = currentRole();
      message('正在載入計算引擎…');
      start();
    }
    if (!watching) watching = setInterval(watch, 1500);
    watch();
  }
  window.GZDamage = { open };
})();

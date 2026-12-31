/* 編隊：和舊版的矩陣編隊共用同一份專案資料。左邊一次看完全部隊伍，右邊是備選角色；點角色再點格子，或用滑鼠拖曳。 */
(function () {
  'use strict';
  const { T, ui } = GZ;
  const { esc, $, icon, roleName, avatar, isWw, totalText, evaluate, toast, dialog, confirmBox } = ui;
  const opt = (v, cur, label = v) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(label)}</option>`;
  const projKey = () => 'ww_matrix_projects_v2_' + (GZ.uid() || 'local_user');
  const extraKey = () => 'gzbeta_roster_' + (GZ.uid() || 'local_user'); // 沒有分析過、或專武階數要自己填的角色：{角色: {chain, weapon}}
  const VIEW = 'gzbeta_teams_view', NICK = 'gzbeta_roster_nick';
  const TYPE = { dps: ['主輸出', 'Main DPS'], sub: ['副輸出／輔助', 'Sub / support'], healer: ['治療', 'Healer'] };
  const EMPTY = () => [null, null, null];
  const isEmpty = (p) => !p.teams.some((t) => Array.isArray(t) && t.some(Boolean));
  const names = (s) => String(s || '').split(/[,，、]/).map((x) => x.trim()).filter(Boolean);
  const maxUse = (r) => (r.type === 'healer' || grad_isDoubleHealer(r.role) ? 2 : 1);
  const view = { kind: '', star: '', all: false, find: '', ...(GZ.read(VIEW, null) || {}), find: '' };
  let picked = '', lastTap = ['', 0], undo = [];

  /* 角色星級、專武、各國名稱與範例隊伍；編隊頁打開才下載 */
  let book_ = null, examples = [];
  const loadBook = () => Promise.all(['roster', 'teams'].map((f) => fetch(`assets/beta/${f}.json?v=1`).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }))).then(([a, b]) => { examples = b; return (book_ = GZ_ROSTER.create(a, g_weightNames)); });
  const roster = () => book_ || GZ.resource('rosterbook', loadBook);
  /* 兩邊寫法不同的角色（陸·赫斯／陸赫斯）換成網站的寫法 */
  const local = (n) => (g_weightNames.includes(n) ? n : g_weightNames.find((x) => GZ_ROSTER.clean(x) === GZ_ROSTER.clean(n)) || n);
  const star = (role) => (book_ ? book_.star(role) : 5);

  /* ---------- 資料 ---------- */
  function book() {
    const s = GZ.read(projKey(), null), now = new Date().toISOString();
    const st = s && s.projects && Object.keys(s.projects).length ? s : { activeId: 'proj_default', projects: { proj_default: { id: 'proj_default', name: T('我的編隊', 'My teams'), seasonId: '', createdAt: now, updatedAt: '1970-01-01T00:00:00.000Z', teams: [EMPTY(), EMPTY(), EMPTY()], manualScores: [], teamNotes: [], roles: [] } }, syncStatus: 'synced', syncTimer: null };
    if (!st.projects[st.activeId]) st.activeId = Object.keys(st.projects)[0];
    const p = st.projects[st.activeId], guest = p.guest && typeof p.guest === 'object' ? p.guest : null;
    p.roles = Array.isArray(p.roles) ? p.roles : []; p.teams = Array.isArray(p.teams) ? p.teams.map((t) => (Array.isArray(t) ? [0, 1, 2].map((k) => t[k] || null) : EMPTY())) : [];
    p.teamNotes = Array.isArray(p.teamNotes) ? p.teamNotes : Object.assign([], p.teamNotes || {});
    let next = p.roles.reduce((n, r) => Math.max(n, +String(r.id).replace(/\D/g, '') || 0), 0) + 1;
    /* 別人的名單只有鏈數和專武，不可以帶入自己的分數 */
    const own = new Map(guest ? [] : GZ.roster(GZ.uid()).map((h) => [h.global.role, h]));
    for (const [role, h] of own) { const ev = ui.evaluateZh(h), hit = p.roles.find((r) => r.role === role), v = { score: Math.round(ev.pct * 10) / 10, chainCount: ev.chain }; if (hit) Object.assign(hit, v); else p.roles.push({ id: 'r' + next++, role, type: grad_getRoleType(role), custom: false, ...v }); }
    for (const role of guest ? Object.keys(guest) : new Set([...g_weightNames, ...Object.keys(extras())])) if (!p.roles.some((r) => r.role === role)) p.roles.push({ id: 'r' + next++, role, score: 0, type: grad_getRoleType(role), custom: true });
    const roleOf = (slot) => (slot ? p.roles.find((r) => r.id === (slot.id || slot)) || p.roles.find((r) => r.role === (slot.role || slot)) || null : null);
    return { st, p, own, guest, roleOf };
  }
  const extras = () => GZ.read(extraKey(), null) || {};
  /* 存檔一律用 GAME ZH 分數（和舊版共用），畫面照目前的評分標準顯示 */
  const pctOf = ({ own, guest }, r) => (guest ? 0 : own.has(r.role) ? evaluate(own.get(r.role)).pct : isWw() ? 0 : r.score || 0);
  /* 幾鏈、專武幾階；不知道就是 null。紀錄裡只有武器名稱，是專武先當一階，可在「複製名單」改 */
  function codeOf({ own, guest }, role) {
    if (guest) return guest[role] || null;
    const more = extras()[role], h = own.get(role);
    if (!h) return more || null;
    const w = book_ && h.global.weapon ? +GZ_ROSTER.sameWeapon(book_.weapon(role), ui.canon(h.global.weapon)) : 0;
    return { chain: ui.evaluateZh(h).chain || 0, weapon: more ? more.weapon : w };
  }
  const code = (c) => (c ? `${c.chain}${c.weapon}` : '');
  const usage = (b) => { const used = {}; b.p.teams.flat().forEach((s) => { const r = b.roleOf(s); if (r) used[r.id] = (used[r.id] || 0) + 1; }); return used; };
  const keep = ({ st, p }) => { p.updatedAt = new Date().toISOString(); st.syncStatus = 'pending'; if (!GZ.write(projKey(), st)) toast(T('瀏覽器儲存空間已滿', 'Browser storage is full'), 'bad'); };
  const seasonOf = (p, list = GZ.read('ww_matrix_seasons_cache', []) || []) => { const s = list.find((x) => x.seasonId === p.seasonId); return { season: s, hot: new Set(s ? [...names(s.buff2Roles), ...names(s.buff3Roles), ...names(s.buff4Roles)] : []) }; };
  /* 改隊伍都從這裡走：先記住原本的樣子，才能復原 */
  function mutate(change) {
    const b = book(), before = JSON.stringify([b.p.teams, b.p.teamNotes]);
    if (change(b) === false) return false;
    if (JSON.stringify([b.p.teams, b.p.teamNotes]) !== before) { undo.push([projKey(), b.p.id, before]); undo = undo.slice(-40); keep(b); }
    paint(b);
    return true;
  }
  const list = (b) => { // 備選要列哪些
    if (b.guest) return b.p.roles.filter((r) => b.guest[r.role]);
    const more = extras(), mine = b.p.roles.filter((r) => b.own.has(r.role) || more[r.role]);
    return view.all || !mine.length ? b.p.roles.filter((r) => b.own.has(r.role) || r.custom) : mine;
  };

  /* ---------- 畫面 ---------- */
  const badge = (c) => (c ? `<em>${code(c)}</em>` : '');
  const cell = (b, s, t, i, hot) => {
    const r = b.roleOf(s), n = T(`第 ${t + 1} 隊第 ${i + 1} 格`, `Team ${t + 1}, slot ${i + 1}`);
    if (!r) return `<div class="tm-cell"><div class="tm-slot none" role="button" tabindex="0" data-act="tm-slot" data-t="${t}" data-i="${i}" aria-label="${n}${T('，空的', ', empty')}">＋</div></div>`;
    const pct = pctOf(b, r);
    return `<div class="tm-cell"><div class="tm-slot k-${r.type}" role="button" tabindex="0" draggable="true" data-act="tm-slot" data-t="${t}" data-i="${i}" title="${esc(roleName(r.role))}${hot.has(r.role) ? T('・賽季加成', ' · season buff') : ''}" aria-label="${n}：${esc(roleName(r.role))}"><span class="tm-av">${avatar(r.role)}${badge(codeOf(b, r.role))}${hot.has(r.role) ? '<i></i>' : ''}</span><b>${esc(roleName(r.role))}</b>${pct ? `<small>${totalText(pct)}</small>` : ''}</div><button type="button" class="tm-x" data-act="tm-out" data-t="${t}" data-i="${i}" aria-label="${T(`移出${r.role}`, `Remove ${roleName(r.role)}`)}">${icon('close')}</button></div>`;
  };
  const teamHtml = (b, hot) => b.p.teams.map((t, i) => {
    const rs = t.map(b.roleOf).filter(Boolean), sum = rs.reduce((n, r) => n + pctOf(b, r), 0), note = typeof b.p.teamNotes[i] === 'string' ? b.p.teamNotes[i] : '';
    return `<li><header><h2>T${i + 1}</h2><span class="b-mut">${sum ? T('平均 ', 'Avg ') + totalText(sum / rs.length) : ''}</span>${rs.length ? `<a class="tm-mv" href="#/moves?team=${encodeURIComponent(t.map((s) => { const r = b.roleOf(s); return r ? r.role : ''; }).join('/'))}">${T('排軸', 'Rotation')}</a>` : ''}<button type="button" class="ib" data-act="tm-menu" data-t="${i}" aria-label="${T(`第 ${i + 1} 隊：備註、順序、刪除`, `Team ${i + 1}: note, order, delete`)}">${icon('edit')}</button></header><div class="tm3">${t.map((s, k) => cell(b, s, i, k, hot)).join('')}</div>${note ? `<p class="tm-note">${esc(note)}</p>` : ''}</li>`;
  });
  function benchHtml(b, hot) {
    const used = usage(b), q = view.find.trim().toLowerCase(), order = { dps: 0, sub: 1, healer: 2 }, invest = (r) => { const c = codeOf(b, r.role); return c ? c.chain * 10 + Math.min(c.weapon, 1) * 15 : -1; };
    return list(b).filter((r) => (!view.star || (view.star === '5') === (star(r.role) === 5)) && (!view.kind || (view.kind === 'idle' ? !used[r.id] : r.type === view.kind)) && (!q || `${r.role} ${lookupRoleEN(r.role)}`.toLowerCase().includes(q)))
      .sort((a, c) => order[a.type] - order[c.type] || pctOf(b, c) - pctOf(b, a) || invest(c) - invest(a))
      .map((r) => { const n = used[r.id] || 0, most = maxUse(r); return `<button type="button" class="tm-chip k-${r.type}${n >= most ? ' full' : ''}" draggable="true" data-act="tm-role" data-id="${esc(r.id)}" title="${esc(roleName(r.role))}${pctOf(b, r) ? '　' + totalText(pctOf(b, r)) : ''}"><span class="tm-av">${avatar(r.role)}${badge(codeOf(b, r.role))}${hot.has(r.role) ? '<i></i>' : ''}</span><b>${esc(roleName(r.role))}</b>${n && most > 1 ? `<u>${n}/${most}</u>` : ''}</button>`; });
  }
  const over = (b) => { const used = usage(b); return b.p.roles.filter((r) => used[r.id] > maxUse(r)); };
  const countText = (b) => { const used = usage(b), all = list(b), idle = all.filter((r) => !used[r.id]).length; return T(`${all.length} 位，未上場 ${idle}`, `${all.length} total, ${idle} unused`); };

  function page() {
    const b = book(), { st, p } = b; roster();
    const seasons = GZ.resource('seasons', () => offline('matrixGetSeasons', {}).then((d) => { GZ.write('ww_matrix_seasons_cache', d); return d; }).catch(() => GZ.read('ww_matrix_seasons_cache', []))) || GZ.read('ww_matrix_seasons_cache', []) || [];
    const { season, hot } = seasonOf(p, seasons), tab = (k, v, ...n) => `<button type="button" data-act="tm-view" data-k="${k}" data-v="${v}" aria-pressed="${view[k] === v}">${T(...n)}</button>`;
    const act = (name, zh, en, cls = '') => `<button type="button" class="btn ${cls}" data-act="${name}">${T(zh, en)}</button>`;
    setTimeout(() => mark(), 0);
    return `<div class="tm"><div class="tm-top"><h1>${T('編隊', 'Teams')}</h1><select id="tm-plan" aria-label="${T('計畫', 'Plan')}">${Object.values(st.projects).map((x) => opt(x.id, st.activeId, x.name)).join('')}</select>
        <button type="button" class="ib" data-act="team-rename" aria-label="${T('計畫改名', 'Rename plan')}" title="${T('計畫改名', 'Rename plan')}">${icon('edit')}</button><button type="button" class="ib" data-act="team-drop" aria-label="${T('刪除計畫', 'Delete plan')}" title="${T('刪除計畫', 'Delete plan')}">${icon('trash')}</button>${act('team-new', '新計畫', 'New plan')}
        <select id="tm-season" aria-label="${T('賽季', 'Season')}">${opt('', p.seasonId || '', T('不指定賽季', 'No season'))}${p.seasonId && !season ? opt(p.seasonId, p.seasonId) : ''}${seasons.map((s) => opt(s.seasonId, p.seasonId, `${s.seasonId} ${s.theme || ''}`)).join('')}</select></div>
      ${season ? `<p class="b-mut tm-season">${esc(season.seasonDate || '')}${season.resistance ? `　${T('敵方抗性', 'Enemy RES')}：${esc(season.resistance)}` : ''}${hot.size ? `　${T('加成角色', 'Buffed')}：${esc([...hot].map(roleName).join('、'))}` : ''}</p>` : ''}
      <div class="tm-acts">${act('team-auto', '智能編隊', 'Auto fill', 'pri')}${act('team-add', '加一隊', 'Add team')}${act('tm-undo', '復原', 'Undo')}<span class="b-grow"></span>${act('tm-copy', '複製名單', 'Copy roster')}${act('tm-paste', '貼上名單', 'Paste roster')}${act('tm-share', '複製隊伍', 'Copy teams')}<span class="tm-gap"></span>${act('team-pull', '從雲端載入', 'Load from cloud')}${act('team-push', '存到雲端', 'Save to cloud')}</div>
      <p class="b-chip warn" id="tm-over"${over(b).length ? '' : ' hidden'}>${overText(b)}</p>
      <div class="tmx"><section aria-label="${T('隊伍', 'Teams')}"><ol id="tm-teams">${teamHtml(b, hot).join('')}</ol></section>
      <aside aria-label="${T('備選角色', 'Characters')}"><div class="tm-bh"><h2>${T('備選角色', 'Characters')}</h2><span class="b-mut" id="tm-count">${countText(b)}</span></div>
        <div class="tm-tabs">${tab('kind', '', '全部', 'All')}${tab('kind', 'dps', '主輸出', 'DPS')}${tab('kind', 'sub', '副輸出', 'Sub')}${tab('kind', 'healer', '治療', 'Healer')}${tab('kind', 'idle', '未上場', 'Unused')}</div>
        <div class="tm-find"><input class="in" type="search" id="tm-q" value="${esc(view.find)}" placeholder="${T('搜尋角色', 'Search')}" aria-label="${T('搜尋角色', 'Search')}"><div class="tm-tabs">${tab('star', '', '全部', 'All')}${tab('star', '5', '五星', '5★')}${tab('star', '4', '四星', '4★')}</div></div>
        <div id="tm-roles">${benchHtml(b, hot).join('')}</div>
        ${b.guest ? '' : `<button type="button" class="tm-all" data-act="tm-all">${view.all ? T('只列我有的角色', 'Only mine') : T('也列出沒有紀錄的角色', 'Include characters without records')}</button>`}</aside></div>
      <div id="tm-bar" role="status" hidden></div></div>`;
  }
  const overText = (b) => `${icon('warn')}${T(`${over(b).map((r) => r.role).join('、')}用在太多隊`, `${over(b).map((r) => roleName(r.role)).join(', ')} used in too many teams`)}`;
  /* 只換有變的格子，頭像才不會整片閃 */
  function swap(el, html) {
    if (!el) return;
    const on = document.activeElement, back = on && el.contains(on) ? on.dataset : null;
    html.forEach((h, i) => { const old = el.children[i]; if (old && old.gz === h) return; const t = document.createElement('template'); t.innerHTML = h; const node = t.content.firstElementChild; node.gz = h; if (old) old.replaceWith(node); else el.append(node); });
    while (el.children.length > html.length) el.lastElementChild.remove();
    if (back && back.act) { const again = [...el.querySelectorAll(`[data-act="${back.act}"]`)].find((x) => x.dataset.t === back.t && x.dataset.i === back.i && x.dataset.id === back.id); if (again) again.focus({ preventScroll: true }); }
  }
  function paint(b = book()) {
    if (!$('#tm-teams')) return;
    const { hot } = seasonOf(b.p);
    swap($('#tm-teams'), teamHtml(b, hot)); swap($('#tm-roles'), benchHtml(b, hot));
    $('#tm-count').textContent = countText(b);
    const warn = $('#tm-over'); warn.hidden = !over(b).length; warn.innerHTML = overText(b);
    mark(b);
  }
  /* 選起來的角色與放得進去的格子 */
  function mark(b = book()) {
    const bar = $('#tm-bar'); if (!bar) return;
    const r = picked && b.p.roles.find((x) => x.id === picked); if (!r) picked = '';
    document.querySelectorAll('.tm-chip').forEach((x) => { x.classList.toggle('on', x.dataset.id === picked); x.setAttribute('aria-pressed', x.dataset.id === picked); });
    $('#tm-teams').classList.toggle('pick', !!picked);
    bar.hidden = !picked;
    bar.innerHTML = r ? `${avatar(r.role, 'b-av b-s')}<span>${T(`點一個格子放入 ${r.role}`, `Tap a slot for ${roleName(r.role)}`)}</span><button type="button" class="btn" data-act="tm-cancel">${T('取消', 'Cancel')}</button>` : '';
  }

  /* ---------- 放入、對調、移出 ---------- */
  function place(id, t, i) {
    return mutate((b) => {
      const { teams } = b.p, r = b.p.roles.find((x) => x.id === id); if (!r) return false;
      const at = (a, k) => { const x = b.roleOf(teams[a][k]); return x ? x.id : null; };
      const same = [0, 1, 2].find((k) => at(t, k) === id);
      if (same !== undefined) { [teams[t][same], teams[t][i]] = [teams[t][i], teams[t][same]]; return; }
      const places = teams.flatMap((x, a) => [0, 1, 2].filter((k) => at(a, k) === id).map((k) => [a, k]));
      if (places.length < maxUse(r)) { teams[t][i] = id; return; }
      if (places.length === 1) return exchange(b, ...places[0], t, i); // 已經上滿：從原本的隊伍搬過來
      toast(T(`${r.role} 已經上了 ${places.length} 隊`, `${roleName(r.role)} is already in ${places.length} teams`), 'bad');
      return false;
    });
  }
  function exchange(b, t1, i1, t2, i2) {
    const { teams } = b.p, a = b.roleOf(teams[t1][i1]), c = b.roleOf(teams[t2][i2]);
    const clash = (r, t, skip) => r && teams[t].some((s, k) => { const x = b.roleOf(s); return k !== skip && x && x.id === r.id; });
    if (t1 !== t2 && (clash(a, t2, i2) || clash(c, t1, i1))) { toast(T('同一隊不能有兩位相同的角色', 'A team cannot have the same character twice'), 'bad'); return false; }
    [teams[t1][i1], teams[t2][i2]] = [teams[t2][i2], teams[t1][i1]];
  }
  /* 連點兩下：放進第一個還缺這個定位的隊伍 */
  function quick(id) {
    picked = '';
    mutate((b) => {
      const { teams } = b.p, r = b.p.roles.find((x) => x.id === id); if (!r) return false;
      if ((usage(b)[id] || 0) >= maxUse(r)) { toast(T(`${r.role} 已經上滿 ${maxUse(r)} 隊`, `${roleName(r.role)} is already in ${maxUse(r)} team(s)`)); return; }
      const open = teams.map((t) => t.map(b.roleOf)).map((t, k) => ({ t, k })).filter(({ t }) => t.includes(null) && !t.some((x) => x && x.id === id));
      const to = open.find(({ t }) => !t.some((x) => x && x.type === r.type)) || open[0];
      if (to) teams[to.k][to.t.indexOf(null)] = id; else teams.push([id, null, null]);
    });
  }
  async function pickRole(t, i) {
    const b = book(), used = usage(b), now = b.roleOf(b.p.teams[t][i]);
    const one = (r) => `<button type="button" class="btn" data-value="${esc(r.id)}" data-n="${esc((r.role + ' ' + lookupRoleEN(r.role)).toLowerCase())}">${avatar(r.role, 'b-av b-s')}<span>${esc(roleName(r.role))}<small class="b-mut" style="display:block">${[code(codeOf(b, r.role)), pctOf(b, r) ? totalText(pctOf(b, r)) : '', used[r.id] ? T(`已用 ${used[r.id]} 隊`, `used ${used[r.id]}`) : ''].filter(Boolean).join('・') || T('沒有紀錄', 'No record')}</small></span></button>`;
    const sorted = (b.guest ? list(b) : b.p.roles.filter((r) => b.own.has(r.role) || r.custom)).sort((x, y) => pctOf(b, y) - pctOf(b, x));
    const box = dialog(T(`T${t + 1} 選角色`, `Choose for T${t + 1}`), `<input class="in" type="search" id="tm-find" placeholder="${T('搜尋角色', 'Search')}" aria-label="${T('搜尋角色', 'Search')}" style="margin-bottom:14px">${now ? `<button type="button" class="btn" data-value="-" style="margin-bottom:6px">${T(`移出 ${now.role}`, `Remove ${roleName(now.role)}`)}</button>` : ''}${Object.entries(TYPE).map(([k, n]) => `<section><h3 style="margin:10px 0 8px">${T(...n)}</h3><div class="opts">${sorted.filter((r) => r.type === k).map(one).join('')}</div></section>`).join('')}`);
    $('#tm-find', box.el).oninput = (e) => { const q = e.target.value.trim().toLowerCase(); box.el.querySelectorAll('[data-n]').forEach((x) => { x.hidden = !x.dataset.n.includes(q); }); };
    const v = await box;
    if (v === '-') mutate((c) => { c.p.teams[t][i] = null; }); else if (v) place(v, t, i);
  }
  function autoTeams() {
    mutate((b) => {
      const { hot } = seasonOf(b.p), pool = new Map(list(b).filter((r) => b.guest || b.own.has(r.role) || extras()[r.role]).map((r) => [r.role, r]));
      const invest = (r) => { const c = codeOf(b, r.role) || { chain: 0, weapon: 0 }; return c.chain * 10 + Math.min(c.weapon, 1) * 15; }; // 沒有配裝分數，用鏈數與專武決定誰先上
      const score = (n) => { const r = pool.get(n), v = b.guest ? invest(r) : pctOf(b, r); return v + (hot.has(n) ? 10 : 0); };
      const count = Math.max(1, b.p.teams.length);
      b.p.teams = GZ_ROSTER.pair({ bench: [...pool.keys()], count, score, type: (n) => pool.get(n).type, limit: (n) => maxUse(pool.get(n)), examples }).map((t) => t.map((n) => (n ? pool.get(n).id : null)));
    });
  }

  /* ---------- 名單文字 ---------- */
  const put = async (text, said) => { try { await navigator.clipboard.writeText(text); toast(said, 'ok'); } catch (e) { dialog(T('請自己複製', 'Copy this'), `<textarea class="in" readonly>${esc(text)}</textarea>`, { cls: 'small' }); } };
  const waitBook = async () => { try { return book_ || await loadBook(); } catch (e) { toast(T('角色資料載入失敗，請再試一次', 'Could not load character data. Try again.'), 'bad'); return null; } };
  const english = (n) => (g_lang !== 'en' ? n : (n.startsWith('漂泊者') && book_.english(n)) || roleName(n)); // 漂泊者的簡稱 Rover (K) 讀不回來，用官方寫法
  async function copyRoster() {
    const R = await waitBook(); if (!R) return;
    const b = book(), more = extras(), has = b.p.roles.filter((r) => (b.guest ? b.guest[r.role] : b.own.has(r.role) || more[r.role])).map((r) => ({ name: r.role, ...codeOf(b, r.role) }));
    const make = (full, four) => R.build(has.filter((r) => four || R.star(r.name) === 5), full ? english : undefined);
    const box = dialog(T('複製角色名單', 'Copy roster'), `<p class="sub">${T('第一碼是共鳴鏈，第二碼是專武幾階（0＝沒有）。可以直接改、補上沒分析過的角色，下次會記住。', 'First digit: Sequence. Second: signature weapon rank (0 = none). Edit it or add missing characters; your changes are remembered.')}</p>
      <textarea class="in tm-text" id="tm-text" spellcheck="false" placeholder="61：緋、卡提&#10;00：折、相、夏" aria-label="${T('名單', 'Roster')}">${esc(make(g_lang === 'en', false))}</textarea><p class="b-bad" id="tm-bad" hidden></p>
      <div class="b-row"><label class="tm-ck"><input type="checkbox" id="tm-full"${g_lang === 'en' ? ' checked' : ''}>${T('寫全名', 'Full names')}</label><label class="tm-ck"><input type="checkbox" id="tm-four">${T('包含四星', 'Include 4★')}</label><span class="b-grow"></span><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button type="button" class="btn pri" data-value="ok">${T('複製', 'Copy')}</button></div>`);
    const text = $('#tm-text', box.el), check = () => { const bad = R.parse(text.value, GZ.read(NICK, null) || {}).unknown, el = $('#tm-bad', box.el); el.hidden = !bad.length; el.textContent = T('看不懂：', 'Not recognized: ') + bad.join('、'); };
    const again = () => { text.value = make($('#tm-full', box.el).checked, $('#tm-four', box.el).checked); check(); };
    text.oninput = check; $('#tm-full', box.el).onchange = again; $('#tm-four', box.el).onchange = again;
    if (await box !== 'ok') return;
    if (!b.guest) { // 記住自己填的：沒分析過的角色整筆記，分析過的只記專武階數
      const next = { ...more };
      for (const r of R.parse(text.value, GZ.read(NICK, null) || {}).roles) { r.name = local(r.name); const old = codeOf(b, r.name); if (!old || old.weapon !== r.weapon || (!b.own.has(r.name) && old.chain !== r.chain)) next[r.name] = { chain: r.chain, weapon: r.weapon }; }
      GZ.write(extraKey(), next); GZ.hooks.refresh();
    }
    await put(text.value.trim(), T('名單已複製，可以貼到聊天室', 'Roster copied'));
  }
  async function pasteRoster() {
    const R = await waitBook(); if (!R) return;
    const chosen = {}, learned = GZ.read(NICK, null) || {}; let roles = [];
    const d = new Date(), box = dialog(T('貼上別人的名單', 'Paste a roster'), `<textarea class="in tm-text" id="tm-text" spellcheck="false" placeholder="61：緋、卡提&#10;31：愛&#10;00：折、相、夏" aria-label="${T('名單', 'Roster')}"></textarea>
      <div id="tm-ask"></div><p class="b-bad" id="tm-bad" hidden></p><div id="tm-read" class="tm-read"></div>
      <label class="tm-name"><span>${T('存成新計畫', 'Save as plan')}</span><input class="in" id="tm-name" maxlength="40" value="${T(`朋友的名單 ${d.getMonth() + 1}/${d.getDate()}`, `Friend's roster ${d.getMonth() + 1}/${d.getDate()}`)}"></label>
      <div class="b-row end"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button type="button" class="btn pri" id="tm-go" data-value="ok" disabled>${T('開始排隊伍', 'Build teams')}</button></div>`);
    const text = $('#tm-text', box.el), nameBox = $('#tm-name', box.el);
    const refresh = () => {
      const plain = R.parse(text.value), now = R.parse(text.value, { ...learned, ...chosen }), who = new Map(now.roles.map((r) => [r.token, r.name])); roles = now.roles.map((r) => ({ ...r, name: local(r.name) }));
      $('#tm-ask', box.el).innerHTML = plain.roles.filter((r) => r.choices.length > 1).map((r) => `<div class="tm-q"><span>${T(`「${r.token}」是哪一位？`, `Who is “${r.token}”?`)}</span>${r.choices.slice(0, 5).map((n) => `<button type="button" class="btn" data-token="${esc(r.token)}" data-name="${esc(n)}" aria-pressed="${who.get(r.token) === n}">${esc(roleName(n))}</button>`).join('')}</div>`).join('');
      const bad = $('#tm-bad', box.el); bad.hidden = !now.unknown.length; bad.textContent = T('看不懂：', 'Not recognized: ') + now.unknown.join('、');
      $('#tm-read', box.el).innerHTML = roles.length ? `<p class="b-mut">${T(`讀到 ${roles.length} 位`, `${roles.length} characters`)}</p><div>${roles.map((r) => `<span class="tm-chip k-${grad_getRoleType(r.name)}"><span class="tm-av">${avatar(r.name)}${badge(r)}</span><b>${esc(roleName(r.name))}</b></span>`).join('')}</div>` : `<p class="b-mut">${T('貼上後，讀到的角色會列在這裡', 'Recognized characters appear here')}</p>`;
      $('#tm-go', box.el).disabled = !roles.length;
    };
    text.oninput = refresh; refresh(); text.focus();
    box.el.addEventListener('click', (e) => { const x = e.target.closest('[data-token]'); if (x) { chosen[GZ_ROSTER.clean(x.dataset.token)] = x.dataset.name; refresh(); } });
    if (await box !== 'ok' || !roles.length) return;
    if (Object.keys(chosen).length) GZ.write(NICK, { ...learned, ...chosen }); // 記住這次的選擇，下次不用再問
    const b = book(), id = 'proj_' + Date.now(), now = new Date().toISOString(), guest = Object.fromEntries(roles.map((r) => [r.name, { chain: r.chain, weapon: r.weapon }]));
    b.st.projects[id] = { id, name: nameBox.value.trim() || T('朋友的名單', "Friend's roster"), seasonId: b.p.seasonId || '', createdAt: now, updatedAt: now, guest, teams: Array.from({ length: Math.max(1, Math.min(12, Math.floor(roles.length / 3))) }, EMPTY), manualScores: [], teamNotes: [], roles: [] };
    b.st.activeId = id; GZ.write(projKey(), b.st); picked = ''; GZ.hooks.refresh();
    toast(T('已開新計畫，自己的隊伍還在，從上面的選單切換', 'New plan created. Switch back from the menu above.'), 'ok');
  }
  async function copyTeams() {
    if (!await waitBook()) return;
    const b = book(), lines = b.p.teams.map((t, i) => { const m = t.map(b.roleOf).filter(Boolean).map((r) => english(r.role)), note = b.p.teamNotes[i]; return m.length ? `T${i + 1}：${m.join('／')}${note ? `（${note}）` : ''}` : ''; }).filter(Boolean);
    if (!lines.length) return toast(T('還沒有排隊伍', 'No teams yet'));
    put([`【${b.p.name}】`, ...lines].join('\n'), T('隊伍已複製，可以貼到聊天室', 'Teams copied'));
  }
  async function teamMenu(t) {
    const b = book(), note = b.p.teamNotes[t] || '', last = b.p.teams.length - 1;
    const box = dialog(`T${t + 1}`, `<label><span class="b-mut">${T('備註', 'Note')}</span><input class="in" id="tm-n" maxlength="80" value="${esc(note)}"></label><div class="b-row" style="margin:14px 0"><button type="button" class="btn" data-value="up"${t ? '' : ' disabled'}>${T('往前移', 'Move up')}</button><button type="button" class="btn" data-value="down"${t < last ? '' : ' disabled'}>${T('往後移', 'Move down')}</button><button type="button" class="btn" data-value="clear">${T('清空隊伍', 'Clear')}</button><button type="button" class="btn danger" data-value="del">${T('刪除這一隊', 'Delete')}</button></div><div class="b-row end"><button type="button" class="btn pri" data-value="ok">${T('完成', 'Done')}</button></div>`, { cls: 'small' });
    const input = $('#tm-n', box.el), v = await box;
    if (!v) return;
    mutate(({ p }) => {
      const notes = Array.from({ length: p.teams.length }, (_, k) => p.teamNotes[k] || ''), to = v === 'up' ? t - 1 : t + 1; notes[t] = input.value.trim();
      if (v === 'clear') p.teams[t] = EMPTY(); else if (v === 'del') { p.teams.splice(t, 1); notes.splice(t, 1); if (Array.isArray(p.manualScores)) p.manualScores.splice(t, 1); }
      else if (v !== 'ok') for (const x of [p.teams, notes]) [x[t], x[to]] = [x[to], x[t]];
      p.teamNotes = notes;
    });
    if (v === 'del') toast(T('已刪除，按「復原」可以拿回來', 'Deleted. Press Undo to restore it.'));
  }

  /* ---------- 雲端 ---------- */
  async function offline(action, query, body) {
    const url = getOfflineApiUrl(), full = body ? url : url + (url.includes('?') ? '&' : '?') + new URLSearchParams({ action, ...query });
    const json = await (await fetch(full, body ? { method: 'POST', body: JSON.stringify({ action, ...body }) } : undefined)).json();
    if (json.result !== 'success') throw new Error(json.error || json.message || 'API error');
    return json.data;
  }
  async function ask(title, value) { const box = dialog(title, `<form method="dialog"><input class="in" id="ask-name" maxlength="40" value="${esc(value)}" aria-label="${esc(title)}"><div class="b-row end" style="margin-top:16px"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button class="btn pri" value="ok">${T('確定', 'OK')}</button></div></form>`, { cls: 'small' }), input = $('#ask-name', box.el); input.select(); return (await box) === 'ok' ? input.value.trim() : ''; }

  const still = (fn) => (x) => { fn(x); return false; }; // 自己更新畫面，不用整頁重畫
  const acts = {
    'tm-slot': still((x) => { const t = +x.dataset.t, i = +x.dataset.i; if (picked) { const id = picked; picked = ''; place(id, t, i); mark(); } else pickRole(t, i); }),
    'tm-out': still((x) => mutate((b) => { b.p.teams[+x.dataset.t][+x.dataset.i] = null; })),
    'tm-role': still((x) => {
      const { id } = x.dataset, now = Date.now();
      if (lastTap[0] === id && now - lastTap[1] < 350) { lastTap = ['', 0]; return quick(id); }
      lastTap = [id, now]; picked = picked === id ? '' : id; mark();
      const top = $('#tm-teams'); if (picked && top.getBoundingClientRect().bottom < 200) top.scrollIntoView({ block: 'end', behavior: 'smooth' }); // 手機：備選在隊伍下面
    }),
    'tm-cancel': still(() => { picked = ''; mark(); }),
    'tm-view': (x) => { view[x.dataset.k] = x.dataset.v; GZ.write(VIEW, { ...view, find: '' }); },
    'tm-all': () => { view.all = !view.all; GZ.write(VIEW, { ...view, find: '' }); },
    'tm-undo': still(() => {
      const b = book(), at = undo.findLastIndex((u) => u[0] === projKey() && u[1] === b.p.id);
      if (at < 0) return toast(T('沒有可以復原的步驟', 'Nothing to undo'));
      [b.p.teams, b.p.teamNotes] = JSON.parse(undo.splice(at, 1)[0][2]); keep(b); paint(b);
    }),
    'tm-menu': still((x) => teamMenu(+x.dataset.t)), 'tm-copy': still(copyRoster), 'tm-paste': still(pasteRoster), 'tm-share': still(copyTeams),
    'team-add': still(() => mutate((b) => { b.p.teams.push(EMPTY()); })),
    async 'team-auto'() { const b = book(); if (!b.guest && !b.own.size && !Object.keys(extras()).length) return toast(T('先載入 UID，或用「貼上名單」', 'Load your UID or paste a roster first'), 'bad'); if (!await waitBook()) return; if (!isEmpty(b.p) && !await confirmBox(T('重新自動編隊？', 'Refill all teams?'), T('目前排好的隊伍會被換掉，之後可以按「復原」。', 'Your current teams are replaced. You can undo this.'), T('重新編隊', 'Refill'))) return; picked = ''; autoTeams(); },
    async 'team-new'() { const name = await ask(T('新計畫', 'New plan'), T(`計畫 ${new Date().getMonth() + 1}/${new Date().getDate()}`, 'Plan')); if (!name) return; const b = book(), id = 'proj_' + Date.now(), now = new Date().toISOString(); b.st.projects[id] = { id, name, seasonId: b.p.seasonId || '', createdAt: now, updatedAt: now, teams: [EMPTY(), EMPTY(), EMPTY()], manualScores: [], teamNotes: [], roles: b.guest ? [] : b.p.roles }; b.st.activeId = id; GZ.write(projKey(), b.st); GZ.hooks.refresh(); },
    async 'team-rename'() { const b = book(), name = await ask(T('改名', 'Rename'), b.p.name); if (name) { b.p.name = name; keep(b); GZ.hooks.refresh(); } },
    async 'team-drop'() { const b = book(); if (!await confirmBox(T(`刪除「${b.p.name}」？`, `Delete “${b.p.name}”?`), T('只刪除這台裝置上的計畫；存過雲端的可以再載回來。', 'Removes it from this device only. Cloud copies can be loaded again.'), T('刪除', 'Delete'), true)) return; delete b.st.projects[b.p.id]; GZ.write(projKey(), b.st); GZ.hooks.refresh(); },
    async 'team-pull'() {
      const uid = GZ.uid(); if (!uid) return toast(T('先載入 UID', 'Load your UID first'), 'bad');
      try { const got = await offline('offlineList', { role: 'matrix_project', uid }), b = book(); let n = 0; for (const x of got || []) { if (!x.id || !x.payload || !Array.isArray(x.payload.teams)) continue; const mine = b.st.projects[x.id]; if (!mine || Date.parse(x.payload.updatedAt || x.updatedAt || 0) > Date.parse(mine.updatedAt || 0)) { b.st.projects[x.id] = { ...x.payload, id: x.id, name: String(x.payload.name || x.id) }; n++; } } GZ.write(projKey(), b.st); GZ.hooks.refresh(); toast(n ? T(`載入 ${n} 份計畫`, `${n} plans loaded`) : T('雲端沒有更新的計畫', 'Nothing newer in the cloud'), 'ok'); } catch (e) { toast(T('載入失敗：', 'Load failed: ') + e.message, 'bad'); }
    },
    async 'team-push'() {
      const uid = GZ.uid(), b = book(), { p, roleOf } = b; if (!uid) return toast(T('先載入 UID', 'Load your UID first'), 'bad');
      const rich = p.teams.map((t) => t.map((s) => { const r = roleOf(s); return r ? { id: r.id, role: r.role, name: r.role, score: r.score || 0, chainCount: r.chainCount || 0, type: r.type || '' } : null; }));
      const meta = { name: p.name, seasonId: p.seasonId || '', createdAt: p.createdAt || p.updatedAt, updatedAt: p.updatedAt }, body = { id: p.id, uid, role: 'matrix_project', source: 'web_matrix', payload: { id: p.id, ...meta, ...(p.guest ? { guest: p.guest } : {}), teams: rich, manualScores: p.manualScores || [], teamNotes: p.teamNotes || [], teamBuffs: p.teamBuffs || [], roles: p.roles }, meta };
      try { try { await offline('offlineUpdate', null, body); } catch (e) { await offline('offlineCreate', null, body); } b.st.syncStatus = 'synced'; GZ.write(projKey(), b.st); toast(T('已存到雲端', 'Saved to cloud'), 'ok'); } catch (e) { toast(T('存到雲端失敗，這台裝置上的還在：', 'Cloud save failed, local copy kept: ') + e.message, 'bad'); }
    },
  };
  function change({ id, value }) {
    if (id === 'tm-plan') { const b = book(); b.st.activeId = value; picked = ''; GZ.write(projKey(), b.st); }
    else if (id === 'tm-season') { const b = book(); b.p.seasonId = value; keep(b); }
    else return null;
    return true;
  }

  /* 搜尋、鍵盤、拖曳：監聽掛在整頁，畫面重畫也不用重掛 */
  addEventListener('input', (e) => { if (e.target.id === 'tm-q' && !e.isComposing) { view.find = e.target.value; paint(); } });
  addEventListener('compositionend', (e) => { if (e.target.id === 'tm-q') { view.find = e.target.value; paint(); } });
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && picked && !document.querySelector('dialog[open]')) { picked = ''; mark(); }
    if ((e.key === 'Enter' || e.key === ' ') && e.target.classList && e.target.classList.contains('tm-slot')) { e.preventDefault(); e.target.click(); }
  });
  let drag = null;
  const near = (e, q) => e.target.closest && e.target.closest(q), clear = () => document.querySelectorAll('.tm .drop').forEach((x) => x.classList.remove('drop'));
  addEventListener('dragstart', (e) => { const s = near(e, '.tm-slot[draggable], .tm .tm-chip'); if (!s) return; drag = s.dataset.id ? { id: s.dataset.id } : { t: +s.dataset.t, i: +s.dataset.i }; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', s.title || ''); });
  addEventListener('dragover', (e) => { if (!drag) return; const s = near(e, '.tm-slot') || (drag.id ? null : near(e, '#tm-roles')); clear(); if (s) { e.preventDefault(); s.classList.add('drop'); } });
  addEventListener('drop', (e) => {
    if (!drag) return; const s = near(e, '.tm-slot'), from = drag; clear(); drag = null;
    if (s) { e.preventDefault(); const t = +s.dataset.t, i = +s.dataset.i; picked = ''; if (from.id) place(from.id, t, i); else mutate((b) => exchange(b, from.t, from.i, t, i)); }
    else if (!from.id && near(e, '#tm-roles')) { e.preventDefault(); mutate((b) => { b.p.teams[from.t][from.i] = null; }); }
  });
  addEventListener('dragend', () => { drag = null; clear(); });

  GZ.teams = { page, change, acts, book, codeOf, loadBook, ready: () => book_, picks: () => { const b = book(); return b.p.teams.map((t) => t.map((s) => { const r = b.roleOf(s); return r ? r.role : null; })).filter((t) => t.some(Boolean)); } };
})();

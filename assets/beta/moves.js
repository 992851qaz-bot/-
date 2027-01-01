/* 排軸：自己的、共享的、好友的。格式與規則和電腦版 core/rotation.py、伺服器 GameZH_sync/src/moves.js 相同，要改就一起改。
   - 沒登入：存在這台裝置。登入授權碼：和電腦版同一份，每一筆以時間比較新的為準。
   - 角色一律用電腦版的寫法存（漂泊者光、陸·赫斯），畫面上才換成網站的寫法。
   - 技能圖示由伺服器代查攻略站（攻略站不讓網頁直接連），圖片本身直接向攻略站載入。
   - 別人給的內容一律經過 clean() 重建才使用。gzbeta_ 開頭：不進備份檔。 */
(function () {
  'use strict';
  const { T, ui, friends: F } = GZ;
  const { esc, $, icon, roleName, avatar, toast, dialog, confirmBox } = ui;
  const { webRole } = F._;
  /* 和電腦版配隊、連招相同的寫法：漂泊者光、秧秧玄翎、陸·赫斯（好友卡片另有寫法，不可混用） */
  const appRole = (n) => { const w = webRole(n) || n; return /^漂泊者|^秧秧/.test(w) ? w : F._.appRole(w); };
  const MOST = 240, SOFT = 'AZJDW', EDIT = 'AZERQFJDW', CODE = /GZR[-－]?([A-HJ-NP-Z2-9]{4})[-－]?([A-HJ-NP-Z2-9]{4})(?![A-Z0-9])/;
  const ACTS = { A: ['普攻', 'Basic', '左鍵', 'LMB'], Z: ['重擊', 'Heavy', '按住左鍵', 'Hold LMB'], E: ['技能', 'Skill', 'E', 'E'], R: ['解放', 'Liberation', 'R', 'R'], Q: ['聲骸', 'Echo', 'Q', 'Q'], F: ['破諧', 'Break', 'F', 'F'], J: ['跳躍', 'Jump', '空白鍵', 'Space'], D: ['閃避', 'Dodge', '右鍵', 'RMB'], W: ['等待', 'Wait', '停幾秒', 'Pause'] };
  const WORDS = { 普攻: 'A', 平A: 'A', 重擊: 'Z', 技能: 'E', 共鳴技能: 'E', 解放: 'R', 大招: 'R', 共鳴解放: 'R', 聲骸: 'Q', 跳: 'J', 跳躍: 'J', 閃: 'D', 閃避: 'D', 破諧: 'F', 等: 'W', 等待: 'W' };
  const sec = () => Math.floor(Date.now() / 1000), newId = () => 'r_' + [...crypto.getRandomValues(new Uint8Array(5))].map((b) => b.toString(16).padStart(2, '0')).join('');
  const act = (a) => T(ACTS[a][0], ACTS[a][1]), draw = () => GZ.hooks.refresh();
  const tidy = (v, most) => [...String(v == null ? '' : v).replace(/[\p{C}\p{Zl}\p{Zp}]/gu, '').trim()].slice(0, most).join('');
  const show = (name) => (name ? roleName(webRole(name) || name) : ''), face = (name, cls = 'b-av') => (name ? avatar(webRole(name) || name, cls) : `<span class="${cls} noimg">＋</span>`);
  const showCode = (c) => `GZR-${c.slice(0, 4)}-${c.slice(4)}`, codeIn = (text) => { const m = CODE.exec(String(text || '').toUpperCase()); return m ? m[1] + m[2] : ''; };
  const teamKey = (team) => { const n = team.filter(Boolean); return n.length === 3 && new Set(n).size === 3 ? [...n].sort().join('/') : ''; };

  /* ---------- 資料 ---------- */
  /* 一步的時間：sec 離上一步幾秒；buff { name, sec, leave 下場才開始算, gone 接到的人下場就沒了 } */
  function timing(s) {
    const out = {}, num = (v, low, high) => typeof v === 'number' && v >= low && v <= high, b = s.buff && typeof s.buff === 'object' ? s.buff : {}, name = tidy(String(b.name || '').replace(/[()（）[\]@]/g, ''), 8);
    if (num(s.sec, 0, 60)) out.sec = Math.round(s.sec * 10) / 10;
    if (name && num(b.sec, 0.5, 120)) out.buff = { name, sec: Math.round(b.sec * 10) / 10, ...(b.leave ? { leave: 1 } : {}), ...(b.gone ? { gone: 1 } : {}) };
    return out;
  }
  const buffText = (b) => [T(`${b.name} ${b.sec} 秒`, `${b.name} ${b.sec}s`), b.leave ? T('下場起算', 'starts on swap-out') : '', b.gone ? T('換人就沒', 'lost on next swap') : ''].filter(Boolean).join(T('・', ', '));
  /* 照標準秒數：一輪多久、每個 buff 蓋到哪一步。規則同電腦版 core/rotation_clock.py 的 cover() */
  function cover(x) {
    const S = x.steps, line = [...S.keys(), ...[...S.keys()].slice(x.loop)], out = [];
    S.forEach((s, i) => {
      const b = s.buff; if (!b) return; let at = i; if (b.leave) while (at + 1 < S.length && S[at + 1].who === s.who && at + 1 !== x.loop) at++;
      let used = 0, last = at, whole = false, known = true, taker = null;
      for (const n of line.slice(at + 1)) {
        if (n === i) { whole = s.sec != null && used + s.sec <= b.sec + 1e-6; break; }
        const o = S[n]; if (taker == null) taker = b.leave ? o.who : s.who; if (b.gone && o.who !== taker) break;
        if (o.sec == null) { known = false; break; } if (used + o.sec > b.sec + 1e-6) break; used += o.sec; last = n;
      }
      out.push({ i, b, last, whole, spare: known ? Math.round((b.sec - used) * 10) / 10 : null });
    }); return out;
  }
  function axis(x) {
    const rest = x.steps.slice(1), out = []; if (rest.length && rest.every((s) => s.sec != null)) { const n = Math.round(rest.reduce((a, s) => a + s.sec, 0) * 10) / 10; if (n) out.push(T(`一輪 ${n} 秒`, `${n}s per rotation`)); }
    for (const c of cover(x)) out.push(c.spare == null ? buffText(c.b) : c.whole ? T(`${c.b.name}整輪不斷`, `${c.b.name}: always up`) : c.last === c.i ? T(`${c.b.name}蓋不到下一步`, `${c.b.name}: ends before the next step`) : T(`${c.b.name}蓋到第 ${c.last + 1} 步，剩 ${c.spare} 秒`, `${c.b.name}: covers to step ${c.last + 1}, ${c.spare}s spare`));
    return out.length ? `<p class="mv-axis" data-raw>${out.map((t) => `<span>${esc(t)}</span>`).join('')}</p>` : '';
  }
  function clean(raw) {
    const team = [0, 1, 2].map((i) => { const n = tidy((raw.team || [])[i], 12); return n ? appRole(n) : null; }), steps = [];
    for (const s of (Array.isArray(raw.steps) ? raw.steps : []).slice(0, MOST)) if (s && typeof s.act === 'string' && s.act.length === 1 && EDIT.includes(s.act) && [0, 1, 2].includes(s.who)) steps.push({ who: s.who, act: s.act, n: Number.isInteger(s.n) ? Math.min(20, Math.max(1, s.n)) : 1, note: tidy(String(s.note || '').replace(/[()（）]/g, ''), 12), ...timing(s) });
    return { id: /^[\w-]{3,40}$/.test(raw.id) ? raw.id : newId(), name: tidy(raw.name, 20) || T('我的連招', 'My rotation'), team, steps, loop: Number.isInteger(raw.loop) && raw.loop > 0 && raw.loop < steps.length ? raw.loop : 0, source: tidy(raw.source, 100), t: Number.isInteger(raw.t) && raw.t > 0 ? raw.t : 1 };
  }
  const KEY = (uid) => 'gzbeta_moves_' + (uid || 'guest'), owner = () => (F.pass() || {}).uid || '';
  const lapsed = () => !F.pass() && !!(GZ.read('gzbeta_pass', null) || {}).uid; // 登入過、只是到期了（14 天）：清單會先看不到，重新登入就回來
  const blank = () => ({ items: [], gone: {}, shared: {}, teams: [] });
  function book() {
    const key = KEY(owner()), had = GZ.read(key, null) || {}, b = { ...blank(), ...had, items: (Array.isArray(had.items) ? had.items : []).map(clean) };
    if (owner()) { const guest = GZ.read(KEY(''), null); if (guest && guest.items && guest.items.length) { for (const x of guest.items) if (!b.items.some((y) => y.id === x.id)) b.items.push(clean(x)); if (GZ.write(key, b)) localStorage.removeItem(KEY('')); } } // 登入前排的跟著進帳號
    return b;
  }
  const keep = (b) => { if (!GZ.write(KEY(owner()), b)) toast(T('瀏覽器儲存空間已滿，沒有存起來', 'Browser storage is full'), 'bad'); };
  function put(item) { const b = book(), x = { ...clean(item), t: sec() }, at = b.items.findIndex((y) => y.id === x.id); if (at >= 0 && JSON.stringify({ ...b.items[at], t: 0 }) === JSON.stringify({ ...x, t: 0 })) return b.items[at]; if (at < 0) b.items.push(x); else b.items[at] = x; delete b.gone[x.id]; keep(b); return x; }
  function drop(id) { const b = book(); b.items = b.items.filter((x) => x.id !== id); b.gone[id] = sec(); keep(b); }

  /* ---------- 連線 ---------- */
  const SAY = { need_pass: ['請先登入授權碼', 'Enter an authorization code first'], account_limit: ['今天用太多次了，明天再試', 'Daily limit reached'], slow_down: ['太頻繁了，請過一分鐘再試', 'Too many requests, try again in a minute'], too_many: ['數量到上限了，先刪掉用不到的', 'Limit reached, delete some first'], borrowed: ['這份是從別的平台匯入的，不能當成自己的上傳', 'Imported from another platform, so it cannot be shared as yours'], need_team: ['三位角色都選好才能分享', 'Pick all three characters first'], too_short: ['至少要三個動作才能分享', 'Add at least three actions first'], not_found: ['找不到這份排軸，可能已經被刪掉了', 'This rotation no longer exists'], no_such_path: ['共享排軸還沒開放', 'Not available yet'] };
  async function call(method, path, data) {
    const { status, body } = await F.http(method, path, data === undefined ? {} : { data: JSON.stringify(data) }).catch((e) => { throw e.status ? e : new F.FriendError(T('連不上共享排軸，請檢查網路再試', 'Cannot reach shared rotations, check your connection')); });
    if (status === 200) return body;
    if (body.error === 'need_pass' && F.pass()) F.lock();
    const say = SAY[body.error]; throw new F.FriendError(say ? T(...say) : T(`共享排軸忙碌中，請稍後再試（${status}）`, `Service busy, try again later (${status})`), status);
  }
  let syncing = null;
  /* 和電腦版互通：規則同 rotation_cloud.sync */
  function sync() {
    if (!F.pass()) return Promise.resolve(false);
    return (syncing = syncing || (async () => {
      const remote = new Map(((await call('GET', '/v1/moves')).items || []).filter((r) => r && typeof r.id === 'string' && Number.isInteger(r.t)).map((r) => [r.id, r])), b = book(), before = JSON.stringify(b), send = [];
      b.teams = [...remote.values()].filter((r) => r.kind === 'team' && r.data && Array.isArray(r.data.teams)).map((r) => ({ name: tidy(r.data.name, 30), teams: r.data.teams.slice(0, 40).map((t) => [0, 1, 2].map((i) => tidy((Array.isArray(t) ? t : [])[i], 12) || null)) }));
      b.shared = Object.fromEntries([...remote.values()].filter((r) => /^[A-HJ-NP-Z2-9]{8}$/.test(r.code)).map((r) => [r.id, { ...(b.shared || {})[r.id], code: r.code, open: r.open !== 0 }]));
      for (const r of remote.values()) {
        const mine = Math.max((b.items.find((x) => x.id === r.id) || { t: 0 }).t, b.gone[r.id] || 0); if (r.kind !== 'rotation' || r.t <= mine) continue;
        b.items = b.items.filter((x) => x.id !== r.id); if (r.data) { b.items.push(clean({ ...r.data, id: r.id, t: r.t })); delete b.gone[r.id]; } else b.gone[r.id] = r.t;
      }
      for (const x of b.items) if (x.t > (remote.get(x.id) || { t: 0 }).t) send.push({ id: x.id, kind: 'rotation', t: x.t, data: { name: x.name, team: x.team, steps: x.steps, loop: x.loop, source: x.source } });
      for (const [id, t] of Object.entries(b.gone)) { const r = remote.get(id); if (r && r.data && t > r.t) send.push({ id, kind: 'rotation', t, data: null }); }
      if (JSON.stringify(b) !== before) { const now = book(); for (const x of now.items) { const old = b.items.find((y) => y.id === x.id); if (!old && !b.gone[x.id]) b.items.push(x); else if (old && x.t > old.t) Object.assign(old, x); } keep(b); draw(); } // 互通期間改的不蓋掉
      for (let i = 0; i < send.length; i += 30) await call('PUT', '/v1/moves', send.slice(i, i + 30));
      return true;
    })().finally(() => { syncing = null; }));
  }
  let later = 0; const soon = () => { clearTimeout(later); later = setTimeout(() => sync().catch(() => {}), 1500); };

  /* ---------- 技能圖示 ---------- */
  const ICONS = 'gzbeta_skillicons', wanted = new Set(); let asking = 0;
  const safe = (u) => (typeof u === 'string' && /^https:\/\/guide-res\.aki-game\.net\/[\w\-./%]+$/.test(u) ? u : '');
  function iconOf(name, a) {
    if (!name) return '';
    const all = GZ.read(ICONS, {}) || {}, hit = all[name];
    if (!hit || Date.now() / 1000 - hit.at > 14 * 86400) { wanted.add(name); clearTimeout(asking); asking = setTimeout(askIcons, 150); }
    return hit ? safe(hit[a]) : '';
  }
  async function askIcons() {
    const names = [...wanted].slice(0, 3); names.forEach((n) => wanted.delete(n)); if (!names.length) return;
    let got = {}; try { got = await call('GET', '/v1/skills?names=' + encodeURIComponent(names.join('/'))); } catch (e) { return; }
    const all = GZ.read(ICONS, {}) || {}; for (const n of names) all[n] = { ...(got[n] || {}), at: got[n] ? sec() : sec() - 13 * 86400 }; // 查不到的明天再問
    GZ.write(ICONS, all); draw(); if (wanted.size) asking = setTimeout(askIcons, 150);
  }

  /* ---------- 文字格式（和電腦版互貼） ---------- */
  function toText(x) {
    const lines = [`【連招】${x.name}`, '隊伍：' + x.team.map((n) => n || '空').join('／')]; if (x.source) lines.push('來源：' + x.source);
    let last = null; x.steps.forEach((s, i) => {
      if (x.loop && i === x.loop) { lines.push('循環：'); last = null; }
      if (s.who !== last) { lines.push(`${x.team[s.who] || s.who + 1}：`); last = s.who; }
      const at = lines.length - 1; lines[at] += (lines[at].endsWith('：') ? '' : ' ') + s.act + (s.n > 1 ? s.n : '') + (s.note ? `(${s.note})` : '') + (s.buff ? `[${s.buff.name} ${s.buff.sec}${s.buff.leave ? ' 下場起算' : ''}${s.buff.gone ? ' 換人就沒' : ''}]` : '') + (s.sec != null ? '@' + s.sec : '');
    }); return lines.join('\n');
  }
  const findRole = (text) => { const w = webRole(String(text).trim()); if (w) return appRole(w); const q = String(text).trim().toLowerCase(), hit = ui.roleList().filter((r) => r.toLowerCase().includes(q) || roleName(r).toLowerCase() === q); return q && hit.length === 1 ? appRole(hit[0]) : tidy(text, 12); };
  function fromText(text) {
    const x = { ...clean({}), id: newId() }; let team = null, loop = 0;
    for (const raw of String(text || '').split(/\r?\n/)) {
      const line = raw.trim(); if (!line) continue;
      if (line.startsWith('【')) { x.name = tidy(line.split('】').slice(1).join('】'), 20) || x.name; continue; }
      const at = line.replace(':', '：').indexOf('：'); if (at < 0) continue;
      const head = line.slice(0, at).trim(), body = line.slice(at + 1).replace(/(@\s*[\d.]+)\s*(\[[^\]]*\])/g, '$2$1');
      if (head === '隊伍') { team = body.split(/[／/、,，]/).map((n) => n.trim()); x.team = [0, 1, 2].map((i) => (!team[i] || team[i] === '空' ? null : findRole(team[i]))); continue; }
      if (head === '來源') { x.source = tidy(body, 100); continue; }
      if (head === '循環') { loop = x.steps.length; continue; }
      if (!team) throw new Error(T('少了「隊伍：」那一行', 'The “隊伍：” line is missing'));
      let who = x.team.indexOf(findRole(head)); if (who < 0 && /^[123]$/.test(head)) who = head - 1;
      if (who < 0) throw new Error(T(`「${head}」不在隊伍裡`, `“${head}” is not in the team`));
      for (const m of body.matchAll(/([A-Za-z]|[一-鿿]+A?)\s*[x×*]?\s*(\d*)\s*(?:[(（]([^)）]*)[)）])?\s*(?:\[([^\]]*)\])?\s*(?:@\s*(\d+(?:\.\d+)?))?/g)) { const a = /^[A-Za-z]$/.test(m[1]) ? m[1].toUpperCase() : WORDS[m[1]]; if (!a || !EDIT.includes(a)) throw new Error(T(`看不懂「${m[1]}」這個動作`, `Unknown action “${m[1]}”`)); const g = m[4] ? /^(.*?)\s*(\d+(?:\.\d+)?)\s*秒?\s*(.*)$/.exec(m[4].trim()) : null; if (m[4] && !(g && g[1])) throw new Error(T(`「[${m[4]}]」要寫成 [名稱 秒數]`, `Write “[${m[4]}]” as [name seconds]`)); x.steps.push({ who, act: a, n: +m[2] || 1, note: m[3] || '', ...timing({ sec: m[5] ? +m[5] : undefined, buff: g ? { name: g[1], sec: +g[2], leave: g[3].includes('下場起算'), gone: g[3].includes('換人就沒') } : undefined }) }); }
    }
    if (!x.steps.length) throw new Error(T('沒有讀到任何動作', 'No actions found'));
    return clean({ ...x, loop });
  }
  /* 快速輸入：2eqr1a3z ＝ 換 2 號位、技能聲骸解放、換 1 號位、普攻三下、重擊 */
  function quick(text, who) {
    const steps = [];
    for (const m of String(text).toUpperCase().matchAll(/([AZJDW])(\d{0,2})|([ERQF])|([123])/g)) { if (m[4]) who = m[4] - 1; else steps.push({ who, act: m[1] || m[3], n: Math.min(20, +m[2] || 1), note: '' }); }
    return { steps, who };
  }

  /* ---------- 畫面 ---------- */
  const st = { tab: '', q: '', team: null, rows: null, more: false, page: 0, asked: 0, say: '', edit: null, sel: -1, who: 0, undo: [], woke: false };
  /* 玩家還沒選過分頁時：沒登入或自己還沒有排軸就先看共享的；互通抓到自己的就換過去，之後固定不再跳 */
  const tabNow = () => st.tab || (F.pass() && book().items.length ? (st.tab = 'mine') : 'board');
  const faces = (team) => `<span class="mv-faces">${team.map((n) => face(n)).join('')}</span>`;
  const btn = (name, zh, en, cls = '', more = '') => `<button type="button" class="btn ${cls}" data-act="${name}"${more}>${T(zh, en)}</button>`;
  function page(id, query) {
    if (!st.woke) { st.woke = true; sync().catch(() => {}); }
    if (query.code && codeIn('GZR' + query.code)) { const c = codeIn('GZR' + query.code); history.replaceState(null, '', '#/moves'); setTimeout(() => open(c), 0); }
    if (query.team) { const team = query.team.split('/').map((n) => (n ? appRole(n) : null)); history.replaceState(null, '', '#/moves'); setTimeout(() => forTeam(team), 0); }
    if (st.edit) return editor();
    const now = tabNow(), tab = (k, zh, en) => `<button type="button" data-act="mv-tab" data-k="${k}" aria-pressed="${now === k}">${T(zh, en)}</button>`;
    return `<div class="mv"><div class="head"><h1>${T('排軸', 'Rotations')}</h1>${btn('mv-new', '排一套新的', 'New rotation', 'pri')}${btn('mv-paste', '貼上文字或分享碼', 'Paste text or code')}</div>
      <div class="seg2 mv-tabs" role="group" aria-label="${T('來源', 'Source')}">${tab('mine', '我的', 'Mine')}${tab('board', '共享排軸', 'Shared')}${tab('friends', '好友', 'Friends')}</div>
      ${now === 'mine' ? mine() : now === 'friends' ? pals() : board()}</div>`;
  }
  const line = (x, more, end) => `<li class="mv-row">${faces(x.team)}<div><b data-raw>${esc(x.name)}</b><p class="b-mut" data-raw>${more}</p></div>${end}</li>`;
  const sharedText = (s) => (s ? `　${s.open ? T('已公開', 'Public') : T('只有分享碼', 'Code only')} ${showCode(s.code)}` : '');
  function mine() {
    const b = book(), rows = [...b.items].sort((x, y) => y.t - x.t);
    const login = F.pass() ? '' : `<p class="b-chip">${lapsed() ? T('登入到期了，重新輸入授權碼，你的排軸就會回來', 'Your sign-in expired. Enter a code again to get your rotations back') : T('登入授權碼，就能和電腦版用同一份，也能分享給大家', 'Enter an authorization code to share the same list with the Windows app')} <button type="button" class="mv-link" data-act="mv-login">${T('登入', 'Log in')}</button></p>`;
    return `${login}<ul class="list mv-list">${rows.map((x) => line(x, `${T(`${x.steps.length} 步`, `${x.steps.length} steps`)}${sharedText(b.shared[x.id])}${x.source ? '　' + esc(x.source) : ''}`, `<div class="b-row"><button type="button" class="btn" data-act="mv-edit" data-id="${esc(x.id)}">${T('編輯', 'Edit')}</button><button type="button" class="ib" data-act="mv-share" data-id="${esc(x.id)}" aria-label="${T('分享', 'Share')}" title="${T('分享', 'Share')}">${icon('out')}</button><button type="button" class="ib" data-act="mv-drop" data-id="${esc(x.id)}" aria-label="${T('刪除', 'Delete')}" title="${T('刪除', 'Delete')}">${icon('trash')}</button></div>`)).join('') || `<li class="empty">${T('還沒有排軸。從下面的隊伍開始，或到「共享排軸」找一套來改。', 'Nothing here yet. Start from a team below or pick a shared one.')}</li>`}</ul>${teams(b)}`;
  }
  /* 我的隊伍：電腦版配隊頁的（登入後互通）與這個網頁編隊的 */
  function teams(b) {
    const web = GZ.teams.picks().map((t) => t.map((n) => (n ? appRole(n) : null))), groups = [...b.teams.map((p) => [T(`電腦版：${p.name}`, `Windows app: ${p.name}`), p.teams]), [T('網頁編隊', 'Web teams'), web]].filter(([, list]) => list.some((t) => t.some(Boolean)));
    const one = (t) => { const have = b.items.find((x) => teamKey(t) && teamKey(x.team) === teamKey(t)); return `<button type="button" class="mv-team" data-act="mv-team" data-team="${esc(t.map((n) => n || '').join('/'))}">${faces(t)}<span>${have ? T('打開排軸', 'Open') : T('開始排', 'Create')}</span></button>`; };
    return groups.length ? `<section class="gap"><h2>${T('我的隊伍', 'My teams')}</h2>${groups.map(([n, list]) => `<h3 class="b-mut" data-raw>${esc(n)}</h3><div class="mv-teams">${list.filter((t) => t.some(Boolean)).map(one).join('')}</div>`).join('')}</section>` : '';
  }
  const teamChip = () => (st.team ? `<button type="button" class="b-chip" data-act="mv-team-off">${T('只看 ', 'Team: ')}${esc(st.team.map(show).join('、'))}${icon('close')}</button>` : '');
  function board() {
    if (!st.rows && !st.asked) load(0);
    const rows = st.rows || [];
    return `<div class="mv-find"><input class="in" type="search" id="mv-q" value="${esc(st.q)}" placeholder="${T('搜尋角色、標題、作者或分享碼', 'Character, title, author or code')}" aria-label="${T('搜尋', 'Search')}">${teamChip()}</div>
      <ul class="list mv-list">${rows.map((x) => line(x, `${esc(x.author)}　${T(`${x.uses} 人用過`, `${x.uses} used`)}　${T(`${x.steps} 步`, `${x.steps} steps`)}`, `<button type="button" class="btn" data-act="mv-see" data-code="${x.code}">${T('看內容', 'View')}</button>`)).join('') || `<li class="empty">${esc(st.say) || T('讀取中…', 'Loading…')}</li>`}</ul>${st.more ? `<p>${btn('mv-more', '載入更多', 'Load more')}</p>` : ''}`;
  }
  function pals() {
    if (!F.pass()) return `<p class="empty">${T('登入授權碼、加了好友後，這裡會列出好友分享的排軸。', 'Log in and add friends to see their rotations.')}<br>${btn('mv-login', '登入授權碼', 'Log in', 'pri')}</p>`;
    const rows = F.state().list.flatMap((f) => ((f.card || {}).moves || []).map((m) => ({ ...m, author: F.nameOf(f) })));
    return `<ul class="list mv-list">${rows.map((x) => line(x, esc(x.author), `<button type="button" class="btn" data-act="mv-see" data-code="${x.code}">${T('看內容', 'View')}</button>`)).join('') || `<li class="empty">${T('好友還沒有分享排軸。自己分享過的，好友也會在這裡看到。', 'No rotations from friends yet. Yours appear on their list once shared.')}</li>`}</ul>`;
  }
  async function load(page) {
    const mark = ++st.asked, q = new URLSearchParams({ page, sort: 'hot' }), words = st.q.trim().split(/\s+/).filter(Boolean), roles = [], rest = [];
    for (const w of words) { const r = webRole(w) || ui.roleList().find((x) => roleName(x).toLowerCase() === w.toLowerCase()); (r ? roles : rest).push(r ? appRole(r) : w); }
    if (st.team) q.set('team', st.team.join('/')); if (roles.length) q.set('role', roles.slice(0, 3).join('/')); if (rest.length) q.set('q', rest.join(' ').slice(0, 20));
    if (!page) { st.rows = null; st.say = ''; }
    try {
      const got = await call('GET', '/v1/board?' + q); if (mark !== st.asked) return;
      const rows = (got.rows || []).filter((r) => /^[A-HJ-NP-Z2-9]{8}$/.test(r.code) && Array.isArray(r.team)).map((r) => ({ code: r.code, name: tidy(r.name, 20), author: tidy(r.author, 12), team: [0, 1, 2].map((i) => tidy(r.team[i], 12) || null), uses: +r.uses || 0, steps: +r.steps || 0 }));
      st.rows = page ? [...(st.rows || []), ...rows] : rows; st.more = !!got.more; st.page = page; st.say = st.q || st.team ? T('找不到，換個條件試試', 'No matches') : T('還沒有人分享，當第一個吧', 'Nothing shared yet');
    } catch (e) { if (mark !== st.asked) return; st.rows = st.rows || []; st.more = false; st.say = e.message; }
    draw();
  }

  /* 一串動作：依角色分段 */
  function track(x, live) {
    const out = [], spans = cover(x).slice(0, 4), inside = (c, i) => (c.last >= c.i ? i >= c.i && i <= c.last : i >= c.i || (i >= x.loop && i <= c.last)); let last = null;
    x.steps.forEach((s, i) => {
      const loop = i && i === x.loop;
      if (s.who !== last || loop) { if (out.length) out.push('</div></li>'); out.push(`<li${loop ? ' class="loop"' : ''}>${loop ? `<em>${T('從這裡開始循環', 'Loops from here')}</em>` : ''}<span class="mv-who">${face(x.team[s.who], 'b-av b-s')}<small>${esc(show(x.team[s.who])) || s.who + 1}</small></span><div>`); last = s.who; }
      const url = iconOf(x.team[s.who], s.act), text = s.act === 'F' ? `${act('F')} F${s.note ? `（${s.note}）` : ''}` : s.note || act(s.act), n = s.n > 1 ? `<b>${s.act === 'W' ? T(`${s.n} 秒`, `${s.n}s`) : '×' + s.n}</b>` : '', tag = live ? 'button type="button"' : 'span';
      out.push(`<${tag} class="mv-step a-${s.act}${live && i === st.sel ? ' on' : ''}"${live ? ` data-act="mv-sel" data-i="${i}" draggable="true"` : ''} title="${esc(act(s.act))}"><i>${url ? `<img src="${esc(url)}" alt="" loading="lazy" decoding="async">` : s.act === 'F' ? 'F' : esc(act(s.act))}${n}</i><small data-raw>${esc(text)}</small>${s.buff ? `<small class="mv-buff" data-raw>${esc(s.buff.name)} ${s.buff.sec}${T('秒', 's')}</small>` : ''}${spans.length ? `<u>${spans.map((c, k) => `<s class="k${k}${inside(c, i) ? ' on' : ''}"></s>`).join('')}</u>` : ''}</${live ? 'button' : 'span'}>`);
    });
    if (out.length) out.push('</div></li>');
    return `<ol class="mv-track">${out.join('') || `<li class="empty">${T('點上面的動作依序加進來，或直接打字', 'Tap actions above, or type them')}</li>`}</ol>`;
  }
  function editor() {
    const x = st.edit, s = x.steps[st.sel], shared = book().shared[x.id];
    return `<div class="mv mv-ed"><div class="head"><button type="button" class="ib" data-act="mv-back" aria-label="${T('回到清單', 'Back')}">${icon('back')}</button><input class="in mv-name" id="mv-name" maxlength="20" value="${esc(x.name)}" aria-label="${T('名稱', 'Name')}">${btn('mv-undo', '復原', 'Undo', '', st.undo.length ? '' : ' disabled')}${btn('mv-share', '分享', 'Share', '', ` data-id="${esc(x.id)}"`)}${btn('mv-save', '儲存', 'Save', 'pri')}</div>
      ${x.source ? `<p class="b-mut" data-raw>${T('來源：', 'Source: ')}${esc(x.source)}</p>` : ''}${shared ? `<p class="b-mut">${T('分享碼 ', 'Code ')}${showCode(shared.code)}${T('，改完要再按一次「分享」大家才看得到新的', '. Share again after editing to update it')}</p>` : ''}
      <div class="mv-slots">${x.team.map((n, i) => `<div class="mv-slot${st.who === i ? ' on' : ''}"><button type="button" data-act="mv-who" data-i="${i}" aria-pressed="${st.who === i}">${face(n)}<span><b>${esc(show(n)) || T('選角色', 'Choose')}</b><small>${T(`${i + 1} 號位`, `Slot ${i + 1}`)}</small></span></button><button type="button" class="ib" data-act="mv-role" data-i="${i}" aria-label="${T(`換第 ${i + 1} 位`, `Change slot ${i + 1}`)}">${icon('edit')}</button></div>`).join('')}</div>
      <div class="mv-pad">${[...EDIT].map((a) => { const url = iconOf(x.team[st.who], a); return `<button type="button" data-act="mv-add" data-a="${a}" title="${T(ACTS[a][2], ACTS[a][3])}"><i>${url ? `<img src="${esc(url)}" alt="">` : a}</i><small>${esc(act(a))}</small></button>`; }).join('')}
        <form data-form="mv-quick"><label class="sr" for="mv-fast">${T('快速輸入', 'Quick input')}</label><input class="in" id="mv-fast" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="${T('打字更快：2eqr1a3z', 'Type: 2eqr1a3z')}" title="${T('1、2、3 換人；A 普攻、Z 重擊、E 技能、R 解放、Q 聲骸、F 破諧、J 跳、D 閃、W 等待，後面加數字是次數', '1 2 3 switch; A Z E R Q F J D W, digits set the count')}"><button class="btn">${T('加入', 'Add')}</button></form></div>
      ${s ? `<div class="mv-tool" role="group" aria-label="${T('選取的動作', 'Selected action')}"><b>${esc(show(x.team[s.who]))} ${esc(act(s.act))}</b>${SOFT.includes(s.act) ? `<span class="mv-n"><button type="button" class="ib" data-act="mv-n" data-d="-1" aria-label="${T('少一下', 'Less')}">−</button>${s.n}<button type="button" class="ib" data-act="mv-n" data-d="1" aria-label="${T('多一下', 'More')}">＋</button></span>` : ''}<input class="in" id="mv-note" maxlength="12" value="${esc(s.note)}" placeholder="${T('備註', 'Note')}" aria-label="${T('備註', 'Note')}"><label class="mv-sec">${T('離上一步', 'After')}<input class="in" id="mv-sec" type="number" inputmode="decimal" min="0" max="60" step="0.1" value="${s.sec ?? ''}">${T('秒', 's')}</label><button type="button" class="btn" data-act="mv-buff">${s.buff ? esc(buffText(s.buff)) : T('標上 buff', 'Add buff')}</button><button type="button" class="ib" data-act="mv-move" data-d="-1" aria-label="${T('往前移', 'Move earlier')}">${icon('back')}</button><button type="button" class="ib" data-act="mv-move" data-d="1" aria-label="${T('往後移', 'Move later')}">${icon('next')}</button>${st.sel ? `<button type="button" class="btn" data-act="mv-loop">${x.loop === st.sel ? T('整套都循環', 'Loop everything') : T('從這裡循環', 'Loop from here')}</button>` : ''}<button type="button" class="ib" data-act="mv-del" aria-label="${T('刪除', 'Delete')}">${icon('trash')}</button></div>` : ''}
      ${axis(x)}${track(x, true)}<p class="b-mut">${T('點一個動作可以改次數、備註、順序；電腦上也能直接拖曳。換人會自動補上，不用自己加。', 'Tap an action to edit it, or drag on desktop. Switches are added automatically.')}</p></div>`;
  }

  /* ---------- 動作 ---------- */
  const start = (x) => { st.edit = clean(x); st.sel = -1; st.undo = []; st.who = Math.max(0, st.edit.team.findIndex(Boolean)); if (location.hash.split('?')[0] !== '#/moves') location.hash = '#/moves'; draw(); };
  const dirty = () => { const old = st.edit && book().items.find((x) => x.id === st.edit.id); return st.edit && st.edit.steps.length && (!old || JSON.stringify({ ...old, t: 0 }) !== JSON.stringify({ ...st.edit, t: 0 })); };
  function change(work) { const before = JSON.stringify(st.edit); if (work(st.edit) === false) return; if (JSON.stringify(st.edit) !== before) { st.undo.push(before); st.undo = st.undo.slice(-60); } draw(); }
  function forTeam(team) {
    const have = book().items.filter((x) => teamKey(team) && teamKey(x.team) === teamKey(team)).sort((a, b) => b.t - a.t)[0];
    if (have) return start(have);
    start({ team, name: team.filter(Boolean).map(show).join('／'), steps: [] });
  }
  function save(silent) { if (!st.edit.steps.length) { toast(T('還沒有加動作', 'Add some actions first')); return null; } st.edit = put(st.edit); st.tab = 'mine'; soon(); if (!silent) toast(F.pass() ? T('已儲存，電腦版也會更新', 'Saved and synced') : T('已存在這台裝置', 'Saved on this device'), 'ok'); draw(); return st.edit; }
  const copy = async (text, said) => { try { await Promise.race([navigator.clipboard.writeText(text), new Promise((_, no) => setTimeout(() => no(new Error('timeout')), 4000))]); toast(said, 'ok'); } catch (e) { dialog(T('請自己複製', 'Copy this'), `<textarea class="in" readonly>${esc(text)}</textarea>`, { cls: 'small' }); } };
  const linkOf = (code) => `${new URL('echo.html', location.href).href}#/moves?code=${code}`;
  /* 攻略圖：圖片服務用分享碼畫，和電腦版、DC 機器人是同一張 */
  const ART = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ? 'http://127.0.0.1:8801' : 'https://gamezh-art.992851qaz.workers.dev';
  async function poster(code, name) {
    const file = `${tidy(name, 20).replace(/[\\/:*?"<>|]/g, '_') || 'rotation'}_${showCode(code)}.png`; let blob = null, url = '';
    await dialog(T('攻略圖', 'Guide image'), `<div class="mv-poster"><p class="empty" role="status">${T('畫圖中…', 'Drawing…')}</p></div><p class="b-mut">${T('圖上有分享碼，朋友在電腦版、網頁版或 DC 機器人輸入就能打開。', 'The image carries the share code for the Windows app, website and Discord bot.')}</p><div class="b-row end"><button type="button" class="btn" data-do="again" hidden>${T('再試一次', 'Try again')}</button><button type="button" class="btn" data-do="send" hidden>${T('傳給朋友', 'Send')}</button><button type="button" class="btn" data-do="copy" disabled>${T('複製圖片', 'Copy image')}</button><button type="button" class="btn pri" data-do="save" disabled>${T('下載圖片', 'Download')}</button></div>`, { onOpen: (el) => {
      const box = el.querySelector('.mv-poster'), b = (k) => el.querySelector(`[data-do=${k}]`);
      const load = async () => {
        b('again').hidden = true; box.innerHTML = `<p class="empty" role="status">${T('畫圖中…', 'Drawing…')}</p>`;
        try {
          const r = await fetch(`${ART}/r/${showCode(code)}${T('', '-en')}.png?t=${sec()}`, { signal: AbortSignal.timeout ? AbortSignal.timeout(45000) : undefined }); if (!r.ok) throw new Error(String(r.status)); const got = await r.blob(); if (got.type !== 'image/png') throw new Error('type'); if (!el.isConnected) return;
          blob = got; url = URL.createObjectURL(blob); const img = new Image(); img.alt = T(`${name}的攻略圖`, `${name} guide`); img.src = url; box.replaceChildren(img); b('copy').disabled = b('save').disabled = false; b('send').hidden = !(navigator.canShare && navigator.canShare({ files: [new File([blob], file, { type: 'image/png' })] }));
        } catch (e) { if (!el.isConnected) return; box.innerHTML = `<p class="empty" role="alert">${e.message === '429' ? T('太頻繁了，請過一分鐘再試', 'Too many requests, wait a minute') : e.message === '404' ? T('找不到這份排軸', 'Rotation not found') : T('攻略圖還沒畫好，請稍後再試', 'Not ready yet, try again later')}</p>`; b('again').hidden = false; }
      };
      b('again').addEventListener('click', load);
      b('save').addEventListener('click', () => { const a = document.createElement('a'); a.href = url; a.download = file; a.click(); });
      b('copy').addEventListener('click', async () => { try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]); toast(T('已複製，可以直接貼上', 'Copied'), 'ok'); } catch (e) { toast(T('這個瀏覽器不能複製圖片，請改用下載', 'Copy is not supported here, use Download'), 'bad'); } });
      b('send').addEventListener('click', () => navigator.share({ files: [new File([blob], file, { type: 'image/png' })] }).catch(() => {}));
      load();
    } });
    if (url) URL.revokeObjectURL(url);
  }
  async function open(code) {
    let got; try { got = await call('GET', '/v1/board/' + code); } catch (e) { return toast(e.message, 'bad'); }
    const own = !!got.mine, x = clean({ ...got.item, id: newId(), source: own ? got.item.source : `共享排軸／${tidy(got.author, 12) || '匿名'}／${showCode(code)}` });
    const v = await dialog(x.name, `<div class="mv">${faces(x.team)}<p class="b-mut" data-raw>${esc(tidy(got.author, 12))}　${showCode(code)}</p>${axis(x)}${track(x)}</div><div class="b-row end">${own ? `<button type="button" class="btn danger" data-value="off">${T('取消分享', 'Stop sharing')}</button>` : `<button type="button" class="btn" data-value="bad">${T('檢舉', 'Report')}</button>`}<button type="button" class="btn" data-value="link">${T('複製連結', 'Copy link')}</button><button type="button" class="btn" data-value="pic">${T('攻略圖', 'Guide image')}</button><button type="button" class="btn pri" data-value="use">${T('存到我的排軸', 'Save to mine')}</button></div>`);
    if (v === 'use') { const saved = put(x); st.tab = 'mine'; call('POST', `/v1/board/${code}/use`, {}).catch(() => {}); soon(); start(saved); toast(T('已存到我的排軸，可以直接改', 'Saved, edit it as you like'), 'ok'); }
    else if (v === 'pic') poster(code, x.name);
    else if (v === 'link') copy(linkOf(code), T('已複製連結', 'Link copied'));
    else if (v === 'bad') { if (await login() && await confirmBox(T('檢舉這份排軸？', 'Report this rotation?'), T('名稱不當、廣告或亂填的內容才需要檢舉。', 'For offensive names, ads or junk.'), T('檢舉', 'Report'), true)) call('POST', `/v1/board/${code}/report`, {}).then(() => toast(T('已送出，謝謝', 'Sent, thank you'), 'ok'), (e) => toast(e.message, 'bad')); }
    else if (v === 'off' && await confirmBox(T('取消分享？', 'Stop sharing?'), T('分享碼會失效，你自己的那份還在。', 'The code stops working. Your own copy stays.'), T('取消分享', 'Stop'), true)) { try { await call('DELETE', '/v1/board/' + code); toast(T('已取消分享', 'Stopped'), 'ok'); st.rows = null; st.asked = 0; sync().catch(() => {}); draw(); } catch (e) { toast(e.message, 'bad'); } }
  }
  /* 沒登入就先問授權碼；回傳登入了沒有 */
  async function login(why, need) {
    if (F.pass() && (!need || F.pass()[need])) return true;
    if (!F.supported()) { toast(T('這個瀏覽器太舊，請先更新', 'Please update your browser'), 'bad'); return false; }
    let ok = false;
    await dialog(T('登入授權碼', 'Log in'), `<p>${why || T('登入後，排軸和電腦版是同一份，也能分享給大家。', 'Your rotations stay in sync with the Windows app and can be shared.')}</p><form class="fr-start"><label class="fld"><span>${T('授權碼', 'Authorization code')}</span><input class="in" autofocus maxlength="200" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="AUTH-XXXX-XXXX-XXXX"></label><p class="b-bad" role="alert"></p><p class="b-mut">${T('在 <a href="https://discord.gg/WWewHKwMwa" target="_blank" rel="noopener">GAMEZH Discord</a> 輸入 <b>/授權碼</b> 就能拿到。', 'Send <b>/授權碼</b> in the <a href="https://discord.gg/WWewHKwMwa" target="_blank" rel="noopener">GAMEZH Discord</a> to get one.')}</p><div class="b-row end"><button class="btn pri">${T('登入', 'Log in')}</button></div></form>`, { cls: 'small', onOpen: (el) => el.querySelector('form').addEventListener('submit', async (e) => {
      e.preventDefault(); const go = el.querySelector('.btn.pri'), say = el.querySelector('[role=alert]'); if (go.disabled) return; go.disabled = true; say.textContent = '';
      try { await F.unlock(el.querySelector('input').value); ok = true; el.close('ok'); } catch (err) { say.textContent = err.message; go.disabled = false; }
    }) });
    if (ok) { sync().catch(() => {}); F.sync().catch(() => {}); draw(); }
    return ok;
  }
  /* 不能上傳的原因，和伺服器的規則相同；先說清楚，不用等上傳才被退回 */
  const problem = (x) => (x.source && !x.source.startsWith('共享排軸') ? T(...SAY.borrowed) : x.team.filter(Boolean).length < 3 ? T(...SAY.need_team) : new Set(x.team).size < 3 ? T('同一位角色選了兩次，換掉一位才能分享', 'A character is picked twice, change one first') : x.steps.length < 3 ? T(...SAY.too_short) : '');
  const EXPIRED = () => T('登入到期了，重新輸入授權碼就能繼續，排軸都還在。', 'Your sign-in expired. Enter a code again to continue, your rotations are safe.');
  /* 上傳：一直看得到進度；失敗說原因，可以再試或改用複製文字。回傳分享碼，沒成功是空的 */
  async function upload(x, author, listed) {
    for (;;) {
      let code = '', err = null, job = null;
      const v = await dialog(T('分享排軸', 'Share rotation'), `<p role="status">${T('上傳中，請稍等…', 'Uploading, please wait…')}</p>`, { cls: 'small', onOpen: (el) => { job = call('POST', '/v1/board', { item: x, author, open: listed ? 1 : 0 }).then((r) => { code = r.code; el.close('ok'); }, (e) => { err = e; if (e.status === 401) return el.close('login'); const box = el.querySelector('.dlg-body'); if (box) box.innerHTML = `<p role="alert">${esc(e.message)}</p><div class="b-row end"><button type="button" class="btn" data-value="text">${T('複製文字', 'Copy as text')}</button><button type="button" class="btn pri" data-value="again" autofocus>${T('再試一次', 'Try again')}</button></div>`; }); } });
      const early = !code && !err; if (early) toast(T('還在上傳，好了會告訴你', 'Still uploading, we will let you know')); await job;
      if (code) return code;
      if (v === 'again') continue;
      if (v === 'text') { copy(toText(x), T('已複製', 'Copied')); return ''; }
      if (err.status === 401) { if (await login(EXPIRED())) continue; toast(T('還沒有登入，排軸沒有上傳', 'Not signed in, nothing was uploaded'), 'bad'); return ''; }
      if (early) toast(err.message, 'bad');
      return '';
    }
  }
  let sharing = false;
  async function share(id) {
    if (sharing) return toast(T('正在處理上一次的分享，請稍等', 'Still working on the last share'));
    sharing = true; try { await shareOne(id); } catch (e) { toast(e.message || T('分享沒有成功，請再試一次', 'Sharing failed, try again'), 'bad'); } finally { sharing = false; }
  }
  async function shareOne(id) {
    const find = () => (st.edit && st.edit.id === id ? st.edit : book().items.find((y) => y.id === id));
    if (!find() && lapsed() && !await login(EXPIRED())) return toast(T('還沒有登入，這份排軸要登入後才能分享', 'Sign in to share this rotation'), 'bad');
    if (!find()) { draw(); return toast(T('清單剛更新過，請再按一次分享', 'The list just changed, press Share again'), 'bad'); }
    const editing = st.edit && st.edit.id === id, why = problem(find()), one = (v, a, b) => `<button type="button" class="modec" data-value="${v}"><b>${a}</b><span>${b}</span></button>`, text = one('text', T('複製文字', 'Copy as text'), T('貼到聊天室，電腦版和網頁都讀得到，不用登入', 'Works in the Windows app and here, no sign-in needed'));
    if (editing && !find().steps.length) return toast(T('還沒有加動作，先加幾個再分享', 'Add some actions before sharing'), 'bad');
    const x = editing ? save(true) : find(), s = book().shared[id];
    const v = await dialog(T('分享排軸', 'Share rotation'), why ? `<p role="alert">${why}</p><div class="modes one">${text}${x.source && !x.source.startsWith('共享排軸') ? '' : one('fix', editing ? T('回去補齊', 'Go back and fix') : T('打開來補齊', 'Open and fix'), T('補好後再按一次分享', 'Then press Share again'))}</div>`
      : `<div class="modes one">${one('pic', T('做成攻略圖', 'Make a guide image'), s ? T('附上分享碼，直接貼到社群', 'Includes the share code') : T('會先產生分享碼，不會公開列出', 'Creates a share code first, not listed publicly'))}${s ? one('code', T('複製連結', 'Copy link'), T(`朋友點開就能看，分享碼 ${showCode(s.code)}`, `Friends can open it. Code ${showCode(s.code)}`)) : ''}${text}${one('open', s && s.open ? T('更新到共享排軸', 'Update the shared copy') : T('上傳到共享排軸', 'Publish'), T('大家都搜尋得到，電腦版可以直接套用', 'Anyone can find it and use it in the Windows app'))}${one('only', T('只產生分享碼', 'Code only'), T('不會列出來，拿到分享碼的人才看得到', 'Hidden from the list'))}</div>`);
    if (v === 'fix') { if (!editing) start(x); return; }
    if (v === 'text') return copy(toText(x), T('已複製', 'Copied'));
    if (v === 'code') return copy(linkOf(s.code), T('已複製連結', 'Link copied'));
    if (v === 'pic' && s && s.t === x.t) return poster(s.code, x.name); // 沒改過就不用再上傳
    if (!['open', 'only', 'pic'].includes(v)) return;
    if (!await login(lapsed() ? EXPIRED() : '')) return toast(T('還沒有登入，排軸沒有上傳。複製文字不用登入', 'Not signed in, nothing was uploaded. Copying as text works without it'), 'bad');
    const listed = v === 'open' || (v === 'pic' && !!s && s.open); let author = v === 'pic' && s ? GZ.read('gzbeta_moves_by', '') || F.state().me.name || '' : null; if (author == null) await dialog(T('署名', 'Sign as'), `<form class="fr-start"><label class="fld"><span>${T('大家看得到，最多 12 字', 'Visible to everyone, up to 12 characters')}</span><input class="in" autofocus maxlength="12" value="${esc(GZ.read('gzbeta_moves_by', '') || F.state().me.name || '')}"></label><div class="b-row end"><button class="btn pri">${T('分享', 'Share')}</button></div></form>`, { cls: 'small', onOpen: (el) => el.querySelector('form').addEventListener('submit', (e) => { e.preventDefault(); author = el.querySelector('input').value.trim(); el.close('ok'); }) });
    if (author == null) return; GZ.write('gzbeta_moves_by', JSON.stringify(author));
    const code = await upload(x, author, listed); if (!code) return;
    const b = book(); b.shared[id] = { code, open: listed, t: x.t }; keep(b); st.rows = null; st.asked = 0; draw(); soon(); if (v === 'pic') return poster(code, x.name); await copy(linkOf(code), T('分享好了，連結已複製', 'Shared, link copied'));
  }
  async function paste() {
    let got = null;
    await dialog(T('貼上文字或分享碼', 'Paste text or a code'), `<form class="fr-start"><textarea class="in tm-text" autofocus aria-label="${T('內容', 'Content')}" placeholder="GZR-XXXX-XXXX\n\n隊伍：緋雪／洛瑟菈／千咲\n洛瑟菈：Q E R\n緋雪：E A3 Z R"></textarea><p class="b-bad" role="alert"></p><div class="b-row end"><button class="btn pri">${T('讀取', 'Read')}</button></div></form>`, { onOpen: (el) => el.querySelector('form').addEventListener('submit', (e) => { e.preventDefault(); const text = el.querySelector('textarea').value; try { got = codeIn(text) ? { code: codeIn(text) } : fromText(text); el.close('ok'); } catch (err) { el.querySelector('[role=alert]').textContent = err.message; } }) });
    if (got) got.code ? open(got.code) : start(got);
  }
  async function role(i) { const v = await GZ.pick.role({ title: T(`第 ${i + 1} 號位選角色`, `Slot ${i + 1}`) }); if (!v) return; const name = appRole(v); change((x) => { const at = x.team.indexOf(name); if (at >= 0 && at !== i) { [x.team[at], x.team[i]] = [x.team[i], name]; x.steps.forEach((s) => { s.who = s.who === at ? i : s.who === i ? at : s.who; }); } else x.team[i] = name; st.who = i; }); }
  function insert(list) { change((x) => { if (x.steps.length + list.length > MOST) { toast(T(`一套最多 ${MOST} 步`, `Up to ${MOST} steps`)); return false; } const at = st.sel < 0 ? x.steps.length : st.sel + 1, prev = x.steps[at - 1]; if (list.length === 1 && list[0].act === 'A' && prev && prev.act === 'A' && prev.who === list[0].who && prev.n < 20) { prev.n++; return; } x.steps.splice(at, 0, ...list); if (x.loop && at <= x.loop) x.loop += list.length; if (st.sel >= 0) st.sel = at + list.length - 1; }); }
  function move(from, to) { change((x) => { if (to < 0 || to >= x.steps.length || from === to) return false; const who = x.steps[to].who, [s] = x.steps.splice(from, 1); s.who = who; x.steps.splice(to, 0, s); st.sel = to; }); }
  async function buff() {
    const s = st.edit.steps[st.sel], h = s.buff || {}; let got;
    await dialog(T('這一步的 buff', 'Buff from this step'), `<form class="fr-start"><label class="fld"><span>${T('名稱，最多 8 字', 'Name, up to 8 characters')}</span><input class="in" name="n" autofocus maxlength="8" value="${esc(h.name || '')}" required></label><label class="fld"><span>${T('持續幾秒', 'Seconds')}</span><input class="in" name="s" type="number" inputmode="decimal" min="0.5" max="120" step="0.1" value="${h.sec || 15}" required></label><label class="mv-ck"><input type="checkbox" name="l"${h.leave ? ' checked' : ''}> ${T('這位下場時才開始算（延奏）', 'Starts when this character leaves (Outro)')}</label><label class="mv-ck"><input type="checkbox" name="g"${h.gone ? ' checked' : ''}> ${T('接到的人換下場就沒了', 'Lost when the receiver swaps out')}</label><p class="b-mut">${T('電腦版戰鬥中會倒數，快斷時閃爍。', 'The Windows app counts it down and flashes before it ends.')}</p><div class="b-row end">${s.buff ? `<button type="button" class="btn danger" data-do="off">${T('拿掉', 'Remove')}</button>` : ''}<button class="btn pri">${T('確定', 'OK')}</button></div></form>`, { cls: 'small', onOpen: (el) => { const f = el.querySelector('form'); f.addEventListener('submit', (e) => { e.preventDefault(); got = timing({ buff: { name: f.n.value, sec: +f.s.value, leave: f.l.checked, gone: f.g.checked } }).buff; if (got) el.close('ok'); }); const off = el.querySelector('[data-do=off]'); if (off) off.addEventListener('click', () => { got = null; el.close('ok'); }); } });
    if (got !== undefined) change((x) => { if (got) x.steps[st.sel].buff = got; else delete x.steps[st.sel].buff; });
  }
  const acts = {
    'mv-tab': (b) => { st.tab = b.dataset.k; if (st.tab === 'friends' && F.pass()) F.pull().then(draw).catch(() => {}); },
    'mv-new': () => { start({ team: [], steps: [] }); return false; }, 'mv-paste': () => { paste(); return false; }, 'mv-login': () => { login(); return false; },
    'mv-edit': (b) => { const x = book().items.find((y) => y.id === b.dataset.id); if (x) start(x); return false; },
    'mv-drop': (b) => { const x = book().items.find((y) => y.id === b.dataset.id), s = book().shared[b.dataset.id]; if (x) confirmBox(T(`刪除「${x.name}」？`, `Delete “${x.name}”?`), s ? T('電腦版的也會一起刪掉。已經分享出去的那份還在，要一起拿掉請先取消分享。', 'Also removed from the Windows app. The shared copy stays until you stop sharing.') : T('電腦版的也會一起刪掉。', 'Also removed from the Windows app.'), T('刪除', 'Delete'), true).then((yes) => { if (yes) { drop(x.id); soon(); draw(); } }); return false; },
    'mv-share': (b) => { share(b.dataset.id); return false; }, 'mv-see': (b) => { st.tab = tabNow(); open(b.dataset.code); return false; }, 'mv-more': () => { st.tab = 'board'; load(st.page + 1); return false; },
    'mv-team': (b) => { forTeam(b.dataset.team.split('/').map((n) => n || null)); return false; }, 'mv-team-off': () => { st.team = null; load(0); },
    'mv-back': () => { (dirty() ? dialog(T('還沒有儲存', 'Unsaved changes'), `<p>${T('要先存起來嗎？', 'Save before leaving?')}</p><div class="b-row end"><button type="button" class="btn" data-value="no">${T('不存', 'Discard')}</button><button type="button" class="btn pri" data-value="yes">${T('儲存', 'Save')}</button></div>`, { cls: 'small' }) : Promise.resolve('no')).then((v) => { if (!v) return; if (v === 'yes') save(); st.edit = null; draw(); }); return false; },
    'mv-save': () => { save(); return false; }, 'mv-undo': () => { const old = st.undo.pop(); if (old) { st.edit = JSON.parse(old); st.sel = Math.min(st.sel, st.edit.steps.length - 1); } },
    'mv-who': (b) => { const i = +b.dataset.i; if (st.who === i || !st.edit.team[i]) { st.who = i; if (!st.edit.team[i]) { role(i); return false; } } st.who = i; }, 'mv-role': (b) => { role(+b.dataset.i); return false; },
    'mv-add': (b) => { if (!st.edit.team[st.who]) { role(st.who); return false; } insert([{ who: st.who, act: b.dataset.a, n: 1, note: '' }]); return false; },
    'mv-sel': (b) => { const i = +b.dataset.i; st.sel = st.sel === i ? -1 : i; st.who = st.edit.steps[i].who; },
    'mv-n': (b) => { change((x) => { const s = x.steps[st.sel]; s.n = Math.min(20, Math.max(1, s.n + +b.dataset.d)); }); return false; }, 'mv-move': (b) => { move(st.sel, st.sel + +b.dataset.d); return false; },
    'mv-buff': () => { buff(); return false; },
    'mv-loop': () => { change((x) => { x.loop = x.loop === st.sel ? 0 : st.sel; }); return false; },
    'mv-del': () => { change((x) => { x.steps.splice(st.sel, 1); if (x.loop && (st.sel < x.loop || x.loop >= x.steps.length)) x.loop = Math.max(0, Math.min(x.loop - 1, x.steps.length - 1)); st.sel = Math.min(st.sel, x.steps.length - 1); }); return false; },
    'mv-app': () => { fromApp(); return false; },
  };
  let typing = 0;
  addEventListener('input', (e) => { if (e.isComposing) return; if (e.target.id === 'mv-q') { st.q = e.target.value; st.tab = 'board'; clearTimeout(typing); typing = setTimeout(() => { const c = codeIn(st.q); if (c) { st.q = ''; load(0); open(c); } else load(0); }, 350); } else if (e.target.id === 'mv-name' && st.edit) st.edit.name = tidy(e.target.value, 20) || T('我的連招', 'My rotation'); });
  addEventListener('compositionend', (e) => { if (e.target.id === 'mv-q') { st.q = e.target.value; st.tab = 'board'; load(0); } else if (e.target.id === 'mv-name' && st.edit) st.edit.name = tidy(e.target.value, 20); });
  addEventListener('change', (e) => { if (e.target.id === 'mv-sec' && st.edit && st.edit.steps[st.sel]) { const v = e.target.value; change((x) => { const s = x.steps[st.sel], t = v === '' ? {} : timing({ sec: +v }); if (t.sec == null) delete s.sec; else s.sec = t.sec; }); return; } if (e.target.id === 'mv-note' && st.edit && st.edit.steps[st.sel]) change((x) => { x.steps[st.sel].note = tidy(e.target.value.replace(/[()（）]/g, ''), 12); }); });
  addEventListener('submit', (e) => { if (e.target.dataset.form !== 'mv-quick') return; e.preventDefault(); const el = $('#mv-fast'), got = quick(el.value, st.who); if (!got.steps.length) return toast(T('看不懂，例如 2eqr1a3z', 'Try 2eqr1a3z')); el.value = ''; st.who = got.who; insert(got.steps); });
  let drag = -1; const near = (e) => e.target.closest && e.target.closest('.mv-step[draggable]'), clear = () => document.querySelectorAll('.mv-step.drop').forEach((x) => x.classList.remove('drop'));
  addEventListener('dragstart', (e) => { const s = near(e); if (s) { drag = +s.dataset.i; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', ''); } });
  addEventListener('dragover', (e) => { if (drag < 0) return; const s = near(e); clear(); if (s) { e.preventDefault(); s.classList.add('drop'); } });
  addEventListener('drop', (e) => { if (drag < 0) return; const s = near(e), from = drag; drag = -1; clear(); if (s) { e.preventDefault(); move(from, +s.dataset.i); } });
  addEventListener('dragend', () => { drag = -1; clear(); });
  addEventListener('beforeunload', (e) => { if (dirty()) e.preventDefault(); });

  /* ---------- 載入電腦、手機互通的角色 ---------- */
  async function fromApp() {
    if (F.pass() && !F.pass().view) F.lock(); // 以前登入的沒有讀取互通資料的憑證，重新輸入一次授權碼
    if (!await login(T('登入後，會把電腦版、手機版螢幕辨識存下來的角色載入到這裡。只會讀取，不會改到 App 的資料。', 'Loads the characters your Windows and Android apps saved. Read only.'))) return;
    if (!F.pass().view) return toast(T('這組授權碼沒有綁定 Discord 帳號，沒有互通資料可以讀', 'This code has no synced data'), 'bad');
    toast(T('正在載入…', 'Loading…'));
    try { const n = await F.fromApps(); if (n) { GZ.write('gzbeta_uid', JSON.stringify(F.pass().uid)); location.hash = '#/'; } toast(n ? T(`已載入 ${n} 位角色`, `Loaded ${n} characters`) : T('還沒有互通資料。先在電腦版或手機版登入同一組授權碼，按一次互通。', 'No synced data yet. Sync once in the Windows or Android app first.'), n ? 'ok' : ''); draw(); } catch (e) { toast(e.message, 'bad'); }
  }
  /* 分享過的，放進好友卡片（格式同 rotation_cloud.for_friends）；沒分享過就不帶 */
  const shared = () => { const b = book(); return b.items.filter((x) => b.shared[x.id]).slice(0, 30).map((x) => ({ code: b.shared[x.id].code, name: x.name, team: x.team.map((n) => n || '') })); };
  GZ.moves = { page, acts, login, sync, shared, _: { clean, toText, fromText, quick, book, put, drop, codeIn, teamKey } };
})();

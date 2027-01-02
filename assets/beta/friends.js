/* 好友（資料與連線）：和手機版 Friends.kt、電腦版 friends.py 同一套格式與規則，要改就三邊一起改。畫面在 friends-page.js。
   - 要先用授權碼解鎖：伺服器驗證後發 14 天的通行證，沒有通行證的網頁請求一律不收。授權碼用完就丟，不存在瀏覽器裡。
   - 內容在瀏覽器裡先用好友碼算出的金鑰加密（AES-256-GCM），伺服器看不到；改寫要用只存在這裡的 write。
   - 只分享授權碼本人 UID 的角色，不能拿別人的 UID 來分享。
   - 名單和手機、電腦共用（sync）：以 UID 對應，授權碼刷新也是同一份。三邊各寫自己那份、互相只讀，合併規則（meet）三邊相同：
     新的加上、刪除以時間為準（gone）、我自己的分享設定留比較新的（me.t）。
   - App 也在分享時（s.apps），配裝由 App 上傳，網頁只補新好友那一格，不會拿網頁的舊配裝蓋掉 App 的。
   - 收到的內容是別人給的，一律重新檢查過才存（clean），畫面上再跳脫一次。
   gzbeta_ 開頭：不進備份檔，還原舊備份時也不會被蓋掉。 */
(function () {
  'use strict';
  const { T, read, write, ui } = GZ;
  const KEY = 'gzbeta_friends', PASS = 'gzbeta_pass', DAY = 86400;
  const URL_ = /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ? 'http://127.0.0.1:8799' : 'https://gamezh-sync.gamezh-sync.workers.dev';
  const MOST = 30, PULL = 600, FRESH = 60, PUSH = 300, ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const CODE = /GZ(?:-[A-HJ-NP-Z2-9]{4}){4}(?![A-Z0-9])/;
  const STATS = ['生命', '攻擊', '防禦', '共鳴效率', '暴擊', '暴擊傷害'], FLAT = ['攻擊', '生命', '防禦'];
  const enc = new TextEncoder(), sec = () => Math.floor(Date.now() / 1000);
  class FriendError extends Error { constructor(message, status = 0) { super(message); this.status = status; } }
  const oops = (zh, en, status) => new FriendError(T(zh, en), status);

  /* ---- 存檔 ---- */
  let S = null;
  function state() {
    if (!S) { const v = read(KEY, {}); S = { me: {}, list: [], guests: [], inbox: [], old: [], gone: {}, pulled: 0, ...(v && typeof v === 'object' ? v : {}) };
      for (const x of [...S.list, ...S.guests]) x.t = x.t || sec(); if (S.me.code && !S.me.t) S.me.t = sec(); } // 還沒有互通時存的
    return S;
  }
  const save = () => { if (!write(KEY, state())) throw oops('瀏覽器儲存空間已滿，好友資料沒有存起來', 'Browser storage is full'); };
  addEventListener('storage', (e) => { if (e.key === KEY || e.key === PASS) { S = null; GZ.hooks.refresh && GZ.hooks.refresh(); } }); // 另一個分頁改過
  const tidy = (v) => [...String(v || '').replace(/[\p{C}\p{Zl}\p{Zp}]/gu, '')].join('').trim().split('').slice(0, 12).join('');
  const hex = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, '0')).join('');
  const random = (n) => crypto.getRandomValues(new Uint8Array(n));

  /* ---- 授權 ---- */
  function pass() { const p = read(PASS, null); return p && p.pass && p.exp > sec() ? p : null; }
  const had = () => !!read(PASS, null);
  const lock = () => { const p = read(PASS, null); if (p) write(PASS, { uid: p.uid, exp: 0 }); };
  async function unlock(code) {
    if (!/[A-Z0-9]{4}/i.test(code || '')) throw oops('請貼上授權碼，格式是 AUTH-XXXX-XXXX-XXXX', 'Paste your code: AUTH-XXXX-XXXX-XXXX');
    const { status, body } = await http('POST', '/v1/web/login', { data: JSON.stringify({ code }) });
    if (status !== 200) {
      const say = { bad_code: ['授權碼格式不對，應該是 AUTH-XXXX-XXXX-XXXX', 'The code should look like AUTH-XXXX-XXXX-XXXX'], too_many_tries: ['今天試太多次了，明天再試', 'Too many attempts today'], auth_offline: ['授權伺服器沒有回應，請稍後再試', 'The authorization server did not respond'],
        no_uid: ['這組授權碼沒有綁定遊戲 UID，不能用好友功能', 'This code is not linked to a game UID'], not_ready: ['網頁版好友還沒開放', 'Friends on the web is not open yet'] }[body.error];
      throw new FriendError(say ? T(...say) : body.error === 'refused' ? body.message || T('授權碼無效或已過期', 'Invalid or expired code') : busy(status), status);
    }
    const before = read(PASS, null);
    if (before && before.uid && before.uid !== body.uid && (state().me.code || state().list.length)) { S = { me: {}, list: [], guests: [], inbox: [], old: [], gone: {}, pulled: 0 }; write(KEY + '_' + before.uid, read(KEY, {})); }
    const kept = read(KEY + '_' + body.uid, null); // 換回之前用過的帳號：名單還在
    if (kept && !state().me.code) { S = null; write(KEY, kept); localStorage.removeItem(KEY + '_' + body.uid); }
    write(PASS, { pass: body.pass, uid: body.uid, exp: body.exp, ...(body.view && /^[0-9a-f]{64}\.[0-9a-f]{64}$/.test(body.view.at) && /^[0-9a-f]{64}$/.test(body.view.key) ? { view: { at: body.view.at, key: body.view.key } } : {}), ...(/^\d{9}\.[0-9a-f]{64}$/.test(body.me) ? { me: body.me } : {}) }); save();
    return body.uid;
  }

  /* ---- 連線 ---- */
  const busy = (status) => (status === 429 ? T('太頻繁了，請過一分鐘再試', 'Too many requests, try again in a minute') : T('好友服務忙碌中，請過一分鐘再試', 'The friend service is busy, try again in a minute'));
  async function http(method, path, { data, who, view, me } = {}) {
    const p = pass(), stop = new AbortController(), timer = setTimeout(() => stop.abort(), 25e3);
    try {
      const r = await fetch(URL_ + path, { method, body: data, signal: stop.signal, headers: { ...(data ? { 'content-type': 'text/plain' } : {}), ...(p ? { 'x-pass': p.pass } : {}), ...(who ? { authorization: 'Bearer ' + who } : {}), ...(view ? { 'x-view': view } : {}), ...(me ? { 'x-me': me } : {}) } });
      return { status: r.status, body: (await r.json().catch(() => null)) || {} };
    } catch (e) { throw oops('連不上好友服務，請檢查網路再試', 'Could not reach the friend service'); } finally { clearTimeout(timer); }
  }
  async function call(method, path, opts) {
    const { status, body } = await http(method, path, opts);
    if (status === 200) return body;
    if (body.error === 'need_pass') { lock(); throw oops('授權到期了，請重新輸入授權碼', 'Your access expired, enter a code again', status); }
    if (body.error === 'account_limit') throw oops('這個帳號今天用太多次了，明天再試', 'This account reached today’s limit', status);
    throw new FriendError(status === 429 || status >= 500 ? busy(status) : T(`好友服務沒有接受（${status}）`, `The friend service refused (${status})`), status);
  }

  /* ---- 好友碼與加密 ---- */
  const sha = async (text) => new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(text)));
  const place = async (code) => hex(await sha('gamezh-friend-place|' + code));
  const cipher = async (code) => crypto.subtle.importKey('raw', await sha('gamezh-friend-key|' + code), 'AES-GCM', false, ['encrypt', 'decrypt']);
  const spell = (bytes) => 'GZ-' + [0, 1, 2, 3].map((g) => [0, 1, 2, 3].map((i) => ALPHABET[bytes[g * 4 + i] & 31]).join('')).join('-');
  const newCode = () => spell(random(16)), newKey = () => hex(random(32));
  const mate = async (code) => spell(await sha('gamezh-friend-mate|' + code)); // 我給對方看的那一格 ↔ 對方給我看的那一格
  const idOf = async (code) => hex(await sha('friend|' + code)).slice(0, 12);
  const findCode = (text) => { const m = CODE.exec(String(text || '').toUpperCase().replace(/[－–—﹣]/g, '-')); return m ? m[0] : ''; };
  async function pipe(bytes, through, most = Infinity) {
    const reader = new Blob([bytes]).stream().pipeThrough(through).getReader(), parts = []; let size = 0;
    for (;;) { const { done, value } = await reader.read(); if (done) break; size += value.length; if (size > most) { reader.cancel(); throw new Error('too large'); } parts.push(value); }
    return new Uint8Array(await new Blob(parts).arrayBuffer());
  }
  async function seal(code, card) {
    const iv = random(12), packed = await pipe(enc.encode(JSON.stringify(card)), new CompressionStream('gzip'));
    const body = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: enc.encode('friend') }, await cipher(code), packed));
    let out = ''; for (const b of [iv, body]) for (let i = 0; i < b.length; i += 8192) out += String.fromCharCode(...b.subarray(i, i + 8192));
    return btoa(out);
  }
  async function unseal(code, data) {
    const blob = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
    const packed = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: blob.subarray(0, 12), additionalData: enc.encode('friend') }, await cipher(code), blob.subarray(12));
    return JSON.parse(new TextDecoder().decode(await pipe(packed, new DecompressionStream('gzip'), 4e6))); // 別人給的：限制解開後的大小
  }

  /* ---- 網頁紀錄 ↔ 好友卡片 ---- */
  const ROVER = { 光: '衍射', 暗: '湮滅', 風: '氣動', 電: '導電' };
  /* 角色名：App 寫「漂泊者·衍射」，網頁是「漂泊者光」 */
  const appRole = (name) => { const m = /^漂泊者\W*([光暗風電]|熱熔|冷凝|衍射|湮滅|氣動|導電)\W*$/.exec(name); return m ? '漂泊者·' + (ROVER[m[1]] || m[1]) : ww_role(name) || name.replace(/[(（].*$/, ''); };
  function webRole(name) {
    const list = ui.roleList();
    return list.includes(name) ? name : list.find((r) => appRole(r) === name) || (ww_role(name) ? list.find((r) => ww_role(r) === ww_role(name)) || ww_role(name) : '');
  }
  const mainOf = (cost, main1) => { const name = String(fixMainStatName(main1 || '')).replace(/百分比|%/g, ''), v = (WW_MAIN[cost] || {})[name] || (cost === 3 && name.endsWith('傷害加成') ? 30 : 0); return v ? `${name} ${v}%` : ''; };
  function shareEcho(e) {
    const { cost, set } = ui.splitCost(e), c = +cost, main = mainOf(c, e.main1);
    const subs = (e.subs || []).filter((s) => s.valid !== false && ui.statKey(s) in ui.COLS && parseFloat(s.val)).map((s) => [ui.statKey(s), parseFloat(s.val)]);
    if (![1, 3, 4].includes(c) || !main || !subs.length) return null;
    const second = /^(攻擊|生命|防禦)\D*(\d+)$/.exec(String(e.main2 || '').trim());
    return { name: '', level: 25, cost: c, main: [main, second ? `${second[1]} ${second[2]}` : c === 1 ? '生命 2280' : `攻擊 ${c === 4 ? 150 : 100}`], set, subs };
  }
  /* 只拿授權碼本人的 UID；別人的 UID、沒有 UID 的、試算稿都不算 */
  const mineOf = (uid) => (uid ? GZ.roster(uid).filter((h) => String(h.global.uid) === uid) : []);
  function myRoles() {
    const out = [];
    for (const h of mineOf((pass() || {}).uid)) {
      const slots = {}; h.echoes.slice(0, 5).forEach((e, i) => { const x = shareEcho(e); if (x) slots[i + 1] = x; });
      if (Object.keys(slots).length) out.push({ name: appRole(h.global.role), web: h.global.role, weapon: ui.canon(h.global.weapon || ''), rank: 0, chain: h.chains.filter(Boolean).length, slots });
    }
    return out.sort((a, b) => (a.name < b.name ? -1 : 1));
  }
  const maskUid = (uid) => `${uid.slice(0, 2)}***${uid.slice(-4)}`;
  /* 不公開的角色和 App 寫法相同：「帳號代號|角色」 */
  const shown = (name) => { const { me } = state(); return !(me.hide || []).some((x) => x === name || x === `${me.tag}|${name}`); };
  function flip(name) { const { me } = state(), key = `${me.tag}|${name}`, left = (me.hide || []).filter((x) => x !== name && x !== key); return set({ hide: (shown(name) ? [...left, key] : left).sort() }); }
  /* 給好友看的全部內容。加欄位前先想清楚：這裡有的，好友就看得到 */
  function card() {
    const { me } = state(), uid = (pass() || {}).uid || '', off = (me.off || []).includes(me.tag); const mv = GZ.moves ? GZ.moves.shared() : [];
    return { v: 2, name: me.name || '', accts: [{ tag: me.tag, name: '主帳', uid: me.mask ? maskUid(uid) : uid, roles: off ? [] : myRoles().filter((r) => shown(r.name)).map(({ web, ...r }) => r) }], ...(mv.length ? { moves: mv } : {}) };
  }
  /* ---- 電腦、手機互通的角色：只能讀。解密金鑰只解得開自己的這一格，也改不了 App 的資料 ---- */
  async function readApp(side) {
    const { view } = pass(), { status, body } = await http('GET', '/v1/web/data/' + side, { view: view.at });
    if (status === 404) return null;
    if (status !== 200) { if (body.error === 'need_view' || body.error === 'need_pass') lock(); throw new FriendError(body.error === 'account_limit' ? T('今天讀取太多次了，明天再試', 'Daily limit reached') : status === 401 ? T('授權到期了，請重新輸入授權碼', 'Your access expired, enter a code again') : busy(status), status); }
    try {
      const blob = Uint8Array.from(atob(body.data), (c) => c.charCodeAt(0)), key = await crypto.subtle.importKey('raw', Uint8Array.from(view.key.match(/../g), (x) => parseInt(x, 16)), 'AES-GCM', false, ['decrypt']);
      const packed = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: blob.subarray(0, 12), additionalData: enc.encode(side) }, key, blob.subarray(12));
      return JSON.parse(new TextDecoder().decode(await pipe(packed, new DecompressionStream('gzip'), 4e7)));
    } catch (e) { throw oops('互通資料讀不出來，請在 App 再互通一次', 'Could not read the synced data, sync again in the app'); }
  }
  /* App 的存檔 → [{uid, role, weapon, chain, echoes, at}] */
  function appRoles(bundle) {
    const out = [], accts = Array.isArray(bundle.accounts) ? bundle.accounts : [], me = pass().uid, files = bundle.files || {};
    const sets = [{ uid: String((accts.find((a) => a && !a.files) || {}).uid || me), files }, ...accts.filter((a) => a && a.files && typeof a.files === 'object').map((a) => ({ uid: String(a.uid || ''), files: a.files }))];
    for (const { uid, files: f } of sets) {
      if (!/^[1-9]\d{8}$/.test(uid)) continue;
      const panels = f['character_panels.json'] || {};
      for (const [name, group] of Object.entries(f['character_echoes.json'] || {}).slice(0, 150)) {
        if (!group || typeof group !== 'object') continue;
        const p = panels[name] || {}, slots = {}, el = String(p.element || '');
        for (const n of '12345') { const e = group[n]; if (e && Array.isArray(e.substats)) slots[n] = { cost: e.cost, main: Array.isArray(e.main_stats) ? e.main_stats : [], set: e.sonata_name, subs: e.substats.map((s) => [s && s.name, s && s.val]) }; }
        const r = cleanRole({ name: name === '漂泊者' && el ? '漂泊者·' + el : name, slots, weapon: (p.weapon || {}).name, chain: p.chain });
        if (r) out.push({ uid, role: r.role, weapon: r.weapon, chain: r.chain, echoes: Object.values(r.slots), at: Date.parse(String(p.updated_at || bundle.created || '').replace(' ', 'T')) || 0 });
      }
    }
    return out;
  }
  /* 載入成網頁的紀錄；同一位角色兩邊都有時留比較新的。之前從 App 載入的整批換掉，網頁自己分析的不動。回傳幾位 */
  async function fromApps() {
    const best = new Map(), old = GZ.history(); let any = false;
    for (const side of ['pc', 'phone']) { const b = await readApp(side); if (!b) continue; any = true; for (const r of appRoles(b)) { const k = r.uid + '|' + r.role, had = best.get(k); if (!had || r.at > had.at) best.set(k, r); } }
    if (!any || !best.size) return 0;
    const used = new Set(), items = [...best.values()].map((r) => { let id = r.at || Date.now() - 864e5; while (used.has(id)) id++; used.add(id); return { id, dbId: null, at: r.at, ts: new Date(r.at || Date.now()).toLocaleString(), url: '', global: { uid: r.uid, player: '', role: r.role, weapon: r.weapon }, chains: Array.from({ length: 6 }, (_, i) => i < r.chain), uploadStatus: 'app', hasUnsavedNote: false, echoes: r.echoes }; });
    if (!write('ww_history', [...items, ...old.filter((h) => h.uploadStatus !== 'app' && !used.has(+h.id))])) throw oops('瀏覽器儲存空間已滿', 'Browser storage is full');
    return items.filter((x) => x.global.uid === pass().uid).length || items.length;
  }
  const asks = () => state().me.ask !== false;
  const mark = async () => hex(await sha(JSON.stringify([card(), asks(), state().guests.map((g) => g.code).sort()]))).slice(0, 16);

  const word = (v) => [...String(v || '')].filter((c) => /[\p{L}\p{N}·・：:\- ]/u.test(c)).slice(0, 20).join('');
  function cleanEcho(raw) {
    if (!raw || ![1, 3, 4].includes(raw.cost) || !Array.isArray(raw.main) || !Array.isArray(raw.subs)) return null;
    const m = /^([\u4e00-\u9fff]{2,10}) \d{1,4}(?:\.\d{1,2})?%?$/.exec(String(raw.main[0] || '')); if (!m) return null;
    const second = /^(攻擊|生命|防禦) (\d{2,4})$/.exec(String(raw.main[1] || '')), subs = new Map();
    for (const s of raw.subs.slice(0, 5)) {
      const tiers = Array.isArray(s) && typeof s[0] === 'string' && Object.hasOwn(ui.COLS, s[0]) && Number.isFinite(s[1]) ? ui.tiersOf(s[0]) : [];
      if (tiers.length && !subs.has(s[0])) subs.set(s[0], tiers.reduce((a, b) => (Math.abs(parseFloat(b) - s[1]) < Math.abs(parseFloat(a) - s[1]) ? b : a))); // 對回遊戲裡真的有的檔位
    }
    const set = word(raw.set), known = set && (Object.values(WW.sets).includes(set) || ATTRIBUTES_PROFILE_PICTURE[set]) ? set : '';
    return { cost: known ? `${raw.cost}-${known}` : String(raw.cost), main1: m[1], main2: second ? second[1] + second[2] : '', subs: [...subs].map(([k, val]) => ({ name: k.replace('百分比', ''), val, valid: true })), note: '' };
  }
  function cleanRole(r) {
    const role = r && typeof r.name === 'string' && r.slots && typeof r.slots === 'object' ? webRole(r.name) : ''; if (!role) return null;
    const slots = {}; for (const n of '12345') { const e = cleanEcho(r.slots[n]); if (e) slots[n] = e; } if (!Object.keys(slots).length) return null;
    const stats = {}; for (const k of STATS) { const v = r.panel && r.panel.stats && r.panel.stats[k]; if (typeof v === 'number' && v >= 0 && v <= (FLAT.includes(k) ? 2e5 : 2000)) stats[k] = v; }
    return { role, slots, weapon: word(r.weapon), rank: [1, 2, 3, 4, 5].includes(r.rank) ? r.rank : 0, chain: Number.isInteger(r.chain) && r.chain >= 0 && r.chain <= 6 ? r.chain : -1, ...(Object.keys(stats).length ? { stats } : {}) };
  }
  function clean(raw) {
    const accts = []; let left = 0;
    for (const a of (Array.isArray(raw && raw.accts) ? raw.accts : []).slice(0, 10)) {
      if (!a || !/^[0-9a-f]{8,32}$/.test(a.tag) || accts.some((x) => x.tag === a.tag)) continue;
      const roles = new Map(); for (const r of (Array.isArray(a.roles) ? a.roles : []).slice(0, 100)) { const x = cleanRole(r); if (x && !roles.has(x.role)) roles.set(x.role, x); else if (!x) left++; }
      accts.push({ tag: a.tag, name: tidy(a.name) || T(`帳號 ${accts.length + 1}`, `Account ${accts.length + 1}`), uid: /^([1-9]\d{8}|[1-9]\d\*{3}\d{4})$/.test(a.uid) ? a.uid : '', roles: [...roles.values()] });
    }
    return { name: tidy(raw && raw.name) || T('好友', 'Friend'), accts, ...(raw && raw.ask === 1 ? { ask: 1 } : {}), ...(left ? { left } : {}), ...(raw && Array.isArray(raw.moves) ? { moves: cleanMoves(raw.moves) } : {}) };
  }
  const cleanMoves = (rows) => rows.slice(0, 30).filter((m) => m && /^[A-HJ-NP-Z2-9]{8}$/.test(m.code) && Array.isArray(m.team)).map((m) => ({ code: m.code, name: [...word(m.name)].join('') || T('未命名', 'Untitled'), team: [0, 1, 2].map((i) => word(m.team[i]).slice(0, 12)) }));

  /* ---- 我分享的 ---- */
  async function store(rows) { // [[碼, write, 內容或 null＝刪掉]]
    const done = new Set(), items = [];
    for (const [code, owner, value] of rows) items.push([code, { id: await place(code), owner, data: value ? await seal(code, value) : '' }]);
    for (let i = 0; i < items.length; i += 10) { const part = items.slice(i, i + 10), { done: ok = [] } = await call('PUT', '/v1/shares', { data: JSON.stringify(part.map((x) => x[1])) }); for (const [code, x] of part) if (ok.includes(x.id)) done.add(code); }
    return done;
  }
  async function upload(drop = []) {
    const { me, guests, apps } = state(), value = card(), sent = await mark();
    if (apps) { // 配裝由 App 上傳：這裡只放 App 還不知道的新好友，和只有暱稱的那一格
      const fresh = guests.filter((g) => g.mine);
      const done = await store([...(asks() ? [[me.code, me.write, { v: 2, name: value.name, ask: 1, accts: [] }]] : []), ...fresh.map((g) => [g.code, g.write, value]), ...drop.map((o) => [o.code, o.write, null])]);
      for (const g of fresh) if (done.has(g.code)) delete g.mine;
      Object.assign(state().me, { hash: sent, at: sec() }); return save();
    }
    const front = asks() ? { v: 2, name: value.name, ask: 1, accts: [] } : value; // 要先同意：好友碼那一格只放暱稱
    const done = await store([[me.code, me.write, front], ...guests.map((g) => [g.code, g.write, value]), ...drop.map((o) => [o.code, o.write, null])]);
    if (!done.has(me.code)) throw oops('這組好友碼不能用了，請按「換一組好友碼」', 'This friend code no longer works. Get a new one.');
    Object.assign(state().me, { hash: sent, at: sec() }); save();
  }
  async function clearOld() {
    const { old, me } = state(); if (!old.length) return;
    await store(old.map((o) => [o.code, o.write, o.wipe ? null : { v: 2, name: me.name || '', bye: 1, accts: [] }])); // 對方那邊看到「已刪除」也會跟著刪
    S.old = state().old.filter((o) => !old.includes(o)); save();
  }
  /* 時間只往前走，另一邊才分得出哪個比較新 */
  const tick = () => Math.max(sec(), (state().me.t || 0) + 1);
  const guest = (code, name) => { delete state().gone[code]; return { code, name, write: state().me.write, t: sec(), mine: 1 }; };
  async function start(name, { ask, mask }) {
    const said = tidy(name), s = state();
    if (!said) throw oops('先取一個暱稱，好友才認得出你', 'Choose a name first');
    if (!myRoles().length) throw oops('還沒有你自己的角色可以分享，先載入你的 UID 或分析一張角色圖', 'Load your UID or analyse a character first');
    const was = { ...s.me };
    Object.assign(s.me, { name: said, ask: !!ask, mask: !!mask, code: s.me.code || newCode(), write: s.me.write || newKey(), tag: s.me.tag || hex(random(6)), t: tick() });
    try { await upload(); } catch (e) { state().me = { ...was, code: s.me.code, write: s.me.write, tag: s.me.tag }; save(); throw e; }
    Object.assign(state().me, { on: true, t: tick() }); save();
    if (await letThem() | await join()) await upload().catch(() => {}); // 沒傳到的下次再補
  }
  /* 送申請時還沒分享的人：現在讓他們也看得到我。對方用同一個算法找這一格 */
  async function letThem() {
    const s = state(); let some = false;
    for (const f of s.list) if (f.to && !f.back && s.guests.length < MOST) { f.back = await mate(f.code); s.guests.push(guest(f.back, nameOf(f))); some = true; }
    if (some) save(); return some;
  }
  async function sendAsk(there, name, code, back) {
    const { me } = state();
    try { await call('POST', '/v1/ask/' + await place(there), { who: newKey(), data: await seal(there, { v: 1, name, code, back, own: me.code ? await place(me.code) : '' }) }); }
    catch (e) { throw e.status === 410 ? oops('對方已經停止分享了', 'They stopped sharing') : e.status === 409 ? oops('對方還有太多申請沒處理，過幾天再試', 'They have too many pending requests') : e; }
  }
  /* 直接用好友碼加的人（對方不用先同意）：附上給他看的那一格，兩邊互相加好 */
  async function join(only) {
    let some = false;
    for (const f of [...state().list]) {
      if (f.to || f.back || f.gone || !f.card || f.card.ask || (only && f.id !== only) || state().guests.length >= MOST) continue;
      const { me } = state(), peer = newCode(), back = await mate(peer);
      try { await sendAsk(f.code, me.name, peer, back); } catch (e) { if (only) throw e; continue; }
      Object.assign(f, { peer, back }); state().guests.push(guest(back, nameOf(f))); save(); some = true;
    }
    return some;
  }
  async function stop() {
    const { me, guests } = state(); if (me.code) await store([[me.code, me.write, null], ...guests.map((g) => [g.code, g.write, null])]);
    Object.assign(state().me, { on: false, hash: '', t: tick() }); state().inbox = []; save();
  }
  async function renew() {
    const s = state(), was = { code: s.me.code, write: s.me.write };
    Object.assign(s.me, { code: newCode(), write: newKey(), t: tick() });
    try { await upload([was]); } catch (e) { Object.assign(state().me, was); save(); throw e; }
    state().inbox = []; save();
  }
  /* 改設定：先存起來再上傳，傳不出去時「配裝有變」會留著，之後自動補 */
  async function set(changes) { Object.assign(state().me, changes, { t: tick() }); save(); if (state().me.on) await upload(); }

  /* ---- 好友 ---- */
  const nameOf = (f) => f.note || (f.card && f.card.name) || f.last || T('好友', 'Friend');
  const waiting = (f) => !!f.to && !f.ok;
  const get = (id) => state().list.find((f) => f.id === id);
  let found = null; // 剛查到、還沒送申請的那一位
  async function add(text) {
    const code = findCode(text), s = state();
    if (!code) throw oops('沒有找到好友碼。好友碼長這樣：GZ-XXXX-XXXX-XXXX-XXXX', 'No friend code found. It looks like GZ-XXXX-XXXX-XXXX-XXXX');
    if (code === s.me.code) throw oops('這是你自己的好友碼，要貼朋友傳給你的', 'That is your own code');
    const known = s.list.find((f) => f.code === code || f.to === code);
    if (known && waiting(known)) throw oops('已經送過申請了，等對方同意就看得到', 'Request already sent');
    if (known && known.card && !known.card.ask) throw oops('這位已經是你的好友了', 'Already your friend');
    if (!known && s.list.length >= MOST) throw oops(`好友最多 ${MOST} 位，先刪掉不看的`, `Up to ${MOST} friends`);
    const f = { code, id: await idOf(code), t: sec() }, row = (await fetchRows([f])).get(code);
    if (!row || !await absorb(f, row, code)) throw oops('找不到這個好友碼。對方可能停止分享或換了一組，請對方重新傳一次', 'Code not found. Ask them to send it again.');
    if (f.card.ask) { found = f; return { ask: 1, id: f.id, name: f.card.name }; }
    const now = state(); now.list = [...now.list.filter((x) => x.code !== code), f]; delete now.gone[code]; save();
    if (now.me.on && await join(f.id).catch(() => false)) await upload().catch(() => {});
    return { id: f.id, name: f.card.name };
  }
  async function apply(name) {
    const to = found, said = tidy(name); if (!to) throw oops('請重新貼一次好友碼', 'Paste the friend code again');
    if (!said) throw oops('先取一個暱稱，對方才知道是誰', 'Choose a name first');
    const { me, guests } = state(), code = newCode(), back = me.on && guests.length < MOST ? await mate(code) : '';
    await sendAsk(to.code, said, code, back);
    const s = state(), f = { code, id: await idOf(code), to: to.code, last: to.card.name, t: sec(), ...(back ? { back } : {}) };
    if (!s.me.name) s.me.name = said;
    for (const x of s.list.filter((x) => x.code === to.code || x.to === to.code)) { dropGuest(x); s.gone[x.code] = sec(); }
    s.list = [...s.list.filter((x) => x.code !== to.code && x.to !== to.code), f];
    if (back) s.guests.push(guest(back, f.last));
    found = null; save();
    if (back) await upload().catch(() => {}); // 申請已經送到；給對方看的那一份等一下再補
    return f;
  }
  function dropGuest(f) {
    const s = state(), g = s.guests.find((x) => x.code === f.back); if (!g) return;
    s.guests = s.guests.filter((x) => x !== g); s.old.push({ code: g.code, write: g.write }); s.gone[g.code] = sec();
  }
  /* 刪好友是雙向的：對方那邊也會刪 */
  async function remove(id) {
    const f = get(id), s = state(); if (!f) return;
    if (f.back) dropGuest(f); else if (f.to) s.old.push({ code: await mate(f.code), write: s.me.write || newKey() });
    s.list = state().list.filter((x) => x !== f); s.gone[f.code] = sec(); save();
    await clearOld().catch(() => {}); // 斷線時先記著，下次更新再送
  }
  async function answer(who, yes) {
    const s = state(), a = s.inbox.find((x) => x.who === who); if (!a || !s.me.on) return;
    if (yes) {
      if (s.guests.length >= MOST) throw oops(`最多給 ${MOST} 個人看，先移除不需要的`, `Up to ${MOST} people can view you`);
      const back = a.back || await mate(a.code), known = a.own && (await Promise.all(s.list.map(async (f) => ((await place(f.code)) === a.own || (f.to && (await place(f.to)) === a.own) ? f : null)))).find(Boolean);
      s.guests.push(guest(a.code, a.name));
      try { await upload(); } catch (e) { state().guests = state().guests.filter((g) => g.code !== a.code); save(); throw e; }
      if (known) { known.back = known.back || a.code; known.peer = known.peer || back; }
      else if (s.list.length < MOST && !s.list.some((f) => f.code === back)) { delete s.gone[back]; s.list.push({ code: back, id: await idOf(back), back: a.code, last: a.name, t: sec() }); }
      s.inbox = s.inbox.filter((x) => x !== a); save();
      await renewList(s.list.filter((f) => f.code === back || f === known)).catch(() => {});
    }
    try { await call('DELETE', `/v1/ask/${await place(s.me.code)}/${who}`, { who: s.me.write }); } catch (e) { if (!yes) throw e; }
    state().inbox = state().inbox.filter((x) => x.who !== who); save();
  }
  async function collect() {
    const { me, guests } = state(); if (!me.on) return;
    const at = await place(me.code); let rows;
    try { rows = (await call('GET', '/v1/asks/' + at, { who: me.write })).asks; } catch (e) { if (e.status === 403) return; throw e; }
    const out = [];
    for (const r of (Array.isArray(rows) ? rows : []).slice(0, MOST)) {
      if (!r || !/^[0-9a-f]{64}$/.test(r.who)) continue;
      let raw = {}, code = ''; try { raw = await unseal(me.code, r.data); code = findCode(raw.code); } catch (e) { /* 壞的直接刪掉 */ }
      if (!code || code === me.code || guests.some((g) => g.code === code)) { await call('DELETE', `/v1/ask/${at}/${r.who}`, { who: me.write }); continue; }
      out.push({ who: r.who, name: tidy(raw.name) || T('沒有寫名字', 'No name'), code, back: findCode(raw.back), own: /^[0-9a-f]{64}$/.test(raw.own) ? raw.own : '' });
    }
    state().inbox = out; save();
  }
  async function fetchRows(friends) {
    const want = new Map(), got = new Map(), at = new Map();
    for (const f of friends) { if (!(f.peer && f.joined)) want.set(f.code, f.ver || ''); if (f.peer) want.set(f.peer, f.joined ? f.ver || '' : ''); }
    for (const code of want.keys()) at.set(await place(code), code);
    const every = [...at];
    for (let i = 0; i < every.length; i += 30) for (const r of (await call('POST', '/v1/shares', { data: JSON.stringify(every.slice(i, i + 30).map(([id, code]) => ({ id, ver: want.get(code) }))) })).shares || []) if (at.has(r.id)) got.set(at.get(r.id), r);
    return got;
  }
  async function absorb(f, row, code) {
    if (row.data) {
      let raw; try { raw = await unseal(code, row.data); } catch (e) { return false; }
      if (raw && raw.bye === 1) return 'bye';
      await GZ.ww.load().catch(() => {}); // 有些角色只有 WWUID 的表才認得
      f.card = clean(raw); f.ver = f.card.left ? '' : String(row.ver || ''); // 有還不認得的角色：下次整份重抓
    }
    f.at = +row.at || 0; delete f.gone; if (f.card && f.to) f.ok = true;
    return !!f.card;
  }
  async function renewList(list) {
    if (!list.length) return;
    const got = await fetchRows(list), left = [];
    for (const f of list) {
      const own = got.get(f.code), peer = f.peer && got.get(f.peer);
      if (peer) { const r = await absorb(f, peer, f.peer); if (r === 'bye') left.push(f); else if (r) f.joined = true; }
      else if (own) { if (await absorb(f, own, f.code) === 'bye') left.push(f); }
      else if (!waiting(f) && (f.card || !f.back)) { f.last = nameOf({ ...f, note: '' }); f.gone = true; delete f.card; delete f.ver; } // 停止分享：內容也一起刪掉，只留名字
    }
    for (const f of left) { dropGuest(f); state().gone[f.code] = sec(); } // 對方刪掉我了：這邊也刪
    state().list = state().list.filter((f) => !left.includes(f)); save();
  }
  const wait = () => { const at = state().pulled; return at > sec() ? 0 : Math.max(0, at + FRESH - sec()); };
  let job = null, pushed = 0;
  /* 更新全部：領申請、抓好友最新的、把自己有變的傳出去。太頻繁就不連網 */
  function pull(force) {
    if (!pass() || job) return job || Promise.resolve(false);
    const s = state(), age = sec() - s.pulled; if ((age >= 0 && age < (force ? FRESH : PULL))) return Promise.resolve(false);
    s.pulled = sec(); save(); // 先記時間：失敗也算一次，斷線時不會一直重試
    return (job = (async () => {
      await sync().catch((e) => { if (e.status === 401) throw e; }); await clearOld(); await collect(); await renewList(state().list);
      if (!asks()) for (const a of [...state().inbox]) await answer(a.who, true).catch(() => {}); // 沒開「先同意」：直接互相加好
      await kick(); await sync(true).catch(() => {}); return true;
    })().finally(() => { job = null; }));
  }
  async function late() { const { me, apps } = state(); if (apps) return state().guests.some((g) => g.mine); return !!me.on && (me.hash !== await mark() || sec() - (me.at || 0) > 30 * DAY); }
  async function kick(now) { if (pass() && mineOf(pass().uid).length && await late() && (now || Date.now() - pushed > PUSH * 1e3)) { pushed = Date.now(); await upload(); } }
  /* ---- 和手機、電腦共用名單 ---- */
  const SHARED = ['name', 'code', 'write', 'on', 'hide', 'off', 'mask', 'ask', 't'], num = (v) => (Number.isFinite(v) ? Math.floor(v) : 0), good = (c) => typeof c === 'string' && findCode(c) === c;
  function forSync() {
    const s = state(), { me } = s, pick = (o, keys) => Object.fromEntries(keys.filter((k) => o[k]).map((k) => [k, o[k]]));
    return { v: 1, me: Object.fromEntries(SHARED.filter((k) => k in me).map((k) => [k, me[k]])), accts: me.tag ? [{ tag: me.tag, uid: (pass() || {}).uid || '' }] : [], gone: s.gone,
      guests: s.guests.map((g) => pick(g, ['code', 'name', 'write', 't'])), list: s.list.map((f) => ({ note: f.note || '', last: (f.card && f.card.name) || f.last || '', n: f.n || 0, ...pick(f, ['code', 't', 'pick', 'to', 'back', 'peer', 'ok']) })) };
  }
  const mineOk = (m) => !!m && good(m.code) && /^[0-9a-f]{64}$/.test(m.write);
  async function meet(other) {
    if (!other || typeof other !== 'object' || !Array.isArray(other.list)) return;
    const s = state(), now = sec(), all = new Map(s.list.map((f) => [f.code, f])), gone = s.gone, links = (from, to) => { for (const k of ['to', 'back', 'peer']) if (good(from[k])) to[k] = from[k]; if (from.ok === true) to.ok = true; };
    for (const [code, at] of Object.entries(other.gone || {})) if (good(code)) gone[code] = Math.max(gone[code] || 0, Math.min(num(at), now));
    for (const r of other.list.slice(0, 200)) {
      if (!r || !good(r.code)) continue;
      let f = all.get(r.code); if (!f) { f = { code: r.code, id: await idOf(r.code), last: tidy(r.last), t: 0, n: -1 }; all.set(r.code, f); }
      f.t = Math.max(f.t || 0, num(r.t)); links(r, f);
      if (num(r.n) > (f.n || 0) || f.n === -1) { f.n = num(r.n); f.note = tidy(r.note); if (Array.isArray(r.pick)) f.pick = r.pick.filter((x) => typeof x === 'string').slice(0, 50); else delete f.pick; }
    }
    const from = other.me, uid = (pass() || {}).uid;
    if (mineOk(from) && (!s.me.code || num(from.t) > (s.me.t || 0))) {
      const same = s.me.code === from.code, tag = ((Array.isArray(other.accts) ? other.accts : []).find((a) => a && a.uid === uid && /^[0-9a-f]{8,32}$/.test(a.tag)) || {}).tag;
      if (s.me.code && !same) s.old.push({ code: s.me.code, write: s.me.write, wipe: 1 }); // 兩邊各自開過分享：留比較新的，舊的那份刪掉
      const list = (v) => (Array.isArray(v) ? v.filter((x) => typeof x === 'string').slice(0, 300) : []);
      s.me = { tag: tag || s.me.tag || hex(random(6)), hash: same ? s.me.hash : '', at: same ? s.me.at : 0, code: from.code, write: from.write, name: tidy(from.name) || T('好友', 'Friend'), on: from.on === true, mask: from.mask === true, ask: from.ask !== false, hide: list(from.hide), off: list(from.off), t: num(from.t) };
      if (!s.me.on) s.inbox = [];
    }
    const let_ = new Map(); for (const g of [...(Array.isArray(other.guests) ? other.guests : []).filter(mineOk).map((g) => ({ code: g.code, write: g.write, name: tidy(g.name) || T('好友', 'Friend'), t: num(g.t) })), ...s.guests]) let_.set(g.code, g);
    const alive = (x) => (gone[x.code] ?? -1) < x.t, guests = [...let_.values()].filter(alive).slice(0, MOST);
    for (const g of s.guests) if (!guests.some((x) => x.code === g.code)) s.old.push({ code: g.code, write: g.write }); // 別台移除的人：這裡可能剛好又傳過一次
    s.guests = guests; s.list = [...all.values()].filter((f) => f.code !== s.me.code && alive(f)).slice(0, MOST);
    for (const x of [...s.list, ...guests]) delete gone[x.code];
    s.inbox = s.inbox.filter((a) => !guests.some((g) => g.code === a.code));
  }
  let syncing = null, kept = '';
  /* only＝只把這邊的變動送出去（剛讀過別台的） */
  function sync(only) {
    if (!pass()) return Promise.resolve();
    return (syncing = (syncing || Promise.resolve()).catch(() => {}).then(async () => {
      if (!only) {
        const all = await call('GET', '/v1/roster'), s = state(), shares = (r) => !!r && !!r.me && r.me.on === true;
        for (const side of ['pc', 'phone', 'web']) await meet(all[side]); // web：在另一個瀏覽器用過，或清過資料，也接得回來
        for (const side of ['pc', 'phone']) for (const g of (all[side] && all[side].guests) || []) { const m = s.guests.find((x) => x.code === g.code); if (m) delete m.mine; }
        s.apps = ['pc', 'phone'].some((side) => shares(all[side]) && all[side].me.code === s.me.code); s.linked = ['pc', 'phone'].filter((side) => all[side]);
        kept = all.web ? JSON.stringify(all.web) : ''; save();
      }
      const mine = forSync(), text = JSON.stringify(mine);
      if (text === kept || !(mine.list.length || mine.me.code || Object.keys(mine.gone).length)) return;
      await call('PUT', '/v1/roster/web', { data: text }); kept = text;
    }));
  }
  /* 檢舉：好友碼讓開發者看得到內容，分享編號用來移除雲端那一格 */
  async function report(key) {
    const a = state().inbox.find((x) => x.who === key), f = get(key), codes = a ? [a.back] : f ? [f.code, f.to, f.peer] : [], places = a && a.own ? [a.own] : [];
    for (const c of codes.filter(Boolean)) places.push(await place(c));
    const ids = await Promise.all([...new Set(places)].map(async (p) => hex(await sha('gamezh-share|' + p))));
    return `檢舉好友：暱稱「${a ? a.name : nameOf({ ...f, note: '' })}」` + codes.filter(Boolean).map((c) => `\n好友碼 ${c}`).join('') + ids.map((i) => `\n分享編號 ${i}`).join('');
  }

  /* 我的哪一顆對上好友的哪一顆：先看 COST 加主詞條，再只看 COST（和手機版 pairs 相同） */
  function pairs(mine, theirs) {
    const cost = (e) => ui.splitCost(e).cost, left = Object.keys(theirs).sort(), out = {};
    for (const exact of [true, false]) for (const i of Object.keys(mine).sort()) {
      if (out[i]) continue;
      const at = left.findIndex((k) => cost(theirs[k]) === cost(mine[i]) && (!exact || fixMainStatName(theirs[k].main1) === fixMainStatName(mine[i].main1)));
      if (at >= 0) out[i] = left.splice(at, 1)[0];
    }
    return Object.entries(out).sort();
  }
  const supported = () => !!(crypto.subtle && window.CompressionStream && window.DecompressionStream);
  GZ.friends = { FriendError, sync, state, pass, had, lock, unlock, add, apply, remove, answer, pull, kick, late, wait, start, stop, renew, set, report, get, nameOf, waiting, asks, http, fromApps, myRoles, shown, flip, mineOf, maskUid, tidy, findCode, pairs, supported, save, _: { meet, forSync, shareEcho, seal, unseal, place, mate, card, clean, webRole, appRole } };
})();

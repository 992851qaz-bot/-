/* 資料層：權重、圖示、歷史紀錄、上傳、本機備份。localStorage 的鍵名和格式與舊版相同，兩邊可以互用。 */
(function () {
  'use strict';
  const read = (key, fallback) => { try { const v = JSON.parse(localStorage.getItem(key)); return v == null ? fallback : v; } catch (e) { return fallback; } };
  const write = (key, value) => { try { localStorage.setItem(key, typeof value === 'string' ? value : JSON.stringify(value)); return true; } catch (e) { return false; } };
  const T = (zh, en) => (g_lang === 'en' ? en : zh);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const api = (action, query = '') => buildApiActionUrl(getMainApiUrl(), action) + query;

  async function getJson(url, timeout) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeout);
    try {
      const res = await fetch(url, { signal: ctrl.signal });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const json = await res.json();
      if (json.result !== 'success') throw new Error(json.error || json.message || 'API error');
      return json;
    } catch (e) {
      throw e.name === 'AbortError' ? new Error(T('連線逾時', 'Connection timed out')) : e;
    } finally { clearTimeout(timer); }
  }

  /* 先用快取立刻開畫面，過期再背景更新；伺服器忙線時自動重試，還是不行就沿用 7 天內的舊資料 */
  const FRESH = 1800e3, STALE = 7 * 864e5;
  async function cached(key, field, load, apply) {
    const hit = read(key, null);
    const age = hit && hit[field] ? Date.now() - hit.ts : Infinity;
    if (age < STALE) apply(hit[field]);
    if (age < FRESH) return;
    const fetchNew = async () => {
      for (let i = 0; ; i++) {
        try { const data = await load(); write(key, { ts: Date.now(), [field]: data }); return apply(data); }
        catch (e) { if (i >= 2) throw e; await sleep((/rate_limited/.test(e.message) ? 6000 : 1500) * (i + 1)); }
      }
    };
    if (age < STALE) fetchNew().then(() => GZ.hooks.refresh && GZ.hooks.refresh()).catch(() => {}); else await fetchNew();
  }
  let weightsJob = null, iconsJob = null;
  const once = (get, set, run) => get() || set(run().catch((e) => { set(null); throw e; }));
  const loadWeights = () => once(() => weightsJob, (v) => (weightsJob = v), () => cached('ww_wc', 'd', () => getJson(api('getWeights'), 25e3), (json) => { processWeightsData(json); GZ.custom.apply(); }));
  const SHEETS = ['角色 Characters', '武器 Weapons', '聲骸 Echoes', '套裝 Echo Sets', '固有技能∕命座', '圖示索引 Icons'];
  const loadIcons = () => once(() => iconsJob, (v) => (iconsJob = v), () => cached('ww_zh_db_cache', 'data', async () => {
    const json = await getJson(api('getZHDataBatch', '&sheets=' + encodeURIComponent(SHEETS.join(','))), 30e3);
    const out = {};
    for (const name of SHEETS) { const rows = json.data[name]; if (rows && rows.length) out[name] = { headers: rows[0], rows: rows.slice(1) }; }
    return out;
  }, (data) => { g_zhDbSheetsData = data; GZ.scan.extend(); syncProfilePicturesFromZHDatabase(); }));

  /* ---- 紀錄 ---- */
  const isLocal = (item) => !!(item.isCustomRole || item.uploadStatus === 'custom_local');
  /* 畫面每次重畫都會讀好幾次，內容沒變就不重新解析。回傳的物件是共用的，要改請先複製或改完呼叫 save */
  let seenRaw = null, seenList = [];
  function history() {
    let raw = null;
    try { raw = localStorage.getItem('ww_history'); } catch (e) { /* 讀不到就當成沒有紀錄 */ }
    if (raw !== seenRaw) {
      const list = read('ww_history', []);
      seenRaw = raw; seenList = (Array.isArray(list) ? list : []).filter((h) => h && h.global && h.global.role && Array.isArray(h.echoes));
    }
    return seenList.slice();
  }
  /* 紀錄的時間（毫秒）。at 是準的；舊快取沒有 at，ts 又是「2026/12/30 下午10:10:57」這種瀏覽器讀不懂的寫法，要自己拆 */
  function timeOf(item) {
    if (item.at != null) return +item.at || 0;
    if (+item.id > 1e12) return +item.id;
    const m = /^(\d{4})\/(\d+)\/(\d+)\D*?(上午|下午)?\s*(\d+):(\d+):(\d+)$/.exec(String(item.ts || '').trim());
    return m ? +new Date(+m[1], m[2] - 1, +m[3], m[4] ? (m[5] % 12) + (m[4] === '下午' ? 12 : 0) : +m[5], +m[6], +m[7]) : Date.parse(item.ts) || 0;
  }
  /* 新的排前面。不可只比 id：雲端的 id 是流水號，本機和 App 的是毫秒，直接比大小舊的本機紀錄永遠會贏 */
  const newest = (a, b) => timeOf(b) - timeOf(a) || (+b.id || 0) - (+a.id || 0);
  /* 每個角色最新一筆；本機試算稿另外列 */
  function roster(uid) {
    const seen = new Map();
    for (const item of history().filter((h) => !isLocal(h) && (!uid || !h.global.uid || String(h.global.uid) === uid)).sort(newest))
      if (!seen.has(item.global.role)) seen.set(item.global.role, item);
    return [...seen.values()];
  }
  function save(item) {
    const list = read('ww_history', []);
    const i = list.findIndex((h) => String(h.id) === String(item.id));
    if (i >= 0) list[i] = item; else list.unshift(item);
    if (!write('ww_history', list)) throw new Error(T('瀏覽器儲存空間已滿，請先匯出備份再清理', 'Browser storage is full'));
    return item;
  }
  const remove = (id) => write('ww_history', read('ww_history', []).filter((h) => String(h.id) !== String(id)));

  function fromRow(row) {
    const main = (v) => { const [a, ...rest] = String(v || '').split(','); return { main1: v ? fixMainStatName(a) : '', main2: rest[0] || '' }; };
    const notes = String(row[22] || '').split(',');
    return {
      id: row[0], dbId: row[0], at: Date.parse(row[1]) || 0, ts: new Date(row[1]).toLocaleString(), url: row[23] || '',
      global: { uid: String(row[2]).replace("'", ''), player: row[3], role: row[4], weapon: row[5] },
      chains: Array.from({ length: 6 }, (_, i) => i < parseInt(row[6] || 0, 10)), uploadStatus: 'success', hasUnsavedNote: false,
      echoes: [7, 10, 13, 16, 19].map((c, i) => ({ cost: row[c], ...main(row[c + 1]), subs: parseCloudSubs(row[c + 2]), note: notes[i] || '' })),
    };
  }
  /* 雲端紀錄覆蓋同一個 UID 的舊快取，但保留所有還沒上傳的和本機試算稿。
     這台剛上傳、雲端最新一筆卻不是它的也要留著，丟掉就會變回舊的那套 */
  async function syncUid(uid, wait = 20e3) {
    const json = await getJson(api('getHistory', `&uid=${encodeURIComponent(uid)}&mode=all`), wait);
    const cloud = (json.data || []).map(fromRow);
    const ids = new Set(cloud.map((h) => String(h.dbId)));
    const top = new Map();
    for (const h of [...cloud].sort(newest)) if (!top.has(h.global.role)) top.set(h.global.role, h);
    const held = (h) => {
      if (!(+h.id > 1e12)) return false;
      if (String(h.global.uid || '') !== String(uid)) return true; // 別的 UID 等載入它的時候再比對
      const t = top.get(h.global.role);
      return !t || (timeOf(h) > timeOf(t) && !isRecordIdenticalToLatest(t, h.global, h.chains, h.echoes));
    };
    const keep = history().filter((h) => isLocal(h) || (inCloud(h) ? (h.uploadStatus === 'duplicate' || !ids.has(String(h.dbId || h.id))) && held(h) : !ids.has(String(h.dbId || h.id))));
    /* 後端說重複、雲端最新一筆卻不是它：其實沒存進去，改回失敗，下次開網站會自動補傳 */
    for (const h of keep) if (h.uploadStatus === 'duplicate' && String(h.global.uid || '') === String(uid)) { h.uploadStatus = 'error'; h.dbId = null; }
    if (cloud.length || keep.length) { if (!write('ww_history', [...keep, ...cloud])) throw new Error(T('瀏覽器儲存空間已滿，請先匯出備份再清理', 'Browser storage is full')); write('ww_history_ts_' + uid, String(Date.now())); }
    return cloud.length;
  }
  async function upload(item) {
    const g = item.global;
    const payload = {
      oldId: item.dbId || '', uid: g.uid, player: g.player, role: g.role, weapon: g.weapon, chain: item.chains.filter(Boolean).length,
      notes: item.echoes.map((e) => (e.note || '').replace(/,/g, ' ')).join(','), imageUrl: item.url,
    };
    item.echoes.forEach((e, i) => {
      payload[`e${i + 1}c`] = e.cost;
      payload[`e${i + 1}m`] = e.main2 ? `${e.main1},${e.main2}` : e.main1;
      payload[`e${i + 1}s`] = (e.subs || []).map((s) => s.name + s.val).join(',');
    });
    try {
      const ctrl = new AbortController(), timer = setTimeout(() => ctrl.abort(), 45e3); let json;
      try { json = await (await fetch(getMainApiUrl(), { method: 'POST', body: JSON.stringify(payload), signal: ctrl.signal })).json(); } catch (e) { throw e.name === 'AbortError' ? new Error(T('雲端太久沒回應', 'The cloud did not respond')) : e; } finally { clearTimeout(timer); }
      if (json.result !== 'success' && json.result !== 'duplicate') throw new Error(json.error || json.message || 'API error');
      if (json.dbId) item.dbId = json.dbId;
      item.uploadStatus = json.result;
    } catch (e) { item.uploadStatus = 'error'; save(item); throw e; }
    return save(item);
  }

  /* ---- 每日備份（沿用舊測試版的資料庫，之前的備份還在） ---- */
  const SKIP = /^(ww_wc$|ww_zh_db_cache|ww_matrix_seasons_cache|gzbeta_)/i;
  function store(mode, run) {
    return new Promise((resolve, reject) => {
      const open = indexedDB.open('gamezh-beta', 1);
      open.onupgradeneeded = () => open.result.createObjectStore('snapshots', { keyPath: 'id' });
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const tx = open.result.transaction('snapshots', mode), req = run(tx.objectStore('snapshots'));
        tx.oncomplete = () => { open.result.close(); resolve(req && req.result); };
        tx.onerror = tx.onabort = () => { open.result.close(); reject(tx.error); };
      };
    });
  }
  function dump() {
    const data = {};
    for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (!SKIP.test(k)) data[k] = localStorage.getItem(k); }
    return data;
  }
  const backups = async () => (await store('readonly', (s) => s.getAll())).sort((a, b) => b.ts - a.ts);
  async function backup(reason) {
    const data = dump(), keys = Object.keys(data);
    const snap = { id: 's' + Date.now(), ts: Date.now(), reason, keys: keys.length, size: keys.reduce((n, k) => n + 2 * (k.length + data[k].length), 0), data, from: 'beta' };
    await store('readwrite', (s) => s.put(snap));
    const all = await backups(), auto = all.filter((s) => s.reason === 'auto').slice(3), other = all.filter((s) => s.reason !== 'auto').slice(5);
    if (auto.length + other.length) await store('readwrite', (s) => { [...auto, ...other].forEach((x) => s.delete(x.id)); });
    return snap;
  }
  function apply(data) {
    for (const k of Object.keys(dump())) if (!(k in data)) localStorage.removeItem(k);
    for (const k in data) localStorage.setItem(k, data[k]);
  }
  async function restore(id) {
    const snap = await store('readonly', (s) => s.get(id));
    if (!snap) throw new Error(T('找不到這份備份', 'Backup not found'));
    await backup('before-restore');
    apply(snap.data);
  }
  async function importFile(text) {
    const parsed = JSON.parse(text), data = parsed.data;
    if (parsed.app !== 'gamezh' || !data || typeof data !== 'object' || Object.values(data).some((v) => typeof v !== 'string')) throw new Error(T('這不是 GAMEZH 的備份檔', 'Not a GAMEZH backup file'));
    await backup('before-restore');
    apply(data);
  }
  /* 重置。prefs：只清新版自己的設定；all：先備份再清空這個網站在瀏覽器裡的資料；wipe：連備份一起刪 */
  const dropDb = (name) => new Promise((resolve) => { const r = indexedDB.deleteDatabase(name); r.onsuccess = r.onerror = r.onblocked = resolve; });
  async function reset(kind) {
    if (kind === 'prefs') { for (const k of Object.keys(localStorage)) if (/^gzbeta_/.test(k) && !/^gzbeta_(snap_last$|friends|pass$)/.test(k)) localStorage.removeItem(k); localStorage.removeItem('ww_lang'); return; }
    if (kind === 'all') await backup('before-reset'); // 備份失敗就會中斷，不會清掉資料
    localStorage.clear(); sessionStorage.clear();
    await dropDb('gamezh-beta-rank');
    if (kind === 'wipe') await dropDb('gamezh-beta');
  }
  const inCloud = (h) => ['success', 'duplicate'].includes(h.uploadStatus); // duplicate：雲端已經有同一筆
  /* 資料沒問題卻還沒上傳成功的（斷線、逾時、關太快），可以直接補傳 */
  const canUpload = (h) => !isLocal(h) && !inCloud(h) && !['demo', 'app'].includes(h.uploadStatus) && /^\d{9}$/.test(String(h.global.uid || '')) && g_weightNames.includes(h.global.role) && h.echoes.length > 0 && h.echoes.every((e) => e.main1 && (e.subs || []).length) && !hasErrors(h.echoes);
  /* 目前 UID 的紀錄有幾筆在雲端、幾筆只在這台裝置；todo：最新一筆還沒存到雲端的角色；ts：上次從雲端讀取的時間 */
  function cloud() { const list = history().filter((h) => String(h.global.uid || '') === GZ.uid()), up = list.filter(inCloud).length; return { up, local: list.length - up, todo: roster(GZ.uid()).filter((h) => !inCloud(h) && !['app', 'demo'].includes(h.uploadStatus)), ts: +read('ww_history_ts_' + GZ.uid(), 0) || 0 }; }
  function dailyBackup() {
    if (Date.now() - read('gzbeta_snap_last', 0) < 20 * 36e5 || !localStorage.getItem('ww_history')) return;
    backup('auto').then(() => write('gzbeta_snap_last', Date.now())).catch(() => {});
  }

  Object.assign(GZ, { T, read, write, sleep, api, loadWeights, loadIcons, history, roster, isLocal, timeOf, newest, save, remove, fromRow, syncUid, upload, backups, backup, restore, importFile, dump, reset, cloud, inCloud, canUpload, dailyBackup });
})();

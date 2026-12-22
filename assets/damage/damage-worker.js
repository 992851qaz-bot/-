/* 傷害表的計算執行緒：Pyodide 跑 HUD 同一份 WWUID 引擎，並直接向 WWUID 的 GitHub 倉庫檢查更新。
   每個更新檔都用 git 的 SHA-1 核對，對不上就整批不採用，繼續用原本的資料。 */
'use strict';
const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.29.5/full/';
const REPO = 'MoonShadow1976/WutheringWavesUID';
const TREE_URL = `https://api.github.com/repos/${REPO}/git/trees/master?recursive=1`;
const SOURCES = [`https://raw.githubusercontent.com/${REPO}/master/`, `https://cdn.jsdelivr.net/gh/${REPO}@master/`];
const CHECK_EVERY = 2 * 86400e3; // 和 HUD 一樣兩天檢查一次
const HOME = '/engine/wwuid_engine/';
const PY = ['wwuid_engine.py', 'ww_static_data.py', 'damage_trial.py', 'opencc.py', 'zh.json', 'web_bridge.py'];
const V = new URL(self.location.href).search; // 換版時整組檔案一起換，不會新舊混用
const encoder = new TextEncoder();
let py, call, base, allow, overlay, viewId = 0;

const say = (text) => postMessage({ type: 'status', text });
let pack = null; // 直接開啟本機檔案時不能 fetch，改由主頁把 offline.js 的內容傳進來
const local = async (path) => pack ? new Response(Uint8Array.from(atob(pack[path]), (c) => c.charCodeAt(0))) : fetch(path + V).then((r) => { if (!r.ok) throw new Error(`讀取 ${path} 失敗（${r.status}）`); return r; });

/* ---- 更新檔存在 IndexedDB，下次開啟不用重新下載 ---- */
function db(mode, run) {
  return new Promise((resolve, reject) => {
    const open = indexedDB.open('gamezh-wwuid', 1);
    open.onupgradeneeded = () => open.result.createObjectStore('kv');
    open.onerror = () => reject(open.error);
    open.onsuccess = () => {
      const tx = open.result.transaction('kv', mode);
      const request = run(tx.objectStore('kv'));
      tx.oncomplete = () => { open.result.close(); resolve(request.result); };
      tx.onerror = tx.onabort = () => { open.result.close(); reject(tx.error); };
    };
  });
}
const loadOverlay = () => db('readonly', (s) => s.get('overlay')).catch(() => null);
const saveOverlay = (value) => db('readwrite', (s) => s.put(value, 'overlay')).then(() => true, () => false);

async function gitSha(bytes) {
  const head = encoder.encode(`blob ${bytes.length}\0`);
  const all = new Uint8Array(head.length + bytes.length);
  all.set(head); all.set(bytes, head.length);
  return [...new Uint8Array(await crypto.subtle.digest('SHA-1', all))].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function put(path, bytes) {
  const full = HOME + path;
  py.FS.mkdirTree(full.slice(0, full.lastIndexOf('/')));
  py.FS.writeFile(full, bytes);
}

/* 在內建資料上套用更新：overlay = {checked, updated, files:{路徑: {sha, bytes}}, removed:[路徑]} */
function applyOverlay(value) {
  for (const [path, file] of Object.entries(value.files)) put(path, file.bytes);
  for (const path of value.removed) if (py.FS.analyzePath(HOME + path).exists) py.FS.unlink(HOME + path);
}

async function download(path, sha) {
  for (const source of SOURCES) {
    try {
      const response = await fetch(source + encodeURI(path), { cache: 'no-cache' });
      if (!response.ok) continue;
      const bytes = new Uint8Array(await response.arrayBuffer());
      if (await gitSha(bytes) === sha) return bytes;
    } catch (e) { /* 換下一個來源 */ }
  }
  throw new Error(`下載失敗：${path}`);
}

/* 向 WWUID 檢查更新；回傳新的 overlay，沒有變動時只更新檢查時間 */
async function fetchUpdate() {
  const response = await fetch(TREE_URL, { headers: { Accept: 'application/vnd.github+json' } });
  if (response.status === 403 || response.status === 429) throw new Error('GitHub 查詢次數已達上限，請一小時後再試');
  if (!response.ok) throw new Error(`GitHub 回應 ${response.status}`);
  const body = await response.json();
  if (body.truncated) throw new Error('GitHub 檔案清單不完整');
  const wanted = {};
  for (const item of body.tree) if (item.type === 'blob' && allow.test(item.path) && item.path !== 'WutheringWavesUID/utils/map/1.json') wanted[item.path] = item.sha;
  if (Object.keys(wanted).length < 300) throw new Error('WWUID 的檔案結構改變了');

  const old = overlay ? overlay.files : {};
  const files = {}, missing = [];
  for (const [path, sha] of Object.entries(wanted)) {
    if (base.files[path] === sha) continue;
    if (old[path] && old[path].sha === sha) files[path] = old[path];
    else missing.push([path, sha]);
  }
  let done = 0;
  const total = missing.length;
  await Promise.all(Array.from({ length: 8 }, async () => {
    while (missing.length) {
      const [path, sha] = missing.shift();
      files[path] = { sha, bytes: await download(path, sha) };
      say(`正在更新 WWUID 資料（${++done}／${total}）…`);
    }
  }));
  const removed = Object.keys(base.files).filter((path) => !(path in wanted));
  const before = JSON.stringify([Object.entries(old).map(([p, f]) => p + f.sha).sort(), (overlay ? overlay.removed : []).slice().sort()]);
  const after = JSON.stringify([Object.entries(files).map(([p, f]) => p + f.sha).sort(), removed.slice().sort()]);
  return { changed: before !== after, value: { checked: Date.now(), updated: before === after && overlay ? overlay.updated : Date.now(), base: base.updated, files, removed } };
}

const info = () => {
  const changed = overlay && (Object.keys(overlay.files).length || overlay.removed.length);
  const pad = (n) => String(n).padStart(2, '0');
  const d = changed ? new Date(overlay.updated) : null;
  return { updated: d ? `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}` : base.updated,
    checked: overlay ? overlay.checked : 0 };
};

async function boot(useOverlay) {
  say('正在載入計算引擎（第一次約 8 MB，之後會快很多）…');
  importScripts(PYODIDE + 'pyodide.js');
  const [runtime, zip, list, ...sources] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE }), local('wwuid.zip').then((r) => r.arrayBuffer()), local('wwuid.json').then((r) => r.json()),
    ...PY.map((name) => local('py/' + name).then((r) => r.text())),
  ]);
  py = runtime; base = list;
  py.FS.mkdirTree(HOME); py.FS.mkdirTree('/app_py');
  py.unpackArchive(zip, 'zip', { extractDir: HOME });
  PY.forEach((name, i) => py.FS.writeFile('/app_py/' + name, sources[i]));
  overlay = useOverlay ? await loadOverlay() : null;
  if (overlay && overlay.base !== base.updated) overlay = null; // 網站換了新的內建資料，更新檔從頭比對
  if (overlay) applyOverlay(overlay);
  say('正在準備角色資料…');
  py.runPython("import sys; sys.path.insert(0, '/app_py'); sys.dont_write_bytecode = True; import web_bridge");
  allow = new RegExp(py.runPython('import wwuid_engine; wwuid_engine._ALLOW_RE.pattern'));
  call = (method, data) => JSON.parse(py.runPython('web_bridge.call')(method, JSON.stringify(data === undefined ? null : data)));
  const started = call('start');
  postMessage({ type: 'ready', roles: started.roles, info: info() });
}

/* 檢查更新；有變動就請主頁重開計算執行緒，載入新資料 */
async function check(force) {
  if (!force && overlay && Date.now() - overlay.checked < CHECK_EVERY) return;
  try {
    const { changed, value } = await fetchUpdate();
    if (!await saveOverlay(value) && changed) throw new Error('瀏覽器不允許儲存更新檔，先用內建資料'); // 不重開，否則會一直重複更新
    overlay = changed ? overlay : value;
    postMessage({ type: 'checked', changed, info: info() });
  } catch (e) {
    postMessage({ type: 'checked', changed: false, error: String(e.message || e), info: info() });
  }
}

/* 先回傳目前這一組，圖表要的其他組合分段補算；中途有新條件就放棄舊的 */
async function view(state) {
  const id = ++viewId;
  let result = call('view', state);
  postMessage({ type: 'view', seq: state.seq, view: result });
  if (!result.pending) return;
  if (state.quick) await new Promise((r) => setTimeout(r, 120)); // 拖拉桿時等停下來再補算
  while (id === viewId) {
    const left = call('work', 60);
    if (!left) {
      result = call('view', state);
      postMessage({ type: 'view', seq: state.seq, view: result });
      if (!result.pending) return;
    }
    await new Promise((r) => setTimeout(r, 0));
  }
}

onmessage = async ({ data }) => {
  try {
    if (data.type === 'boot') { pack = data.pack; await boot(data.overlay); }
    else if (data.type === 'check') await check(data.force);
    else if (data.type === 'forget') { await db('readwrite', (s) => s.delete('overlay')).catch(() => {}); postMessage({ type: 'forgotten' }); }
    else if (data.type === 'match') postMessage({ type: 'match', names: call('match', data.names) });
    else if (data.type === 'load') { viewId++; postMessage({ type: 'load', seq: data.seq, data: call('load', data) }); }
    else if (data.type === 'view') await view(data.state);
  } catch (e) {
    postMessage({ type: 'error', stage: data.type, text: String(e.message || e).trim().split('\n').pop() });
  }
};

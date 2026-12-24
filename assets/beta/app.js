/* 路由、頂列、圖片辨識、編輯試算、快速搜尋 */
(function () {
  'use strict';
  const { T, rank, ui, pages } = GZ;
  const { esc, $, icon, fmt, roleName, stat, statKey, avatar, splitCost, grade, evaluate, echoText, totalText, deltaText, isWw, tiersOf, toast, dialog, confirmBox } = ui;
  const BLOCKED = '714034316', errors = [];
  addEventListener('error', (e) => { if (e.message) errors.push(e.message + ' @' + (e.filename || '').split('/').pop() + ':' + e.lineno); });
  addEventListener('unhandledrejection', (e) => errors.push(String((e.reason && e.reason.message) || e.reason)));

  GZ.uid = () => {
    const saved = String(GZ.read('gzbeta_uid', '') || '');
    if (saved) return saved;
    const h = GZ.history().find((x) => /^\d{9}$/.test(String(x.global.uid)));
    return h ? String(h.global.uid) : '';
  };
  const setUid = (uid) => GZ.write('gzbeta_uid', JSON.stringify(uid));
  GZ.autoRank = () => GZ.read('gzbeta_autorank', navigator.connection && navigator.connection.saveData ? 0 : 1) !== 0;
  GZ.rankText = (p) => (p ? T(`正在下載全服資料：${ui.int(p.count)} 筆，${fmt(p.bytes / 1048576, 0)} MB`, `Loading server data: ${ui.int(p.count)} records`) : T('正在準備全服資料…', 'Preparing server data…'));

  /* ---- 外觀：beta.html 開頭會先套一次，避免閃一下深色 ---- */
  GZ.theme = () => { const v = GZ.read('gzbeta_theme', 'dark'); return ['light', 'auto'].includes(v) ? v : 'dark'; };
  const sysLight = matchMedia('(prefers-color-scheme: light)');
  function paintTheme() {
    const light = GZ.theme() === 'light' || (GZ.theme() === 'auto' && sysLight.matches);
    document.documentElement.dataset.theme = light ? 'light' : 'dark';
    $('meta[name=theme-color]').content = light ? '#f4f5f7' : '#111317';
  }
  sysLight.addEventListener('change', () => { paintTheme(); if (ready) GZ.hooks.refresh(); });

  /* ---- 路由 ---- */
  const NAV = [['', 'users', '我的角色', 'Roster'], ['plan', 'target', '養成', 'Planner'], ['rank', 'trophy', '排行', 'Ranking'], ['library', 'grid', '聲骸庫', 'Library'], ['teams', 'team', '編隊', 'Teams'], ['sim', 'dice', '模擬', 'Simulator'], ['awards', 'medal', '成就獎勵', 'Rewards'], ['more', 'more', '備份設定', 'Settings']];
  /* 直接開到角色的某個分頁：用正在看的角色，沒有的話用分數最高的 */
  const TOOL_TABS = [['report', 'check', '診斷建議', 'Report'], ['compare', 'bars', '和大家比', 'Compare'], ['damage', 'bolt', '傷害表', 'Damage'], ['dps', 'clock', 'DPS 循環', 'DPS'], ['share', 'image', '圖片／GIF', 'Images and GIF']];
  let lastId = '';
  const bestId = () => { const list = GZ.roster(GZ.uid()); if (lastId && find(lastId)) return lastId; const top = list.map((h) => [h.id, evaluate(h).pct]).sort((a, b) => b[1] - a[1])[0]; return top ? String(top[0]) : 'demo'; };
  const find = (id) => (id === 'demo' ? pages.DEMO : GZ.history().find((h) => String(h.id) === id));
  function route() {
    const [path, query = ''] = location.hash.replace(/^#\/?/, '').split('?'), [page = '', id = '', tab = 'report'] = path.split('/');
    return { page, id: decodeURIComponent(id), tab, query: Object.fromEntries(new URLSearchParams(query)), key: path };
  }
  const TITLE = document.title; // 首頁用 beta.html 寫好的標題，搜尋結果才會一致
  let ready = false, failed = '', shown = '', job = null;
  function render() {
    const r = route(), main = $('#main'), active = r.page === 'c' ? '' : r.page;
    document.documentElement.lang = g_lang === 'en' ? 'en' : 'zh-Hant-TW';
    $('#nav').innerHTML = `<a class="logo" href="#/">GAMEZH<small>${T('測試版', 'Beta')}</small></a>${NAV.map(([p, ic, zh, en], i) => `<a class="item${i > 3 ? ' wide' : ''}" href="#/${p}"${p === active ? ' aria-current="page"' : ''}>${icon(ic)}${T(zh, en)}</a>`).join('')}<button type="button" class="item wide" data-act="feedback">${icon('flag')}${T('回報', 'Report')}</button><button type="button" class="item thin" data-act="all">${icon('more')}${T('全部', 'All')}</button>`;
    if (!ready) { main.innerHTML = failed ? `<div class="empty"><p>${T('評分資料載入失敗：', 'Could not load scoring data: ')}${esc(failed)}</p><button type="button" class="btn pri" data-act="reload">${T('再試一次', 'Retry')}</button></div>` : `<p class="boot">${T('正在載入評分資料…', 'Loading scoring data…')}</p>`; return; }
    const item = r.page === 'c' ? find(r.id) : null;
    if (item) {
      if (item.id !== 'demo') { lastId = String(item.id); if (!GZ.tools.sim.subs.length) GZ.tools.sim.role = ui.canScore(item.global.role) ? item.global.role : GZ.tools.sim.role; }
      g_globalData = item.global; g_chains = item.chains; g_echoesData = item.echoes; g_currentUserUid = String(item.global.uid || '');
      g_selectedBuildIdx = ui.evaluateZh(item).index || 0;
      if (rank.info === null && !rank.loading && !rank.error && r.tab !== 'damage' && GZ.autoRank()) setTimeout(loadRank, 50);
    }
    if (r.page === 'c' && r.tab === 'damage' && shown === r.key && $('#damage')) return strip(r); // 傷害表自己管理畫面
    const focus = document.activeElement && document.activeElement.id, caret = focus && document.activeElement.selectionStart;
    const slid = shown === r.key ? [...main.querySelectorAll('.deck > .b-echoes')].map((x) => x.scrollLeft) : [];
    main.innerHTML = jobBar() + (r.page === 'c' ? (item ? GZ.character(item, r.tab) : `<div class="empty"><p>${T('找不到這筆紀錄，可能已經被移除。', 'Record not found.')}</p><a class="btn" href="#/">${T('回到我的角色', 'Back to roster')}</a></div>`) : r.page === 'rank' ? pages.ranking(r.query) : r.page === 'library' ? pages.library(r.query) : r.page === 'awards' ? GZ.rewards.page(r.id) : r.page === 'guide' ? GZ.guide.page() : r.page === 'plan' ? GZ.plan.page() : r.page === 'teams' ? GZ.tools.teams() : r.page === 'sim' ? GZ.tools.simulator() : r.page === 'more' ? pages.more() : pages.home());
    if (r.page === 'rank' && rank.info === null && !rank.loading && !rank.error && GZ.autoRank()) setTimeout(loadRank, 50);
    if (slid.some(Boolean)) main.querySelectorAll('.deck > .b-echoes').forEach((x, i) => { if (slid[i]) x.scrollLeft = slid[i]; });
    strip(r);
    if (focus && focus !== 'main') { const el = document.getElementById(focus); if (el && el !== document.activeElement) { el.focus({ preventScroll: true }); if (caret != null && el.setSelectionRange) el.setSelectionRange(caret, caret); } }
    if (item && r.tab === 'damage') mountDamage();
    if (shown !== r.key) { if (shown) { scrollTo(0, 0); } shown = r.key; }
    document.title = item ? roleName(item.global.role) + '｜' + T('聲骸評分 - GAMEZH', 'Echo score - GAMEZH') : r.page && r.page !== 'c' ? T((NAV.find((n) => n[0] === r.page) || [0, 0, '新手教學'])[2], (NAV.find((n) => n[0] === r.page) || [0, 0, 0, 'Guide'])[3]) + '｜' + T('鳴潮聲骸評分 - GAMEZH', 'GAMEZH') : TITLE;
  }
  /* 角色切換列：在角色、排行、聲骸庫都能直接點頭像換人，停留在同一個分頁 */
  let stripHtml = '';
  function strip(r) {
    const list = ['c', 'rank', 'library'].includes(r.page) ? GZ.roster(GZ.uid()) : [], cur = r.page === 'c' ? r.id : '', item = cur && find(cur), role = item ? item.global.role : r.page === 'rank' ? pages.view.role || r.query.role : pages.lib.role;
    const html = list.length < 2 ? '' : list.map((h) => ({ h, ev: evaluate(h) })).sort((a, b) => b.ev.pct - a.ev.pct).map(({ h, ev }) => {
      const n = h.global.role, to = r.page === 'c' ? `#/c/${encodeURIComponent(h.id)}/${r.tab}` : r.page === 'rank' ? '#/rank?role=' + encodeURIComponent(n) : '#/library?role=' + encodeURIComponent(n);
      return `<a href="${to}"${n === role ? ' aria-current="true"' : ''} title="${esc(roleName(n))}">${avatar(n, 'b-av b-s')}<span>${esc(roleName(n))}<small class="${grade(ev.pct).cls}">${ev.missing ? '–' : totalText(ev.pct, 0)}</small></span></a>`; }).join('');
    const el = $('#strip');
    if (html !== stripHtml) { const x = el.scrollLeft; stripHtml = html; el.innerHTML = html; el.hidden = !html; el.scrollLeft = x; const on = el.querySelector('[aria-current]'); if (!on && r.page === 'library') el.scrollLeft = 0; if (on) el.scrollLeft = Math.max(0, on.offsetLeft - el.clientWidth / 2 + on.offsetWidth / 2); }
  }
  function allTools() {
    const id = encodeURIComponent(bestId()), go = (href, ic, t) => `<a href="${href}" data-close>${icon(ic)}<span>${t}</span></a>`;
    dialog(T('全部功能', 'All features'), `<div class="allg">${NAV.map(([p, ic, zh, en]) => go('#/' + p, ic, T(zh, en))).join('')}${TOOL_TABS.map(([t, ic, zh, en]) => go(`#/c/${id}/${t}`, ic, T(zh, en))).join('')}${go('#/guide', 'check', T('新手教學', 'Guide'))}<button type="button" data-value="feedback">${icon('flag')}<span>${T('回報問題', 'Report a problem')}</span></button><button type="button" data-value="palette">${icon('search')}<span>${T('搜尋', 'Search')}</span></button></div>`, { cls: 'sheet', onOpen: (el) => { el.addEventListener('click', (e) => { const a = e.target.closest('a[href]'); if (a) { e.preventDefault(); el.dataset.go = a.getAttribute('href'); } }, true); el.addEventListener('close', () => { go2 = el.dataset.go || ''; }); } }).then((v) => { if (go2) location.hash = go2; else if (v) acts[v](); go2 = ''; });
  }
  let go2 = '';
  let queued = 0;
  let composing = false, held = false; // 注音等輸入法選字途中不能重畫，否則正在組的字會被打斷
  addEventListener('compositionstart', () => { composing = true; });
  addEventListener('compositionend', (e) => { composing = false; search(e.target); if (held) { held = false; GZ.hooks.refresh(); } });
  GZ.hooks.refresh = () => { if (composing) { held = true; return; } if (!queued) queued = requestAnimationFrame(() => { queued = 0; render(); }); };
  addEventListener('hashchange', render);

  function top() {
    $('#top').innerHTML = `<form data-form="go"><label class="sr" for="go">${T('UID 或圖片網址', 'UID or image link')}</label><input class="in" id="go" name="q" autocomplete="off" placeholder="${T('輸入 UID，或貼上角色圖網址', 'UID or image link')}"><button class="btn">${T('分析', 'Go')}</button><button type="button" class="btn helpb" data-act="gd-open" >${T('網址怎麼來', 'Get a link')}</button></form>
      <div class="state"><span class="wide">${GZ.modeSwitch()}</span><button type="button" class="btn thin" data-act="score-mode" data-mode="${isWw() ? 'zh' : 'ww'}" aria-label="${T(`評分標準：${isWw() ? 'WWUID' : 'GAME ZH'}，點一下切換`, `Scoring: ${isWw() ? 'WWUID' : 'GAME ZH'}. Tap to switch`)}">${isWw() ? 'WWUID' : 'GAME ZH'}${icon('sync')}</button><button type="button" class="btn wide" data-act="palette">${icon('search')}<span class="txt">${T('搜尋', 'Search')} <span class="b-mut">Ctrl K</span></span></button></div>`;
  }

  /* ---- 傷害表：直接用現有模組，只載入一次 ---- */
  let damageRoot = null;
  const script = (src) => new Promise((resolve, reject) => { const s = document.createElement('script'); s.src = src; s.onload = resolve; s.onerror = () => { s.remove(); reject(new Error(T('程式載入失敗，請檢查網路', 'Script failed to load'))); }; document.head.append(s); });
  async function mountDamage() {
    const slot = $('#damage');
    try {
      if (!window.GZDamage) {
        slot.innerHTML = `<p class="empty">${T('正在載入傷害表…', 'Loading damage table…')}</p>`;
        if (!$('#damage-css')) { const l = document.createElement('link'); l.rel = 'stylesheet'; l.id = 'damage-css'; l.href = 'assets/damage/damage.css?v=3'; document.head.append(l); }
        await script('assets/beta/damage.js?v=4');
      }
      if (!damageRoot) damageRoot = document.createElement('div');
      const now = $('#damage');
      if (!now) return;
      now.replaceChildren(damageRoot);
      GZDamage.open(damageRoot);
    } catch (e) { slot.innerHTML = `<p class="empty">${esc(e.message)}</p>`; }
  }

  /* ---- 全服資料 ---- */
  function loadRank(force) {
    const p = rank.load(force === true);
    GZ.hooks.refresh();
    p.then(() => { GZ.clearRankCache(); GZ.hooks.refresh(); }, () => GZ.hooks.refresh());
  }
  GZ.hooks.rankProgress = (p) => { const el = $('#rank-text'); if (el) el.textContent = GZ.rankText(p); };
  GZ.hooks.rankReady = () => { GZ.clearRankCache(); GZ.hooks.refresh(); };

  /* ---- 進度列 ---- */
  const jobBar = () => (job ? `<div class="job" role="status"><span id="job-text">${esc(job.text)}</span><span class="b-bar"><i id="job-bar" style="width:${job.pct}%"></i></span></div>` : '');
  function progress(text, pct) {
    if (!job) return;
    const step = /分析聲骸 (\d)/.exec(text);
    job.text = text; job.pct = Math.max(job.pct, pct || (step ? 30 + step[1] * 13 : /OCR/.test(text) ? 12 : /圖示/.test(text) ? 20 : /基本資料/.test(text) ? 28 : 5));
    if ($('#job-text')) { $('#job-text').textContent = job.text; $('#job-bar').style.width = job.pct + '%'; } else render();
  }
  GZ.hooks.progress = progress;
  async function withJob(text, run) {
    if (job) return toast(T('上一個分析還在進行', 'Still working on the last one'));
    job = { text, pct: 3 };
    if (route().tab === 'damage' && route().page === 'c') location.hash = '#/'; else render();
    try { return await run(); } catch (e) { toast(e.message || String(e), 'bad'); } finally { job = null; render(); }
  }

  /* ---- 輸入：UID 或圖片網址 ---- */
  function submit(text) {
    const q = text.trim(), link = GZ.guide.extract(q), uid = (/^(?:UID)?[\s:：]*(\d{9})$/i.exec(q) || [])[1];
    if (uid) return uid === BLOCKED ? toast(T('這個 UID 目前無法查詢', 'This UID is unavailable'), 'bad') : openUid(uid);
    if (link) return analyze(link);
    if (/^\d+$/.test(q)) toast(T(`UID 要剛好 9 位數，你輸入了 ${q.length} 位`, 'A UID has exactly 9 digits'), 'bad');
    else GZ.guide.open(q ? GZ.guide.reason(q) : '');
    return false;
  }
  GZ.submit = submit;
  const openUid = (uid) => withJob(T(`正在讀取 UID ${uid} 的紀錄…`, `Loading UID ${uid}…`), async () => {
    const n = await GZ.syncUid(uid);
    if (!n) { GZ.guide.open(T(`UID ${uid} 還沒有分析過的紀錄。先照下面的步驟貼一張角色圖，之後就能用 UID 載入。`, `No records for UID ${uid} yet. Paste a character image first.`)); return; }
    setUid(uid); location.hash = '#/';
    toast(T(`已載入 ${n} 筆紀錄`, `${n} records loaded`), 'ok');
  });

  async function askRole(name, seen = {}) {
    const first = seen.score && seen.score[0] > .35 ? seen.list.slice(0, 3) : [], btn = (n) => `<button type="button" class="btn" data-value="${esc(n)}">${avatar(n, 'b-av b-s')}${esc(roleName(n))}</button>`;
    const v = await dialog(T('這是哪個角色？', 'Which character is this?'), `<p style="margin-bottom:10px">${T('資料都讀好了，只差角色名稱。選好就會存檔並上傳。', 'Everything else is read. Pick the character to save and upload.')}</p>${seen.pic ? `<img src="${seen.pic}" alt="${T('圖片上的名字', 'Name on the image')}" style="border-radius:8px;height:64px;margin-bottom:14px">` : ''}${first.length ? `<p class="b-mut">${T('最像的', 'Best matches')}</p><div class="opts" style="margin:6px 0 16px">${first.map(btn).join('')}</div>` : ''}<div class="opts">${ui.roleList().filter((n) => !first.includes(n)).map(btn).join('')}</div>`);
    return v || '';
  }
  GZ.hooks.pickWeapon = async (name, list) => {
    const names = (list || []).map((w) => (typeof w === 'string' ? w : w.name || w.zh || (w.weapon && (w.weapon.name || w.weapon)) || '')).filter((x) => typeof x === 'string' && x);
    const v = await dialog(T('確認武器', 'Confirm weapon'), `<p style="margin-bottom:12px">${T(`圖片辨識到「${esc(name || '空白')}」，請選正確的武器。`, `Read as "${esc(name)}". Pick the right weapon.`)}</p><div class="opts">${[...new Set(names)].slice(0, 60).map((n) => `<button type="button" class="btn" data-value="${esc(n)}">${esc(n)}</button>`).join('')}</div>`);
    return v || null;
  };
  async function askUid(role, uid) {
    for (;;) {
      const box = dialog(T('確認 UID', 'Confirm UID'), `<form method="dialog"><p style="margin-bottom:12px">${T(`${role ? esc(role) + '的圖' : '這張圖'}容易讀錯 UID，請確認。`, 'The UID on this image is easy to misread. Please check it.')}</p><input class="in" name="u" id="ask-uid" inputmode="numeric" maxlength="9" value="${esc(uid)}" aria-label="UID"><div class="b-row end" style="margin-top:16px"><button type="button" class="btn" data-close>${T('取消分析', 'Cancel')}</button><button class="btn pri" value="ok">${T('確認', 'Confirm')}</button></div></form>`, { cls: 'small' });
      const input = $('#ask-uid', box.el), ok = await box;
      if (ok !== 'ok') return '';
      uid = input.value.trim();
      if (/^\d{9}$/.test(uid)) return uid;
      toast(T('UID 要剛好 9 位數', 'A UID has exactly 9 digits'), 'bad');
    }
  }
  /* 圖片左上角的角色名：算出有幾個字，再和名單裡同字數的名字比字形。差距夠明顯才直接採用，不然排序後給玩家選 */
  function readName(image) {
    const S = 32, k = image.width / 1920, cut = document.createElement('canvas'), W = 360, H = 86;
    cut.width = W; cut.height = H; const c = cut.getContext('2d', { willReadFrequently: true }); c.drawImage(image, 66 * k, 10 * k, W * k, H * k, 0, 0, W, H);
    const ink = (ctx, w, h) => { const d = ctx.getImageData(0, 0, w, h).data; return (x, y) => { const o = (y * w + x) * 4; return Math.min(d[o], d[o + 1], d[o + 2]); }; };
    const box = (at, w, h, lim, gap) => { let l = -1, r = -1, t = h, b = -1; for (let x = 0; x < w; x++) { let hit = false; for (let y = 0; y < h; y++) if (at(x, y) > lim) { hit = true; if (l < 0 || x - r <= gap) { t = Math.min(t, y); b = Math.max(b, y); } } if (hit) { if (l < 0) l = x; else if (x - r > gap) break; r = x; } } return l < 0 ? null : { x: l, y: t, w: r - l + 1, h: b - t + 1 }; };
    const shape = (src, a, n) => { const v = document.createElement('canvas'); v.width = S * n; v.height = S; const x = v.getContext('2d', { willReadFrequently: true }); x.filter = 'blur(1px)'; x.drawImage(src, a.x, a.y, a.w, a.h, 0, 0, S * n, S); const d = x.getImageData(0, 0, S * n, S).data, out = []; let sum = 0; for (let i = 0; i < d.length; i += 4) { out.push(d[i]); sum += d[i]; } const m = sum / out.length; let q = 0; for (let i = 0; i < out.length; i++) { out[i] -= m; q += out[i] ** 2; } q = Math.sqrt(q) || 1; return out.map((e) => e / q); };
    const a = box(ink(c, W, H), W, H, 190, 16), none = { name: '', count: 0, list: [], pic: cut.toDataURL() };
    if (!a || a.h < 28) return none;
    const count = Math.max(1, Math.round(a.w / 54)), mine = shape(cut, a, count), t = document.createElement('canvas'); t.width = 420; t.height = 90;
    const x = t.getContext('2d', { willReadFrequently: true });
    const list = ui.roleList().filter((n) => [...n].length === count).map((n) => {
      x.fillStyle = '#000'; x.fillRect(0, 0, 420, 90); x.fillStyle = '#fff'; x.font = '50px "Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif'; x.fillText(n, 10, 62);
      const b = box(ink(x, 420, 90), 420, 90, 120, 30); if (!b) return [n, 0]; const y = shape(t, b, count); return [n, mine.reduce((s, v, i) => s + v * y[i], 0)];
    }).sort((p, q) => q[1] - p[1]);
    const [p, q] = list; return { ...none, count, list: list.map((e) => e[0]), score: p && [p[1], q ? q[1] : 0], name: p && p[1] > .45 && p[1] - (q ? q[1] : 0) > .1 ? p[0] : '' };
  }
  GZ.readName = readName;
  const analyze = (url) => withJob(T('正在下載圖片…', 'Downloading image…'), async () => {
    const [image] = await Promise.all([loadImage(url), GZ.loadIcons(), window.Tesseract ? null : script('https://cdn.jsdelivr.net/npm/tesseract.js@5.0.3/dist/tesseract.min.js')]);
    await processImage(image);
    const g = g_globalData, echoes = g_echoesData, chains = g_chains;
    g._imageUrl = url;
    for (const e of echoes) { const c = splitCost(e); if (c.set) e.cost = `${c.cost}-${c.set}`; } // 簡繁兩個圖示範本長得一樣，統一存成繁體
    /* 角色名：字形比對有把握就用它（文字辨識會把「心」讀成別的角色）；兩邊都沒把握才問玩家 */
    const seen = readName(image), known = ui.roleList().includes(g.role);
    if (seen.name ? seen.name !== g.role : !known) {
      const near = known || g.role === '漂泊者' ? '' : g_weightNames.find((n) => [...new Set(g.role || '')].filter((c) => n.includes(c)).length >= 2);
      const role = seen.name || near || (progress(T('讀不出角色名稱，等你選擇…', 'Waiting for you to pick the character…'), 96), await askRole(g.role, seen));
      if (!role) return toast(T('沒有選角色，這次沒有存檔', 'No character chosen, nothing saved'));
      if (role !== g.role) { g.role = role; const w = await matchAndCorrectWeapon(g.weapon || '', role).catch(() => ''); if (w) g.weapon = w; }
    }
    let uid = String(g.uid || '').replace(/\D/g, '');
    if (uid.length !== 9 || ['露西', '麗貝卡'].includes(g.role)) uid = await askUid(uid.length === 9 ? g.role : '', uid);
    if (!uid) return toast(T('已取消，沒有存檔', 'Cancelled, nothing saved'));
    if (uid === BLOCKED) throw new Error(T('這個 UID 目前無法查詢', 'This UID is unavailable'));
    g.uid = uid;
    progress(T('正在比對雲端紀錄…', 'Checking past records…'), 96);
    try { await GZ.syncUid(uid, 10e3); } catch (e) { /* 讀不到雲端就用本機紀錄比對 */ }
    setUid(uid);
    const last = GZ.roster(uid).find((h) => h.global.role === g.role);
    if (last && isRecordIdenticalToLatest(last, g, chains, echoes)) { toast(T('和上一筆紀錄相同，直接打開', 'Same as your last record'), 'ok'); location.hash = `#/c/${last.id}/report`; return; }
    const item = GZ.save({ id: Date.now(), dbId: null, ts: new Date().toLocaleString(), url, global: g, chains, echoes, uploadStatus: hasErrors(echoes) ? 'wait_fix' : 'pending', hasUnsavedNote: false });
    location.hash = `#/c/${item.id}/report`;
    if (item.uploadStatus === 'wait_fix') return toast(T('有欄位沒讀清楚，請按「檢查並上傳」修正', 'Some fields need fixing before upload'), 'bad');
    toast(T('分析完成，正在存到雲端…', 'Done. Saving to the cloud…')); send(item); // 不等上傳，報告先給玩家看
  });
  const sending = new Set();
  async function send(item) {
    if (sending.has(item.id)) return; sending.add(item.id);
    item.uploadStatus = 'uploading'; GZ.save(item); GZ.hooks.refresh();
    try { await GZ.upload(item); const n = GZ.rewards.uploaded(item); GZ.hooks.refresh(); toast(T('已存到雲端', 'Saved to the cloud') + (n ? T(`，獲得 ${n} 積分`, `, +${n} points`) : ''), 'ok'); } catch (e) { toast(T('已存在這台裝置，但上傳失敗：', 'Saved here, but upload failed: ') + e.message, 'bad'); }
    finally { sending.delete(item.id); GZ.hooks.refresh(); }
  }

  /* 開網站時自動補傳先前沒傳成功的。後端會擋掉重複的，所以重傳是安全的 */
  let resending = false;
  async function resend() {
    const list = GZ.history().filter((h) => GZ.canUpload(h) && String(h.global.uid) !== BLOCKED).slice(0, 20); if (resending || sending.size || !list.length) return;
    resending = true; let ok = 0;
    for (const item of list) { try { await GZ.upload(item); GZ.rewards.uploaded(item); ok++; } catch (e) { break; } } // 一筆失敗多半是連線問題，下次再試
    resending = false; GZ.hooks.refresh();
    if (ok) toast(T(`已把先前沒傳成功的 ${ok} 筆補傳到雲端`, `Uploaded ${ok} earlier records`), 'ok');
  }
  addEventListener('online', () => { if (ready) resend(); });

  /* ---- 修改／試算：改一個詞條，分數馬上跟著變 ---- */
  function edit(item) {
    const work = JSON.parse(JSON.stringify(item)), before = evaluate(item), fixing = ['pending', 'wait_fix', 'error'].includes(item.uploadStatus);
    const keys = Object.keys(ui.COLS), sets = Object.keys(SONATA_ZH_TO_EN), short = (k) => k.replace('百分比', '');
    let at = Math.max(0, fixing ? work.echoes.findIndex((e) => hasErrors([e])) : GZ.weakest(before));
    let el = null;
    const box = dialog(fixing ? T('檢查並上傳', 'Review and upload') : T('修改／試算', 'Edit / try'), '<div id="ed"></div>', { onOpen: (x) => { el = x; draw(); } });
    function live() {
      const ev = evaluate(work), d = ev.pct - before.pct, r = ev.echoes[at];
      $('.live', el).innerHTML = `<span class="big num">${totalText(ev.pct)}</span><span class="badge ${grade(ev.pct).cls}">${grade(ev.pct).letter}</span><span class="${d > .05 ? 'b-good' : d < -.05 ? 'b-bad' : 'b-mut'}">${Math.abs(d) < .05 ? T('和原本相同', 'No change') : deltaText(d)}</span><span class="sub">${T('這顆', 'This echo')} ${echoText(r)}</span>`;
      el.querySelectorAll('[data-pts]').forEach((x) => { const s = work.echoes[at].subs[x.dataset.pts], v = ev.unit ? ev.unit(statKey(s), parseFloat(s.val) || 0, work.echoes[at]) * ev.k : 0; x.textContent = s.valid ? '+' + fmt(v) : '!'; });
    }
    function draw() {
      const e = work.echoes[at], c = splitCost(e), root = $('#ed', el);
      e.subs = e.subs || []; while (e.subs.length < 5) e.subs.push({ name: '', val: '', valid: false, blank: true });
      const opt = (v, cur, label = v) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(label || '—')}</option>`;
      root.innerHTML = `<div class="live" aria-live="polite"></div>
        ${fixing ? `<div class="ed" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))"><label><span class="b-mut">${T('角色', 'Character')}</span><select id="ed-role">${ui.roleList().includes(work.global.role) ? '' : opt('', '', T('請選擇', 'Choose'))}${ui.roleList().map((n) => opt(n, work.global.role, roleName(n))).join('')}</select></label><label><span class="b-mut">UID</span><input class="in" id="ed-uid" inputmode="numeric" maxlength="9" value="${esc(work.global.uid)}"></label><label><span class="b-mut">${T('武器', 'Weapon')}</span><input class="in" id="ed-weapon" value="${esc(work.global.weapon)}"></label><label><span class="b-mut">${T('共鳴鏈', 'Chain')}</span><select id="ed-chain">${[0, 1, 2, 3, 4, 5, 6].map((n) => opt(String(n), String(work.chains.filter(Boolean).length))).join('')}</select></label></div>` : ''}
        <nav class="b-tabs" style="margin:14px 0 0">${work.echoes.map((x, i) => `<a href="#" role="button" data-at="${i}"${i === at ? ' aria-current="true"' : ''}>${i + 1}. ${esc(splitCost(x).cost)}C${hasErrors([{ subs: (x.subs || []).filter((s) => !s.blank) }]) ? ' !' : ''}</a>`).join('')}</nav>
        <div class="ed"><div class="ln" style="grid-template-columns:5.500em minmax(0,1fr)"><select id="ed-cost" aria-label="Cost">${['4', '3', '1'].map((x) => opt(x, c.cost, x + 'C')).join('')}</select><select id="ed-set" aria-label="${T('套裝', 'Set')}">${[...new Set([c.set, ...sets])].map((s) => opt(s, c.set, sonataName(s))).join('')}</select></div>
        <div class="ln" style="grid-template-columns:minmax(0,1fr)"><select id="ed-m1" aria-label="${T('主詞條', 'Main stat')}">${[...new Set([e.main1, '暴擊', '暴擊傷害', '攻擊', '生命', '防禦', '共鳴效率', '治療效果加成', ...MAIN_NAME_LIST.filter((m) => /^..傷害加成$/.test(m))])].map((m) => opt(m, e.main1, ui.mainStat(m))).join('')}</select></div>
        ${e.subs.map((s, i) => { const k = s.blank ? '' : statKey(s), vals = tiersOf(k); return `<div class="ln"><select data-k="${i}" aria-label="${T(`第 ${i + 1} 條副詞條`, `Substat ${i + 1}`)}">${keys.includes(k) ? '' : opt('', '', s.name || T('（空白）', '(empty)'))}${keys.map((x) => opt(x, k, stat(x))).join('')}</select><select data-v="${i}" aria-label="${T('數值', 'Value')}">${vals.includes(s.val) ? '' : opt(s.val, s.val, s.val || '—')}${[...vals].reverse().map((v) => opt(v, s.val)).join('')}</select><span class="num" data-pts="${i}"></span></div>`; }).join('')}</div>
        <div class="b-row end" style="margin-top:18px"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button>${fixing ? `<button type="button" class="btn pri" id="ed-send">${T('儲存並上傳', 'Save and upload')}</button>` : `<button type="button" class="btn pri" id="ed-draft">${T('存成本機試算稿', 'Save as local draft')}</button>`}</div>`;
      live();
      root.oninput = (ev) => { const t = ev.target; if (t.id === 'ed-uid') work.global.uid = t.value.trim(); if (t.id === 'ed-weapon') work.global.weapon = t.value.trim(); };
      root.onchange = (ev) => {
        const t = ev.target;
        if (t.id === 'ed-role') work.global.role = t.value;
        else if (t.id === 'ed-chain') work.chains = work.chains.map((_, i) => i < +t.value);
        else if (t.id === 'ed-cost' || t.id === 'ed-set') { const n = $('#ed-cost', el).value, s = $('#ed-set', el).value; e.cost = s ? `${n}-${s}` : n; if (n !== c.cost) e.main2 = { 4: '攻擊150', 3: '攻擊100', 1: '生命2280' }[n]; }
        else if (t.id === 'ed-m1') e.main1 = t.value;
        else if (t.dataset.k) { const v = tiersOf(t.value); e.subs[t.dataset.k] = { name: short(t.value), val: v[v.length >> 1] || '', valid: !!v.length }; return redraw(t); }
        else if (t.dataset.v) { const s = e.subs[t.dataset.v]; s.val = t.value; s.valid = tiersOf(statKey(s)).includes(t.value); }
        live();
      };
      root.onclick = async (ev) => {
        const tab = ev.target.closest('[data-at]');
        if (tab) { ev.preventDefault(); at = +tab.dataset.at; return draw(); }
        const go = ev.target.closest('#ed-send, #ed-draft');
        if (!go) return;
        const out = JSON.parse(JSON.stringify(work));
        out.echoes.forEach((x) => { x.subs = (x.subs || []).filter((s) => !s.blank); });
        if (go.id === 'ed-draft') {
          GZ.save(Object.assign(out, { id: Date.now(), dbId: null, ts: new Date().toLocaleString(), uploadStatus: 'custom_local', isCustomRole: true, url: '' }));
          el.close('saved'); await box; location.hash = `#/c/${out.id}/report`; return toast(T('已存成試算稿，不會上傳', 'Draft saved. It is never uploaded.'), 'ok');
        }
        if (!/^\d{9}$/.test(String(out.global.uid))) return toast(T('UID 要剛好 9 位數', 'A UID has exactly 9 digits'), 'bad');
        if (!ui.roleList().includes(out.global.role)) return toast(T('請選擇角色', 'Choose a character'), 'bad');
        const bad = out.echoes.findIndex((x) => hasErrors([x]));
        if (bad >= 0) { at = bad; draw(); return toast(T(`第 ${bad + 1} 顆還有錯誤或重複的詞條`, `Echo ${bad + 1} still has invalid or duplicate stats`), 'bad'); }
        go.disabled = true; out.uploadStatus = 'pending'; GZ.save(out);
        el.close('saved'); await box; await send(out); render();
      };
    }
    function redraw(t) { const sel = `[data-k="${t.dataset.k}"]`; draw(); $(sel, el).focus(); }
  }

  /* ---- 快速搜尋（Ctrl K） ---- */
  function palette() {
    if ($('.pal')) return;
    const mine = GZ.roster(GZ.uid()), items = [
      ...mine.map((h) => ({ t: roleName(h.global.role), k: h.global.role + ' ' + lookupRoleEN(h.global.role), n: T('我的角色', 'My character'), av: h.global.role, go: `#/c/${encodeURIComponent(h.id)}/report` })),
      ...NAV.map(([p, ic, zh, en]) => ({ t: T(zh, en), k: zh + ' ' + en, n: T('頁面', 'Page'), ic, go: '#/' + p })),
      { t: T('重置這台裝置', 'Reset this device'), k: '重置 清空 清除 登出 刪除 reset logout', n: T('設定', 'Settings'), ic: 'sync', act: 'reset' },
      { t: T('怎麼取得角色圖網址', 'How to get an image link'), k: '教學 新手 連結 網址 說明 help guide', n: T('教學', 'Guide'), ic: 'flag', go: '#/guide' },
      ...[['挑戰抽獎 月卡 積分', 'Challenge', 'challenge', '挑戰抽獎'], ['兌換碼 序號', 'Redeem code', 'code', '兌換碼'], ['問卷 測試版 領獎', 'Beta survey', 'survey', '測試版問卷']].map(([k, en, id, zh]) => ({ t: T(zh, en), k: k + ' ' + en, n: T('成就獎勵', 'Rewards'), ic: 'medal', go: '#/awards/' + id })),
      { t: T('回報問題或建議', 'Report a problem'), k: '回報 意見 錯誤 bug feedback', n: T('功能', 'Feature'), ic: 'flag', act: 'feedback' },
      ...TOOL_TABS.map(([t, ic, zh, en]) => ({ t: T(zh, en), k: zh + ' ' + en + (t === 'damage' ? ' 傷害' : ''), n: T('功能', 'Feature'), ic, go: `#/c/${encodeURIComponent(bestId())}/${t}` })),
      ...[['備份與還原', 'Backup and restore'], ['語言', 'Language'], ['清除快取', 'Clear cache']].map(([zh, en]) => ({ t: T(zh, en), k: zh + ' ' + en, n: T('備份設定', 'Settings'), ic: 'more', go: '#/more' })),
      ...g_weightNames.map((r) => ({ t: T(`${r}排行`, roleName(r) + ' ranking'), k: r + ' ' + lookupRoleEN(r) + ' 排行 ranking', n: T('排行', 'Ranking'), av: r, go: '#/rank?role=' + encodeURIComponent(r) })),
    ];
    let hits = [], at = 0;
    const box = dialog(T('搜尋', 'Search'), `<div class="find"><input class="in" id="pal-q" type="search" autocomplete="off" placeholder="${T('角色、頁面或功能', 'Character, page or feature')}" role="combobox" aria-expanded="true" aria-controls="pal-list" aria-label="${T('搜尋', 'Search')}"></div><ul id="pal-list" role="listbox"></ul>`, { cls: 'pal' });
    const input = $('#pal-q', box.el), list = $('#pal-list', box.el);
    const draw = () => {
      const q = input.value.trim().toLowerCase();
      hits = items.filter((x) => q.split(/\s+/).every((w) => (x.t + ' ' + x.k).toLowerCase().includes(w))).slice(0, 12); at = Math.min(at, Math.max(0, hits.length - 1));
      list.innerHTML = hits.map((x, i) => `<li><button type="button" role="option" id="p${i}" data-i="${i}" aria-selected="${i === at}" tabindex="-1">${x.av ? avatar(x.av, 'b-av b-s') : icon(x.ic)}<span>${esc(x.t)}</span><span class="b-mut">${esc(x.n)}</span></button></li>`).join('') || `<li class="empty">${T('找不到', 'No results')}</li>`;
      input.setAttribute('aria-activedescendant', hits.length ? 'p' + at : '');
      const cur = list.querySelector('[aria-selected=true]'); if (cur) cur.scrollIntoView({ block: 'nearest' });
    };
    const go = async (i) => { if (!hits[i]) return; const hit = hits[i]; box.el.close('go'); await box; if (hit.act) acts[hit.act](); else location.hash = hit.go; };
    input.oninput = () => { at = 0; draw(); };
    input.onkeydown = (e) => { if (e.isComposing) return; if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); at = (at + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % (hits.length || 1); draw(); } else if (e.key === 'Enter') { e.preventDefault(); go(at); } };
    list.onclick = (e) => { const b = e.target.closest('[data-i]'); if (b) go(+b.dataset.i); };
    draw(); input.focus();
  }

  /* ---- 事件 ---- */
  async function setMode(mode) {
    if (mode === 'ww') try { await GZ.ww.load(); } catch (e) { return toast(T('WWUID 權重載入失敗：', 'Could not load WWUID weights: ') + e.message, 'bad'); }
    const changed = mode !== GZ.ww.mode;
    GZ.ww.choose(mode); Object.assign(pages.view, { build: 0, page: 0, open: null }); GZ.tools.resetSim();
    const at = document.activeElement && document.activeElement.dataset.mode; top(); render();
    const again = at && [...document.querySelectorAll('#top [data-mode]')].find((x) => x.offsetParent && (x.dataset.mode === mode || x.classList.contains('thin'))); if (again) again.focus();
    if (changed) toast(T(`評分改用 ${mode === 'ww' ? 'WWUID' : 'GAME ZH'}`, `Scoring with ${mode === 'ww' ? 'WWUID' : 'GAME ZH'}`), 'ok');
  }
  /* 第一次使用先問評分標準；沒選就關掉的話先用 GAME ZH，下次再問 */
  async function askMode() {
    const card = (mode, name, tag, lines) => `<button type="button" class="modec" data-value="${mode}"><b>${name}${tag ? ` <span class="badge">${tag}</span>` : ''}</b>${lines.map((x) => `<span>${x}</span>`).join('')}</button>`;
    const v = await dialog(T('要用哪一種評分標準？', 'Which scoring standard?'), `<div class="modes">${card('zh', 'GAME ZH', T('推薦', 'Recommended'), [T('只看副詞條，判斷這顆刷得好不好', 'Substats only: how good the rolls are'), T('用百分比顯示，等級 S+、S、A、B、C', 'Shown as a percentage, S+ to C'), T('和 GAME ZH 排行同一套', 'Same as the GAME ZH ranking')])}${card('ww', 'WWUID', '', [T('主詞條和副詞條一起算', 'Main stats and substats together'), T('單顆 50 分、總分 250 分，等級 SSS 到 C', '50 per echo, 250 total, SSS to C'), T('和 WutheringWavesUID 機器人同一套', 'Same as the WutheringWavesUID bot')])}</div><p class="b-mut" style="margin-top:14px">${T('兩種算法和級距不同，分數不能互相比較。之後隨時可以在畫面上方切換。', 'The two use different formulas and grades, so scores are not comparable. Switch any time at the top.')}</p>`);
    if (v) setMode(v);
  }
  const current = () => find(route().id);
  const acts = {
    palette, all: allTools, feedback: () => GZ.tools.feedback(current(), errors), 'rank-load': () => loadRank(!!rank.info), reload: () => boot(),
    orig: () => { const it = current(); if (it) GZ.viewImage(it.url, T(`${it.global.role}的原圖`, `${roleName(it.global.role)}: original image`), it); },
    'rank-orig': (b) => pages.rankImage(b.dataset.key),
    'deck-view': (b) => { GZ.write('gzbeta_deck', JSON.stringify(b.dataset.v)); render(); },
    pic: (b, e) => { const r = b.getBoundingClientRect(), x = e.clientX ? (e.clientX - r.left) / r.width : .5, y = e.clientX ? (e.clientY - r.top) / r.height : 0; if (b.classList.toggle('big')) { b.scrollLeft = x * b.scrollWidth - b.clientWidth / 2; b.scrollTop = y * b.scrollHeight - b.clientHeight / 2; } },
    deck: (b) => { const row = b.closest('.deck').querySelector('.b-echoes'), card = row.children[+b.dataset.i]; row.scrollTo({ left: card.offsetLeft - row.offsetLeft - 8, behavior: 'smooth' }); },
    'lib-view': (b) => { GZ.write('gzbeta_libview', JSON.stringify(b.dataset.v)); render(); },
    'score-mode': (b) => setMode(b.dataset.mode),
    edit: () => { const it = current(); if (it) edit(it); },
    async delete() { const it = current(); if (it && await confirmBox(T('移除這筆紀錄？', 'Remove this record?'), T('只會從這台裝置移除。已上傳的紀錄，下次載入 UID 會再出現。', 'Removes it from this device only. Uploaded records return next time you load the UID.'), T('移除', 'Remove'), true)) { GZ.remove(it.id); location.hash = '#/'; } },
    'rank-page': (b) => { pages.view.page += +b.dataset.step; pages.view.open = null; render(); scrollTo(0, 0); },
    'rank-row': (b) => { pages.view.open = pages.view.open === b.dataset.key ? null : b.dataset.key; render(); },
    'lib-more': () => { pages.lib.limit += 40; render(); },
    async backup() { try { await GZ.backup('manual'); toast(T('已備份', 'Backed up'), 'ok'); } catch (e) { toast(T('備份失敗：', 'Backup failed: ') + e.message, 'bad'); } refreshBackups(); },
    async restore(b) { if (!await confirmBox(T('還原這份備份？', 'Restore this backup?'), T('目前的紀錄會換成備份當時的內容。還原前會先自動備份一次，可以再換回來。', 'Current records are replaced. A backup is made first, so you can switch back.'), T('還原', 'Restore'))) return; try { await GZ.restore(b.dataset.id); location.reload(); } catch (e) { toast(e.message, 'bad'); } },
    export() { const a = document.createElement('a'), d = new Date(), p = (n) => String(n).padStart(2, '0'); a.href = URL.createObjectURL(new Blob([JSON.stringify({ app: 'gamezh', ts: Date.now(), data: GZ.dump() })], { type: 'application/json' })); a.download = `gamezh-${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); },
    import() { const f = document.createElement('input'); f.type = 'file'; f.accept = '.json,application/json'; f.onchange = async () => { if (!f.files[0]) return; try { const text = await f.files[0].text(); if (!await confirmBox(T('從檔案還原？', 'Restore from file?'), T('目前的紀錄會換成檔案內容，還原前會先自動備份。', 'Current records are replaced. A backup is made first.'), T('還原', 'Restore'))) return; await GZ.importFile(text); location.reload(); } catch (e) { toast(e instanceof SyntaxError ? T('檔案讀不懂，請確認是匯出的 .json', 'Not a valid backup file') : e.message, 'bad'); } }; f.click(); },
    up: () => { const it = current(); if (it) withJob(T('正在上傳…', 'Uploading…'), () => send(it)); },
    'cloud-sync': () => { const uid = GZ.uid(); if (/^\d{9}$/.test(uid)) openUid(uid); },
    async reset() {
      const c = GZ.cloud(), opt = (v, t, d, cls = '') => `<button type="button" class="modec ${cls}" data-value="${v}"><b>${t}</b><span>${d}</span></button>`;
      const v = await dialog(T('重置這台裝置', 'Reset this device'), `<p class="gdwhy">${icon('cloud')}<span>${T('雲端資料不會被刪除。重置後輸入 UID，已上傳的角色就會全部回來。', 'Cloud data is not deleted. Enter your UID afterwards and uploaded characters return.')}</span></p><div class="modes one">${opt('prefs', T('只恢復預設設定', 'Settings only'), T('評分標準、外觀、語言、排序等恢復預設，角色紀錄都留著。', 'Scoring, theme, language and sorting go back to default. Records are kept.'))}${opt('all', T('清空這台裝置的資料', 'Clear this device'), T(`回到第一次使用的樣子。${c.local ? `有 ${c.local} 筆還沒上傳，只存在這台裝置。` : '目前的角色紀錄都在雲端。'}目標、自訂權重、編隊也只存在這台裝置，所以會先自動備份，可以在「備份設定」還原。`, `Back to a fresh start. ${c.local} records are not uploaded. Goals, weights and teams only live here, so a backup is made first.`))}${opt('wipe', T('清空，連本機備份也刪掉', 'Clear, including local backups'), T('適合公用電腦。沒上傳的紀錄、目標、權重和編隊無法復原；雲端資料不受影響。', 'For shared computers. Anything not uploaded cannot be recovered. Cloud data is unaffected.'), 'danger')}</div><p class="b-mut" style="margin-top:14px">${T('正式版和測試版在這台裝置上共用紀錄，後面兩項會一起清掉。', 'The stable version shares the records on this device, so the last two options clear them too.')}</p>`);
      if (!v) return;
      if (v === 'wipe' && !await confirmBox(T('連本機備份一起刪掉？', 'Delete local backups too?'), T('這台裝置上的資料和備份會清空，沒上傳的內容無法復原。雲端資料不會刪除。', 'Data and backups on this device are removed. Cloud data is kept.'), T('清空這台裝置', 'Clear this device'), true)) return;
      try { await GZ.reset(v); } catch (e) { return toast(T('備份失敗，所以沒有清除任何資料：', 'Backup failed, so nothing was cleared: ') + e.message, 'bad'); }
      history.replaceState(null, '', '#/'); location.reload();
    },
    flush() { ['ww_wc', 'ww_zh_db_cache'].forEach((k) => localStorage.removeItem(k)); indexedDB.deleteDatabase('gamezh-beta-rank'); setTimeout(() => location.reload(), 200); },
    async diag() { const text = [`GAMEZH beta`, new Date().toLocaleString(), navigator.userAgent, `${innerWidth}×${innerHeight} @${devicePixelRatio}`, `page ${route().page || 'home'}/${route().tab}`, `weights ${g_weightNames.length} / score ${GZ.ww.mode}`, `rank ${rank.info ? rank.info.total : rank.error || '-'}`, `records ${GZ.history().length}`, 'errors:', ...errors.slice(-15)].join('\n'); try { await navigator.clipboard.writeText(text); toast(T('已複製', 'Copied'), 'ok'); } catch (e) { dialog(T('診斷資訊', 'Diagnostics'), `<textarea class="in" readonly>${esc(text)}</textarea>`); } },
  };
  const refreshBackups = () => { GZ.dropResource('backups'); render(); };
  addEventListener('click', (e) => {
    const b = e.target.closest('[data-act]'), name = b && b.dataset.act;
    if (!b || b.disabled) return;
    if (acts[name]) acts[name](b, e);
    else if (GZ.tools.acts[name]) { const out = GZ.tools.acts[name](b, current()); if (out === undefined) render(); }
  });
  addEventListener('submit', (e) => { if (e.target.dataset.form !== 'go') return; e.preventDefault(); const input = e.target.elements.q; if (submit(input.value) !== false) input.value = ''; });
  addEventListener('change', (e) => {
    const { id, value } = e.target, { view, lib } = pages, tool = e.target.closest('dialog') ? null : GZ.tools.change(e);
    if (tool === true) return render();
    if (tool === false) return;
    if (GZ.plan.change(e) || GZ.media.change(e)) return render();
    if (id === 'build') { ui.picks.set(e.target.dataset.role, +value); GZ.custom.choose(e.target.dataset.role, +value); }
    else if (id === 'theme') { GZ.write('gzbeta_theme', JSON.stringify(value)); paintTheme(); }
    else if (id === 'sort') GZ.write('gzbeta_sort', JSON.stringify(value));
    else if (id === 'rk-role') { history.replaceState(null, '', '#/rank?role=' + encodeURIComponent(value)); shown = route().key; }
    else if (id === 'rk-build') Object.assign(view, { build: +value, page: 0, open: null });
    else if (id === 'rk-weapon') Object.assign(view, { weapon: value, page: 0, open: null });
    else if (id === 'lb-role') { lib.role = value; lib.limit = 40; history.replaceState(null, '', '#/library' + (value ? '?role=' + encodeURIComponent(value) : '')); }
    else if (/^lb-/.test(id)) { lib[id.slice(3)] = value; lib.limit = 40; }
    else if (id === 'lang') { g_lang = value; localStorage.setItem('ww_lang', value); top(); GZ.custom.sync(); }
    else if (id === 'auto-rank') GZ.write('gzbeta_autorank', value);
    else return;
    render();
  });
  let typing = 0;
  function search(el) {
    if (el.id !== 'rk-find' && el.id !== 'home-find') return;
    clearTimeout(typing);
    typing = setTimeout(() => { if (composing) return; if (el.id === 'home-find') pages.find.text = el.value; else Object.assign(pages.view, { find: el.value, page: 0, open: null }); render(); }, el.id === 'home-find' ? 80 : 250);
  }
  addEventListener('input', (e) => { if (!e.isComposing) search(e.target); });
  addEventListener('keydown', (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && ready && !$('dialog[open]')) { e.preventDefault(); palette(); } });

  async function boot() {
    failed = ''; paintTheme(); top(); render();
    GZ.custom.sync();
    GZ.loadIcons().then(() => rank.alias(ui.aliases())).then(() => { GZ.clearRankCache(); GZ.hooks.refresh(); }, () => {}); // 圖示晚點到沒關係
    const ww = GZ.ww.load().then(() => rank.wwuid(WW)).then(() => rank.alias(ui.aliases()));
    try { await Promise.all([GZ.loadWeights(), GZ.ww.mode === 'ww' ? ww : void ww.then(() => ready && GZ.hooks.refresh(), () => {})]); ready = true; } catch (e) { failed = e.message; }
    render(); GZ.dailyBackup(); if (ready) setTimeout(resend, 1500);
    if (ready && !GZ.ww.asked()) askMode();
  }
  boot();
})();

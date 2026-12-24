/* 我的角色、排行、聲骸庫、更多 */
(function () {
  'use strict';
  const { T, rank, ui } = GZ;
  const { esc, icon, fmt, int, roleName, stat, avatar, setIcon, splitCost, grade, evaluate, echoPct, isWw, totalText, echoText } = ui;

  /* 範例：手寫的示範資料，不是任何玩家的紀錄 */
  const sub = (text) => text.split(' ').map((x) => { const m = x.match(/^(\D+)([\d.]+%?)$/); return { name: m[1], val: m[2], valid: true }; });
  const DEMO = {
    id: 'demo', ts: '', url: '', uploadStatus: 'demo', global: { uid: '', player: '範例玩家', role: '愛彌斯', weapon: '永遠的啟明星' }, chains: [false, false, false, false, false, false],
    echoes: [
      ['4-長路啟航之星', '暴擊', '攻擊150', '暴擊傷害21.0% 暴擊8.1% 攻擊9.4% 共鳴解放傷害加成8.6% 攻擊40'],
      ['3-長路啟航之星', '熱熔傷害加成', '攻擊100', '暴擊7.5% 暴擊傷害15.0% 攻擊8.6% 共鳴效率10.8% 生命430'],
      ['3-長路啟航之星', '熱熔傷害加成', '攻擊100', '暴擊6.3% 防禦50 生命9.4% 攻擊7.9% 重擊傷害加成8.6%'],
      ['1-長路啟航之星', '攻擊', '生命2280', '暴擊9.3% 暴擊傷害17.4% 共鳴解放傷害加成7.9% 攻擊30 防禦10.9%'],
      ['1-長路啟航之星', '攻擊', '生命2280', '暴擊8.7% 暴擊傷害13.8% 攻擊10.1% 普攻傷害加成7.1% 生命7.9%'],
    ].map(([cost, main1, main2, s]) => ({ cost, main1, main2, subs: sub(s), note: '' })),
  };

  /* 還沒有資料的人：先看得到能做什麼 */
  function features() {
    setTimeout(() => { const cv = document.getElementById('demo-cv'); if (cv && !cv.dataset.on) { cv.dataset.on = 1; GZ.media.demo(cv, DEMO).catch(() => {}); } }, 0);
    const item = (href, ic, title, text, need) => `<a href="${href}"><b>${icon(ic)}${title}</b><span>${text}</span>${need ? `<small>${T('載入 UID 後可用', 'Needs a UID')}</small>` : ''}</a>`;
    return `<section class="feat"><a class="show" href="#/c/demo/share"><canvas id="demo-cv" width="800" height="450" role="img" aria-label="${T('會動的角色卡範例', 'Animated character card sample')}"></canvas><b>${icon('image')}${T('把角色做成圖片或 GIF', 'Turn a character into an image or GIF')}</b><span>${T('橫式、直式、全角色總表、成長紀錄，還能放自己的背景', 'Cards, stories, full roster and progress, with your own background')}</span></a>
      <div class="tools">${item('#/c/demo/report', 'check', T('診斷建議', 'Report'), T('哪一顆最該換、換了會加多少', 'What to replace and what you gain'))}${item('#/plan', 'target', T('養成規劃', 'Planner'), T('訂目標，看每個角色還差幾顆', 'Set goals for every character'), 1)}${item('#/plan', 'swap', T('聲骸互換', 'Swaps'), T('不用重刷，找出對調就變強的組合', 'Improve by swapping what you own'), 1)}${item('#/rank', 'trophy', T('全服排行', 'Ranking'), T('看前幾名用什麼武器和詞條', 'See what top players use'))}${item('#/sim', 'dice', T('詞條模擬', 'Simulator'), T('開詞條前先算達標機率', 'Know your odds before you roll'))}${item('#/awards', 'medal', T('成就', 'Achievements'), T('收集獎章，看自己最強的五顆', 'Badges and your best echoes'), 1)}</div></section>`;
  }
  const find = { text: '' };
  function home() {
    const uid = GZ.uid(), list = GZ.roster(uid), drafts = GZ.history().filter(GZ.isLocal);
    if (!list.length && !drafts.length) {
      const demo = evaluate(DEMO), w = GZ.weakest(demo);
      return `<section class="start"><div><h1>${T('<span>下一顆該換的聲骸，</span><span>直接告訴你</span>', 'See which echo to replace next')}</h1><p class="sub">${T('貼上 WuWa Bot 角色圖的官方網址，或輸入 UID 載入你之前分析過的角色。', 'Paste the official WuWa Bot image link, or enter your UID to load past results.')}</p>
        <form class="big-in" data-form="go"><label class="sr" for="go2">UID ${T('或圖片網址', 'or image link')}</label><input class="in" id="go2" name="q" autocomplete="off" placeholder="${T('UID 或圖片網址', 'UID or image link')}"><button class="btn pri">${T('開始', 'Go')}</button></form>
        <p class="b-mut">${T('分析完成且資料無誤時，會和正式版一樣上傳到全服排行。', 'Clean results are uploaded to the server ranking, same as the stable version.')}</p>
        <p style="margin-top:18px"><a href="#/c/demo/report">${T('先看一份範例報告', 'View a sample report')}</a></p></div>
        <div>${demo.missing ? '' : `<p class="b-mut" style="margin-bottom:8px">${T('範例資料', 'Sample data')}</p><div class="b-echoes">${[0, w].map((i) => GZ.echoCard(DEMO.echoes[i], demo.echoes[i], i, i === w, demo.weights)).join('')}</div>`}</div></section>${demo.missing ? '' : features()}`;
    }
    const sort = GZ.read('gzbeta_sort', 'score'), q = find.text.trim().toLowerCase(), hit = (h) => !q || [h.global.role, roleName(h.global.role), h.global.weapon].some((x) => String(x || '').toLowerCase().includes(q)), rows = list.filter(hit).map((h) => ({ h, ev: evaluate(h) }));
    rows.sort(sort === 'new' ? (a, b) => GZ.timeOf(b.h) - GZ.timeOf(a.h) : sort === 'low' ? (a, b) => a.ev.pct - b.ev.pct : (a, b) => b.ev.pct - a.ev.pct);
    const card = ({ h, ev }) => { const g = grade(ev.pct), bad = ['pending', 'wait_fix', 'error'].includes(h.uploadStatus); return `<a class="rc ${g.cls}" href="#/c/${encodeURIComponent(h.id)}/report">${avatar(h.global.role)}<b>${esc(roleName(h.global.role))}</b><span class="pct">${ev.missing ? '–' : totalText(ev.pct)}</span><span class="b-mut">${T(`${ev.chain} 鏈`, `S${ev.chain}`)}　${esc(h.global.weapon)}</span>${bad ? `<span class="b-chip warn">${T('待處理', 'Fix')}</span>` : ev.missing ? '<span></span>' : `<span class="b-mut" style="text-align:right">${g.name}</span>`}<span class="b-bar"><i style="width:${ev.pct}%"></i></span></a>`; };
    const player = (list[0] && list[0].global.player) || '';
    return `<div class="head"><div><h1>${esc(player || T('我的角色', 'My characters'))}</h1><p class="b-mut">${uid ? `UID ${esc(uid)}　` : ''}${T(`${list.length} 個角色`, `${list.length} characters`)}</p></div>${list.length > 5 ? `<input class="in home-find" id="home-find" type="search" value="${esc(find.text)}" placeholder="${T('找角色或武器', 'Character or weapon')}" aria-label="${T('找角色或武器', 'Character or weapon')}">` : ''}${list.length ? `<button type="button" class="btn" data-act="mk-roster" data-id="${encodeURIComponent(list[0].id)}">${icon('image')}${T('做成圖片', 'Make an image')}</button>` : ''}<label class="b-row"><span class="b-mut">${T('排序', 'Sort')}</span><select id="sort"><option value="score"${sort === 'score' ? ' selected' : ''}>${T('分數高到低', 'Highest score')}</option><option value="low"${sort === 'low' ? ' selected' : ''}>${T('分數低到高', 'Lowest score')}</option><option value="new"${sort === 'new' ? ' selected' : ''}>${T('最近更新', 'Most recent')}</option></select></label></div>
      <div class="roster">${rows.map(card).join('') || `<p class="empty">${T('沒有符合的角色', 'No matching characters')}</p>`}</div>${drafts.length ? `<section class="gap"><div class="head"><h2>${T('本機試算稿', 'Local drafts')}</h2></div><div class="roster">${drafts.map((h) => card({ h, ev: evaluate(h) })).join('')}</div></section>` : ''}`;
  }

  /* ---- 排行 ---- */
  const view = { role: '', build: 0, page: 0, find: '', weapon: '', open: null };
  const PAGE = 30;
  function ranking(query) {
    if (query.role && query.role !== view.role) Object.assign(view, { role: query.role, build: 0, page: 0, find: '', weapon: '', open: null });
    const head = `<div class="head"><h1>${T('全服排行', 'Server ranking')}</h1></div>`;
    if (!rank.info) return head + `<div class="empty">${rank.loading ? `<p id="rank-text">${GZ.rankText(rank.progress)}</p>` : `<p>${rank.error ? T('全服資料下載失敗：', 'Server data failed: ') + esc(rank.error) : T('第一次要下載全服資料（約 10 MB），之後 12 小時內不用重新下載。', 'The first visit downloads about 10 MB, then it is kept for 12 hours.')}</p><button type="button" class="btn pri" data-act="rank-load">${T('載入排行', 'Load ranking')}</button>`}</div>`;
    const counts = rank.info.counts, roles = Object.keys(counts).filter(ui.canScore).sort((a, b) => counts[b] - counts[a]);
    if (!counts[view.role] || !ui.canScore(view.role)) { const mine = GZ.roster(GZ.uid()).map((h) => h.global.role).find((r) => counts[r] && ui.canScore(r)); view.role = mine || roles[0]; }
    const { role, build, page } = view, sum = GZ.summary(role, build);
    const data = GZ.resource(`page|${GZ.ww.mode}|${rank.info.ts}|${role}|${build}|${page}|${view.find}|${view.weapon}`, () => rank.ask('page', { role, build, offset: page * PAGE, limit: PAGE, find: view.find, weapon: view.weapon }));
    const me = GZ.uid(), builds = (sum && sum.builds) || [];
    const rows = data ? data.rows.map((d) => { const pct = Math.min(100, d.pct), g = grade(pct), key = d.uid + d.rank, open = view.open === key; return `<tr class="b-main${me && d.uid === me ? ' me' : ''}${open ? ' open' : ''}" data-act="rank-row" data-key="${esc(key)}"><td class="no">${int(d.rank)}</td><td><button type="button" aria-expanded="${open}">${esc(d.player || T('未知玩家', 'Unknown'))}${me && d.uid === me ? ` <span class="b-chip">${T('你', 'You')}</span>` : ''}</button></td><td class="hide">${esc(d.weapon)}</td><td class="rt">${T(`${d.chain} 鏈`, `S${d.chain}`)}</td><td class="rt hide">${isWw() ? fmt(pct) + '%' : fmt(d.score)}</td><td class="rt"><b>${totalText(pct)}</b></td><td class="hide"><span class="badge ${g.cls}">${g.letter}</span></td></tr>${open ? `<tr class="detail"><td colspan="7">${rankEchoes(d, build)}</td></tr>` : ''}`; }).join('') : '';
    const pages = data ? Math.ceil(data.total / PAGE) : 0;
    return head + `<div class="filters"><select id="rk-role" aria-label="${T('角色', 'Character')}">${roles.map((r) => `<option value="${esc(r)}"${r === role ? ' selected' : ''}>${esc(roleName(r))}（${int(counts[r])}）</option>`).join('')}</select>
      ${builds.length > 1 ? `<select id="rk-build" aria-label="${T('評分流派', 'Build')}">${builds.map((b, i) => `<option value="${i}"${i === build ? ' selected' : ''}>${esc(b)}</option>`).join('')}</select>` : ''}
      <select id="rk-weapon" aria-label="${T('武器', 'Weapon')}"><option value="">${T('所有武器', 'All weapons')}</option>${((sum && sum.weapons) || []).map((w) => `<option${w.name === view.weapon ? ' selected' : ''}>${esc(w.name)}</option>`).join('')}</select>
      <input class="in" id="rk-find" type="search" value="${esc(view.find)}" placeholder="${T('玩家名稱或完整 UID', 'Player name or full UID')}" aria-label="${T('搜尋玩家', 'Search players')}"></div>
      ${!data ? `<p class="empty">${T('計算排名中…', 'Ranking…')}</p>` : data.rows.length ? `<div class="scroll"><table class="rk"><thead><tr><th>${T('名次', 'Rank')}</th><th>${T('玩家', 'Player')}</th><th class="hide">${T('武器', 'Weapon')}</th><th class="rt">${T('共鳴鏈', 'Chain')}</th><th class="rt hide">${isWw() ? T('佔滿分', 'Of max') : T('分數', 'Points')}</th><th class="rt">${T('總分', 'Score')}</th><th class="hide">${T('等級', 'Grade')}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="b-row end" style="margin-top:14px"><span class="b-mut">${T(`第 ${page + 1} / ${pages} 頁，共 ${int(data.total)} 位`, `Page ${page + 1} of ${pages}, ${int(data.total)} players`)}</span><button type="button" class="ib" data-act="rank-page" data-step="-1"${page ? '' : ' disabled'} aria-label="${T('上一頁', 'Previous')}">${icon('back')}</button><button type="button" class="ib" data-act="rank-page" data-step="1"${page + 1 < pages ? '' : ' disabled'} aria-label="${T('下一頁', 'Next')}">${icon('next')}</button></div>` : `<p class="empty">${T('找不到符合的玩家', 'No matching players')}</p>`}
      ${sum ? `<section class="gap">${GZ.usage(sum)}</section>` : ''}<p class="b-mut gap">${T('資料時間', 'Data from')} ${esc(new Date(rank.info.ts).toLocaleString())}　<button type="button" data-act="rank-load" style="color:var(--ac);min-height:44px">${T('重新下載', 'Download again')}</button></p>`;
  }
  function rankEchoes(d, build) {
    const item = { global: { role: d.role }, chains: Array(d.chain).fill(true), echoes: d.echoes.map((e) => { const [a, b] = e.m.split(','); return { cost: e.c, main1: fixMainStatName(a || ''), main2: b || '', subs: parseCloudSubs(e.s) }; }) };
    const ev = evaluate(item, build), w = GZ.weakest(ev);
    return `<div class="b-echoes">${item.echoes.map((e, i) => GZ.echoCard(e, ev.echoes[i], i, i === w, ev.weights)).join('')}</div>`;
  }

  /* ---- 聲骸庫：自己所有角色身上的聲骸，換一個角色的標準重新評分 ---- */
  const lib = { role: '', cost: '', set: '', main: '', limit: 40 };
  function library(query = {}) {
    if (query.role !== undefined && query.role !== lib.role) { lib.role = query.role; lib.limit = 40; }
    const all = GZ.roster(GZ.uid()).flatMap((h) => h.echoes.map((e) => ({ e, h, ...splitCost(e) }))).filter((x) => x.e.main1 || (x.e.subs || []).length);
    if (!all.length) return `<div class="head"><h1>${T('聲骸庫', 'Echo library')}</h1></div><p class="empty">${T('先載入 UID 或分析一張角色圖，這裡就會列出你所有角色身上的聲骸。', 'Load a UID or analyse a character first.')}</p>`;
    const owners = [...new Set(all.map((x) => x.h.global.role))], sets = [...new Set(all.map((x) => x.set).filter(Boolean))].sort(), mains = [...new Set(all.map((x) => GZ.mainKey(x.e)).filter(Boolean))].sort();
    const scorers = new Map(), scorerFor = (role, h) => { const own = role === h.global.role, key = role + (own ? '|' + h.id : ''); if (!scorers.has(key)) scorers.set(key, ui.scorer(role, own ? h.chains.filter(Boolean).length : 0, own ? ui.majorSet(h.echoes) : '', own ? null : 0)); return scorers.get(key); };
    const rows = all.filter((x) => (!lib.cost || x.cost === lib.cost) && (!lib.set || x.set === lib.set) && (!lib.main || GZ.mainKey(x.e) === lib.main))
      .map((x) => { const s = scorerFor(lib.role || x.h.global.role, x.h); return { ...x, w: s && s.weights, r: s && s.run(x.e) }; }).sort((a, b) => echoPct(b.r) - echoPct(a.r));
    const opt = (v, cur, label) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(label)}</option>`;
    return `<div class="head"><div><h1>${T('聲骸庫', 'Echo library')}</h1><p class="b-mut">${T('選一個角色，看手上哪幾顆最適合', 'Pick a character to see which echoes fit best')}</p></div></div>
      <div class="filters"><select id="lb-role" aria-label="${T('評分角色', 'Score for')}">${opt('', lib.role, T('依目前裝備的角色評分', 'Score for current owner'))}${[...new Set([...owners, ...ui.roleList()])].filter(ui.canScore).map((r) => opt(r, lib.role, T(`給${r}用`, 'For ' + roleName(r)))).join('')}</select>
      <select id="lb-cost" aria-label="Cost">${opt('', lib.cost, T('所有 Cost', 'All costs'))}${['4', '3', '1'].map((c) => opt(c, lib.cost, c + 'C')).join('')}</select>
      <select id="lb-set" aria-label="${T('套裝', 'Set')}">${opt('', lib.set, T('所有套裝', 'All sets'))}${sets.map((s) => opt(s, lib.set, sonataName(s))).join('')}</select>
      <select id="lb-main" aria-label="${T('主詞條', 'Main stat')}">${opt('', lib.main, T('所有主詞條', 'All main stats'))}${mains.map((m) => opt(m, lib.main, stat(m))).join('')}</select></div>
      <p class="b-mut" style="margin-bottom:10px">${T(`${rows.length} 顆`, `${rows.length} echoes`)}</p>
      <div class="b-echoes" style="grid-template-columns:repeat(auto-fill,minmax(min(230px,100%),1fr))">${rows.slice(0, lib.limit).map((x) => `<div style="display:grid;grid-template-rows:auto 1fr;gap:6px"><a class="b-row" href="#/c/${encodeURIComponent(x.h.id)}/report" style="text-decoration:none;color:var(--t2);font-size:14px;min-height:44px">${avatar(x.h.global.role, 'b-av b-s')}${esc(roleName(x.h.global.role))}</a>${GZ.echoCard(x.e, x.r, 0, false, x.w)}</div>`).join('') || `<p class="empty">${T('沒有符合條件的聲骸', 'No matching echoes')}</p>`}</div>
      ${rows.length > lib.limit ? `<div class="empty"><button type="button" class="btn" data-act="lib-more">${T('再多顯示', 'Show more')}</button></div>` : ''}`;
  }

  /* ---- 更多：備份、工具、診斷資訊 ---- */
  /* 還沒搬進新版的項目，全部搬完就拿掉這一段 */
  const TOOLS = [['活動與獎勵', 'Events and rewards', '問卷領獎、積分、挑戰抽獎、兌換碼']];
  const REASON = { auto: ['每日自動', 'Daily'], 'before-restore': ['還原前自動', 'Before restore'], manual: ['手動', 'Manual'] };
  function more() {
    const list = GZ.resource('backups', () => GZ.backups());
    return `<div class="head"><h1>${T('備份與設定', 'Backup and settings')}</h1></div>
      <section><div class="head"><div><h2>${T('資料備份', 'Backups')}</h2><p class="b-mut">${T('存在這台裝置的瀏覽器裡，每天自動一份，保留最近 3 份。正式版的紀錄也包含在內。', 'Kept in this browser, once a day, last 3 kept. Includes stable-version records.')}</p></div></div>
        <div class="b-row"><button type="button" class="btn pri" data-act="backup">${T('立刻備份', 'Back up now')}</button><button type="button" class="btn" data-act="export">${T('匯出成檔案', 'Export file')}</button><button type="button" class="btn" data-act="import">${T('從檔案還原', 'Restore from file')}</button></div>
        <ul class="list" style="margin-top:8px">${(list || []).map((b) => `<li><div>${esc(new Date(b.ts).toLocaleString())}<p class="b-mut">${T(...(REASON[b.reason] || REASON.manual))}　${fmt(b.size / 1024, 0)} KB</p></div><button type="button" class="btn" data-act="restore" data-id="${esc(b.id)}">${T('還原', 'Restore')}</button></li>`).join('') || `<li><p class="b-mut">${list === undefined ? T('讀取中…', 'Loading…') : T('還沒有備份', 'No backups yet')}</p></li>`}</ul></section>
      <section class="gap"><div class="head"><div><h2>${T('還在舊版的項目', 'Still in the old version')}</h2><p class="b-mut">${T('之後會陸續搬過來，目前先開舊版使用。', 'These are being moved over. For now they open the old version.')}</p></div></div><div class="tools">${TOOLS.map(([zh, en, d]) => `<a href="20260828.html" target="_blank" rel="noopener"><b>${T(zh, en)}${icon('out')}</b>${g_lang === 'en' ? '' : `<span class="b-mut">${d}</span>`}</a>`).join('')}</div></section>
      <section class="gap"><h2>${T('設定', 'Settings')}</h2><ul class="list"><li><div>${T('評分標準', 'Scoring standard')}<p class="b-mut">${isWw() ? T('WWUID：主詞條和副詞條都算，單顆滿分 50、總分 250，等級 SSS 到 C。', 'WWUID: main and substats, 50 per echo, 250 total, SSS to C.') : T('GAME ZH：只算副詞條，用理論最高分的百分比，等級 S+ 到 C。', 'GAME ZH: substats only, percent of the best possible, S+ to C.')}</p></div>${GZ.modeSwitch()}</li><li><div>${T('語言', 'Language')}</div><select id="lang" aria-label="Language"><option value="zh"${g_lang === 'en' ? '' : ' selected'}>繁體中文</option><option value="en"${g_lang === 'en' ? ' selected' : ''}>English</option></select></li>
        <li><div>${T('外觀', 'Appearance')}</div><select id="theme" aria-label="${T('外觀', 'Appearance')}">${[['dark', '深色', 'Dark'], ['light', '淺色', 'Light'], ['auto', '跟隨系統', 'Match system']].map(([v, zh, en]) => `<option value="${v}"${GZ.theme() === v ? ' selected' : ''}>${T(zh, en)}</option>`).join('')}</select></li>
        <li><div>${T('自動下載全服資料', 'Load server data automatically')}<p class="b-mut">${T('約 10 MB，每 12 小時最多一次。關掉後要看名次時再手動載入。', 'About 10 MB, at most every 12 hours.')}</p></div><select id="auto-rank" aria-label="${T('自動下載全服資料', 'Load server data automatically')}"><option value="1">${T('開', 'On')}</option><option value="0"${GZ.autoRank() ? '' : ' selected'}>${T('關', 'Off')}</option></select></li>
        <li><div>${T('清除快取並重新載入', 'Clear cache and reload')}<p class="b-mut">${T('權重、圖示和全服資料會重新下載，紀錄不受影響。', 'Weights, icons and server data are re-downloaded. Records are kept.')}</p></div><button type="button" class="btn" data-act="flush">${T('清除', 'Clear')}</button></li>
        <li><div>${T('複製診斷資訊', 'Copy diagnostics')}<p class="b-mut">${T('回報問題時一起貼上。不含 UID 和紀錄內容。', 'Paste this when reporting a problem. No UID or records included.')}</p></div><button type="button" class="btn" data-act="diag">${T('複製', 'Copy')}</button></li></ul></section>`;
  }
  GZ.modeSwitch = () => `<div class="seg2" role="group" aria-label="${T('評分標準', 'Scoring standard')}">${[['zh', 'GAME ZH'], ['ww', 'WWUID']].map(([m, n]) => `<button type="button" data-act="score-mode" data-mode="${m}" aria-pressed="${GZ.ww.mode === m}">${n}</button>`).join('')}</div>`;
  GZ.pages = { home, ranking, library, more, DEMO, view, lib, find };
})();

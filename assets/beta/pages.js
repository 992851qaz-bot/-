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

  /* 還沒有資料的人：用錄好的示範看懂能做什麼。影片是動態 WebP（和 GIF 一樣會自動播放，檔案小很多）；系統設定減少動態的人看到靜態圖 */
  const DEMOS = [['paste', '#/guide', '貼上網址就開始', 'Paste a link', '自動讀出角色、武器和五顆聲骸', 'Reads character, weapon and echoes'], ['report', '#/c/demo/report', '告訴你先換哪一顆', 'What to replace first', '換了會加幾分、名次會到哪裡', 'How much you gain'],
    ['rank', '#/rank', '和全服玩家比', 'Compare with everyone', '點開別人的配裝，還能看原圖', 'Open any build and its image'], ['plan', '#/plan', '不用重刷也能變強', 'Improve without farming', '找出角色之間可以對調的聲骸', 'Find echoes worth swapping', 1],
    ['sim', '#/awards/challenge', '開詞條、抽月卡', 'Roll and win', '開到 90% 以上取得抽月卡資格', 'Reach 90% to qualify'], ['gif', '#/c/demo/share', '做成會動的角色圖', 'Animated cards', '橫式、直式、全角色總表，可以放自己的背景', 'Cards, stories and roster']];
  function features() {
    return `<section class="gap"><div class="head"><h2>${T('這個網站能幫你做什麼', 'What this site does')}</h2><span class="b-mut">${T('示範用範例資料，實際分析會久一點', 'Sample data, sped up')}</span></div><div class="demos">${DEMOS.map(([id, href, zh, en, d, de, need]) => `<a href="${href}"><picture><source media="(prefers-reduced-motion: reduce)" srcset="assets/beta/img/demo-${id}${T('', '-en')}.jpg"><img src="assets/beta/img/demo-${id}${T('', '-en')}.webp" width="800" height="500" loading="lazy" decoding="async" alt="${T(`示範：${zh}`, `Demo: ${en}`)}"></picture><b>${T(zh, en)}</b><span>${T(d, de)}${need ? T('（載入 UID 後可用）', ' (needs a UID)') : ''}</span></a>`).join('')}</div></section>`;
  }
  const cloudLine = () => { const c = GZ.cloud(); return `<p class="cloudline">${icon('cloud')}<span>${T(`${c.up} 筆已存在雲端`, `${c.up} saved to the cloud`)}${c.local ? T(`，${c.local} 筆只在這台裝置`, `, ${c.local} on this device only`) : ''}${c.ts ? T(`，${new Date(c.ts).toLocaleString()} 讀取`, `, loaded ${new Date(c.ts).toLocaleString()}`) : ''}</span><button type="button" data-act="cloud-sync">${T('從雲端更新', 'Update from cloud')}</button><button type="button" data-act="mv-app">${T('載入電腦、手機的角色', 'Load from my apps')}</button></p>${c.todo.length ? `<p class="cloudline todo" role="status">${icon('warn')}<span>${T('最新聲骸還沒存到雲端：', 'Latest build not in the cloud yet: ')}</span>${c.todo.map((h) => `<a href="#/c/${encodeURIComponent(h.id)}/report">${esc(roleName(h.global.role))}（${GZ.statusOf(h)}）</a>`).join('')}</p>` : ''}`; };
  const find = { text: '' };
  function home() {
    const uid = GZ.uid(), list = GZ.roster(uid), drafts = GZ.history().filter(GZ.isLocal);
    if (!list.length && !drafts.length) {
      return `<section class="start"><div><h1>${T('<span>下一顆該換的聲骸，</span><span>直接告訴你</span>', 'See which echo to replace next')}</h1><p class="sub">${T('貼上 WuWa Bot 角色圖的官方網址，或輸入 UID 載入你之前分析過的角色。', 'Paste the official WuWa Bot image link, or enter your UID to load past results.')} <a href="#/guide">${T('網址怎麼來？', 'How do I get a link?')}</a></p>
        <form class="big-in" data-form="go"><label class="sr" for="go2">UID ${T('或圖片網址', 'or image link')}</label><input class="in" id="go2" name="q" autocomplete="off" placeholder="${T('UID 或圖片網址', 'UID or image link')}"><button class="btn pri">${T('開始', 'Go')}</button></form>
        <p><button type="button" class="btn" data-act="mv-app">${T('用授權碼載入電腦、手機的角色', 'Load from my apps with a code')}</button></p>
        <p class="b-mut">${T('分析完成且資料無誤時，會自動上傳到全服排行。', 'Clean results are uploaded to the server ranking.')}</p>
        <p style="margin-top:18px"><a href="#/c/demo/report">${T('先看一份範例報告', 'View a sample report')}</a></p></div></section>${features()}${GZ.guide.home()}`;
    }
    const sort = GZ.read('gzbeta_sort', 'score'), q = find.text.trim().toLowerCase(), hit = (h) => !q || [h.global.role, roleName(h.global.role), h.global.weapon].some((x) => String(x || '').toLowerCase().includes(q)), rows = list.filter(hit).map((h) => ({ h, ev: evaluate(h) }));
    rows.sort(sort === 'new' ? (a, b) => GZ.timeOf(b.h) - GZ.timeOf(a.h) : sort === 'low' ? (a, b) => a.ev.pct - b.ev.pct : (a, b) => b.ev.pct - a.ev.pct);
    const card = ({ h, ev }) => { const g = grade(ev.pct), bad = ['pending', 'wait_fix', 'error', 'uploading'].includes(h.uploadStatus); return `<a class="rc ${g.cls}" href="#/c/${encodeURIComponent(h.id)}/report">${avatar(h.global.role)}<b>${esc(roleName(h.global.role))}</b><span class="pct">${ev.missing ? '–' : totalText(ev.pct)}</span><span class="b-mut">${GZ.inCloud(h) ? `<span class="incloud" title="${GZ.statusOf(h)}">${icon('cloud')}<span class="sr">${GZ.statusOf(h)}</span></span>` : ''}${T(`${ev.chain} 鏈`, `S${ev.chain}`)}　${esc(h.global.weapon)}</span>${bad ? `<span class="b-chip warn">${GZ.statusOf(h)}</span>` : ev.missing ? '<span></span>' : `<span class="b-mut" style="text-align:right">${g.name}</span>`}<span class="b-bar"><i style="width:${ev.pct}%"></i></span></a>`; };
    const player = ((list.find((h) => h.global.player) || {}).global || {}).player || ''; if (uid) GZ.names.load([uid]);
    return `<div class="head"><div><h1 data-raw>${GZ.names.html(uid, player) || esc(T('我的角色', 'My characters'))}</h1><p class="b-mut">${uid ? `UID ${esc(uid)}　` : ''}${T(`${list.length} 個角色`, `${list.length} characters`)}</p>${uid ? cloudLine() : ''}${uid && GZ.names.can(uid) ? `<button type="button" class="nm-set" data-act="name-set">${GZ.names.get(uid) ? T('改名字', 'Change name') : T('名字不對？自己設定', 'Wrong name? Set your own')}</button>` : ''}</div>${list.length > 5 ? `<input class="in home-find" id="home-find" type="search" value="${esc(find.text)}" placeholder="${T('找角色或武器', 'Character or weapon')}" aria-label="${T('找角色或武器', 'Character or weapon')}">` : ''}${list.length ? `<button type="button" class="btn" data-act="mk-roster" data-id="${encodeURIComponent(list[0].id)}">${icon('image')}${T('做成圖片', 'Make an image')}</button>` : ''}<label class="b-row"><span class="b-mut">${T('排序', 'Sort')}</span><select id="sort"><option value="score"${sort === 'score' ? ' selected' : ''}>${T('分數高到低', 'Highest score')}</option><option value="low"${sort === 'low' ? ' selected' : ''}>${T('分數低到高', 'Lowest score')}</option><option value="new"${sort === 'new' ? ' selected' : ''}>${T('最近更新', 'Most recent')}</option></select></label></div>
      ${GZ.rewards.banner()}<div class="roster">${rows.map(card).join('') || `<p class="empty">${T('沒有符合的角色', 'No matching characters')}</p>`}</div>${drafts.length ? `<section class="gap"><div class="head"><h2>${T('本機試算稿', 'Local drafts')}</h2></div><div class="roster">${drafts.map((h) => card({ h, ev: evaluate(h) })).join('')}</div></section>` : ''}`;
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
    const also = GZ.names.search(view.find); // 用自己取的名字也搜尋得到
    const data = GZ.resource(`page|${GZ.ww.mode}|${rank.info.ts}|${role}|${build}|${page}|${view.find}|${also}|${view.weapon}`, () => rank.ask('page', { role, build, offset: page * PAGE, limit: PAGE, find: view.find, weapon: view.weapon, also }));
    shownRows = data ? data.rows : []; GZ.names.load(shownRows.map((d) => d.uid));
    const me = GZ.uid(), builds = (sum && sum.builds) || [];
    const rows = data ? data.rows.map((d) => { const pct = Math.min(100, d.pct), g = grade(pct), key = d.uid + d.rank, open = view.open === key; return `<tr class="b-main${me && d.uid === me ? ' me' : ''}${open ? ' open' : ''}" data-act="rank-row" data-key="${esc(key)}"><td class="no">${int(d.rank)}</td><td><button type="button" aria-expanded="${open}"><span data-raw>${GZ.names.html(d.uid, d.player) || esc(T('未知玩家', 'Unknown'))}</span>${me && d.uid === me ? ` <span class="b-chip">${T('你', 'You')}</span>` : ''}</button></td><td class="hide">${esc(d.weapon)}</td><td class="rt">${T(`${d.chain} 鏈`, `S${d.chain}`)}</td><td class="rt hide">${isWw() ? fmt(pct) + '%' : fmt(d.score)}</td><td class="rt"><b>${totalText(pct)}</b></td><td class="hide"><span class="badge ${g.cls}">${g.letter}</span></td></tr>${open ? `<tr class="detail"><td colspan="7">${rankEchoes(d, build)}</td></tr>` : ''}`; }).join('') : '';
    const pages = data ? Math.ceil(data.total / PAGE) : 0;
    return head + `<p class="b-mut rk-at">${T('資料時間', 'Data from')} ${esc(new Date(rank.info.ts).toLocaleString())}　<button type="button" data-act="rank-load"${rank.loading ? ' disabled' : ''}>${rank.loading ? T('更新中…', 'Updating…') : T('更新排行', 'Update')}</button><br>${T('你上傳的分數會馬上更新，其他玩家的最多晚 12 小時。', 'Your own uploads show at once, other players within 12 hours.')}</p><div class="filters"><select id="rk-role" aria-label="${T('角色', 'Character')}">${roles.map((r) => `<option value="${esc(r)}"${r === role ? ' selected' : ''}>${esc(roleName(r))}（${int(counts[r])}）</option>`).join('')}</select>
      ${builds.length > 1 ? `<select id="rk-build" aria-label="${T('評分流派', 'Build')}">${builds.map((b, i) => `<option value="${i}"${i === build ? ' selected' : ''}>${esc(b)}</option>`).join('')}</select>` : ''}
      <select id="rk-weapon" aria-label="${T('武器', 'Weapon')}"><option value="">${T('所有武器', 'All weapons')}</option>${((sum && sum.weapons) || []).map((w) => `<option${w.name === view.weapon ? ' selected' : ''}>${esc(w.name)}</option>`).join('')}</select>
      <input class="in" id="rk-find" type="search" value="${esc(view.find)}" placeholder="${T('玩家名稱或完整 UID', 'Player name or full UID')}" aria-label="${T('搜尋玩家', 'Search players')}"></div>
      ${!data ? `<p class="empty">${T('計算排名中…', 'Ranking…')}</p>` : data.rows.length ? `<div class="scroll"><table class="rk"><thead><tr><th>${T('名次', 'Rank')}</th><th>${T('玩家', 'Player')}</th><th class="hide">${T('武器', 'Weapon')}</th><th class="rt">${T('共鳴鏈', 'Chain')}</th><th class="rt hide">${isWw() ? T('佔滿分', 'Of max') : T('分數', 'Points')}</th><th class="rt">${T('總分', 'Score')}</th><th class="hide">${T('等級', 'Grade')}</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="b-row end" style="margin-top:14px"><span class="b-mut">${T(`第 ${page + 1} / ${pages} 頁，共 ${int(data.total)} 位`, `Page ${page + 1} of ${pages}, ${int(data.total)} players`)}</span><button type="button" class="ib" data-act="rank-page" data-step="-1"${page ? '' : ' disabled'} aria-label="${T('上一頁', 'Previous')}">${icon('back')}</button><button type="button" class="ib" data-act="rank-page" data-step="1"${page + 1 < pages ? '' : ' disabled'} aria-label="${T('下一頁', 'Next')}">${icon('next')}</button></div>` : `<p class="empty">${T('找不到符合的玩家', 'No matching players')}</p>`}
      ${sum ? `<section class="gap">${GZ.usage(sum)}</section>` : ''}`;
  }
  const rankItem = (d, build) => ({ build, global: { role: d.role, weapon: d.weapon, player: d.player }, chains: Array(d.chain).fill(true), echoes: d.echoes.map((e) => { const [a, b] = e.m.split(','); return { cost: e.c, main1: fixMainStatName(a || ''), main2: b || '', subs: parseCloudSubs(e.s) }; }) });
  let shownRows = [];
  function rankEchoes(d, build) {
    const item = rankItem(d, isWw() ? undefined : build), ev = evaluate(item, build);
    return `${d.url ? `<div class="b-row" style="padding:12px 0"><button type="button" class="btn" data-act="rank-orig" data-key="${esc(d.uid + d.rank)}">${icon('image')}${T('看原圖', 'Original image')}</button><span class="b-mut">${esc(d.weapon)}${d.ts ? `　${esc(new Date(d.ts).toLocaleDateString())}` : ''}</span></div>` : `<p class="b-mut" style="padding:10px 0">${T('這筆沒有留下原圖', 'No original image')}</p>`}${GZ.deck(item, ev, GZ.weakest(ev))}`;
  }
  function rankImage(key) { const d = shownRows.find((x) => x.uid + x.rank === key); if (d) GZ.viewImage(d.url, T(`${d.player || '未知玩家'}的${d.role}`, `${d.player || 'Unknown'}: ${roleName(d.role)}`), rankItem(d)); }

  /* ---- 聲骸庫：自己所有角色身上的聲骸，換一個角色的標準重新評分 ---- */
  const libView = () => { const v = GZ.read('gzbeta_libview', ''); return v === 'list' || v === 'card' ? v : innerWidth <= 720 ? 'list' : 'card'; };
  /* 精簡列：一顆兩行，點開才顯示完整卡片。灰色是對這個角色沒加分的詞條 */
  const libRow = (x) => { const p = echoPct(x.r), g = grade(p); return `<details><summary>${avatar(x.h.global.role, 'b-av b-s')}<span class="em"><b>${esc(x.cost)}C ${esc(stat(GZ.mainKey(x.e)))}</b>${setIcon(x.set)}<small>${esc(sonataName(x.set))}</small></span><span class="es">${(x.e.subs || []).filter((s) => s.name).map((s) => { const k = ui.statKey(s); return `<span class="${x.w && !(x.w[k] > 0) ? 'dead' : ''}">${esc(stat(k))} ${esc(String(s.val).replace('%', ''))}</span>`; }).join('')}</span><span class="ep"><b>${x.r ? echoText(x.r) : '–'}</b><span class="badge ${g.cls}">${x.r ? g.letter : '–'}</span></span></summary><div>${GZ.echoCard(x.e, x.r, 0, false, x.w)}<a class="btn" href="#/c/${encodeURIComponent(x.h.id)}/report">${T(`看${x.h.global.role}`, `Open ${roleName(x.h.global.role)}`)}</a></div></details>`; };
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
      <div class="b-row" style="justify-content:space-between;margin-bottom:10px"><p class="b-mut">${T(`${rows.length} 顆`, `${rows.length} echoes`)}</p><div class="seg2" role="group" aria-label="${T('顯示方式', 'View')}">${[['list', T('精簡', 'List')], ['card', T('卡片', 'Cards')]].map(([v, t]) => `<button type="button" data-act="lib-view" data-v="${v}" aria-pressed="${libView() === v}">${t}</button>`).join('')}</div></div>
      ${!rows.length ? `<p class="empty">${T('沒有符合條件的聲骸', 'No matching echoes')}</p>` : libView() === 'list' ? `<div class="elist">${rows.slice(0, lib.limit).map(libRow).join('')}</div>` : `<div class="b-echoes" style="grid-template-columns:repeat(auto-fill,minmax(min(230px,100%),1fr))">${rows.slice(0, lib.limit).map((x) => `<div style="display:grid;grid-template-rows:auto 1fr;gap:6px"><a class="b-row" href="#/c/${encodeURIComponent(x.h.id)}/report" style="text-decoration:none;color:var(--t2);font-size:14px;min-height:44px">${avatar(x.h.global.role, 'b-av b-s')}${esc(roleName(x.h.global.role))}</a>${GZ.echoCard(x.e, x.r, 0, false, x.w)}</div>`).join('')}</div>`}
      ${rows.length > lib.limit ? `<div class="empty"><button type="button" class="btn" data-act="lib-more">${T('再多顯示', 'Show more')}</button></div>` : ''}`;
  }

  /* ---- 更多：備份、工具、診斷資訊 ---- */
  const REASON = { 'before-reset': ['重置前自動備份', 'Before reset'], auto: ['每日自動', 'Daily'], 'before-restore': ['還原前自動', 'Before restore'], manual: ['手動', 'Manual'] };
  function more() {
    const list = GZ.resource('backups', () => GZ.backups());
    return `<div class="head"><h1>${T('備份與設定', 'Backup and settings')}</h1></div>
      <section><div class="head"><div><h2>${T('雲端資料', 'Cloud data')}</h2><p class="b-mut">${T('分析完成就會自動上傳，用 UID 記錄，和舊版共用。換手機或清掉瀏覽器後，輸入 UID 就能載回來。目標、自訂權重和編隊只存在這台裝置，換裝置請用下面的匯出。', 'Finished analyses upload automatically under your UID, shared with the old version. Enter your UID on any device to load them. Goals, weights and teams stay on this device; use Export below to move them.')}</p></div></div>${/^\d{9}$/.test(GZ.uid()) ? cloudLine() : `<p class="sub">${T('還沒載入 UID', 'No UID loaded')}</p>`}</section>
      <section class="gap"><div class="head"><div><h2>${T('本機備份', 'Local backups')}</h2><p class="b-mut">${T('存在這台裝置的瀏覽器裡，每天自動一份，保留最近 3 份。舊版的紀錄也包含在內。', 'Kept in this browser, once a day, last 3 kept. Includes old-version records.')}</p></div></div>
        <div class="b-row"><button type="button" class="btn pri" data-act="backup">${T('立刻備份', 'Back up now')}</button><button type="button" class="btn" data-act="export">${T('匯出成檔案', 'Export file')}</button><button type="button" class="btn" data-act="import">${T('從檔案還原', 'Restore from file')}</button></div>
        <ul class="list" style="margin-top:8px">${(list || []).map((b) => `<li><div>${esc(new Date(b.ts).toLocaleString())}<p class="b-mut">${T(...(REASON[b.reason] || REASON.manual))}　${fmt(b.size / 1024, 0)} KB</p></div><button type="button" class="btn" data-act="restore" data-id="${esc(b.id)}">${T('還原', 'Restore')}</button></li>`).join('') || `<li><p class="b-mut">${list === undefined ? T('讀取中…', 'Loading…') : T('還沒有備份', 'No backups yet')}</p></li>`}</ul></section>
      <section class="gap"><h2>${T('設定', 'Settings')}</h2><ul class="list"><li><div>${T('評分標準', 'Scoring standard')}<p class="b-mut">${isWw() ? T('WWUID：主詞條和副詞條都算，單顆滿分 50、總分 250，等級 SSS 到 C。', 'WWUID: main and substats, 50 per echo, 250 total, SSS to C.') : T('GAME ZH：只算副詞條，用理論最高分的百分比，等級 S+ 到 C。', 'GAME ZH: substats only, percent of the best possible, S+ to C.')}</p></div>${GZ.modeSwitch()}</li><li><div>${T('語言', 'Language')}</div><select id="lang" aria-label="Language"><option value="zh"${g_lang === 'en' ? '' : ' selected'}>繁體中文</option><option value="en"${g_lang === 'en' ? ' selected' : ''}>English</option></select></li>
        <li><div>${T('外觀', 'Appearance')}</div><select id="theme" aria-label="${T('外觀', 'Appearance')}">${[['dark', '深色', 'Dark'], ['light', '淺色', 'Light'], ['auto', '跟隨系統', 'Match system']].map(([v, zh, en]) => `<option value="${v}"${GZ.theme() === v ? ' selected' : ''}>${T(zh, en)}</option>`).join('')}</select></li>
        <li><div>${T('自動下載全服資料', 'Load server data automatically')}<p class="b-mut">${T('約 10 MB，每 12 小時最多一次。關掉後要看名次時再手動載入。', 'About 10 MB, at most every 12 hours.')}</p></div><select id="auto-rank" aria-label="${T('自動下載全服資料', 'Load server data automatically')}"><option value="1">${T('開', 'On')}</option><option value="0"${GZ.autoRank() ? '' : ' selected'}>${T('關', 'Off')}</option></select></li>
        <li><div>${T('清除快取並重新載入', 'Clear cache and reload')}<p class="b-mut">${T('權重、圖示和全服資料會重新下載，紀錄不受影響。', 'Weights, icons and server data are re-downloaded. Records are kept.')}</p></div><button type="button" class="btn" data-act="flush">${T('清除', 'Clear')}</button></li>
        <li><div>${T('複製診斷資訊', 'Copy diagnostics')}<p class="b-mut">${T('回報問題時一起貼上。不含 UID 和紀錄內容。', 'Paste this when reporting a problem. No UID or records included.')}</p></div><button type="button" class="btn" data-act="diag">${T('複製', 'Copy')}</button></li>
        <li><div>${T('重置這台裝置', 'Reset this device')}<p class="b-mut">${T('恢復預設設定，或清空這台裝置上的資料。雲端資料不會被刪除。', 'Restore defaults or clear this device. Cloud data is not deleted.')}</p></div><button type="button" class="btn danger" data-act="reset">${T('重置', 'Reset')}</button></li></ul></section>`;
  }
  GZ.modeSwitch = () => `<div class="seg2" role="group" aria-label="${T('評分標準', 'Scoring standard')}">${[['zh', 'GAME ZH'], ['ww', 'WWUID']].map(([m, n]) => `<button type="button" data-act="score-mode" data-mode="${m}" aria-pressed="${GZ.ww.mode === m}">${n}</button>`).join('')}</div>`;
  GZ.pages = { home, features, ranking, rankImage, library, more, DEMO, view, lib, find };
})();

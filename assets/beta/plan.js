/* 養成：全帳號目標進度、聲骸互換建議、成長曲線、自訂權重。分數一律用 ui.evaluate／ui.scorer，不另外算 */
(function () {
  'use strict';
  const { T, ui } = GZ;
  const { esc, $, icon, fmt, int, roleName, stat, avatar, splitCost, grade, grades, isWw, totalText, deltaText, evaluate, toast, dialog } = ui;
  const idOf = (h) => encodeURIComponent(h.id);

  /* ================= 目標 =================
     依評分標準分開存。鍵名不用 gzbeta_ 開頭，才會進每日備份 */
  const GOALS = 'gamezh_goals';
  const mode = () => (isWw() ? 'ww' : 'zh');
  const readGoals = () => { const g = GZ.read(GOALS, {}); return g && typeof g === 'object' ? g : {}; };
  function goalOf(role) {
    const g = readGoals()[mode()] || {}, list = grades().slice(0, -1).map((x) => x[0]), ok = (v) => list.includes(v);
    const own = (g.roles || {})[role];
    return ok(own) ? own : ok(g.def) ? g.def : list[isWw() ? 2 : 1];
  }
  function setGoal(role, value) {
    const all = readGoals(), g = all[mode()] = { roles: {}, ...all[mode()] };
    if (role) g.roles[role] = value; else { g.def = value; g.roles = {}; }
    if (!GZ.write(GOALS, all)) toast(T('瀏覽器儲存空間已滿，目標沒有存下來', 'Browser storage is full; goal not saved'), 'bad');
  }
  const goalLabel = (pct) => totalText(pct, 0) + (isWw() ? T(' 分', ' pts') : '');
  const goalOptions = (cur) => grades().slice(0, -1).map(([min, letter, zh, en]) => `<option value="${min}"${min === cur ? ' selected' : ''}>${letter} ${T(zh, en)}（${goalLabel(min)}）</option>`).join('');

  /* 總分就是各顆 % 的平均；WWUID 固定除以 5 顆，GAME ZH 只除以有資料的 */
  const slots = (ev) => (isWw() ? 5 : ev.echoes.filter(Boolean).length) || 1;
  /* 要把幾顆換成「目標水準」才會達標：從最弱的開始換 */
  function need(ev, goal) {
    const n = slots(ev), left = ev.echoes.map((r, i) => ({ i, p: r ? r.totalPercentage : 0, r })).filter((x) => x.r || isWw()).sort((a, b) => a.p - b.p);
    let sum = left.reduce((t, x) => t + x.p, 0); const swap = [];
    for (const x of left) { if (sum / n >= goal - 1e-9 || x.p >= goal) break; sum += goal - x.p; swap.push(x); }
    return swap;
  }

  /* ================= 聲骸互換 =================
     只配對同 Cost、同套裝、同主詞條的，換過去套裝效果和主詞條都不變，差別只有副詞條 */
  function swapPool(loose) {
    const list = [];
    for (const h of GZ.roster(GZ.uid())) {
      const ev = evaluate(h);
      if (ev.missing) continue;
      const scorer = ui.scorer(h.global.role, ev.chain, ui.majorSet(h.echoes), isWw() ? null : ev.index);
      if (!scorer) continue;
      h.echoes.forEach((e, i) => { const c = splitCost(e), main = GZ.mainKey(e), r = ev.echoes[i]; if (r && c.set && main) list.push({ h, ev, e, i, scorer, n: slots(ev), p: r.totalPercentage, set: c.set, sets: h.echoes.map((x) => splitCost(x).set), key: [c.cost, loose ? '' : c.set, main].join('|') }); });
    }
    return list;
  }
  const gainOf = (a, b) => { const r = a.scorer.run(b.e); return r ? (r.totalPercentage - a.p) / a.n : -100; }; // a 換上 b 之後，a 的角色總分差多少
  /* 換掉一顆之後，原本那套剩幾件；件數沒變就回傳空字串 */
  const setLoss = (a, b) => { if (a.set === b.set) return ''; const n = a.sets.filter((s) => s === a.set).length; return `${sonataName(a.set)} ${n}→${n - 1}`; };
  function pairs(onlyId, loose = false) {
    const groups = new Map();
    for (const x of swapPool(loose)) { if (!groups.has(x.key)) groups.set(x.key, []); groups.get(x.key).push(x); }
    const out = [];
    for (const g of groups.values()) for (let i = 0; i < g.length; i++) for (let j = i + 1; j < g.length; j++) {
      let a = g[i], b = g[j];
      if (a.h === b.h) continue;
      if (onlyId) { if (String(b.h.id) === onlyId) [a, b] = [b, a]; if (String(a.h.id) !== onlyId) continue; }
      let da = gainOf(a, b), db = gainOf(b, a);
      if (!onlyId && db > da) { [a, b] = [b, a]; [da, db] = [db, da]; }
      if (da >= .5 && da + db >= .5) out.push({ a, b, da, db, net: da + db });
    }
    out.sort((x, y) => y.net - x.net);
    /* 一顆聲骸只出現在一組建議裡，照著做才不會互相衝突 */
    const used = new Set(), id = (x) => x.h.id + '#' + x.i;
    return out.filter(({ a, b }) => { if (used.has(id(a)) || used.has(id(b))) return false; used.add(id(a)); used.add(id(b)); return true; });
  }
  const delta = (d) => `<b class="${d > .05 ? 'b-good' : d < -.05 ? 'b-bad' : 'b-mut'}">${Math.abs(d) < .05 ? T('不變', 'same') : deltaText(d)}</b>`;
  const echoName = (x) => { const c = splitCost(x.e); return `${c.cost}C ${stat(GZ.mainKey(x.e))}`; };
  const side = (x, d, lost = '') => `<a href="#/c/${idOf(x.h)}/report">${avatar(x.h.global.role, 'b-av b-s')}<span>${esc(roleName(x.h.global.role))}<small>${T(`第 ${x.i + 1} 顆`, `Echo ${x.i + 1}`)}　${delta(d)}</small>${lost ? `<small class="lost">${esc(lost)}</small>` : ''}</span></a>`;
  const swapRow = ({ a, b, da, db }) => `<li><p>${ui.setIcon(splitCost(a.e).set)}<span>${esc(echoName(a))}</span><span class="b-mut">${a.set === b.set ? esc(sonataName(a.set)) : T('不同套裝', 'Different sets')}</span></p>${side(a, da, setLoss(a, b))}${icon('swap')}${side(b, db, setLoss(b, a))}</li>`;
  const SWAP_NOTE = () => T('只列同 Cost、同套裝、同主詞條的組合。換之前確認身上沒有同一隻聲骸，否則套裝件數會少算。', 'Same cost, set and main stat only. Check you do not end up with the same echo twice, or the set bonus counts one less.');
  /* 診斷頁用：這個角色可以跟誰換 */
  function swapsFor(item) {
    if (!GZ.roster(GZ.uid()).some((h) => String(h.id) === String(item.id))) return '';
    const list = pairs(String(item.id)).slice(0, 3);
    return list.length ? `<section class="gap"><div class="head"><div><h2>${T('不用重刷，跟自己的角色換', 'Swap with your own characters')}</h2><p class="b-mut">${SWAP_NOTE()}</p></div></div><ul class="swaps">${list.map(swapRow).join('')}</ul></section>` : '';
  }

  /* ================= 養成頁 ================= */
  const view = { sort: 'near', swaps: 6, loose: false };
  function page() {
    const head = `<div class="head"><div><h1>${T('養成規劃', 'Build planner')}</h1><p class="b-mut">${T('訂一個目標，看每個角色還差幾顆', 'Set a goal and see how many echoes each character still needs')}</p></div>`;
    const list = GZ.roster(GZ.uid()).map((h) => ({ h, ev: evaluate(h) })).filter((x) => !x.ev.missing);
    if (!list.length) return head + `</div><div class="empty"><p>${T('先載入 UID 或分析一張角色圖，這裡就會排出養成順序。', 'Load a UID or analyse a character first.')}</p><a class="btn pri" href="#/">${T('去載入', 'Load')}</a></div>`;
    const rows = list.map((x) => { const goal = goalOf(x.h.global.role); return { ...x, goal, gap: goal - x.ev.pct, swap: need(x.ev, goal) }; });
    const todo = rows.filter((x) => x.gap > 1e-9), done = rows.filter((x) => x.gap <= 1e-9).sort((a, b) => b.ev.pct - a.ev.pct);
    todo.sort(view.sort === 'far' ? (a, b) => b.gap - a.gap : (a, b) => a.swap.length - b.swap.length || a.gap - b.gap);
    const avg = rows.reduce((n, x) => n + x.ev.pct, 0) / rows.length, all = pairs('', view.loose), lows = todo.reduce((n, x) => n + x.swap.length, 0);
    const spread = grades().map(([, letter, zh, en], i) => ({ letter, name: T(zh, en), cls: ui.gradeCls(i), n: rows.filter((x) => grade(x.ev.pct).letter === letter).length }));
    return head + `<label class="b-row"><span class="b-mut">${T('全部角色的目標', 'Goal for everyone')}</span><select id="plan-def">${goalOptions(goalOf(''))}</select></label></div>
      <dl class="facts four"><div><dt>${T('已達標', 'On goal')}</dt><dd>${done.length}<small> / ${rows.length}</small></dd></div><div><dt>${T('平均總分', 'Average score')}</dt><dd>${totalText(avg)}</dd></div><div><dt>${T('還要換的聲骸', 'Echoes to replace')}</dt><dd>${int(lows)}<small> ${T('顆', '')}</small></dd></div><div><dt>${T('可以互換的組合', 'Useful swaps')}</dt><dd>${all.length}<small> ${T('組', '')}</small></dd></div></dl>
      <ul class="spread" aria-label="${T('等級分布', 'Grades')}">${spread.map((s) => `<li class="${s.cls}${s.n ? '' : ' zero'}"><span class="badge">${s.letter}</span><span>${s.name}</span><b class="num">${s.n}</b></li>`).join('')}</ul>
      <section class="gap"><div class="head"><div><h2>${T('還沒達標', 'Below goal')}</h2><p class="b-mut">${T('「要換幾顆」是把最弱的換成目標水準後，總分剛好達標需要的數量', 'Count = weakest echoes to bring up to goal level before the total gets there')}</p></div>${todo.length > 1 ? `<label class="b-row"><span class="b-mut">${T('排序', 'Sort')}</span><select id="plan-sort"><option value="near">${T('最快達標', 'Closest to goal')}</option><option value="far"${view.sort === 'far' ? ' selected' : ''}>${T('差最多', 'Furthest from goal')}</option></select></label>` : ''}</div>
      ${todo.length ? `<ul class="plan">${todo.map(planRow).join('')}</ul>` : `<p class="sub">${T('全部都達標了，可以把目標再往上調。', 'Everyone is on goal. Try raising it.')}</p>`}</section>
      <section class="gap"><div class="head"><div><h2>${T('互換就能變強', 'Swap to improve')}</h2><p class="b-mut">${view.loose ? T('同 Cost、同主詞條，套裝可能不同。分數不含套裝效果，件數變少的會標出來，請自己衡量。', 'Same cost and main stat, any set. Scores ignore set bonuses; lost pieces are marked.') : SWAP_NOTE()}</p></div><label class="ck"><input type="checkbox" id="plan-loose"${view.loose ? ' checked' : ''}>${T('也列出不同套裝的', 'Include different sets')}</label></div>${all.length ? `<ul class="swaps">${all.slice(0, view.swaps).map(swapRow).join('')}</ul>${all.length > view.swaps ? `<div class="empty"><button type="button" class="btn" data-act="plan-more">${T('再多顯示', 'Show more')}</button></div>` : ''}` : `<p class="sub">${view.loose ? T('目前沒有換了會更好的組合。', 'No swap would help right now.') : T('同套裝裡沒有換了會更好的組合，可以勾選「也列出不同套裝的」再找一次。', 'Nothing within the same set. Try including different sets.')}</p>`}</section>
      ${done.length ? `<section class="gap"><div class="head"><h2>${T('已經達標', 'On goal')}</h2></div><ul class="plan">${done.map(planRow).join('')}</ul></section>` : ''}`;
  }
  function planRow({ h, ev, goal, gap, swap }) {
    const role = h.global.role, g = grade(ev.pct), left = swap.map((x) => (h.echoes[x.i] ? splitCost(h.echoes[x.i]).cost + 'C' : T('缺一顆', 'empty')));
    return `<li class="${g.cls}"><a href="#/c/${idOf(h)}/report">${avatar(role)}<span><b>${esc(roleName(role))}</b><small>${gap > 1e-9 ? swap.length > 4 ? T('五顆都還沒到目標水準', 'All five are below goal level') : T(`換 ${swap.length} 顆：${left.join('、')}`, `Replace ${swap.length}: ${left.join(', ')}`) : T('達標', 'On goal')}</small></span></a>
      <span class="meter" role="img" aria-label="${T(`目前 ${totalText(ev.pct)}，目標 ${goalLabel(goal)}`, `Now ${totalText(ev.pct)}, goal ${goalLabel(goal)}`)}"><span class="b-bar"><i style="width:${Math.min(100, ev.pct)}%"></i></span><i class="goal" style="left:${goal}%"></i></span>
      <span class="now num"><b>${totalText(ev.pct)}</b><small>${gap > 1e-9 ? T(`差 ${deltaText(gap).slice(1)}`, `${deltaText(gap).slice(1)} to go`) : g.name}</small></span>
      <select data-goal="${esc(role)}" id="goal-${esc(role)}" aria-label="${T(`${role}的目標`, `Goal for ${esc(roleName(role))}`)}">${goalOptions(goal)}</select></li>`;
  }

  /* ================= 成就：全部由這台裝置上的紀錄算出來 ================= */
  function awards() {
    const head = `<p class="b-mut" style="margin-bottom:12px">${T('依這台裝置上的紀錄計算，會跟著目前的評分標準變', 'Based on the records on this device and the current scoring standard')}</p>`;
    const uid = GZ.uid(), all = GZ.history().filter((h) => !GZ.isLocal(h) && (!uid || !h.global.uid || String(h.global.uid) === uid));
    if (!all.length) return head + `<div class="empty"><p>${T('先載入 UID 或分析一張角色圖，才有紀錄可以統計。', 'Load a UID or analyse a character first.')}</p><a class="btn pri" href="#/">${T('去載入', 'Load')}</a></div>`;
    /* 同一顆聲骸會在多筆紀錄重複出現，只算一次，留分數最高的那次 */
    const seen = new Map(), top = grades()[isWw() ? 2 : 1][0]; let peak = null;
    for (const h of all) {
      const ev = evaluate(h); if (ev.missing) continue;
      if (!peak || ev.pct > peak.pct) peak = { h, pct: ev.pct };
      h.echoes.forEach((e, i) => { const r = ev.echoes[i]; if (!r || !(e.subs || []).length) return; const c = splitCost(e), key = [c.cost, c.set, fixMainStatName(e.main1), ...e.subs.map((s) => ui.statKey(s) + parseFloat(s.val)).sort()].join('|'), old = seen.get(key); if (!old || r.totalPercentage > old.p) seen.set(key, { h, e, r, i, p: r.totalPercentage, w: ev.weights }); });
    }
    const echoes = [...seen.values()].sort((a, b) => b.p - a.p), good = echoes.filter((x) => x.p >= top).length, cv = (x) => { const c = getCVInfo(x.e); return +c.cr * 2 + +c.cd; }, crit = Math.max(0, ...echoes.map(cv));
    const lines = echoes.reduce((n, x) => n + x.e.subs.filter((s) => s.valid && /^暴擊/.test(s.name)).length, 0), roles = new Set(all.map((h) => h.global.role)).size, grads = GZ.roster(uid).filter((h) => evaluate(h).pct >= top).length, best = peak ? peak.pct : 0, letter = grades()[isWw() ? 2 : 1][1];
    const list = [['初試探尋', 'First steps', T('累積 10 筆分析', '10 analyses'), all.length, 10], ['聲骸大師', 'Echo master', T('累積 50 筆分析', '50 analyses'), all.length, 50], ['百變幻影', 'Many faces', T('分析過 5 個角色', '5 characters'), roles, 5], ['群星閃耀', 'Full cast', T('分析過 20 個角色', '20 characters'), roles, 20],
      ['大畢業達人', 'Graduate', T(`拿到 1 顆 ${letter} 級以上的聲骸`, `1 echo at ${letter} or above`), good, 1], ['精品收藏家', 'Collector', T(`拿到 25 顆 ${letter} 級以上的聲骸`, `25 echoes at ${letter} or above`), good, 25], ['雷霆之力', 'Thunder', T('累積 150 條雙暴詞條', '150 crit substats'), lines, 150], ['雙暴入魂', 'Crit soul', T('單顆副詞條雙暴達 36（暴擊×2＋暴傷）', 'One echo with 36 crit value'), crit, 36],
      ['五星陣容', 'Dream team', T(`5 個角色總分到 ${letter}`, `5 characters at ${letter}`), grads, 5], ['巔峰造極', 'Summit', T(`角色總分到 ${grades()[0][1]}（${goalLabel(grades()[0][0])}）`, `Reach ${grades()[0][1]} with one character`), isWw() ? best * 2.5 : best, isWw() ? grades()[0][0] * 2.5 : grades()[0][0]],
      ['天選之人', 'Chosen one', T('挑戰抽獎開出 90% 以上', '90% in the challenge'), GZ.rewards.best(), 90], ['測試先鋒', 'Beta pioneer', T('填過測試版問卷', 'Filled in the beta survey'), GZ.rewards.surveyDone() ? 1 : 0, 1]];
    const got = list.filter((x) => x[3] >= x[4]).length, num = (n) => (Number.isInteger(n) ? int(n) : fmt(n));
    return head + `<dl class="facts four"><div><dt>${T('已解鎖', 'Unlocked')}</dt><dd>${got}<small> / ${list.length}</small></dd></div><div><dt>${T('分析紀錄', 'Analyses')}</dt><dd>${int(all.length)}</dd></div><div><dt>${T('不同的聲骸', 'Unique echoes')}</dt><dd>${int(echoes.length)}</dd></div><div><dt>${T('最高總分', 'Best score')}</dt><dd>${peak ? totalText(best) : '–'}${peak ? `<small> ${esc(roleName(peak.h.global.role))}</small>` : ''}</dd></div></dl>
      <ul class="awards">${list.map(([zh, en, text, now, max]) => `<li class="${now >= max ? 'got' : ''}">${icon(now >= max ? 'medal' : 'lock')}<div><b>${T(zh, en)}</b><p>${text}</p><span class="b-bar"><i style="width:${Math.min(100, (now / max) * 100)}%"></i></span></div><span class="num">${now >= max ? T('完成', 'Done') : `${num(now)} / ${num(max)}`}</span></li>`).join('')}</ul>
      <section class="gap"><div class="head"><h2>${T('最強的五顆聲骸', 'Your five best echoes')}</h2></div><div class="deck"><div class="b-echoes">${echoes.slice(0, 5).map((x) => `<div class="own"><a class="b-row" href="#/c/${idOf(x.h)}/report">${avatar(x.h.global.role, 'b-av b-s')}${esc(roleName(x.h.global.role))}</a>${GZ.echoCard(x.e, x.r, x.i, false, x.w)}</div>`).join('')}</div></div></section>`;
  }

  /* ================= 成長曲線：同一個角色歷次上傳的總分 ================= */
  function trend(past, ev, item) {
    const pts = past.filter((h) => !GZ.isLocal(h) && GZ.timeOf(h)).map((h) => ({ h, t: GZ.timeOf(h), pct: evaluate(h, ev.index).pct })).sort((a, b) => a.t - b.t).slice(-60);
    if (pts.length < 2) return '';
    const t0 = pts[0].t, span = pts.at(-1).t - t0 || 1, min = Math.min(...pts.map((p) => p.pct)), max = Math.max(...pts.map((p) => p.pct));
    const pad = Math.max(3, (max - min) * .2), lo = Math.max(0, min - pad), hi = Math.min(100, max + pad);
    const x = (p) => ((p.t - t0) / span) * 100, y = (v) => 100 - ((v - lo) / (hi - lo)) * 100;
    const lines = grades().filter((g) => g[0] > lo && g[0] < hi), d = max - pts[0].pct, day = (t) => new Date(t).toLocaleDateString();
    return `<section class="gap"><div class="head"><div><h2>${T('成長曲線', 'Progress')}</h2><p class="b-mut">${T(`${pts.length} 筆紀錄，最高 ${totalText(max)}${d > .05 ? `，比第一筆 ${deltaText(d)}` : ''}`, `${pts.length} records, best ${totalText(max)}${d > .05 ? `, ${deltaText(d)} since the first` : ''}`)}</p></div>${item.id === 'demo' ? '' : `<button type="button" class="btn" data-act="mk-growth" data-id="${idOf(item)}">${icon('image')}${T('做成 GIF 或圖片', 'Make a GIF or image')}</button>`}</div>
      <figure class="trend" aria-label="${T(`從 ${totalText(pts[0].pct)} 到 ${totalText(pts.at(-1).pct)}`, `From ${totalText(pts[0].pct)} to ${totalText(pts.at(-1).pct)}`)}"><div class="plot">${lines.map((g) => `<span class="lv" style="top:${y(g[0])}%"><em>${g[1]} ${totalText(g[0], 0)}</em></span>`).join('')}
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><polyline points="${pts.map((p) => `${x(p).toFixed(2)},${y(p.pct).toFixed(2)}`).join(' ')}"/></svg>
        ${pts.map((p) => `<a href="#/c/${idOf(p.h)}/compare" class="${String(p.h.id) === String(item.id) ? 'on' : ''}" style="left:${x(p)}%;top:${y(p.pct)}%" data-tip="${esc(day(p.t))}　${totalText(p.pct)}" aria-label="${esc(day(p.t))} ${totalText(p.pct)}"></a>`).join('')}</div>
        <figcaption><span>${esc(day(t0))}</span><span>${esc(day(pts.at(-1).t))}</span></figcaption></figure></section>`;
  }

  /* ================= 自訂權重（只用在 GAME ZH 標準） =================
     當成該角色多出來的一個流派，放在最後面，不影響原本流派的編號 */
  const CUSTOM = 'gamezh_custom_weights';
  const KEYS = Object.keys(ui.COLS);
  const clean = (w) => Object.fromEntries(KEYS.map((k) => [k, Math.min(100, Math.max(0, +((w || {})[k]) || 0))]));
  const readCustom = () => { const v = GZ.read(CUSTOM, {}); return v && typeof v === 'object' ? v : {}; };
  function applyCustom() {
    const all = readCustom();
    for (const role in g_currentWeights) {
      const list = g_currentWeights[role].filter((b) => !b.isCustom), w = all[role] && clean(all[role].w);
      if (w && Object.values(w).some(Boolean)) list.push({ name: T('自訂權重', 'Custom weights'), minChain: 99, weights: w, desc: '', isCustom: true });
      g_currentWeights[role] = list;
    }
  }
  const workerMap = () => Object.fromEntries(Object.entries(readCustom()).filter(([, v]) => v && v.w).map(([r, v]) => [r, clean(v.w)]).filter(([, w]) => Object.values(w).some(Boolean)));
  const sync = () => { applyCustom(); return GZ.rank.custom(workerMap(), T('自訂權重', 'Custom weights')).catch(() => {}).then(() => { GZ.clearRankCache(); GZ.hooks.refresh(); }); };
  GZ.custom = {
    apply: applyCustom, sync,
    active: (role) => { const v = readCustom()[role]; return v && v.on ? ui.buildsOf(role).findIndex((b) => b.isCustom) : -1; },
    choose(role, index) { const all = readCustom(); if (!all[role]) return; all[role].on = !!(ui.buildsOf(role)[index] || {}).isCustom; GZ.write(CUSTOM, all); },
  };
  function editWeights(item) {
    const role = item.global.role, ev = ui.evaluateZh(item), has = !!readCustom()[role], base = ui.buildsOf(role)[autoSelectBuild(role, ev.chain)];
    if (!base) return;
    const now = clean((has ? ui.buildsOf(role).find((b) => b.isCustom) || base : base).weights);
    let el = null;
    const box = dialog(T(`${role}的自訂權重`, `Custom weights: ${roleName(role)}`), `<p class="b-mut">${T('數字越大越重要，0 代表沒用。只影響這台裝置看到的分數，不會改到上傳內容和全服名次。', 'Higher means more important, 0 means useless. Only changes scores on this device, not uploads or the ranking.')}</p><div class="live" style="margin-top:0;top:-18px" aria-live="polite"></div>
      <form id="cw"><div class="cw">${KEYS.map((k) => `<label><span>${esc(stat(k))}</span><input class="in" type="number" inputmode="decimal" min="0" max="100" step="any" name="${k}" value="${+now[k].toFixed(3)}"></label>`).join('')}</div>
      <div class="b-row end" style="margin-top:18px">${has ? `<button type="button" class="btn danger" id="cw-del" style="margin-right:auto">${T('刪除自訂', 'Delete')}</button>` : ''}<button type="button" class="btn" id="cw-base">${T('填回預設', 'Fill defaults')}</button><button class="btn pri">${T('儲存並套用', 'Save and use')}</button></div></form>`, { onOpen: (x) => { el = x; } });
    const form = $('#cw', el), value = () => clean(Object.fromEntries(KEYS.map((k) => [k, form.elements[k].value])));
    const live = () => {
      const w = value(), rs = item.echoes.map((e) => calculateEchoScore(e, { ...w })).filter(Boolean), pct = Math.min(100, rs.reduce((n, r) => n + r.totalPercentage, 0) / (rs.length || 1)), g = ui.grade(pct);
      $('.live', el).innerHTML = `<span class="big num">${fmt(pct)}%</span><span class="badge ${g.cls}">${g.letter}</span><span class="sub">${T(`預設 ${fmt(ui.evaluateZh(item, ui.buildsOf(role).indexOf(base)).pct)}%`, `Default ${fmt(ui.evaluateZh(item, ui.buildsOf(role).indexOf(base)).pct)}%`)}</span>`;
    };
    live(); form.oninput = live;
    $('#cw-base', el).onclick = () => { const w = clean(base.weights); KEYS.forEach((k) => { form.elements[k].value = +w[k].toFixed(3); }); live(); };
    const store = async (entry, text) => { const all = readCustom(); if (entry) all[role] = entry; else delete all[role]; if (!GZ.write(CUSTOM, all)) return toast(T('瀏覽器儲存空間已滿，沒有存下來', 'Browser storage is full'), 'bad'); ui.picks.delete(role); el.close('ok'); await box; await sync(); toast(text, 'ok'); };
    if (has) $('#cw-del', el).onclick = () => store(null, T('已改回預設權重', 'Back to default weights'));
    form.onsubmit = (e) => { e.preventDefault(); const w = value(); if (!Object.values(w).some(Boolean)) return toast(T('至少要有一項大於 0', 'At least one weight must be above 0'), 'bad'); store({ w, on: true }, T('已套用自訂權重', 'Custom weights applied')); };
  }

  function change(e) {
    const { id, value, dataset } = e.target;
    if (id === 'plan-def') setGoal('', +value); else if (id === 'plan-sort') view.sort = value; else if (id === 'plan-loose') Object.assign(view, { loose: e.target.checked, swaps: 6 }); else if (dataset.goal) setGoal(dataset.goal, +value); else return false;
    return true;
  }
  GZ.plan = { page, awards, swapsFor, trend, change, pairs, acts: { 'plan-more': () => { view.swaps += 12; }, weights: (b, item) => { if (item) editWeights(item); return false; } } };
})();

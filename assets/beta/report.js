/* 單一角色：診斷、聲骸、比較、傷害 */
(function () {
  'use strict';
  const { T, rank, ui } = GZ;
  const { esc, icon, fmt, int, roleName, stat, statKey, statVal, isPct, avatar, setIcon, splitCost, grade, grades, gradeCls, isWw, totalNum, totalText, totalUnit, deltaText, echoText, evaluate, echoPct, tier, pips, tiersOf } = ui;

  /* 需要背景計算的資料：先回傳 undefined，算好後通知畫面重畫 */
  const cache = new Map();
  function resource(key, load) {
    if (!cache.has(key)) {
      cache.set(key, undefined);
      load().then((v) => { cache.set(key, v === undefined ? null : v); GZ.hooks.refresh(); }, () => cache.set(key, null));
    }
    return cache.get(key);
  }
  GZ.clearRankCache = () => { for (const k of cache.keys()) if (/^(sum|place|page)/.test(k)) cache.delete(k); };
  GZ.dropResource = (key) => cache.delete(key);
  const summary = (role, build) => (rank.info ? resource(`sum|${GZ.ww.mode}|${role}|${build}`, () => rank.ask('summary', { role, build })) : undefined);
  const place = (role, uid, score) => (rank.info ? resource(`place|${GZ.ww.mode}|${role}|${uid}|${score.toFixed(3)}`, () => rank.ask('place', { role, uid, score })) : undefined);

  const mainKey = (e) => (/^(攻擊|生命|防禦)$/.test(e.main1) ? e.main1 + '百分比' : e.main1); // 主詞條一定是百分比；main2 是固定的副屬性（攻擊150、生命2280）
  function subTotals(echoes) {
    const out = {};
    for (const e of echoes) for (const s of e.subs || []) if (s.valid) { const k = statKey(s); out[k] = (out[k] || 0) + (parseFloat(s.val) || 0); }
    return out;
  }
  const costName = (e) => { const c = splitCost(e); return `${c.cost}C${c.set ? ' ' + sonataName(c.set) : ''}`; };

  /* ---- 下一步該做什麼：每一項都用同一套評分重算，不是固定話術 ---- */
  function advise(item, ev, sum) {
    const role = item.global.role, steps = [], perMax = isWw() ? 50 : ev.max / (item.echoes.length || 1), k = ev.k;
    const goal = sum && sum.echo.p75 ? sum.echo.p75 : perMax * .6;
    const after = (delta) => Math.min(100, ((ev.raw + delta) / ev.max) * ev.k * 100);
    const ranked = ev.echoes.map((r, i) => ({ r, i, gap: goal - (r ? r.score : 0) })).filter((x) => x.r).sort((a, b) => b.gap - a.gap);
    ranked.filter((x) => x.gap > perMax * .03).slice(0, 2).forEach(({ r, i, gap }, n) => {
      const e = item.echoes[i], dead = (e.subs || []).filter((s) => s.valid && !(ev.weights[statKey(s)] > 0)).map((s) => stat(statKey(s)));
      steps.push({
        title: n ? T(`再來換 ${costName(e)}`, `Then replace ${costName(e)}`) : T(`先換 ${costName(e)}`, `Replace ${costName(e)} first`), echo: i, gain: after(gap) - ev.pct, score: ev.score + gap * k,
        text: (dead.length ? T(`${dead.join('、')}對${role}沒有加分。`, `${dead.join(', ')} add nothing here. `) : T('詞條都有用，但數值偏低。', 'Useful stats, but low rolls. '))
          + (sum ? T(`這顆 ${fmt(r.score * k)} 分，同角色前 25% 的單顆是 ${fmt(goal * k)} 分。`, `It scores ${fmt(r.score * k)}; the top 25% start at ${fmt(goal * k)}.`) : T(`這顆 ${fmt(r.score * k)} 分，換成一顆 ${fmt(goal * k)} 分的就有這個幅度。`, `It scores ${fmt(r.score * k)}; a ${fmt(goal * k)} echo gives this gain.`)),
      });
    });
    if (sum) {
      for (const cost of [4, 3, 1]) {
        const best = sum.mains[cost][0];
        if (!best || best.share < .4) continue;
        const odd = item.echoes.findIndex((e) => +splitCost(e).cost === cost && fixMainStatName(e.main1) !== best.name && !sum.mains[cost].some((m) => m.name === fixMainStatName(e.main1) && m.share >= .1));
        if (odd >= 0) steps.push({ title: T(`${cost}C 主詞條改成${ui.mainStat(best.name)}`, `Use ${ui.mainStat(best.name)} as ${cost}C main stat`), echo: odd, text: T(`你用的是${ui.mainStat(item.echoes[odd].main1)}，同角色有 ${Math.round(best.share * 100)}% 的 ${cost}C 用${ui.mainStat(best.name)}。${isWw() ? '換過來分數也會提高。' : '主詞條不計入分數，但直接影響傷害。'}`, `${Math.round(best.share * 100)}% of ${cost}C echoes on this character use it. ${isWw() ? 'It also raises the score.' : 'Main stats are not scored but change damage directly.'}`) });
      }
      const sets = {};
      item.echoes.forEach((e) => { const s = splitCost(e).set; if (s) sets[s] = (sets[s] || 0) + 1; });
      const mine = Object.keys(sets).sort((a, b) => sets[b] - sets[a])[0], top = sum.sets[0];
      if (mine && top && top.share > .5 && !sum.sets.some((s) => s.name === mine && s.share >= .08)) steps.push({ title: T(`套裝考慮改成「${top.name}」`, `Consider the ${sonataName(top.name)} set`), text: T(`同角色有 ${Math.round(top.share * 100)}% 的人用這套，你目前主要是「${mine}」。`, `${Math.round(top.share * 100)}% of players on this character use it.`) });
      const er = '共鳴效率', have = subTotals(item.echoes)[er] || 0, mid = sum.median[er] || 0;
      if (ev.weights[er] > 0 && mid - have > 8) steps.push({ title: T('共鳴效率偏低', 'Energy Regen is low'), text: T(`副詞條合計 ${fmt(have)}%，同角色中位數是 ${fmt(mid)}%。大招轉不起來的話先補這個。`, `${fmt(have)}% from substats; the median is ${fmt(mid)}%.`) });
    }
    return steps;
  }

  const STATUS = { success: ['已存到雲端', 'Saved to cloud'], duplicate: ['雲端已有相同紀錄', 'Already in the cloud'], uploading: ['上傳中', 'Uploading'], pending: ['尚未上傳', 'Not uploaded'], wait_fix: ['有欄位要修正', 'Needs a fix'], error: ['上傳失敗', 'Upload failed'], custom_local: ['本機試算稿', 'Local draft'], demo: ['範例資料', 'Sample data'], app: ['從電腦、手機載入', 'From your apps'] };
  GZ.statusOf = (h) => T(...(STATUS[h.uploadStatus] || STATUS.pending));
  function header(item, ev, tab) {
    const g = item.global, gr = grade(ev.pct), st = STATUS[item.uploadStatus], builds = ev.builds;
    const retry = ['pending', 'wait_fix', 'error'].includes(item.uploadStatus);
    return `<div class="who">${avatar(g.role, 'b-av l')}
      <div><h1>${esc(roleName(g.role))}</h1><p class="sub">${esc(g.weapon || T('未辨識武器', 'Unknown weapon'))}　${T(`${ev.chain} 鏈`, `S${ev.chain}`)}</p>
        <div class="b-row" style="margin-top:8px">${builds.length > 1 ? `<label class="b-row"><span class="sr">${T('評分流派', 'Build')}</span><select id="build" data-role="${esc(g.role)}">${builds.map((b, i) => `<option value="${i}"${i === ev.index ? ' selected' : ''}>${esc(b.name)}</option>`).join('')}</select></label>` : ''}${!isWw() && builds.length ? `<button type="button" class="lnk b-row" data-act="weights" style="gap:5px">${icon('sliders')}${T('自訂權重', 'Custom weights')}</button>` : ''}
        <span class="b-mut">${esc(item.ts || '')}</span>${st ? `<span class="b-chip${retry ? ' warn' : ''}">${retry ? icon('warn') : GZ.inCloud(item) ? icon('cloud') : ''}${T(...st)}</span>` : ''}${retry && GZ.canUpload(item) ? `<button type="button" class="btn pri" data-act="up">${T('上傳', 'Upload')}</button>` : retry ? `<button type="button" class="btn" data-act="edit">${T('檢查並上傳', 'Review and upload')}</button>` : ''}</div></div>
      ${ev.missing ? '' : `<div class="total ${gr.cls}"><div class="big num">${totalNum(ev.pct)}${totalUnit()}</div><div class="b-row end" style="margin-top:8px"><span class="badge">${gr.letter}</span><b>${gr.name}</b></div></div>`}</div>`;
  }
  function scale(ev, sum) {
    const at = Math.max(0, Math.min(100, ev.pct)), gr = grade(ev.pct), most = sum ? Math.max(...sum.bins, 1) : 1, mine = Math.min(19, Math.floor(at / 5));
    const p = rank.progress, side = at > 88 ? ' b-r' : at < 12 ? ' l' : '';
    const hist = sum ? `<div class="hist">${sum.bins.map((n, i) => `<i class="${i === mine ? 'mine' : ''}" style="height:${n ? Math.max(2, (n / most) * 100) : 0}%" data-tip="${isWw() ? `${i * 12.5}–${i * 12.5 + 12.5}` : `${i * 5}–${i * 5 + 5}%`}：${T(`${int(n)} 人`, `${int(n)} players`)}"></i>`).join('')}</div>`
      : `<div class="hist b-wait">${sum === null && rank.info ? T('這個角色還沒有全服資料', 'No server data for this character yet') : rank.error ? `<span>${T('全服資料下載失敗：', 'Server data failed: ')}${esc(rank.error)}</span><button type="button" class="btn" data-act="rank-load">${T('再試一次', 'Retry')}</button>` : rank.loading ? `<span id="rank-text">${GZ.rankText(p)}</span>` : rank.info ? T('正在計算全服分布…', 'Computing distribution…') : `<button type="button" class="btn" data-act="rank-load">${T('下載全服資料來比較（約 10 MB）', 'Load server data (about 10 MB)')}</button>`}</div>`;
    const list = grades(), bands = [...list].reverse().map(([min, letter, zh, en], i, all) => { const max = i < all.length - 1 ? all[i + 1][0] : 100; return `<span class="${gradeCls(all.length - 1 - i)}${min === gr.min ? ' now' : ''}" style="flex:${max - min} 0 0">${g_lang === 'en' || isWw() ? letter : `<em>${zh}</em><b class="b-s">${letter}</b>`}</span>`; }).join('');
    return `<figure class="scale" aria-label="${T(`總分 ${totalText(at)}，${gr.name}`, `Score ${totalText(at)}, ${gr.name}`)}">${hist}<div class="bands">${bands}</div><div class="needle${side}" style="left:${at}%"><b>${T('你', 'You')} ${totalText(at)}</b></div></figure>`;
  }
  const rankPct = (pos) => (pos.rank / pos.total) * 100;

  function echoCard(e, r, i, weak, weights) {
    const c = splitCost(e), subs = e.subs || [];
    return `<article class="echo${weak ? ' weak' : ''}"><header>${setIcon(c.set)}<span title="${esc(sonataName(c.set))}">${esc(sonataName(c.set) || T('套裝未辨識', 'Unknown set'))}</span><b class="cost">${esc(c.cost)}C</b></header>
      <div class="b-main"><span>${esc(stat(mainKey(e)) || '–')}</span><span class="b-mut num">${esc(String(e.main2 || '').replace(/(\d)/, ' $1'))}</span></div>
      <ul>${subs.map((s) => { const k = statKey(s), live = !weights || weights[k] > 0; return s.valid ? `<li class="${live ? '' : 'dead'}"><span>${esc(stat(k))}</span><b>${esc(s.val)}</b>${pips(tier(k, s.val), live)}</li>` : `<li class="err"><span>${esc(s.name || '?')}</span><b>${esc(s.val)}</b></li>`; }).join('')}</ul>
      ${r ? `<footer><span>${T(`有效 ${r.validCount} 條`, `${r.validCount} useful`)}${weak ? ` · ${T('最弱', 'weakest')}` : ''}</span><span class="b-row" style="gap:7px"><span class="pct">${echoText(r)}</span><span class="badge ${grade(echoPct(r)).cls}">${grade(echoPct(r)).letter}</span></span></footer>` : ''}</article>`;
  }
  const weakest = (ev) => { let at = -1; ev.echoes.forEach((r, i) => { if (r && (at < 0 || r.score < ev.echoes[at].score)) at = i; }); return at; };
/* 五顆聲骸。手機預設放成一張角色卡（點一下或用手指放大），也可以改成逐顆左右滑 */
  let cards = 0;
  function deck(item, ev, weak) {
    const card = innerWidth <= 720 && !ev.missing, asCard = card && GZ.read('gzbeta_deck', 'card') !== 'one', cv = 'ccv' + (++cards);
    if (asCard) setTimeout(() => { const el = document.getElementById(cv); if (el) GZ.media.still(el, item).catch(() => {}); });
    const seg = card ? `<div class="b-row dseg"><div class="seg2" role="group" aria-label="${T('顯示方式', 'View')}">${[['card', T('角色卡', 'Card')], ['one', T('逐顆看', 'One by one')]].map(([v, t]) => `<button type="button" data-act="deck-view" data-v="${v}" aria-pressed="${asCard === (v === 'card')}">${t}</button>`).join('')}</div>${asCard ? `<span class="b-mut">${T('點一下或用手指放大', 'Tap or pinch to zoom')}</span>` : ''}</div>` : '';
    if (asCard) return `${seg}<div class="orig"><button type="button" class="pic" data-act="pic" aria-label="${T('放大或縮小角色卡', 'Zoom the card')}"><canvas id="${cv}" width="1600" height="900"></canvas></button></div>`;
    return `${seg}<div class="deck"><div class="dnav" role="group" aria-label="${T('五顆聲骸', 'Echoes')}">${item.echoes.map((e, i) => { const p = echoPct(ev.echoes[i]), g = grade(p); return `<button type="button" class="${g.cls}${i === weak ? ' weak' : ''}" data-act="deck" data-i="${i}"${i ? '' : ' aria-current="true"'}><small>${esc(splitCost(e).cost)}C</small><b>${ev.missing ? '–' : fmt(p, 0)}</b></button>`; }).join('')}</div><div class="b-echoes">${item.echoes.map((e, i) => echoCard(e, ev.echoes[i], i, i === weak, ev.weights)).join('')}</div></div>`;
  }
  const echoRow = (item, ev) => deck(item, ev, ev.echoes.length > 1 ? weakest(ev) : -1);
  addEventListener('scroll', (e) => { // 滑到哪一顆，上面的按鈕就跟著亮
    const el = e.target, nav = el.classList && el.classList.contains('b-echoes') && el.previousElementSibling; if (!nav || !nav.matches('.dnav')) return;
    const max = el.scrollWidth - el.clientWidth, n = el.children.length, at = max < 2 ? 0 : Math.round(el.scrollLeft / max * (n - 1));
    [...nav.children].forEach((b, i) => (i === at ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')));
  }, true);
  /* 原圖：和辨識結果放在一起對照。點圖片可以放大 */
  const hasImage = (url) => !!url && url.startsWith(ALLOWED_DOMAIN);
  function viewImage(url, title, item, ev) {
    const lines = item.echoes.map((e, i) => { const { cost } = splitCost(e); return `<li><b>${esc(cost)}C ${esc(ui.mainStat(e.main1))}</b><span>${(e.subs || []).map((s) => `${esc(stat(ui.statKey(s)))} ${esc(s.val)}`).join('　')}</span></li>`; }).join('');
    ui.dialog(title, `<div class="orig"><button type="button" class="pic" data-act="pic" aria-label="${T('放大或縮小', 'Zoom')}"><img src="${esc(url)}" alt="${T('WuWa Bot 產生的角色圖', 'WuWa Bot image')}" referrerpolicy="no-referrer"></button><p class="b-mut" id="orig-msg">${T('點一下或用手指放大', 'Tap or pinch to zoom')}</p></div><h3 style="margin:14px 0 6px">${T('網站讀到的數值', 'What the site read')}</h3><ol class="olist">${lines}</ol><div class="b-row end" style="margin-top:14px"><a class="btn" href="${esc(url)}" target="_blank" rel="noopener">${icon('out')}${T('在新分頁開啟', 'Open in a new tab')}</a></div>`, { cls: 'guide', onOpen: (el) => {
      const pic = el.querySelector('.pic'), img = pic.querySelector('img');
      img.addEventListener('error', () => { pic.hidden = true; el.querySelector('#orig-msg').textContent = T('這張圖已經打不開了，可能是官方刪除了舊圖。下面仍是當時讀到的數值。', 'This image is no longer available. The recorded values are below.'); });
    } });
  }

  function diagnose(item, ev) {
    if (ev.missing) return `<div class="hero">${header(item, ev)}</div><div class="empty"><p>${T(`${isWw() ? 'WWUID' : 'GAME ZH'} 還沒有這個角色的評分權重。`, `${isWw() ? 'WWUID' : 'GAME ZH'} has no weights for this character yet.`)}</p>${(isWw() ? ui.buildsOf(item.global.role).length : GZ.ww.has(item.global.role)) ? `<button type="button" class="btn pri" data-act="score-mode" data-mode="${isWw() ? 'zh' : 'ww'}">${T(`改用 ${isWw() ? 'GAME ZH' : 'WWUID'} 評分`, `Score with ${isWw() ? 'GAME ZH' : 'WWUID'}`)}</button>` : ''}</div>${echoRow(item, ev)}`;
    const role = item.global.role, sum = summary(role, ev.index), uid = String(item.global.uid || ''), pos = ev.index === 0 ? place(role, uid, ev.score) : undefined;
    const steps = advise(item, ev, sum), gr = grade(ev.pct), totals = subTotals(item.echoes);
    const cv = item.echoes.map((e) => getCVInfo(e)), cr = cv.reduce((n, c) => n + +c.cr, 0), cd = cv.reduce((n, c) => n + +c.cd, 0);
    const useful = ev.echoes.reduce((n, r) => n + (r ? r.validCount : 0), 0), lines = item.echoes.reduce((n, e) => n + (e.subs || []).length, 0);
    const bestKey = Object.keys(ev.weights).filter((k) => ev.weights[k] > 0 && ui.COLS[k] !== undefined).map((k) => { const t = tiersOf(k); return [k, ev.unit(k, parseFloat(t[t.length >> 1]), item.echoes[Math.max(0, weakest(ev))])]; }).sort((a, b) => b[1] - a[1])[0];
    const need = gr.next ? (gr.next.min / 100 / ev.k) * ev.max - ev.raw : 0;
    const verdict = [
      pos ? `<span>${T('全服', 'Server')} <b>#${int(pos.rank)}</b> / ${int(pos.total)}（${T('前', 'top')} ${rankPct(pos) < .1 ? '0.1' : fmt(rankPct(pos))}%）</span>` : '',
      gr.next ? `<span>${T(`離${gr.next.name}還差`, `To ${gr.next.name}:`)} <b>${fmt(need * ev.k)} ${T('分', 'pts')}</b>${bestKey ? T(`，約 ${Math.ceil(need / bestKey[1])} 條中等檔位的${stat(bestKey[0])}`, `, about ${Math.ceil(need / bestKey[1])} mid-roll ${stat(bestKey[0])}`) : ''}</span>` : `<span><b>${T('已經是最高等級', 'Top grade reached')}</b></span>`,
    ].join('');
    const parts = {};
    item.echoes.forEach((e) => (e.subs || []).forEach((s) => { const k = statKey(s), v = ev.unit(k, parseFloat(s.val) || 0, e); if (s.valid && v > 0) parts[k] = (parts[k] || 0) + v; }));
    if (isWw()) parts.主詞條 = ev.echoes.reduce((n, r) => n + (r ? r.main : 0), 0);
    const label = (k) => (k === '主詞條' ? T('主詞條', 'Main stats') : stat(k));
    const src = Object.entries(parts).sort((a, b) => b[1] - a[1]), first = src.length ? src[0][1] : 1;
    return `<section class="hero">${header(item, ev)}${scale(ev, sum)}<div class="verdict">${verdict}</div></section>
      <div class="two"><section><div class="head"><h2>${T('接下來這樣練', 'What to do next')}</h2></div>${steps.length ? `<ol class="steps">${steps.map((s) => {
        const next = s.gain && pos ? place(role, uid, s.score) : null;
        return `<li><h3>${esc(s.title)}</h3>${s.gain ? `<span class="gain">${deltaText(s.gain)}<small>${next && next.rank < pos.rank ? `#${int(pos.rank)} → #${int(next.rank)}` : T('總分', 'total')}</small></span>` : ''}<p>${esc(s.text)}</p></li>`; }).join('')}</ol>` : `<p class="sub">${T('五顆都在同角色前 25% 以上，主詞條和套裝也是主流配法，目前沒有明顯該換的。', 'All five echoes are already in the top 25%. Nothing obvious to replace.')}</p>`}
        <div class="b-row" style="margin-top:14px"><button type="button" class="btn" data-act="edit">${icon('edit')}${T('試換聲骸，看分數怎麼變', 'Try changes and see the score')}</button></div>${GZ.plan.swapsFor(item)}</section>
      <section><div class="head"><h2>${T('分數從哪裡來', 'Where the score comes from')}</h2></div><div class="src">${src.map(([k, v]) => `<div data-tip="${esc(label(k))} ${k in totals ? statVal(k, totals[k]) : ''}　${fmt(v * ev.k)} ${T('分', 'pts')}"><span>${esc(label(k))}</span><span class="b-bar"><i style="width:${(v / first) * 100}%"></i></span><span class="num">${Math.round((v / ev.raw) * 100)}%</span></div>`).join('')}</div>
        <dl class="facts" style="margin-top:18px"><div><dt>${T('有效詞條', 'Useful substats')}</dt><dd>${useful}<small> / ${lines}</small></dd></div><div><dt>${T('聲骸總分', 'Echo score')}</dt><dd>${fmt(ev.score)}</dd></div><div><dt>${T('副詞條暴擊', 'Crit rate from substats')}</dt><dd>${fmt(cr)}<small>%</small></dd></div><div><dt>${T('副詞條暴擊傷害', 'Crit damage from substats')}</dt><dd>${fmt(cd)}<small>%</small></dd></div></dl></section></div>
      <section class="gap"><div class="head"><h2>${T('五顆聲骸', 'Echoes')}</h2><span class="b-mut">${T('小格子是詞條檔位，灰色代表對這個角色沒加分', 'Bars show roll tier; grey adds nothing here')}</span></div>${echoRow(item, ev)}</section>`;
  }

  function compare(item, ev) {
    const role = item.global.role, sum = ev.missing ? null : summary(role, ev.index), mine = subTotals(item.echoes);
    const past = GZ.history().filter((h) => h.global.role === role && (!h.global.uid || !item.global.uid || String(h.global.uid) === String(item.global.uid))).sort(GZ.newest);
    const log = past.length ? `<section class="gap"><div class="head"><h2>${T('這個角色的歷次紀錄', 'Past records')}</h2></div><div class="scroll"><table><thead><tr><th>${T('時間', 'Date')}</th><th>${T('武器', 'Weapon')}</th><th class="rt">${T('總分', 'Score')}</th><th class="rt">${T('和這筆差', 'vs. this')}</th><th></th></tr></thead><tbody>${past.slice(0, 60).map((h) => { const x = evaluate(h, ev.index), d = x.pct - ev.pct; return `<tr><td>${esc(h.ts)}${GZ.isLocal(h) ? ` <span class="b-chip">${T('試算', 'Draft')}</span>` : ''}</td><td>${esc(h.global.weapon)}</td><td class="rt">${totalText(x.pct)}</td><td class="rt ${d > .05 ? 'b-good' : d < -.05 ? 'b-bad' : ''}">${Math.abs(d) < .05 ? '–' : deltaText(d)}</td><td class="rt">${String(h.id) === String(item.id) ? `<span class="b-mut">${T('目前這筆', 'Viewing')}</span>` : `<a href="#/c/${encodeURIComponent(h.id)}/report">${T('打開', 'Open')}</a>`}</td></tr>`; }).join('')}</tbody></table></div></section>` : '';
    const grow = ev.missing ? '' : GZ.plan.trend(past, ev, item);
    if (!sum) return `<div class="hero">${header(item, ev)}${ev.missing ? '' : scale(ev, sum)}</div>${grow}${log}`;
    const keys = Object.keys(ui.COLS).filter((k) => ev.weights[k] > 0 || mine[k]).sort((a, b) => (ev.weights[b] || 0) * (parseFloat(tiersOf(b).at(-1)) || 0) - (ev.weights[a] || 0) * (parseFloat(tiersOf(a).at(-1)) || 0));
    const rows = keys.map((k) => { const a = mine[k] || 0, m = sum.median[k] || 0, b = sum.best[k] || 0, top = Math.max(a, m, b, 1e-9) * 1.04; return `<div data-tip="${esc(stat(k))}　${T('你', 'You')} ${statVal(k, a)}　${T('中位數', 'Median')} ${statVal(k, m)}　${T('前五名', 'Top 5')} ${statVal(k, b)}"><span>${esc(stat(k))}</span><span class="track"><i class="you" style="width:${(a / top) * 100}%"></i><i class="mk" style="left:${(m / top) * 100}%"></i><i class="mk top" style="left:${(b / top) * 100}%"></i></span><span class="b-v"><b>${statVal(k, a)}</b><span>${statVal(k, m)}</span><span>${statVal(k, b)}</span></span></div>`; }).join('');
    const mySets = new Set(item.echoes.map((e) => splitCost(e).set));
    return `<div class="hero">${header(item, ev)}</div>${grow}
      <section class="gap"><div class="head"><h2>${T(`副詞條合計，和 ${int(sum.n)} 位玩家比`, `Substat totals vs. ${int(sum.n)} players`)}</h2><p class="b-key"><span><i></i>${T('你', 'You')}</span><span><i class="m"></i>${T('中位數', 'Median')}</span><span><i class="m top"></i>${T('前五名平均', 'Top 5 average')}</span></p></div>
        <div class="cmp"><div class="b-mut" aria-hidden="true"><span></span><span class="none"></span><span class="b-v" style="font-size:13px"><span>${T('你', 'You')}</span><span>${T('中位數', 'Median')}</span><span>${T('前五名', 'Top 5')}</span></span></div>${rows}</div></section>
      <section class="gap">${usage(sum, { weapon: item.global.weapon, sets: mySets, mains: item.echoes.map((e) => splitCost(e).cost + fixMainStatName(e.main1)) })}</section>${log}`;
  }
  /* 大家怎麼配：排行頁和比較頁共用 */
  function usage(sum, me = {}) {
    const block = (title, list, mine, label = (x) => x) => `<div><h3 style="margin-bottom:10px">${title}</h3><div class="use">${list.map((x) => `<div class="${mine(x.name) ? 'mine' : ''}"><span>${esc(label(x.name))}${mine(x.name) ? ` <b>${T('你', 'you')}</b>` : ''}</span><span class="num">${fmt(x.share * 100, x.share < .1 ? 1 : 0)}%</span><span class="b-bar"><i style="width:${x.share * 100}%"></i></span></div>`).join('') || `<p class="b-mut">${T('沒有資料', 'No data')}</p>`}</div></div>`;
    return `<div class="head"><h2>${T('大家怎麼配', 'What others use')}</h2></div><div class="cols">${block(T('武器', 'Weapon'), sum.weapons, (n) => n === ui.canon(me.weapon))}${block(T('主要套裝', 'Main set'), sum.sets, (n) => !!me.sets && me.sets.has(n), sonataName)}${[4, 3, 1].map((c) => block(T(`${c}C 主詞條`, `${c}C main stat`), sum.mains[c], (n) => !!me.mains && me.mains.includes(c + n), ui.mainStat)).join('')}</div>`;
  }

  const TABS = [['report', '診斷', 'Report'], ['compare', '比較', 'Compare'], ['damage', '傷害', 'Damage'], ['dps', 'DPS', 'DPS'], ['share', '圖片', 'Images']];
  function character(item, tab) {
    const ev = evaluate(item), tools = `<div class="b-row acts"><button type="button" class="btn" data-act="edit">${icon('edit')}<span class="txt">${T('修改／試算', 'Edit / try')}</span></button>${hasImage(item.url) ? `<button type="button" class="btn" data-act="orig">${icon('image')}<span class="txt">${T('原圖', 'Image')}</span></button>` : ''}${item.id === 'demo' ? '' : `<button type="button" class="ib" data-act="delete" aria-label="${T('從這台裝置移除這筆紀錄', 'Remove from this device')}">${icon('trash')}</button>`}</div>`;
    const tabs = `<div class="tabrow"><nav class="b-tabs" aria-label="${T('角色分頁', 'Character tabs')}">${TABS.map(([id, zh, en]) => `<a href="#/c/${encodeURIComponent(item.id)}/${id}"${id === tab ? ' aria-current="page"' : ''}>${T(zh, en)}</a>`).join('')}</nav>${tools}</div>`;
    return tabs + (tab === 'dps' ? GZ.tools.dps(item) : tab === 'share' ? GZ.media.page(item) : tab === 'compare' ? compare(item, ev) : tab === 'damage' ? '<div id="damage"></div>' : diagnose(item, ev));
  }
  Object.assign(GZ, { character, usage, summary, echoCard, deck, viewImage, hasImage, weakest, subTotals, mainKey, resource });
})();

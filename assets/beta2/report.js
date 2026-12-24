/* beta2 的單一角色頁：批改式診斷、比較。由 assets/beta/report.js 改寫，對外提供的函式名稱相同 */
(function () {
  'use strict';
  const { T, rank, ui } = GZ;
  const { esc, icon, fmt, int, roleName, stat, statKey, statVal, isPct, avatar, setIcon, splitCost, grade, grades, gradeCls, isWw, totalNum, totalText, totalUnit, deltaText, echoText, goalText, evaluate, echoPct, tier, pips, tiersOf } = ui;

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

  /* ================= 批改：每一句都用同一套評分重算，不是固定話術 =================
     目標是「下一個等級」，不等全服資料也算得出來，所以結論不會因為資料晚到而變來變去 */
  const isEcho = (e) => !!e && (e.subs || []).some((s) => s.valid);
  const passes = () => grades().slice(0, isWw() ? 4 : 3).map((g) => g[0]).reverse(); // GAME ZH 65／80／90，WWUID 60／70／78／84
  const nextPass = (p) => { const at = passes().find((x) => p < x - .05); return at === undefined ? null : at; };
  const maxOf = (ev, i) => { const r = ev.echoes[i]; return (r && r.maxTheoretical) || (isWw() ? 50 : ev.max / (ev.echoes.filter(Boolean).length || 1)); };
  const afterTo = (ev, i, goal) => Math.min(100, ((ev.raw + Math.max(0, (goal - echoPct(ev.echoes[i])) / 100) * maxOf(ev, i) / ev.k) / ev.max) * ev.k * 100);
  const nth = (i) => T(`第 ${i + 1} 顆`, `echo ${i + 1}`);
  /* 檔位的說法：第 6 格以上高、第 3 格以下低（8 格） */
  const level = (t) => (t.at / t.of >= .75 ? 'hi' : t.at / t.of >= .5 ? 'mid' : 'lo');
  const LEVEL = { hi: ['高', 'High'], mid: ['中', 'Mid'], lo: ['低', 'Low'], no: ['沒用', 'Unused'] };
  const live = (k, w) => !w || w[k] > 0;

  function review(item, ev, sum) {
    const notes = item.echoes.map(() => []), pct = ev.echoes.map(echoPct), extra = [];
    let n = 0;
    const [pass, good] = passes(), order = pct.map((p, i) => ({ p, i })).filter((x) => isEcho(item.echoes[x.i])).sort((a, b) => a.p - b.p);
    const why = (i) => {
      const subs = item.echoes[i].subs.filter((s) => s.valid), use = subs.filter((s) => live(statKey(s), ev.weights)), dead = subs.length - use.length, low = use.filter((s) => level(tier(statKey(s), s.val)) === 'lo').length, less = 5 - subs.length;
      const say = [dead && T(`${dead} 條沒用`, `${dead} unused`), low && T(low === use.length && low > 1 ? '有用的檔位都低' : `${low} 條檔位低`, `${low} low rolls`), less > 0 && T(`還有 ${less} 條沒開`, `${less} not opened`)].filter(Boolean);
      return say.length ? say.join(T('，', ', ')) + T('。', '.') : T('詞條都對，數值普通。', 'Right stats, average rolls.');
    };
    /* 主詞條：同角色四成以上的人用同一種，而你用的不到一成 */
    const mains = item.echoes.map((e) => {
      const list = (sum && e.main1 && sum.mains[splitCost(e).cost]) || [], best = list[0], mine = fixMainStatName(e.main1);
      return !best || best.share < .4 || mine === best.name || list.some((m) => m.name === mine && m.share >= .1) ? null : { name: best.name, share: Math.round(best.share * 100), crit: mine === '暴擊' && best.name === '暴擊傷害' };
    });
    /* 整顆都要換的，主詞條寫在同一條裡，不另外編號 */
    const also = (i) => (mains[i] ? T(`新的那顆主詞條選${ui.mainStat(mains[i].name)}（${mains[i].share}% 的人）。`, ` Pick ${ui.mainStat(mains[i].name)} as its main stat (${mains[i].share}%).`) : '');
    const weak = order[0], first = weak && weak.p < good - .05 ? weak.i : -1;
    if (first >= 0) { const goal = nextPass(weak.p), d = afterTo(ev, first, goal) - ev.pct; notes[first].push({ no: ++n, kind: 'bad', big: weak.p < pass ? T('先換這顆', 'Replace this first') : T('想再往上，從這顆開始', 'Start here to go higher'), text: why(first) + T(`換成 ${goalText(goal)} 的，總分 ${deltaText(d)}。`, ` A ${goalText(goal)} echo gives ${deltaText(d)}.`) + (weak.p < pass ? also(first) : ''), main: weak.p < pass && mains[first] ? mains[first].name : '' }); }
    order.concat().sort((a, b) => a.i - b.i).forEach(({ p, i }) => { const m = mains[i]; if (m && p >= pass) notes[i].push({ no: ++n, kind: 'bad', main: m.name, big: T(`主詞條改成${ui.mainStat(m.name)}`, `Main stat: ${ui.mainStat(m.name)}`), text: T(`${m.share}% 的人這樣配。${m.crit ? '改了會少 22% 暴擊，副詞條的暴擊要先夠。' : ''}`, `${m.share}% of players use it.${m.crit ? ' You lose 22% crit rate, so have enough from substats.' : ''}`) }); });
    order.forEach(({ p, i }) => {
      if (i === first) return;
      if (p < pass) notes[i].push({ no: ++n, kind: 'bad', big: T('再來換這顆', 'Replace next'), text: why(i) + also(i), main: mains[i] ? mains[i].name : '' });
      else if (notes[i].length) notes[i].push({ kind: 'ok', big: '', text: T('副詞條可以留著。', 'The substats are fine.') });
      else if (p < good) notes[i].push({ kind: 'ok', big: T('先留著', 'Keep for now'), text: why(i) });
      else notes[i].push({ kind: 'ok', big: p >= 90 ? T('非常好', 'Excellent') : T('很好，留著', 'Good, keep it'), text: '' });
    });
    item.echoes.forEach((e, i) => { if (!isEcho(e)) notes[i].push({ no: ++n, kind: 'bad', big: T('這格沒有聲骸', 'Empty slot'), text: '' }); });
    /* 共鳴效率與套裝：不屬於某一顆，寫在五顆下面 */
    const er = '共鳴效率', have = subTotals(item.echoes)[er] || 0, mid = (sum && sum.median[er]) || 0, erLow = !!sum && ev.weights[er] > 0 && mid - have > 8;
    if (erLow) extra.push({ no: ++n, text: T(`共鳴效率不夠。副詞條只有 ${fmt(have)}%，同角色中位數是 ${fmt(mid)}%，大招轉不起來就先補這項。`, `Energy Regen is low: ${fmt(have)}% from substats, median ${fmt(mid)}%.`) });
    let set = '';
    if (sum) {
      const mine = ui.majorSet(item.echoes), top = sum.sets[0];
      if (mine && top && top.share > .5 && !sum.sets.some((s) => s.name === mine && s.share >= .08)) set = top.name, extra.push({ no: ++n, text: T(`套裝考慮改成「${top.name}」。同角色有 ${Math.round(top.share * 100)}% 的人用，你現在是「${mine}」。`, `Consider ${sonataName(top.name)}: ${Math.round(top.share * 100)}% use it.`) });
    }
    return { notes, extra, first, erLow, order, set };
  }
  function headline(item, ev, rv) {
    const gr = grade(ev.pct), i = rv.first;
    if (i < 0) { const m = rv.notes.findIndex((l) => l.some((x) => x.main)); return m >= 0 ? T(`副詞條都很好，把第 ${m + 1} 顆的主詞條改掉`, `Great substats. Change the main stat on echo ${m + 1}`) : rv.order.length ? T('五顆都留著，沒有該換的', 'Keep all five. Nothing to replace') : T('還沒有聲骸資料', 'No echo data yet'); }
    const p = echoPct(ev.echoes[i]), to = grade(afterTo(ev, i, nextPass(p))), jump = to.min > gr.min, up = { name: isWw() ? T(`到 ${to.letter}`, to.letter) : to.name };
    if (p >= passes()[0]) return jump ? T(`再換好第 ${i + 1} 顆，就${up.name}`, `Improve echo ${i + 1} to reach ${up.name}`) : T(`沒有拖後腿的，想再往上從第 ${i + 1} 顆開始`, `No weak link. Go higher from echo ${i + 1}`);
    return jump ? T(`錯在第 ${i + 1} 顆，換掉就${up.name}`, `Echo ${i + 1} is the problem. Replace it to reach ${up.name}`) : T(`錯在第 ${i + 1} 顆，先換這顆`, `Echo ${i + 1} is the problem. Replace it first`);
  }

  const STATUS = { success: ['已存到雲端', 'Saved to cloud'], duplicate: ['已存到雲端', 'Saved to cloud'], uploading: ['上傳中', 'Uploading'], pending: ['尚未上傳', 'Not uploaded'], wait_fix: ['有欄位要修正', 'Needs a fix'], error: ['上傳失敗', 'Upload failed'], custom_local: ['本機試算稿', 'Local draft'], demo: ['範例資料', 'Sample data'] };
  const PEN2 = '<svg viewBox="0 0 220 18" preserveAspectRatio="none" aria-hidden="true"><path d="M4 6Q110-2 216 5M14 14Q120 6 204 13"/></svg>', RING = '<svg class="ring" viewBox="0 0 200 90" preserveAspectRatio="none" aria-hidden="true"><path d="M30 20C80-4 170 4 190 40 200 74 120 90 60 82 8 74-4 40 24 18 40 8 70 6 96 8"/></svg>';
  /* 名次：全服資料還沒到時，同一個位置顯示下載進度 */
  function rankLine(ev, sum, pos) {
    if (pos) return `<span>${T('全服', 'Server')} <b>#${int(pos.rank)}</b> / ${int(pos.total)}（${T('前', 'top')} ${rankPct(pos) < .1 ? '0.1' : fmt(rankPct(pos))}%）</span>`;
    if (rank.error) return `<span>${T('全服資料下載失敗', 'Server data failed')} <button type="button" class="lnk" data-act="rank-load">${T('再試一次', 'Retry')}</button></span>`;
    if (rank.loading) return `<span id="rank-text">${GZ.rankText(rank.progress)}</span>`;
    if (!rank.info) return `<button type="button" class="lnk" data-act="rank-load">${T('下載全服資料來比名次（約 10 MB）', 'Load server data (about 10 MB)')}</button>`;
    return sum === undefined ? `<span>${T('正在計算全服資料…', 'Computing…')}</span>` : '';
  }
  /* title：這一頁的結論，字最大。sum、pos 只有診斷和比較頁會給 */
  function header(item, ev, title, line = '') {
    const g = item.global, gr = grade(ev.pct), st = STATUS[item.uploadStatus], builds = ev.builds, retry = ['pending', 'wait_fix', 'error'].includes(item.uploadStatus), name = esc(roleName(g.role));
    const cloud = st ? `<span class="${retry ? 'b-bad' : 'b-mut'}">${T(...st)}</span>` : '';
    return `<section class="who${title ? '' : ' thin'}">${avatar(g.role, 'b-av l')}
      <div class="wmain"><p class="meta">${title ? `<b>${name}</b>` : `<b class="nm">${name}</b>`}<span>${esc(g.weapon || T('未辨識武器', 'Unknown weapon'))}</span><span>${T(`${ev.chain} 鏈`, `S${ev.chain}`)}</span>${line}${title ? `${item.ts ? `<span class="b-mut">${esc(item.ts)}</span>` : ''}${cloud}` : ''}${builds.length > 1 ? `<label><span class="sr">${T('評分流派', 'Build')}</span><select id="build" data-role="${esc(g.role)}">${builds.map((b, i) => `<option value="${i}"${i === ev.index ? ' selected' : ''}>${esc(b.name)}</option>`).join('')}</select></label>` : ''}${title && !isWw() && builds.length ? `<button type="button" class="lnk" data-act="weights">${T('自訂權重', 'Custom weights')}</button>` : ''}</p>
        ${title ? `<h1>${esc(title)}</h1>` : ''}
        ${title && retry ? `<p class="b-row" style="margin-top:10px">${GZ.canUpload(item) ? `<button type="button" class="btn pri" data-act="up">${T('上傳', 'Upload')}</button>` : `<button type="button" class="btn pri" data-act="edit">${T('檢查並上傳', 'Review and upload')}</button>`}</p>` : ''}</div>
      ${ev.missing || !title ? '' : `<div class="mark" aria-label="${T('總分', 'Score')} ${totalText(ev.pct)}"><b class="num">${totalNum(ev.pct)}</b>${PEN2}<span>${gr.name}${gr.next ? T(`，差 ${isWw() ? fmt((gr.next.min - ev.pct) * 2.5, 2) : fmt(gr.next.min - ev.pct)} 到${gr.next.name}`, `, ${isWw() ? fmt((gr.next.min - ev.pct) * 2.5, 2) : fmt(gr.next.min - ev.pct)} to ${gr.next.name}`) : ''}</span></div>`}</section>`;
  }
  /* 等級尺：總分落在哪一段 */
  function ruler(ev) {
    const at = Math.max(0, Math.min(100, ev.pct)), all = [...grades()].reverse(), now = grade(ev.pct).min;
    return `<div class="ruler" role="img" aria-label="${T(`總分 ${totalText(at)}，${grade(at).name}`, `Score ${totalText(at)}, ${grade(at).name}`)}"><b class="${at > 90 ? 'r' : at < 10 ? 'l' : ''}" style="left:${at}%">${T('你', 'You')} ${totalText(at)}</b><i style="left:${at}%"></i><div>${all.map(([min, letter, zh, en], i) => { const max = i < all.length - 1 ? all[i + 1][0] : 100; return `<span class="z${i}${min === now ? ' now' : ''}" style="flex:${max - min} 0 0"><em>${g_lang === 'en' || isWw() ? letter : zh}</em><strong>${letter}</strong></span>`; }).join('')}</div></div>`;
  }
  function hist(ev, sum) {
    if (!sum) return '';
    const most = Math.max(...sum.bins, 1), mine = Math.min(19, Math.floor(Math.max(0, Math.min(100, ev.pct)) / 5));
    return `<h3>${T(`${int(sum.n)} 位玩家的總分分布，紅色是你`, `Scores of ${int(sum.n)} players, you in red`)}</h3><div class="hist">${sum.bins.map((n, i) => `<i class="${i === mine ? 'mine' : ''}" style="height:${n ? Math.max(2, (n / most) * 100) : 0}%" data-tip="${isWw() ? `${i * 12.5}–${i * 12.5 + 12.5}` : `${i * 5}–${i * 5 + 5}%`}：${T(`${int(n)} 人`, `${int(n)} players`)}"></i>`).join('')}</div><div class="hx"><span>0</span><span>${totalText(50, 0)}</span><span>${totalText(100, 0)}</span></div>`;
  }
  const rankPct = (pos) => (pos.rank / pos.total) * 100;
  /* 一條副詞條：名稱、數值、高中低，下面是檔位格 */
  function subLine(s, weights) {
    const k = statKey(s);
    if (!s.valid) return `<li class="err"><div class="sl"><span>${esc(s.name || '?')}</span><b>${esc(s.val)}</b><em>${T('有誤', 'Error')}</em></div></li>`;
    const ok = live(k, weights), t = tier(k, s.val), lv = ok ? level(t) : 'no';
    return `<li class="lv-${lv}"><div class="sl"><span>${esc(stat(k))}</span><b>${esc(s.val)}</b><em>${T(...LEVEL[lv])}</em></div>${pips(t, ok)}</li>`;
  }
  function echoCard(e, r, i, weak, weights) {
    const c = splitCost(e), subs = e.subs || [];
    return `<article class="echo${weak ? ' weak' : ''}"><header>${setIcon(c.set)}<span title="${esc(sonataName(c.set))}">${esc(sonataName(c.set) || T('套裝未辨識', 'Unknown set'))}</span></header>
      <h3>${esc(c.cost)}C ${esc(stat(mainKey(e)) || '–')}</h3>${r ? `<p class="pt">${echoText(r)} <small>${grade(echoPct(r)).letter}</small></p>` : ''}
      <ul class="subs">${subs.map((s) => subLine(s, weights)).join('')}</ul></article>`;
  }
  /* 批改欄：和 echoCard 一樣的內容，加上紅筆批註 */
  function marked(item, ev, rv) {
    return `<section class="egrid" aria-label="${T('五顆聲骸批改', 'Echoes reviewed')}">${item.echoes.map((e, i) => {
      const c = splitCost(e), r = ev.echoes[i], bad = i === rv.first && echoPct(r) < passes()[0], list = rv.notes[i];
      return `<article class="ec${i === rv.first ? ' bad' : ''}"><p class="ord">${setIcon(c.set)}<span>${T(`第 ${i + 1} 顆`, `Echo ${i + 1}`)}</span></p><h3><span class="${list.some((x) => x.main) ? 'fix' : ''}">${esc(c.cost)}C ${esc(stat(mainKey(e)) || '–')}</span></h3>
        <p class="pt"><span>${echoText(r)} <small>${r ? grade(echoPct(r)).letter : ''}</small>${bad ? RING : ''}</span></p>
        <ul class="subs">${(e.subs || []).map((s) => subLine(s, ev.weights)).join('')}</ul>
        ${list.map((x) => `<div class="pen ${x.kind}">${x.big ? `<b>${x.no ? x.no + '. ' : ''}${esc(x.big)}</b>` : ''}${x.text ? `<p>${esc(x.text)}</p>` : ''}</div>`).join('')}</article>`; }).join('')}</section>`;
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

  /* ================= 重刷：要刷到什麼、開到一半要不要繼續 =================
     機率的假設和「模擬」頁相同：每種詞條、每個檔位出現的機會一樣，主詞條與套裝已經對了 */
  const vals = (k) => tiersOf(k).filter((v) => /\d/.test(v));
  const POOL = () => IMITATE_MONICK.map((m) => ({ k: m.property, vals: vals(m.property) }));
  const mk = { key: '', i: 0, subs: [], why: false };
  const pctFor = (item, ev, i, subs) => { const r = ev.echoes[i]; return Math.min(100, ((subs.reduce((n, s) => n + ev.unit(s.k, parseFloat(s.v) || 0, item.echoes[i]), 0) + ((r && r.main) || 0)) * ev.k / maxOf(ev, i)) * 100); };
  const oddsMemo = new Map();
  function odds(item, ev, i, subs, goal) {
    const key = [GZ.ww.mode, item.id, item.global.role, ev.index, ev.chain, i, goal, JSON.stringify(ev.weights), ...subs.map((s) => s.k + s.v)].join('|');
    if (!oddsMemo.has(key)) {
      const N = 6000, pool = POOL().filter((p) => !subs.some((s) => s.k === p.k)), base = pctFor(item, ev, i, subs), scale = ev.k / maxOf(ev, i) * 100, pts = pool.map((p) => p.vals.map((v) => ev.unit(p.k, parseFloat(v), item.echoes[i]) * scale));
      let hit = 0;
      for (let t = 0; t < N; t++) { const left = pool.map((_, x) => x); let sum = base; for (let n = subs.length; n < 5; n++) { const x = left.splice(Math.floor(Math.random() * left.length), 1)[0]; sum += pts[x][Math.floor(Math.random() * pts[x].length)]; } if (sum >= goal - 1e-6) hit++; }
      if (oddsMemo.size > 300) oddsMemo.clear();
      oddsMemo.set(key, hit / N);
    }
    return oddsMemo.get(key);
  }
  /* 及格配法：從最值錢的詞條開始放，全用中等檔位，放到過關為止；五條還不夠才把檔位往上調 */
  function recipe(item, ev, i, goal, { need = '', skip = '' } = {}) {
    const worth = (k) => ev.unit(k, parseFloat(vals(k).at(-1)), item.echoes[i]), keys = Object.keys(ui.COLS).filter((k) => ev.weights[k] > 0 && k !== skip && vals(k).length).sort((a, b) => worth(b) - worth(a));
    if (need) keys.unshift(...keys.splice(keys.indexOf(need), 1));
    for (let up = 0; up < 5; up++) {
      const subs = [];
      for (const k of keys.slice(0, 5)) { const l = vals(k), at = Math.min(l.length - 1, ((l.length - 1) >> 1) + (l.length > 4 ? up : up >> 1)); subs.push({ k, v: l[at] }); const p = pctFor(item, ev, i, subs); if (p >= goal - 1e-6) return { subs, pct: p, up }; }
    }
    return null;
  }
  const chance = (p) => (p < .001 ? T('不到 0.1%', 'under 0.1%') : fmt(p * 100, p < .1 ? 1 : 0) + '%');
  function rewrite(item, ev, rv) {
    const key = `${item.id}|${GZ.ww.mode}|${ev.index}`; if (mk.key !== key) Object.assign(mk, { key, i: Math.max(0, rv.first >= 0 ? rv.first : rv.order.length ? rv.order[0].i : 0), subs: [] });
    const i = mk.i, e = item.echoes[i], c = splitCost(e), now = echoPct(ev.echoes[i]), next = nextPass(now), goal = next === null ? now : next, name = grade(goal).name, fixMain = rv.notes[i].find((x) => x.main);
    const best = Object.keys(ui.COLS).filter((k) => ev.weights[k] > 0 && vals(k).length).sort((a, b) => ev.unit(b, parseFloat(vals(b).at(-1)), e) - ev.unit(a, parseFloat(vals(a).at(-1)), e)), dead = Object.keys(ui.COLS).filter((k) => !(ev.weights[k] > 0));
    const one = next === null ? null : recipe(item, ev, i, goal), erWay = rv.erLow && best[0] !== '共鳴效率', two = next === null ? null : erWay ? recipe(item, ev, i, goal, { need: '共鳴效率' }) : recipe(item, ev, i, goal, { skip: best[0] });
    const way = (title, r) => (r ? `<li><b>${title}</b><p>${r.subs.map((s) => `${esc(stat(s.k))} ${esc(s.v)}`).join(T('、', ', '))}</p><small>${T(`${r.subs.length} 條${r.up ? '' : '中等檔位'}就有 ${isWw() ? fmt(r.pct / 2, 1) + ' 分' : fmt(r.pct) + '%'}${r.subs.length < 5 ? '，剩下的隨便' : ''}`, `${r.subs.length} ${r.up ? '' : 'mid '}rolls give ${isWw() ? fmt(r.pct / 2, 1) : fmt(r.pct) + '%'}`)}</small></li>` : '');
    const base = next === null ? 0 : odds(item, ev, i, [], goal), after = afterTo(ev, i, goal);
    const pick = `<div class="pk5" role="group" aria-label="${T('要換哪一顆', 'Which echo')}">${item.echoes.map((x, n) => `<button type="button" id="mk-e${n}" data-mk="echo" data-i="${n}" aria-pressed="${n === i}">${n + 1}</button>`).join('')}</div>`;
    /* 開到一半 */
    const subs = mk.subs, full = subs.length === 5, got = pctFor(item, ev, i, subs), p = full ? (got >= goal ? 1 : 0) : next === null && !subs.length ? 0 : odds(item, ev, i, subs, goal);
    const verdict = full ? (got >= goal - 1e-6 ? ['ok', T('換上去', 'Equip it')] : got > now ? ['mid', T('比現在好，先換上過渡', 'Better than now. Use it meanwhile')] : ['bad', T('不要換，比現在還差', 'Skip it. Worse than now')])
      : !subs.length ? ['mid', T('點出你已經開到的詞條', 'Tap the stats you have so far')] : got >= goal - 1e-6 ? ['ok', T('已經過關，換上去', 'Already good enough')] : p >= .2 ? ['ok', T('繼續開', 'Keep going')] : p >= .08 ? ['mid', T('再開一條看看', 'Open one more')] : ['bad', T('停，換下一顆開', 'Stop. Try another echo')];
    return `<section class="redo"><div><div class="head"><h2>${next === null ? T(`第 ${i + 1} 顆已經是最高等級`, `Echo ${i + 1} is top grade`) : T(`重刷第 ${i + 1} 顆，刷到這樣就好`, `Redo echo ${i + 1}: this is enough`)}</h2>${pick}</div>
        <p class="b-mut">${T('套裝和主詞條先選對：', 'Set and main stat first: ')}${esc(sonataName(rv.set || c.set) || T('未辨識套裝', 'unknown set'))}${T('，', ', ')}${esc(c.cost)}C ${esc(fixMain ? ui.mainStat(fixMain.main) : stat(mainKey(e)) || '–')}</p>
        ${next === null ? `<p class="gap">${T('留著就好，把頻整器和調諧器給別顆。', 'Keep it and spend your materials elsewhere.')}</p>` : `<ul class="ways">${way(T(`有${stat(best[0])}`, `With ${stat(best[0])}`), one)}${way(erWay ? T('順便補共鳴效率', 'With Energy Regen') : T(`沒開到${stat(best[0])}也行`, `Without ${stat(best[0])}`), two)}</ul>
        <p>${T(`過了 ${goalText(goal)}（${name}），總分會到`, `Past ${goalText(goal)} (${name}), your total reaches`)} <b>${totalText(after)}</b>。${T(`一顆開滿 5 條，過關機率約 <b>${chance(base)}</b>${base > .001 ? `，平均要開 ${int(Math.ceil(1 / base))} 顆` : ''}。`, `A full 5-line echo passes about <b>${chance(base)}</b> of the time.`)}</p>`}
        ${dead.length ? `<p class="skipw">${T('不要的詞條：', 'Skip: ')}<s>${dead.map((k) => esc(stat(k))).join(T('、', ', '))}</s></p>` : ''}</div>
      <div><div class="head"><h2>${T('開到一半，要不要繼續？', 'Halfway through. Keep going?')}</h2></div>
        <div class="roll" role="group" aria-label="${T('已經開到的詞條', 'Stats so far')}">${Object.keys(ui.COLS).filter((k) => vals(k).length).sort((a, b) => (ev.weights[b] || 0) * parseFloat(vals(b).at(-1)) - (ev.weights[a] || 0) * parseFloat(vals(a).at(-1))).map((k) => { const on = subs.some((s) => s.k === k); return `<button type="button" id="mk-k-${k}" data-mk="stat" data-k="${k}" aria-pressed="${on}"${!on && full ? ' disabled' : ''} class="${live(k, ev.weights) ? '' : 'no'}">${esc(stat(k))}</button>`; }).join('')}</div>
        ${subs.length ? `<ul class="got">${subs.map((s, n) => `<li><label for="mk-v${n}">${esc(stat(s.k))}</label><select id="mk-v${n}" data-mkv="${n}">${[...vals(s.k)].reverse().map((v) => `<option${v === s.v ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></li>`).join('')}</ul>` : ''}
        <div class="ans ${verdict[0]}" aria-live="polite"><b>${verdict[1]}</b>${subs.length ? `<p>${full ? T(`這顆 ${goalText2(got)}，現在裝的是 ${goalText2(now)}`, `This one ${goalText2(got)}, equipped ${goalText2(now)}`) : T(`目前 ${goalText2(got)}，剩 ${5 - subs.length} 條，過 ${goalText(goal)} 的機率約 ${chance(p)}`, `${goalText2(got)} so far, ${5 - subs.length} left, about ${chance(p)} to pass ${goalText(goal)}`)}</p>` : ''}</div>
        ${subs.length ? `<button type="button" class="btn" id="mk-clear" data-mk="clear">${T('清掉重來', 'Clear')}</button>` : ''}
        <p class="b-mut" style="margin-top:12px">${T('機率以每種詞條、每個檔位出現機會相同估算。', 'Odds assume every stat and roll tier is equally likely.')}</p></div></section>`;
  }
  const goalText2 = (p) => (isWw() ? fmt(p / 2, 1) + T(' 分', ' pts') : fmt(p) + '%');
  addEventListener('click', (e) => {
    const b = e.target.closest('[data-mk]'); if (!b || b.disabled) return;
    const { mk: what, k, i } = b.dataset;
    if (what === 'echo') Object.assign(mk, { i: +i, subs: [] });
    else if (what === 'clear') mk.subs = [];
    else if (mk.subs.some((s) => s.k === k)) mk.subs = mk.subs.filter((s) => s.k !== k);
    else if (mk.subs.length < 5) mk.subs.push({ k, v: vals(k)[(vals(k).length - 1) >> 1] });
    GZ.hooks.refresh();
  });
  addEventListener('change', (e) => { const n = e.target.dataset.mkv; if (n === undefined || !mk.subs[n]) return; mk.subs[n].v = e.target.value; GZ.hooks.refresh(); });
  addEventListener('toggle', (e) => { if (e.target.id === 'mk-why') mk.why = e.target.open; }, true);

  function diagnose(item, ev) {
    if (ev.missing) return `${header(item, ev, T('這個角色還不能評分', 'This character cannot be scored yet'))}<div class="empty"><p>${T(`${isWw() ? 'WWUID' : 'GAME ZH'} 還沒有這個角色的評分權重。`, `${isWw() ? 'WWUID' : 'GAME ZH'} has no weights for this character yet.`)}</p>${(isWw() ? ui.buildsOf(item.global.role).length : GZ.ww.has(item.global.role)) ? `<button type="button" class="btn pri" data-act="score-mode" data-mode="${isWw() ? 'zh' : 'ww'}">${T(`改用 ${isWw() ? 'GAME ZH' : 'WWUID'} 評分`, `Score with ${isWw() ? 'GAME ZH' : 'WWUID'}`)}</button>` : ''}</div>${echoRow(item, ev)}`;
    const role = item.global.role, sum = summary(role, ev.index), uid = String(item.global.uid || ''), pos = ev.index === 0 ? place(role, uid, ev.score) : undefined;
    const rv = review(item, ev, sum), totals = subTotals(item.echoes), useful = ev.echoes.reduce((n, r) => n + (r ? r.validCount : 0), 0), lines = item.echoes.reduce((n, e) => n + (e.subs || []).length, 0);
    const parts = {};
    item.echoes.forEach((e) => (e.subs || []).forEach((s) => { const k = statKey(s), v = ev.unit(k, parseFloat(s.val) || 0, e); if (s.valid && v > 0) parts[k] = (parts[k] || 0) + v; }));
    if (isWw()) parts.主詞條 = ev.echoes.reduce((n, r) => n + (r ? r.main : 0), 0);
    const label = (k) => (k === '主詞條' ? T('主詞條', 'Main stats') : stat(k)), src = Object.entries(parts).sort((a, b) => b[1] - a[1]), top = src.length ? src[0][1] : 1;
    const tot = (k, bad) => `<span>${esc(stat(k))} <b class="${bad ? 'fix' : ''}">${statVal(k, totals[k] || 0)}</b></span>`, er = '共鳴效率';
    return `${header(item, ev, headline(item, ev, rv), rankLine(ev, sum, ev.index === 0 ? pos : null))}${ruler(ev)}
      <p class="howto">${T('詞條下面的格子是<b>檔位</b>，全滿就是遊戲裡能開到的最高值。<b class="b-good">高</b>、中、<b class="b-bad">低</b>是和上限比；劃掉的對這個角色沒有加分。', 'The bar under each stat is its <b>roll tier</b>; full means the highest roll in the game. Struck-out stats add nothing here.')}</p>
      ${marked(item, ev, rv)}
      <section class="tot"><p>${T('五顆合計', 'Totals')}${tot('暴擊')}${tot('暴擊傷害')}${ev.weights[er] > 0 ? tot(er, rv.erLow) : ''}<span>${T('有用的詞條', 'Useful')} <b>${useful}</b> / ${lines}</span></p>${rv.extra.map((x) => `<p class="pen bad"><b>${x.no}. ${esc(x.text)}</b></p>`).join('')}</section>
      ${rv.order.length ? rewrite(item, ev, rv) : ''}${GZ.plan.swapsFor(item)}
      <details class="whyd" id="mk-why"${mk.why ? ' open' : ''}><summary>${T('為什麼是這個分數', 'Why this score')}</summary><div><div><h3>${T('分數從哪裡來', 'Where the score comes from')}</h3><div class="src">${src.map(([k, v]) => `<div data-tip="${esc(label(k))} ${k in totals ? statVal(k, totals[k]) : ''}　${fmt(v * ev.k)} ${T('分', 'pts')}"><span>${esc(label(k))}</span><span class="b-bar"><i style="width:${(v / top) * 100}%"></i></span><span class="num">${Math.round((v / (ev.raw || 1)) * 100)}%</span></div>`).join('')}</div></div><div>${hist(ev, sum) || `<p class="b-mut">${T('載入全服資料後，這裡會顯示總分分布。', 'The distribution appears once server data is loaded.')}</p>`}</div></div></details>`;
  }

  function compare(item, ev) {
    const role = item.global.role, sum = ev.missing ? null : summary(role, ev.index), mine = subTotals(item.echoes);
    const past = GZ.history().filter((h) => h.global.role === role && (!h.global.uid || !item.global.uid || String(h.global.uid) === String(item.global.uid))).sort((a, b) => (+b.id || 0) - (+a.id || 0));
    const log = past.length ? `<section class="gap"><div class="head"><h2>${T('這個角色的歷次紀錄', 'Past records')}</h2></div><div class="scroll"><table><thead><tr><th>${T('時間', 'Date')}</th><th>${T('武器', 'Weapon')}</th><th class="rt">${T('總分', 'Score')}</th><th class="rt">${T('和這筆差', 'vs. this')}</th><th></th></tr></thead><tbody>${past.slice(0, 60).map((h) => { const x = evaluate(h, ev.index), d = x.pct - ev.pct; return `<tr><td>${esc(h.ts)}${GZ.isLocal(h) ? ` <span class="b-chip">${T('試算', 'Draft')}</span>` : ''}</td><td>${esc(h.global.weapon)}</td><td class="rt">${totalText(x.pct)}</td><td class="rt ${d > .05 ? 'b-good' : d < -.05 ? 'b-bad' : ''}">${Math.abs(d) < .05 ? '–' : deltaText(d)}</td><td class="rt">${String(h.id) === String(item.id) ? `<span class="b-mut">${T('目前這筆', 'Viewing')}</span>` : `<a href="#/c/${encodeURIComponent(h.id)}/report">${T('打開', 'Open')}</a>`}</td></tr>`; }).join('')}</tbody></table></div></section>` : '';
    const grow = ev.missing ? '' : GZ.plan.trend(past, ev, item);
    const wait = `<p class="empty">${rankLine(ev, sum, null) || T('這個角色還沒有全服資料', 'No server data for this character yet')}</p>`;
    if (!sum) return `${header(item, ev, ev.missing ? T('這個角色還不能評分', 'This character cannot be scored yet') : T('和大家比', 'Compared with everyone'))}${ev.missing ? '' : ruler(ev) + wait}${grow}${log}`;
    const keys = Object.keys(ui.COLS).filter((k) => ev.weights[k] > 0 || mine[k]).sort((a, b) => (ev.weights[b] || 0) * (parseFloat(tiersOf(b).at(-1)) || 0) - (ev.weights[a] || 0) * (parseFloat(tiersOf(a).at(-1)) || 0));
    /* 右邊紅字：和中位數差多少；用不到的詞條不評 */
    const worth = (k) => (ev.weights[k] || 0) * (parseFloat(vals(k).at(-1)) || 0), most = Math.max(...keys.map(worth), 1e-9), minor = (k) => worth(k) < most * .12;
    const verdict = (k, a, m) => { const w = ev.weights[k] > 0; if (w && minor(k)) return ['no', T('影響很小', 'Minor')]; if (!w) return a ? ['no', T('沒加分', 'Unused')] : ['', '']; if (!m) return ['', '']; return a >= m * 1.1 ? ['ok', T('很好', 'Great')] : a >= m * .95 ? ['ok', T('夠了', 'Enough')] : ['bad', T(`差 ${statVal(k, m - a)}`, `${statVal(k, m - a)} short`)]; };
    const lack = keys.map((k) => { const m = sum.median[k] || 0, a = mine[k] || 0; return { k, d: (m - a) * (ev.weights[k] || 0), short: m - a, ok: ev.weights[k] > 0 && !minor(k) && a < m * .95 }; }).filter((x) => x.ok).sort((a, b) => b.d - a.d)[0];
    const rows = keys.map((k) => { const a = mine[k] || 0, m = sum.median[k] || 0, b = sum.best[k] || 0, top = Math.max(a, m, b, 1e-9) * 1.04, [cls, say] = verdict(k, a, m); return `<div class="cr ${cls}"><span>${esc(stat(k))}</span><span class="track"><i class="you" style="width:${(a / top) * 100}%"></i><i class="mk" style="left:${(m / top) * 100}%"></i><i class="mk top" style="left:${(b / top) * 100}%"></i></span><b>${statVal(k, a)}</b><span>${statVal(k, m)}</span><span class="tp">${statVal(k, b)}</span><span class="pen ${cls}">${say}</span></div>`; }).join('');
    const mySets = new Set(item.echoes.map((e) => splitCost(e).set));
    const uid = String(item.global.uid || ''), pos = ev.index === 0 ? place(role, uid, ev.score) : null;
    return `${header(item, ev, lack ? T(`比大家少的是${stat(lack.k)}，差 ${statVal(lack.k, lack.short)}`, `You lack ${stat(lack.k)}: ${statVal(lack.k, lack.short)} below median`) : T('該有的詞條都不輸中位數', 'No useful stat is below the median'), rankLine(ev, sum, pos))}
      <section class="gap"><div class="head"><h2>${T(`副詞條合計，和 ${int(sum.n)} 位玩家比`, `Substat totals vs. ${int(sum.n)} players`)}</h2><p class="b-key"><span><i></i>${T('你', 'You')}</span><span><i class="m"></i>${T('中位數', 'Median')}</span><span><i class="m top"></i>${T('前五名平均', 'Top 5 average')}</span></p></div>
        <div class="crs"><div class="cr hd" aria-hidden="true"><span></span><span></span><span>${T('你', 'You')}</span><span>${T('中位數', 'Median')}</span><span class="tp">${T('前五名', 'Top 5')}</span><span></span></div>${rows}</div></section>${grow}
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
    /* 傷害、DPS、圖片頁只放角色列，結論由各頁自己的大數字負責 */
    const slim = () => header(item, ev, '');
    return tabs + (tab === 'dps' ? slim() + GZ.tools.dps(item) : tab === 'share' ? slim() + GZ.media.page(item) : tab === 'compare' ? compare(item, ev) : tab === 'damage' ? slim() + '<div id="damage"></div>' : diagnose(item, ev));
  }
  Object.assign(GZ, { character, usage, summary, echoCard, deck, viewImage, hasImage, weakest, subTotals, mainKey, resource });
})();

/* 好友（畫面）：解鎖、名單、加好友、分享設定、和好友比同一位角色。資料與連線在 friends.js */
(function () {
  'use strict';
  const { T, ui, friends: F } = GZ;
  const { esc, icon, fmt, roleName, stat, avatar, setIcon, splitCost, statKey, evaluate, echoText, totalText, deltaText, isWw, toast, dialog, confirmBox } = ui;
  const st = { busy: '', code: '', add: '', name: null, ask: true, mask: false, asking: null, open: '', late: false, dmg: new Map(), dmgBusy: '', dmgSay: '' };
  const DC = 'https://discord.gg/WWewHKwMwa', draw = () => GZ.hooks.refresh(), off = () => (st.busy ? ' disabled' : '');
  const word = (key, text) => (st.busy === key ? T('處理中…', 'Working…') : text);
  /* 連網的動作：按下去馬上變成「處理中」，成功失敗都會說 */
  async function run(key, work, said) {
    if (st.busy) return false; st.busy = key; draw();
    try { const r = await work(); if (key !== 'unlock' && key !== 'fresh') F.sync(true).catch(() => {}); /* 馬上讓手機、電腦知道 */ if (said) toast(said, 'ok'); return r === undefined ? true : r; } catch (e) { toast(e instanceof F.FriendError ? e.message : T('發生錯誤，請再試一次：', 'Something went wrong: ') + e.message, 'bad'); return false; }
    finally { st.busy = ''; st.late = await F.late().catch(() => false); draw(); }
  }
  const day = (t) => { const d = new Date(t * 1000), two = (n) => String(n).padStart(2, '0'); return !t ? '' : d.toDateString() === new Date().toDateString() ? T('今天 ', 'today ') + two(d.getHours()) + ':' + two(d.getMinutes()) : `${d.getMonth() + 1}/${d.getDate()}`; };
  const head = (title, more = '') => `<div class="head"><h1>${title}</h1>${more}</div>`;

  /* ---- 解鎖 ---- */
  function gate() {
    const again = F.had();
    return `<section class="start fr-gate"><h1>${again ? T('授權到期了', 'Your access expired') : T('<span>和朋友比</span><span>同一位角色</span>', 'Compare builds with friends')}</h1>
      <p class="sub">${again ? T('重新輸入授權碼就能繼續。你的好友名單還在。', 'Enter a code again to continue. Your friend list is still here.') : T('互看聲骸、武器和共鳴鏈，朋友用手機版或電腦版也加得到。輸入授權碼就能使用。', 'See each other’s echoes, weapons and chains, including friends on the Android and Windows apps. Enter an authorization code to start.')}</p>
      ${F.supported() ? `<form class="big-in" data-form="fr-unlock"><label class="sr" for="fr-code">${T('授權碼', 'Authorization code')}</label><input class="in" id="fr-code" maxlength="200" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="AUTH-XXXX-XXXX-XXXX" value="${esc(st.code)}"><button class="btn pri"${off()}>${word('unlock', T('解鎖', 'Unlock'))}</button></form>` : `<p class="b-bad">${T('這個瀏覽器太舊，請更新後再使用好友功能。', 'Please update your browser to use friends.')}</p>`}
      <h2>${T('沒有授權碼？', 'No code yet?')}</h2>
      <ol class="fr-how"><li>${T(`加入 <a href="${DC}" target="_blank" rel="noopener">GAMEZH Discord</a>`, `Join the <a href="${DC}" target="_blank" rel="noopener">GAMEZH Discord</a>`)}</li><li>${T('在頻道輸入 <b>/授權碼</b> 並送出', 'Send <b>/授權碼</b> in a channel')}</li><li>${T('把機器人回你的授權碼貼到上面', 'Paste the code from the bot above')}</li></ol>
      <p class="b-mut">${T('授權碼用來確認你是帳號本人，避免有人冒用別人的 UID。解鎖後 14 天有效，授權碼不會存在瀏覽器裡。', 'The code confirms you own the account, so nobody can share someone else’s UID. Access lasts 14 days. The code is not stored in your browser.')}</p></section>`;
  }

  /* ---- 名單 ---- */
  const every = (f) => (f.card ? f.card.accts.filter((a) => !f.pick || f.pick.includes(a.tag)).flatMap((a) => a.roles.map((r) => ({ ...r, acct: a }))) : []);
  const same = (a, b) => a === b || F._.appRole(a) === F._.appRole(b);
  const myItem = (role) => F.mineOf(F.pass().uid).find((h) => same(h.global.role, role));
  const asItem = (r) => ({ global: { role: r.role, weapon: r.weapon, player: '' }, chains: Array.from({ length: 6 }, (_, i) => i < r.chain), echoes: Object.values(r.slots) });
  /* 兩邊用同一套標準：流派跟著我的走 */
  function versus(r) {
    const item = myItem(r.role), a = item && evaluate(item), b = evaluate(asItem(r), a && !isWw() ? a.index : undefined);
    return { item, a, b, gap: a && !a.missing && !b.missing ? a.pct - b.pct : null };
  }
  const gapText = (g) => (Math.abs(g) < .05 ? T('差不多', 'About even') : g > 0 ? T('你高 ', 'You lead by ') + deltaText(g).slice(1) : T('對方高 ', 'They lead by ') + deltaText(-g).slice(1));
  function row(f) {
    const roles = every(f), stuck = f.gone ? T('停止分享，或不再給你看', 'Stopped sharing') : F.waiting(f) ? T('等對方同意', 'Waiting for approval') : !f.card ? T('已經是好友，等對方打開分享', 'Waiting for them to share') : f.card.ask ? T('改成要先同意，請重新貼一次好友碼', 'Now needs approval, add again') : '';
    const vs = roles.map((r) => ({ r, ...versus(r) })), hit = vs.filter((x) => x.gap != null).sort((x, y) => x.gap - y.gap)[0], face = (hit || vs[0] || { r: null }).r;
    const inner = `${face ? avatar(face.role) : `<span class="b-av noimg" aria-hidden="true">${esc(F.nameOf(f).slice(0, 1))}</span>`}<span><b data-raw>${esc(F.nameOf(f))}</b><span class="b-mut">${stuck || T(`${roles.length} 位角色，${day(f.at)} 更新`, `${roles.length} characters, updated ${day(f.at)}`)}</span></span>`;
    return `<li class="fr-row">${stuck ? `<span class="fr-who">${inner}</span>` : `<a class="fr-who" href="#/friends/${f.id}">${inner}<span class="fr-gap">${hit ? `<span class="b-mut">${esc(roleName(hit.r.role))}</span><b class="${hit.gap >= 0 ? 'b-good' : ''}">${gapText(hit.gap)}</b>` : `<span class="b-mut">${T('沒有共同的角色', 'No shared characters')}</span>`}</span></a>`}<button type="button" class="ib" data-act="fr-menu" data-id="${f.id}" aria-label="${T(`${esc(F.nameOf(f))}的選項`, `Options for ${esc(F.nameOf(f))}`)}">${icon('more')}</button></li>`;
  }
  const wants = (list) => (!list.length ? '' : `<section class="panel fr-want"><h2>${T(`想加你 ${list.length} 位`, `${list.length} friend requests`)}</h2><ul class="list">${list.map((a) => `<li><div><b data-raw>${esc(a.name)}</b><p class="b-mut">${a.back ? T('同意後，你們互相看得到配裝', 'You will see each other’s builds') : T('同意後互相加好友；對方打開分享，你就看得到', 'You will see theirs once they share')}</p></div><button type="button" class="lnk" data-act="fr-report" data-id="${a.who}">${T('檢舉', 'Report')}</button><button type="button" class="btn" data-act="fr-no" data-id="${a.who}"${off()}>${T('拒絕', 'Decline')}</button><button type="button" class="btn pri" data-act="fr-yes" data-id="${a.who}"${off()}>${T('同意', 'Accept')}</button></li>`).join('')}</ul></section>`);
  const adding = () => `<section class="panel"><h2>${T('加好友', 'Add a friend')}</h2><form class="big-in" data-form="fr-add"><label class="sr" for="fr-add">${T('好友碼', 'Friend code')}</label><input class="in" id="fr-add" maxlength="300" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="GZ-XXXX-XXXX-XXXX-XXXX" value="${esc(st.add)}"><button class="btn${F.state().list.length ? '' : ' pri'}"${off()}>${word('add', T('加入', 'Add'))}</button></form><p class="b-mut">${T('貼上朋友傳來的好友碼或整段訊息。加了之後，雙方都看得到彼此的配裝。', 'Paste the code or the whole message. Once added, you both see each other’s builds.')}</p></section>`;
  const check = (id, on, title, note) => `<label class="fr-ck"><input type="checkbox" id="${id}"${on ? ' checked' : ''}${off()}><span>${title}<small>${note}</small></span></label>`;
  const askCk = (id, on) => check(id, on, T('加我要先同意', 'Approve requests first'), on ? T('對方先只看得到你的暱稱，你同意後才看得到配裝', 'Others see only your name until you accept') : T('拿到好友碼的人不用問，就會和你互相加好友', 'Anyone with your code is added right away'));
  const maskCk = (id, on, uid) => check(id, on, T('遮住一部分 UID', 'Hide part of my UID'), T('好友會看到 ', 'Friends see ') + esc(on ? F.maskUid(uid) : uid));
  function mine() {
    const { me, guests, list } = F.state(), { uid, exp } = F.pass(), roles = F.myRoles(), open = roles.filter((r) => F.shown(r.name));
    const { linked = [], apps } = F.state(), link = `<p class="b-mut">${linked.length ? T(`名單和你的${linked.map((x) => (x === 'pc' ? '電腦版' : '手機版')).join('、')}共用。`, 'Your list is shared with your apps. ') + (apps ? T('配裝由 App 上傳，在這裡改的分享設定會在 App 下次打開時套用。', 'Builds come from the app. Sharing changes apply when you next open it.') : '') : T('手機版、電腦版更新後用同一個 UID 登入，名單會自動共用。授權碼換了也不影響。', 'After updating the apps and signing in with the same UID, your list is shared. Refreshing your code does not matter.')}</p>`;
    const foot = `${link}<p class="b-mut fr-foot">${T(`已解鎖 UID ${esc(uid)}，還有 ${Math.max(1, Math.ceil((exp - Date.now() / 1000) / 86400))} 天到期。`, `Unlocked for UID ${esc(uid)}, ${Math.max(1, Math.ceil((exp - Date.now() / 1000) / 86400))} days left.`)}<button type="button" class="lnk" data-act="fr-lock">${T('在這台裝置登出', 'Lock this device')}</button></p>`;
    if (!me.on) return `<section class="panel"><h2>${T('讓朋友加你', 'Let friends add you')}</h2>${roles.length ? `<form class="fr-start" data-form="fr-start"><label class="fld"><span>${T('暱稱（12 字以內）', 'Name (up to 12 characters)')}</span><input class="in" id="fr-name" maxlength="12" autocomplete="off" value="${esc(st.name == null ? me.name || '' : st.name)}"></label>${askCk('fr-ask', st.ask)}${maskCk('fr-mask', st.mask, uid)}
      <p class="b-mut">${T(`會上傳暱稱、UID 和 ${roles.length} 位角色的聲骸、武器與共鳴鏈。內容在瀏覽器先加密才傳出，隨時可以停止分享。暱稱不要放辱罵、色情、冒充他人或個人資料。`, `Uploads your name, UID and the echoes, weapons and chains of ${roles.length} characters. Everything is encrypted in your browser first, and you can stop any time. Keep your name free of abuse, impersonation and personal data.`)}</p><button class="btn pri"${off()}>${word('start', T('同意並開始分享', 'Agree and start sharing'))}</button></form>` : `<p class="sub">${T(`只能分享你自己的 UID ${esc(uid)}，這台裝置還沒有它的角色。`, `You can only share your own UID ${esc(uid)}, and it has no characters on this device yet.`)}</p><button type="button" class="btn pri" data-act="fr-load">${T('載入我的角色', 'Load my characters')}</button><p class="b-mut">${T('雲端也沒有的話，請先貼上角色圖網址分析一次。', 'If the cloud has none, analyse a character image first.')}</p>`}${foot}</section>`;
    return `<section class="panel"><h2>${T('我的好友碼', 'My friend code')}</h2><p class="fr-code">${esc(me.code)}</p><div class="b-row"><button type="button" class="btn${list.length ? '' : ' pri'}" data-act="fr-link">${T('複製邀請連結', 'Copy invite link')}</button><button type="button" class="btn" data-act="fr-copy">${T('只複製好友碼', 'Copy code only')}</button></div>
      <p class="b-mut">${st.late ? T('配裝有變，還沒送出。', 'Your builds changed and are not sent yet. ') + `<button type="button" class="lnk" data-act="fr-push"${off()}>${word('push', T('現在更新', 'Update now'))}</button>` : `${F.asks() && !guests.length ? T(`還沒有人看得到你。你同意的人會看到 ${open.length} 位角色。`, `Nobody can see you yet. People you accept will see ${open.length} characters.`) : T(`好友看得到 ${open.length} 位角色，${day(me.at)} 更新。`, `Friends can see ${open.length} characters, updated ${day(me.at)}.`)}`}</p>
      <details class="mkmore"${st.open === 'share' ? ' open' : ''} data-keep="share"><summary>${T('分享設定', 'Sharing settings')}</summary><div>${askCk('fr-ask2', F.asks())}${maskCk('fr-mask2', !!me.mask, uid)}
        <div><h3>${T(`公開哪些角色（${open.length}／${roles.length}）`, `Shared characters (${open.length}/${roles.length})`)}</h3><p class="b-mut">${T('點一下切換，變暗的好友看不到。', 'Tap to switch. Dimmed ones are hidden.')}</p><div class="fr-roles">${roles.map((r) => `<button type="button" data-act="fr-hide" data-n="${esc(r.name)}" aria-pressed="${open.includes(r)}"${off()}>${avatar(r.web)}<span>${esc(roleName(r.web))}</span></button>`).join('')}</div></div>
        <div class="b-row"><button type="button" class="btn" data-act="fr-rename"${off()}>${T('改暱稱', 'Rename')}</button><button type="button" class="btn" data-act="fr-renew"${off()}>${T('換一組好友碼', 'New code')}</button><button type="button" class="btn danger" data-act="fr-stop"${off()}>${word('stop', T('停止分享', 'Stop sharing'))}</button></div></div></details>${foot}</section>`;
  }
  const freshBtn = () => { const left = F.wait(); return `<button type="button" class="btn" data-act="fr-fresh"${off()}>${icon('sync')}${word('fresh', left ? T('剛更新過', 'Just updated') : T('刷新', 'Refresh'))}</button>`; };
  function page(id, query = {}) {
    if (!F.pass()) return gate();
    auto();
    if (id) return one(id, query);
    const { list, inbox, me } = F.state();
    return `${head(T('好友', 'Friends'), list.length || me.on ? freshBtn() : '')}${wants(inbox)}${list.length ? `<ul class="fr-list">${list.map(row).join('')}</ul><p class="b-mut">${T(`比的是聲骸總分（${isWw() ? 'WWUID' : 'GAME ZH'} 標準）。點進去可以比傷害。`, 'Compared by total echo score. Open a friend to compare damage.')}</p>` : ''}<div class="fr-two">${adding()}${mine()}</div>`;
  }

  /* ---- 和一位好友比 ---- */
  function one(id, query) {
    const f = F.get(id), roles = f ? every(f) : [], back = `<a class="fr-back" href="#/friends">${icon('back')}${T('好友', 'Friends')}</a>`;
    if (!f || !roles.length) return `${back}<div class="empty"><p>${f && f.card ? T('對方目前沒有公開任何角色。', 'They are not sharing any characters.') : T('現在看不到對方的配裝。', 'Their builds are not available right now.')}</p></div>`;
    const many = f.card.accts.length > 1, key = (r) => r.acct.tag + '|' + r.role, cards = roles.map((r) => ({ r, ...versus(r) })).sort((a, b) => !!b.item - !!a.item || b.b.pct - a.b.pct);
    const cur = cards.find((x) => key(x.r) === query.role) || cards[0], { r, item, a, b, gap } = cur, who = esc(F.nameOf(f)), dk = dmgKey(r, item), d = st.dmg.get(dk);
    const say = d && d.all != null ? (Math.abs(d.all) < .0005 ? T('傷害差不多', 'Damage is about even') : d.all > 0 ? T(`${who}多 ${fmt(d.all * 100)}% 傷害`, `${who} deals ${fmt(d.all * 100)}% more`) : T(`你多 ${fmt((1 / (1 + d.all) - 1) * 100)}% 傷害`, `You deal ${fmt((1 / (1 + d.all) - 1) * 100)}% more`)) : gap != null ? (Math.abs(gap) < .05 ? T('聲骸分數差不多', 'Echo scores are about even') : gap > 0 ? T('你的聲骸高 ', 'Your echoes lead by ') + deltaText(gap).slice(1) : T(`${who}的聲骸高 `, `${who} leads by `) + deltaText(-gap).slice(1)) : b.missing ? T('這位角色還沒有評分標準', 'No scoring for this character yet') : T(`聲骸 ${totalText(b.pct)}`, `Echoes ${totalText(b.pct)}`);
    const tabs = cards.map((x) => `<a href="#/friends/${f.id}?role=${encodeURIComponent(key(x.r))}"${x === cur ? ' aria-current="true"' : ''}>${avatar(x.r.role, 'b-av b-s')}<span>${esc(roleName(x.r.role))}<small>${many ? `<i data-raw>${esc(x.r.acct.name)}</i> ` : ''}${x.b.missing ? '–' : totalText(x.b.pct, 0)}${x.item ? T('・你也有', ', shared') : ''}</small></span></a>`).join('');
    const chain = (n) => (n < 0 ? T('鏈數不明', 'Unknown chain') : T(`${n} 鏈`, `S${n}`)), arm = (w) => esc(w ? ui.canon(w) : T('武器不明', 'Unknown weapon'));
    return `${back}<div class="head"><div><h1>${T(`${who}的${esc(roleName(r.role))}`, `${who}: ${esc(roleName(r.role))}`)}</h1><p class="b-mut">${r.acct.uid ? `UID ${esc(r.acct.uid)}　` : ''}${T(`${day(f.at)} 更新`, `Updated ${day(f.at)}`)}</p></div>${freshBtn()}</div>
      ${cards.length > 1 ? `<nav class="fr-tabs" aria-label="${T('對方的角色', 'Their characters')}">${tabs}</nav>` : ''}
      <p class="fr-say">${say}</p>
      ${item ? '' : `<p class="sub">${T('你還沒有這位角色的紀錄，先看對方的配裝。', 'You have no record of this character yet, so only their build is shown.')}</p>`}
      <div class="scroll"><table class="fr-kit"><thead><tr><th></th>${item ? `<th>${T('你', 'You')}</th>` : ''}<th>${who}</th>${d && d.all != null ? `<th class="rt">${T('換成對方的', 'If swapped')}</th>` : ''}</tr></thead><tbody>
        <tr><th>${T('武器', 'Weapon')}</th>${item ? `<td>${arm(item.global.weapon)}</td>` : ''}<td>${arm(r.weapon)}${r.rank ? T(` ${r.rank} 階`, ` R${r.rank}`) : ''}</td>${diff(d, 'weapon')}</tr>
        <tr><th>${T('共鳴鏈', 'Chain')}</th>${item ? `<td>${chain(a.chain)}</td>` : ''}<td>${chain(r.chain)}</td>${diff(d, 'chain')}</tr>
        <tr><th>${T('聲骸總分', 'Echo total')}</th>${item ? `<td>${a.missing ? '–' : totalText(a.pct)}</td>` : ''}<td>${b.missing ? '–' : totalText(b.pct)}</td>${diff(d, 'echoes')}</tr></tbody></table></div>
      ${item ? `<div class="b-row fr-dmg">${d && !d.error ? '' : d || (saver() && !st.dmgBusy) ? `${d ? `<p class="b-bad">${T('傷害沒有算出來：', 'Damage failed: ')}${esc(d.error)}</p>` : ''}<button type="button" class="btn" data-act="fr-dmg" data-id="${f.id}" data-role="${esc(key(r))}">${icon('bolt')}${d ? T('再算一次', 'Try again') : T('比傷害（下載約 8 MB）', 'Compare damage (8 MB)')}</button>` : (later(f.id, key(r), dk), `<p class="b-mut" role="status">${esc((st.dmgBusy && st.dmgSay) || T('正在比傷害…', 'Comparing damage…'))}</p>`)}</div>${d && d.all != null ? `<p class="b-mut">${T(`都用 WWUID 引擎、90 級、單人計算。${d.note}輔助角色的傷害只是參考。`, 'Both use the WWUID engine at level 90, solo. For supports, damage is only a reference.')}</p>` : ''}` : ''}
      <section class="gap"><h2>${T('五顆聲骸', 'Echoes')}</h2>${five(r, item, a, b, who)}</section>${r.stats ? panel(r.stats, who) : ''}`;
  }
  const diff = (d, k) => (!d || d.all == null ? '' : `<td class="rt">${d[k] == null ? `<span class="b-mut">${T('無法比', 'n/a')}</span>` : Math.abs(d[k]) < .0005 ? T('一樣', 'Same') : `<b class="${d[k] > 0 ? 'b-good' : 'b-bad'}">${d[k] > 0 ? '+' : ''}${fmt(d[k] * 100)}%</b>`}</td>`);
  const mainName = (e) => esc(ui.mainStat(fixMainStatName(e.main1 || '')));
  function side(title, e, res, weights) {
    if (!e) return `<div class="fr-half"><h3>${title}</h3><p class="b-mut">${T('沒有同 Cost 的可以比', 'No echo of the same cost')}</p></div>`;
    const { cost, set } = splitCost(e);
    return `<div class="fr-half"><h3>${title}<b class="pct">${echoText(res)}</b></h3><p>${cost}C ${mainName(e)} ${setIcon(set)}</p><ul>${(e.subs || []).filter((s) => s.name).map((s) => { const k = statKey(s); return `<li class="${weights && !(weights[k] > 0) ? 'dead' : ''}"><span>${esc(stat(k))}</span><span class="num">${esc(s.val)}</span></li>`; }).join('')}</ul></div>`;
  }
  function five(r, item, a, b, who) {
    const theirs = r.slots, keys = Object.keys(theirs), res = Object.fromEntries(keys.map((k, i) => [k, b.echoes[i]]));
    if (!item) return `<div class="fr-five">${keys.map((k) => `<div class="fr-pair one">${side(T(`${k} 號位`, `Slot ${k}`), theirs[k], res[k], b.weights)}</div>`).join('')}</div>`;
    const own = Object.fromEntries(item.echoes.map((e, i) => [i + 1, e]).filter(([, e]) => e.main1)), to = Object.fromEntries(F.pairs(own, theirs));
    return `<div class="fr-five">${Object.keys(own).map((k) => { const j = to[k], g = j && a.echoes[k - 1] && res[j] ? a.echoes[k - 1].score - res[j].score : null; return `<div class="fr-pair"><p class="fr-slot">${T(`${k} 號位`, `Slot ${k}`)}${g == null ? '' : `<b class="${g > .05 ? 'b-good' : g < -.05 ? 'b-bad' : ''}">${Math.abs(g) <= .05 ? T('差不多', 'Even') : g > 0 ? T('你的比較好', 'Yours is better') : T('對方的比較好', 'Theirs is better')}</b>`}</p>${side(T('你', 'You'), own[k], a.echoes[k - 1], a.weights)}${side(j && j !== k ? T(`${who}（${j} 號位）`, `${who} (slot ${j})`) : who, theirs[j], res[j], b.weights)}</div>`; }).join('')}</div><p class="b-mut">${T('用 Cost 和主詞條對起來比，號位可能不同。', 'Matched by cost and main stat, so slots can differ.')}</p>`;
  }
  const panel = (s, who) => `<section class="gap"><h2>${T(`${who}的面板`, `${who}’s stats`)}</h2><dl class="facts">${Object.entries(s).map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${['攻擊', '生命', '防禦'].includes(k) ? ui.int(v) : fmt(v) + '%'}</dd></div>`).join('')}</dl></section>`;

  /* ---- 傷害：和傷害表同一個引擎 ---- */
  let engine = null;
  function boot() {
    if (engine) return engine;
    return (engine = new Promise((resolve, reject) => {
      const worker = new Worker(new URL('assets/damage/damage-worker.js?v=3', document.baseURI)), waits = [];
      const die = (text) => { engine = null; worker.terminate(); const e = new Error(text); reject(e); waits.splice(0).forEach((w) => w.no(e)); };
      worker.onerror = () => die(T('傷害引擎載入失敗，請檢查網路再試', 'The damage engine failed to load'));
      worker.onmessage = ({ data }) => {
        if (data.type === 'status') { st.dmgSay = data.text; draw(); } else if (data.type === 'ready') resolve({ ask }); else if (data.type === 'error') die(data.text);
        else { const i = waits.findIndex((w) => w.type === data.type && (w.seq == null || w.seq === data.seq)); if (i >= 0) waits.splice(i, 1)[0].yes(data); }
      };
      const ask = (type, message, seq) => new Promise((yes, no) => { waits.push({ type, seq, yes, no }); worker.postMessage({ type, ...message }); });
      worker.postMessage({ type: 'boot', overlay: true });
    }));
  }
  const source = (weapon, chain, echoes) => ({ weapon: weapon || '', chain: Math.max(0, chain), echoes: Object.fromEntries(echoes.map((e, i) => [i + 1, F._.shareEcho(e)]).filter(([, e]) => e).map(([i, e]) => [i, { name: '', cost: e.cost, level: 25, sonata_name: e.set, main_stats: e.main.slice(0, 1), substats: e.subs.map(([name, val]) => ({ name, val })) }])) });
  const dmgKey = (r, item) => (item ? JSON.stringify([r.role, r.weapon, r.rank, r.chain, r.slots, item.global.weapon, item.chains, item.echoes.map((e) => [e.cost, e.main1, e.subs])]) : '');
  let seq = 0;
  /* 打開就自動比，算過的記住。開了省流量的人改成自己按 */
  const saver = () => !!(navigator.connection && navigator.connection.saveData);
  let next = 0;
  const later = (id, role, key) => { clearTimeout(next); next = setTimeout(() => { if (!st.dmgBusy && !st.dmg.has(key)) compareNow(id, role); }, 60); };
  function compareNow(id, role) {
    const f = F.get(id), r = f && every(f).find((x) => x.acct.tag + '|' + x.role === role), item = r && myItem(r.role); if (!item || st.dmgBusy) return;
    const key = dmgKey(r, item); st.dmgBusy = key;
    solve(r, item).then((d) => st.dmg.set(key, d), (e) => st.dmg.set(key, { error: e.message })).then(() => { st.dmgBusy = ''; draw(); });
  }
  async function solve(r, item) {
    const { ask } = await boot(); st.dmgSay = ''; draw();
    const name = (await ask('match', { names: [r.role] })).names[r.role]; if (!name) throw new Error(T('傷害引擎還沒有這位角色', 'The engine does not support this character yet'));
    const mineSrc = source(item.global.weapon, item.chains.filter(Boolean).length, item.echoes), theirSrc = source(r.weapon, r.chain, Object.values(r.slots));
    const load = async (src) => { const n = ++seq; return (await ask('load', { seq: n, name, source: src }, n)).data.record; };
    const run = async (rec, gear) => {
      const n = ++seq, v = (await ask('view', { state: { mode: 0, chart: 0, row: -1, overall: true, chain: gear.chain, weapon: gear.weapon, rank: gear.rank, first: rec.first, level: 90, skills: rec.skills.slice(), enemy_level: 90, enemy_res: 10, extras: {}, removed: [], pin: null, seq: n } }, n)).view;
      if (v.error) throw new Error(v.error);
      return new Map(v.skills.filter((s) => !s.alt).map((s) => [s.tip, parseFloat(String(s.value).replace(/,/g, '')) || 0]));
    };
    const ratio = (now, base) => { let x = 0, y = 0; for (const [k, v] of base) if (now.has(k)) { x += now.get(k); y += v; } return y > 0 ? x / y - 1 : null; }; // 鏈數不同時招式可能多出來，只比兩邊都有的
    const me = await load(mineSrc), base = await run(me, me), armed = me.weapon_known;
    const them0 = await load(theirSrc), known = them0.weapon_known, them = { ...them0, weapon: known ? them0.weapon : me.weapon, rank: known ? r.rank || them0.rank : me.rank, chain: r.chain >= 0 ? r.chain : me.chain };
    const all = ratio(await run(them, them), base), echoes = ratio(await run(them, me), base);
    const me2 = await load(mineSrc), weapon = known && armed ? ratio(await run(me2, { ...me, weapon: them.weapon, rank: them.rank }), base) : null, chain = r.chain >= 0 ? ratio(await run(me2, { ...me, chain: them.chain }), base) : null;
    await load(mineSrc); // 停掉還在補算的圖表
    if (all == null) throw new Error(T('這位角色沒有可以比的傷害招式', 'No comparable damage for this character'));
    return { all, echoes, weapon, chain, note: `${!armed ? '不知道你的武器，先用推薦的算。' : ''}${!known ? '不知道對方的武器，先當作和你一樣。' : ''}${r.chain < 0 ? '不知道對方幾鏈，先當作和你一樣。' : ''}武器階數${r.rank && known ? '你的' : ''}用預設值（5★ 1 階、4★ 5 階）。` };
  }

  /* ---- 動作 ---- */
  let autoAt = 0;
  function auto() { // 進到好友頁時更新；friends.js 會擋掉太頻繁的
    if (Date.now() - autoAt < 5000 || st.busy) return; autoAt = Date.now();
    setTimeout(() => F.pull().then(async (did) => { const was = st.late; st.late = await F.late(); if (did || was !== st.late) draw(); }).catch((e) => { if (e.status === 401) draw(); }), 0);
  }
  const copy = async (text, said) => { try { await navigator.clipboard.writeText(text); toast(said, 'ok'); } catch (e) { dialog(T('請自己複製', 'Copy this'), `<textarea class="in" readonly>${esc(text)}</textarea>`, { cls: 'small' }); } };
  function askName(title, note, yes, value) {
    let text = null;
    return dialog(title, `<form class="fr-start" id="fr-nm"><p>${note}</p><label class="fld"><span>${T('你的暱稱（12 字以內）', 'Your name (up to 12 characters)')}</span><input class="in" id="fr-nm-in" autofocus maxlength="12" autocomplete="off" value="${esc(value)}"></label><div class="b-row end"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button class="btn pri">${yes}</button></div></form>`, { cls: 'small', onOpen: (el) => { el.querySelector('form').addEventListener('submit', (e) => { e.preventDefault(); const v = F.tidy(el.querySelector('input').value); if (!v) return toast(T('先取一個暱稱', 'Enter a name first'), 'bad'); text = v; el.close('ok'); }); } }).then(() => text);
  }
  async function add() {
    const got = await run('add', () => F.add(st.add)); if (!got) return;
    const { me } = F.state();
    if (!got.ask) { st.add = ''; toast(T(`加了${got.name}`, `Added ${got.name}`), 'ok'); return void (location.hash = '#/friends/' + got.id); }
    const name = await askName(T(`向${got.name}送出申請？`, `Send a request to ${got.name}?`), me.on ? T('對方會看到你的暱稱和公開的配裝。對方同意後，你也看得到對方的。', 'They will see your name and shared builds. You see theirs once they accept.') : T('對方會看到你的暱稱，同意後你就看得到對方的配裝。想讓對方也看得到你，先打開分享再送出。', 'They will see your name, and you see their builds once they accept. Start sharing first if you want them to see yours.'), T('送出申請', 'Send request'), me.name || st.name || '');
    if (name && await run('add', () => F.apply(name), T('申請送出了，等對方同意', 'Request sent'))) { st.add = ''; draw(); }
  }
  async function menu(id) {
    const f = F.get(id); if (!f) return; const name = F.nameOf(f);
    const v = await dialog(name, `<div class="modes one"><button type="button" class="modec" data-value="note"><b>${T('取備註', 'Set a nickname')}</b><span>${T('只有你看得到', 'Only you can see it')}</span></button><button type="button" class="modec" data-value="report"><b>${T('檢舉', 'Report')}</b><span>${T('暱稱不當或冒充他人', 'Offensive name or impersonation')}</span></button><button type="button" class="modec danger" data-value="del"><b>${T('刪除好友', 'Remove friend')}</b><span>${T('雙方的名單都會刪掉', 'Removes you both from each other’s list')}</span></button></div>`, { cls: 'small' });
    if (v === 'note') { let text = null; await dialog(T('取備註', 'Set a nickname'), `<form class="fr-start"><label class="fld"><span>${T('備註（留白就用對方的暱稱）', 'Nickname (leave empty to use theirs)')}</span><input class="in" autofocus maxlength="12" value="${esc(f.note || '')}"></label><div class="b-row end"><button class="btn pri">${T('儲存', 'Save')}</button></div></form>`, { cls: 'small', onOpen: (el) => el.querySelector('form').addEventListener('submit', (e) => { e.preventDefault(); text = el.querySelector('input').value; el.close('ok'); }) }); if (text != null) { Object.assign(F.get(id), { note: F.tidy(text), n: Math.floor(Date.now() / 1000) }); F.save(); F.sync(true).catch(() => {}); draw(); } }
    else if (v === 'report') acts['fr-report']({ dataset: { id } });
    else if (v === 'del' && await confirmBox(T(`刪除${name}？`, `Remove ${name}?`), T('雙方的名單都會刪掉，要再看得重新加。', 'You will both be removed and need to add each other again.'), T('刪除', 'Remove'), true)) run('del', () => F.remove(id), T('已刪除', 'Removed'));
  }
  const acts = {
    'fr-menu': (b) => { menu(b.dataset.id); return false; },
    'fr-yes': (b) => { run('yes', () => F.answer(b.dataset.id, true), T('你們是好友了', 'You are friends now')); return false; },
    'fr-no': (b) => { run('no', () => F.answer(b.dataset.id, false), T('已拒絕', 'Declined')); return false; },
    'fr-report': (b) => { F.report(b.dataset.id).then((text) => GZ.tools.feedback(null, [], text)); return false; },
    'fr-fresh': () => { const left = F.wait(); if (left) toast(T(`剛更新過，${left} 秒後可以再刷新`, `Just updated, try again in ${left} s`)); else run('fresh', () => F.pull(true), T('已更新', 'Updated')); return false; },
    'fr-link': () => { copy(T(`加我鳴潮聲骸好友，互看配裝：\n${new URL('friend.html', location.href).href}#${F.state().me.code}`, `Add me to compare Wuthering Waves builds:\n${new URL('friend.html', location.href).href}#${F.state().me.code}`), T('已複製邀請，傳給朋友吧', 'Invite copied')); return false; },
    'fr-copy': () => { copy(F.state().me.code, T('已複製好友碼', 'Code copied')); return false; },
    'fr-push': () => { run('push', () => F.kick(true), T('已更新', 'Updated')); return false; },
    'fr-hide': (b) => { run('hide', () => F.flip(b.dataset.n)); return false; },
    'fr-rename': () => { askName(T('改暱稱', 'Rename'), T('好友看到的名字會跟著換。', 'Friends will see the new name.'), T('儲存', 'Save'), F.state().me.name || '').then((name) => { if (name) run('name', () => F.set({ name }), T('已更新', 'Updated')); }); return false; },
    'fr-renew': () => { confirmBox(T('換一組好友碼？', 'Get a new code?'), T('舊的不能再用來加你。已經同意過的好友不受影響。', 'The old code stops working. Friends you accepted are not affected.'), T('換一組', 'New code')).then((yes) => yes && run('renew', F.renew, T('換好了', 'Done'))); return false; },
    'fr-stop': () => { confirmBox(T('停止分享？', 'Stop sharing?'), T('雲端上你的配裝會刪掉，好友看不到你。名單會留著，之後可以再打開。', 'Your builds are deleted from the cloud. Your list is kept and you can turn sharing on again.'), T('停止分享', 'Stop'), true).then((yes) => yes && run('stop', F.stop, T('已停止分享', 'Stopped'))); return false; },
    'fr-lock': () => { confirmBox(T('在這台裝置登出？', 'Lock this device?'), T('下次要用好友，需要再輸入授權碼。名單會留在這台裝置，已經分享的配裝也不會停止。', 'You will need a code next time. Your list stays here and sharing is not stopped.'), T('登出', 'Lock')).then((yes) => { if (yes) { F.lock(); draw(); } }); return false; },
    'fr-load': () => { GZ.submit(F.pass().uid); return false; },
    'fr-dmg': (b) => { const { id, role } = b.dataset, f = F.get(id), r = f && every(f).find((x) => x.acct.tag + '|' + x.role === role); if (r) st.dmg.delete(dmgKey(r, myItem(r.role))); compareNow(id, role); draw(); return false; },
  };
  addEventListener('submit', (e) => {
    const kind = e.target.dataset && e.target.dataset.form; if (!/^fr-/.test(kind || '')) return; e.preventDefault();
    if (kind === 'fr-unlock') run('unlock', () => F.unlock(st.code).then((uid) => F.sync().catch(() => {}).then(() => uid)), T('解鎖了', 'Unlocked')).then((uid) => { if (uid) { st.code = ''; draw(); } });
    else if (kind === 'fr-add') add();
    else if (kind === 'fr-start') run('start', () => F.start(st.name == null ? F.state().me.name : st.name, { ask: st.ask, mask: st.mask }), T('開始分享了，把好友碼傳給朋友', 'Sharing is on. Send your code to a friend.'));
  });
  addEventListener('input', (e) => { const k = { 'fr-code': 'code', 'fr-add': 'add', 'fr-name': 'name' }[e.target.id]; if (k) st[k] = e.target.value; });
  addEventListener('change', (e) => {
    const { id, checked } = e.target;
    if (id === 'fr-ask') { st.ask = checked; draw(); } else if (id === 'fr-mask') { st.mask = checked; draw(); }
    else if (id === 'fr-mask2') run('set', () => F.set({ mask: checked }));
    else if (id === 'fr-ask2') run('set', () => F.set({ ask: checked }));
  });
  addEventListener('toggle', (e) => { const k = e.target.dataset && e.target.dataset.keep; if (k) st.open = e.target.open ? k : ''; }, true);
  /* 從加好友頁過來的：好友碼放在 sessionStorage，不寫進網址，流量統計才不會收到 */
  function arrive() { try { const code = F.findCode(sessionStorage.getItem('gz_friend_code')); sessionStorage.removeItem('gz_friend_code'); if (code) st.add = code; } catch (e) { /* 不能讀就自己貼 */ } }
  arrive();
  const count = () => (F.pass() ? F.state().inbox.length : 0);
  GZ.friendPage = { page, acts, count, wake: () => { if (F.pass()) F.pull().then((did) => did && draw()).catch(() => {}); } };
})();

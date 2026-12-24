/* 獎勵：任務積分、挑戰抽獎、兌換碼、測試版問卷。規則、後端動作和正式版相同，送出的資料一律標明來自測試版。
   積分和正式版一樣只在這次開啟期間有效（存在 sessionStorage，重新整理還在，關掉分頁就歸零） */
(function () {
  'use strict';
  const { T, ui } = GZ;
  const { esc, $, icon, fmt, int, roleName, stat, toast, tier, pips } = ui;
  const VERSION = 'v' + ((/[?&]v=(\d+)/.exec((document.currentScript || {}).src || '') || [])[1] || '?');
  const HOOKS = [[104, 116, 116, 112, 115, 58, 47, 47, 100, 105, 115, 99, 111, 114, 100, 46, 99, 111, 109, 47, 97, 112, 105, 47, 119, 101, 98, 104, 111, 111, 107, 115, 47, 49, 52, 55, 51, 49, 50, 55, 52, 51, 53, 52, 54, 56, 57, 51, 49, 50, 51, 53, 47, 45, 106, 102, 107, 56, 73, 73, 87, 83, 90, 71, 66, 109, 68, 97, 86, 87, 68, 56, 78, 101, 48, 49, 51, 98, 103, 87, 67, 115, 74, 75, 111, 68, 49, 50, 121, 105, 68, 83, 116, 108, 101, 85, 97, 101, 72, 109, 122, 89, 52, 65, 106, 52, 48, 115, 111, 48, 85, 72, 84, 67, 50, 103, 55, 54, 83, 98, 88], [104, 116, 116, 112, 115, 58, 47, 47, 100, 105, 115, 99, 111, 114, 100, 46, 99, 111, 109, 47, 97, 112, 105, 47, 119, 101, 98, 104, 111, 111, 107, 115, 47, 49, 52, 55, 51, 49, 50, 55, 54, 49, 52, 49, 55, 49, 51, 49, 54, 52, 49, 57, 47, 104, 84, 69, 49, 68, 70, 86, 78, 95, 85, 84, 110, 74, 53, 51, 48, 118, 49, 90, 107, 57, 68, 73, 65, 85, 80, 52, 110, 122, 89, 71, 66, 109, 52, 79, 112, 75, 83, 72, 72, 81, 99, 68, 81, 55, 52, 102, 113, 76, 95, 79, 83, 114, 78, 51, 95, 101, 116, 69, 49, 119, 110, 48, 99, 122, 118, 117, 119]];
  const uidOk = () => /^\d{9}$/.test(GZ.uid());

  /* ================= 積分 ================= */
  const KEY = 'gzbeta_points';
  const blank = () => ({ points: 0, spent: 0, log: [], used: [], ids: [] });
  let purse = blank();
  try { purse = { ...blank(), ...JSON.parse(sessionStorage.getItem(KEY) || '{}') }; } catch (e) { /* 讀不到就從 0 開始 */ }
  const store = () => { try { sessionStorage.setItem(KEY, JSON.stringify(purse)); } catch (e) { /* 無法儲存就只留在記憶體 */ } };
  function give(n, zh, en) { purse.points += n; purse.log.unshift({ t: Date.now(), n, zh, en: en || zh }); purse.log.length = Math.min(purse.log.length, 60); store(); }
  /* 上傳成功且不是重複資料：每筆 88，同一筆只給一次 */
  function uploaded(item) {
    const id = String(item.dbId || '');
    if (item.uploadStatus !== 'success' || !id || purse.ids.includes(id)) return 0;
    purse.ids.push(id); give(88, `上傳 ${item.global.role}`, `Uploaded ${roleName(item.global.role)}`); return 88;
  }

  /* ================= 挑戰抽獎：菲比權重，五條開滿 90% 以上取得抽月卡資格 ================= */
  const GOAL = 90, LOG = 'chal_score_history'; // 和正式版共用挑戰紀錄
  let subs = [], last = null;
  const weights = () => { const b = ui.buildsOf('菲比')[0]; return b ? b.weights : { 暴擊: 1, 暴擊傷害: 1, 攻擊百分比: 1, 共鳴解放傷害加成: 1 }; };
  const potential = (w) => Object.keys(SUB_STAT_MAX_VALUES).map((k) => [k, (w[k] || 0) * SUB_STAT_MAX_VALUES[k]]).sort((a, b) => b[1] - a[1]);
  function judge(list) {
    const w = weights(), pot = potential(w), max = pot.slice(0, 5).reduce((n, x) => n + x[1], 0) || 1, raw = list.reduce((n, s) => n + (w[s.key] || 0) * (parseFloat(s.val) || 0), 0);
    const rest = pot.filter(([k]) => !list.some((s) => s.key === k)).slice(0, 5 - list.length).reduce((n, x) => n + x[1], 0);
    return { raw, pct: (raw / max) * 100, best: ((raw + rest) / max) * 100, w };
  }
  function roll(list) { // 和正式版 imitate_start 同一個抽法
    let i = Math.floor(Math.random() * IMITATE_MONICK.length);
    while (list.some((s) => s.key === IMITATE_MONICK[i].property)) i = (i + 1) % IMITATE_MONICK.length;
    const m = IMITATE_MONICK[i], pool = fctValue[m.value].values;
    return { key: m.property, val: pool[Math.floor(Math.random() * pool.length)] };
  }
  const chalLog = () => { const v = GZ.read(LOG, []); return Array.isArray(v) ? v : []; };
  function spend(n) { if (purse.points < n) { toast(T('積分不夠了，往下看怎麼拿積分', 'Not enough points. See below for how to earn more.'), 'bad'); return false; } purse.points -= n; purse.spent += n; store(); return true; }
  function finish() {
    const r = judge(subs); last = { pct: r.pct, raw: r.raw, win: r.pct >= GOAL };
    GZ.write(LOG, [...chalLog(), { score: +r.raw.toFixed(1), pct: +r.pct.toFixed(1), time: Date.now(), stats: subs.map((s) => ({ name: s.key, val: s.val })), from: 'beta' }].slice(-200));
    if (last.win) announce(r);
  }
  /* 達標通知管理員：內容和正式版相同，多加來源 */
  async function announce(r) {
    if (!uidOk()) { last.sent = 'nouid'; return; }
    last.sent = 'sending';
    const mine = last, content = `🏆 **玩家達成挑戰成功！**\n來源: **測試版 beta.html ${VERSION}**\nUID: \`${GZ.uid()}\`\n評分: **${r.pct.toFixed(1)}%**\n得分: ${r.raw.toFixed(1)}\n詞條: ${subs.map((s) => s.key + s.val).join('、')}\n消耗積分: ${purse.spent}\n時間: ${new Date().toLocaleString()}`;
    const res = await Promise.allSettled(HOOKS.map((h) => fetch(String.fromCharCode(...h), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content, allowed_mentions: { parse: [] } }) }).then((x) => { if (!x.ok) throw new Error('HTTP ' + x.status); })));
    mine.sent = res.some((x) => x.status === 'fulfilled') ? 'ok' : 'fail'; GZ.hooks.refresh();
  }
  function challenge() {
    const r = judge(subs), full = subs.length === 5, log = chalLog(), best = log.reduce((n, x) => Math.max(n, +x.pct || 0), 0), dead = !full && subs.length && r.best < GOAL;
    const SENT = { ok: T('已自動通知管理員，並註明來自測試版。', 'The admins were notified, marked as from the beta.'), sending: T('正在通知管理員…', 'Notifying the admins…'), fail: T('自動通知沒有送出，請截圖到 Discord 群回報。', 'Automatic notice failed. Please post a screenshot on Discord.'), nouid: T('還沒載入 UID，請截圖到 Discord 群回報。', 'No UID loaded. Please post a screenshot on Discord.') };
    return `<div class="two" style="margin-top:0"><section class="panel"><ul class="slots">${Array.from({ length: 5 }, (_, i) => { const s = subs[i], on = s && r.w[s.key] > 0; return s ? `<li class="${on ? '' : 'dead'}"><span>${esc(stat(s.key))}</span><b>${esc(s.val)}</b>${pips(tier(s.key, s.val), on)}</li>` : `<li class="blank">${T(`第 ${i + 1} 條`, `Slot ${i + 1}`)}</li>`; }).join('')}</ul>
        <div class="b-row" style="margin-top:16px">${full ? `<button type="button" class="btn pri" id="ch-main" data-act="ch-new">${T('換一顆（1 分）', 'New echo (1 pt)')}</button>` : `<button type="button" class="btn pri" id="ch-main" data-act="ch-one"${purse.points < 1 ? ' disabled' : ''}>${T('開一條（1 分）', 'Reveal one (1 pt)')}</button><button type="button" class="btn" data-act="ch-all"${purse.points < 5 - subs.length ? ' disabled' : ''}>${T(`開滿（${5 - subs.length} 分）`, `Reveal all (${5 - subs.length} pts)`)}</button>${subs.length ? `<button type="button" class="btn" data-act="ch-new"${purse.points < 1 ? ' disabled' : ''}>${T('放棄這顆（1 分）', 'Discard (1 pt)')}</button>` : ''}`}<button type="button" class="btn" data-act="ch-auto"${purse.points < 6 ? ' disabled' : ''}>${T('自動挑戰 10 顆', 'Auto-play 10')}</button></div></section>
      <section><p class="b-mut">${T('目前評分（菲比權重）', 'Score (Phoebe weights)')}</p><p class="total"><span class="big num">${fmt(r.pct)}<small>%</small></span></p>
        <h2 style="margin-top:10px" role="status">${full ? (r.pct >= GOAL ? T('挑戰成功，取得抽月卡資格！', 'You qualified for the monthly pass draw!') : T(`沒到 ${GOAL}%，換一顆再試。`, `Below ${GOAL}%. Try another.`)) : dead ? T(`這顆最高只剩 ${fmt(r.best)}%，達不到 ${GOAL}% 了。`, `At best ${fmt(r.best)}% now. It cannot reach ${GOAL}%.`) : subs.length ? T(`還有機會，最高可到 ${fmt(r.best)}%。`, `Still possible, up to ${fmt(r.best)}%.`) : T('按「開一條」開始。', 'Press “Reveal one” to start.')}</h2>
        ${full && last && last.win ? `<p class="sub" style="margin-top:6px">${SENT[last.sent] || ''}</p>` : ''}
        <dl class="facts" style="margin-top:14px"><div><dt>${T('剩餘積分', 'Points left')}</dt><dd>${int(purse.points)}</dd></div><div><dt>${T('歷來最高', 'Best ever')}</dt><dd>${log.length ? fmt(best) + '<small>%</small>' : '–'}</dd></div></dl></section></div>
      <section class="gap"><div class="head"><h2>${T('怎麼拿積分', 'How to earn points')}</h2></div><ul class="list"><li><div>${T('分析並上傳一筆新的角色資料', 'Analyse and upload a new character')}<p class="b-mut">${T('重複的資料不算', 'Duplicates do not count')}</p></div><b class="b-good">+88</b></li><li><div>${T('填測試版問卷', 'Fill in the beta survey')}<p class="b-mut">${T('修改重送 +100', 'Editing gives +100')}</p></div><b class="b-good">+1000</b><a class="btn" href="#/awards/survey">${T('去填', 'Open')}</a></li><li><div>${T('輸入兌換碼', 'Redeem a code')}</div><a class="btn" href="#/awards/code">${T('去兌換', 'Open')}</a></li></ul></section>
      <section class="gap"><div class="head"><div><h2>${T('規則', 'Rules')}</h2></div></div><p class="sub">${T(`開一條副詞條 1 分，換一顆 1 分。五條開滿後，用菲比的權重算分，${GOAL}% 以上取得抽月卡資格，網站會自動把 UID、分數和詞條通知管理員，並註明來自測試版。抽獎由管理員在 Discord 群進行。積分只在這次開啟期間有效，關掉分頁就歸零。`, `1 point per substat, 1 point for a new echo. With all five revealed, ${GOAL}% or more on Phoebe’s weights qualifies you for the draw. Your UID, score and substats are sent to the admins, marked as from the beta. Points last until you close the tab.`)}</p></section>
      ${log.length ? `<section class="gap"><div class="head"><h2>${T('最近的挑戰', 'Recent attempts')}</h2><span class="b-mut">${T(`共 ${int(log.length)} 次`, `${int(log.length)} total`)}</span></div><div class="scroll"><table><tbody>${log.slice(-10).reverse().map((x) => `<tr><td>${esc(new Date(x.time).toLocaleString())}</td><td>${esc((x.stats || []).map((s) => stat(s.name) + ' ' + s.val).join('、'))}</td><td class="rt"><b class="${x.pct >= GOAL ? 'b-good' : ''}">${fmt(x.pct)}%</b></td></tr>`).join('')}</tbody></table></div></section>` : ''}
      ${purse.log.length ? `<section class="gap"><div class="head"><h2>${T('積分紀錄', 'Points history')}</h2></div><ul class="list">${purse.log.slice(0, 12).map((x) => `<li><div>${esc(T(x.zh, x.en))}<p class="b-mut">${esc(new Date(x.t).toLocaleTimeString())}</p></div><b class="b-good">+${int(x.n)}</b></li>`).join('')}</ul></section>` : ''}`;
  }
  const chalActs = {
    'ch-one': () => { if (subs.length < 5 && spend(1)) { subs.push(roll(subs)); if (subs.length === 5) finish(); } },
    'ch-all': () => { const n = 5 - subs.length; if (n && spend(n)) { while (subs.length < 5) subs.push(roll(subs)); finish(); } },
    'ch-new': () => { if (spend(1)) { subs = []; last = null; } },
    /* 每顆最多 6 分；已經不可能達標就直接換下一顆，不浪費積分 */
    'ch-auto': () => {
      const from = purse.spent; let n = 0, best = 0;
      for (; n < 10 && purse.points >= 6; n++) {
        if (subs.length) { spend(1); subs = []; }
        while (subs.length < 5 && (!subs.length || judge(subs).best >= GOAL) && spend(1)) subs.push(roll(subs));
        if (subs.length === 5) { finish(); best = Math.max(best, last.pct); if (last.win) { n++; break; } }
      }
      toast(last && last.win ? T('達標了！', 'You made it!') : T(`開了 ${n} 顆，花了 ${purse.spent - from} 分${best ? `，最高 ${fmt(best)}%` : '，都中途就確定不會達標'}`, `${n} echoes, ${purse.spent - from} points${best ? `, best ${fmt(best)}%` : ''}`), last && last.win ? 'ok' : '');
    },
  };

  /* ================= 兌換碼 ================= */
  const BUILTIN = { TEST88: 88, VIP999: 999, DCSS2026: 50, FREE10: 10, ECHO666: 66 }; // 正式版內建的體驗碼
  const TIMED = { ZHDC: [50, 2, 13], ZHQA: [50, 13, 23] }; // 限時碼：積分、開始與結束時間（時）
  let redeeming = false, codeMsg = null;
  const gas = () => DEFAULT_GAS_URL, token = () => new URL(gas()).searchParams.get('token') || '';
  async function post(body, ms) {
    const ctrl = new AbortController(), timer = setTimeout(() => ctrl.abort(), ms);
    try { const res = await fetch(gas(), { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify(body), signal: ctrl.signal }); if (!res.ok) throw new Error('HTTP ' + res.status); return await res.json(); }
    catch (e) { throw e.name === 'AbortError' ? new Error(T('連線逾時', 'Connection timed out')) : e; } finally { clearTimeout(timer); }
  }
  async function redeem(raw) {
    const code = raw.trim().toUpperCase(), say = (ok, text) => { codeMsg = { ok, text }; GZ.hooks.refresh(); };
    if (!code) return say(false, T('請輸入兌換碼', 'Enter a code'));
    if (redeeming) return;
    if (purse.used.includes(code)) return say(false, T('這次已經兌換過這個代碼了', 'You already used this code in this session'));
    const done = (pts, text) => { purse.used.push(code); give(pts, `兌換碼 ${code}`, `Code ${code}`); const el = $('#rw-code'); if (el) el.value = ''; say(true, text || T(`兌換成功，獲得 ${int(pts)} 積分`, `Redeemed ${int(pts)} points`)); };
    if (Object.hasOwn(BUILTIN, code)) return done(BUILTIN[code]);
    if (Object.hasOwn(TIMED, code)) { const [pts, a, b] = TIMED[code], h = new Date().getHours(); return h >= a && h < b ? done(pts) : say(false, T(`這個代碼只在 ${a}:00 到 ${b}:00 能用`, `This code works from ${a}:00 to ${b}:00`)); }
    if (code === 'HAPPY') return say(false, T('這個代碼已經過期', 'This code has expired'));
    if (!uidOk()) return say(false, T('請先載入 UID，後端才知道要記在誰身上', 'Load your UID first'));
    redeeming = true; codeMsg = null; GZ.hooks.refresh();
    try {
      const res = await post({ action: 'redeemExchangeCode', code, dcid: localStorage.getItem('ww_user_dcid') || '', uid: GZ.uid(), source: 'beta', page: 'beta.html' }, 20e3);
      if (res.result === 'success') { const pts = parseInt(res.points || res.addPoints || 10, 10); done(pts, res.message ? String(res.message) : ''); }
      else say(false, String(res.message || res.error || T('兌換失敗，請確認代碼', 'Could not redeem this code')));
    } catch (e) { say(false, T('連不到伺服器，代碼沒有被用掉就可以再試一次：', 'Server unreachable, please try again: ') + e.message); }
    finally { redeeming = false; GZ.hooks.refresh(); }
  }
  function codes() {
    const saved = localStorage.getItem('ww_survey_saved_code') || '', bound = !!survey.result && survey.result.dcBound;
    return `<section class="panel"><form data-form="redeem" class="b-row" style="align-items:end"><label class="fld b-grow" style="margin:0"><span>${T('兌換碼', 'Code')}</span><input class="in" id="rw-code" name="code" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="60" placeholder="${T('輸入或貼上兌換碼', 'Type or paste a code')}"></label><button class="btn pri"${redeeming ? ' disabled' : ''}>${redeeming ? T('核對中…', 'Checking…') : T('兌換', 'Redeem')}</button></form>
      <p class="${codeMsg ? (codeMsg.ok ? 'b-good' : 'b-bad') : 'b-mut'}" role="status" style="margin-top:10px">${codeMsg ? esc(codeMsg.text) : T(`目前有 ${int(purse.points)} 積分`, `You have ${int(purse.points)} points`)}</p></section>
      ${saved && !bound ? `<section class="gap"><div class="head"><div><h2>${T('你的問卷獎勵碼', 'Your survey reward code')}</h2><p class="b-mut">${T('這組要到 Discord 用 /兌換碼 指令領 1000 點網站積分，不是在這裡輸入。', 'Use this on Discord with the /兌換碼 command for 1000 site points.')}</p></div></div><div class="b-row"><code class="codebox">${esc(saved)}</code><button type="button" class="btn" data-act="rw-copy" data-text="${esc(saved)}">${T('複製', 'Copy')}</button><a class="btn" href="https://discord.com/invite/WWewHKwMwa" target="_blank" rel="noopener">${icon('out')}Discord</a></div></section>` : ''}
      <section class="gap"><div class="head"><h2>${T('兌換碼哪裡來', 'Where codes come from')}</h2></div><ul class="list"><li><div>${T('先試試看', 'Try it out')}<p class="b-mut">TEST88（88 ${T('分', 'pts')}）、ECHO666（66 ${T('分', 'pts')}）、FREE10（10 ${T('分', 'pts')}）</p></div></li><li><div>${T('Discord 群的活動與公告', 'Events and news on Discord')}</div><a class="btn" href="https://discord.com/invite/WWewHKwMwa" target="_blank" rel="noopener">${icon('out')}${T('加入', 'Join')}</a></li></ul><p class="b-mut" style="margin-top:12px">${T('兌換到的積分用在「挑戰抽獎」，關掉分頁就歸零。同一個代碼每次開啟只能用一次。', 'Points are for the challenge and reset when you close the tab. Each code works once per session.')}</p></section>`;
  }

  /* ================= 測試版問卷 =================
     欄位名稱和正式版問卷相同，後端才讀得懂；測試版專屬的題目和來源資訊自動寫進備註 */
  const DRAFT = 'gzbeta_survey';
  const EMPTY = { analysisCount: null, persona: null, devices: [], purposes: [], otherPurpose: '', understandRating: null, understandDifficultyReason: '', findRating: null, findDifficultyReason: '', usage: {}, usageReasons: {}, usageRatings: {}, usageRatingReasons: {}, ocrRating: null, ocrFailReason: '', waitRating: null, waitMaxSeconds: '', tierRating: null, tierReason: '', webPriorities: [], otherWebPriority: '', webPainPoint: '', webSuggestion: '', dcFrequency: null, dcNoFreqReason: [], dcAspectRatings: {}, dcAspectReasons: {}, dcSponsorIntent: '', dcCommunitySuggestion: '', botAwareness: null, botAwarenessReason: [], botCommands: [], botCommandRatings: {}, botCommandRatingReasons: {}, botRating: null, botRatingReason: '', botPriorities: [], otherBotPriority: '', botPainPoint: '', botSuggestion: '', communitySuggestions: '', teamEncouragement: '' };
  const Q = {
    devices: [['pc_desktop', '桌上型電腦'], ['pc_laptop', '筆記型電腦'], ['mobile_ios', 'iPhone'], ['mobile_android', 'Android 手機'], ['tablet', '平板'], ['handheld', '掌機']],
    purposes: [['ocr_eval', '看聲骸值不值得留'], ['compare_two', '比較聲骸、試換詞條'], ['grad_progress', '看全角色畢業進度'], ['dps_calc', '算傷害和 DPS'], ['matrix_team', '編隊'], ['server_rank', '看全服排行'], ['echo_sim', '模擬開詞條'], ['share_card', '做分享圖或 GIF']],
    understandRating: ['很困難', '不太直覺', '普通', '大致清楚', '非常清楚'], findRating: ['很難找', '偏隱蔽', '普通', '大致好找', '非常好找'],
    ocrRating: ['常出錯', '偶爾失誤', '普通', '大多準確', '非常精準'], waitRating: ['無法接受', '太久', '尚可', '算快', '非常快'], tierRating: ['很不合理', '不太符合', '大致可參考', '貼近實戰', '完全符合'],
    usage: ['沒用過', '知道但沒用', '偶爾用', '常用'],
    features: [['ocr', '貼圖片網址分析', '首頁上方輸入框'], ['compare', '診斷與比較', '角色頁的「診斷」「比較」'], ['overview', '養成規劃與聲骸互換', '左側「養成」'], ['matrix', '編隊', '左側「編隊」'], ['simulate', '詞條模擬與挑戰', '「模擬」和這裡的「挑戰抽獎」'], ['weights', '自訂權重', '角色頁名字下方'], ['share', '圖片與 GIF', '角色頁的「圖片」']],
    unused: ['沒興趣', '不知道怎麼用', '找不到入口', '操作太麻煩', '暫時不需要'],
    webPriorities: [['w_none', '目前很好，不用改'], ['w_ocr', '圖片辨識速度與準確度'], ['w_load', '資料載入速度'], ['w_mobile', '手機版排版'], ['w_dps', 'DPS 公式'], ['w_weight', '自訂權重'], ['w_matrix', '編隊推薦'], ['w_card', '分享圖版型']],
    dcFrequency: [['freq_daily', '每天'], ['freq_often', '每週數次'], ['freq_rare', '偶爾'], ['freq_none', '沒加入']], botAwareness: [['heavy_user', '常用'], ['light_user', '偶爾用'], ['aware_not_used', '知道但沒用過'], ['unaware', '不知道有機器人']],
    versus: ['好用很多', '比較好用', '差不多', '比較難用', '沒用過正式版'], likes: ['新介面', '養成規劃', '聲骸互換', '圖片與 GIF', '成長曲線', '成就', '手機版', '速度'],
    chips: { understandDifficultyReason: ['按鈕太多', '專有名詞沒說明', '不知道從哪裡開始'], findDifficultyReason: ['選單不清楚', '功能藏太深', '手機上不好找'], ocrFailReason: ['角色認錯', 'UID 認錯', '小數點錯誤', '暴擊和暴傷搞混', '詞條名稱認錯'], waitMaxSeconds: ['5 秒以內', '10 秒以內', '15 到 30 秒，要有進度'], tierReason: ['特定角色不合理', '雙暴比重太高', '共鳴效率算太少', '門檻太高'] },
  };
  const STEPS = ['使用習慣', '上手體驗', '功能使用', '品質評分', '建議與送出'];
  const survey = { step: 0, busy: false, result: null, uid: '', prev: null, editing: false, d: null };
  const saveDraft = () => GZ.write(DRAFT, { uid: survey.uid, step: survey.step, d: survey.d });
  /* 去掉之前自動加上的標記，重送時才不會疊兩層 */
  const strip = (s) => String(s || '').replace(/【測試版問卷】[^\n]*\n?/g, '').replace(/【測試版】/g, '').trim();
  function setup(status) {
    const uid = GZ.uid(); if (survey.uid === uid && survey.d) return;
    let prev = status && status.filled ? status.answers : null; if (typeof prev === 'string') try { prev = JSON.parse(prev); } catch (e) { prev = null; }
    const old = GZ.read(DRAFT, null), base = { ...structuredClone(EMPTY), ...(prev && typeof prev === 'object' ? prev : {}) };
    for (const k in EMPTY) if (base[k] == null || Array.isArray(EMPTY[k]) !== Array.isArray(base[k]) || (EMPTY[k] !== null && typeof EMPTY[k] !== typeof base[k])) base[k] = structuredClone(EMPTY[k]);
    for (const k of ['webPainPoint', 'webSuggestion', 'communitySuggestions', 'teamEncouragement']) base[k] = strip(base[k]);
    Object.assign(survey, { uid, prev: prev && typeof prev === 'object' ? prev : null, step: 0, result: null, editing: false, d: { ...base, beta: { versus: '', likes: [], ...(base.beta || {}) } } });
    if (old && old.uid === uid && old.d) { survey.d = { ...survey.d, ...old.d }; survey.step = Math.min(STEPS.length - 1, old.step || 0); }
  }
  const fromStable = () => !!survey.prev && !/【測試版/.test(JSON.stringify(survey.prev));
  function remark() {
    const d = survey.d, small = innerWidth < 720;
    return `【測試版問卷】來源：beta.html ${VERSION}｜評分標準：${ui.isWw() ? 'WWUID' : 'GAME ZH'}｜語言：${g_lang === 'en' ? '英文' : '中文'}｜畫面：${small ? '手機' : '電腦'} ${innerWidth}×${innerHeight}｜和正式版比：${d.beta.versus || '未填'}｜喜歡的新功能：${d.beta.likes.join('、') || '未填'}｜之前填過正式版問卷：${fromStable() || (survey.d.stableAnswers ? true : false) ? '是' : '否'}`;
  }
  const at = (path) => path.split('.').reduce((o, k) => (o == null ? o : o[k]), survey.d);
  function put(path, v) { const keys = path.split('.'), end = keys.pop(); let o = survey.d; for (const k of keys) o = o[k] = o[k] || {}; if (v === undefined) delete o[end]; else o[end] = v; }

  /* 題目元件 */
  const opt = (path, v, label, how, cls = '') => { const cur = at(path), on = Array.isArray(cur) ? cur.includes(v) : String(cur) === String(v), n = how === 'order' && on ? cur.indexOf(v) + 1 : 0; return `<button type="button" class="op ${cls}" data-act="sv" data-p="${path}" data-v="${esc(v)}" data-how="${how}" aria-pressed="${on}">${n ? `<i>${n}</i>` : ''}${esc(label)}</button>`; };
  const box = (id, title, hint, body, must) => `<fieldset class="q" id="q-${id}"><legend>${title}${must ? '' : ` <small>${'選填'}</small>`}</legend>${hint ? `<p class="b-mut">${hint}</p>` : ''}${body}</fieldset>`;
  const pickers = (path, list, how) => `<div class="ops">${list.map((x) => (Array.isArray(x) ? opt(path, x[0], x[1], how) : opt(path, x, x, how))).join('')}</div>`;
  const text = (path, holder, area) => `<${area ? 'textarea' : 'input'} class="in" id="sv-${path.replace(/\./g, '-')}" data-sv="${path}" maxlength="500" placeholder="${esc(holder)}" aria-label="${esc(holder)}"${area ? '' : ` value="${esc(at(path) || '')}"`}>${area ? esc(at(path) || '') + '</textarea>' : ''}`;
  const why = (path, holder) => `<div class="why">${text(path, holder)}<div class="ops">${Q.chips[path].map((c) => `<button type="button" class="op s" data-act="sv-chip" data-p="${path}" data-v="${esc(c)}">＋${esc(c)}</button>`).join('')}</div></div>`;
  const rate = (path, reason, holder) => `<div class="ops five">${Q[path].map((l, i) => opt(path, i + 1, l, 'num')).join('')}</div>${reason && at(path) && at(path) <= 3 ? why(reason, holder) : ''}`;
  const PAGES = [
    () => box('devices', '你用什麼裝置開這個網站？', '可複選，最常用的先點', pickers('devices', Q.devices, 'order'), 1) + box('purposes', '主要用測試版做什麼？', '可複選，最重要的先點', pickers('purposes', Q.purposes, 'order') + text('otherPurpose', '其他用途（選填）'), 1),
    () => box('understandRating', '第一次打開測試版，看得懂它能做什麼嗎？', '', rate('understandRating', 'understandDifficultyReason', '哪裡看不懂？'), 1) + box('findRating', '想用的功能好找嗎？', '', rate('findRating', 'findDifficultyReason', '哪個功能難找？'), 1) + box('versus', '和正式版比起來呢？', '', pickers('beta.versus', Q.versus, 'one'), 1) + box('likes', '喜歡測試版的哪些地方？', '可複選', pickers('beta.likes', Q.likes, 'many')),
    () => box('usage', '這些功能你常用嗎？', '選「沒用過」或「知道但沒用」時，請點一個原因', `<div class="uses">${Q.features.map(([id, name, where]) => { const v = at('usage.' + id); return `<div id="q-use-${id}"><p><b>${name}</b> <span class="b-mut">${where}</span></p><div class="ops">${Q.usage.map((l, i) => opt('usage.' + id, i, l, 'num')).join('')}</div>${v === 0 || v === 1 ? `<div class="ops">${Q.unused.map((r) => opt('usageReasons.' + id, r, r, 'many', 's')).join('')}</div>` : ''}</div>`; }).join('')}</div>`, 1),
    () => box('ocrRating', '圖片辨識準不準？', '', rate('ocrRating', 'ocrFailReason', '最常認錯什麼？'), 1) + box('waitRating', '第一次載入資料的速度？', '', rate('waitRating', 'waitMaxSeconds', '可以接受等多久？'), 1) + box('tierRating', '評分等級合不合理？', '', rate('tierRating', 'tierReason', '哪裡不合理？'), 1) + box('webPriorities', '最希望先改善哪三項？', '最重要的先點，最多三項', pickers('webPriorities', Q.webPriorities, 'top3'), 1),
    () => box('webPainPoint', '最常卡住或困惑的地方', '', text('webPainPoint', '例如：手機上找不到某個按鈕', 1)) + box('webSuggestion', '希望測試版增加什麼', '', text('webSuggestion', '例如：想要的功能或 GIF 效果', 1)) + box('dc', '你在 GAME ZH 的 Discord 群？', '', pickers('dcFrequency', Q.dcFrequency, 'one') + '<p class="b-mut" style="margin-top:10px">用過群裡的機器人嗎？</p>' + pickers('botAwareness', Q.botAwareness, 'one'))
      + box('teamEncouragement', '給開發團隊的一句話', '', text('teamEncouragement', '一句鼓勵或直話直說都可以', 1), 1)
      + box('communitySuggestions', '備註', '第一行由系統自動補上，讓管理員知道這份來自測試版，不能修改', `<p class="autonote">${icon('check')}<span>${esc(remark())}</span></p>${text('communitySuggestions', '還有其他想說的（選填）', 1)}`),
  ];
  /* 這一頁還缺什麼：回傳要捲到的題目與提示 */
  function missing(step) {
    const d = survey.d, low = (k, r) => d[k] && d[k] <= 2 && !String(d[r]).trim();
    const list = [
      [[!d.devices.length, 'devices', '請選至少一種裝置'], [!d.purposes.length && !d.otherPurpose.trim(), 'purposes', '請選至少一個用途']],
      [[!d.understandRating, 'understandRating', '請選一個評價'], [low('understandRating', 'understandDifficultyReason'), 'understandRating', '請補充看不懂的地方'], [!d.findRating, 'findRating', '請選一個評價'], [low('findRating', 'findDifficultyReason'), 'findRating', '請補充難找的功能'], [!d.beta.versus, 'versus', '請選和正式版的比較']],
      Q.features.flatMap(([id, name]) => [[d.usage[id] == null, 'use-' + id, `請選「${name}」的使用頻率`], [(d.usage[id] === 0 || d.usage[id] === 1) && !(d.usageReasons[id] || []).length, 'use-' + id, `請點一個沒用「${name}」的原因`]]),
      [[!d.ocrRating, 'ocrRating', '請選一個評價'], [low('ocrRating', 'ocrFailReason'), 'ocrRating', '請補充常認錯的項目'], [!d.waitRating, 'waitRating', '請選一個評價'], [low('waitRating', 'waitMaxSeconds'), 'waitRating', '請補充可以接受的等待時間'], [!d.tierRating, 'tierRating', '請選一個評價'], [low('tierRating', 'tierReason'), 'tierRating', '請補充不合理的地方'], [!d.webPriorities.length, 'webPriorities', '請選至少一項']],
      [[!d.teamEncouragement.trim(), 'teamEncouragement', '請寫一句話給開發團隊']],
    ][step];
    return list.find((x) => x[0]);
  }
  function surveyPage() {
    const en = g_lang === 'en' ? '<p class="b-mut">This survey is only available in Chinese.</p>' : '';
    const intro = `<div class="svhead"><span class="badge">${T('測試版專用', 'Beta only')}</span><div><h2>${T('測試版使用問卷', 'Beta survey')}</h2><p class="b-mut">${T('題目只問你對這個測試版（beta.html）的感受，不是正式版', 'About this beta page only, not the stable version')}</p>${en}</div></div>`;
    if (!uidOk() || !GZ.roster(GZ.uid()).length) return intro + `<div class="empty"><p>${T('要先載入 UID，而且至少有一個角色，才能填問卷領獎勵。', 'Load your UID with at least one character first.')}</p><a class="btn pri" href="#/">${T('去載入', 'Load')}</a></div>`;
    const uid = GZ.uid(), status = GZ.resource('survey|' + uid, () => GZ.surveyStatus(uid));
    if (status === undefined) return intro + `<p class="empty">${T('正在查詢你填過沒有…', 'Checking whether you filled it in…')}</p>`;
    if (!status) return intro + `<div class="empty"><p>${T('查不到填寫狀態，可能是網路或伺服器忙線。', 'Could not check your status.')}</p><button type="button" class="btn pri" data-act="sv-retry">${T('再試一次', 'Retry')}</button></div>`;
    setup(status);
    if (survey.result) return intro + thanks();
    if (status.filled && !survey.editing && !fromStable()) return intro + `<div class="panel"><h3>${T('你已經填過測試版問卷，謝謝！', 'You already filled in the beta survey. Thank you!')}</h3><p class="sub" style="margin:6px 0 14px">${T('意見有變可以修改重送，每次再送 100 積分。', 'You can edit and resend it for another 100 points.')}</p><div class="b-row"><button type="button" class="btn pri" data-act="sv-edit">${T('修改重送', 'Edit')}</button><a class="btn" href="#/awards/code">${T('看獎勵碼', 'Reward code')}</a></div></div>`;
    const first = !status.filled, s = survey.step;
    return intro + `${s ? '' : `<div class="panel svgift"><p><b>${first ? T('送出後會得到', 'You will get') : T('修改重送會得到', 'Resending gives')}</b></p><ul>${first ? `<li>${T('1000 積分，馬上可以用在「挑戰抽獎」（關掉分頁歸零）', '1000 points for the challenge, until you close the tab')}</li><li>${T('1000 點網站積分：Discord 有綁定會直接入帳，沒綁定會給你一組兌換碼', '1000 site points, credited on Discord or given as a code')}</li>` : `<li>${T('100 積分，馬上可以用在「挑戰抽獎」', '100 points for the challenge')}</li>`}</ul>${fromStable() ? `<p class="b-chip warn" style="margin-top:10px;white-space:normal">${T('你在正式版填過問卷。一個 UID 只有一份，送出後會更新成測試版的意見，原本的答案會附在裡面一起保留。', 'You filled in the stable survey before. There is one per UID, so this updates it and keeps the old answers attached.')}</p>` : ''}</div>`}
      <ol class="svsteps">${STEPS.map((x, i) => `<li${i === s ? ' aria-current="step"' : ''} class="${i < s ? 'ok' : ''}"><i>${i < s ? '✓' : i + 1}</i><span>${x}</span></li>`).join('')}</ol>
      <div class="svq">${PAGES[s]()}</div>
      <div class="b-row end svgo">${s ? `<button type="button" class="btn" data-act="sv-step" data-d="-1"${survey.busy ? ' disabled' : ''}>${T('上一頁', 'Back')}</button>` : ''}<button type="button" class="btn pri" id="sv-next" data-act="sv-step" data-d="1"${survey.busy ? ' disabled' : ''}>${survey.busy ? T('送出中…', 'Sending…') : s === STEPS.length - 1 ? T('送出問卷', 'Submit') : T('下一頁', 'Next')}</button></div>`;
  }
  function thanks() {
    const r = survey.result, code = r.code && !/^WEB-SRV-(OFFLINE|SAVED)$/.test(r.code) ? r.code : '';
    return `<div class="panel"><h2>${T('收到了，謝謝你！', 'Received. Thank you!')}</h2><p class="sub" style="margin-top:6px">${T(`已加 ${int(r.got)} 積分，目前有 ${int(purse.points)} 積分。`, `${int(r.got)} points added. You have ${int(purse.points)}.`)}</p>
      ${r.dcBound ? `<p class="b-good" style="margin-top:10px">${T('1000 點網站積分已經存進你綁定的 Discord 帳號。', '1000 site points were credited to your Discord account.')}</p>` : code ? `<p style="margin-top:14px">${T('到 Discord 用 /兌換碼 指令，領 1000 點網站積分：', 'Use this on Discord with /兌換碼 for 1000 site points:')}</p><div class="b-row" style="margin-top:8px"><code class="codebox">${esc(code)}</code><button type="button" class="btn" data-act="rw-copy" data-text="${esc(code)}">${T('複製', 'Copy')}</button><a class="btn" href="https://discord.com/invite/WWewHKwMwa" target="_blank" rel="noopener">${icon('out')}Discord</a></div>` : ''}
      <p class="autonote" style="margin-top:16px">${icon('check')}<span>${esc(r.remark)}</span></p><div class="b-row" style="margin-top:16px"><a class="btn pri" href="#/awards/challenge">${T('去挑戰抽獎', 'Go to the challenge')}</a></div></div>`;
  }
  function payload() {
    const d = structuredClone(survey.d), list = GZ.roster(survey.uid), echoes = list.reduce((n, h) => n + h.echoes.length, 0), note = remark(), mark = (s) => (String(s).trim() ? '【測試版】' + String(s).trim() : '');
    d.analysisCount = `${list.length} 隻角色 / ${echoes} 筆聲骸`; d.persona = list.length >= 10 ? '資深全角色養成玩家' : list.length >= 5 ? '進階深度玩家' : '成長中玩家';
    d.communitySuggestions = note + (d.communitySuggestions.trim() ? '\n' + d.communitySuggestions.trim() : '');
    for (const k of ['teamEncouragement', 'webPainPoint', 'webSuggestion']) d[k] = mark(d[k]);
    d.source = 'beta'; d.sourceVersion = VERSION; if (fromStable() && !d.stableAnswers) d.stableAnswers = survey.prev;
    return { note, body: { action: 'submitSurvey', token: token(), uid: survey.uid, roleCount: list.length, echoCount: echoes, answers: d, isEdit: !!survey.prev, source: 'beta', page: 'beta.html', version: VERSION, remark: note } };
  }
  async function submit() {
    if (survey.busy) return;
    survey.busy = true; GZ.hooks.refresh();
    const { note, body } = payload(), uid = survey.uid;
    try {
      let res;
      try { res = await post(body, 40e3); } catch (e) {
        /* 逾時不代表沒收到：回頭查一次，後端已經有這份就算成功，不要讓人重送 */
        const now = await GZ.surveyStatus(uid).catch(() => null), saved = now && now.filled && JSON.stringify(now.answers || '');
        if (!saved || !saved.includes(JSON.stringify(body.answers.teamEncouragement).slice(1, -1))) throw e;
        res = now;
      }
      if (!res || res.result !== 'success') throw new Error((res && (res.message || res.error)) || T('伺服器沒有回覆成功', 'The server did not confirm'));
      const got = +res.giftLottery || (body.isEdit ? 100 : 1000);
      give(got, '測試版問卷', 'Beta survey');
      GZ.write('ww_last_survey_result_' + uid, res); if (res.code) GZ.write('ww_survey_saved_code', String(res.code)); // 和正式版共用
      GZ.write('gamezh_beta_survey_' + uid, String(Date.now())); localStorage.removeItem(DRAFT);
      survey.result = { ...res, got, remark: note }; survey.prev = body.answers;
      toast(T('問卷已送出，謝謝', 'Survey sent. Thank you'), 'ok');
    } catch (e) { toast(T('沒有送出，答案都還在，請再試一次：', 'Not sent, your answers are kept: ') + e.message, 'bad'); }
    finally { survey.busy = false; GZ.hooks.refresh(); scrollTo(0, 0); }
  }
  GZ.surveyStatus = async (uid) => { const ctrl = new AbortController(), timer = setTimeout(() => ctrl.abort(), 25e3); try { const res = await (await fetch(gas() + '&action=getSurveyStatus&uid=' + encodeURIComponent(uid), { signal: ctrl.signal })).json(); if (res.result !== 'success') throw new Error(res.message || 'API error'); return res; } finally { clearTimeout(timer); } };
  const surveyActs = {
    sv: (b) => {
      const { p, v, how } = b.dataset, cur = at(p);
      if (how === 'num') { put(p, +v); if (p.startsWith('usage.') && +v > 1) put('usageReasons.' + p.slice(6), []); }
      else if (how === 'one') put(p, cur === v ? (p.startsWith('beta.') ? '' : null) : v);
      else {
        let list = Array.isArray(cur) ? [...cur] : [];
        if (list.includes(v)) list = list.filter((x) => x !== v);
        else if (how === 'top3' && v === 'w_none') list = [v];
        else { list = how === 'top3' ? list.filter((x) => x !== 'w_none') : list; if (how === 'top3' && list.length >= 3) { toast('最多選三項，先取消一項再選'); return false; } list.push(v); }
        put(p, list);
      }
      saveDraft();
    },
    'sv-chip': (b) => { const { p, v } = b.dataset, cur = String(at(p) || '').trim(); if (!cur.includes(v)) put(p, cur ? cur + '、' + v : v); saveDraft(); },
    'sv-edit': () => { survey.editing = true; survey.step = 0; },
    'sv-retry': () => { GZ.dropResource('survey|' + GZ.uid()); },
    'sv-step': (b) => {
      const d = +b.dataset.d;
      if (d > 0) { const bad = missing(survey.step); if (bad) { toast(bad[2], 'bad'); const el = $('#q-' + bad[1]); if (el) { el.classList.add('miss'); el.scrollIntoView({ block: 'center', behavior: 'smooth' }); } return false; } if (survey.step === STEPS.length - 1) { submit(); return false; } }
      survey.step += d; saveDraft(); scrollTo(0, 0);
    },
    async 'rw-copy'(b) { try { await navigator.clipboard.writeText(b.dataset.text); toast(T('已複製', 'Copied'), 'ok'); } catch (e) { toast(T('這個瀏覽器不能複製，請長按選取', 'Copying is not supported here'), 'bad'); } },
    'rw-hide': () => { GZ.write('gzbeta_survey_hide', '1'); },
  };
  addEventListener('input', (e) => { const p = e.target.dataset && e.target.dataset.sv; if (p && survey.d) { put(p, e.target.value); saveDraft(); } });
  addEventListener('submit', (e) => { if (e.target.dataset.form !== 'redeem') return; e.preventDefault(); redeem(e.target.elements.code.value); });

  /* ================= 頁面 ================= */
  const TABS = [['', '成就', 'Achievements'], ['challenge', '挑戰抽獎', 'Challenge'], ['code', '兌換碼', 'Codes'], ['survey', '測試版問卷', 'Beta survey']];
  const surveyDone = () => !!GZ.read('gamezh_beta_survey_' + GZ.uid(), 0);
  function page(tab) {
    const cur = TABS.some((t) => t[0] === tab) ? tab : '', event = Date.now() < Date.parse('2027-01-01T00:00:00+08:00');
    return `<div class="head"><h1>${T('成就與獎勵', 'Achievements and rewards')}</h1><p class="purse">${icon('coin')}<b class="num">${int(purse.points)}</b> ${T('積分', 'points')}</p></div>
      <nav class="b-tabs" style="margin:0 0 20px" aria-label="${T('獎勵分頁', 'Reward tabs')}">${TABS.map(([id, zh, en]) => `<a href="#/awards${id ? '/' + id : ''}"${id === cur ? ' aria-current="page"' : ''}>${T(zh, en)}</a>`).join('')}</nav>
      ${cur === 'challenge' ? challenge() : cur === 'code' ? codes() : cur === 'survey' ? surveyPage() : GZ.plan.awards()}
      ${event && (cur === 'challenge' || !cur) ? `<section class="gap"><a class="evt" href="lottery.html" target="_blank" rel="noopener">${icon('trophy')}<span><b>${T('HUD 抽獎活動進行中', 'HUD giveaway is on')}</b><small>${T('12/31 截止，在另一頁參加', 'Ends Dec 31, on a separate page')}</small></span>${icon('out')}</a></section>` : ''}`;
  }
  /* 首頁提醒：載入過 UID、還沒填、沒按過不再顯示的人才看得到 */
  const banner = () => (!uidOk() || surveyDone() || GZ.read('gzbeta_survey_hide', 0) ? '' : `<div class="svban"><span><b>${T('測試版好用嗎？', 'How is the beta?')}</b> ${T('填問卷送 1000 積分，可以抽月卡', 'Answer a survey for 1000 points')}</span><a class="btn pri" href="#/awards/survey">${T('去填', 'Open')}</a><button type="button" class="ib" data-act="rw-hide" aria-label="${T('不再顯示', 'Hide')}">${icon('close')}</button></div>`);
  GZ.rewards = { page, uploaded, banner, surveyDone, best: () => chalLog().reduce((n, x) => Math.max(n, +x.pct || 0), 0), acts: { ...chalActs, ...surveyActs } };
})();

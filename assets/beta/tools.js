/* 工具：錯誤回報、詞條模擬、DPS 循環、編隊、分享圖 */
(function () {
  'use strict';
  const { T, rank, ui } = GZ;
  const { esc, $, icon, fmt, int, roleName, stat, mainStat, statKey, statVal, avatar, splitCost, grade, grades, isWw, totalNum, totalText, echoText, goalText, evaluate, echoPct, tier, tiersOf, toast, dialog, confirmBox } = ui;
  const loadScript = (src) => new Promise((resolve, reject) => { const s = document.createElement('script'); s.src = src; s.onload = resolve; s.onerror = () => { s.remove(); reject(new Error(T('程式載入失敗，請檢查網路', 'Script failed to load'))); }; document.head.append(s); });
  const opt = (v, cur, label = v) => `<option value="${esc(v)}"${String(v) === String(cur) ? ' selected' : ''}>${esc(label)}</option>`;

  /* ================= 錯誤回報 ================= */
  const KINDS = [['OCR辨識', '圖片辨識錯誤', 'Image recognition', 0xff4d4d], ['數值與UID', '分數或 UID 不對', 'Score or UID', 0xffa500], ['UI顯示', '畫面顯示問題', 'Display', 0x61afef], ['功能建議', '功能建議', 'Suggestion', 0xe5c07b], ['其他', '其他', 'Other', 0x98c379]];
  const draft = { kind: '', text: '' };
  function feedback(item, errors) {
    let shot = null, shotUrl = '', el = null;
    const uid = String((item && item.global.uid) || GZ.uid() || '');
    const setShot = (blob) => {
      if (!el || !el.isConnected) return;
      shot = blob; if (shotUrl) URL.revokeObjectURL(shotUrl);
      shotUrl = blob ? URL.createObjectURL(blob) : '';
      $('#fb-shot', el).innerHTML = blob ? `<img src="${shotUrl}" alt="${T('要附上的截圖', 'Attached screenshot')}"><button type="button" class="btn" data-fb="drop">${T('不附圖', 'Remove')}</button>` : `<p class="b-mut">${T('沒有附圖', 'No image attached')}</p>`;
    };
    async function capture() {
      try {
        if (!window.html2canvas) await loadScript('https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js');
        const canvas = await html2canvas(document.body, { useCORS: true, scale: 1, logging: false, x: scrollX, y: scrollY, width: innerWidth, height: innerHeight, ignoreElements: (n) => n.tagName === 'DIALOG' || n.id === 'toasts' });
        canvas.toBlob(setShot, 'image/jpeg', .85);
      } catch (e) { setShot(null); }
    }
    const box = dialog(T('回報問題或建議', 'Report a problem or idea'), `<form id="fb-form"><fieldset class="kinds"><legend>${T('哪一類？', 'What is it about?')}</legend>${KINDS.map(([v, zh, en]) => `<label><input type="radio" name="kind" value="${v}"${draft.kind === v ? ' checked' : ''}><span>${T(zh, en)}</span></label>`).join('')}</fieldset>
      <label class="fld"><span>${T('發生什麼事？', 'What happened?')}</span><textarea class="in" id="fb-text" maxlength="900" placeholder="${T('例如：緋雪第 3 顆的暴擊讀成 75%，應該是 7.5%', 'For example: the third echo shows 75% crit, it should be 7.5%')}">${esc(draft.text)}</textarea></label>
      <div class="fld"><span>${T('截圖', 'Screenshot')}</span><div id="fb-shot" class="shot"><p class="b-mut">${T('正在擷取目前畫面…', 'Capturing the page…')}</p></div><button type="button" class="btn" data-fb="pick">${T('改用自己的圖片', 'Use my own image')}</button></div>
      <p class="b-mut">${T('會一起送出：', 'Also sent: ')}${uid ? `UID ${esc(uid)}、` : ''}${item ? `${T('角色', 'character')} ${esc(roleName(item.global.role))}、` : ''}${T('目前網址、視窗大小和最近的程式錯誤，直接送到開發者的 Discord。', 'page address, window size and recent errors, to the developer’s Discord.')}</p>
      <div class="b-row end"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button class="btn pri" id="fb-send">${T('送出回報', 'Send')}</button></div></form>`, { onOpen: (x) => { el = x; } });
    capture();
    el.addEventListener('input', () => { draft.text = $('#fb-text', el).value; const k = $('input[name=kind]:checked', el); if (k) draft.kind = k.value; });
    el.addEventListener('paste', (e) => { const f = [...e.clipboardData.files].find((x) => x.type.startsWith('image/')); if (f) setShot(f); });
    el.addEventListener('click', (e) => {
      const b = e.target.closest('[data-fb]');
      if (!b) return;
      if (b.dataset.fb === 'drop') return setShot(null);
      const f = document.createElement('input'); f.type = 'file'; f.accept = 'image/*';
      f.onchange = () => { const file = f.files[0]; if (file) { if (file.size > 8e6) toast(T('圖片要小於 8 MB', 'Image must be under 8 MB'), 'bad'); else setShot(file); } };
      f.click();
    });
    $('#fb-form', el).addEventListener('submit', async (e) => {
      e.preventDefault();
      const kind = KINDS.find((k) => k[0] === draft.kind), text = draft.text.trim(), last = +localStorage.getItem('last_feedback_ts') || 0;
      if (!kind) { toast(T('請先選一個分類', 'Choose a category first'), 'bad'); return $('input[name=kind]', el).focus(); }
      if (text.length < 5) { toast(T('請至少寫 5 個字，才看得懂問題', 'Please write at least 5 characters'), 'bad'); return $('#fb-text', el).focus(); }
      if (Date.now() - last < 60e3) return toast(T(`請等 ${Math.ceil((60e3 - Date.now() + last) / 1000)} 秒再送下一則`, 'Please wait a minute before sending another'), 'bad');
      const send = $('#fb-send', el);
      send.disabled = true; send.textContent = T('送出中…', 'Sending…');
      const field = (name, value, inline) => ({ name, value: String(value || '-').slice(0, 1024), inline: !!inline });
      const raw = kind[0] === 'OCR辨識' && item ? item.echoes.map((x) => [x.rawMain1, x.rawMain2, x.rawSubs].filter(Boolean).join(' / ')).join('\n').trim() : '';
      const fields = [field('🌐 網頁來源 (Page URL)', location.href), field('👤 玩家 UID', uid || '未登入 (Guest)', true), field('🎭 當前角色', item ? item.global.role : '未選擇', true), field('🕙 回報時間', new Date().toLocaleString(), true), field('🏷️ 回報分類', kind[0], true), field('🔗 聲骸圖片網址', (item && item.url) || 'N/A'), field('📝 問題描述', text)];
      if (raw) fields.push(field('OCR 原始文字', raw));
      if (errors.length) fields.push(field('程式錯誤', errors.slice(-5).join('\n')));
      const data = new FormData();
      data.append('payload_json', JSON.stringify({ allowed_mentions: { parse: [] }, embeds: [{ title: `💎 用戶回饋 [${kind[0]}]`, color: kind[3], fields, footer: { text: `新版測試頁 | 螢幕: ${screen.width}x${screen.height} | 視窗: ${innerWidth}x${innerHeight} | DPR: ${(devicePixelRatio || 1).toFixed(2)}` } }] }));
      if (shot) data.append('file', shot, shot.type === 'image/png' ? 'screenshot.png' : 'screenshot.jpg');
      try {
        const res = await fetch(String.fromCharCode(...FEEDBACK_CODES.flat()), { method: 'POST', body: data });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        localStorage.setItem('last_feedback_ts', String(Date.now())); draft.kind = draft.text = '';
        el.close('sent'); toast(T('回報已送出，謝謝', 'Report sent. Thank you'), 'ok');
      } catch (err) { send.disabled = false; send.textContent = T('再送一次', 'Try again'); toast(T('沒有送出，內容還在，請再試一次：', 'Not sent, your text is kept: ') + err.message, 'bad'); }
    });
    box.then(() => { if (shotUrl) URL.revokeObjectURL(shotUrl); });
  }

  /* ================= 詞條模擬 ================= */
  const sim = { role: '', subs: [], goal: 0, rolls: 0, cost: '4' };
  const POOL = IMITATE_MONICK.map((m) => ({ key: m.property, vals: tiersOf(m.property) }));
  function draw(subs) {
    const left = POOL.filter((p) => !subs.some((s) => s.key === p.key)), p = left[Math.floor(Math.random() * left.length)];
    return { key: p.key, val: p.vals[Math.floor(Math.random() * p.vals.length)] };
  }
  /* WWUID 會計入主詞條，模擬時用這個 COST 的最佳主詞條 */
  const simScorer = () => { const s = ui.scorer(sim.role, 0, '', 0); return { ...s, main1: s.calc ? s.calc.best[sim.cost].replace('屬性', s.calc.el) : '' }; };
  const simRun = (subs, s) => s.run({ cost: sim.cost, main1: s.main1, subs: subs.map((x) => ({ name: x.key.replace('百分比', ''), val: x.val, valid: true })) });
  const simScore = (subs, s) => (subs.length || isWw() ? echoPct(simRun(subs, s)) : 0);
  const resetSim = () => { sim.subs = []; sim.rolls = 0; sim.goal = 0; };
  function outlook(weights) {
    const n = 3000; let hit = 0, sum = 0;
    for (let i = 0; i < n; i++) { const subs = [...sim.subs]; while (subs.length < 5) subs.push(draw(subs)); const s = simScore(subs, weights); sum += s; if (s >= sim.goal) hit++; }
    return { chance: hit / n, mean: sum / n };
  }
  function simulator() {
    const roles = [...new Set([...GZ.roster(GZ.uid()).map((h) => h.global.role), ...ui.roleList()])].filter(ui.canScore);
    if (!ui.canScore(sim.role)) sim.role = roles[0];
    if (!sim.goal) sim.goal = grades()[2][0];
    const s = simScorer(), w = s.weights, full = sim.subs.length === 5, now = simScore(sim.subs, s), o = outlook(s), g = grade(now);
    const advice = !sim.subs.length ? T('還沒開詞條，按「開下一條」開始。', 'No substats yet. Press “Reveal next” to start.') : full ? (now >= sim.goal ? T('達標了，可以留。', 'Reached the goal. Keep it.') : T('沒達標，換下一顆。', 'Missed the goal. Try another.')) : o.chance >= .25 ? T('機會不錯，繼續開。', 'Good odds. Keep going.') : o.chance >= .08 ? T('機會偏低，材料夠再開。', 'Low odds. Continue only if you have materials.') : T('機會很小，建議停在這裡。', 'Very unlikely. Stop here.');
    return `<div class="head"><div><h1>${T('詞條模擬', 'Substat simulator')}</h1><p class="b-mut">${T('假設 13 種詞條和每個檔位的機率都相同；遊戲沒有公布的部分以此估算。', 'Assumes every substat and every roll tier is equally likely.')}</p></div></div>
      <div class="filters"><select id="sim-role" aria-label="${T('角色', 'Character')}">${roles.map((r) => opt(r, sim.role, roleName(r))).join('')}</select><select id="sim-goal" aria-label="${T('目標', 'Goal')}">${grades().slice(0, -1).map((x) => opt(x[0], sim.goal, T(`目標 ${isWw() ? x[1] + ' ' : ''}${x[2]}（${goalText(x[0])}）`, `Goal ${x[1]} (${goalText(x[0])})`))).join('')}</select>${isWw() ? `<select id="sim-cost" aria-label="Cost">${['4', '3', '1'].map((c) => opt(c, sim.cost, `${c}C ${stat(s.main1 && c === sim.cost ? ui.scorer(sim.role).calc.best[c] : '') || ''}`.trim())).join('')}</select>` : ''}</div>
      <div class="two" style="margin-top:0"><section class="panel"><ul class="slots">${Array.from({ length: 5 }, (_, i) => { const s = sim.subs[i]; return s ? `<li class="${w[s.key] > 0 ? '' : 'dead'}"><span>${esc(stat(s.key))}</span><b>${s.val}</b>${ui.pips(tier(s.key, s.val), w[s.key] > 0)}</li>` : `<li class="blank">${T(`第 ${i + 1} 條`, `Slot ${i + 1}`)}</li>`; }).join('')}</ul>
        <div class="b-row" style="margin-top:16px"><button type="button" class="btn pri" id="sim-roll" data-act="sim-roll">${full ? T('換一顆新的', 'New echo') : T('開下一條', 'Reveal next')}</button><button type="button" class="btn" data-act="sim-goal">${T('一直開到達標', 'Roll until goal')}</button><button type="button" class="btn" data-act="sim-reset">${T('清空', 'Clear')}</button></div></section>
      <section><p class="b-mut">${T('目前分數', 'Score now')}</p><p class="total"><span class="big num">${isWw() ? `${fmt(now / 2, 2)}<small> / 50</small>` : `${fmt(now)}<small>%</small>`}</span> <span class="badge ${g.cls}">${g.letter}</span></p><h2 style="margin-top:12px" role="status">${advice}</h2>
        <dl class="facts" style="margin-top:14px"><div><dt>${T('開滿達標的機率', 'Chance to reach goal')}</dt><dd>${full ? (now >= sim.goal ? '100' : '0') : fmt(o.chance * 100)}<small>%</small></dd></div><div><dt>${T('開滿的平均分數', 'Average when full')}</dt><dd>${isWw() ? fmt(o.mean / 2, 2) : `${fmt(o.mean)}<small>%</small>`}</dd></div></dl>${sim.rolls ? `<p class="sub" style="margin-top:12px">${T(`這次開了 ${int(sim.rolls)} 顆才達標`, `It took ${int(sim.rolls)} echoes`)}</p>` : ''}</section></div>`;
  }
  const simActs = {
    'sim-roll': () => { sim.rolls = 0; if (sim.subs.length === 5) sim.subs = []; else sim.subs.push(draw(sim.subs)); },
    'sim-reset': () => { sim.subs = []; sim.rolls = 0; },
    'sim-goal': () => { const w = simScorer(); sim.rolls = 0; do { sim.rolls++; sim.subs = []; while (sim.subs.length < 5) sim.subs.push(draw(sim.subs)); } while (simScore(sim.subs, w) < sim.goal && sim.rolls < 50000); if (sim.rolls >= 50000) toast(T('開了 5 萬顆還沒達標，先停在這裡', 'Stopped after 50,000 echoes')); },
  };

  /* ================= DPS 循環 =================
     資料與招式沿用正式版的資料庫。修正兩處：3C 屬性主詞條要算進屬性加成；聲骸技能加成只算一次。另外補上「加深」乘區。 */
  let db = null, dbJob = null;
  const loadDb = () => dbJob || (dbJob = fetch(DPS_API_URL).then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => (db = d)).catch((e) => { dbJob = null; throw e; }));
  const DPS_KEY = 'gzbeta_dps', dpsSet = Object.assign({ enemy: 90, resist: 10, time: 25, mates: [{}, {}], active: '' }, GZ.read(DPS_KEY, {}));
  const ALIAS = { 珂萊塔: '柯萊塔', 凌陽: '陵陽', 丹瑾: '丹僅', '漂泊者·衍射': '光主', '漂泊者·湮滅': '暗主', '漂泊者·氣動': '風主', 漂泊者光: '光主', 漂泊者暗: '暗主', 漂泊者風: '風主' };
  const ELEMENT = { Glacio: '冷凝', Fusion: '熱熔', Electro: '導電', Aero: '氣動', Spectro: '衍射', Havoc: '湮滅' };
  const near = (list, key, name) => { const n = String(name || '').trim(); if (!n) return null; const exact = list.find((r) => String(r[key]).trim() === n); if (exact) return exact; let best = null, low = 2; for (const r of list) { const d = levenshtein(String(r[key]).trim(), n); if (d < low && n.length >= 3) { low = d; best = r; } } return best; };
  const TYPES = ['普攻', '重擊', '技能', '解放', '聲骸', '協同'];
  const BASIC = [['普通攻擊', '普攻', 3, 5], ['重擊', '重擊', 4, 1], ['共鳴技能', '技能', 5, 2], ['共鳴解放', '解放', 8, 1], ['聲骸技能', '聲骸', 3.8, 2]].map(([name, type, mult, hits]) => ({ name, type, mult, hits }));
  const rotKey = (role) => 'dps_custom_rotation_' + role;
  function rotation(role) { const own = GZ.read(rotKey(role), null); return Array.isArray(own) && own.length ? { list: own, from: 'own' } : DPS_ROTATIONS[role] ? { list: DPS_ROTATIONS[role], from: 'preset' } : { list: BASIC, from: 'basic' }; }
  function computeDps(item) {
    const g = item.global, logs = {}, log = (key, val, src, isTeam = false) => { if (val) (logs[key] = logs[key] || []).push({ val, src, isTeam }); };
    const role = near(db.roles, '角色', ALIAS[g.role] || g.role), weapon = near(db.weapons, '武器名稱', g.weapon), sheet = getCharacterBaseStats(g.role), el = (role && role['屬性']) || ELEMENT[sheet.element] || sheet.element;
    const base = role ? { hp: dps_parseNum(role['生命值']), atk: dps_parseNum(role['攻擊值']), def: dps_parseNum(role['防禦值']) } : sheet;
    for (const k of ['hp', 'atk', 'def']) log(k + '_base', base[k], T('角色基礎', 'Character base'));
    if (role) dps_processStats({ ...role, 生命值: '', 攻擊值: '', 防禦值: '' }, T('角色天賦', 'Character passives'), log, false);
    const zh = weapon ? null : getWeaponStats(g.weapon);
    if (weapon) { log('atk_base', dps_parseNum(weapon['攻擊值']), T('武器基礎', 'Weapon base')); dps_processStats({ ...weapon, 攻擊值: '', 階層: '', 武器類型: '' }, T('武器效果', 'Weapon effect'), log, false); }
    else if (zh.atk) { log('atk_base', zh.atk, T('武器基礎', 'Weapon base')); log({ 攻擊: 'atk_pct', 生命: 'hp_pct', 防禦: 'def_pct', 暴擊: '暴擊率' }[zh.subStat] || zh.subStat, zh.subVal * 100, T('武器副屬性', 'Weapon stat')); }
    const sets = {};
    for (const e of item.echoes) {
      const c = splitCost(e), name = e.main1 || '', elem = /^(..)傷害加成$/.exec(name), row = db.echoMain.find((r) => r.COST === c.cost + 'C' && (elem ? r['聲骸主詞條'] === '屬性' : r['聲骸主詞條'] === (name === '暴擊' ? '暴擊率' : name.replace('百分比', ''))));
      if (c.set) sets[c.set] = (sets[c.set] || 0) + 1;
      if (row) { dps_processStats({ ...row, 輔助欄: '', 屬性加成: '' }, T(`${c.cost}C 主詞條`, `${c.cost}C main stat`), log, false); if (elem) log(elem[1] + '加成', dps_parseNum(row['屬性加成']), T(`${c.cost}C 主詞條`, `${c.cost}C main stat`)); }
    }
    const MAP = { 攻擊: 'atk_flat', 攻擊百分比: 'atk_pct', 生命: 'hp_flat', 生命百分比: 'hp_pct', 防禦: 'def_flat', 防禦百分比: 'def_pct', 暴擊: '暴擊率', 普攻傷害加成: '普攻加成', 重擊傷害加成: '重擊加成', 共鳴技能傷害加成: '技能加成', 共鳴解放傷害加成: '解放加成' };
    for (const [k, v] of Object.entries(GZ.subTotals(item.echoes))) log(MAP[k] || k, v, T('副詞條', 'Substats'));
    const major = Object.keys(sets).sort((a, b) => sets[b] - sets[a])[0], suit = major && sets[major] >= 5 ? near(db.suits, '套裝名稱', major) : null;
    if (suit) dps_processStats({ ...suit, S: '' }, T('五件套', '5-piece set'), log, false);
    const active = near(db.echoes, '聲骸名稱', dpsSet.active); if (active) dps_processStats({ ...active, 聲骸類型: '' }, T('首位聲骸', 'Main echo'), log, false);
    dpsSet.mates.forEach((m, i) => { for (const [f, list, key] of MATE) { const r = m[f] && db[list].find((x) => x[key] === m[f]); if (r) dps_processStats({ ...r, 套裝類型: '', 聲骸類型: '', 武器類型: '', 階層: '' }, T(`隊友 ${i + 1}：${m[f]}`, `Teammate ${i + 1}: ${m[f]}`), log, true); } });
    const all = (k) => dps_sum(logs[k], null), total = (s) => all(s + '_base') * (1 + all(s + '_pct') / 100) + all(s + '_flat');
    const atk = total('atk'), hp = total('hp'), def = total('def'), cr = Math.min(100, 5 + all('暴擊率')), cd = 150 + all('暴擊傷害');
    const scale = ['桃祈', '淵武'].includes(g.role) ? ['防禦', def] : ['守岸人', '卡提希婭'].includes(g.role) ? ['生命', hp] : ['攻擊', atk];
    const me = 8 * 90 + 800, foe = (8 * dpsSet.enemy + 800) * (1 - Math.min(100, all('無視防禦')) / 100) * (1 - Math.min(100, all('減少防禦')) / 100), defMul = me / (me + foe);
    const res = (dpsSet.resist - all(el + '抗性')) / 100, resMul = res >= 0 ? 1 - res : 1 - res / 2, deep = 1 + (all(el + '加深') + all('綜合加深')) / 100;
    const rot = rotation(g.role), critMul = 1 + (cr / 100) * (cd / 100 - 1);
    const moves = rot.list.map((s) => { const v = ['技能', '解放'].includes(s.type) || scale[0] !== '攻擊' ? scale[1] : atk, bonus = all(el + '加成') + all(s.type + '加成') + all('綜合加成') + all('目標增傷'); return { ...s, dmg: v * s.mult * (1 + bonus / 100) * deep * defMul * resMul * critMul, bonus }; });
    const sum = moves.reduce((n, m) => n + m.dmg, 0);
    return { logs, el, moves, sum, dps: sum / dpsSet.time, atk, hp, def, cr, cd, er: 100 + all('共鳴效率'), elem: all(el + '加成') + all('綜合加成'), rot: rot.from, known: { role: !!role, weapon: !!weapon || !!(zh && zh.atk), suit: !!suit || !major || sets[major] < 5 }, scale: scale[0] };
  }
  const MATE = [['role', 'supRoles', '角色', '角色', 'Character'], ['weapon', 'supWeapons', '武器名稱', '武器', 'Weapon'], ['suit', 'supSuits', '套裝名稱', '套裝', 'Set'], ['echo', 'supEchoes', '聲骸名稱', '聲骸', 'Echo']];
  function dps(item) {
    if (!db) { const s = GZ.resource('dpsdb', loadDb); return `<p class="empty">${s === null ? `${T('DPS 資料載入失敗', 'Could not load DPS data')}<br><button type="button" class="btn" data-act="dps-retry">${T('再試一次', 'Retry')}</button>` : T('正在載入 DPS 資料…', 'Loading DPS data…')}</p>`; }
    const r = computeDps(item), top = Math.max(...r.moves.map((m) => m.dmg), 1), solo = dpsSet.mates.some((m) => Object.values(m).some(Boolean)) ? (() => { const keep = dpsSet.mates; dpsSet.mates = []; const x = computeDps(item).dps; dpsSet.mates = keep; return x; })() : 0;
    const miss = [!r.known.weapon && T('武器', 'weapon'), !r.known.suit && T('套裝效果', 'set effect')].filter(Boolean);
    const num = (id, label, v, min, max) => `<label class="fld"><span>${label}</span><input class="in" type="number" id="${id}" value="${v}" min="${min}" max="${max}"></label>`;
    return `<div class="two" style="margin-top:0"><section><div class="panel"><p class="b-mut">${T(`平均每秒傷害（${dpsSet.time} 秒循環）`, `Average DPS over ${dpsSet.time}s`)}</p><p class="big num dpsn">${int(r.dps)}</p><p class="sub">${T('一輪總傷害', 'Rotation total')} <b>${int(r.sum)}</b>${solo ? `　${T('隊友讓你多打', 'Teammates add')} <b class="b-good">+${fmt((r.dps / solo - 1) * 100)}%</b>` : ''}</p></div>
      <div class="head gap"><h2>${T('各招傷害', 'Damage by move')}</h2><button type="button" class="btn" data-act="dps-rot">${icon('edit')}${T('編輯招式', 'Edit moves')}</button></div>
      <div class="use">${r.moves.map((m) => `<div class="mine" data-tip="${T('倍率', 'Multiplier')} ${Math.round(m.mult * 100)}%　${T('增傷', 'Bonus')} ${fmt(m.bonus)}%" style="grid-template-columns:minmax(0,1fr) auto"><span>${esc(g_lang === 'en' ? m.name : m.name.replace(/\s*\([A-Za-z][^)]*\)/, ''))} <span class="b-mut">${esc(m.type)}</span></span><span class="num">${int(m.dmg)}　${Math.round((m.dmg / (r.sum || 1)) * 100)}%</span><span class="b-bar"><i style="width:${(m.dmg / top) * 100}%"></i></span></div>`).join('')}</div>
      <p class="b-mut" style="margin-top:12px">${r.rot === 'own' ? T('使用你自訂的招式倍率。', 'Using your own multipliers.') : r.rot === 'preset' ? T('招式倍率是預設的概估值，可以自己改。', 'Multipliers are rough presets; edit them as needed.') : T('這個角色沒有預設招式，先用通用倍率，數字只適合拿來比較配裝。', 'No preset for this character. Generic multipliers are used, so compare builds only.')}${miss.length ? T(`　資料庫沒有你的${miss.join('、')}，這部分沒有算進去。`, ` Not in the database and not counted: ${miss.join(', ')}.`) : ''}${T('　要看實際招式傷害請用「傷害」分頁。', ' For real skill damage use the Damage tab.')}</p></section>
    <section><h2>${T('面板（含隊友）', 'Stats with teammates')}</h2><dl class="facts" style="margin:12px 0 24px">${[[T('攻擊', 'ATK'), int(r.atk), 'atk'], [T('生命', 'HP'), int(r.hp), 'hp'], [T('暴擊', 'Crit rate'), fmt(r.cr) + '%', '暴擊率'], [T('暴擊傷害', 'Crit damage'), fmt(r.cd) + '%', '暴擊傷害'], [T('共鳴效率', 'Energy Regen'), fmt(r.er) + '%', '共鳴效率'], [T(`${r.el}＋綜合加成`, 'Element bonus'), fmt(r.elem) + '%', r.el + '加成']].map(([a, b, k]) => `<div><dt>${a}</dt><dd>${b}</dd><button type="button" class="lnk" data-act="dps-src" data-key="${k}">${T('來源', 'Sources')}</button></div>`).join('')}</dl>
      <h2>${T('隊友增益', 'Teammate buffs')}</h2>${dpsSet.mates.map((m, i) => `<div class="mate"><h3>${T(`隊友 ${i + 1}`, `Teammate ${i + 1}`)}</h3>${MATE.map(([f, list, key, zh, en]) => `<select data-mate="${i}" data-f="${f}" id="mate-${i}-${f}" aria-label="${T(`隊友 ${i + 1} ${zh}`, `Teammate ${i + 1} ${en}`)}">${opt('', m[f] || '', T(zh, en))}${db[list].filter((x) => x[key] !== '無').map((x) => opt(x[key], m[f] || '')).join('')}</select>`).join('')}</div>`).join('')}
      <h2 style="margin-top:24px">${T('戰鬥條件', 'Fight settings')}</h2><div class="mate">${num('dps-enemy', T('敵人等級', 'Enemy level'), dpsSet.enemy, 1, 120)}${num('dps-resist', T('敵人抗性 %', 'Enemy RES %'), dpsSet.resist, -100, 100)}${num('dps-time', T('循環秒數', 'Rotation (s)'), dpsSet.time, 1, 180)}<label class="fld"><span>${T('首位聲骸效果', 'Main echo effect')}</span><select id="dps-active">${db.echoes.map((x) => opt(x['聲骸名稱'] === '無' ? '' : x['聲骸名稱'], dpsSet.active, x['聲骸名稱'])).join('')}</select></label></div></section></div>`;
  }
  function dpsSources(item, key) {
    const { logs } = computeDps(item), rows = Object.entries(logs).filter(([k]) => k === key || k.startsWith(key + '_') || (/加成$/.test(key) && k === '綜合加成')).flatMap(([k, l]) => l.map((x) => [x.src, /_(base|flat)$/.test(k) ? int(x.val) : fmt(x.val) + '%']));
    if (key === '暴擊率') rows.unshift([T('基礎', 'Base'), '5%']); if (key === '暴擊傷害') rows.unshift([T('基礎', 'Base'), '150%']); if (key === '共鳴效率') rows.unshift([T('基礎', 'Base'), '100%']);
    dialog(T('數值來源', 'Where it comes from'), `<table><tbody>${rows.map(([a, b]) => `<tr><td>${esc(a)}</td><td class="rt">${b}</td></tr>`).join('') || `<tr><td>${T('沒有加成', 'No bonus')}</td></tr>`}</tbody></table>`, { cls: 'small' });
  }
  function dpsEdit(item) {
    const role = item.global.role; let list = JSON.parse(JSON.stringify(rotation(role).list)), el = null;
    const draw2 = () => { $('#rot', el).innerHTML = `${list.map((m, i) => `<div class="rotl"><input class="in" data-r="${i}" data-f="name" value="${esc(m.name)}" aria-label="${T('招式名稱', 'Move')}"><select data-r="${i}" data-f="type" aria-label="${T('類型', 'Type')}">${TYPES.map((t) => opt(t, m.type)).join('')}</select><label class="pctin"><input class="in" type="number" min="0" step="1" data-r="${i}" data-f="mult" value="${Math.round(m.mult * 100)}" aria-label="${T('總倍率 %', 'Total multiplier %')}">%</label><button type="button" class="ib" data-del="${i}" aria-label="${T('刪除這招', 'Delete move')}">${icon('trash')}</button></div>`).join('')}<button type="button" class="btn" data-add>${T('新增一招', 'Add a move')}</button><div class="b-row end" style="margin-top:18px"><button type="button" class="btn" data-reset>${T('還原預設', 'Restore preset')}</button><button type="button" class="btn pri" data-save>${T('儲存', 'Save')}</button></div>`; };
    dialog(T(`${role}的招式`, `${roleName(role)} moves`), `<p class="b-mut" style="margin-bottom:12px">${T('倍率填整個循環內這招的總和。', 'Enter the total multiplier over the whole rotation.')}</p><div id="rot"></div>`, { onOpen: (x) => { el = x; draw2(); } });
    el.addEventListener('input', (e) => { const d = e.target.dataset; if (d.r) list[d.r][d.f] = d.f === 'mult' ? Math.max(0, +e.target.value || 0) / 100 : e.target.value; });
    el.addEventListener('click', (e) => {
      const d = e.target.closest('button') ? e.target.closest('button').dataset : {};
      if ('del' in d) { list.splice(+d.del, 1); draw2(); } else if ('add' in d) { list.push({ name: '', type: '技能', mult: 1, hits: 1 }); draw2(); } else if ('reset' in d) { localStorage.removeItem(rotKey(role)); el.close('ok'); GZ.hooks.refresh(); } else if ('save' in d) { if (!list.length || list.some((m) => !m.name.trim())) return toast(T('每一招都要有名稱', 'Every move needs a name'), 'bad'); GZ.write(rotKey(role), list); el.close('ok'); GZ.hooks.refresh(); }
    });
  }

  /* ================= 編隊：和正式版的矩陣編隊共用同一份專案資料 ================= */
  const projKey = () => 'ww_matrix_projects_v2_' + (GZ.uid() || 'local_user');
  const isEmpty = (p) => !p.teams.some((t) => Array.isArray(t) && t.some(Boolean));
  function book() {
    const s = GZ.read(projKey(), null), now = new Date().toISOString();
    const st = s && s.projects && Object.keys(s.projects).length ? s : { activeId: 'proj_default', projects: { proj_default: { id: 'proj_default', name: T('我的編隊', 'My teams'), seasonId: '', createdAt: now, updatedAt: '1970-01-01T00:00:00.000Z', teams: [[null, null, null], [null, null, null], [null, null, null]], manualScores: [], teamNotes: [], roles: [] } }, syncStatus: 'synced', syncTimer: null };
    if (!st.projects[st.activeId]) st.activeId = Object.keys(st.projects)[0];
    const p = st.projects[st.activeId]; p.roles = Array.isArray(p.roles) ? p.roles : []; p.teams = Array.isArray(p.teams) ? p.teams : [];
    let next = p.roles.reduce((n, r) => Math.max(n, +String(r.id).replace(/\D/g, '') || 0), 0) + 1;
    const own = new Map(GZ.roster(GZ.uid()).map((h) => [h.global.role, h]));
    for (const [role, h] of own) { const ev = ui.evaluateZh(h), hit = p.roles.find((r) => r.role === role), v = { score: Math.round(ev.pct * 10) / 10, chainCount: ev.chain }; if (hit) Object.assign(hit, v); else p.roles.push({ id: 'r' + next++, role, type: grad_getRoleType(role), custom: false, ...v }); }
    for (const role of g_weightNames) if (!p.roles.some((r) => r.role === role)) p.roles.push({ id: 'r' + next++, role, score: 0, type: grad_getRoleType(role), custom: true });
    const roleOf = (slot) => (slot ? p.roles.find((r) => r.id === (slot.id || slot)) || p.roles.find((r) => r.role === (slot.role || slot)) || null : null);
    return { st, p, own, roleOf };
  }
  /* 存檔一律用 GAME ZH 分數（和正式版共用），畫面照目前的評分標準顯示 */
  const pctOf = (own, r) => (own.has(r.role) ? evaluate(own.get(r.role)).pct : isWw() ? 0 : r.score || 0);
  const keep = ({ st, p }) => { p.updatedAt = new Date().toISOString(); st.syncStatus = 'pending'; if (!GZ.write(projKey(), st)) toast(T('瀏覽器儲存空間已滿', 'Browser storage is full'), 'bad'); };
  const TYPE = { dps: ['主輸出', 'Main DPS'], sub: ['副輸出／輔助', 'Sub / support'], healer: ['治療', 'Healer'] };
  const maxUse = (r) => (r.type === 'healer' || grad_isDoubleHealer(r.role) ? 2 : 1);
  async function offline(action, query, body) {
    const url = getOfflineApiUrl(), full = body ? url : url + (url.includes('?') ? '&' : '?') + new URLSearchParams({ action, ...query });
    const json = await (await fetch(full, body ? { method: 'POST', body: JSON.stringify({ action, ...body }) } : undefined)).json();
    if (json.result !== 'success') throw new Error(json.error || json.message || 'API error');
    return json.data;
  }
  const names = (s) => String(s || '').split(/[,，、]/).map((x) => x.trim()).filter(Boolean);
  function teams() {
    const b = book(), { st, p, own, roleOf } = b, seasons = GZ.resource('seasons', () => offline('matrixGetSeasons', {}).then((d) => { GZ.write('ww_matrix_seasons_cache', d); return d; }).catch(() => GZ.read('ww_matrix_seasons_cache', []))) || GZ.read('ww_matrix_seasons_cache', []) || [];
    const season = seasons.find((s) => s.seasonId === p.seasonId), hot = season ? new Set([...names(season.buff2Roles), ...names(season.buff3Roles), ...names(season.buff4Roles)]) : new Set();
    const used = {}; p.teams.flat().forEach((s) => { const r = roleOf(s); if (r) used[r.id] = (used[r.id] || 0) + 1; });
    const slot = (s, t, i) => { const r = roleOf(s); return r ? `<button type="button" class="slot" data-act="team-pick" data-t="${t}" data-i="${i}">${avatar(r.role)}<span><b>${esc(roleName(r.role))}</b><small>${pctOf(own, r) ? totalText(pctOf(own, r)) : T('還沒有紀錄', 'No record')}${hot.has(r.role) ? `　<em>${T('賽季加成', 'Season buff')}</em>` : ''}</small></span></button>` : `<button type="button" class="slot none2" data-act="team-pick" data-t="${t}" data-i="${i}">${T('選角色', 'Add')}</button>`; };
    const over = p.roles.filter((r) => used[r.id] > maxUse(r));
    return `<div class="head"><div><h1>${T('編隊', 'Teams')}</h1><p class="b-mut">${T('和正式版的矩陣編隊共用同一份資料。治療角色可以上兩隊，其他角色一隊。', 'Shares its plans with the stable version. Healers can join two teams, others one.')}</p></div></div>
      <div class="filters"><select id="tm-plan" aria-label="${T('計畫', 'Plan')}">${Object.values(st.projects).map((x) => opt(x.id, st.activeId, x.name)).join('')}</select><select id="tm-season" aria-label="${T('賽季', 'Season')}">${opt('', p.seasonId || '', T('不指定賽季', 'No season'))}${p.seasonId && !season ? opt(p.seasonId, p.seasonId) : ''}${seasons.map((s) => opt(s.seasonId, p.seasonId, `${s.seasonId} ${s.theme || ''}`)).join('')}</select>
        <button type="button" class="btn" data-act="team-new">${T('新計畫', 'New plan')}</button><button type="button" class="btn" data-act="team-rename">${T('改名', 'Rename')}</button><button type="button" class="btn" data-act="team-drop">${T('刪除計畫', 'Delete plan')}</button></div>
      ${season ? `<p class="sub" style="margin-bottom:14px">${esc(season.seasonDate || '')}${season.resistance ? `　${T('敵方抗性', 'Enemy RES')}：${esc(season.resistance)}` : ''}${hot.size ? `　${T('加成角色', 'Buffed')}：${esc([...hot].join('、'))}` : ''}</p>` : ''}
      <div class="b-row" style="margin-bottom:16px"><button type="button" class="btn pri" data-act="team-auto">${T('依分數自動編隊', 'Fill by score')}</button><button type="button" class="btn" data-act="team-add">${T('加一隊', 'Add team')}</button><span class="b-grow"></span><button type="button" class="btn" data-act="team-pull">${T('從雲端載入', 'Load from cloud')}</button><button type="button" class="btn" data-act="team-push">${T('存到雲端', 'Save to cloud')}</button></div>
      ${over.length ? `<p class="b-chip warn" style="margin-bottom:12px">${icon('warn')}${T(`${over.map((r) => r.role).join('、')}用在太多隊`, `${over.map((r) => roleName(r.role)).join(', ')} used in too many teams`)}</p>` : ''}
      <ol class="teams">${p.teams.map((t, i) => { const rs = [0, 1, 2].map((k) => roleOf(t[k])).filter(Boolean), note = (Array.isArray(p.teamNotes) ? p.teamNotes[i] : (p.teamNotes || {})[i]) || ''; return `<li><header><h2>${T(`第 ${i + 1} 隊`, `Team ${i + 1}`)}</h2><span class="b-mut">${rs.length ? T('平均 ', 'Average ') + totalText(rs.reduce((n, r) => n + pctOf(own, r), 0) / rs.length) : ''}</span><button type="button" class="ib" data-act="team-del" data-t="${i}" aria-label="${T(`刪除第 ${i + 1} 隊`, `Delete team ${i + 1}`)}">${icon('trash')}</button></header><div class="slots3">${[0, 1, 2].map((k) => slot(t[k], i, k)).join('')}</div><input class="in" id="tm-note-${i}" data-note="${i}" value="${esc(typeof note === 'string' ? note : '')}" placeholder="${T('備註', 'Note')}" aria-label="${T(`第 ${i + 1} 隊備註`, `Team ${i + 1} note`)}"></li>`; }).join('')}</ol>
      ${own.size ? '' : `<p class="b-mut gap">${T('載入 UID 後，會自動帶入你角色的分數。', 'Load your UID to bring in your scores.')}</p>`}`;
  }
  async function pickRole(t, i) {
    const b = book(), { p, own, roleOf } = b, used = {}; p.teams.flat().forEach((s) => { const r = roleOf(s); if (r) used[r.id] = (used[r.id] || 0) + 1; });
    const cell = (r) => `<button type="button" class="btn" data-value="${esc(r.id)}" data-n="${esc((r.role + ' ' + lookupRoleEN(r.role)).toLowerCase())}">${avatar(r.role, 'b-av b-s')}<span>${esc(roleName(r.role))}<small class="b-mut" style="display:block">${pctOf(own, r) ? totalText(pctOf(own, r)) : T('無紀錄', 'No record')}${used[r.id] ? T(`・已用 ${used[r.id]} 隊`, ` · used ${used[r.id]}`) : ''}</small></span></button>`;
    const sorted = [...p.roles].sort((a, c) => pctOf(own, c) - pctOf(own, a));
    const box = dialog(T('選角色', 'Choose character'), `<input class="in" type="search" id="tm-find" placeholder="${T('搜尋角色', 'Search')}" aria-label="${T('搜尋角色', 'Search')}" style="margin-bottom:14px">${Object.entries(TYPE).map(([k, n]) => `<section><h3 style="margin:10px 0 8px">${T(...n)}</h3><div class="opts">${sorted.filter((r) => r.type === k && (own.has(r.role) || r.custom)).map(cell).join('')}</div></section>`).join('')}<div class="b-row end" style="margin-top:16px"><button type="button" class="btn" data-value="-">${T('清空這格', 'Clear slot')}</button></div>`);
    $('#tm-find', box.el).oninput = (e) => { const q = e.target.value.trim().toLowerCase(); box.el.querySelectorAll('[data-n]').forEach((x) => { x.hidden = !x.dataset.n.includes(q); }); };
    const v = await box;
    if (!v) return;
    const team = [0, 1, 2].map((k) => p.teams[t][k] || null);
    if (v !== '-') { const same = team.findIndex((s) => { const r = roleOf(s); return r && r.id === v; }); if (same >= 0) team[same] = team[i]; }
    team[i] = v === '-' ? null : v; p.teams[t] = team; keep(b); GZ.hooks.refresh();
  }
  function autoTeams() {
    const b = book(), { p, own } = b, season = (GZ.read('ww_matrix_seasons_cache', []) || []).find((s) => s.seasonId === p.seasonId), hot = season ? [...names(season.buff2Roles), ...names(season.buff3Roles), ...names(season.buff4Roles)] : [];
    const left = {}, pool = p.roles.filter((r) => own.has(r.role)).sort((a, c) => (pctOf(own, c) + (hot.includes(c.role) ? 10 : 0)) - (pctOf(own, a) + (hot.includes(a.role) ? 10 : 0)));
    pool.forEach((r) => { left[r.id] = maxUse(r); });
    const take = (team, type) => { const r = pool.find((x) => left[x.id] && !team.includes(x.id) && (!type || x.type === type)); if (r) { left[r.id]--; team.push(r.id); } };
    const count = Math.max(1, p.teams.length), out = Array.from({ length: count }, () => []);
    for (const type of ['dps', 'healer', 'sub']) out.forEach((t) => take(t, type));
    out.forEach((t) => { while (t.length < 3) { const n = t.length; take(t); if (t.length === n) break; } });
    p.teams = out.map((t) => [t[0] || null, t[1] || null, t[2] || null]); keep(b);
  }
  const teamActs = {
    'team-pick': (x) => { pickRole(+x.dataset.t, +x.dataset.i); },
    'team-add': () => { const b = book(); b.p.teams.push([null, null, null]); keep(b); },
    async 'team-del'(x) { const b = book(), t = b.p.teams[+x.dataset.t]; if (t.some(Boolean) && !await confirmBox(T('刪除這一隊？', 'Delete this team?'), T('這一隊的角色和備註會移除。', 'Its characters and note are removed.'), T('刪除', 'Delete'), true)) return; b.p.teams.splice(+x.dataset.t, 1); if (Array.isArray(b.p.teamNotes)) b.p.teamNotes.splice(+x.dataset.t, 1); keep(b); GZ.hooks.refresh(); },
    async 'team-auto'() { const b = book(); if (!b.own.size) return toast(T('先載入 UID，才有角色可以編', 'Load your UID first'), 'bad'); if (!isEmpty(b.p) && !await confirmBox(T('重新自動編隊？', 'Refill all teams?'), T('目前排好的隊伍會被換掉。', 'Your current teams are replaced.'), T('重新編隊', 'Refill'))) return; autoTeams(); GZ.hooks.refresh(); },
    async 'team-new'() { const name = await ask(T('新計畫', 'New plan'), T(`計畫 ${new Date().getMonth() + 1}/${new Date().getDate()}`, 'Plan')); if (!name) return; const b = book(), id = 'proj_' + Date.now(), now = new Date().toISOString(); b.st.projects[id] = { id, name, seasonId: b.p.seasonId || '', createdAt: now, updatedAt: now, teams: [[null, null, null], [null, null, null], [null, null, null]], manualScores: [], teamNotes: [], roles: b.p.roles }; b.st.activeId = id; GZ.write(projKey(), b.st); GZ.hooks.refresh(); },
    async 'team-rename'() { const b = book(), name = await ask(T('改名', 'Rename'), b.p.name); if (name) { b.p.name = name; keep(b); GZ.hooks.refresh(); } },
    async 'team-drop'() { const b = book(); if (!await confirmBox(T(`刪除「${b.p.name}」？`, `Delete “${b.p.name}”?`), T('只刪除這台裝置上的計畫；存過雲端的可以再載回來。', 'Removes it from this device only. Cloud copies can be loaded again.'), T('刪除', 'Delete'), true)) return; delete b.st.projects[b.p.id]; GZ.write(projKey(), b.st); GZ.hooks.refresh(); },
    async 'team-pull'() {
      const uid = GZ.uid(); if (!uid) return toast(T('先載入 UID', 'Load your UID first'), 'bad');
      try { const list = await offline('offlineList', { role: 'matrix_project', uid }), b = book(); let n = 0; for (const x of list || []) { if (!x.id || !x.payload || !Array.isArray(x.payload.teams)) continue; const mine = b.st.projects[x.id]; if (!mine || Date.parse(x.payload.updatedAt || x.updatedAt || 0) > Date.parse(mine.updatedAt || 0)) { b.st.projects[x.id] = { ...x.payload, id: x.id, name: String(x.payload.name || x.id) }; n++; } } GZ.write(projKey(), b.st); GZ.hooks.refresh(); toast(n ? T(`載入 ${n} 份計畫`, `${n} plans loaded`) : T('雲端沒有更新的計畫', 'Nothing newer in the cloud'), 'ok'); } catch (e) { toast(T('載入失敗：', 'Load failed: ') + e.message, 'bad'); }
    },
    async 'team-push'() {
      const uid = GZ.uid(), b = book(), { p, roleOf } = b; if (!uid) return toast(T('先載入 UID', 'Load your UID first'), 'bad');
      const rich = p.teams.map((t) => t.map((s) => { const r = roleOf(s); return r ? { id: r.id, role: r.role, name: r.role, score: r.score || 0, chainCount: r.chainCount || 0, type: r.type || '' } : null; }));
      const meta = { name: p.name, seasonId: p.seasonId || '', createdAt: p.createdAt || p.updatedAt, updatedAt: p.updatedAt }, body = { id: p.id, uid, role: 'matrix_project', source: 'web_matrix', payload: { id: p.id, ...meta, teams: rich, manualScores: p.manualScores || [], teamNotes: p.teamNotes || [], teamBuffs: p.teamBuffs || [], roles: p.roles }, meta };
      try { try { await offline('offlineUpdate', null, body); } catch (e) { await offline('offlineCreate', null, body); } b.st.syncStatus = 'synced'; GZ.write(projKey(), b.st); toast(T('已存到雲端', 'Saved to cloud'), 'ok'); } catch (e) { toast(T('存到雲端失敗，這台裝置上的還在：', 'Cloud save failed, local copy kept: ') + e.message, 'bad'); }
    },
  };
  async function ask(title, value) { const box = dialog(title, `<form method="dialog"><input class="in" id="ask-name" maxlength="40" value="${esc(value)}" aria-label="${esc(title)}"><div class="b-row end" style="margin-top:16px"><button type="button" class="btn" data-close>${T('取消', 'Cancel')}</button><button class="btn pri" value="ok">${T('確定', 'OK')}</button></div></form>`, { cls: 'small' }), input = $('#ask-name', box.el); input.select(); return (await box) === 'ok' ? input.value.trim() : ''; }

  /* ================= 分享圖：直接畫在 canvas，不靠截圖 ================= */
  const pics = new Map();
  const pic = (url) => { if (!url) return Promise.resolve(null); if (!pics.has(url)) pics.set(url, loadImage(url).catch(() => null)); return pics.get(url); };
  const share = Object.assign({ name: true, uid: false }, GZ.read('gzbeta_share', {}));
  async function paint(canvas, item) {
    const W = 1600, H = 900, ev = evaluate(item), g = item.global, gr = grade(ev.pct), c = canvas.getContext('2d'), css = getComputedStyle(document.documentElement), col = (n) => css.getPropertyValue(n).trim();
    const first = async (urls) => { for (const u of urls) { const p = await pic(u); if (p) return p; } return null; };
    const [face, ...sets] = await Promise.all([first(ui.roleUrls(g.role)), ...item.echoes.map((e) => first(ui.setUrls(splitCost(e).set)))]);
    canvas.width = W; canvas.height = H;
    const F = '"Microsoft JhengHei UI","PingFang TC","Noto Sans TC",sans-serif', text = (s, x, y, size, color, { w = 400, a = 'left', max } = {}) => { c.font = `${w} ${size}px ${F}`; c.fillStyle = color; c.textAlign = a; let t = String(s); if (max) while (t.length > 1 && c.measureText(t).width > max) t = t.slice(0, -2) + '…'; c.fillText(t, x, y); return c.measureText(t).width; }, box = (x, y, w, h, r, color) => { c.fillStyle = color; c.beginPath(); c.roundRect(x, y, w, h, r); c.fill(); };
    c.fillStyle = col('--bg'); c.fillRect(0, 0, W, H);
    box(40, 40, 1520, 330, 24, col('--p1'));
    c.save(); c.beginPath(); c.roundRect(70, 70, 270, 270, 24); c.fillStyle = col('--p3'); c.fill(); if (face) { c.clip(); c.drawImage(face, 70, 70, 270, 270); } c.restore();
    text(roleName(g.role), 380, 140, 62, col('--t'), { w: 800, max: 560 });
    text(`${g.weapon || ''}　${T(`${ev.chain} 鏈`, `S${ev.chain}`)}`, 382, 192, 28, col('--t2'), { max: 560 });
    const who = [share.name && g.player, share.uid && g.uid && 'UID ' + g.uid].filter(Boolean).join('　'); if (who) text(who, 382, 236, 24, col('--t3'), { max: 560 });
    const pw = text(isWw() ? ' / 250' : '%', 1520, 168, isWw() ? 40 : 56, col('--t2'), { w: 700, a: 'right' }); text(totalNum(ev.pct), 1514 - pw, 168, 132, col('--t'), { w: 800, a: 'right' });
    const tint = col('--' + gr.cls); box(1520 - 190, 192, 190, 46, 10, tint); text(`${gr.letter}　${gr.name}`, 1425, 224, 26, '#14161b', { w: 800, a: 'center' });
    const x0 = 382, x1 = 1520, y = 306, bands = [...grades()].reverse(); bands.forEach(([min, letter, zh], i) => { const to = i < bands.length - 1 ? bands[i + 1][0] : 100, a = x0 + (x1 - x0) * min / 100, z = x0 + (x1 - x0) * to / 100 - 3; c.fillStyle = min === gr.min ? tint : col('--p3'); c.fillRect(a, y, z - a, 34); text(isWw() ? letter : T(zh, letter), (a + z) / 2, y + 24, 19, min === gr.min ? '#14161b' : col('--t2'), { a: 'center', w: min === gr.min ? 700 : 400 }); });
    const nx = x0 + (x1 - x0) * ev.pct / 100; c.fillStyle = col('--t'); c.beginPath(); c.moveTo(nx, y - 2); c.lineTo(nx - 11, y - 20); c.lineTo(nx + 11, y - 20); c.fill();
    const n = item.echoes.length, gap = 16, cw = (1520 - gap * (n - 1)) / n, weak = GZ.weakest(ev);
    item.echoes.forEach((e, i) => {
      const x = 40 + i * (cw + gap), top = 394, r = ev.echoes[i], k = splitCost(e); box(x, top, cw, 436, 18, col('--p1'));
      if (sets[i]) c.drawImage(sets[i], x + 18, top + 18, 34, 34); text(sonataName(k.set), x + (sets[i] ? 60 : 20), top + 42, 20, col('--t2'), { max: cw - 130 }); text(k.cost + 'C', x + cw - 18, top + 43, 24, col('--t'), { a: 'right', w: 800 });
      text(stat(GZ.mainKey(e)), x + 20, top + 92, 27, col('--t'), { w: 700, max: cw - 40 });
      (e.subs || []).slice(0, 5).forEach((s, j) => { const key = statKey(s), live = !ev.weights || ev.weights[key] > 0, yy = top + 136 + j * 47, t = tier(key, s.val), color = live ? col('--t') : col('--t3'); text(stat(key), x + 20, yy, 21, color, { max: cw - 120 }); text(s.val, x + cw - 18, yy, 21, color, { a: 'right', w: 600 }); const pwid = (cw - 38 - 3 * (t.of - 1)) / (t.of || 1); for (let q = 0; q < t.of; q++) { c.fillStyle = q < t.at ? (live ? col('--you') : '#5c6270') : col('--p3'); c.fillRect(x + 20 + q * (pwid + 3), yy + 10, pwid, 6); } });
      if (r) { const p = echoPct(r), q = grade(p); text(echoText(r), x + 20, top + 412, 30, col('--t'), { w: 700 }); box(x + cw - 66, top + 382, 48, 38, 8, col('--' + q.cls)); text(q.letter, x + cw - 42, top + 409, 24, '#14161b', { a: 'center', w: 800 }); if (i === weak) { c.strokeStyle = col('--warn'); c.lineWidth = 2; c.beginPath(); c.roundRect(x + 1, top + 1, cw - 2, 434, 18); c.stroke(); } }
    });
    text(`GAMEZH 鳴潮聲骸分析　${T('評分標準', 'Scoring')}：${isWw() ? 'WWUID' : 'GAME ZH'}`, 40, 872, 22, col('--t3')); text('992851qaz-bot.github.io/-/', 1560, 872, 22, col('--t3'), { a: 'right' });
  }
  function sharePage(item) {
    setTimeout(async () => { const cv = $('#share-cv'); if (!cv) return; try { await paint(cv, item); const st = $('#share-st'); if (st) st.textContent = ''; } catch (e) { const st = $('#share-st'); if (st) st.textContent = T('圖片產生失敗：', 'Could not draw: ') + e.message; } }, 0);
    return `<div class="b-row" style="margin-bottom:14px"><button type="button" class="btn pri" data-act="share-save">${T('下載圖片', 'Download image')}</button><button type="button" class="btn" data-act="share-copy">${T('複製圖片', 'Copy image')}</button><label class="ck"><input type="checkbox" id="share-name"${share.name ? ' checked' : ''}>${T('顯示玩家名稱', 'Show player name')}</label><label class="ck"><input type="checkbox" id="share-uid"${share.uid ? ' checked' : ''}>${T('顯示 UID', 'Show UID')}</label><span class="b-mut" id="share-st" role="status">${T('正在產生…', 'Drawing…')}</span></div><canvas id="share-cv" width="1600" height="900" role="img" aria-label="${T('分享圖預覽', 'Share image preview')}"></canvas>`;
  }
  const shareBlob = () => new Promise((resolve, reject) => $('#share-cv').toBlob((b) => (b ? resolve(b) : reject(new Error('blob'))), 'image/png'));
  const shareActs = {
    async 'share-save'(b, item) { try { const a = document.createElement('a'); a.href = URL.createObjectURL(await shareBlob()); a.download = `GAMEZH-${item.global.role}.png`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); } catch (e) { toast(T('下載失敗：', 'Download failed: ') + e.message, 'bad'); } },
    async 'share-copy'() { try { await navigator.clipboard.write([new ClipboardItem({ 'image/png': shareBlob() })]); toast(T('已複製，可以直接貼上', 'Copied'), 'ok'); } catch (e) { toast(T('這個瀏覽器不能複製圖片，請改用下載', 'Copying is not supported here. Please download instead.'), 'bad'); } },
  };

  function change(e) {
    const { id, value, dataset, checked } = e.target;
    if (id === 'sim-role') { sim.role = value; sim.rolls = 0; } else if (id === 'sim-cost') { sim.cost = value; sim.rolls = 0; } else if (id === 'sim-goal') { sim.goal = +value; sim.rolls = 0; }
    else if (dataset.mate) { dpsSet.mates[dataset.mate] = { ...dpsSet.mates[dataset.mate], [dataset.f]: value }; GZ.write(DPS_KEY, dpsSet); }
    else if (/^dps-(enemy|resist|time)$/.test(id)) { const k = id.slice(4), lim = { enemy: [1, 120], resist: [-100, 100], time: [1, 180] }[k]; dpsSet[k] = Math.max(lim[0], Math.min(lim[1], +value || lim[0])); GZ.write(DPS_KEY, dpsSet); }
    else if (id === 'dps-active') { dpsSet.active = value; GZ.write(DPS_KEY, dpsSet); }
    else if (id === 'tm-plan') { const b = book(); b.st.activeId = value; GZ.write(projKey(), b.st); }
    else if (id === 'tm-season') { const b = book(); b.p.seasonId = value; keep(b); }
    else if (dataset.note) { const b = book(); b.p.teamNotes = Array.isArray(b.p.teamNotes) ? b.p.teamNotes : Object.values(b.p.teamNotes || {}); b.p.teamNotes[dataset.note] = value; keep(b); return false; }
    else if (id === 'share-name' || id === 'share-uid') { share[id.slice(6)] = checked; GZ.write('gzbeta_share', share); }
    else return null;
    return true;
  }
  GZ.tools = { feedback, simulator, dps, teams, sharePage, change, computeDps, dpsSet, loadDb, sim, resetSim,
    acts: { ...simActs, ...teamActs, ...shareActs, 'dps-retry': () => GZ.dropResource('dpsdb'), 'dps-src': (b, item) => { dpsSources(item, b.dataset.key); return false; }, 'dps-rot': (b, item) => { dpsEdit(item); return false; } } };
})();

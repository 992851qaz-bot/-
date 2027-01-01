/* 公開的名字：圖片辨識常把名字讀錯，用授權碼登入的人可以自己取，排行和我的角色都會顯示。
   辨識到的原名用淺色括號接在後面，避免有人取別人的名字。規則在伺服器 names.js。 */
(function () {
  'use strict';
  const { T, read, write, ui } = GZ, { esc, toast, dialog, confirmBox } = ui, F = GZ.friends;
  const KEY = 'gzbeta_names', KEEP = 10 * 6e4, seen = new Map(); // UID → 名字（空的＝沒有取）；seen 是問過的時間
  let map = read(KEY, {}); if (!map || typeof map !== 'object') map = {};
  const get = (uid) => (Object.hasOwn(map, uid) && typeof map[uid] === 'string' ? map[uid] : '');
  const keep = () => write(KEY, get(GZ.uid()) ? { [GZ.uid()]: map[GZ.uid()] } : {}); // 只留自己的，一打開就看得到
  async function ask(data) {
    const { status, body } = await F.http('POST', '/v1/names', { data: JSON.stringify(data) });
    if (status !== 200 || !body.names) throw new Error('names ' + status);
    return body.names;
  }
  /* 問這些人有沒有取名字；問過的十分鐘內不再問。問不到就顯示辨識到的名字 */
  function load(uids, force) {
    const now = Date.now(), list = [...new Set(uids)].filter((u) => /^[1-9]\d{8}$/.test(u) && (force || now - (seen.get(u) || 0) > KEEP)).slice(0, 60);
    if (!list.length) return;
    for (const u of list) seen.set(u, now);
    ask({ uids: list }).then((got) => { let moved = false; for (const u of list) { const v = got[u] || ''; if (v !== get(u)) { map[u] = v; moved = true; } } if (moved) { keep(); GZ.hooks.refresh(); } }, () => {});
  }
  const found = new Map();
  /* 名字裡有這段字的 UID；還沒問到先給空的，問到了畫面會重畫 */
  function search(text) {
    const q = String(text || '').trim(); if (!q || /^\d{9}$/.test(q)) return [];
    if (!found.has(q)) { found.set(q, []); setTimeout(() => ask({ uids: [], find: q }).then((got) => { Object.assign(map, got); found.set(q, Object.keys(got)); if (found.get(q).length) GZ.hooks.refresh(); }, () => found.delete(q)), 0); }
    return found.get(q);
  }
  const html = (uid, was) => { const name = get(uid); return name ? esc(name) + (was && was !== name ? ` <span class="nm-was">(${esc(was)})</span>` : '') : esc(was || ''); };
  const of = (g) => get(String(g.uid || '')) || g.player || '';
  /* 已經登入別的 UID 時不給改，不然會以為改的是現在這個 */
  const can = (uid) => !F.pass() || F.pass().uid === uid;
  const SAY = { need_me: ['登入資料太舊，請重新輸入一次授權碼', 'Please enter your code again'], bad_name: ['這個名字不能用，至少要有一個文字或數字', 'Use at least one letter or number'], reserved_name: ['名字不能冒用 GameZH 或官方', 'That name is reserved'],
    uid_taken: ['這個 UID 已經由另一個 Discord 帳號設過名字。如果你是本人，請到 Discord 告訴我們', 'Another Discord account already named this UID. Tell us on Discord if it is yours'], name_hidden: ['這個名字被收起來了，請到 Discord 聯絡我們', 'This name was hidden. Contact us on Discord'], account_limit: ['今天改太多次了，明天再試', 'Too many changes today'] };
  async function send(method, data) {
    const { status, body } = await F.http(method, '/v1/name', { data, me: (F.pass() || {}).me });
    if (status === 200) return body;
    if (body.error === 'need_pass') F.lock();
    throw new Error(T(...(SAY[body.error] || (body.error === 'need_pass' ? ['登入到期了，請重新輸入授權碼', 'Your sign-in expired'] : ['沒有存成功，請稍後再試', 'Not saved, try again later']))));
  }
  async function edit() {
    if (!await GZ.moves.login(T('登入後才能設定名字，這樣別人改不了你的。', 'Log in first, so nobody else can change your name.'), 'me')) return;
    const uid = F.pass().uid, had = get(uid), was = ((GZ.roster(uid).find((h) => h.global.player) || {}).global || {}).player || '';
    const show = (v) => `${esc(v || T('你的名字', 'Your name'))}${was && was !== v ? ` <span class="nm-was">(${esc(was)})</span>` : ''}`;
    const did = await dialog(T('設定名字', 'Set your name'), `<form class="fr-start"><p>${T(`UID ${uid} 在全服排行會顯示這個名字，<b>所有人都看得到</b>。圖片辨識到的名字會用淺色接在後面。`, `Shown for UID ${uid} in the server ranking, <b>visible to everyone</b>. The name read from your image follows in grey.`)}</p><label class="fld"><span>${T('名字（12 字以內）', 'Name (up to 12 characters)')}</span><input class="in" autofocus maxlength="12" autocomplete="off" value="${esc(had || F.state().me.name || was)}"></label><p class="nm-view" data-raw></p><p class="b-bad" role="alert"></p><div class="b-row end">${had ? `<button type="button" class="btn" data-off>${T('改回辨識的名字', 'Remove')}</button>` : ''}<button class="btn pri">${T('公開並儲存', 'Save publicly')}</button></div></form>`, { cls: 'small', onOpen: (el) => {
      const input = el.querySelector('input'), view = el.querySelector('.nm-view'), say = el.querySelector('[role=alert]'), draw = () => { view.innerHTML = show(input.value.trim()); };
      const work = async (job) => { const all = el.querySelectorAll('.btn'); all.forEach((b) => { b.disabled = true; }); say.textContent = ''; try { map[uid] = await job(); seen.set(uid, Date.now()); found.clear(); keep(); el.close('ok'); } catch (e) { say.textContent = e.message; all.forEach((b) => { b.disabled = false; }); } };
      input.addEventListener('input', draw); draw();
      el.querySelector('form').addEventListener('submit', (e) => { e.preventDefault(); work(async () => (await send('PUT', JSON.stringify({ name: input.value }))).name); });
      const off = el.querySelector('[data-off]'); if (off) off.addEventListener('click', () => work(async () => { await send('DELETE'); return ''; }));
    } });
    if (did === 'ok') { GZ.hooks.refresh(); toast(get(uid) ? T('名字設定好了', 'Name saved') : T('已改回辨識到的名字', 'Back to the detected name'), 'ok'); }
  }
  GZ.names = { get, html, of, load, search, can, edit };
})();

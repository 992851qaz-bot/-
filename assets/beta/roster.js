/* 角色名單的文字格式（61：緋、卡提）與智能配對。
   和電腦版 app/core/roster_text.py、matrix.smart_pair 是同一套規則，改這裡要一起改。
   資料 roster.json、teams.json 由電腦版 tools/make_roster_data.py 產生。 */
(function (root) {
  'use strict';
  /* 不是取自名字第一個字的簡稱 */
  const NICKNAMES = { 日: '奧古斯塔', 月: '尤諾', 離: '長離', 汐: '今汐', 玄翎: '秧秧玄翎', 赫斯: '陸·赫斯', 陸赫斯: '陸·赫斯', 風主: '漂泊者風', 光主: '漂泊者光', 暗主: '漂泊者暗', 電主: '漂泊者電', 火主: '漂泊者熱熔', 主角: '漂泊者' };
  const SHARED = { 蕾: ['麗貝卡', '坎特蕾拉'] }; // 兩個人都有人這樣叫
  const SHORT = { 秧秧玄翎: '玄翎' }; // 只寫「秧」會和四星的秧秧搞混
  const SPLIT = /[、,，/／;；|｜]+/;
  const LINE = /^\s*[[【(（]?\s*([0-6])\s*(?:[+＋\-－]|鏈|链)?\s*([0-5])\s*(?:精|階|阶)?\s*[\]】)）]?\s*[:：]\s*(.*)$/;
  const clean = (text) => String(text || '').replace(/[·・.．:：\s]/g, '').toLowerCase();

  /* more＝資料表還沒有的角色（新角色、合作角色）：寫全名就認得 */
  function create(data, more = []) {
    const roles = { ...data };
    if (!roles['漂泊者']) roles['漂泊者'] = { star: 5, names: [] };
    const all = Object.entries(roles), exact = new Map(), memo = {};
    for (const [name, info] of all) for (const text of [...(info.names || []), name]) exact.set(clean(text), name);
    for (const key in NICKNAMES) exact.set(clean(key), NICKNAMES[key]);
    for (const name of [...Object.values(NICKNAMES), ...more]) if (!exact.has(clean(name))) exact.set(clean(name), name);
    const has = (name) => Object.hasOwn(roles, name);
    const same = (name) => (has(name) ? name : exact.get(clean(name)) || name); // 陸赫斯＝陸·赫斯
    const star = (name) => (has(same(name)) && roles[same(name)].star) || 5;
    const weapon = (name) => (has(same(name)) && roles[same(name)].weapon) || '';

    const english = (name) => ((has(same(name)) && roles[same(name)].names) || []).find((t) => /^[\x20-\x7e]+$/.test(t)) || '';

    /* 這個寫法可能是誰，最可能的在前。learned＝玩家上次選過的 {簡稱: 角色} */
    function candidates(token, learned) {
      const key = clean(token);
      if (!key) return [];
      if (learned && Object.hasOwn(learned, key) && has(learned[key])) return [learned[key]];
      if (exact.has(key)) return [exact.get(key)];
      if (Object.hasOwn(SHARED, key)) return [...SHARED[key]];
      const first = [], inside = [], ascii = /^[\x00-\x7f]*$/.test(key);
      for (const [name, info] of all) {
        const texts = [name, ...(info.names || [])].map(clean);
        if (texts.some((t) => t.startsWith(key))) first.push(name);
        else if (!ascii && texts.some((t) => t.includes(key))) inside.push(name);
      }
      const found = first.length ? first : inside, five = found.filter((n) => star(n) === 5);
      return five.length ? five : found; // 名單通常只寫五星
    }

    /* 空白也算分隔，但英文名字中間的空白不拆（Xiangli Yao） */
    const tokens = (text) => text.split(SPLIT).flatMap((part) => (exact.has(clean(part)) ? [part.trim()] : part.split(/\s+/))).filter(Boolean);

    /* choices 超過一個＝要請使用者確認；同一份名單裡已經寫清楚的角色會先排除 */
    function parse(text, learned) {
      const entries = [], unknown = [];
      for (const line of String(text || '').split(/\r\n|\r|\n/)) {
        const m = LINE.exec(line);
        if (!m) { if (/^\s*\d/.test(line)) unknown.push(line.trim().slice(0, 20)); continue; }
        for (const token of tokens(m[3])) {
          const choices = candidates(token, learned);
          if (choices.length) entries.push({ token, chain: +m[1], weapon: +m[2], choices }); else unknown.push(token);
        }
      }
      const taken = new Set(entries.filter((e) => e.choices.length === 1).map((e) => e.choices[0])), seen = new Set(), keep = new Set();
      for (const e of [...entries].sort((a, b) => (a.choices.length > 1) - (b.choices.length > 1))) {
        if (e.choices.length > 1) { const left = e.choices.filter((n) => !taken.has(n)); if (left.length) e.choices = left; }
        e.name = e.choices.find((n) => !seen.has(n));
        if (e.name) { seen.add(e.name); keep.add(e); }
      }
      return { roles: entries.filter((e) => keep.has(e)), unknown };
    }

    /* 最短又不會認錯人的寫法 */
    function short(name) {
      name = same(name);
      if (memo[name]) return memo[name];
      let out = SHORT[name] || Object.keys(NICKNAMES).find((k) => k.length === 1 && NICKNAMES[k] === name);
      if (!out && star(name) === 5) {
        const plain = clean(name);
        for (let n = 1; n < plain.length && !out; n++) { const c = candidates(plain.slice(0, n)); if (c.length === 1 && c[0] === name) out = plain.slice(0, n); }
      }
      return (memo[name] = out || name);
    }

    /* list＝[{name, chain, weapon}]；label 可換成別種寫法（全名、英文名） */
    function build(list, label = short) {
      const groups = new Map(), lim = (v, max) => Math.max(0, Math.min(max, Math.trunc(+v || 0)));
      for (const r of list) { const key = `${lim(r.chain, 6)}${lim(r.weapon, 5)}`; groups.set(key, [...(groups.get(key) || []), label(r.name)]); }
      return [...groups].sort((a, b) => b[0] - a[0]).map(([key, names]) => `${key}：${names.join('、')}`).join('\n');
    }
    return { candidates, parse, short, build, star, weapon, english, has, names: Object.keys(roles) };
  }

  /* 面板讀到的武器名可能錯一個字或用異體字，六成相同就算同一把 */
  function matched(a, b) {
    let size = 0, at = 0, bt = 0;
    for (let i = 0; i < a.length; i++) for (let j = 0; j < b.length; j++) { let k = 0; while (i + k < a.length && j + k < b.length && a[i + k] === b[j + k]) k++; if (k > size) { size = k; at = i; bt = j; } }
    return size ? size + matched(a.slice(0, at), b.slice(0, bt)) + matched(a.slice(at + size), b.slice(bt + size)) : 0;
  }
  const sameWeapon = (a, b) => { const x = clean(a), y = clean(b); return !!(x && y) && (2 * matched(x, y)) / (x.length + y.length) >= 0.6; };

  /* 智能配對：先湊範例隊伍，再湊主輸＋副輸＋奶媽，最後依分數補空位。
     bench＝角色名單，score(name)、type(name)、limit(name)，examples＝[[主輸, 副輸們, 輔助們]] */
  function pair({ bench, count, score, type, limit, examples }) {
    const ready = [...bench].sort((a, b) => score(b) - score(a)), have = new Set(bench), used = {};
    const free = (n) => have.has(n) && (used[n] || 0) < limit(n);
    const teams = Array.from({ length: count }, () => []);
    const add = (team, n) => { team.push(n); used[n] = (used[n] || 0) + 1; };
    for (const team of teams) {
      let best = null;
      for (const [main, subs, supports] of examples) {
        if (!free(main)) continue;
        for (const sub of subs) for (const sup of supports) {
          if (sub === main || sup === main || sub === sup || !free(sub) || !free(sup)) continue;
          const total = score(main) + score(sub) + score(sup);
          if (!best || total > best.total) best = { total, names: [main, sub, sup] };
        }
      }
      if (!best) break;
      best.names.forEach((n) => add(team, n));
    }
    for (const team of teams) {
      if (team.length) continue;
      const picked = [];
      for (const kind of ['dps', 'sub', 'healer']) { const n = ready.find((x) => type(x) === kind && free(x) && !picked.includes(x)); if (n) picked.push(n); }
      if (picked.length === 3) picked.forEach((n) => add(team, n));
    }
    for (const n of ready.filter(free)) { const team = teams.find((t) => t.length < 3 && !t.some((m) => m === n || type(m) === type(n))); if (team) add(team, n); }
    return teams.map((t) => [t[0] || null, t[1] || null, t[2] || null]);
  }

  const api = { create, pair, sameWeapon, clean };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.GZ_ROSTER = api;
})(typeof window === 'undefined' ? globalThis : window);

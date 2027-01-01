/* 全服資料：一次約 84 MB（79,000 多筆）。在背景執行緒邊下載邊解析，每位玩家每個角色只留最新一筆，
   詞條換成編號存進 IndexedDB，之後開啟不用重新下載，也不會卡住畫面。評分直接用 core.js 的同一份函式。 */
(function () {
  'use strict';
  /* 這個函式會轉成文字放進 Worker，不能用外面的變數 */
  function body() {
    const KEEP = 12 * 36e5, SCHEMA = 4, IMG = 'https://wutheringwaves-dc.kurogames-global.com/back/', W = 7; // 每顆聲骸 7 格：Cost／主詞條／5 條副詞條
    /* 舊紀錄讀錯的角色名 → 正確角色（都對過原圖）。只影響這裡的顯示，不改雲端資料 */
    const FIX = { 圭寢三自: '清宵', 圭寢訪三: '清宵', 震窗疚三: '清宵', 秧秧玄彩: '秧秧玄翎', 棋秧玄鐘: '秧秧玄翎', 卡提希恕: '卡提希婭', 景燃噁吮: '景燃', 琳祭品到: '琳奈', 路西: '露西', 圳帕: '露帕', 達妮妃: '達妮婭', 陸茸斯: '陸赫斯', 重重: '穗穗', 穗生: '穗穗', 尤話: '尤諾', 西格利卡: '西格莉卡', 蕾具卡: '麗貝卡', 匡寧: '莫寧' };
    let meta = null, job = null, alias = {}, custom = { map: {}, name: '' };
    const canon = (name) => alias[name] || name;
    const roles = new Map(), scored = new Map();
    const kv = (mode, run) => new Promise((resolve, reject) => {
      const open = indexedDB.open('gamezh-beta-rank', 1);
      open.onupgradeneeded = () => open.result.createObjectStore('kv');
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const tx = open.result.transaction('kv', mode), req = run(tx.objectStore('kv'));
        tx.oncomplete = () => { open.result.close(); resolve(req && req.result); };
        tx.onerror = tx.onabort = () => { open.result.close(); reject(tx.error); };
      };
    });
    const info = () => meta && { ts: meta.ts, total: meta.total, counts: meta.counts };

    /* 逐筆切出 allData 裡的物件，不必把整份 84 MB 放進記憶體 */
    async function download(url, report) {
      const res = await fetch(url);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const reader = res.body.getReader(), decoder = new TextDecoder(), MARK = '"allData":[';
      const latest = new Map();
      let head = '', buf = '', state = 0, bytes = 0, depth = 0, start = -1, quoted = false, at = 0, tail = '', told = 0, count = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (value) { bytes += value.length; buf += decoder.decode(value, { stream: true }); }
        if (state === 0) {
          const i = buf.indexOf(MARK);
          if (i >= 0) { head = buf.slice(0, i); buf = buf.slice(i + MARK.length); state = 1; }
        }
        if (state === 1) {
          for (; at < buf.length; at++) {
            const c = buf.charCodeAt(at);
            if (quoted) { if (c === 92) { if (at + 1 >= buf.length) break; at++; } else if (c === 34) quoted = false; continue; }
            if (c === 34) quoted = true;
            else if (c === 123) { if (!depth++) start = at; }
            else if (c === 125) { if (!--depth) { const d = JSON.parse(buf.slice(start, at + 1)); start = -1; count++; d.role = FIX[d.role] || d.role; const who = (d.uid || '') + '|' + (d.role || ''), had = latest.get(who); d.at = Date.parse(d.ts) || 0; if (!had || d.at >= had.at) latest.set(who, d); /* 清單不是照時間排的，要看上傳時間 */ const pic = String(d.url || d.imageUrl || ''); d.img = pic.startsWith(IMG) ? pic.slice(IMG.length) : ''; d.imageUrl = d.url = d.notes = undefined; /* 原圖只留網址後半，省空間 */ } }
            else if (c === 93 && !depth) { tail = buf.slice(at + 1); state = 2; break; }
          }
          if (state === 1) { const cut = start >= 0 ? start : at; buf = buf.slice(cut); at -= cut; if (start >= 0) start = 0; }
        } else if (state === 2) { tail += buf; }
        if (state === 2) buf = '';
        if (Date.now() - told > 200) { told = Date.now(); report(bytes, count); }
        if (done) break;
      }
      if (state === 0) { const j = JSON.parse(buf || '{}'); throw new Error(j.error || j.message || 'API error'); }
      if (state !== 2) throw new Error('資料不完整');
      const json = JSON.parse(head + '"allData":[]' + tail);
      if (json.result !== 'success' || !json.weights) throw new Error(json.error || 'API error');
      return { weights: json.weights, rows: [...latest.values()] };
    }
    function pack({ weights, rows }) {
      const dict = [''], ids = new Map([['', 0]]);
      const id = (v) => { v = String(v == null ? '' : v); let n = ids.get(v); if (n === undefined) { ids.set(v, n = dict.length); dict.push(v); } return n; };
      const groups = new Map();
      for (const d of rows) {
        const role = String(d.role || '').trim();
        if (!role || !Array.isArray(d.echoes) || !d.echoes.length) continue;
        if (!groups.has(role)) groups.set(role, []);
        groups.get(role).push(d);
      }
      const packed = new Map(), counts = {};
      for (const [role, list] of groups) {
        const n = list.length, e = new Uint32Array(n * 5 * W), weapon = new Uint32Array(n), chain = new Uint8Array(n), ts = new Float64Array(n);
        list.forEach((d, i) => {
          weapon[i] = id(d.weapon); chain[i] = parseInt(d.chain, 10) || 0; ts[i] = Date.parse(d.ts) || 0;
          d.echoes.slice(0, 5).forEach((x, k) => {
            const o = (i * 5 + k) * W, subs = safeSplit(String(x.s || ''), ',');
            e[o] = id(x.c); e[o + 1] = id(x.m);
            for (let s = 0; s < 5; s++) e[o + 2 + s] = s === 4 ? id(subs.slice(4).join(',')) : id(subs[s] || '');
          });
        });
        packed.set(role, { n, e, weapon, chain, ts, uid: list.map((d) => String(d.uid || '')), player: list.map((d) => String(d.player || '')), img: list.map((d) => d.img || ''), size: list.map((d) => Math.min(5, d.echoes.length)) });
        counts[role] = n;
      }
      return { packed, meta: { schema: SCHEMA, ts: Date.now(), total: rows.length, counts, weights, dict } };
    }
    function unpack(role, i) {
      const g = roles.get(role), t = meta.dict, echoes = [];
      for (let k = 0; k < g.size[i]; k++) {
        const o = (i * 5 + k) * W, subs = [];
        for (let s = 0; s < 5; s++) if (g.e[o + 2 + s]) subs.push(t[g.e[o + 2 + s]]);
        echoes.push({ c: t[g.e[o]].replace(/-(.*)$/, (_, set) => '-' + canon(set.trim())), m: t[g.e[o + 1]], s: subs.join(',') });
      }
      return { uid: g.uid[i], player: g.player[i], role, weapon: canon(t[g.weapon[i]]), chain: g.chain[i], ts: g.ts[i], echoes };
    }
    function useMeta(m) { meta = m; roles.clear(); scored.clear(); rank_weights = {}; rank_processWeights(m.weights); addCustom(); }
    /* 自訂權重接在原本的流派後面，順序和 plan.js 的 applyCustom 相同 */
    function addCustom() { for (const r in rank_weights) { rank_weights[r] = rank_weights[r].filter((b) => !b.isCustom); if (custom.map[r]) rank_weights[r].push({ name: custom.name, weights: custom.map[r], isCustom: true }); } }
    async function ensure(url, force) {
      if (!meta) { const saved = await kv('readonly', (s) => s.get('meta')).catch(() => null); if (saved && saved.schema === SCHEMA) useMeta(saved); }
      const stale = !meta || Date.now() - meta.ts > KEEP;
      if (meta && !force && !stale) return info();
      const run = () => job || (job = (async () => {
        const out = pack(await download(url, (bytes, count) => postMessage({ event: 'progress', bytes, count })));
        useMeta(out.meta);
        for (const [role, g] of out.packed) roles.set(role, g);
        await kv('readwrite', (s) => { s.clear(); s.put(out.meta, 'meta'); for (const [role, g] of out.packed) s.put(g, 'r:' + role); }).catch(() => {});
        postMessage({ event: 'ready', info: info() });
        return info();
      })().finally(() => { job = null; }));
      if (meta && !force) { run().catch(() => {}); return info(); } // 過期的先頂著用，新的在背景下載
      return run();
    }
    async function group(role) {
      if (!roles.has(role)) { const g = await kv('readonly', (s) => s.get('r:' + role)).catch(() => null); if (!g) return null; roles.set(role, g); }
      return roles.get(role);
    }
    const builds = (role) => rank_weights[role] || [];
    /* 自己剛上傳（或剛從雲端載入）的比存著的新：只換那幾筆，不用重新下載全服。回傳有沒有換到 */
    async function mine(list) {
      if (job) await job.catch(() => {});
      if (!meta) return false;
      const ids = new Map(meta.dict.map((v, i) => [v, i])), id = (v) => { v = String(v == null ? '' : v); let n = ids.get(v); if (n === undefined) { ids.set(v, n = meta.dict.length); meta.dict.push(v); } return n; };
      const changed = [];
      for (const d of list) {
        let g = await group(d.role);
        if (!builds(d.role).length || !d.echoes.length) continue;
        let i = g ? g.uid.indexOf(d.uid) : -1;
        if (i >= 0 && !d.fresh && g.ts[i] >= d.ts) continue;
        if (i < 0) {
          const old = g || { n: 0, e: new Uint32Array(0), weapon: new Uint32Array(0), chain: new Uint8Array(0), ts: new Float64Array(0), uid: [], player: [], img: [], size: [] }, n = old.n + 1;
          const grow = (from, to) => { to.set(from); return to; };
          g = { n, e: grow(old.e, new Uint32Array(n * 5 * W)), weapon: grow(old.weapon, new Uint32Array(n)), chain: grow(old.chain, new Uint8Array(n)), ts: grow(old.ts, new Float64Array(n)), uid: [...old.uid, d.uid], player: [...old.player, ''], img: [...old.img, ''], size: [...old.size, 0] };
          i = old.n; roles.set(d.role, g); meta.counts[d.role] = n; meta.total++;
        }
        g.weapon[i] = id(d.weapon); g.chain[i] = d.chain; g.ts[i] = d.ts; g.player[i] = d.player; g.img[i] = d.url.startsWith(IMG) ? d.url.slice(IMG.length) : ''; g.size[i] = Math.min(5, d.echoes.length);
        g.e.fill(0, i * 5 * W, (i + 1) * 5 * W);
        d.echoes.slice(0, 5).forEach((x, k) => { const o = (i * 5 + k) * W, subs = safeSplit(x.s, ','); g.e[o] = id(x.c); g.e[o + 1] = id(x.m); for (let s = 0; s < 5; s++) g.e[o + 2 + s] = s === 4 ? id(subs.slice(4).join(',')) : id(subs[s] || ''); });
        changed.push(d.role);
      }
      if (!changed.length) return false;
      for (const k of scored.keys()) if (changed.includes(k.split('|')[1])) scored.delete(k);
      await kv('readwrite', (s) => { s.put(meta, 'meta'); for (const r of changed) s.put(roles.get(r), 'r:' + r); }).catch(() => {});
      return true;
    }
    /* 這個角色所有人的分數（由高到低），以及全體統計 */
    async function table(role, build = 0, mode = 'zh') {
      const key = mode + '|' + role + '|' + build;
      if (scored.has(key)) return scored.get(key);
      const g = await group(role), ww = mode === 'ww', w = !ww && (builds(role)[build] || builds(role)[0]);
      if (!g || (ww ? !ww_role(role) : !w)) return null;
      const score = new Float64Array(g.n), pct = new Float64Array(g.n), echo = [];
      for (let i = 0; i < g.n; i++) {
        if (ww) { const r = wwEntry(unpack(role, i)); score[i] = r.score; pct[i] = r.score / 2.5; for (const p of r.points) echo.push(p); continue; }
        const r = rank_calcSingleEntry(unpack(role, i), w);
        score[i] = r.score; pct[i] = r.pct;
        for (const d of r.detailEchoes) echo.push(d.score);
      }
      const order = Uint32Array.from(score.keys()).sort((a, b) => score[b] - score[a]);
      const out = { g, score, pct, order, echo: Float64Array.from(echo).sort() };
      if (scored.size > 6) scored.delete(scored.keys().next().value);
      scored.set(key, out);
      return out;
    }
    /* WWUID 標準：和 ui.js 的 evaluate 同一個算法 */
    function wwEntry(d) {
      const sets = new Map();
      for (const e of d.echoes) { const s = String(e.c).split('-').slice(1).join('-').trim(); if (s) sets.set(s, (sets.get(s) || 0) + 1); }
      const major = [...sets].sort((a, b) => b[1] - a[1])[0], calc = ww_calc(d.role, d.chain, major ? major[0] : ''), points = [];
      for (const e of d.echoes) {
        const main = fixMainStatName(String(e.m || '').split(',')[0]), subs = parseCloudSubs(e.s);
        if (!main && !subs.length) continue;
        points.push(ww_score(String(e.c).split('-')[0].trim(), main, subs.filter((s) => s.valid).map((s) => [/^(攻擊|生命|防禦)$/.test(s.name) && String(s.val).includes('%') ? s.name + '百分比' : s.name, parseFloat(s.val) || 0]), calc).points);
      }
      return { points, score: points.reduce((a, b) => a + b, 0) };
    }
    const top = (map, n, total) => [...map].sort((a, b) => b[1] - a[1]).slice(0, n).map(([name, c]) => ({ name, share: c / total }));
    const add = (map, key) => { if (key) map.set(key, (map.get(key) || 0) + 1); };
    function statsOf(d) {
      const out = {};
      const put = (k, raw) => { const v = parseFloat(raw) || 0; if (/^(攻擊|生命|防禦)$/.test(k) && String(raw).includes('%')) k += '百分比'; if (k && v) out[k] = (out[k] || 0) + v; };
      for (const e of d.echoes) for (const s of safeSplit(e.s, ',')) { const m = s.match(/(.*?)([\d.%]+)$/); if (m) put(m[1].trim(), m[2]); }
      return out;
    }
    const methods = {
      ensure: ({ url, force }) => ensure(url, force),
      async mine({ list }) { return { changed: await mine(list), info: info() }; },
      alias: ({ map }) => { alias = map; scored.clear(); },
      custom: ({ map, name }) => { custom = { map, name }; addCustom(); for (const k of scored.keys()) if (k.startsWith('zh')) scored.delete(k); },
      wwuid: ({ data }) => { WW = data; for (const k of scored.keys()) if (k.startsWith('ww')) scored.delete(k); },
      async summary({ role, build, mode }) {
        const t = await table(role, build, mode);
        if (!t) return null;
        const n = t.g.n, weapons = new Map(), sets = new Map(), mains = { 1: new Map(), 3: new Map(), 4: new Map() }, mainTotal = { 1: 0, 3: 0, 4: 0 }, values = {}, best = {};
        const bins = new Array(20).fill(0), chains = new Array(7).fill(0), five = Math.min(5, n);
        t.order.forEach((i, rank) => {
          const d = unpack(role, i), used = new Map();
          add(weapons, d.weapon); chains[Math.min(6, d.chain)]++;
          bins[Math.max(0, Math.min(19, Math.floor(t.pct[i] / 5)))]++;
          for (const e of d.echoes) {
            const [cost, set] = String(e.c).split('-'); add(used, (set || '').trim());
            if (mains[+cost]) { const name = fixMainStatName(String(e.m).split(',')[0]); if (MAIN_NAME_LIST.includes(name)) { add(mains[+cost], name); mainTotal[+cost]++; } }
          }
          const major = [...used].sort((a, b) => b[1] - a[1])[0];
          if (major && major[1] >= 3) add(sets, major[0]);
          const s = statsOf(d);
          for (const k in s) { (values[k] = values[k] || []).push(s[k]); if (rank < five) best[k] = (best[k] || 0) + s[k] / five; }
        });
        const median = {};
        for (const k in values) { const v = values[k].sort((a, b) => a - b), zero = n - v.length, mid = n >> 1; median[k] = mid < zero ? 0 : v[mid - zero]; }
        const q = (p) => (t.echo.length ? t.echo[Math.min(t.echo.length - 1, Math.floor(t.echo.length * p))] : 0);
        return { n, bins, chains: chains.map((c) => c / n), median, best, echo: { p50: q(.5), p75: q(.75), p90: q(.9) }, weapons: top(weapons, 6, n), sets: top(sets, 5, n),
          mains: Object.fromEntries([4, 3, 1].map((c) => [c, top(mains[c], 4, mainTotal[c] || 1)])), builds: mode === 'ww' ? [] : builds(role).map((b) => b.name), topScore: t.score[t.order[0]] || 0 };
      },
      /* 名次算法和舊版 calculateLocalRankInfo 相同：自己在庫裡的那筆不算，用目前分數去排 */
      async place({ role, uid, score, mode }) {
        const t = await table(role, 0, mode);
        if (!t) return null;
        let above = 0, others = 0;
        for (let i = 0; i < t.g.n; i++) if (!uid || t.g.uid[i] !== uid) { others++; if (t.score[i] > score) above++; }
        return { rank: above + 1, total: others + 1 };
      },
      async page({ role, build, offset, limit, find, weapon, mode, also = [] }) {
        const t = await table(role, build, mode);
        if (!t) return { rows: [], total: 0 };
        const needle = String(find || '').trim().toLowerCase(), named = new Set(also), hits = [];
        t.order.forEach((i, rank) => { if ((!needle || t.g.player[i].toLowerCase().includes(needle) || t.g.uid[i] === needle || named.has(t.g.uid[i])) && (!weapon || canon(meta.dict[t.g.weapon[i]]) === weapon)) hits.push([i, rank]); });
        return { total: hits.length, rows: hits.slice(offset, offset + limit).map(([i, rank]) => ({ ...unpack(role, i), url: t.g.img && t.g.img[i] ? IMG + t.g.img[i] : '', rank: rank + 1, score: t.score[i], pct: t.pct[i] })) };
      },
    };
    onmessage = async ({ data }) => {
      try { postMessage({ id: data.id, result: await methods[data.method](data) }); }
      catch (e) { postMessage({ id: data.id, error: String((e && e.message) || e) }); }
    };
  }

  let worker = null, seq = 0;
  const waiting = new Map(), rank = { info: null, error: '', loading: false, progress: null };
  function start() {
    const functions = [rank_calcSingleEntry, rank_calcTheoreticalMax, rank_getGrading, rank_processWeights, safeSplit, fixMainStatName, levenshtein, parseCloudSubs, ww_role, ww_calc, ww_score];
    const source = `'use strict';const g_lang='zh';let rank_weights={};const RANK_MAX_VALS=${JSON.stringify(RANK_MAX_VALS)},MAIN_NAME_LIST=${JSON.stringify(MAIN_NAME_LIST)},WW_MAIN=${JSON.stringify(WW_MAIN)};let WW={roles:{}};\n${functions.join('\n')}\n(${body})();`;
    worker = new Worker(URL.createObjectURL(new Blob([source], { type: 'text/javascript' })));
    worker.onmessage = ({ data }) => {
      if (data.event === 'progress') { rank.progress = data; if (GZ.hooks.rankProgress) GZ.hooks.rankProgress(data); return; }
      if (data.event === 'ready') { rank.info = data.info; rank.mine().catch(() => {}); if (GZ.hooks.rankReady) GZ.hooks.rankReady(); return; }
      const job = waiting.get(data.id);
      waiting.delete(data.id);
      if (data.error) job.reject(new Error(data.error)); else job.resolve(data.result);
    };
    worker.onerror = (e) => { for (const job of waiting.values()) job.reject(new Error(e.message || 'Worker error')); waiting.clear(); };
  }
  function ask(method, args = {}) {
    if (!worker) start();
    return new Promise((resolve, reject) => { const id = ++seq; waiting.set(id, { resolve, reject }); worker.postMessage({ mode: GZ.ww.mode, ...args, id, method }); });
  }
  let job = null;
  rank.load = (force) => {
    if (job) return job;
    if (rank.info && !force) return Promise.resolve(rank.info);
    rank.loading = true; rank.error = '';
    return (job = ask('ensure', { url: GZ.api('getRankInitData'), force })
      .then(async (info) => { rank.info = info; await rank.mine().catch(() => {}); return info; }, (e) => { rank.error = e.message; throw e; })
      .finally(() => { job = null; rank.loading = false; rank.progress = null; }));
  };
  rank.ask = ask;
  /* 這個 UID 在雲端的最新紀錄併進存著的排行；fresh＝剛上傳成功的那筆，一定換上 */
  rank.mine = async (fresh) => {
    const uid = fresh ? String(fresh.global.uid) : GZ.uid(), best = new Map();
    if (!rank.info || !/^\d{9}$/.test(uid)) return;
    for (const h of fresh ? [fresh] : GZ.history()) if (String(h.global.uid) === uid && (fresh || h.uploadStatus === 'success') && !GZ.isLocal(h)) { const had = best.get(h.global.role); if (!had || GZ.timeOf(h) > GZ.timeOf(had)) best.set(h.global.role, h); }
    const list = [...best.values()].map((h) => ({ uid, role: h.global.role, player: String(h.global.player || ''), weapon: h.global.weapon, chain: h.chains.filter(Boolean).length, url: String(h.url || ''), ts: fresh ? Date.now() : GZ.timeOf(h), fresh: !!fresh,
      echoes: h.echoes.map((e) => ({ c: String(e.cost || ''), m: e.main2 ? `${e.main1},${e.main2}` : String(e.main1 || ''), s: (e.subs || []).map((s) => s.name + s.val).join(',') })) }));
    if (!list.length) return;
    const got = await ask('mine', { list });
    if (got.changed) { rank.info = got.info; GZ.clearRankCache(); GZ.hooks.refresh(); }
  };
  rank.alias = (map) => ask('alias', { map });
  rank.wwuid = (data) => ask('wwuid', { data });
  rank.custom = (map, name) => ask('custom', { map, name });
  GZ.rank = rank;
})();

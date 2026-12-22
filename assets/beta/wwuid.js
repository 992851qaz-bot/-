/* WWUID 評分：和 HUD 的 wwuid_engine.score_echo 同一套算法（主詞條＋副詞條，單顆 50 分、五顆 250 分）。
   ww_ 開頭的函式也會放進排行的背景執行緒，只能用參數、WW、WW_MAIN 和 core.js 的 levenshtein。 */
let WW = { roles: {}, weapons: {}, sets: {}, grades: [] };
const WW_MAIN = { // 滿級主詞條；網頁紀錄的 main2 是固定副屬性，不是主詞條數值
  4: { 暴擊: 22, 暴擊傷害: 44, 攻擊: 33, 生命: 33, 防禦: 41.8, 治療效果加成: 26.4 },
  3: { 攻擊: 30, 生命: 30, 防禦: 38, 共鳴效率: 32 },
  1: { 攻擊: 18, 生命: 22.8, 防禦: 18 },
};
function ww_role(name) {
  const cache = WW.found || (WW.found = {});
  if (name in cache) return cache[name];
  const rover = { 光: '衍射', 暗: '湮滅', 風: '氣動', 電: '導電' }[(/^漂泊者\W*([光暗風電])$/.exec(name) || [])[1]];
  const plain = (s) => String(s || '').replace(/[·‧・()（）\s]/g, '').replace(/裡/g, '里').replace(/鑑/g, '鑒');
  const want = plain(rover ? '漂泊者' + rover : name), keys = Object.keys(WW.roles);
  const hit = keys.find((k) => plain(k) === want || plain(WW.roles[k].sc) === want) || (want.length >= 3 && !want.startsWith('漂泊者') && keys.find((k) => plain(k).length === want.length && levenshtein(plain(k), want) === 1));
  return (cache[name] = hit || '');
}
/* 有些角色會依共鳴鏈或套裝換權重 */
function ww_calc(role, chain, set) {
  const r = WW.roles[ww_role(role)];
  if (!r) return null;
  const rule = r.when.find(([key, value]) => (key === 'chain' ? value === chain : value === set));
  return { ...(r.calc[rule && rule[2]] || r.calc.calc), el: r.el };
}
function ww_score(cost, main1, subs, calc) {
  const c = calc.max[cost] ? cost : '1', max = calc.max[c], table = calc.main[c], name = String(main1 || '').replace(/百分比|%/g, '');
  let main = 0;
  if (c === '3' && name.endsWith('傷害加成')) { if (!/^(冷凝|熱熔|導電|氣動|衍射|湮滅)/.test(name) || name.startsWith(calc.el)) main = (table.屬性傷害加成 || 0) * 30; }
  else main = (table[/^(攻擊|生命|防禦)$/.test(name) ? name + '百分比' : name] || 0) * (WW_MAIN[c][name] || 0);
  if (name) main += c === '1' ? (table.生命 || 0) * 2280 : (table.攻擊 || 0) * (c === '4' ? 150 : 100);
  let raw = main, count = 0;
  for (const [key, value] of subs) { const w = calc.sub[key] || 0; raw += w * value; if (w > 0) count++; }
  const percent = raw / max;
  return { points: Math.floor(percent * 50 * 100) / 100, pct: percent * 100, main: (main / max) * 50, count };
}

(function () {
  'use strict';
  const KEY = 'gzbeta_score', CDN = 'https://cdn.jsdelivr.net/gh/MoonShadow1976/';
  const saved = () => { try { const v = localStorage.getItem(KEY); return v === 'ww' || v === 'zh' ? v : ''; } catch (e) { return ''; } };
  const icon = (dir, name) => `${CDN}WutheringWavesUID@master/WutheringWavesUID/utils/texture2d/${dir}/${encodeURIComponent(name)}.png`;
  let job = null, setNames = null;
  GZ.ww = {
    ready: false, asked: () => !!saved(), mode: saved() || 'zh',
    choose(mode) { this.mode = mode; try { localStorage.setItem(KEY, mode); } catch (e) { /* 無法儲存就只在這次有效 */ } },
    load: () => job || (job = fetch('assets/beta/wwuid.json?v=1').then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then((d) => { WW = d; GZ.ww.ready = true; }).catch((e) => { job = null; throw e; })),
    has: (role) => !!ww_role(role),
    /* GAME ZH 沒有的圖：WWUID 的角色頭像和套裝圖示 */
    avatar(role) { const r = WW.roles[ww_role(role)]; return r ? `${CDN}WutheringWaves_OverSea_StaticAssets@main/data/resource/waves_avatar/role_head_${r.id}.png` : ''; },
    setIcon(set) { setNames = setNames && setNames.from === WW ? setNames : { from: WW, map: Object.fromEntries(Object.entries(WW.sets).map(([sc, tc]) => [tc, sc])) }; const sc = WW.sets[set] ? set : setNames.map[set]; return sc ? icon('attribute_effect', 'attr_' + sc) : ''; },
  };
})();

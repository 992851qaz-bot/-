/* 介面的英文：GZ.T 沒附英文的字，畫到畫面上之前在這裡換掉。規則和手機版 say.js、電腦版 app/core/say.py 相同，改一邊要改其他邊。
   由 lang.js 在英文介面時載入，window.EN 是對照表。 */
(() => {
  const EN = window.EN; window.SAY = (s) => s;
  if (!EN) return;
  const M = { '。': '. ', '，': ', ', '、': ', ', '：': ': ', '；': '; ', '（': ' (', '）': ')', '「': '"', '」': '"', '！': '! ', '？': '? ', '／': '/', '＋': ' + ', '＝': ' = ', '　': ' · ', '～': '-', '＞': ' > ', '％': '%', '【': '[', '】': ']' };
  const CUTS = ['\n', '。！？', '；', '・', '：', '，（）「」【】', '、＋＝', '·', ' 　/／>＞→-()'], HAN = /[\u4e00-\u9fff]/, H = /[\u4e00-\u9fff]/g, ANY = /[\u4e00-\u9fff。，、：；（）「」！？／＋＝　～＞％【】]/;
  const LISTS = [' · ', '>', '＞', '　', '・', '、', '＋'];
  const ONE = /(?<![\d.,/+\-−×])1 (team|slot|pull|roll|friend|day|week|account|character|record|modifier|item|screenshot|Echo|tap|stat|substat|update)(?:e?s)\b/g;
  const left = (s) => (s.match(H) || []).length, T = new Map(Object.entries(EN.t)), cache = new Map();
  const forms = EN.f.map(([zh, en]) => { const p = zh.split('{}'); return { p, en, w: p.join('').length + 2 * left(zh), firm: left(zh) >= 3, re: null }; }).sort((a, b) => b.w - a.w || a.p.length - b.p.length);
  const long = {}; for (const k of T.keys()) if (k.length >= 2 && left(k) === k.length) (long[k[0]] = long[k[0]] || []).push(k); for (const k in long) long[k].sort((a, b) => b.length - a.length);
  const match = (f, s) => { let at = 0; for (const p of f.p) { at = s.indexOf(p, at); if (at < 0) return null; at += p.length; } f.re = f.re || (f.p.slice(1, -1).includes('') ? [1, 0] : [0]).map((d) => new RegExp('^' + f.p.map((x, i) => (i ? d && i > 1 && !f.p[i - 1] ? '(\\d[\\d.,]*)' : '([^]*?)' : '') + x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('') + '$')); for (const e of f.re) { const m = e.exec(s); if (m) return m.slice(1); } return null; };
  const fill = (en, v) => { let n = 0; return en.replace(/\{(\d?)\}/g, (_, d) => v[d === '' ? n++ : +d] ?? ''); };
  const whole = (text, deep) => { const core = text.trim(); if (!core) return text; const h = text.indexOf(core); return text.slice(0, h) + turn(core, deep) + text.slice(h + core.length); };
  const words = (s) => { const out = []; let at = 0; while (at < s.length) { const w = (long[s[at]] || []).find((x) => s.startsWith(x, at)); if (!w) return null; out.push(T.get(w).trim()); at += w.length; } return out.join(' '); };
  function turn(s, deep) {
    if (T.has(s)) return T.get(s);
    if (!HAN.test(s)) { const t = [...s].map((c) => M[c] || c).join(''); return M[s[s.length - 1]] ? t : t.trimEnd(); }
    const wan = /^(\d+(?:\.\d+)?)萬$/.exec(s); if (wan) { const v = wan[1] * 10; return v >= 1000 ? (v / 1000).toFixed(2) + 'M' : v.toFixed(1) + 'K'; }
    let best = s, rest = left(s); const offer = (t) => { const n = left(t); if (n < rest) { best = t; rest = n; } };
    if (s.includes('\n')) return s.split('\n').map((x) => whole(x, deep)).join('\n');
    const split = (cut) => {
      let out = '', from = 0;
      for (let i = 0; i <= s.length; i++) if (i === s.length || cut.includes(s[i])) { if (i > from) out += whole(s.slice(from, i), deep + 1); if (i < s.length) out += s[i] === '·' ? ' - ' : M[s[i]] || s[i]; from = i + 1; }
      return out.replaceAll('  (', ' (').replace(/ +([,.:;])/g, '$1').trimEnd();
    };
    if (deep < 6 && s.length <= 500) {
      const at = s.indexOf('。'); if (at >= 0 && at < s.length - 1) { const t = s.match(/[^。]+。?|。/g).map((x) => { const y = whole(x, deep + 1); return y.endsWith(' ') ? y : y + ' '; }).join('').trimEnd(); if (!left(t)) return t; }
      for (const c of LISTS) if (s.includes(c)) { const t = s.split(c).map((x) => whole(x, deep + 1)).join(M[c] || c).replace(/ +([,.:;])/g, '$1').trimEnd(); if (!left(t)) return t; }
      for (const f of forms) { const v = match(f, s); if (!v || (!f.firm && v.some((x) => /[，。；]/.test(x)))) continue; const t = fill(f.en, v.map((x) => whole(x, deep + 1))); if (!left(t)) return t; if (f.firm) offer(t); }
    }
    for (const cut of CUTS) if ([...s].some((c) => cut.includes(c))) { offer(split(cut)); if (!rest) return best; break; }
    return left(s) === s.length ? words(s) ?? best : best;
  }
  const say = window.SAY = (s) => {
    if (typeof s !== 'string' || !ANY.test(s)) return s;
    let r = cache.get(s); if (r === undefined) { r = whole(s.replaceAll('\u00A0', ' '), 0).replace(ONE, '1 $1').replace(/ +([,;)])/g, '$1').replace(/(?<=\S) {2,}(?=\S)/g, ' '); if (cache.size > 4000) cache.clear(); cache.set(s, r); }
    return r;
  };
  if (typeof document === 'undefined') return;
  document.documentElement.classList.add('en');
  // 中文不用空格，換成英文後和旁邊的粗體字之間要補一格
  const NEAR = /^(B|STRONG|EM|SMALL|SPAN|A)$/, text = (n) => {
    const s = n.data; if (!ANY.test(s) || n.parentNode?.closest?.('[data-raw],textarea,script,style')) return;
    let t = say(s); if (t === s) return;
    const p = n.previousSibling, x = n.nextSibling;
    if (n.parentNode?.nodeName === 'OPTION' && !n.parentNode.hasAttribute('value')) n.parentNode.setAttribute('value', s.trim());  // 選單的值仍是繁中，只換看到的字
    if (p && NEAR.test(p.nodeName) && /^[\w"(+]/.test(t)) t = ' ' + t;
    if (x && NEAR.test(x.nodeName) && /[\w",.:;)%]$/.test(t)) t += ' ';
    n.data = t;
  };
  const ATTR = ['aria-label', 'placeholder', 'title', 'alt'];
  const attrs = (e) => { for (const a of ATTR) { const v = e.getAttribute(a); if (v && ANY.test(v)) { const t = say(v); if (t !== v) e.setAttribute(a, t); } } };
  const walk = (n) => { if (n.nodeType === 3) return text(n); if (n.nodeType !== 1) return; attrs(n); n.querySelectorAll('[aria-label],[placeholder],[title],[alt]').forEach(attrs); const w = document.createTreeWalker(n, 4); const l = []; while (w.nextNode()) l.push(w.currentNode); l.forEach(text); };
  new MutationObserver((list) => { for (const m of list) if (m.type === 'childList') m.addedNodes.forEach(walk); else if (m.type === 'characterData') text(m.target); else attrs(m.target); }).observe(document.documentElement, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTR });
  walk(document.documentElement);
  const C = CanvasRenderingContext2D.prototype, draw = C.fillText, size = C.measureText;
  C.fillText = function (s, ...a) { return draw.call(this, say(String(s)), ...a); };
  C.measureText = function (s) { return size.call(this, say(String(s))); };
})();

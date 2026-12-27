/* 介面語言。要在 core.js 之前載入：core.js 一開始就讀 localStorage 的 ww_lang。
   順序：網址 ?lang=en|zh → 首頁或設定裡選過的語言（兩邊都會寫 gamezh.lang）→ 以前在這頁選的 → 瀏覽器語言（不是中文就用英文）。
   大部分文字在程式裡已附中英兩份（GZ.T）；其餘的（傷害表、招式、武器、錯誤訊息）由 say.js 查 en.json 換掉。
   en.json 只有英文才下載；新增中文字後用 GameZH_HUD/tools/add_words.py 併進去。 */
(function () {
  'use strict';
  const get = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const put = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* 無痕模式：這次有效就好 */ } };
  const asked = /[?&]lang=(en|zh)\b/i.exec(location.search);
  const first = (navigator.languages || [navigator.language || 'zh'])[0] || 'zh';
  const lang = (asked && asked[1].toLowerCase()) || get('gamezh.lang') || get('ww_lang') || (/^zh/i.test(first) ? 'zh' : 'en');
  if (get('ww_lang') !== lang) put('ww_lang', lang);
  document.documentElement.lang = lang === 'en' ? 'en' : 'zh-Hant-TW';
  let loading = null;
  const english = () => (loading = loading || fetch('assets/beta/en.json?v=22').then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).then((o) => new Promise((ok, no) => {
    const t = Object.assign({}, o.names, o.say);
    window.EN = { t: Object.fromEntries(Object.entries(t).filter(([k]) => !k.includes('{}'))), f: Object.entries(t).filter(([k]) => k.includes('{}')) };
    const s = document.createElement('script'); s.src = 'assets/beta/say.js?v=22'; s.onload = ok; s.onerror = no; document.head.appendChild(s);
  })).catch((e) => { loading = null; console.warn('[lang]', e); }));
  /* 切換：換成英文直接補上；換回中文時畫面上的字已經被換掉，重新載入最乾淨 */
  window.GZ_LANG = { set(value) { put('ww_lang', value); put('gamezh.lang', value); if (window.GZ_SHARE_URL) window.GZ_SHARE_URL(value); if (value === 'en') return english(); if (window.EN) location.reload(); return null; } };
  if (lang === 'en') { document.title = 'Wuthering Waves Echo scoring - GAMEZH'; english(); if (window.GZ_SHARE_URL) window.GZ_SHARE_URL('en'); /* 網址列換成有英文縮圖的分享網址 */ }
}());

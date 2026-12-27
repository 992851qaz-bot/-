/* 分享網址跟著語言走：英文時網址列變成 en.html、echo-en.html、exe-en.html、app-en.html，
   貼到 Discord、X 等平台會出現英文標題與縮圖；中文時是原本的網址。
   只改網址列，不重新載入。要在讀取 ?lang= 的程式之後呼叫 GZ_SHARE_URL('en' | 'zh')。 */
(function () {
  'use strict';
  var EN = { '': 'en', index: 'en', echo: 'echo-en', exe: 'exe-en', app: 'app-en' };
  var ZH = { en: '', 'echo-en': 'echo', 'exe-en': 'exe', 'app-en': 'app' };
  window.GZ_SHARE_URL = function (lang) {
    try {
      var u = new URL(location.href), m = /([^\/]*)$/.exec(u.pathname)[1], name = m.replace(/\.html$/, '');
      var to = lang === 'en' ? EN[name] : ZH[name];
      if (to !== undefined) u.pathname = u.pathname.slice(0, u.pathname.length - m.length) + (to ? to + '.html' : '');
      else if (!(name in EN) && !(name in ZH)) return false;
      if (lang === 'en') u.searchParams.delete('lang'); else u.searchParams.set('lang', 'zh');
      if (u.href !== location.href) history.replaceState(history.state, '', u.href);
      return true;
    } catch (e) { return false; }
  };
})();

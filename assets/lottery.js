/* GAMEZH 鳴潮 4.0 開服慶抽獎：活動頁互動與網站回報
 * 表單送到 Cloudflare Worker 的 /api/lottery，由伺服器驗證後轉給 Discord。
 * Discord Webhook 只存在 Cloudflare 的加密變數裡，這個檔案和網頁原始碼都看不到。
 */
(function () {
  var onWorker = /(^|\.)992851qaz\.workers\.dev$/.test(location.hostname);
  var API = onWorker ? '/api/lottery' : 'https://www.992851qaz.workers.dev/api/lottery';
  var OPEN_AT = Date.parse('2026-12-12T00:00:00+08:00');
  var CLOSE_AT = Date.parse('2027-01-01T00:00:00+08:00');
  var FIRST_CLOSE = Date.parse('2026-12-20T00:00:00+08:00');
  var PROFILE_KEY = 'gamezh.lottery.profile';
  var SENT_KEY = 'gamezh.lottery.sent';
  var TYPES = {
    basic: { label: '① 基本參加', shot: true, hint: '聲骸評分截圖，要看得到工具介面和遊戲 UID' },
    share: { label: '② 社群分享', shot: true, hint: '貼文截圖，要看得到讚數（滿 20 讚）' },
    survey: { label: '③ 填寫問卷', shot: true, hint: '問卷填完後的完成畫面' },
    other: { label: '⑤ 其他／補件', shot: false, hint: '依公告需要的截圖（選填）' }
  };
  var ERR = {
    closed: '目前不在網站回報開放時間（12/12 00:00 ～ 12/31 23:59）。',
    captcha: '人機驗證沒有通過，請重新驗證後再送出。',
    rate: '送出太頻繁了，請等 30 秒再試。',
    daily: '今天這個網路或這個 UID 的送出次數已達上限，請明天再試，或改到 Discord 留言回報。',
    image: '只接受 JPG、PNG、WebP 圖片。',
    files: '最多 2 張圖片。',
    'file size': '圖片太大了，請換一張或裁切後再上傳。',
    'too large': '圖片太大了，請換一張或裁切後再上傳。',
    origin: '請從 GAMEZH 官方網站送出。'
  };
  var FIELD = {
    nickname: '請填群組暱稱（32 字以內）。', discord: '請填 Discord 帳號。', uid: 'UID 要是 8～10 位數字。',
    inviter: '邀請人暱稱太長了。', platform: '請選擇發文平台。', post_url: '貼文連結格式不正確，要是 https:// 開頭的網址。',
    note: '備註太長了（300 字以內）。', shot: '這一項需要附上截圖。', type: '請選擇回報項目。'
  };

  var $ = function (id) { return document.getElementById(id); };
  function ls(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function fmt(ms) { var d = new Date(ms); return (d.getMonth() + 1) + '/' + d.getDate() + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }

  // ---------- 時程與狀態 ----------
  function left(t) { var d = Math.floor((t - Date.now()) / 864e5); return d < 1 ? '今天截止' : '剩 ' + d + ' 天截止'; }
  function paintStatus() {
    var now = Date.now(), el = $('status');
    if (!el) return;
    if (now < OPEN_AT) { el.textContent = '12/12 00:00 開跑，敬請期待'; el.classList.add('off'); }
    else if (now < FIRST_CLOSE) { el.textContent = '進行中・第一波（MyCard）' + left(FIRST_CLOSE) + '，12/20 21:00 開獎'; }
    else if (now < CLOSE_AT) { el.textContent = '進行中・第二波（鍵帽、徽章）' + left(CLOSE_AT) + '，1/2 21:00 開獎'; }
    else { el.textContent = '活動已截止，1/2 21:00 第二波開獎'; el.classList.add('off'); }

    var items = document.querySelectorAll('#tl li'), nowIdx = -1;
    for (var i = 0; i < items.length; i++) if (Date.parse(items[i].getAttribute('data-at')) <= now) nowIdx = i;
    for (var j = 0; j < items.length; j++) {
      items[j].classList.toggle('done', j < nowIdx);
      items[j].classList.toggle('now', j === nowIdx);
    }
  }

  // ---------- 表單 ----------
  var form = $('lf'), files = [], openedAt = Date.now(), tsWidget = null, tsToken = '', needCaptcha = false, sending = false;

  function curType() { var r = form.querySelector('input[name=type]:checked'); return r ? r.value : 'basic'; }
  function applyType() {
    var t = curType(), meta = TYPES[t];
    var blocks = form.querySelectorAll('[data-for]');
    for (var i = 0; i < blocks.length; i++) blocks[i].hidden = blocks[i].getAttribute('data-for') !== t;
    $('shotReq').hidden = !meta.shot;
    $('shotHint').textContent = meta.hint;
  }

  function setMsg(text, kind) { var m = $('msg'); m.textContent = text || ''; m.className = 'msg' + (kind ? ' ' + kind : ''); }
  function canSubmit() {
    $('submit').disabled = sending || !$('agree').checked || (needCaptcha && !tsToken);
  }

  // 圖片：縮到長邊 2000px、轉 JPEG（順便去掉 EXIF 拍攝資訊），失敗就用原檔
  function compress(file) {
    return new Promise(function (resolve) {
      if (!/^image\/(jpeg|png|webp)$/.test(file.type)) return resolve(null);
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () {
        var max = 2000, w = img.naturalWidth, h = img.naturalHeight, k = Math.min(1, max / Math.max(w, h));
        var c = document.createElement('canvas'); c.width = Math.round(w * k); c.height = Math.round(h * k);
        var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        c.toBlob(function (b) { resolve(b && b.size < file.size * 1.2 ? b : file); }, 'image/jpeg', 0.88);
      };
      img.onerror = function () { URL.revokeObjectURL(url); resolve(null); };
      img.src = url;
    });
  }

  function renderThumbs() {
    var box = $('thumbs'); box.innerHTML = '';
    files.forEach(function (f, i) {
      var d = document.createElement('div'), im = document.createElement('img'), b = document.createElement('button');
      im.src = f.preview; im.alt = '截圖 ' + (i + 1);
      b.type = 'button'; b.textContent = '×'; b.setAttribute('aria-label', '移除截圖 ' + (i + 1));
      b.onclick = function () { URL.revokeObjectURL(f.preview); files.splice(i, 1); renderThumbs(); };
      d.appendChild(im); d.appendChild(b); box.appendChild(d);
    });
  }

  function addFiles(list) {
    var arr = Array.prototype.slice.call(list || []);
    if (!arr.length) return;
    setMsg('處理圖片中…');
    var room = 2 - files.length;
    if (arr.length > room) setMsg('最多 2 張圖片，多的已略過。', 'err');
    Promise.all(arr.slice(0, Math.max(0, room)).map(compress)).then(function (out) {
      var bad = 0;
      out.forEach(function (b) {
        if (!b) { bad++; return; }
        if (b.size > 4 * 1024 * 1024) { bad++; return; }
        files.push({ blob: b, preview: URL.createObjectURL(b) });
      });
      renderThumbs();
      setMsg(bad ? '有 ' + bad + ' 張圖片格式不支援或太大，已略過（只收 JPG、PNG、WebP）。' : '', bad ? 'err' : '');
    });
  }

  function loadProfile() {
    try {
      var p = JSON.parse(ls(PROFILE_KEY) || '{}');
      ['nickname', 'discord', 'uid'].forEach(function (k) { if (p[k] && !$(k).value) $(k).value = p[k]; });
    } catch (e) { /* 沒存過 */ }
  }
  function sentList() { try { return JSON.parse(ls(SENT_KEY) || '[]'); } catch (e) { return []; } }
  function renderSent() {
    var list = sentList(), ul = $('sent');
    if (!list.length) { ul.innerHTML = '<li><span>還沒有回報紀錄</span></li>'; return; }
    ul.innerHTML = list.slice(-8).reverse().map(function (r) {
      return '<li>' + esc((TYPES[r.type] || {}).label || r.type) + '<span>UID ' + esc(r.uid) + '・' + esc(fmt(r.at)) + '</span></li>';
    }).join('');
  }

  function validate() {
    var t = curType(), bad = null;
    ['nickname', 'discord', 'uid', 'platform', 'post_url'].forEach(function (k) { $(k).classList.remove('bad'); });
    var nick = $('nickname').value.trim(), dc = $('discord').value.trim(), uid = $('uid').value.trim();
    if (!nick || nick.length > 32) bad = bad || 'nickname';
    if (dc.length < 2) bad = bad || 'discord';
    if (!/^\d{8,10}$/.test(uid)) bad = bad || 'uid';
    if (t === 'share') {
      if (!$('platform').value) bad = bad || 'platform';
      var u = $('post_url').value.trim();
      if (u && !/^https?:\/\/\S+$/i.test(u)) bad = bad || 'post_url';
    }
    if (TYPES[t].shot && !files.length) bad = bad || 'shot';
    if (bad) {
      if ($(bad) && bad !== 'shot') { $(bad).classList.add('bad'); $(bad).focus(); }
      else $('drop').focus && $('drop').scrollIntoView({ block: 'center' });
      setMsg(FIELD[bad], 'err');
      return false;
    }
    return true;
  }

  function submit(e) {
    e.preventDefault();
    if (sending) return;
    if (!validate()) return;
    var t = curType(), fd = new FormData();
    fd.append('type', t);
    fd.append('nickname', $('nickname').value.trim());
    fd.append('discord', $('discord').value.trim());
    fd.append('uid', $('uid').value.trim());
    if (t === 'basic') fd.append('inviter', $('inviter').value.trim());
    if (t === 'share') { fd.append('platform', $('platform').value); fd.append('post_url', $('post_url').value.trim()); }
    fd.append('note', $('note').value.trim());
    fd.append('website', form.querySelector('[name=website]').value);
    fd.append('elapsed', String(Date.now() - openedAt));
    if (tsToken) fd.append('cf-turnstile-response', tsToken);
    files.forEach(function (f, i) { fd.append('shot', f.blob, 'shot' + (i + 1) + '.jpg'); });

    sending = true; canSubmit(); setMsg('送出中…');
    fetch(API, { method: 'POST', body: fd, mode: 'cors', credentials: 'omit' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { return { status: r.status, j: j }; }); })
      .then(function (res) {
        if (res.status === 200 && res.j.ok) {
          ls(PROFILE_KEY, JSON.stringify({ nickname: $('nickname').value.trim(), discord: $('discord').value.trim(), uid: $('uid').value.trim() }));
          var list = sentList(); list.push({ type: t, uid: $('uid').value.trim(), at: Date.now() }); ls(SENT_KEY, JSON.stringify(list.slice(-30)));
          renderSent();
          files.forEach(function (f) { URL.revokeObjectURL(f.preview); }); files = []; renderThumbs();
          $('note').value = ''; $('inviter').value = ''; $('post_url').value = '';
          setMsg('已送出「' + TYPES[t].label + '」！主辦核對後會在群內公布，不用重複回報同一項。', 'ok');
        } else {
          var j = res.j || {};
          var text = j.error === 'field' ? FIELD[j.field] : ERR[j.error];
          setMsg(text || '目前無法送出，請稍後再試，或改到 Discord 活動貼文留言回報。', 'err');
        }
      })
      .catch(function () { setMsg('連線失敗，請檢查網路後再試，或改到 Discord 活動貼文留言回報。', 'err'); })
      .then(function () {
        sending = false;
        if (tsWidget !== null && window.turnstile) { tsToken = ''; window.turnstile.reset(tsWidget); } // token 只能用一次
        canSubmit();
      });
  }

  // ---------- 人機驗證（Cloudflare Turnstile，主辦設定後才會出現） ----------
  function loadTurnstile(sitekey) {
    needCaptcha = true; canSubmit();
    window.gzTurnstileReady = function () {
      tsWidget = window.turnstile.render('#ts', {
        sitekey: sitekey, action: 'lottery', theme: 'dark', language: 'zh-tw',
        callback: function (tok) { tsToken = tok; canSubmit(); },
        'expired-callback': function () { tsToken = ''; canSubmit(); },
        'error-callback': function () { tsToken = ''; canSubmit(); setMsg('人機驗證載入失敗，請重新整理頁面。', 'err'); }
      });
    };
    var s = document.createElement('script');
    s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=gzTurnstileReady';
    s.async = true; s.defer = true;
    document.head.appendChild(s);
  }

  function closeForm(text) {
    $('formSlot').innerHTML = '<div class="closed">' + esc(text) + '<br><br>仍可到 <a class="y" href="https://discord.gg/WWewHKwMwa" target="_blank" rel="noopener">Discord 活動貼文</a> 查看最新公告。</div>';
  }

  function init() {
    paintStatus(); setInterval(paintStatus, 60000);
    if (!form) return;
    renderSent(); loadProfile(); applyType();
    var radios = form.querySelectorAll('input[name=type]');
    for (var i = 0; i < radios.length; i++) radios[i].addEventListener('change', function () { applyType(); setMsg(''); });
    $('agree').addEventListener('change', canSubmit);
    $('shot').addEventListener('change', function () { addFiles(this.files); this.value = ''; });
    var drop = $('drop');
    ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); }); });
    drop.addEventListener('drop', function (e) { addFiles(e.dataTransfer && e.dataTransfer.files); });
    drop.setAttribute('tabindex', '0');
    drop.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('shot').click(); } });
    $('uid').addEventListener('input', function () { this.value = this.value.replace(/\D/g, '').slice(0, 10); });
    form.addEventListener('submit', submit);

    var now = Date.now();
    if (now < OPEN_AT) return closeForm('網站回報會在 12/12 00:00 開放。');
    if (now >= CLOSE_AT) return closeForm('網站回報已在 12/31 23:59 截止，感謝參加！');

    // 先問伺服器：回報功能還沒上線或暫時連不到時，先收起表單，請大家改用 Discord 留言
    var slot = $('formSlot');
    slot.hidden = true;
    var wait = document.createElement('div'); wait.className = 'closed'; wait.textContent = '回報表單載入中…';
    slot.parentNode.insertBefore(wait, slot);
    fetch(API, { method: 'GET', mode: 'cors', credentials: 'omit' })
      .then(function (r) { if (!r.ok) throw new Error('http ' + r.status); return r.json(); })
      .then(function (c) {
        wait.remove(); slot.hidden = false;
        if (!c || c.open !== true) return closeForm('網站回報目前沒有開放。');
        if (c.sitekey) loadTurnstile(c.sitekey);
      })
      .catch(function () {
        wait.remove(); slot.hidden = false;
        closeForm('網站回報準備中，現在請先到 Discord 活動貼文留言回報（方式 A），一樣算數。');
      });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

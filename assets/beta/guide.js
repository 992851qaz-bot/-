/* 新手引導：圖片網址怎麼來。首頁、#/guide 頁面、貼錯網址時的對話框共用同一份步驟。
   步驟以舊版教學為準；畫面是用 HTML 畫的示意，不是截圖 */
(function () {
  'use strict';
  const { T, ui } = GZ;
  const { esc, icon, dialog, toast } = ui;
  const DC = 'https://discord.com/invite/WWewHKwMwa', VIDEO = 'https://www.youtube.com/watch?v=wzvBDcjTyRk&t=24s', HOST = 'wutheringwaves-dc.kurogames-global.com', SAMPLE = `https://${HOST}/back/…/….jpeg`;
  let device = matchMedia('(pointer: coarse)').matches ? 'phone' : 'pc';
  const cmd = (zh, en) => { const c = T(zh, en); return `<button type="button" class="cmd" data-act="gd-copy" data-text="${c}" title="${T('點一下複製', 'Tap to copy')}">${c}</button>`; };
  const bot = (body) => `<div class="dcm" aria-hidden="true"><i class="dcav">W</i><div><b>WuWa Bot</b> <em>${T('應用程式', 'APP')}</em>${body}</div></div>`;
  const typed = (zh, en, rest = '') => `<div class="dci" aria-hidden="true"><b>${T(zh, en)}</b>${rest}</div>`;
  const pic = '<div class="dcp"><i></i><span></span><span></span><span></span><span></span><span></span></div>';
  function steps() {
    const phone = device === 'phone';
    return [
      [T('加入 GAME ZH 的 Discord 群', 'Join the GAME ZH Discord server'), T('WuWa Bot 是 Discord 上的機器人，角色圖由它產生。進群後打開機器人頻道，不用下載任何程式，用瀏覽器也能開。', 'WuWa Bot runs on Discord and makes the character images. Open the bot channel after joining.'),
        `<a class="btn pri" href="${DC}" target="_blank" rel="noopener">${icon('out')}${T('加入 Discord', 'Join Discord')}</a>`, `<div class="dcm" aria-hidden="true"><div><b># ${T('機器人頻道', 'bot-channel')}</b><p>${T('在這裡輸入指令', 'Type commands here')}</p></div></div>`],
      [T('綁定你的遊戲帳號', 'Link your game account'), T(`在聊天框輸入 ${cmd('/綁定', '/bind')}，照機器人的指示完成。只要做一次。`, `Type ${cmd('/綁定', '/bind')} and follow the bot. You only do this once.`), '', typed('/綁定', '/bind') + bot(`<p>${T('綁定成功', 'Linked')} ✓</p>`)],
      [T('產生角色圖', 'Make a character image'), T(`輸入 ${cmd('/生成', '/create')}，選一個角色，等圖片出現。圖片文字要是繁體中文才讀得準，不是的話先用 ${cmd('/語言', '/language')} 改。`, `Type ${cmd('/生成', '/create')} and pick a character. The image must be in Traditional Chinese to be read correctly; change it with ${cmd('/語言', '/language')}.`), '', typed('/生成', '/create', ` <span>${T('角色', 'character')}</span>`) + bot(pic)],
      [T('複製圖片的連結', 'Copy the image link'), phone ? T('長按那張圖片，選「複製連結」。不要存圖、也不要複製整則訊息的連結。', 'Long-press the image and choose “Copy Link”. Do not save the image or copy the message link.') : T('在圖片上按右鍵，選「複製連結」。不要選「複製圖片」，也不要複製整則訊息的連結。', 'Right-click the image and choose “Copy Link”, not “Copy Image” or the message link.'), '',
        `<div class="dcx" aria-hidden="true">${pic}<ul><li>${T('儲存圖片', 'Save Image')}</li>${phone ? '' : `<li>${T('複製圖片', 'Copy Image')}</li>`}<li class="on">${T('複製連結', 'Copy Link')} ←</li></ul></div>`],
      [T('貼回這裡', 'Paste it here'), T(`回到這個網站，貼進輸入框就會自動開始分析。正確的網址開頭是 <code>${HOST}</code>，分析大約要一分鐘內，請先不要關掉。`, `Paste it into the box on this site and it starts by itself. A correct link starts with <code>${HOST}</code>. Keep the page open while it runs.`),
        `<button type="button" class="btn pri" data-act="gd-paste">${icon('check')}${T('我複製好了，貼上並分析', 'Paste and analyse')}</button>`, `<div class="dci" aria-hidden="true"><span class="lnk">${SAMPLE}</span></div>`],
    ];
  }
  const list = () => `<div class="gdbar"><div class="seg2" role="group" aria-label="${T('你用的裝置', 'Your device')}">${[['pc', T('電腦', 'Computer')], ['phone', T('手機', 'Phone')]].map(([id, t]) => `<button type="button" data-act="gd-dev" data-v="${id}" aria-pressed="${device === id}">${t}</button>`).join('')}</div><a href="${VIDEO}" target="_blank" rel="noopener">${T('看影片示範', 'Watch the video')}</a></div>
    <ol class="gd">${steps().map(([title, text, act, art], i) => `<li><i>${i + 1}</i><div><h3>${title}</h3><p>${text}</p>${act}</div><div class="art">${art}</div></li>`).join('')}</ol><p class="b-mut" style="margin-top:10px">${T('畫面是示意圖，Discord 的實際樣子可能稍有不同。', 'Illustrations only. Discord may look slightly different.')}</p>`;
  const which = () => `<div class="gdwhich"><div><h3>${T('第一次來', 'First time here')}</h3><p>${T('你需要一張角色圖的網址，照下面五步拿，大約幾分鐘。', 'You need a character image link. Follow the five steps below.')}</p></div><div><h3>${T('以前分析過', 'Been here before')}</h3><p>${T('直接輸入遊戲 UID（9 位數字），之前的角色都會回來。沒分析過的 UID 是查不到的，網站不會自動抓遊戲資料。', 'Enter your 9-digit UID to load earlier results. A UID that was never analysed has no data.')}</p></div></div>`;
  const FAQ = () => [
    [T('UID 在哪裡看？', 'Where is my UID?'), T('遊戲畫面右下角那串 9 位數字。', 'The 9-digit number in the bottom right corner of the game.')],
    [T('輸入 UID 說沒有紀錄？', 'My UID has no records?'), T('代表還沒有人用這個 UID 分析過。先照上面的步驟貼一張角色圖，之後輸入 UID 就能載入。', 'It has not been analysed yet. Paste one character image first.')],
    [T('每個角色都要做一次嗎？', 'Do I repeat this for each character?'), T('對，一張圖是一個角色。綁定只要一次，之後重複「生成、複製連結、貼上」就好。', 'Yes, one image per character. Linking is needed only once.')],
    [T('換了聲骸怎麼更新？', 'How do I update after changing echoes?'), T('用機器人重新生成那個角色的圖，再貼一次新網址。', 'Make a new image with the bot and paste the new link.')],
    [T('可以用遊戲截圖嗎？', 'Can I use a game screenshot?'), T('不行，只支援 WuWa Bot 產生的角色圖網址。', 'No. Only WuWa Bot image links work.')],
    [T('貼上後數字不對？', 'Wrong numbers after pasting?'), T('在角色頁按「修改」就能改。圖片不是繁體中文時最容易讀錯。', 'Fix them with Edit on the character page.')],
    [T('資料會公開嗎？', 'Is my data public?'), T('分析完成且資料無誤時，會自動上傳到全服排行，別人看得到玩家名稱和聲骸。', 'Clean results go to the server ranking, where others can see your player name and echoes.')],
  ];
  const page = () => `<div class="head"><div><h1>${T('怎麼取得角色圖網址', 'How to get an image link')}</h1></div><a class="btn" href="#/c/demo/report">${T('先看範例報告', 'Sample report')}</a></div>${which()}<section class="panel">${list()}</section>
    <section class="gap"><div class="head"><h2>${T('常見問題', 'Questions')}</h2></div><div class="faq">${FAQ().map(([q, a]) => `<details><summary>${q}</summary><p>${a}</p></details>`).join('')}</div><p class="sub" style="margin-top:14px">${T('還是卡住？', 'Still stuck?')} <a href="${DC}" target="_blank" rel="noopener">${T('到 Discord 群問', 'Ask on Discord')}</a></p></section>${GZ.pages.features()}`;
  const home = () => `<section class="gap" id="how"><div class="head"><div><h2>${T('第一次用？五步拿到角色圖網址', 'First time? Get an image link in five steps')}</h2><p class="b-mut">${T('以前分析過的人不用看，直接輸入 UID。', 'Been here before? Just enter your UID.')}</p></div><a href="#/guide">${T('常見問題', 'Questions')}</a></div><div class="panel">${list()}</div></section>`;

  /* 從貼上的文字找出官方圖片網址。Discord 有時會給轉址（images-ext-…/external/…/https/官方網址），還原成原本的 */
  function extract(text) {
    const s = String(text || '').trim(), ext = /https:\/\/[\w.-]*discordapp\.net\/external\/[^\s]*?\/https\/(wutheringwaves-dc\.kurogames-global\.com\/back\/[^\s?<>"')\]]+)/.exec(s);
    if (ext) return 'https://' + ext[1];
    const m = /https:\/\/wutheringwaves-dc\.kurogames-global\.com\/back\/[^\s<>"')\]]+/.exec(s); return m ? m[0] : '';
  }
  /* 貼錯時說清楚貼到了什麼 */
  function reason(q) {
    if (/discord(app)?\.com\/channels\//.test(q)) return T('你貼的是「訊息連結」。要在圖片本身上按右鍵或長按，再選「複製連結」。', 'That is a message link. Copy the link of the image itself.');
    if (/discord(app)?\.(com|gg)\/invite|discord\.gg\//.test(q)) return T('你貼的是 Discord 邀請連結，還需要用機器人產生角色圖。', 'That is a Discord invite, not an image link.');
    if (/(cdn|media)\.discordapp\.(com|net)|images-ext/.test(q)) return T('你貼的是上傳到 Discord 的圖片（截圖或轉傳）。要用 WuWa Bot 自己產生的那張圖。', 'That image was uploaded to Discord. Use the one WuWa Bot made.');
    if (/^https?:\/\//.test(q)) return T('這個網址不是 WuWa Bot 的角色圖。', 'That is not a WuWa Bot image link.');
    return T('看不出這是 UID 或圖片網址。UID 是 9 位數字，圖片網址要從 WuWa Bot 複製。', 'That is not a UID or an image link.');
  }
  let box = null;
  const body = (why) => `${why ? `<p class="gdwhy">${icon('warn')}<span>${why}</span></p>` : ''}<div id="gd-body">${list()}</div><p style="margin-top:12px"><a href="#/guide" data-act="gd-page">${T('打開完整教學與常見問題', 'Open the full guide')}</a></p>`;
  function open(why) { if (box) return; box = dialog(T('怎麼取得角色圖網址', 'How to get an image link'), body(why), { cls: 'guide' }); box.then((v) => { box = null; if (v === 'page') location.hash = '#/guide'; else if (v === 'paste') paste(); }); }
  async function paste() {
    let text = '';
    try { text = await navigator.clipboard.readText(); } catch (e) { /* 沒有權限或不支援 */ }
    const input = document.getElementById('go2') || document.getElementById('go');
    if (!text.trim()) { toast(T('瀏覽器沒有開放讀取剪貼簿，請在輸入框貼上', 'Please paste into the box yourself')); if (input) { input.focus(); input.scrollIntoView({ block: 'center' }); } return; }
    GZ.submit(text);
  }
  GZ.guide = { page, home, open, extract, reason, acts: {
    'gd-dev': (b) => { device = b.dataset.v; if (box) { document.getElementById('gd-body').innerHTML = list(); const on = document.querySelector('#gd-body [aria-pressed=true]'); if (on) on.focus(); return false; } },
    'gd-open': () => { open(); return false; },
    'gd-page': () => { setTimeout(() => box && box.el.close('page')); return false; },
    'gd-paste': () => { if (box) box.el.close('paste'); else paste(); return false; },
    'gd-copy': (b) => { navigator.clipboard.writeText(b.dataset.text).then(() => toast(T(`已複製 ${b.dataset.text}，到 Discord 貼上`, `Copied ${b.dataset.text}`), 'ok'), () => toast(T('這個瀏覽器不能複製，請自己輸入', 'Copying is not supported here'), 'bad')); return false; },
  } };
})();

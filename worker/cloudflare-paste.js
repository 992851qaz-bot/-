// =====================================================================
// GAMEZH — Cloudflare Worker 單檔版（直接貼到 Cloudflare 網頁編輯器）
//
// 做的事：
//   1. www.992851qaz.workers.dev/任何頁面  → 顯示 GitHub Pages 上同一頁
//      （https://992851qaz-bot.github.io/-/…），GitHub 一更新這邊就跟著更新
//   2. /api/cheer（英文版應援）、/api/beta（手機版測試申請）→ 轉給 Discord，Webhook 存在 Cloudflare 加密變數
//   3. /download/windows → 直接下載 GitHub Releases 最新版的 .exe
//      /download/mac     → 最新版的 .dmg（沒有的話回下載頁）
//      /download/latest.json → 最新版資訊（版本、檔名、大小）
//
// 用法：Cloudflare → Workers & Pages → www → Edit code
//       把 worker.js 內容全部換成這個檔案 → 右上 Deploy
// =====================================================================

const ORIGIN = 'https://992851qaz-bot.github.io/-';   // 網站本體（GitHub Pages）
const REPO = '992851qaz-bot/-';                         // 安裝檔放的 GitHub repo
const STORE_URL = 'https://apps.microsoft.com/detail/9N19LCKX2NSW';
const PAGE_CACHE_SECONDS = 300;      // 網頁在 Cloudflare 快取 5 分鐘
const RELEASE_CACHE_SECONDS = 600;   // 最新版資訊快取 10 分鐘

const PLATFORMS = {
  windows: (name) => /\.(exe|msi|msix|msixbundle)$/i.test(name),
  mac: (name) => /\.(dmg|pkg)$/i.test(name) || /mac.*\.zip$/i.test(name)
};

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === '/api/beta') return handleBeta(request, env, ctx);
    if (url.pathname === '/api/cheer') return handleCheer(request, env, ctx);
    if (url.pathname === '/api/lottery') return handleLottery(request, env, ctx);
    if (url.pathname === '/download' || url.pathname.startsWith('/download/')) {
      return handleDownload(url, env, ctx);
    }
    return proxyPage(request, url);
  }
};

// ---------------------------------------------------------------------
// 1. 網頁：轉給 GitHub Pages
// ---------------------------------------------------------------------
async function proxyPage(request, url) {
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    return new Response('Method Not Allowed', { status: 405 });
  }
  const upstreamUrl = ORIGIN + url.pathname + url.search;
  const upstream = await fetch(upstreamUrl, {
    method: request.method,
    headers: { 'User-Agent': request.headers.get('User-Agent') || 'gamezh-worker' },
    redirect: 'manual',
    cf: { cacheTtl: PAGE_CACHE_SECONDS, cacheEverything: true }
  });

  const headers = new Headers(upstream.headers);
  // GitHub 的轉址（例如補斜線）要改回自己的網址
  const loc = headers.get('Location');
  if (loc) {
    const fixed = loc.startsWith(ORIGIN) ? url.origin + loc.slice(ORIGIN.length)
      : loc.startsWith('/-/') ? url.origin + loc.slice(2)
      : loc;
    headers.set('Location', fixed);
  }
  headers.delete('x-github-request-id');
  headers.delete('via');
  headers.set('X-Served-By', 'gamezh-worker');
  return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers });
}

// ---------------------------------------------------------------------
// 2. 下載：轉到 GitHub Releases 最新版
// ---------------------------------------------------------------------
async function latestRelease(env, ctx) {
  const api = `https://api.github.com/repos/${REPO}/releases/latest`;
  const cache = caches.default;
  const key = new Request(api);
  let res = await cache.match(key);
  if (!res) {
    const headers = { 'User-Agent': 'gamezh-download-worker', Accept: 'application/vnd.github+json' };
    if (env && env.GITHUB_TOKEN) headers.Authorization = `Bearer ${env.GITHUB_TOKEN}`;
    const upstream = await fetch(api, { headers });
    if (!upstream.ok) return null;
    res = new Response(upstream.body, upstream);
    res.headers.set('Cache-Control', `public, max-age=${RELEASE_CACHE_SECONDS}`);
    ctx.waitUntil(cache.put(key, res.clone()));
  }
  return res.json();
}

// 從 tag 或檔名抓版本號：「GameZH_.HUD_v4.0.14.exe」→「v4.0.14」
function versionOf(release) {
  const names = [release.tag_name, release.name].concat((release.assets || []).map((a) => a.name));
  for (const n of names) {
    const m = /v?(\d+(?:\.\d+){1,3})/i.exec(n || '');
    if (m) return 'v' + m[1];
  }
  return release.tag_name || null;
}

function pickAsset(release, platform) {
  const test = PLATFORMS[platform];
  if (!release || !test) return null;
  return (release.assets || []).find((a) => test(a.name)) || null;
}

async function handleDownload(url, env, ctx) {
  const what = url.pathname.replace(/\/+$/, '').split('/')[2] || 'windows';
  let release = null;
  try { release = await latestRelease(env, ctx); } catch (e) { release = null; }

  if (what === 'latest.json') {
    const info = { version: release ? versionOf(release) : null, published: release ? release.published_at : null, assets: {} };
    for (const p of Object.keys(PLATFORMS)) {
      const a = pickAsset(release, p);
      if (a) info.assets[p] = { name: a.name, size: a.size, url: `/download/${p}` };
    }
    return new Response(JSON.stringify(info), {
      headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': `public, max-age=${RELEASE_CACHE_SECONDS}` }
    });
  }

  const fallback = new URL('/exe.html#download', url).toString();
  if (!PLATFORMS[what]) return Response.redirect(fallback, 302);
  const asset = pickAsset(release, what);
  if (asset) return Response.redirect(asset.browser_download_url, 302);
  return Response.redirect(what === 'windows' ? STORE_URL : fallback, 302);
}

// ---------------------------------------------------------------------
// 3. 表單 API（與 worker/index.js 相同）
// ---------------------------------------------------------------------
// ---------- 手機版測試申請：/api/beta ----------
// Discord Webhook 放在 Cloudflare 的加密變數 BETA_WEBHOOK_URL（Settings → Variables and Secrets），不寫在程式或網頁裡。
const BETA_ALLOWED_ORIGINS = ['https://992851qaz-bot.github.io', 'https://www.992851qaz.workers.dev'];
const BETA_CHANNELS = ['Google Play', 'APK', '雲端下載'];
const BETA_RATE_SECONDS = 60; // 同一個 IP 一分鐘只能送一次

function betaCors(origin) {
  const h = { 'Vary': 'Origin' };
  if (BETA_ALLOWED_ORIGINS.includes(origin)) {
    h['Access-Control-Allow-Origin'] = origin;
    h['Access-Control-Allow-Methods'] = 'POST, OPTIONS';
    h['Access-Control-Allow-Headers'] = 'Content-Type';
    h['Access-Control-Max-Age'] = '86400';
  }
  return h;
}
function betaJson(status, body, origin) {
  return new Response(JSON.stringify(body), { status, headers: Object.assign({ 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }, betaCors(origin)) });
}

async function handleBeta(request, env, ctx) {
  const origin = request.headers.get('Origin') || '';
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: betaCors(origin) });
  if (request.method !== 'POST') return betaJson(405, { error: 'method' }, origin);
  if (!BETA_ALLOWED_ORIGINS.includes(origin)) return betaJson(403, { error: 'origin' }, origin);
  if (!(request.headers.get('Content-Type') || '').includes('application/json')) return betaJson(415, { error: 'type' }, origin);
  const webhook = env && env.BETA_WEBHOOK_URL;
  if (!webhook || !/^https:\/\/(discord|discordapp)\.com\/api\/webhooks\//.test(webhook)) return betaJson(503, { error: 'not configured' }, origin);

  const raw = await request.text();
  if (raw.length > 2048) return betaJson(413, { error: 'too large' }, origin);
  let data;
  try { data = JSON.parse(raw); } catch (e) { return betaJson(400, { error: 'json' }, origin); }

  // 機器人防護：隱藏欄位有填、或打開不到 1.5 秒就送出 → 假裝成功但不轉送
  if (data.website || (typeof data.elapsed === 'number' && data.elapsed < 1500)) return betaJson(200, { ok: true }, origin);

  const email = String(data.email || '').trim().slice(0, 254);
  if (!/^[^\s@<>()"',;:]+@[^\s@<>()"',;:]+\.[a-z]{2,}$/i.test(email)) return betaJson(400, { error: 'email' }, origin);
  const channel = BETA_CHANNELS.includes(data.channel) ? data.channel : '未指定';

  // 每個 IP 限速
  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const rlKey = new Request('https://rate-limit.gamezh/beta/' + encodeURIComponent(ip));
  const cache = caches.default;
  if (await cache.match(rlKey)) return betaJson(429, { error: '太頻繁' }, origin);
  ctx.waitUntil(cache.put(rlKey, new Response('1', { headers: { 'Cache-Control': 'max-age=' + BETA_RATE_SECONDS } })));

  const clean = (s, n) => String(s || '').replace(/[`@]/g, '').slice(0, n) || '—';
  const payload = {
    username: 'GAMEZH 測試申請',
    allowed_mentions: { parse: [] }, // 不讓任何內容 @ 到人
    embeds: [{
      title: '📱 手機版測試申請',
      color: 0x5cc8ff,
      fields: [
        { name: 'Email', value: '`' + email.replace(/`/g, '') + '`' },
        { name: '安裝方式', value: channel, inline: true },
        { name: '國家', value: clean(request.cf && request.cf.country, 8), inline: true },
        { name: '來源頁面', value: clean(data.page, 100), inline: true },
        { name: '裝置', value: clean(data.ua, 200) }
      ],
      timestamp: new Date().toISOString()
    }]
  };
  const res = await fetch(webhook, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  if (!res.ok) return betaJson(502, { error: 'upstream' }, origin);
  return betaJson(200, { ok: true }, origin);
}

// ---------- 英文版應援：/api/cheer ----------
// Discord Webhook 放在 Cloudflare 的加密變數 CHEER_WEBHOOK_URL，不寫在程式或網頁裡，瀏覽器永遠拿不到。
// 防護：只收自己網站的 Origin、JSON、大小上限、隱藏欄位＋送出時間擋機器人、同 IP 10 分鐘一次、內容不能 @ 人。
const CHEER_SOURCES = ['YouTube', 'Discord', 'Reddit', 'X / Twitter', 'Google', 'Friend', 'Bahamut', 'Other'];
const CHEER_RATE_SECONDS = 600;

async function handleCheer(request, env, ctx) {
  const origin = request.headers.get('Origin') || '';
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: betaCors(origin) });
  if (request.method !== 'POST') return betaJson(405, { error: 'method' }, origin);
  if (!BETA_ALLOWED_ORIGINS.includes(origin)) return betaJson(403, { error: 'origin' }, origin);
  if (!(request.headers.get('Content-Type') || '').includes('application/json')) return betaJson(415, { error: 'type' }, origin);
  const webhook = env && env.CHEER_WEBHOOK_URL;
  if (!webhook || !/^https:\/\/(discord|discordapp)\.com\/api\/webhooks\//.test(webhook)) return betaJson(503, { error: 'not configured' }, origin);

  const raw = await request.text();
  if (raw.length > 4096) return betaJson(413, { error: 'too large' }, origin);
  let data;
  try { data = JSON.parse(raw); } catch (e) { return betaJson(400, { error: 'json' }, origin); }
  if (!data || typeof data !== 'object') return betaJson(400, { error: 'json' }, origin);

  // 機器人：隱藏欄位有填、或打開不到 3 秒就送出 → 假裝成功但不轉送
  if (data.website || (typeof data.elapsed === 'number' && data.elapsed < 3000)) return betaJson(200, { ok: true }, origin);

  const reason = String(data.reason || '').trim();
  if (reason.length < 3) return betaJson(400, { error: 'reason' }, origin);
  const sources = Array.isArray(data.sources) ? data.sources.filter((s) => CHEER_SOURCES.includes(s)).slice(0, CHEER_SOURCES.length) : [];

  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const rlKey = new Request('https://rate-limit.gamezh/cheer/' + encodeURIComponent(ip));
  const cache = caches.default;
  if (await cache.match(rlKey)) return betaJson(429, { error: 'rate' }, origin);
  ctx.waitUntil(cache.put(rlKey, new Response('1', { headers: { 'Cache-Control': 'max-age=' + CHEER_RATE_SECONDS } })));

  // 去掉 @、反引號、Markdown 連結語法，避免 @everyone 或偽造連結
  const clean = (s, n) => String(s || '').replace(/[`@]/g, '').replace(/\]\(/g, '] (').replace(/https?:\/\//gi, (m) => m.replace('//', '/\u200b/')).trim().slice(0, n) || '—';
  const payload = {
    username: 'GAMEZH 英文版應援',
    allowed_mentions: { parse: [] },
    embeds: [{
      title: '💛 英文版 HUD 應援',
      color: 0xe3cd9a,
      fields: [
        { name: '想用的原因', value: clean(reason, 1000) },
        { name: '得知來源', value: sources.length ? sources.join('、') : '—', inline: true },
        { name: '暱稱', value: clean(data.nickname, 40), inline: true },
        { name: '聯絡方式', value: clean(data.contact, 100), inline: true },
        { name: '國家', value: clean(request.cf && request.cf.country, 8), inline: true },
        { name: '頁面語言', value: data.lang === 'en' ? 'English' : '中文', inline: true },
        { name: '來源頁面', value: clean(data.page, 60), inline: true }
      ],
      timestamp: new Date().toISOString()
    }]
  };
  const res = await fetch(webhook, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
  if (!res.ok) return betaJson(502, { error: 'upstream' }, origin);
  return betaJson(200, { ok: true }, origin);
}

// ---------- 鳴潮 4.0 開服慶抽獎回報：/api/lottery ----------
// Discord Webhook 只放在 Cloudflare 加密變數 LOTTERY_WEBHOOK_URL，不寫在程式或網頁裡，瀏覽器永遠拿不到。
// 防護（由外到內）：
//   1. 只在活動期間收件（12/12 00:00 ～ 12/31 23:59，台灣時間），過了自動關閉
//   2. 只收自己網站的 Origin、multipart 表單、整包大小上限
//   3. Cloudflare Turnstile 人機驗證（設定 TURNSTILE_SECRET 後強制；每個 token 只能用一次，伺服器端驗證）
//   4. 隱藏欄位＋填寫時間擋簡單機器人（假裝成功但不轉送）
//   5. 同 IP 冷卻／每日上限、同 UID 每日上限（有 LOTTERY_RL 限速綁定時用它，否則用快取盡量擋）
//   6. 欄位白名單與格式檢查；圖片只收 JPG／PNG／WebP（檢查檔頭），檔名由伺服器重新命名
//   7. 送到 Discord 的文字去掉 @、反引號、Markdown 連結，allowed_mentions 關閉，不會 @everyone
// GET /api/lottery 回傳 { open, sitekey }，讓網頁知道活動是否開放、要不要顯示人機驗證。
const LOTTERY_OPEN_AT = Date.parse('2026-12-12T00:00:00+08:00');
const LOTTERY_CLOSE_AT = Date.parse('2027-01-01T00:00:00+08:00'); // 12/31 23:59:59 後關閉
const LOTTERY_TYPES = {
  basic: { label: '① 基本參加', color: 0xf5c451, needShot: true },
  share: { label: '② 社群分享', color: 0x5cc8ff, needShot: true },
  survey: { label: '③ 填寫問卷', color: 0x3fd28c, needShot: true },
  other: { label: '⑤ 其他／補件', color: 0xa3a6b6, needShot: false }
};
const LOTTERY_PLATFORMS = ['Facebook', 'Threads', 'Instagram', 'X / Twitter', '巴哈姆特', 'Dcard', 'PTT', 'YouTube', 'TikTok', '其他'];
const LOTTERY_MAX_FILES = 2;
const LOTTERY_MAX_FILE = 4 * 1024 * 1024;   // 單張 4 MB（網頁會先壓縮，正常 < 1 MB）
const LOTTERY_MAX_BODY = 9 * 1024 * 1024;   // 整包 9 MB
const LOTTERY_COOLDOWN = 30;                // 同 IP 兩次送出間隔（秒）
const LOTTERY_IP_DAILY = 12;                // 同 IP 每天最多
const LOTTERY_UID_DAILY = 6;                // 同 UID 每天最多

function lotteryCors(origin) {
  const h = { 'Vary': 'Origin' };
  if (BETA_ALLOWED_ORIGINS.includes(origin)) {
    h['Access-Control-Allow-Origin'] = origin;
    h['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS';
    h['Access-Control-Max-Age'] = '86400';
  }
  return h;
}
function lotteryJson(status, body, origin) {
  return new Response(JSON.stringify(body), { status, headers: Object.assign({ 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }, lotteryCors(origin)) });
}

// 計數器：有 Cloudflare 限速綁定（env.LOTTERY_RL）就用它；沒有就用邊緣快取（同一個機房內有效，盡量擋）
async function lotteryHit(env, ctx, key, limit, seconds) {
  if (env && env.LOTTERY_RL && typeof env.LOTTERY_RL.limit === 'function' && seconds <= 60) {
    const r = await env.LOTTERY_RL.limit({ key });
    return !r.success;
  }
  if (typeof caches === 'undefined') return false;
  const cache = caches.default;
  const req = new Request('https://rate-limit.gamezh/lottery/' + encodeURIComponent(key));
  const hit = await cache.match(req);
  const n = hit ? (parseInt(await hit.text(), 10) || 0) : 0;
  if (n >= limit) return true;
  ctx.waitUntil(cache.put(req, new Response(String(n + 1), { headers: { 'Cache-Control': 'max-age=' + seconds } })));
  return false;
}

function lotteryImageType(bytes) {
  if (bytes.length > 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return 'jpg';
  if (bytes.length > 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) return 'png';
  if (bytes.length > 12 && String.fromCharCode(bytes[0], bytes[1], bytes[2], bytes[3]) === 'RIFF' &&
      String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]) === 'WEBP') return 'webp';
  return null;
}

// 去掉 @、反引號、Markdown 連結與標題語法，網址拆開避免被當成可點連結
function lotteryClean(s, n) {
  return String(s == null ? '' : s)
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f​-‏‪-‮⁠-⁤]/g, '')
    .replace(/[`@]/g, '').replace(/\]\(/g, '] (').replace(/^#+\s*/gm, '').replace(/[*_~|>]/g, (c) => '\\' + c)
    .replace(/https?:\/\//gi, (m) => m.replace('//', '/​/'))
    .trim().slice(0, n);
}

async function lotteryTag(ip, secret) {
  const data = new TextEncoder().encode(String(secret || '') + '|' + ip);
  const buf = await crypto.subtle.digest('SHA-256', data);
  return Array.from(new Uint8Array(buf).slice(0, 4)).map((b) => b.toString(16).padStart(2, '0')).join('');
}

async function handleLottery(request, env, ctx) {
  const origin = request.headers.get('Origin') || '';
  const now = Date.now();
  const open = now >= LOTTERY_OPEN_AT && now < LOTTERY_CLOSE_AT;
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: lotteryCors(origin) });
  if (request.method === 'GET') {
    return lotteryJson(200, { open, opensAt: LOTTERY_OPEN_AT, closesAt: LOTTERY_CLOSE_AT, sitekey: (env && env.TURNSTILE_SITEKEY) || '' }, origin);
  }
  if (request.method !== 'POST') return lotteryJson(405, { error: 'method' }, origin);
  if (!BETA_ALLOWED_ORIGINS.includes(origin)) return lotteryJson(403, { error: 'origin' }, origin);
  if (!open) return lotteryJson(403, { error: 'closed' }, origin);
  if (!(request.headers.get('Content-Type') || '').startsWith('multipart/form-data')) return lotteryJson(415, { error: 'type' }, origin);
  const len = parseInt(request.headers.get('Content-Length') || '0', 10);
  if (!len || len > LOTTERY_MAX_BODY) return lotteryJson(413, { error: 'too large' }, origin);
  const webhook = env && env.LOTTERY_WEBHOOK_URL;
  if (!webhook || !/^https:\/\/(discord|discordapp)\.com\/api\/webhooks\/\d+\/[\w-]+$/.test(webhook)) return lotteryJson(503, { error: 'not configured' }, origin);

  let form;
  try { form = await request.formData(); } catch (e) { return lotteryJson(400, { error: 'form' }, origin); }
  const get = (k) => { const v = form.get(k); return typeof v === 'string' ? v.trim() : ''; };

  // 機器人：隱藏欄位有填、或打開不到 5 秒就送出 → 假裝成功但不轉送
  const elapsed = parseInt(get('elapsed'), 10);
  if (get('website') || !(elapsed >= 5000)) return lotteryJson(200, { ok: true }, origin);

  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';

  // 人機驗證（設定了 TURNSTILE_SECRET 就必須通過）
  if (env.TURNSTILE_SECRET) {
    const token = get('cf-turnstile-response');
    if (!token || token.length > 2048) return lotteryJson(400, { error: 'captcha' }, origin);
    const body = new FormData();
    body.append('secret', env.TURNSTILE_SECRET);
    body.append('response', token);
    body.append('remoteip', ip);
    let ok = false;
    try {
      const vr = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', { method: 'POST', body });
      const v = await vr.json();
      ok = !!(v && v.success && (!v.action || v.action === 'lottery'));
    } catch (e) { ok = false; }
    if (!ok) return lotteryJson(400, { error: 'captcha' }, origin);
  }

  // 欄位檢查
  const type = get('type');
  const meta = Object.prototype.hasOwnProperty.call(LOTTERY_TYPES, type) ? LOTTERY_TYPES[type] : null;
  if (!meta) return lotteryJson(400, { error: 'field', field: 'type' }, origin);
  const nickname = get('nickname');
  if (nickname.length < 1 || nickname.length > 32) return lotteryJson(400, { error: 'field', field: 'nickname' }, origin);
  const discord = get('discord');
  if (discord.length < 2 || discord.length > 40) return lotteryJson(400, { error: 'field', field: 'discord' }, origin);
  const uid = get('uid');
  if (!/^\d{8,10}$/.test(uid)) return lotteryJson(400, { error: 'field', field: 'uid' }, origin);
  const inviter = get('inviter');
  if (inviter.length > 32) return lotteryJson(400, { error: 'field', field: 'inviter' }, origin);
  const platform = type === 'share' ? get('platform') : '';
  if (type === 'share' && !LOTTERY_PLATFORMS.includes(platform)) return lotteryJson(400, { error: 'field', field: 'platform' }, origin);
  let postUrl = type === 'share' ? get('post_url') : '';
  if (postUrl) {
    let u = null;
    try { u = new URL(postUrl); } catch (e) { u = null; }
    if (!u || !/^https?:$/.test(u.protocol) || postUrl.length > 300) return lotteryJson(400, { error: 'field', field: 'post_url' }, origin);
    postUrl = u.toString();
  }
  const note = get('note');
  if (note.length > 300) return lotteryJson(400, { error: 'field', field: 'note' }, origin);

  // 圖片
  const files = form.getAll('shot').filter((f) => f && typeof f === 'object' && typeof f.arrayBuffer === 'function');
  if (files.length > LOTTERY_MAX_FILES) return lotteryJson(400, { error: 'files' }, origin);
  if (meta.needShot && files.length < 1) return lotteryJson(400, { error: 'field', field: 'shot' }, origin);
  const shots = [];
  for (const f of files) {
    if (f.size > LOTTERY_MAX_FILE || f.size < 100) return lotteryJson(413, { error: 'file size' }, origin);
    const bytes = new Uint8Array(await f.arrayBuffer());
    const ext = lotteryImageType(bytes);
    if (!ext) return lotteryJson(415, { error: 'image' }, origin);
    shots.push({ bytes, ext, mime: ext === 'jpg' ? 'image/jpeg' : 'image/' + ext });
  }

  // 限速（驗證都通過才計數，避免打錯字就被鎖）
  const day = new Date(now + 8 * 3600e3).toISOString().slice(0, 10);
  if (await lotteryHit(env, ctx, 'cd:' + ip, 1, LOTTERY_COOLDOWN)) return lotteryJson(429, { error: 'rate', retry: LOTTERY_COOLDOWN }, origin);
  if (await lotteryHit(env, ctx, 'ip:' + day + ':' + ip, LOTTERY_IP_DAILY, 86400)) return lotteryJson(429, { error: 'daily' }, origin);
  if (await lotteryHit(env, ctx, 'uid:' + day + ':' + uid, LOTTERY_UID_DAILY, 86400)) return lotteryJson(429, { error: 'daily' }, origin);

  // 來源代碼：IP 加密雜湊的前 8 碼，只用來看同一來源有沒有大量不同 UID（查分身），不會傳出 IP
  const tag = await lotteryTag(ip, webhook);
  const fields = [
    { name: '群組暱稱', value: lotteryClean(nickname, 64) || '—', inline: true },
    { name: 'Discord', value: lotteryClean(discord, 64) || '—', inline: true },
    { name: 'UID', value: '`' + uid + '`', inline: true }
  ];
  if (type === 'basic') fields.push({ name: '邀請人', value: lotteryClean(inviter, 64) || '（無）', inline: true });
  if (type === 'share') {
    fields.push({ name: '平台', value: platform, inline: true });
    fields.push({ name: '貼文連結', value: postUrl ? '<' + postUrl.replace(/[<>\s]/g, '') + '>' : '（未附）' });
  }
  if (note) fields.push({ name: '備註', value: lotteryClean(note, 600) });
  fields.push({ name: '國家', value: lotteryClean(request.cf && request.cf.country, 8) || '—', inline: true });
  fields.push({ name: '來源代碼', value: '`' + tag + '`', inline: true });

  const embed = {
    title: meta.label + '｜' + lotteryClean(nickname, 40),
    color: meta.color,
    fields,
    footer: { text: '鳴潮 4.0 開服慶抽獎・網站回報' },
    timestamp: new Date(now).toISOString()
  };
  if (shots.length) embed.image = { url: 'attachment://shot1.' + shots[0].ext };
  const payload = {
    username: 'GAMEZH 抽獎回報',
    allowed_mentions: { parse: [] },
    embeds: [embed],
    attachments: shots.map((s, i) => ({ id: i, filename: 'shot' + (i + 1) + '.' + s.ext }))
  };
  const out = new FormData();
  out.append('payload_json', JSON.stringify(payload));
  shots.forEach((s, i) => out.append('files[' + i + ']', new Blob([s.bytes], { type: s.mime }), 'shot' + (i + 1) + '.' + s.ext));

  let res;
  try { res = await fetch(webhook + '?wait=true', { method: 'POST', body: out }); } catch (e) { res = null; }
  if (!res || !res.ok) return lotteryJson(502, { error: 'upstream' }, origin);
  return lotteryJson(200, { ok: true }, origin);
}

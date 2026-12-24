// ---------- Android 封閉測試報名：/api/tester ----------
// GET 回 { open, sitekey }；POST 收 { email, device, agree, website, elapsed, token }，檢查後轉到 Discord。
// 需要三個 Cloudflare 變數，缺一個就不收件：
//   TESTER_WEBHOOK_URL（Secret）、TESTER_TURNSTILE_SECRET（Secret）、TESTER_TURNSTILE_SITEKEY（Text）
// Webhook 不可寫進程式或網頁。要停止收件，刪掉 TESTER_WEBHOOK_URL 即可。
const TESTER_ORIGINS = ['https://992851qaz-bot.github.io', 'https://www.992851qaz.workers.dev'];
const TESTER_HOSTS = TESTER_ORIGINS.map((o) => new URL(o).hostname);
const TESTER_MAX_BODY = 4096;
const TESTER_COOLDOWN = 60;      // 同 IP 兩次送出間隔（秒）
const TESTER_IP_DAILY = 5;       // 同 IP 每天最多
const TESTER_DAY = 86400;

function testerJson(status, body, origin) {
  const h = { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Vary': 'Origin' };
  if (TESTER_ORIGINS.includes(origin)) h['Access-Control-Allow-Origin'] = origin;
  return new Response(JSON.stringify(body), { status, headers: h });
}

function testerConfig(env) {
  const webhook = String((env && env.TESTER_WEBHOOK_URL) || '');
  const ok = /^https:\/\/(discord|discordapp)\.com\/api\/webhooks\/\d+\/[\w-]+$/.test(webhook) && !!env.TESTER_TURNSTILE_SECRET && !!env.TESTER_TURNSTILE_SITEKEY;
  return ok ? { webhook, secret: env.TESTER_TURNSTILE_SECRET, sitekey: env.TESTER_TURNSTILE_SITEKEY } : null;
}

// 邊讀邊算大小：不相信 Content-Length，超過就中斷
async function testerBody(request) {
  if (!request.body) return '';
  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > TESTER_MAX_BODY) { await reader.cancel(); return null; }
    chunks.push(value);
  }
  const all = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) { all.set(c, at); at += c.length; }
  return new TextDecoder().decode(all);
}

// 計數器存雜湊，不存 IP 或信箱原文。邊緣快取只在同一個機房有效，所以人機驗證才是主要防線。
async function testerKey(secret, kind, value) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(secret + '|' + kind + '|' + value));
  const hex = Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, '0')).join('');
  return new Request('https://rate-limit.gamezh/tester/' + kind + '/' + hex);
}
async function testerCount(key) {
  const hit = await caches.default.match(key);
  return hit ? parseInt(await hit.text(), 10) || 0 : 0;
}
function testerSet(key, n, seconds) {
  return caches.default.put(key, new Response(String(n), { headers: { 'Cache-Control': 'max-age=' + seconds } }));
}

async function testerHuman(cfg, token, ip) {
  try {
    const body = new FormData();
    body.append('secret', cfg.secret);
    body.append('response', token);
    body.append('remoteip', ip);
    const res = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', { method: 'POST', body, signal: AbortSignal.timeout(8000) });
    const v = await res.json();
    return !!v && v.success === true && v.action === 'tester' && TESTER_HOSTS.includes(v.hostname);
  } catch (e) { return false; }
}

export async function handleTester(request, env, ctx) {
  const origin = request.headers.get('Origin') || '';
  const cfg = testerConfig(env);
  if (request.method === 'OPTIONS') {
    const res = testerJson(200, {}, origin);
    if (TESTER_ORIGINS.includes(origin)) {
      res.headers.set('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
      res.headers.set('Access-Control-Allow-Headers', 'Content-Type');
      res.headers.set('Access-Control-Max-Age', '86400');
    }
    return res;
  }
  if (request.method === 'GET') return testerJson(200, { open: !!cfg, sitekey: cfg ? cfg.sitekey : '' }, origin);
  if (request.method !== 'POST') return testerJson(405, { error: 'method' }, origin);
  if (!TESTER_ORIGINS.includes(origin)) return testerJson(403, { error: 'origin' }, origin);
  if (!/^application\/json\b/i.test(request.headers.get('Content-Type') || '')) return testerJson(415, { error: 'type' }, origin);
  if (!cfg) return testerJson(503, { error: 'closed' }, origin);

  const raw = await testerBody(request);
  if (raw === null) return testerJson(413, { error: 'too large' }, origin);
  let data;
  try { data = JSON.parse(raw); } catch (e) { data = null; }
  if (!data || typeof data !== 'object' || Array.isArray(data)) return testerJson(400, { error: 'json' }, origin);

  // 隱藏欄位有填、或不到 3 秒就送出：假裝成功，不轉送
  if (data.website || !(typeof data.elapsed === 'number' && data.elapsed >= 3000)) return testerJson(200, { ok: true }, origin);

  if (typeof data.email !== 'string') return testerJson(400, { error: 'email' }, origin);
  const email = data.email.trim().toLowerCase();
  if (email.length > 254 || !/^[a-z0-9][a-z0-9._%+-]{0,63}@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,24}$/.test(email) || email.includes('..')) return testerJson(400, { error: 'email' }, origin);
  // 只留文字、數字與常見符號，其餘（@、反引號、Markdown、控制字元、網址符號）一律去掉
  const device = (typeof data.device === 'string' ? data.device : '').normalize('NFKC').replace(/[^\p{L}\p{N} .+\-]/gu, '').trim().slice(0, 60);
  if (data.agree !== true) return testerJson(400, { error: 'agree' }, origin);
  if (typeof data.token !== 'string' || !data.token || data.token.length > 2048) return testerJson(400, { error: 'captcha' }, origin);

  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const [cool, daily, seen] = await Promise.all([testerKey(cfg.secret, 'cool', ip), testerKey(cfg.secret, 'day', ip), testerKey(cfg.secret, 'mail', email)]);
  const used = await testerCount(daily);
  if (await testerCount(cool) || used >= TESTER_IP_DAILY) return testerJson(429, { error: 'rate' }, origin);
  // 先記次數再驗證，驗證失敗也算，避免有人一直試
  await Promise.all([testerSet(cool, 1, TESTER_COOLDOWN), testerSet(daily, used + 1, TESTER_DAY)]);
  if (!(await testerHuman(cfg, data.token, ip))) return testerJson(400, { error: 'captcha' }, origin);

  // 重複報名：回一樣的結果，不透露這個信箱是否報過
  if (await testerCount(seen)) return testerJson(200, { ok: true }, origin);

  const payload = {
    username: 'GAMEZH 測試者報名',
    allowed_mentions: { parse: [] },
    embeds: [{
      title: '📱 Android 測試者報名',
      color: 0x5cc8ff,
      fields: [{ name: 'Google 帳號', value: '`' + email + '`' }, { name: '手機型號', value: device || '—' }],
      timestamp: new Date().toISOString()
    }]
  };
  let sent = false;
  try {
    const res = await fetch(cfg.webhook, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), redirect: 'manual', signal: AbortSignal.timeout(8000) });
    sent = res.ok;
  } catch (e) { sent = false; }
  if (!sent) return testerJson(502, { error: 'upstream' }, origin);
  ctx.waitUntil(testerSet(seen, 1, TESTER_DAY));
  return testerJson(200, { ok: true }, origin);
}

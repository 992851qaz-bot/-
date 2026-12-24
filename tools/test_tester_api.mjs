// node tools/test_tester_api.mjs：在本機模擬 Cloudflare 與 Discord，不會送出任何真的訊息
import assert from 'node:assert/strict';
const O = 'https://992851qaz-bot.github.io', U = 'https://www.992851qaz.workers.dev/api/tester';
const HOOK = 'https://discord.com/api/webhooks/123/test_only';
const env = { TESTER_WEBHOOK_URL: HOOK, TESTER_TURNSTILE_SECRET: 's', TESTER_TURNSTILE_SITEKEY: 'site' };
let store, sent, human, hookOk;
const reset = () => { store = new Map(); sent = []; human = { success: true, action: 'tester', hostname: '992851qaz-bot.github.io' }; hookOk = true; };
globalThis.caches = { default: { match: async (r) => store.has(r.url) ? new Response(store.get(r.url)) : undefined, put: async (r, v) => { store.set(r.url, await v.text()); } } };
globalThis.fetch = async (u, o) => {
  if (String(u).includes('siteverify')) return new Response(JSON.stringify(human));
  assert(['manual', 'follow'].includes(o.redirect ?? 'follow'), 'Cloudflare Workers 的 fetch 不支援 redirect: ' + o.redirect);
  assert.equal(u, HOOK); sent.push(JSON.parse(o.body)); return new Response(null, { status: hookOk ? 204 : 500 });
};
const good = { email: 'Player.One@gmail.com', device: 'Pixel 9', agree: true, website: '', elapsed: 9000, token: 't' };
const run = async (mod, body, o = {}) => {
  const jobs = [];
  const r = await mod.default.fetch(new Request(U, { method: o.method || 'POST', headers: { Origin: o.origin ?? O, 'Content-Type': o.type || 'application/json', 'CF-Connecting-IP': o.ip || '1.1.1.1' },
    body: ['GET', 'OPTIONS', 'DELETE'].includes(o.method) ? undefined : typeof body === 'string' ? body : JSON.stringify(body) }), o.env || env, { waitUntil: (p) => jobs.push(p) });
  await Promise.all(jobs);
  const text = await r.text();
  assert(!text.includes('webhooks') && !text.includes('test_only'), '回應洩漏 Webhook');
  return { s: r.status, b: JSON.parse(text), h: r.headers };
};
let n = 0;
const is = async (mod, name, body, o, status, error, count) => { const r = await run(mod, body, o); assert.equal(r.s, status, name); assert.equal(r.b.error, error, name); assert.equal(sent.length, count, name + '（送到 Discord 的數量）'); n++; return r; };
for (const file of ['index.js', 'cloudflare-paste.js']) {
  const mod = await import('../worker/' + file); const t = (...a) => is(mod, ...a);
  reset(); await t('正常報名', good, {}, 200, undefined, 1);
  assert(JSON.stringify(sent[0]).includes('player.one@gmail.com')); assert.deepEqual(sent[0].allowed_mentions, { parse: [] });
  assert(![...store.keys()].some((k) => k.includes('gmail') || k.includes('1.1.1.1')), '快取不可含個資');
  await t('同 IP 連送', { ...good, email: 'b@gmail.com' }, {}, 429, 'rate', 1);
  await t('重複信箱換 IP', good, { ip: '2.2.2.2' }, 200, undefined, 1);
  for (const [name, o, st, e] of [['別的網站', { origin: 'https://evil.example' }, 403, 'origin'], ['沒有 Origin', { origin: '' }, 403, 'origin'], ['相似網域', { origin: O + '.evil.com' }, 403, 'origin'], ['表單型別', { type: 'text/plain' }, 415, 'type'], ['其他方法', { method: 'DELETE' }, 405, 'method']]) { reset(); await t(name, good, o, st, e, 0); }
  for (const miss of Object.keys(env)) { reset(); await t('缺 ' + miss, good, { env: { ...env, [miss]: '' } }, 503, 'closed', 0); }
  reset(); await t('假 Webhook 網域', good, { env: { ...env, TESTER_WEBHOOK_URL: 'https://discord.com.evil.com/api/webhooks/1/a' } }, 503, 'closed', 0);
  for (const [name, b, st, e] of [['壞 JSON', '{', 400, 'json'], ['陣列', [], 400, 'json'], ['null', 'null', 400, 'json'], ['太大', { ...good, device: 'x'.repeat(9000) }, 413, 'too large'],
    ['隱藏欄位', { ...good, website: 'x' }, 200], ['太快', { ...good, elapsed: 100 }, 200], ['沒有時間', { ...good, elapsed: undefined }, 200],
    ['信箱注入', { ...good, email: 'a`@everyone@gmail.com' }, 400, 'email'], ['信箱換行', { ...good, email: 'a@gmail.com\n@everyone' }, 400, 'email'], ['信箱是物件', { ...good, email: {} }, 400, 'email'],
    ['沒同意', { ...good, agree: 'true' }, 400, 'agree'], ['沒驗證碼', { ...good, token: '' }, 400, 'captcha']]) { reset(); await t(name, b, {}, st, e, 0); }
  for (const bad of [{ success: false }, { success: true, action: 'lottery', hostname: '992851qaz-bot.github.io' }, { success: true, action: 'tester', hostname: 'evil.example' }]) { reset(); human = bad; await t('驗證失敗', good, {}, 400, 'captcha', 0); }
  reset(); await t('型號注入', { ...good, device: '@everyone [x](https://evil.com) `a`\n# hi' }, {}, 200, undefined, 1);
  assert(!/[@`\[\]():/#\n]/.test(sent[0].embeds[0].fields[1].value), sent[0].embeds[0].fields[1].value);
  reset(); for (let i = 0; i < 5; i++) { for (const k of store.keys()) if (k.includes('/cool/')) store.delete(k); await t('每日 ' + i, { ...good, email: `u${i}@gmail.com` }, {}, 200, undefined, i + 1); }
  for (const k of store.keys()) if (k.includes('/cool/')) store.delete(k);
  await t('超過每日上限', { ...good, email: 'z@gmail.com' }, {}, 429, 'rate', 5);
  reset(); hookOk = false; await t('Discord 故障', good, {}, 502, 'upstream', 1);
  reset(); const g = await t('查詢狀態', null, { method: 'GET' }, 200, undefined, 0); assert.deepEqual(g.b, { open: true, sitekey: 'site' }); assert.equal(g.h.get('Access-Control-Allow-Origin'), O);
}
console.log('全部通過，共 ' + n + ' 項');

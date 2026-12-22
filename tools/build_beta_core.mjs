/* 從正式版 20260828.html 抽出計算核心給測試版用：評分、辨識、排行、名稱修正的函式一字不改，數字才不會和正式版不同。

     node tools/build_beta_core.mjs <acorn 資料夾> [--list]

   只抽「入口函式」與它們用到的頂層宣告；會碰畫面的函式不抽，改由 assets/beta/core-host.js 提供同名替身。 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const SITE = dirname(dirname(fileURLToPath(import.meta.url)));
const acorn = await import(pathToFileURL(join(process.argv[2], 'dist/acorn.js')).href).then((m) => m.default || m);
const ROOTS = `calculateEchoScore calculateEchoScoreSimple getSabcGrading getGrading getCVInfo autoSelectBuild processWeightsData
  parseCloudSubs fixMainStatName fixRoleName hasErrors isRecordIdenticalToLatest getFingerprint getMainApiUrl buildApiActionUrl
  rank_calcSingleEntry rank_processWeights loadImage processImage getRoleElementByName getElementColor
  getCharacterBaseStats getWeaponStats getRoleAvatarUrl sonataName lookupRoleEN statLabel
  RESONATORS_PROFILE_PICTURE WEAPONS_PROFILE_PICTURE ATTRIBUTES_PROFILE_PICTURE ECHOES_PROFILE_PICTURE SUB_STAT_MAX_VALUES
  grad_getRoleType grad_isDoubleHealer dps_processStats dps_parseNum dps_sum DPS_ROTATIONS DPS_API_URL fctValue IMITATE_MONICK getOfflineApiUrl
  ALLOWED_DOMAIN DEFAULT_GAS_URL LOOKUP_ROWS STAT_MAP MAIN_NAME_LIST SONATA_ZH_TO_EN ROLE_ZH_TO_EN
  syncProfilePicturesFromZHDatabase rank_calcTheoreticalMax safeSplit rank_getGrading getSubStatKey`.split(/\s+/);
/* 替身：由 core-host.js 先宣告 */
const HOST = new Set(`statusText imgEl imgPlaceholder zoomCanvas cvOverlay historyListEl urlInput analyzeBtn loader loginInput loginBtn weightStatus
  mobileContainer subEditName subEditVal renderTable renderHistoryList showMsg showWeaponCorrectionModal isUserVIP refreshAllLandingBackgrounds`.split(/\s+/));

const html = readFileSync(join(SITE, '20260828.html'), 'utf8').replace(/\r\n/g, '\n');
const scripts = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1]).sort((a, b) => b.length - a.length);
const src = scripts[0];
const ast = acorn.parse(src, { ecmaVersion: 'latest' });
const decl = new Map();
const names = (p) => p.type === 'Identifier' ? [p.name] : p.type === 'ObjectPattern' ? p.properties.flatMap((x) => names(x.value || x.argument)) : p.type === 'ArrayPattern' ? p.elements.filter(Boolean).flatMap(names) : [];
ast.body.forEach((node, order) => {
  if (node.type === 'FunctionDeclaration') decl.set(node.id.name, { order, node, code: src.slice(node.start, node.end) });
  else if (node.type === 'VariableDeclaration') for (const d of node.declarations) for (const n of names(d.id))
    decl.set(n, { order: order + d.start / 1e9, node: d, code: `${node.kind} ${src.slice(d.start, d.end)};` });
});
function uses(node) {
  const found = new Set();
  (function walk(n, parent, key) {
    if (!n || typeof n.type !== 'string') return;
    if (n.type === 'Identifier' && !(parent && ((parent.type === 'MemberExpression' && key === 'property' && !parent.computed) || (parent.type === 'Property' && key === 'key' && !parent.computed && !parent.shorthand)))) found.add(n.name);
    for (const k in n) { const v = n[k]; if (Array.isArray(v)) v.forEach((x) => walk(x, n, k)); else if (v && typeof v === 'object') walk(v, n, k); }
  })(node, null, '');
  return found;
}
const picked = new Map(), why = {}, queue = ROOTS.map((n) => [n, 'root']);
while (queue.length) {
  const [name, from] = queue.pop();
  if (picked.has(name) || HOST.has(name)) continue;
  const d = decl.get(name);
  if (!d) { if (from === 'root') throw new Error('正式版沒有 ' + name); continue; }
  picked.set(name, d); why[name] = from;
  for (const u of uses(d.node)) if (decl.has(u)) queue.push([u, name]);
}
/* 不抽：範圍外的頂層敘述都只跟舊畫面有關 */
const parts = [...new Map([...picked.values()].map((d) => [d.code, d])).values()].sort((a, b) => a.order - b.order);
if (process.argv.includes('--list')) {
  for (const [n, d] of [...picked].sort((a, b) => b[1].code.length - a[1].code.length)) console.log(String(d.code.length).padStart(8), n, '<-', why[n]);
}
/* 回報送出的網址在正式版裡是 submitFeedback 裡的四段字元碼，這裡照抄，不另外寫明文 */
const codes = ['p1', 'p2', 'p3', 'p4'].map((n) => src.match(new RegExp(`const ${n} = (\\[[\\d, ]+\\]);`))[1]);
let code = `/* 自動產生：node tools/build_beta_core.mjs。內容逐字取自 20260828.html，請勿手改。 */\n${parts.map((d) => d.code).join('\n')}\n`;
code += `const FEEDBACK_CODES = [${codes.join(', ')}];\n`;
acorn.parse(code, { ecmaVersion: 'latest' });
writeFileSync(join(SITE, 'assets/beta/core.js'), code);
console.log(`${picked.size} 個宣告，${(code.length / 1024).toFixed(0)} KB`);

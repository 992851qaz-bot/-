/* core.js（逐字取自正式版的計算核心）會用到的畫面物件替身。
   辨識流程把進度寫進 statusText.innerText、遇到不確定的武器會呼叫 showWeaponCorrectionModal，這裡轉交給新介面。 */
const GZ = { hooks: {} };
const statusText = { set innerText(text) { if (GZ.hooks.progress) GZ.hooks.progress(String(text)); } };
const imgEl = null, imgPlaceholder = null, zoomCanvas = null, cvOverlay = null, historyListEl = null, urlInput = null, analyzeBtn = null, loader = null,
  loginInput = null, loginBtn = null, weightStatus = null, mobileContainer = null, subEditName = null, subEditVal = null;
let g_currentUserUid = '';
function renderTable() {}
function renderHistoryList() {}
function isUserVIP() { return false; }
function refreshAllLandingBackgrounds() {}
function showMsg(text) { if (GZ.hooks.toast) GZ.hooks.toast(String(text)); }
function showWeaponCorrectionModal(ocrName, candidates, done, type) {
  if (GZ.hooks.pickWeapon) GZ.hooks.pickWeapon(ocrName, candidates, type).then(done); else done(null);
}

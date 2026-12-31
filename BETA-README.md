# 聲骸分析儀（echo.html）說明

2026-12-26 起，原本的測試版轉為正式版。

| 網址 | 內容 |
|---|---|
| `echo.html` | **正式版**（原本的 `beta.html`） |
| `old1.html` | 舊版（原本的 `20260828.html`），首頁有連結可以前往。`core.js` 從這裡抽出，**不要刪** |
| `20260828.html`、`beta.html` | 只做轉址到 `echo.html`，會保留 `?` 參數和 `#` 分頁。外面有很多舊連結，**不要刪** |

`assets/beta/` 資料夾名稱和 `gzbeta_` 開頭的設定鍵名沿用不改，改了使用者的設定和備份會不見。

## 檔案

| 檔案 | 做什麼 |
|---|---|
| `echo.html` | 外殼，只有版面骨架和載入順序 |
| `assets/beta/core.js` | 計算核心：評分、圖片辨識、名稱修正。**自動產生，不要手改** |
| `assets/beta/core-host.js` | 核心會用到的畫面物件替身 |
| `assets/beta/data.js` | 權重、圖示、歷史紀錄、上傳、每日備份 |
| `assets/beta/rank.js` | 全服資料：背景執行緒下載、壓縮、存 IndexedDB、算排名與統計 |
| `assets/beta/ui.js` | 圖示、對話框、提示等共用元件 |
| `assets/beta/report.js` | 單一角色：診斷、比較、傷害 |
| `assets/beta/damage.js` | 傷害表介面。和 `assets/damage/damage.js` 只差主詞條數值的來源（改查滿級表）；引擎與資料共用 `assets/damage/` |
| `assets/beta/wwuid.js`、`wwuid.json` | WWUID 評分標準（主＋副詞條，單顆 50、總分 250，SSS～C），也提供缺少的頭像、套裝圖示和簡繁名稱。資料由 `python tools/build_beta_wwuid.py` 產生，**WWUID 出新角色或改權重後要重跑** |
| `assets/beta/scan.js`、`names.json` | 圖片辨識的補強：開兩個讀字引擎同時讀（核心或記憶體太少的裝置只開一個，結果相同）；角色名比字形、套裝比顏色與圖案、主詞條對照數值、武器名找最接近的、支援英文圖卡；沒把握的才問玩家。另外每天向公開圖庫（static.nanoka.cc）要最新清單，自動補上資料庫沒有的角色、套裝、武器、聲骸圖示。角色的各國名稱來自官方攻略站，由 `python tools/build_beta_names.py` 產生。 |
| `assets/beta/pick.js` | 選角色／選武器的視窗：圖示、搜尋，角色按屬性、武器按類型分類。分析時確認和「檢查並上傳」共用。 |
| `assets/beta/plan.js` | 養成目標、聲骸互換建議、成就、成長曲線、自訂權重 |
| `assets/beta/media.js` | 產生圖片與 GIF（橫式、直式、全角色、成長紀錄），內含 GIF 編碼器 |
| `assets/beta/guide.js` | 新手引導（圖片網址怎麼來）、貼錯網址的說明 |
| `assets/beta/rewards.js` | 任務積分、挑戰抽獎、兌換碼、使用問卷 |
| `assets/beta/friends.js` | 好友的資料、加密與連線。格式和手機版 `Friends.kt`、電腦版 `friends.py` 相同，要改就一起改。要用授權碼解鎖，由 `GameZH_sync` 驗證並發 14 天通行證 |
| `assets/beta/friends-page.js` | 好友的畫面，含和好友比傷害（用 `assets/damage/` 的引擎） |
| `assets/beta/tools.js` | 錯誤回報、詞條模擬、DPS 循環 |
| `assets/beta/teams.js` | 編隊：隊伍一次看完、點角色再點格子、複製與貼上名單。別人的名單存在計畫的 `guest`（鏈數與專武），不帶入自己的分數 |
| `assets/beta/moves.js` | 排軸：編輯、和電腦版互通、共享排軸、分享碼、好友分享的，以及「載入電腦、手機的角色」按鈕。角色名用電腦版寫法（漂泊者光、秧秧玄翎），和好友卡片不同；規則同電腦版 `rotation.py`、`rotation_cloud.py` 與 `GameZH_sync/src/moves.js` |
| `assets/beta/roster.js` | 名單文字與智能配對的規則，和電腦版 `roster_text.py`、`matrix.smart_pair` 相同，要改一起改；`roster.json`、`teams.json` 由電腦版 `tools/make_roster_data.py` 產生，更新後把 `teams.js` 裡的 `?v=` 加 1 |
| `assets/beta/pages.js` | 我的角色、排行、聲骸庫、更多 |
| `assets/beta/app.js` | 換頁、辨識流程、修改試算、Ctrl K 搜尋 |
| `assets/beta/app.css` | 樣式 |

傷害表直接用舊版同一份 `assets/damage/`，改那裡兩邊會一起變。

## 舊版的評分或辨識規則有更新時

```bash
node tools/build_beta_core.mjs <acorn 資料夾>
```

它會把需要的函式逐字從 `old1.html` 抽到 `core.js`，所以兩邊分數一定相同。
沒有 acorn 的話先 `npm i acorn`，資料夾就是 `node_modules/acorn`。
改了 `assets/beta/` 任何檔案後，把 `echo.html` 和 `beta2.html` 裡的 `?v=` 加 1，使用者才會拿到新檔。

## 和舊版的關係

- 共用同一份 localStorage 紀錄（`ww_history` 等），在哪邊分析都看得到。
- 新版自己的設定用 `gzbeta_` 開頭；備份在 IndexedDB `gamezh-beta`，全服資料在 `gamezh-beta-rank`。
- 每天第一次開啟會自動備份，在「更多」可以還原、匯出、匯入。測試版時期做的備份也還在。
- 已開放搜尋收錄，canonical 是 `echo.html` 自己。圖示、預覽圖與首頁示範動畫在 `assets/beta/img/`，用範例資料錄製，介面大改時要重錄。
- 全服資料有存每筆的原圖網址後半段，排行與角色頁可以看原圖。
- 開網站和恢復連線時，會自動補傳沒傳成功且沒有錯誤的紀錄（`app.js` 的 `resend`）。
- 分享預覽圖 `preview-2.jpg` 只用自己的吉祥物與介面，不放官方美術。
- 「重置這台裝置」不會動到雲端，會清掉這台裝置上和舊版共用的紀錄，清空前會先備份（永久刪除除外）。
- 編隊和舊版的矩陣編隊共用同一份專案資料（`ww_matrix_projects_v2_<UID>`）。
- 使用問卷用舊版同一個後端動作 `submitSurvey`，欄位名稱相同。來源標記有三處：`communitySuggestions` 第一行自動加「【新版問卷】來源：echo.html v…」、`teamEncouragement` 等文字欄開頭加「【新版】」、另外送 `source: echo`、`version`、`remark`。後端一個 UID 只有一份問卷，舊版填過的人送出會更新同一份，原本的答案放在 `answers.stableAnswers`。
- 挑戰達 90% 會用舊版同一個 Discord 通知，內容多一行「來源: 新版 echo.html」。積分存 sessionStorage，關分頁歸零。
- 舊版的 `DISCORD_WEBHOOKS` 有換的話，`rewards.js` 的 `HOOKS` 要跟著換。
- 養成目標存在 `gamezh_goals`，自訂權重存在 `gamezh_custom_weights`；沒用 `gzbeta_` 開頭是為了讓它們進備份。自訂權重是該角色多出來的最後一個流派，只影響本機顯示，不影響上傳與全服名次。
- 互換建議只配對同 Cost、同套裝、同主詞條的聲骸。
- 圖片的每一種版型都是「畫第 t 刻」的函式：t = 1 是靜態圖，0～1 逐格畫就是 GIF。要加新版型，在 `media.js` 的 `KINDS` 加一項。
- DPS 和舊版不同：角色與武器的基礎值只算一次（舊版會重複加）、4C 暴擊和 1C 攻擊等主詞條不會對錯欄位、3C 屬性主詞條有算進去、聲骸技能加成只算一次，另外多算「加深」乘區。

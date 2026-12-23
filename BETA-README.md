# 聲骸分析儀 測試版（beta.html）說明

測試版是重新寫的介面與架構，**正式版 `20260828.html` 完全沒動，也不要為了測試版去改它**。
網址：`https://992851qaz-bot.github.io/-/beta.html`

## 檔案

| 檔案 | 做什麼 |
|---|---|
| `beta.html` | 外殼，只有版面骨架和載入順序 |
| `assets/beta/core.js` | 計算核心：評分、圖片辨識、名稱修正。**自動產生，不要手改** |
| `assets/beta/core-host.js` | 核心會用到的畫面物件替身 |
| `assets/beta/data.js` | 權重、圖示、歷史紀錄、上傳、每日備份 |
| `assets/beta/rank.js` | 全服資料：背景執行緒下載、壓縮、存 IndexedDB、算排名與統計 |
| `assets/beta/ui.js` | 圖示、對話框、提示等共用元件 |
| `assets/beta/report.js` | 單一角色：診斷、比較、傷害 |
| `assets/beta/damage.js` | 傷害表介面。和 `assets/damage/damage.js` 只差主詞條數值的來源（改查滿級表）；引擎與資料共用 `assets/damage/` |
| `assets/beta/wwuid.js`、`wwuid.json` | WWUID 評分標準（主＋副詞條，單顆 50、總分 250，SSS～C），也提供缺少的頭像、套裝圖示和簡繁名稱。資料由 `python tools/build_beta_wwuid.py` 產生，**WWUID 出新角色或改權重後要重跑** |
| `assets/beta/plan.js` | 養成目標、聲骸互換建議、成長曲線、自訂權重 |
| `assets/beta/media.js` | 產生圖片與 GIF（橫式、直式、全角色、成長紀錄），內含 GIF 編碼器 |
| `assets/beta/tools.js` | 錯誤回報、詞條模擬、DPS 循環、編隊 |
| `assets/beta/pages.js` | 我的角色、排行、聲骸庫、更多 |
| `assets/beta/app.js` | 換頁、辨識流程、修改試算、Ctrl K 搜尋 |
| `assets/beta/app.css` | 樣式 |

傷害表直接用正式版同一份 `assets/damage/`，改那裡兩邊會一起變。

## 正式版的評分或辨識規則有更新時

```bash
node tools/build_beta_core.mjs <acorn 資料夾>
```

它會把需要的函式逐字從 `20260828.html` 抽到 `core.js`，所以兩邊分數一定相同。
沒有 acorn 的話先 `npm i acorn`，資料夾就是 `node_modules/acorn`。
改了 `assets/beta/` 任何檔案後，把 `beta.html` 裡的 `?v=` 加 1，使用者才會拿到新檔。

## 和正式版的關係

- 共用同一份 localStorage 紀錄（`ww_history` 等），在哪邊分析都看得到。
- 測試版自己的設定用 `gzbeta_` 開頭；備份在 IndexedDB `gamezh-beta`，全服資料在 `gamezh-beta-rank`。
- 每天第一次開啟會自動備份，在「更多」可以還原、匯出、匯入。舊測試版做的備份也還在。
- 有 `noindex`，canonical 指向正式版，不會搶搜尋排名。
- 編隊和正式版的矩陣編隊共用同一份專案資料（`ww_matrix_projects_v2_<UID>`）。
- 還沒搬進來的：問卷領獎、積分與挑戰抽獎、兌換碼、角色成就（「備份設定」頁有連結）。
- 養成目標存在 `gamezh_goals`，自訂權重存在 `gamezh_custom_weights`；沒用 `gzbeta_` 開頭是為了讓它們進備份。自訂權重是該角色多出來的最後一個流派，只影響本機顯示，不影響上傳與全服名次。
- 互換建議只配對同 Cost、同套裝、同主詞條的聲骸。
- 圖片的每一種版型都是「畫第 t 刻」的函式：t = 1 是靜態圖，0～1 逐格畫就是 GIF。要加新版型，在 `media.js` 的 `KINDS` 加一項。
- DPS 和正式版不同：角色與武器的基礎值只算一次（正式版會重複加）、4C 暴擊和 1C 攻擊等主詞條不會對錯欄位、3C 屬性主詞條有算進去、聲骸技能加成只算一次，另外多算「加深」乘區。

## 轉成正式版之前

1. 搬完或決定不要上面那幾項。
2. 拿掉 `noindex`，canonical 改成新網址，補 og 標籤與統計碼。
3. 用幾個真實 UID 對照兩邊的分數與名次。

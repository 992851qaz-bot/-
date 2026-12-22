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
- 還留在正式版的工具：DPS 模擬、矩陣編隊、分享圖片、問卷與留言（「更多」頁有連結）。

## 轉成正式版之前

1. 補上或決定不要上面那幾個留在正式版的工具。
2. 拿掉 `noindex`，canonical 改成新網址，補 og 標籤與統計碼。
3. 用幾個真實 UID 對照兩邊的分數與名次。

# 聲骸分析儀 測試版（beta.html）說明

## 這次放進 repo 的檔案

| 檔案 | 做什麼 | 正式版受影響嗎 |
|---|---|---|
| `beta.html` | A 路線的測試版（新增） | 不影響，是獨立的新頁面 |
| `index.html` | 首頁 A 路線卡片多一個「BETA 搶先試用測試版」連結 | 只多一行連結和 4 行樣式 |
| `20260828.html` | **沒有改** | — |

上傳方式：把 `beta.html`、`index.html` 放到 `copilot/20260828` 分支的根目錄（和 `20260828.html` 同一層）推上去，GitHub Pages 和 Cloudflare 會照原本的流程自動部署。
網址：`https://992851qaz-bot.github.io/-/beta.html`

## 測試版和正式版的關係

- 兩個頁面在同一個網域，**共用同一份 localStorage**（歷史紀錄、權重、設定）。
  測試版每天第一次開啟會自動把這些資料備份到 IndexedDB，左側「β」面板可以一鍵還原。
- 測試版有 `noindex`，canonical 指向正式版，不會被 Google 收錄去搶正式版的排名。
- 測試版的功能都包在 `id="gz-early"`、`id="gzb-style"`、`id="gzb-enhancements"` 三個區塊裡，
  原本的程式只改了報告附錄列出的修正，大部分旁邊都有「測試版」註解。

## 改 Tailwind class 之後要做的事（重要）

測試版拿掉了 `cdn.tailwindcss.com`（官方說明這個只適合開發用），改成把用到的 class 預先編譯成
`<style id="gz-tailwind">`。目前只有問卷區塊在用 Tailwind。

如果之後在問卷裡**新增了以前沒用過的 Tailwind class**（例如 `mt-7`、`bg-rose-500`），要重新產生一次：

```bash
npm i -D tailwindcss@3
npx tailwindcss -c tw.config.js -i tw.in.css -o tw.css --minify
```

`tw.config.js`：

```js
module.exports = {
  content: ['./beta.html'],
  corePlugins: { preflight: false, container: false },
  darkMode: 'class',
  theme: { extend: { colors: { brand: {
    gold: '#E5C07B', 'gold-hover': '#F3D494', surface: '#07080B', card: '#11141C', cardHover: '#181C26',
    border: 'rgba(255, 255, 255, 0.12)', borderFocus: '#E5C07B', muted: '#A0AEC0' } } } }
};
```

`tw.in.css`：

```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

再把 `tw.css` 的內容貼進 `beta.html` 的 `<style id="gz-tailwind">…</style>` 裡。

> 來不及重新編譯時的臨時做法：在 `<head>` 加回 `<script src="https://cdn.tailwindcss.com"></script>`，功能一樣，只是比較慢。

## 測試版轉正式版的檢查清單

1. 用手機和電腦各跑一次：輸入 UID、貼 WuWaBot 網址、上傳截圖 OCR、生成圖片、排行榜、DPS、矩陣編隊、問卷。
2. 打開左側「β」→ 問題回報，確認錯誤數是 0（或都看過、知道原因）。
3. 確認沒問題後，把 `beta.html` 複製成 `20260828.html`，並把 `<head>` 裡這三處改回正式版：
   - `<title>` 拿掉「【測試版】」
   - 刪掉 `<meta name="robots" content="noindex, nofollow">`
   - canonical 保持 `https://992851qaz-bot.github.io/-/20260828.html`（這是正確的，正式版原本指到首頁反而是錯的）
4. 「β」分頁和測試版面板可以保留（改名為「工具」），或刪掉 `id="gzb-enhancements"` 區塊裡的 `mountTab()` 呼叫。

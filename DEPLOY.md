# 部署到 Cloudflare Workers：www.992851qaz.workers.dev

網站會同時在兩個地方上線：

| 網址 | 怎麼更新 |
|---|---|
| https://992851qaz-bot.github.io/-/ | push 到 `copilot/20260828` 自動部署（原本就有） |
| https://www.992851qaz.workers.dev | push 到 `copilot/20260828` 自動部署（這份文件設定） |

Cloudflare 版多了「直接下載安裝檔」：`/download/windows`、`/download/mac` 會自動轉到 GitHub Releases 的最新版。

---

## 一、第一次設定（只要做一次）

### 1. 設定 workers.dev 子網域
1. 登入 https://dash.cloudflare.com
2. 左側選 **Workers & Pages**
3. 第一次進來會要你設定子網域，輸入 **`992851qaz`**（已經設定過的話，在 Workers & Pages 右側「Subdomain」可以看到或修改）

> Worker 名稱是 `www`（寫在 `wrangler.jsonc`），所以網址會是 `www` + `.992851qaz.workers.dev`。

### 2. 建立 API Token
1. 右上角頭像 → **My Profile** → **API Tokens** → **Create Token**
2. 選範本 **Edit Cloudflare Workers** → Continue → Create Token
3. 複製產生的 Token（只會顯示一次）

### 3. 找到 Account ID
在 **Workers & Pages** 頁面右側，或任一網域的 Overview 頁右下角，可以看到 **Account ID**，複製下來。

### 4. 把兩個值存到 GitHub
1. 打開 https://github.com/992851qaz-bot/-/settings/secrets/actions
2. **New repository secret**，新增兩個：
   - `CLOUDFLARE_API_TOKEN`：第 2 步的 Token
   - `CLOUDFLARE_ACCOUNT_ID`：第 3 步的 Account ID

### 5. 觸發第一次部署
到 https://github.com/992851qaz-bot/-/actions → 左側選 **Deploy to Cloudflare Workers** → **Run workflow**。
跑完（約 1 分鐘）打開 https://www.992851qaz.workers.dev 確認。

之後每次 push 到 `copilot/20260828` 都會自動更新，不用再做任何事。

---

## 二、發布新版安裝檔（每次更新程式時）

1. 打開 https://github.com/992851qaz-bot/-/releases/new
2. **Choose a tag** 輸入版本號，例如 `v4.0.7`，選 Create new tag
3. 標題填版本號，內容寫更新內容
4. 把安裝檔拖進下方 **Attach binaries** 區塊
   - Windows：`.exe`、`.msi` 或 `.msix`
   - Mac：`.dmg` 或 `.pkg`
5. 確認 **Set as the latest release** 有勾選 → **Publish release**

完成後（最多 10 分鐘快取）：
- https://www.992851qaz.workers.dev/download/windows 會直接開始下載新版
- 電腦版頁面的「直接下載安裝檔」按鈕會自動顯示版本號和檔案大小

網站和下載連結都不用改。

### 為什麼放 GitHub Releases？
- Cloudflare Workers 單一檔案上限 25 MB，安裝檔通常超過
- GitHub Releases 單檔可到 2 GB，免費、有 CDN、不限下載次數
- 還沒上傳安裝檔時，`/download/windows` 會自動轉到微軟商城，不會壞掉

---

## 三、常見問題

**Actions 顯示「略過部署」**：還沒設定 `CLOUDFLARE_API_TOKEN`，照第一節第 4 步設定。

**下載連結轉到微軟商城而不是安裝檔**：最新的 Release 裡沒有 `.exe/.msi/.msix` 檔，或 Release 被標成 Pre-release（`latest` 不含 Pre-release）。

**下載很多人時 GitHub API 次數**：Worker 會把最新版資訊快取 10 分鐘，一般用量不會碰到上限。真的碰到時，可在 Cloudflare 的 Worker 設定 → Variables and Secrets 加一個 `GITHUB_TOKEN`（GitHub 的 fine-grained token，只要 public repo 讀取權限）。

**想用自己的網域**：Cloudflare 的 Worker 頁面 → Settings → Domains & Routes → Add Custom Domain。

## 相關檔案
- `wrangler.jsonc`：Worker 設定（名稱、靜態檔案目錄）
- `worker/index.js`：`/download` 轉址邏輯
- `.assetsignore`：不上傳到 Cloudflare 的檔案
- `.github/workflows/cloudflare.yml`：自動部署

## 表單 API（/api/cheer、/api/beta）
- 線上的 `www` Worker 目前是「單檔版」`worker/cloudflare-paste.js`（網頁轉給 GitHub Pages），改這個檔案後到 Cloudflare → www → Edit code 貼上部署。
- Discord Webhook 只存在 Cloudflare 的加密變數（Settings → Variables and Secrets），不要寫進程式或網頁：
  - `CHEER_WEBHOOK_URL`：英文版應援（已設定）
  - `BETA_WEBHOOK_URL`：手機版測試申請（尚未設定，設定前申請會回「目前無法送出」）
- 換 Webhook 時只要改這個變數，網站不用動。

## 抽獎回報 API（/api/lottery，鳴潮 4.0 開服慶）
活動頁 `lottery.html` 的回報表單會送到這裡，由 Worker 檢查後轉到 Discord。

### 第一次設定（約 5 分鐘）
1. **更新 Worker 程式**：Cloudflare → Workers & Pages → `www` → Edit code，把 `worker/cloudflare-paste.js` 全部貼上 → Deploy。
2. **存 Webhook**：`www` → Settings → Variables and Secrets → Add
   - Type 選 **Secret**，名稱 `LOTTERY_WEBHOOK_URL`，值貼 Discord Webhook 網址 → Deploy
3. **人機驗證（強烈建議）**：Cloudflare 左側 **Turnstile** → Add widget
   - Hostname 加 `992851qaz-bot.github.io` 和 `www.992851qaz.workers.dev`，Widget mode 選 **Managed**
   - 建好後回到 `www` → Variables and Secrets：
     - `TURNSTILE_SITEKEY`（Type: Text）：Site Key
     - `TURNSTILE_SECRET`（Type: Secret）：Secret Key
   - 設好後網頁會自動出現驗證框，伺服器也會強制檢查；沒設定時只靠下面其他防護
4. 打開 https://www.992851qaz.workers.dev/api/lottery ，看到 `"open":true` 和你的 sitekey 就完成了。

### 防護內容
- Webhook 只存在 Cloudflare 加密變數，網頁和程式碼都看不到
- 只在 12/12 00:00 ～ 12/31 23:59（台灣時間）收件，之後自動關閉
- 只收自己網站的 Origin；整包 9 MB、單張 4 MB、最多 2 張；圖片檢查檔頭（JPG／PNG／WebP），檔名由伺服器重取
- Turnstile 人機驗證（token 只能用一次）＋隱藏欄位＋填寫時間 < 5 秒的直接丟掉
- 同 IP 30 秒一次、每天 12 次；同 UID 每天 6 次
- 文字去掉 @、反引號、Markdown 連結，`allowed_mentions` 關閉，不會被拿來 @everyone
- 每筆附「來源代碼」（IP 加密雜湊前 8 碼，不能還原成 IP），同一代碼出現很多不同 UID 時可以查分身

### 進階：更準的限速（選用）
預設的限速用 Cloudflare 邊緣快取，只在同一個機房內有效。要更準可以在 `wrangler.jsonc` 加上限速綁定（每個 key 60 秒 1 次）：
```jsonc
"ratelimits": [{ "name": "LOTTERY_RL", "namespace_id": "1001", "simple": { "limit": 1, "period": 60 } }]
```
Worker 偵測到 `LOTTERY_RL` 就會改用它來做冷卻。

### 活動結束後
- Worker 會在 12/31 23:59 後自動拒收，不用改程式
- 首頁橫幅 1/3 起自動隱藏；要整個拿掉就刪 `index.html` 裡的 `#eventBanner` 和 `.ev` 樣式
- 可以到 Discord 頻道設定把這個 Webhook 刪掉

## Android 測試者報名 API（/api/tester）
程式在 `worker/tester.js`，線上用的單檔版是 `worker/cloudflare-paste.js`（內容要一致）。

`www` → Settings → Variables and Secrets 需要三個變數，**缺一個就不收件**：
- `TESTER_WEBHOOK_URL`（Secret）：測試者名單的 Discord Webhook
- `TESTER_TURNSTILE_SECRET`（Secret）、`TESTER_TURNSTILE_SITEKEY`（Text）：報名專用。不要改用抽獎的 `TURNSTILE_*`，那會連帶改變抽獎表單

防護：只收自己網站的 Origin、JSON、4 KB 上限；Turnstile 驗證並核對網域與用途；隱藏欄位與填寫時間；同 IP 60 秒一次、每天 5 次；同一信箱一天只送一次；文字只留安全字元、不能 @ 人；錯誤訊息不含內部資訊。
限速用邊緣快取，只在同一個機房有效，所以人機驗證是必要條件。

停止收件：刪掉 `TESTER_WEBHOOK_URL`。Webhook 外洩：在 Discord 刪掉舊的、建新的，再更新這個變數。

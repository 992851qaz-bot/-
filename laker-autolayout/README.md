# laker-autolayout

CDL + 製程參數 → AI 開 plan → 你確認修改 → 自動擺放與接線 → 在 Laker 執行 Tcl 產生版圖。

```
CDL ─┐
製程檔 ├→ plan.json（AI 或內建規則）→ 你修改 → 引擎擺放＋接線 → <cell>.tcl → Laker
設定 ─┘                                                   ├→ <cell>.gds / .svg
                                                          └→ DRC + LVS 自我檢查
```

AI 只決定怎麼擺（分列、匹配群組、finger 數、線寬），座標由程式計算。plan 會先通過驗證：
元件不可遺漏或重複、總 W 不變、同列的 type 與 bulk 相同；不合格會退回給 AI 重做。

## 使用：單一檔案 `lal.py`

只要複製 `lal.py` 就能執行（Python 3.8 以上），擺放接線不需要安裝任何套件、不需要連網。

```
python3 lal.py demo          # 內建 INV，輸出到 inv_demo/
python3 lal.py               # 開啟網頁介面 http://127.0.0.1:8765（預設載入 INV）
```

選用套件：

```
pip install klayout          # 自動 DRC / LVS 檢查，建議安裝
pip install anthropic        # 要用 AI 開 plan 才需要
ant auth login               # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

工作流程：

```
python3 lal.py export-tech my_tech.json                                   # 取得製程檔範本
python3 lal.py plan draft.cdl --tech my_tech.json --ai --optimize 2 -o plan.json   # AI 開 plan，看版圖結果再改進 2 輪
python3 lal.py run  real.cdl  --tech my_tech.json --settings my.json --plan plan.json -o out   # 工程師填入實際 CDL
python3 lal.py prompt my.cdl  --tech my_tech.json                         # 只印出提示詞，不連網
```

**plan 可以先開、之後套用到實際 CDL。** 尺寸不同、元件增減、大小寫不同時會自動調整，並逐項列出改了什麼；
加 `--strict` 則改為直接報錯。元件名稱完全對不上時會停止。

AI 可以決定：分列與順序、匹配群組與排列（AABB / ABAB / ABBA）、finger 數、dummy poly、pin 出在哪一邊、
線寬。`--optimize` 會把每一版實際的面積、各 net 線長、列寬與檢查結果交給 AI 再改進，未通過檢查的版本不採用。

不加 `--ai` 時使用內建規則（辨識差動對、電流鏡、交叉耦合對）。
**加 `--ai` 會把元件、尺寸與 net 名稱送到 Anthropic API。** 不能外傳的電路請用內建規則，或用 `prompt` 把提示詞貼給公司內部的模型。
預設模型 Claude Opus 5.6 需要 30 天資料保留，零保留的組織請用 `--model claude-opus-5-5`。

然後在 Laker 的 Tcl 訊息列執行 `source out/<cell>.tcl`。腳本會建立新 cell、畫圖、存檔；
無法建立 cell 就停止，任何圖形建立失敗就不存檔。
第一次使用請指定一個**不存在的 cell 名稱**：Laker 對同名 cell 是否一定回報錯誤，尚未在實機確認。

## 換成你的製程

用 `export-tech` 取得範本後修改。**內附的是示範規則，不是任何晶圓廠的 PDK。**

- `layers.*.name / purpose`：必須和 Laker techfile 完全相同；`gds` 用於 GDS 輸出
- `rules`：照 design rule manual 填，單位 um，面積 um²；意義見 `laker_autolayout/tech.py`
- `models`：CDL 的 model 名稱對應 `nmos` 或 `pmos`

## 設定

| 欄位 | 說明 |
|---|---|
| `lib` / `cell` | Laker library 與輸出 cell（空白＝`<top>_auto`） |
| `create_lib` | true 時建立 library，並填 `tech_file` 或 `attach_lib` 其中一個 |
| `w_is_total` | CDL 的 W 是所有 finger 總寬（true）或單一 finger 寬（false） |
| `case_sensitive` | net 名稱是否區分大小寫。預設 false（SPICE 慣例），`vdd` 與 `VDD` 是同一條 |
| `max_finger_w` / `max_row_width` | 自動拆 finger、分列的上限（um） |
| `net_width` | 指定 net 的 M2/M3 線寬（um），優先於 AI 的建議 |

## 接線方式

每列下方是 gate 通道，上方是 source/drain/bulk 通道。M1 直向、M2 橫向、M3 直向。
通道高度依需要增加，M3 可往外加欄，所以每條 net 都接得完；代價是面積比手工版圖大。

## 限制

- 只支援 MOS 與 subckt；R、C、BJT、二極體會報錯。NMOS 必須共用同一個 bulk（不支援 deep N-well）
- 電晶體用基本圖形畫出，不是 PDK 的 MCell/PCell；需要額外 marker layer（LVT、厚氧化層等）的元件不適用
- 不支援 FinFET、雙重曝光；沒有處理寬金屬間距、天線效應、密度、電遷移，dummy 只有浮接的 field poly
- 自我檢查只涵蓋製程檔裡的規則，不能取代 Calibre / ICV sign-off

## Laker 指令依據

依 Laker Tcl Reference Manual K-2015.06 公開副本的搜尋摘要：
`lakerNewLib`、`lakerNewCell`、`lakerOpenDesign`、`lakerCreateRect`、`lakerCreateText`、`lakerSaveDesign`、`lakerImportStream`
（[1](https://www.scribd.com/document/314340471/tcl)、[2](https://doku.pub/documents/tcl-o0mzwe38jwld)、[3](https://pdfcoffee.com/tcl-5-pdf-free.html)）。
**尚未在真的 Laker 上執行過**，只用模擬指令（`tests/mock_laker.tcl`）驗證。版本不同時請用小電路先試；
若逐一畫圖有問題，可改用 `<cell>_import_gds.tcl` 匯入 GDS。

## 開發與測試

原始碼在 `laker_autolayout/`，修改後執行 `python3 build_single.py` 重新產生 `lal.py`。

```
pip install pytest klayout anthropic
python3 -m pytest -q tests            # FUZZ=1000 可增加隨機電路數量
```

有兩套互相獨立的檢查：

1. `tests/test_all.py`：KLayout 做 DRC 與 LVS，並執行產生的 Tcl 比對圖形
2. `tests/test_second_opinion.py`：Magic 重新抽取與 DRC，Netgen 與原始 CDL 比對
   （`apt-get install magic netgen-lvs`，沒安裝會略過）

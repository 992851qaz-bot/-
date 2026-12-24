# laker-autolayout

給它電路（CDL），它自動試上千種擺法、每種都接好線再評分，挑出最好的輸出成 Laker 用的 Tcl。
也可以請慣用的語言模型寫「擺法文字」當起點，AI 定大方向，工具微調並完成接線。

```
（選用）提示詞 → 任何 AI → 擺法文字 ─┐
CDL ＋ 製程檔 ＋ 設定 ─────────────────┴→ 最佳化擺放＋接線＋DRC/LVS 檢查 → <cell>.tcl → Laker
                                              └→「結果請 AI 改進」提示詞 → 下一版
```

工具**不連網、不內建 AI**。

## 使用：單一檔案 `lal.py`

只要複製 `lal.py` 就能執行（Python 3.8 以上），擺放接線不需要安裝任何套件。

```
python3 lal.py demo          # 內建 INV，輸出到 inv_demo/
python3 lal.py               # 開啟網頁介面 http://127.0.0.1:8765
```

網頁流程：選電路 → 按「開始自動擺放」→ 看著擺法變好 → 下載 Laker 腳本。AI 的擺法、製程與線寬設定在下方摺疊區。

指令列流程：

```
python3 lal.py run my.cdl --optimize 60 --goal area -o out            # 不用 AI，搜尋 60 秒
python3 lal.py export-tech my_tech.json                              # 製程檔範本
python3 lal.py prompt my.cdl --tech my_tech.json > prompt.txt         # 貼給 AI
python3 lal.py run my.cdl --tech my_tech.json --settings my.json -p reply.txt -o out     # reply.txt = AI 的整段回覆
# out/improve_prompt.txt 是帶有實際結果的下一輪提示詞
```

`--optimize 秒` 是搜尋時間，`--goal` 可選 balanced / area / wire。有 `-p` 時預設 0（照 AI 的擺法不動），沒有時預設 10。

提示詞包含元件、尺寸與 net 名稱，貼給外部模型前請確認公司規定。

## 怎麼算的

1. **認電路**：從連線認出差動對、交叉耦合對、電流鏡、對稱元件（同尺寸、同 gate/source），排成左右對稱並綁成一組
2. **搜尋**：模擬退火。每一步隨機交換、搬移、換列、改 finger 數或換另一種對稱排法；偶爾接受較差的結果以跳出局部最佳，再逐漸收斂
3. **評分**：每種擺法都真的擺放並接完線，用實際面積、線長（電源線權重較低）、長寬比計分，不是估計值
4. **AI 的擺法**：含多顆元件的群組原樣保留，`@`／`BLOCK` 指定的位置列入評分；單一元件可以改 finger 數與換位置
5. **輸出前**：DRC 與 LVS 自我檢查

模擬退火不保證是理論最佳解，時間越長通常越好。對稱是以每一組為單位，不會把整個電路做成左右鏡像。

## 擺法文字格式

```
NOTE 輸入對 2D 同心排列
ROW P1 : M3 M4 M4 M3 | M5*8
ROW N1 : _ M1 M2 M2 M1 _
ROW N2 : _ M2 M1 M1 M2 _ + MT*4
NET VDD 1.0
PIN INP left
```

| 寫法 | 意思 |
|---|---|
| `ROW 名稱 : …` | 一列電晶體。由上到下、由左到右，和畫面相同；一個元件名稱 = 一根 finger |
| `M1*4`、`(M1 M2)*2` | 重複 |
| `\|` / `+` | 分隔群組 / 分隔並在此插入 tap |
| `_` | 寫在群組頭尾：兩端加 dummy poly |
| `NET 名稱 um` | M2/M3 線寬（設定檔的 `net_width` 優先） |
| `PIN 名稱 left/right/top/bottom [位置%]` | 出 pin 的邊與沿該邊的位置 |
| `@30%` | 寫在 ROW 裡：之後的群組中心放在整體寬度 30% 處 |
| `BLOCK 名稱 x= y= w= h= : … / …` | 平面圖比例，取代 ROW，見下 |
| `ASPECT 1:1` | 希望的整體寬:高，影響 BLOCK 自動折行 |
| `NOTE`、`#` | 說明、註解 |

用比例規劃整體位置（左上角為原點，單位 %，也接受 0~1 小數或 `x=30-70` 範圍）：

```
ASPECT 1:1
BLOCK load  x=0  y=0  w=50 h=25 : M3 M4 M4 M3 M3 M4 M4 M3
BLOCK out   x=55 y=0  w=45 h=25 : M5*8
BLOCK input x=10 y=30 w=30 h=40 : _ M1 M2 M2 M1 _ / _ M2 M1 M1 M2 _
PIN INP left 45%
```

- `/`（前後要有空白）分行；不分行時依區塊比例自動折行。高度相近、左右並排且同 type/bulk 的區塊併成同一列
- 元件大小固定，所以比例代表**相對位置與形狀**；放不下時選最接近的合法位置，並回報「要求 vs 實際」與中心偏差
- 列之間上下緊密堆疊，不會為了符合 y 比例而留空

- 每根 finger 的 W = 總 W ÷ 出現次數，同一元件可以分散在多列
- 可以整段貼上 AI 的回覆，工具會自己找出擺法
- 同一份擺法可套用到尺寸或元件略有不同的 CDL：對不上的地方會自動調整並逐項列出；`--strict` 則改為報錯
- 錯誤會一次列完並附行號，可直接貼回給 AI 修正
- 沒有擺法文字時使用內建規則（`python3 lal.py rule my.cdl` 可輸出當起點）

選用套件：

```
pip install klayout          # 自動 DRC / LVS 檢查，建議安裝
```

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
| `net_width` | 指定 net 的 M2/M3 線寬（um），優先於擺法文字的 `NET` |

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
pip install pytest klayout
python3 -m pytest -q tests            # FUZZ=1000 可增加隨機電路數量
```

有兩套互相獨立的檢查：

1. `tests/test_all.py`：KLayout 做 DRC 與 LVS，並執行產生的 Tcl 比對圖形
2. `tests/test_second_opinion.py`：Magic 重新抽取與 DRC，Netgen 與原始 CDL 比對
   （`apt-get install magic netgen-lvs`，沒安裝會略過）

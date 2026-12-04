# dvgui GUI OPEN TOOL（優化版）

- 執行：`python dvgui_tool.py`（Python 2.6 / 2.7 / 3.x，只用標準函式庫，不需 pip）
- 介面圖示：內建 16x16 點陣圖 (XBM)，不需額外圖檔

## 測試（假專案目錄，不碰真實 /home）

```sh
python3 tests/mkfake.py /tmp/fake $USER
export DVGUI_HOME_ROOT=/tmp/fake/home DVGUI_CMD_DIR=/tmp/fake/eda/CommandFile DVGUI_NO_RESTORE=1
xvfb-run -a python3 tests/drive.py dvgui_tool.py /tmp/shots   # GUI 自動操作 + 截圖
python3 tests/py26check.py dvgui_tool.py                       # Python 2.6 語法相容檢查
```

| 環境變數 | 用途 |
|---|---|
| `DVGUI_HOME_ROOT` | 取代 `/home` 作為專案根目錄 |
| `DVGUI_CMD_DIR` | 取代 `/eda/clib/CommandFile` |
| `DVGUI_DR_ROOT` | 取代 `/eda/lib4/NEW_PROCESS_EVAL` (Laker DR 搜尋根目錄) |
| `DVGUI_NO_RESTORE` | 設為 1 時啟動不還原上次工作階段 |

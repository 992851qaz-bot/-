"""產生測試版的名稱表：assets/beta/names.json

    pip install opencc-python-reimplemented
    python tools/build_beta_names.py

角色名稱（含各國語言）取自官方攻略站的資料；攻略站不開放網頁直接讀取，所以先整理成檔案。
t：簡轉繁對照（OpenCC，Apache License 2.0），給之後才出的新套裝、新武器用。圖示網址由 scan.js 在玩家瀏覽時向圖庫更新，不用重跑這支。
"""
import json
import os
import urllib.request

import opencc

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = {"漂泊者·氣動": "漂泊者風", "漂泊者·衍射": "漂泊者光", "漂泊者·湮滅": "漂泊者暗", "漂泊者·導電": "漂泊者電", "漂泊者·熱熔": "漂泊者熱熔", "蕾貝卡": "麗貝卡"}

req = urllib.request.Request("https://guide-server.aki-game.net/role/avatar/list", headers={"User-Agent": "gamezh-build", "x-language": "zh-Hant"})
data = json.load(urllib.request.urlopen(req, timeout=30))["data"]
roles = {}
for r in data:
    names = {t["language"]: t["name"].strip() for t in r["texts"]}
    tc = names["zh-Hant"]
    roles[r["roleGbId"]] = [SITE.get(tc, tc.replace("·", "")), tc] + sorted(set(names.values()) - {tc})
cc = opencc.OpenCC("s2t")
common = [bytes([a, b]).decode("gb2312", "ignore") for a in range(0xB0, 0xF8) for b in range(0xA1, 0xFF)] + list("魇谲瑟菈")
FIX = {"里": "里", "启": "啟", "伪": "偽", "托": "托", "钟": "鐘"}  # 遊戲官方用字
pairs = [(c, FIX.get(c) or cc.convert(c)) for c in dict.fromkeys(common) if c]
pairs = [(a, b) for a, b in pairs if a != b and len(b) == 1]
out = {"roles": dict(sorted(roles.items())), "t": ["".join(p[0] for p in pairs), "".join(p[1] for p in pairs)]}
with open(os.path.join(ROOT, "assets", "beta", "names.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
print(len(roles), "roles", len(pairs), "chars")

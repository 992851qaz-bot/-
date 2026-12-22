"""更新網頁傷害表用的檔案。HUD 的引擎改過、或想縮短訪客第一次同步的時間時執行：

    python tools/build_damage.py

只改了 damage-worker.js、想用「直接開啟檔案」預覽時，加 --offline 只重做第 4 項。

做四件事：
1. 從 ../GameZH_HUD 複製引擎與試算的原檔到 assets/damage/py/（網頁和 HUD 用同一份公式）
2. 把 HUD 已下載的 WWUID 資料打包成 assets/damage/wwuid.zip（訪客的瀏覽器之後會自己向 WWUID 檢查更新）
3. 從這台電腦的 OpenCC（pip install opencc）整理繁簡字典 zh.json，網頁認角色、聲骸、套裝名稱才會和 HUD 一致
4. 打包 offline.js：在這台電腦直接開啟 20260828.html（file://）時用，不會上傳到網站
"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

import opencc
import opencc_lite

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUD = os.path.join(os.path.dirname(SITE), "GameZH_HUD")
OUT = os.path.join(SITE, "assets", "damage")
SOURCES = ("app/services/wwuid_engine.py", "app/services/ww_static_data.py", "app/core/damage_trial.py")
SKIP = ("WutheringWavesUID/utils/map/1.json",)  # WWUID 產生排行樣板用的，傷害計算不會讀


def dictionary(config, sources):
    """只留下「逐字轉會轉錯」的詞，字典從好幾 MB 縮到幾百 KB。"""
    real, root = opencc.OpenCC(config), os.path.join(os.path.dirname(opencc.__file__), "clib")
    chars = {c: real.convert(c) for c in map(chr, (*range(0x3400, 0xA000), *range(0xF900, 0xFB00))) if len(real.convert(c)) == 1 and real.convert(c) != c}
    phrases = set()
    with tempfile.TemporaryDirectory() as folder:
        for name in sources:
            out = os.path.join(folder, name + ".txt")
            subprocess.run([os.path.join(root, "bin", "opencc_dict.exe"), "-i", os.path.join(root, "share", "opencc", name + ".ocd2"),
                            "-o", out, "-f", "ocd2", "-t", "text"], check=True)
            with open(out, encoding="utf-8") as f:
                phrases.update(line.split("\t")[0] for line in f if "\t" in line)
    lite = opencc_lite.OpenCC(config, (chars, {}))
    for phrase in sorted((p for p in phrases if len(p) > 1), key=lambda p: (len(p), p)):
        target = real.convert(phrase)
        if lite._convert(phrase) != target:
            lite.add(phrase, target)
    return [["".join(chars), "".join(chars.values())], lite.phrases]


def offline():
    """瀏覽器不讓 file:// 網頁讀旁邊的檔案，只能載入 script，所以把計算需要的檔案包成一支 js。"""
    names = ["damage-worker.js", "wwuid.zip", "wwuid.json", *(f"py/{name}" for name in sorted(os.listdir(os.path.join(OUT, "py"))) if name.endswith((".py", ".json")))]
    pack = {}
    for name in names:
        with open(os.path.join(OUT, name), "rb") as f:
            pack[name] = base64.b64encode(f.read()).decode()
    with open(os.path.join(OUT, "offline.js"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"window.GZDamagePack = {json.dumps(pack)};\n")


def main():
    tables = {"s2tw": dictionary("s2tw", ("STPhrases", "STPhrases_GeneratedFromRegionalPhrases", "TWVariantsPhrases")),
              "tw2s": dictionary("tw2s", ("TSPhrases", "TWVariantsRevPhrases"))}
    with open(os.path.join(OUT, "py", "zh.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(tables, f, ensure_ascii=False, separators=(",", ":"))
    shutil.copyfile(os.path.join(SITE, "tools", "opencc_lite.py"), os.path.join(OUT, "py", "opencc.py"))
    for rel in SOURCES:
        shutil.copyfile(os.path.join(HUD, rel), os.path.join(OUT, "py", os.path.basename(rel)))
    root = os.path.join(HUD, "userdata", "wwuid_engine")
    with open(os.path.join(root, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    files = {}
    with zipfile.ZipFile(os.path.join(OUT, "wwuid.zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path, sha in sorted(manifest["files"].items()):
            if path in SKIP:
                continue
            with open(os.path.join(root, path), "rb") as f:
                raw = f.read()
            if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != sha:
                sys.exit(f"檔案和清單對不上，請先在 HUD 按「同步 WWUID 引擎」：{path}")
            files[path] = sha
            z.writestr(zipfile.ZipInfo(path, (2026, 1, 1, 0, 0, 0)), raw, zipfile.ZIP_DEFLATED, 9)
    with open(os.path.join(OUT, "wwuid.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"updated": manifest["updated"], "files": files}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(files)} 個 WWUID 檔案，{os.path.getsize(os.path.join(OUT, 'wwuid.zip')) / 1e6:.2f} MB，資料時間 {manifest['updated']}")
    offline()


if __name__ == "__main__":
    offline() if "--offline" in sys.argv else main()

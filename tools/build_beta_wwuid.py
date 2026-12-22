"""產生新版用的 WWUID 評分權重與名稱：assets/beta/wwuid.json

    python tools/build_beta_wwuid.py

權重、角色和套裝取自 HUD 已同步的引擎；引擎比 GitHub 舊的檔案會直接下載新版（只放暫存，不改 HUD 的資料夾）。
"""
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUD = os.path.join(os.path.dirname(SITE), "GameZH_HUD")
sys.path[:0] = [HUD, os.path.join(HUD, "app", "services")]
from app.services import wwuid_engine as engine  # noqa: E402

ROOT = os.path.join(HUD, "userdata", "wwuid_engine")
U = "WutheringWavesUID/utils/"
CHARS, ICONS = U + "map/character/", U + "texture2d/attribute_effect/attr_"
STAT = {"暴击": "暴擊", "暴击伤害": "暴擊傷害", "攻击%": "攻擊百分比", "攻击": "攻擊", "生命%": "生命百分比", "生命": "生命", "防御%": "防禦百分比",
        "防御": "防禦", "共鸣效率": "共鳴效率", "属性伤害加成": "屬性傷害加成", "治疗效果加成": "治療效果加成"}
SKILLS = ("普攻傷害加成", "重擊傷害加成", "共鳴技能傷害加成", "共鳴解放傷害加成")
fetch = lambda url: urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "gamezh-build"}), timeout=30).read()


def props(table):
    return {STAT[k]: v for k, v in (table or {}).items() if k in STAT and v}


def convert(raw):
    base, skill = raw["sub_props"].get("技能伤害加成") or 0, (raw.get("skill_weight") or [0] * 4)
    sub = {**props(raw["sub_props"]), **{name: base * w for name, w in zip(SKILLS, skill) if base * w}}
    return {"name": engine.s2t(raw.get("name") or ""), "sub": sub, "main": {c: props(raw["main_props"].get(c)) for c in "431"},
            "best": {c: STAT.get((raw.get("max_main_props", {}).get(c + ".1") or [""])[0], "") for c in "431"}, "max": dict(zip("134", raw["score_max"]))}


def main():
    tree = {x["path"]: x["sha"] for x in json.loads(fetch(engine.TREE_URL))["tree"] if x["type"] == "blob"}
    wanted = [p for p in tree if p.startswith((CHARS, U + "map/detail_json/char/", U + "map/detail_json/weapon/")) and p.endswith(".json")] + [U + "map/id2name.json"]

    def load(path):
        try:
            with open(os.path.join(ROOT, path), "rb") as f:
                raw = f.read()
            if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() == tree[path]:
                return path, json.loads(raw), False
        except OSError:
            pass
        return path, json.loads(fetch(engine.RAW_BASE + urllib.parse.quote(path))), True

    with ThreadPoolExecutor(8) as pool:
        loaded = list(pool.map(load, wanted))
    data = {path: value for path, value, _ in loaded}
    engine._load_engine()
    known = {v["sc"]: v["tc"] for v in engine._build_id_maps()["char_info"].values()}
    attr = {1: "冷凝", 2: "熱熔", 3: "導電", 4: "氣動", 5: "衍射", 6: "湮滅"}
    roles, grades = {}, set()
    for path, info in data.items():
        if "/detail_json/char/" not in path:
            continue
        cid, sc = os.path.basename(path)[:-5], info["name"]
        if sc == "漂泊者":
            sc = f"漂泊者·{engine.t2s(attr[info['attributeId']])}"
        files = {os.path.basename(p)[:-5]: v for p, v in data.items() if p.startswith(f"{CHARS}{sc}/")}
        if "calc" not in files:
            continue
        rules = files.pop("condition", [])
        for raw in files.values():
            grades.add(json.dumps(sorted({json.dumps(g) for g in [raw["total_grade"], *raw["props_grade"]]})))
        roles[known.get(sc) or engine.s2t(sc)] = {
            "id": cid, "sc": sc, "el": attr[info["attributeId"]], "calc": {k: convert(v) for k, v in files.items()},
            "when": [[r["key"], r["value"] if r["key"] == "chain" else engine.s2t(r["value"]), r["choose"][:-5]] for r in rules if r["op"] == "=" and r["key"] in ("chain", "ph")]}
        if any(r["op"] != "=" or r["key"] not in ("chain", "ph") for r in rules):
            sys.exit(f"{sc} 用了新的條件寫法，wwuid.js 的 ww_calc 要先支援：{rules}")
    if len(grades) != 1 or len(json.loads(next(iter(grades)))) != 1:
        sys.exit(f"WWUID 的級距不再是每個角色相同，ui.js 要先支援：{grades}")
    out = {
        "source": engine.REPO, "grades": [round(x * 100, 4) for x in json.loads(json.loads(next(iter(grades)))[0])], "roles": roles,
        "weapons": {v["name"]: engine.s2t(v["name"]) for p, v in data.items() if "/detail_json/weapon/" in p},
        "sets": {p[len(ICONS):-4]: engine.s2t(p[len(ICONS):-4]) for p in tree if p.startswith(ICONS) and p.endswith(".png")},
    }
    target = os.path.join(SITE, "assets", "beta", "wwuid.json")
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(roles)} 個角色、{len(out['weapons'])} 把武器、{len(out['sets'])} 個套裝，{os.path.getsize(target) / 1024:.0f} KB；從 GitHub 補了 {sum(x[2] for x in loaded)} 個較新的檔案")


if __name__ == "__main__":
    main()

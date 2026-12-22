"""傷害表的試算：把 WWUID 引擎算好的一項傷害拆成各區，再套上額外增益、關掉增益或多一條詞條。純函式，不依賴介面。

輸入的 zones／effects／changes 來自 wwuid_engine.calculate_damage_table；公式和引擎的 calculate_expected_damage 相同。
"""
import re

_STATE = re.compile(r"\([^)]*\)")
TYPE_NAMES = {
    "attack_damage": "普攻", "hit_damage": "重擊", "skill_damage": "共鳴技能", "liberation_damage": "共鳴解放",
    "phantom_damage": "聲骸技能", "intro_skill_damage": "變奏技能",
}
SUBSTAT_TYPES = ("普攻", "重擊", "共鳴技能", "共鳴解放")  # 副詞條只有這四種傷害加成
FIELD_NAMES = {
    "atk_percent": "攻擊", "life_percent": "生命", "def_percent": "防禦", "atk_flat": "固定攻擊", "life_flat": "固定生命",
    "def_flat": "固定防禦", "crit_rate": "暴擊", "crit_dmg": "暴傷", "skill_ratio": "倍率", "skill_ratio_in_skill_description": "倍率",
    "dmg_bonus": "增傷", "dmg_deepen": "加深", "easy_damage": "易傷", "final_damage": "最終傷害",
    "defense_reduction": "減防", "defense_ignore": "無視防禦", "enemy_resistance": "減抗",
}
FLAT_FIELDS = ("atk_flat", "life_flat", "def_flat")
_SOURCE_PREFIX = {"攻擊": "atk", "生命": "life", "防禦": "def"}
# 一條中間檔位的副詞條：(百分比詞條, 數值), (固定值詞條, 數值)
_SOURCE_SUBSTATS = {"攻擊": (7.9, 40), "生命": (7.9, 390), "防禦": (10.0, 50)}
KEY_CHAIN_GAIN = 0.20  # 比前一鏈多這麼多就算關鍵鏈


def value_of(row):
    """這一項的平均數值（治療、護盾也在這個欄位）。"""
    return float((row or {}).get("expected_num") or 0)


def damage_type(zones):
    return TYPE_NAMES.get((zones or {}).get("damage_type") or "", "")


def _resistance(value):
    if value < 0:
        return 1 - value / 2
    return 0.2 / (0.2 + value) if value >= 0.8 else 1 - value


def evaluate(zones, extra=None, removed=()):
    """套上變動後重算。

    extra：{percent, flat, crit_rate, crit_dmg, dmg_bonus, dmg_deepen, defense_reduction}，百分比用小數；
    percent／flat 加在這一招吃的屬性上。removed：被關掉的增益的 changes（逐個扣回去）。
    回傳 {crit, expected, crit_rate, crit_dmg, steps:[(名稱, 倍數或數值, 乘之前, 乘之後)]}。
    """
    z, extra = dict(zones), extra or {}
    prefix = _SOURCE_PREFIX.get(z["source"])
    base = z["base"] + z["white"] * extra.get("percent", 0) + extra.get("flat", 0)
    for change in removed:
        for name, value in change.items():
            if name in z:
                z[name] -= value
            elif prefix and name == f"{prefix}_percent":
                base -= z["white"] * value
            elif prefix and name == f"{prefix}_flat":
                base -= value
    for name in ("crit_rate", "crit_dmg", "dmg_bonus", "dmg_deepen", "defense_reduction"):
        z[name] += extra.get(name, 0)
    attacker = z["character_level"] * 8 + 800
    defense = (z["enemy_level"] * 8 + 792) * (1 - min(1, z["defense_reduction"])) * (1 - min(1, z["defense_ignore"]))
    rate = 1.0 if z["always_crit"] else max(0.0, min(1.0, z["crit_rate"]))
    factors = [
        (z["source"] or "基礎", base), ("技能倍率", z["multi"]),
        ("倍率提升", (1 + z["skill_ratio"]) * (1 + z["skill_ratio_in_skill_description"])),
        ("增傷", 1 + z["dmg_bonus"]), ("加深", 1 + z["dmg_deepen"]),
        ("易傷", 1 + z["easy_damage"]), ("最終傷害", 1 + z["final_damage"]),
        ("怪物防禦", attacker / (attacker + defense)), ("怪物抗性", _resistance(z["enemy_resistance"])),
        ("暴擊期望", 1 + rate * (z["crit_dmg"] - 1)),
    ]
    steps, total = [], 1.0
    for index, (name, factor) in enumerate(factors):
        before, total = total, total * factor
        if index == 0 or name not in ("倍率提升", "易傷", "最終傷害") or abs(factor - 1) > 1e-6:
            steps.append((name, factor, before if index else 0.0, total))
    return {"crit": steps[-1][2] * z["crit_dmg"], "expected": total, "crit_rate": rate, "crit_dmg": z["crit_dmg"], "steps": steps}


def buffs(row):
    """真的改變了這一項數字的增益：[{id, name, text, change, parts:[(欄位, 文字)]}]；id 在換鏈、換武器後仍可對應。"""
    result, seen = [], {}
    for (name, text), change in zip(row.get("effects") or (), row.get("changes") or ()):
        prefix = _SOURCE_PREFIX.get((row.get("zones") or {}).get("source"))
        used = {k: v for k, v in change.items()
                if not k.startswith(("atk_", "life_", "def_")) or (prefix and k.startswith(prefix + "_"))}
        if not used:
            continue
        count = seen[(name, text)] = seen.get((name, text), 0) + 1
        parts = [(FIELD_NAMES[k], f"{v:,.0f}" if k in FLAT_FIELDS else f"{abs(v) * 100:.4g}%") for k, v in used.items()]
        result.append({"id": (name, text, count), "name": name, "text": text, "change": used, "parts": parts})
    return result


def substats(zones):
    """值得比較的一條副詞條：[(顯示名稱, 詞條名, 數值, evaluate 用的 extra)]。"""
    percent, flat = _SOURCE_SUBSTATS.get(zones["source"], (0, 0))
    source, kind = zones["source"], damage_type(zones)
    options = [("暴擊傷害", "暴擊傷害", 15.0, {"crit_dmg": 0.15})]
    if not zones["always_crit"]:
        options.append(("暴擊", "暴擊", 7.5, {"crit_rate": 0.075}))
    if percent:
        options += [(source, source + "百分比", percent, {"percent": percent / 100}), ("固定" + source, source, flat, {"flat": flat})]
    if kind in SUBSTAT_TYPES:
        options.append((kind + "加成", kind + "傷害加成", 7.9, {"dmg_bonus": 0.079}))
    return options


def substat_gains(zones, extra=None, removed=()):
    """多一條副詞條多多少，由高到低：[(名稱與數值, 比例)]。"""
    base = evaluate(zones, extra, removed)["expected"]
    if base <= 0:
        return []
    gains = []
    for title, _, amount, change in substats(zones):
        merged = dict(extra or {})
        for name, value in change.items():
            merged[name] = merged.get(name, 0) + value
        unit = "" if "flat" in change else "%"
        gains.append((f"{title} {amount:g}{unit}", evaluate(zones, merged, removed)["expected"] / base - 1))
    return sorted(gains, key=lambda item: -item[1])


def pool_substats(pool):
    """好幾招一起看時值得比較的副詞條（各招用得到的合併、不重複）：[(名稱與數值, 詞條名, 數值)]。"""
    options = {}
    for row in pool:
        for title, name, amount, change in substats(row["zones"]) if row.get("zones") else ():
            options.setdefault(name, (f"{title} {amount:g}{'' if 'flat' in change else '%'}", name, amount))
    return list(options.values())


def pool_gain(pool, name):
    """沒有聲骸可以加詞條時的估算：每一招各自套公式，再比合計。"""
    before = after = 0.0
    for row in pool:
        zones = row.get("zones")
        if not zones:
            continue
        change = next((option[3] for option in substats(zones) if option[1] == name), {})
        before += evaluate(zones)["expected"]
        after += evaluate(zones, change)["expected"]
    return after / before - 1 if before else 0.0


def good_echo(pool):
    """建議要刷的詞條：對這幾招合計最有幫助的四條，第五條放共鳴效率（不把五條都算成有用，比較接近實際刷得到的）。"""
    options = sorted(pool_substats(pool), key=lambda option: -pool_gain(pool, option[1]))
    picks = [(name, amount) for _, name, amount in options[:4]]
    return tuple(picks + [("共鳴效率", 8.4)] * (5 - len(picks)))


def chain_gains(values):
    """每一鏈比前一鏈多多少；第 0 鏈與還沒算好的是 None。"""
    return [None if not i or not values[i - 1] or values[i] is None else values[i] / values[i - 1] - 1 for i in range(len(values))]


def key_chains(values):
    """關鍵鏈：比前一鏈多 20% 以上；都沒有就取提升最多的那一鏈。"""
    gains = [gain or 0 for gain in chain_gains(values)]
    keys = [i for i, gain in enumerate(gains) if gain >= KEY_CHAIN_GAIN]
    if not keys and max(gains) > 0.005:
        keys = [gains.index(max(gains))]
    return keys


def chain_reason(before, after):
    """這一鏈為什麼變強：直接比前後兩鏈各區的數值，不靠引擎的說明文字（有些效果沒有附說明）。"""
    old, new = before.get("zones"), after.get("zones")
    if not old or not new:
        return ""
    parts = []
    if old["multi"] and abs(new["multi"] / old["multi"] - 1) > 0.005:
        parts.append(f"技能倍率 {(new['multi'] / old['multi'] - 1) * 100:+.0f}%")
    if old["base"] and abs(new["base"] / old["base"] - 1) > 0.005:
        parts.append(f"{new['source'] or '基礎'} {(new['base'] / old['base'] - 1) * 100:+.0f}%")
    ratio = new["skill_ratio"] + new["skill_ratio_in_skill_description"] - old["skill_ratio"] - old["skill_ratio_in_skill_description"]
    changes = [("倍率", ratio)] + [(FIELD_NAMES[k], new[k] - old[k]) for k in (
        "crit_rate", "crit_dmg", "dmg_bonus", "dmg_deepen", "easy_damage", "final_damage")]
    parts += [f"{name} {value * 100:+.4g}%" for name, value in changes if abs(value) > 0.0005]
    parts += [f"{FIELD_NAMES[k]} {abs(new[k] - old[k]) * 100:.4g}%" for k in ("defense_reduction", "defense_ignore", "enemy_resistance")
              if abs(new[k] - old[k]) > 0.0005]
    return "、".join(parts)


def split_rows(rows):
    """分成單人項目與配隊項目：(主清單索引, {主清單索引: [配隊索引]})。

    配隊項目的名稱最後一段是招式名；找不到對應單人招式的配隊項目直接放進主清單，才不會選不到。
    """
    solo = [i for i, row in enumerate(rows) if not row.get("team")]
    names = {clean_title(rows[i]["title"]): i for i in reversed(solo)}
    teams = {}
    for i, row in enumerate(rows):
        if not row.get("team"):
            continue
        parts = row["title"].split("/")
        skill = clean_title(parts[-1])
        owner = names.get(skill)
        if owner is None and len(skill) >= 3:  # 寫法略有不同（多了招式類型或狀態）：只有唯一一招且括號內的狀態相同才算（2 輪合計不能拿來和單次比）
            near = [i for name, i in names.items() if (skill in name or name in skill) and _STATE.findall(skill) == _STATE.findall(name)]
            owner = near[0] if len(near) == 1 else None
        if owner is None:
            solo.append(i)
        else:
            teams.setdefault(owner, []).append(i)
    return solo, teams


def clean_title(title):
    return str(title or "").strip(" ·・")

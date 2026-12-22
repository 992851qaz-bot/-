"""網頁版傷害表：在瀏覽器（Pyodide）裡把 HUD 的引擎與試算接給 damage.js。

wwuid_engine.py、damage_trial.py、ww_static_data.py 是 GameZH_HUD 的原檔（用 tools/build_damage.py 複製，不要在這裡改）；
這支檔案對應 HUD 的 app/ui/damage_window.py：同樣的排序、文字與建議，只是把畫面換成 JSON。
"""
import copy
import difflib
import json
import re
import sys
import time
import types

ENGINE_HOME = "/engine"


def _install_stubs():
    """引擎用到、但瀏覽器沒有的模組：路徑、同步用的 ssl、攻略站資料。"""
    app, core, paths = types.ModuleType("app"), types.ModuleType("app.core"), types.ModuleType("app.core.paths")
    app.__path__, core.__path__ = [], []
    paths.USER_DIR = ENGINE_HOME
    # 引擎評分時會順便算 HUD 主畫面用的檔位與前三詞條；傷害表只用總分和評級，這些給空表即可
    gamedata, scoring = types.ModuleType("app.core.gamedata"), types.ModuleType("app.core.scoring")
    gamedata.SUB_STAT_MAX_VALUES, gamedata.TIER_LOOKUP_TABLE = {}, {}
    scoring.substat_tier = lambda *_: 0
    app.core, core.paths, core.gamedata, core.scoring = core, paths, gamedata, scoring
    sys.modules.update({"app": app, "app.core": core, "app.core.paths": paths, "app.core.gamedata": gamedata, "app.core.scoring": scoring})
    sys.modules.setdefault("ssl", types.ModuleType("ssl"))


if "app.core.paths" not in sys.modules:
    _install_stubs()

import damage_trial as trial  # noqa: E402
import wwuid_engine  # noqa: E402

SKILL_KEYS = ("常态攻击", "共鸣技能", "共鸣回路", "共鸣解放", "变奏技能")
ENEMY = (90, 10)
WEAPON_ROWS = 7
STEP_FIELDS = {"倍率提升": ("skill_ratio", "skill_ratio_in_skill_description"), "增傷": ("dmg_bonus",), "加深": ("dmg_deepen",),
               "易傷": ("easy_damage",), "最終傷害": ("final_damage",), "怪物防禦": ("defense_reduction", "defense_ignore"),
               "怪物抗性": ("enemy_resistance",), "暴擊期望": ("crit_rate", "crit_dmg")}
ENGINE_SUBSTATS = (("暴擊傷害", 15.0), ("暴擊", 7.5), ("攻擊百分比", 7.9), ("生命百分比", 7.9), ("防禦百分比", 10.0), ("共鳴效率", 8.4))
_ROVER = {"光": "衍射", "暗": "湮滅", "風": "氣動", "電": "導電", "熱": "熱熔"}


def percent(value, digits=0):
    return f"{'+' if value >= 0 else '−'}{abs(value) * 100:.{digits}f}%"


def gain_text(value):
    if value is None:
        return ""
    return f"{1 + value:.2f}倍" if value >= 0.995 else percent(value, 1) if abs(value) > 0.005 else "沒差"


def _plain(name):
    return re.sub(r"[·・.\s（）()\-]", "", str(name or ""))


def _closest(name, options, cutoff):
    """名稱寫法不同或辨識錯字時，找最像的一個；有兩個一樣像就不猜。"""
    plain = _plain(name)
    if not plain:
        return None
    scored = sorted(((difflib.SequenceMatcher(None, plain, _plain(o)).ratio(), o) for o in options), reverse=True)
    if not scored or scored[0][0] < cutoff or (len(scored) > 1 and scored[0][0] - scored[1][0] < 0.05):
        return None
    return scored[0][1]


def _kind(row):
    return "治療" if "治療" in row["title"] else "護盾" if "護盾" in row["title"] or "盾量" in row["title"] else "傷害"


def _team(row):
    return "＋".join(row["team"])


def _skill_name(row):
    return trial.clean_title(row["title"].split("/")[-1] if row.get("team") else row["title"])


def _sonata(name):
    """站內有幾個套裝用了不同譯字（絕空冥雷＝徹空冥雷），換成 WWUID 的名稱。"""
    known = wwuid_engine._load_engine()["asc_sonata"].sonata_id_data
    found = wwuid_engine.resolve_sonata_sc(name)
    return found if not found or found in known else _closest(found, [k for k in known if len(k) == len(found)], 0.55) or found


class Table:
    def __init__(self):
        self.roles = wwuid_engine.supported_damage_characters()
        self.name, self.echoes, self.cache, self.queue, self.error = "", {}, {}, [], ""
        self.record, self.weapons = {}, []

    # ---- 角色 ----
    def match_role(self, name):
        name = str(name or "").strip()
        if not name:
            return None
        if "漂泊者" in name:
            rest = name.replace("漂泊者", "")
            element = next((e for e in _ROVER.values() if e in rest), None) or next((e for k, e in _ROVER.items() if k in rest), None)
            rover = f"漂泊者·{element}"
            return rover if rover in self.roles else None
        if name in self.roles:
            return name
        same = next((r for r in self.roles if _plain(r) == _plain(name)), None)
        if same:
            return same
        name = _plain(re.sub(r"[（(].*?[）)]", "", name).replace("鑑", "鑒"))  # 「秧秧(舊)」→ 秧秧
        # 只比字數相同的，「露西爾」才不會變成「露西」
        return _closest(name, [r for r in self.roles if len(_plain(r)) == len(name)], 0.66)

    def _limit(self):
        """WWUID 替這個角色設定的推薦武器與套裝。"""
        data = getattr(wwuid_engine._load_engine()["calc_script"], "limit_data", None) or {}
        cid = wwuid_engine.resolve_char_id(self.name)
        entry = next((e for e in data.get("charList") or () if str(e.get("charId")) == str(cid)), None) or {}
        return entry, data.get("sonataLib") or ()

    def _recommended_weapon(self, ids):
        weapon = str(self._limit()[0].get("weaponId") or "")
        return weapon if weapon in ids else wwuid_engine.default_weapon_for(self.name)

    def load(self, name, source):
        """換角色。source：網頁的分析結果 {weapon, chain, echoes:{號位: HUD 格式}}，沒有紀錄時是 None。"""
        source = source or {}
        self.name, self.cache, self.queue = name, {}, []
        self.echoes = {str(k): v for k, v in sorted((source.get("echoes") or {}).items())}
        for echo in self.echoes.values():
            echo["sonata_name"] = _sonata(echo.get("sonata_name") or "")
        self.weapons = wwuid_engine.weapons_for_character(name)
        ids = [w[0] for w in self.weapons]
        written = str(source.get("weapon") or "").strip()
        weapon = wwuid_engine.resolve_weapon_id(written) if written else None
        if written and weapon not in ids:
            near = _closest(written, [w[1] for w in self.weapons], 0.6)
            weapon = next((w[0] for w in self.weapons if w[1] == near), None)
        known = weapon in ids
        weapon = weapon if known else self._recommended_weapon(ids)
        self.record = {
            "chain": max(0, min(6, int(source.get("chain") or 0))), "weapon": str(weapon) if weapon in ids else (ids[0] if ids else ""),
            "weapon_known": known, "rank": 1 if known and next(w[2] for w in self.weapons if w[0] == weapon) >= 5 else 5 if known else 1,
            "level": 90, "skills": [10] * 5,
        }
        first, first_known = self._first_echo()
        self.record["first"] = first
        return {"name": name, "record": self.record, "weapons": [{"id": w, "name": n, "star": s} for w, n, s in self.weapons],
                "firsts": self._first_choices(), "first_known": first_known, "echo_count": len(self.echoes)}

    def _first_choices(self):
        """首位聲骸的選單：和第 1 顆同 COST，同套裝的排前面。"""
        if not self.echoes:
            return []
        maps, data = wwuid_engine._build_id_maps(), wwuid_engine._load_engine()["asc_echo"].echo_id_data
        lead = self.echoes[min(self.echoes)]
        sonata, cost = wwuid_engine.resolve_sonata_sc(lead.get("sonata_name") or ""), int(lead.get("cost") or 4)
        found = {}
        for eid, title in maps["echo_title"].items():
            groups = (data.get(eid) or {}).get("group") or {}
            sets = [g.get("name") for g in groups.values() if isinstance(g, dict)] if isinstance(groups, dict) else []
            # COST 以 WWUID 的強度等級為準（內建對照表有幾顆寫錯，例如「角」）；沒有才查表
            real = {0: 1, 1: 3, 2: 4, 3: 4}.get((data.get(eid) or {}).get("intensityCode"), maps["echo_cost"].get(eid))
            if real == cost and sets:
                same = sonata in sets
                found[title] = max(found.get(title, False), same)
        named = wwuid_engine.match_echo_id(lead.get("name") or "", cost)
        if named:  # 紀錄裡有名稱的那一顆一定要在選單上
            found.setdefault(maps["echo_title"].get(str(named), lead["name"]), True)
        return [{"name": t, "same": s} for t, s in sorted(found.items(), key=lambda item: (not item[1], item[0]))]

    def _first_echo(self):
        """第 1 顆的名稱。官方角色卡沒有聲骸名稱，就用 WWUID 替這個套裝推薦的那一顆。"""
        if not self.echoes:
            return "", True
        lead = self.echoes[min(self.echoes)]
        name, cost = str(lead.get("name") or ""), int(lead.get("cost") or 4)
        maps = wwuid_engine._build_id_maps()
        if name:
            eid = wwuid_engine.match_echo_id(name, cost)
            if eid:
                return maps["echo_title"].get(str(eid), name), True
        sonata = wwuid_engine.resolve_sonata_sc(lead.get("sonata_name") or "")
        choices = [c["name"] for c in self._first_choices() if c["same"]]
        entry, library = self._limit()
        ordered = sorted(library, key=lambda lib: lib.get("libId") != entry.get("sonataLibId"))
        for lib in ordered:
            for fetter in lib.get("fetterList") or ():
                if fetter.get("fetterDetailName") != sonata:
                    continue
                for item in fetter.get("equipPhantomList") or ():
                    title = maps["echo_title"].get(str(item.get("phantomId")))
                    if title in choices:
                        return title, False
        return (choices[0] if len(choices) == 1 else ""), False

    # ---- 計算 ----
    def _conditions(self, s):
        if s["mode"] == 1:
            return (int(s["level"]), tuple(int(v) for v in s["skills"]), int(s["enemy_level"]), int(s["enemy_res"]))
        return (self.record["level"], tuple(self.record["skills"]), *ENEMY)

    def _key(self, s, **change):
        g = {"chain": s["chain"], "weapon": s["weapon"], "rank": s["rank"], "first": s["first"], "variant": None,
             "conditions": self._conditions(s), **change}
        return (g["chain"], g["weapon"], g["rank"], g["first"], g["conditions"], g["variant"])

    def _record_key(self):
        r = self.record
        return (r["chain"], r["weapon"], r["rank"], r["first"], (r["level"], tuple(r["skills"]), *ENEMY), None)

    def _with(self, first, variant):
        echoes = copy.deepcopy(self.echoes)
        if echoes:
            lead = echoes[min(echoes)]
            lead["name"] = first
            if variant and variant[0] == "swap":
                echoes[variant[1]]["substats"] = [{"name": n, "val": v} for n, v in variant[2]]
            elif variant:
                lead["substats"] = [*(lead.get("substats") or ()), {"name": variant[1], "val": variant[2]}]
        return echoes

    def calculate(self, key):
        if key not in self.cache:
            chain, weapon, rank, first, (level, skills, enemy_level, enemy_res), variant = key
            try:
                self.cache[key] = wwuid_engine.calculate_damage_table(
                    self.name, self._with(first, variant), level=level, chain=chain, weapon_id=weapon, weapon_level=90, weapon_rank=rank,
                    skill_levels=dict(zip(SKILL_KEYS, skills)), enemy_level=enemy_level, enemy_resistance=enemy_res)
            except Exception as exc:
                self.error = str(exc)
                self.cache[key] = None
        return self.cache[key]

    def _want(self, key):
        if key in self.cache:
            return self.cache[key]
        if key not in self.queue:
            self.queue.append(key)
        return None

    def work(self, milliseconds):
        end = time.perf_counter() + milliseconds / 1000
        while self.queue and time.perf_counter() < end:
            self.calculate(self.queue.pop(0))
        return len(self.queue)

    # ---- 畫面 ----
    def view(self, s):
        """依目前條件回傳整個畫面要顯示的內容；pending 是還沒補算完的組合數。"""
        if len(self.cache) > 1500:
            self.cache.clear()
        self.queue, self.error = [], ""
        result = self.calculate(self._key(s))
        if not result or not result["rows"]:
            return {"error": f"無法計算「{self.name}」的傷害表：{self.error or '這個角色目前沒有傷害計算項目'}", "pending": 0}
        rows, row = result["rows"], int(s.get("row", -1))
        if not 0 <= row < len(rows):
            solo, _ = trial.split_rows(rows)
            damage = [i for i in solo if rows[i].get("zones")] or solo
            row = max(damage, key=lambda i: trial.value_of(rows[i]))
        self.row, self.overall = row, bool(s.get("overall")) and s["mode"] == 0
        out = self._advanced(s, result) if s["mode"] == 1 else self._basic(s, result)
        out.update(row=row, pending=len(self.queue))
        return out

    def _value(self, result):
        rows = (result or {}).get("rows") or ()
        if self.overall:
            return sum(trial.value_of(rows[i]) for i in self._overall_pool(rows)) or None
        return trial.value_of(rows[self.row]) or None if 0 <= self.row < len(rows) else None

    @staticmethod
    def _overall_pool(rows):
        """總攬包含哪些項目：所有單人傷害招式；沒有傷害招式的角色改用第一種（治療或護盾）。"""
        solo = [i for i, row in enumerate(rows) if not row.get("team") and trial.value_of(row) > 0]
        kind = "傷害" if any(_kind(rows[i]) == "傷害" for i in solo) or not solo else _kind(rows[solo[0]])
        return [i for i in solo if _kind(rows[i]) == kind]

    @staticmethod
    def _chain_reason(before, after, pool):
        """關鍵鏈的原因；總攬時說明貢獻最多的那一招。"""
        top = max(pool, key=lambda i: trial.value_of(after[i]) - trial.value_of(before[i]))
        reason = trial.chain_reason(before[top], after[top])
        return f"主要是{_skill_name(after[top])}{'：' if reason else ''}{reason}" if len(pool) > 1 else reason

    def _own_rank(self, weapon, star):
        return self.record["rank"] if weapon == self.record["weapon"] else 1 if star >= 5 else 5

    def _basic(self, s, result):
        rows, row = result["rows"], result["rows"][self.row]
        overall, pool = self.overall, self._overall_pool(rows)
        focus = [rows[i] for i in pool] if overall else [row]  # 這一頁在分析的項目
        kind = _kind(focus[0]) if focus else "傷害"
        zones, now = None if overall else row.get("zones"), sum(trial.value_of(item) for item in focus)
        solo, teams = trial.split_rows(rows)
        out = {"who": self._who(result), "overall": overall}
        mine = self._value(self.calculate(self._record_key())) or 0
        if overall:
            title = f"總攬（{len(focus)} 項合計）"
            crit = sum(item["crit_num"] or trial.value_of(item) for item in focus)
            big = {"caption": f"總攬　{len(focus)} 個單人項目各算一次的合計", "value": f"{now:,.0f}", "crit_title": "全部打出暴擊時",
                   "crit": f"{crit:,.0f}" if any(item["crit_num"] for item in focus) else ""}
        else:
            title = _skill_name(row) + (f"，配{_team(row)}" if row.get("team") else "")
            big = {"caption": f"{title}　平均{'打' if kind == '傷害' else kind}", "value": row["expected"], "crit_title": "打出暴擊時",
                   "crit": row["crit"] if row["crit_num"] else ""}
        differs = mine > 0 and abs(now / mine - 1) > 0.001
        out["big"] = {**big, "versus": percent(now / mine - 1, 1) if differs else "", "good": now >= mine}
        out["skill_hint"] = "點一招只看那一招" if overall else "再點一次取消選取，改看總攬"
        out["advice_scope"] = f"根據{title}" if overall else f"根據招式：{title}"
        owner = next((i for i, items in teams.items() if self.row in items), self.row)
        order = sorted(solo, key=lambda i: (_kind(rows[i]) != "傷害", -trial.value_of(rows[i])))
        tops = {k: max([trial.value_of(rows[i]) for i in solo if _kind(rows[i]) == k] or [1]) or 1 for k in ("傷害", "治療", "護盾")}
        out["skills"] = [{
            "row": i, "text": _skill_name(rows[i]), "sub": _team(rows[i]) if rows[i].get("team") else trial.damage_type(rows[i].get("zones")),
            "ratio": trial.value_of(rows[i]) / tops[_kind(rows[i])], "value": rows[i]["expected"], "alt": _kind(rows[i]) != "傷害",
            "tip": rows[i]["title"], "on": not overall and i == owner} for i in order]
        used = trial.damage_type(zones)
        out["type_note"] = (f"這招吃的是「{used}傷害加成」，其他招式類型的加成對它沒有用。" if used in trial.SUBSTAT_TYPES else
                            f"這招算{used}傷害，副詞條的四種傷害加成對它沒有用。" if used else "")
        if overall:  # 合計由哪些傷害類型組成
            shares = {}
            for item in focus:
                name = trial.damage_type(item.get("zones")) or "其他"
                shares[name] = shares.get(name, 0) + trial.value_of(item)
            out["type_note"] = ("合計由" + "、".join(f"{n} {v / now * 100:.1f}%" for n, v in sorted(shares.items(), key=lambda x: -x[1]))
                                + " 組成。每項各算一次，不是實際輸出占比。" if now and kind == "傷害" else "每項各算一次的合計，不是實際輸出占比。")
        group, alone = [] if overall else teams.get(owner) or [], trial.value_of(rows[owner])
        out["team_title"] = f"帶誰一起，{_skill_name(rows[owner])}更痛？" if group else ""
        out["teams"] = [{
            "row": i, "text": _team(rows[i]) if i != owner else "自己打", "value": rows[i]["expected"],
            "avatars": rows[i]["team"] if i != owner else [], "note": f"{trial.value_of(rows[i]) / alone:.2f} 倍" if i != owner and alone else "",
            "tip": rows[i]["title"], "on": i == self.row,
        } for i in [owner] + sorted(group, key=lambda i: -trial.value_of(rows[i]))] if group else []

        by_chain = [self._want(self._key(s, chain=c)) for c in range(7)]
        by_rank = [self._want(self._key(s, rank=r)) for r in range(1, 6)]
        chains, ranks = [self._value(r) for r in by_chain], [self._value(r) for r in by_rank]
        keys = trial.key_chains(chains) if all(chains) else []
        out["keys"] = keys
        out["weapon_name"] = next((w[1] for w in self.weapons if w[0] == s["weapon"]), result["weapon_name"])
        chart = {"kind": s["chart"], "note": []}
        if s["chart"] == 0:
            chart.update(self._columns(chains, range(7), "鏈", s["chain"], keys))
            chart["note"] = [(f"關鍵 {c} 鏈", self._chain_reason(by_chain[c - 1]["rows"], by_chain[c]["rows"], pool if overall else [self.row]) or "提升最多")
                             for c in keys if c] or ([("", "每一鏈對這一項都沒有影響")] if all(chains) else [])
        elif s["chart"] == 1:
            chart.update(self._columns(ranks, range(1, 6), "階", s["rank"] - 1, ()))
            total = ranks[4] / ranks[0] - 1 if ranks[0] and ranks[4] else None
            if total is not None:
                chart["note"] = [("", f"疊到 5 階比 1 階共 {percent(total, 1)}" if total > 0.005 else "疊階對這一項沒有影響")]
        else:
            chart.update(self._weapon_rows(s))
        out["chart"] = chart
        out.update(self._advice(s, result, focus, now, chains, ranks, keys))
        out["pool"] = self._pool_substats(s, rows, row, solo, pool)
        panel, element = result["panel"], result["element"]
        items = [("攻擊", "攻擊"), ("生命", "生命"), ("防禦", "防禦"), ("共鳴效率", "共鳴效率"), ("暴擊", "暴擊"), ("暴傷", "暴擊傷害"),
                 (f"{element}加成", f"{element}傷害加成")] + ([(f"{used}加成", f"{used}傷害加成")] if used in trial.SUBSTAT_TYPES else [])
        out["panel"] = [(name, panel.get(key, "--")) for name, key in items]
        out["echoes"] = [{"text": f"{e['slot']} 號　{e['name']}", "ratio": min(1.0, e["score"] / 50), "grade": e["grade"],
                          "value": f"{e['grade']} {e['score']:.2f}"} for e in result.get("echo_scores") or ()]
        return out

    @staticmethod
    def _columns(values, labels, unit, index, keys):
        top = max([v for v in values if v] or [1])
        return {"columns": [{"label": str(label), "ratio": (v or 0) / top, "gain": gain_text(g), "key": i in keys, "on": i == index,
                             "tip": f"{label} {unit}：{v:,.0f}" if v else ""}
                            for i, (label, v, g) in enumerate(zip(labels, values, trial.chain_gains(values)))]}

    def _who(self, result):
        count = len(self.echoes)
        notes = []
        if not count:
            notes.append("這個角色還沒有分析紀錄，先用空聲骸試算。分析角色卡後會自動帶入。")
        elif count < 5:
            notes.append(f"只有 {count}/5 顆聲骸，實際傷害會更高。")
        missing = result.get("unknown_sets") or []
        if missing:
            notes.append(f"{'、'.join(missing)} 號沒有認出套裝，傷害可能偏低。")
        if not self.record["weapon_known"]:
            notes.append("沒有武器紀錄，先用 WWUID 推薦的武器。")
        if count:
            notes.append(f"角色卡沒有武器階數和技能等級，先當 {self.record['rank']} 階、技能 10 級。")
        return {"name": self.name, "line": f"{result['element']}　{result['level']} 級",
                "score": f"聲骸總分 {result['total_score']:.2f}（{result['total_grade']}）" if count else "還沒有聲骸紀錄",
                "sets": "、".join(f"{n}（{p} 件）" for n, p in result["sonatas"]) or "無套裝", "notes": notes}

    def _weapon_rows(self, s):
        mine, items = None, []
        for wid, name, star in self.weapons:
            if star < 4 and wid not in (s["weapon"], self.record["weapon"]):
                continue
            rank = self._own_rank(wid, star)
            value = self._value(self._want(self._key(s, weapon=wid, rank=rank)))
            if value:
                items.append((value, wid, name, rank))
            if wid == self.record["weapon"]:
                mine = value
        if not mine or self.queue:
            return {"weapons": [], "note": [("", "正在計算各武器…")]}
        items.sort(key=lambda item: -item[0])
        shown = items[:WEAPON_ROWS]
        for wid in {s["weapon"], self.record["weapon"]} - {item[1] for item in shown}:
            extra = next((item for item in items if item[1] == wid), None)
            if extra:
                shown = shown[:WEAPON_ROWS - 1] + [extra] if len(shown) >= WEAPON_ROWS else shown + [extra]
        shown.sort(key=lambda item: -item[0])
        return {"note": [("", f"5★ 算 1 階、4★ 算 5 階。{'比所有單人招式的合計' if self.overall else '只比這一招'}，WWUID 沒算到的條件效果不會列入。")], "weapons": [{
            "id": wid, "rank": rank, "text": name, "ratio": value / shown[0][0], "tip": f"{name} {rank} 階：{value:,.0f}",
            "value": "現在" if wid == self.record["weapon"] else percent(value / mine - 1, 1), "mine": wid == self.record["weapon"],
            "on": wid == s["weapon"]} for value, wid, name, rank in shown]}

    def _advice(self, s, result, focus, now, chains, ranks, keys):
        pool, advice, chain, rank = [item for item in focus if item.get("zones")], [], s["chain"], s["rank"]
        target = "合計" if self.overall else "這招"
        if now > 0:
            for goal_chain in range(chain + 1, 7):
                value = chains[goal_chain]
                if value and value / now - 1 > 0.005:
                    goal = next((c for c in keys if c > chain), None)
                    detail = (f"{chain + 1} 鏈對{target}沒有幫助，要到 {goal_chain} 鏈" if goal_chain > chain + 1 else
                              "這一鏈就是關鍵鏈" if goal == goal_chain else
                              f"關鍵在 {goal} 鏈，抽到那裡共 {percent(chains[goal] / now - 1, 1)}" if goal else f"現在 {chain} 鏈")
                    advice.append(("要抽", f"抽到 {goal_chain} 鏈", detail, value / now - 1))
                    break
            if rank < 5 and ranks[rank]:
                advice.append(("要抽", f"武器疊到 {rank + 1} 階", f"現在 {rank} 階", ranks[rank] / now - 1))
            if pool and self.echoes:
                wanted = trial.good_echo(pool)
                names = "、".join(n.replace("傷害加成", "加成").replace("百分比", "%").replace("暴擊傷害", "暴傷") for n, _ in wanted[:4])
                swaps = []
                for echo in result["echo_scores"]:
                    value = self._value(self._want(self._key(s, variant=("swap", echo["slot"], wanted)))) if echo["slot"] in self.echoes else None
                    if value:
                        swaps.append(("刷聲骸", f"換掉 {echo['slot']} 號：{echo['name']}", f"換有{names}的", value / now - 1))
                advice += sorted(swaps, key=lambda item: -item[3])[:2]
        advice = sorted((a for a in advice if a[3] > 0.005), key=lambda a: -a[3])
        note = ""
        if self.queue:
            note = "" if advice else "正在計算…"
        elif not advice:
            note = "這一項已經沒有明顯的提升空間。" if self.echoes else "分析角色卡後會告訴你先換哪一顆。"
        elif any(a[0] == "刷聲骸" for a in advice):
            note = "刷聲骸以中間檔位的詞條估算，另含一條共鳴效率。"
        return {"advice": [{"tag": t, "title": a, "detail": d, "gain": percent(g, 1)} for t, a, d, g in advice], "advice_note": note}

    def _pool_substats(self, s, rows, row, solo, overall_pool):
        """多一條副詞條對「總攬」或「選的招式所屬的類型」多多少；範圍內每一招各算一次再比合計，選配隊時只看同一隊。"""
        kind, used = _kind(row), trial.damage_type(row.get("zones"))
        name = used or ("這一招" if kind == "傷害" else kind)
        if self.overall:
            pool = overall_pool
        elif used:
            pool = [i for i, item in enumerate(rows) if trial.damage_type(item.get("zones")) == used and item.get("team") == row.get("team")]
        elif kind != "傷害":
            pool = [i for i in solo if _kind(rows[i]) == kind]
        else:
            pool = [self.row]
        pool = [i for i in pool if trial.value_of(rows[i]) > 0]
        items = [rows[i] for i in pool]
        kind = _kind(items[0]) if items else kind
        options = trial.pool_substats(items) or [(f"{n.replace('百分比', '')} {a:g}%", n, a) for n, a in ENGINE_SUBSTATS]
        base, gains = sum(trial.value_of(item) for item in items), []
        for title, stat, amount in options if base else ():
            if not self.echoes:
                gains.append((title, trial.pool_gain(items, stat)))
                continue
            result = self._want(self._key(s, variant=("add", stat, amount)))
            if result:
                gains.append((title, sum(trial.value_of(result["rows"][i]) for i in pool) / base - 1))
        gains = sorted(gains, key=lambda item: -item[1])[:5]
        scope = "所有單人招式" if self.overall else f"{name}類型" if used else name
        team = f"（{_team(row)}）" if not self.overall and used and row.get("team") else ""
        return {"title": f"多一條副詞條，{kind}多多少？", "tabs": ["總攬", f"{name}類型" if used else name], "rows": self._gain_rows(gains),
                "note": f"{scope}{team}共 {len(pool)} 項，每項各算一次加總，不是實際輸出占比" if len(pool) > 1 else
                f"只有 1 項：{_skill_name(items[0])}{team}" if items else ""}

    @staticmethod
    def _gain_rows(gains):
        top = max([g for _, g in gains] or [0]) or 1
        return [{"text": t, "ratio": max(0.0, g / top), "value": percent(g, 1) if g > 0.0005 else "0%"} for t, g in gains]

    def _advanced(self, s, result):
        rows, row = result["rows"], result["rows"][self.row]
        zones, kind = row.get("zones"), _kind(row)
        buffs = trial.buffs(row) if zones else []
        off = {tuple(item) for item in s.get("removed") or ()}
        removed = [b["change"] for b in buffs if b["id"] in off]
        extra = {k: v / 100 for k, v in (s.get("extras") or {}).items() if v} if zones else {}
        shown = trial.evaluate(zones, extra, removed) if zones else None
        touched = bool(extra or removed)
        now = shown["expected"] if touched else trial.value_of(row)
        crit = shown["crit"] if touched else row["crit_num"]
        pin = s.get("pin")
        title, value = ("對照", pin["value"]) if pin and pin["row"] == self.row else ("我的紀錄", self._value(self.calculate(self._record_key())) or 0)
        change = now / value - 1 if value else 0
        out = {
            "who": self._who(result), "now": now, "splittable": bool(zones), "source": (zones or {}).get("source") or "攻擊",
            "rows": [f"{_skill_name(r)}（{_team(r)}）" if r.get("team") else _skill_name(r) for r in rows],
            "big": {"caption": "平均期望" if kind == "傷害" else f"平均{kind}", "value": f"{now:,.0f}" if touched else row["expected"],
                    "crit": (f"{crit:,.0f}" if touched else row["crit"]) if crit else "",
                    "against": f"{title} {value:,.0f}", "versus": "相同" if abs(change) < 0.0005 else percent(change, 1), "good": change > -0.0005},
            "steps": self._steps(s, shown, zones, extra, buffs, off) if zones else [],
            "sub_title": f"多一條副詞條，{kind}多多少？",
            "substats": self._substats(s, row, zones, extra, removed),
            "buff_title": f"生效的增益（{len(buffs) - len(removed)}／{len(buffs)}）" if zones else "生效的增益",
        }
        out["buffs"] = [{"id": b["id"], "name": b["name"], "text": b["text"], "parts": [f"{n} {t}" for n, t in b["parts"]], "off": b["id"] in off}
                        for b in buffs] if zones else [{"id": None, "name": n, "text": t, "parts": [], "off": False}
                                                       for n, t in row["effects"] if n not in ("敵人抗性", "敵人等級")]
        return out

    def _steps(self, s, shown, zones, extra, buffs, off):
        prefix = {"攻擊": "atk", "生命": "life", "防禦": "def"}.get(zones["source"], "")
        lead = {"增傷": f"面板{trial.damage_type(zones)}加成", "怪物防禦": f"怪物 {zones['enemy_level']} 級", "怪物抗性": f"怪物抗性 {s['enemy_res']}%",
                "暴擊期望": f"暴擊 {shown['crit_rate'] * 100:.1f}%　暴傷 {shown['crit_dmg'] * 100:.1f}%", "技能倍率": "依招式與技能等級"}
        extra_names = {"增傷": "dmg_bonus", "加深": "dmg_deepen", "怪物防禦": "defense_reduction"}
        top, result = max(step[3] for step in shown["steps"]) or 1, []
        for name, factor, before, after in shown["steps"]:
            fields = STEP_FIELDS.get(name) or ((f"{prefix}_percent", f"{prefix}_flat") if name == zones["source"] and prefix else ())
            parts = [lead[name]] if name in lead else []
            if name == zones["source"]:
                parts.append("面板")
            for b in buffs:
                values = [abs(b["change"][f]) for f in fields if f in b["change"]]
                if b["id"] not in off and values:
                    parts.append(f"{b['name'].split('-')[0]} " + "＋".join(f"{v:,.0f}" if v > 20 else f"{v * 100:.4g}%" for v in values))
            bonus = extra.get("percent" if name == zones["source"] else extra_names.get(name, ""))
            if bonus:
                parts.append(f"額外 {bonus * 100:.0f}%")
            result.append({"name": name, "factor": f"{factor:,.0f}" if not before else f"× {factor:.2f}", "from": "、".join(parts),
                           "before": before / top, "after": after / top, "value": f"{after:,.0f}"})
        return result

    def _substats(self, s, row, zones, extra, removed):
        base, gains = trial.value_of(row), []
        if zones and (extra or removed or not self.echoes):
            gains = trial.substat_gains(zones, extra, removed)
        elif base > 0 and self.echoes:
            options = [(f"{t} {a:g}{'' if 'flat' in c else '%'}", n, a) for t, n, a, c in trial.substats(zones)] if zones else \
                [(f"{n.replace('百分比', '')} {a:g}%", n, a) for n, a in ENGINE_SUBSTATS]
            for title, name, amount in options:
                value = self._value(self._want(self._key(s, variant=("add", name, amount))))
                if value:
                    gains.append((title, value / base - 1))
            gains.sort(key=lambda item: -item[1])
        return self._gain_rows(gains)


_table = None


def call(method, payload="null"):
    """damage-worker.js 的唯一入口：JSON 進、JSON 出。"""
    global _table
    data = json.loads(payload)
    if method == "start":
        if wwuid_engine._load_engine() is None:
            raise RuntimeError("WWUID 引擎檔案不完整")
        _table = Table()
        if len(_table.roles) < 10:
            raise RuntimeError("WWUID 引擎沒有傷害表資料")
        result = {"roles": _table.roles}
    elif method == "match":
        result = {name: _table.match_role(name) for name in data}
    elif method == "load":
        result = _table.load(data["name"], data.get("source"))
    elif method == "view":
        result = _table.view(data)
    elif method == "work":
        result = _table.work(data)
    else:
        raise ValueError(method)
    return json.dumps(result, ensure_ascii=False)

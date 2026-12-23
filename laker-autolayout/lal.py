#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""laker-autolayout 單檔版：AI plan + CDL + 製程參數 -> Laker 自動擺放與接線

  python3 lal.py                開啟網頁介面
  python3 lal.py demo           跑內建 INV，輸出到 inv_demo/
  python3 lal.py --help         其他指令

選用套件：klayout（自動 DRC/LVS）、anthropic（AI 開 plan）。
此檔由 build_single.py 產生，請修改 laker_autolayout/ 後重新打包，不要直接改這裡。
"""
import importlib.abc
import importlib.util
import sys

SOURCES, RESOURCES = {}, {}

SOURCES["__init__"] = """\
\"\"\"AI plan + CDL + 製程參數 → 自動擺放與接線 → Laker Tcl / GDS。\"\"\"
__version__ = "0.2.0"


def resource(*parts):
    \"\"\"讀取內附的文字檔（套件目錄外層）；單檔版會替換成內嵌內容。\"\"\"
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, *parts), encoding="utf-8") as f:
        return f.read()


class LayoutError(Exception):
    \"\"\"使用者可以修正的錯誤（CDL、plan、製程檔或參數有問題）。\"\"\"
"""

SOURCES["cdl"] = """\
\"\"\"CDL 網表解析與展平（MOS）。長度一律用整數 nm。\"\"\"
import ast
import operator
import re
from collections import namedtuple

from . import LayoutError

Mos = namedtuple("Mos", "name d g s b model type w l nf")  # w = 總寬度, nf = 總 finger 數
Circuit = namedtuple("Circuit", "name ports devices notes")

_SUFFIX = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6,
           "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
_NUM = re.compile(r"(?<![\\w.])(\\d+\\.?\\d*(?:e[+-]?\\d+)?|\\.\\d+(?:e[+-]?\\d+)?)(meg|[tgkmunpfa])?[a-z]*(?!\\w)", re.I)
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.USub: operator.neg, ast.UAdd: operator.pos}
_NAME_OK = re.compile(r"^[A-Za-z0-9_.$!<>\\[\\]/:#+\\-|]+$")


def evaluate(text, params):
    \"\"\"計算 '0.5u'、'wn*2' 這類數值；只允許四則運算。\"\"\"
    src = text.strip().strip("'\\"{}").lower()

    def num(m):
        return repr(float(m.group(1)) * _SUFFIX.get((m.group(2) or "").lower(), 1.0))

    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name) and n.id in params:
            return params[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](walk(n.operand))
        raise ValueError
    try:
        return float(walk(ast.parse(_NUM.sub(num, src), mode="eval")))
    except (ValueError, SyntaxError, ZeroDivisionError, RecursionError):
        raise LayoutError("無法計算數值 '%s'（未定義的參數或不支援的運算式）" % text)


def _statements(text):
    out = []
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("*"):
            if line.upper().startswith("*.GLOBAL"):
                out.append((no, line[1:]))
            continue
        if line.startswith("+"):
            if not out:
                raise LayoutError("第 %d 行：續行符號 + 前面沒有內容" % no)
            out[-1] = (out[-1][0], out[-1][1] + " " + line[1:])
        else:
            out.append((no, line))
    return out


def _tokens(line):
    \"\"\"切 token；'$' 之後是 CDL 註解屬性，'a = b' 併成 'a=b'。\"\"\"
    line = re.sub(r"\\s*=\\s*", "=", line)
    toks = re.findall(r"(?:[^\\s'\\"]|'[^']*'|\\"[^\\"]*\\")+", line)
    pins = None
    for i, t in enumerate(toks):
        if t.startswith("$"):
            up = [x.upper() for x in toks]
            if "$PINS" in up:                    # 具名接腳：$PINS A=net1 B=net2
                pins = []
                for x in toks[up.index("$PINS") + 1:]:
                    if x.startswith("$") or "=" not in x:
                        break
                    pins.append(tuple(x.split("=", 1)))
            toks = toks[:i]
            break
    pos = [t for t in toks if "=" not in t and t != "/"]
    kv = dict(t.split("=", 1) for t in toks if "=" in t)
    kv = {k.lower(): v for k, v in kv.items()}
    if pins is not None:
        kv["$pins"] = pins
    return pos, kv


class _Sub:
    def __init__(self, name, ports, params):
        self.name, self.ports, self.params, self.items = name, ports, params, []


def parse(text):
    \"\"\"回傳 (subckts, globals, params)。subckt 以小寫名稱為 key。\"\"\"
    subs, globs, params, cur = {}, set(), {}, None
    for no, line in _statements(text):
        pos, kv = _tokens(line)
        if not pos and not kv:
            continue
        head = pos[0].lower() if pos else ""
        if head == ".subckt":
            if cur or len(pos) < 2:
                raise LayoutError("第 %d 行：.SUBCKT 格式錯誤或巢狀定義" % no)
            cur = _Sub(pos[1], pos[2:], kv)
            if cur.name.lower() in subs:
                raise LayoutError("第 %d 行：subckt %s 重複定義" % (no, cur.name))
        elif head == ".ends":
            if not cur:
                raise LayoutError("第 %d 行：.ENDS 沒有對應的 .SUBCKT" % no)
            subs[cur.name.lower()] = cur
            cur = None
        elif head == ".global":
            globs.update(p.split(":")[0] for p in pos[1:])
        elif head == ".param":
            dst = cur.params if cur else params
            for k, v in kv.items():
                if cur:
                    dst[k] = v
                else:
                    dst[k] = evaluate(v, params)
        elif head.startswith("."):
            if head in (".include", ".inc", ".lib"):
                raise LayoutError("第 %d 行：不支援 %s，請先把 CDL 合併成單一檔案" % (no, head))
        elif cur is None:
            raise LayoutError("第 %d 行：元件 %s 不在任何 .SUBCKT 內" % (no, pos[0]))
        else:
            cur.items.append((no, pos, kv))
    if cur:
        raise LayoutError("subckt %s 缺少 .ENDS" % cur.name)
    if not subs:
        raise LayoutError("CDL 裡找不到任何 .SUBCKT")
    return subs, globs, params


def top_name(subs):
    \"\"\"沒有被別人呼叫的 subckt；若不只一個取最後一個。\"\"\"
    used = {t.lower() for s in subs.values() for _, pos, _ in s.items for t in pos[1:]
            if pos[0][0].lower() == "x"}
    tops = [s.name for k, s in subs.items() if k not in used]
    return (tops or [list(subs.values())[-1].name])[-1]


def _nm(value, what):
    nm = value * 1e9
    if abs(nm - round(nm)) > 1e-3 or nm <= 0:
        raise LayoutError("%s = %g m 不是正的整數 nm" % (what, value))
    return int(round(nm))


def load(text, models, top=None, w_is_total=True, case_sensitive=False):
    \"\"\"解析並展平。models: {model 名稱: 'nmos'|'pmos'}。

    net / port 名稱預設不分大小寫（SPICE 慣例）；統一成 port 或第一次出現的寫法。
    \"\"\"
    fold = (lambda n: n) if case_sensitive else str.lower
    subs, globs, gparams = parse(text)
    top = top or top_name(subs)
    if top.lower() not in subs:
        raise LayoutError("找不到 top cell %s（有：%s）" % (top, ", ".join(s.name for s in subs.values())))
    types = {k.lower(): v for k, v in models.items()}
    devices = []

    def mos(no, name, nets, model, kv, params):
        t = types.get(model.lower())
        if not t:
            raise LayoutError("第 %d 行：model '%s' 不在製程檔 models 裡，請確認要對應成 nmos 或 pmos" % (no, model))
        vals = {k: evaluate(v, params) for k, v in kv.items()
                if k in ("w", "l", "m", "nf", "fingers", "mult")}
        if "w" not in vals or "l" not in vals:
            raise LayoutError("第 %d 行：%s 缺少 W 或 L" % (no, name))
        nf, m = vals.get("nf", vals.get("fingers", 1)), vals.get("m", vals.get("mult", 1))
        if nf < 1 or m < 1 or nf != int(nf) or m != int(m):
            raise LayoutError("第 %d 行：%s 的 NF/M 必須是正整數" % (no, name))
        w = _nm(vals["w"], name + " W") * int(m) * (1 if w_is_total else int(nf))
        devices.append(Mos(name, *nets, model, t, w, _nm(vals["l"], name + " L"), int(nf) * int(m)))

    def expand(sub, prefix, netmap, params, mult, stack):
        if sub.name.lower() in stack:
            raise LayoutError("subckt %s 遞迴呼叫自己" % sub.name)
        gl = {g.lower() for g in globs}

        def net(n):
            if fold(n) in netmap:
                return netmap[fold(n)]
            return n if (n.lower() in gl or n.endswith("!") or not prefix) else prefix + n
        for no, pos, kv in sub.items:
            kind, name = pos[0][0].lower(), prefix + pos[0]
            if kind == "m":
                if len(pos) != 6:
                    raise LayoutError("第 %d 行：MOS %s 應為 D G S B model" % (no, pos[0]))
                target, nets, is_mos = pos[5], pos[1:5], True
            elif kind == "x":
                target, nets = pos[-1], pos[1:-1]
                is_mos = target.lower() not in subs and target.lower() in types
                if not is_mos and target.lower() not in subs:
                    raise LayoutError("第 %d 行：%s 呼叫了未定義的 subckt / model '%s'" % (no, pos[0], target))
                if is_mos and len(nets) != 4 and "$pins" not in kv:
                    raise LayoutError("第 %d 行：%s 應為 D G S B" % (no, pos[0]))
            else:
                raise LayoutError("第 %d 行：不支援的元件 %s（目前只支援 MOS 與 subckt；"
                                  "R/C/BJT/二極體請先移到別的 cell）" % (no, pos[0]))
            named = kv.get("$pins")
            kv = {k: v for k, v in kv.items() if k != "$pins"}
            if named is not None:
                order = ["D", "G", "S", "B"] if is_mos else subs[target.lower()].ports
                conn = {fold(k): v for k, v in named} if not is_mos else {k.upper(): v for k, v in named}
                want = order if is_mos else [fold(p) for p in order]
                if nets or len(conn) != len(named) or set(conn) != set(want):
                    raise LayoutError("第 %d 行：%s 的 $PINS 與 %s 的接腳（%s）對不上"
                                      % (no, pos[0], target, " ".join(order)))
                nets = [conn[p] for p in want]
            nets = [net(n) for n in nets]
            if is_mos:
                kv = dict(kv)
                if mult > 1:
                    kv["m"] = "(%s)*%d" % (kv.pop("mult", kv.get("m", "1")).strip("'\\"{}"), mult)
                mos(no, name, nets, target, kv, params)
            else:
                child = subs[target.lower()]
                if len(nets) != len(child.ports):
                    raise LayoutError("第 %d 行：%s 接了 %d 條線，但 %s 有 %d 個 port"
                                      % (no, pos[0], len(nets), child.name, len(child.ports)))
                cp = dict(gparams)
                for k, v in child.params.items():
                    cp[k] = evaluate(v, cp)
                over = {k: evaluate(v, params) for k, v in kv.items()}
                m = over.pop("m", 1)
                if m < 1 or m != int(m):
                    raise LayoutError("第 %d 行：%s 的 M 必須是正整數" % (no, pos[0]))
                cp.update(over)
                expand(child, name + "/", dict(zip(map(fold, child.ports), nets)), cp, mult * int(m),
                       stack | {sub.name.lower()})

    sub = subs[top.lower()]
    params = dict(gparams)
    for k, v in sub.params.items():
        params[k] = evaluate(v, params)
    expand(sub, "", {fold(p): p for p in sub.ports}, params, 1, frozenset())
    if not devices:
        raise LayoutError("%s 裡沒有任何 MOS" % sub.name)
    for s in subs.values():
        if len({fold(p) for p in s.ports}) != len(s.ports):
            raise LayoutError("subckt %s 有重複的 port（net 名稱%s大小寫）" % (s.name, "區分" if case_sensitive else "不分"))
    canon, notes = {fold(p): p for p in sub.ports}, set()

    def same(n):
        c = canon.setdefault(fold(n), n)
        if c != n:
            notes.add("net %s 與 %s 只有大小寫不同，視為同一條" % (n, c))
        return c
    devices = [d._replace(d=same(d.d), g=same(d.g), s=same(d.s), b=same(d.b)) for d in devices]
    names = [d.name for d in devices]
    dup = {n for n in names if names.count(n) > 1}
    if dup:
        raise LayoutError("元件名稱重複：%s" % ", ".join(sorted(dup)))
    for n in [sub.name] + sub.ports + names + [x for d in devices for x in (d.d, d.g, d.s, d.b)]:
        if not _NAME_OK.match(n):
            raise LayoutError("名稱含有不支援的字元：%r" % n)
    return Circuit(sub.name, list(sub.ports), devices, sorted(notes))
"""

SOURCES["tech"] = """\
\"\"\"製程檔（JSON，單位 um）→ 整數 nm，並做完整性檢查。\"\"\"
import json

from . import LayoutError, resource

LAYERS = ("nwell", "diff", "poly", "nplus", "pplus", "contact", "m1", "via1", "m2", "via2", "m3",
          "m2_label", "m3_label")
RULES = {
    "diff_space": "擴散區間距", "diff_enc_cont": "擴散區包 contact", "diff_min_area": "擴散區最小面積(um2)",
    "diff_width": "擴散區最小寬度",
    "poly_width": "poly 最小寬度(最小 L)", "poly_space": "poly 間距", "poly_ext_gate": "gate 伸出擴散區",
    "poly_diff_space": "field poly 到擴散區", "poly_enc_cont": "poly 包 contact",
    "cont_size": "contact 邊長", "cont_space": "contact 間距", "cont_gate_space": "擴散區 contact 到 gate",
    "poly_cont_diff_space": "poly contact 到擴散區",
    "nwell_enc_diff": "nwell 包 P 擴散區/N tap", "nwell_diff_space": "nwell 到外部擴散區",
    "nwell_space": "nwell 間距",
    "implant_enc_diff": "N+/P+ 包擴散區", "implant_width": "N+/P+ 最小寬度", "implant_space": "N+/P+ 間距",
    "m1_width": "", "m1_space": "", "m1_enc_cont": "", "m1_enc_via1": "", "m1_min_area": "(um2)",
    "via1_size": "", "via1_space": "", "m2_enc_via1": "",
    "m2_width": "", "m2_space": "", "m2_min_area": "(um2)", "m2_enc_via2": "",
    "via2_size": "", "via2_space": "", "m3_enc_via2": "",
    "m3_width": "", "m3_space": "", "m3_min_area": "(um2)",
    "tap_max_distance": "元件到 tap 最遠距離",
}


class Tech:
    def __init__(self, data):
        if not isinstance(data, dict):
            raise LayoutError("製程檔必須是 JSON 物件")
        for sec in ("layers", "rules", "models", "grid"):
            if sec not in data:
                raise LayoutError("製程檔缺少 '%s'" % sec)
        self.name = str(data.get("name", "tech"))
        self.grid = self._nm("grid", data["grid"])
        if self.grid < 1:
            raise LayoutError("grid 必須大於 0")
        self.layers = {}
        for k in LAYERS:
            lay = data["layers"].get(k)
            if not isinstance(lay, dict) or "name" not in lay or "gds" not in lay:
                raise LayoutError("製程檔 layers.%s 需要 name 與 gds" % k)
            gds = lay["gds"]
            if (not isinstance(gds, list) or len(gds) != 2
                    or not all(type(v) is int and 0 <= v < 32768 for v in gds)):
                raise LayoutError("layers.%s.gds 應為 [layer, datatype]" % k)
            name, purpose = str(lay["name"]), str(lay.get("purpose", "drawing"))
            for s in (name, purpose):
                if not s or any(c in s for c in "{}\\\\\\n\\r \\t\\"[]$;"):
                    raise LayoutError("layers.%s 名稱含有不支援的字元：%r" % (k, s))
            self.layers[k] = {"name": name, "purpose": purpose, "gds": tuple(gds)}
        seen = {}
        for k in LAYERS[:11]:
            g = self.layers[k]["gds"]
            if g in seen:
                raise LayoutError("layers.%s 與 layers.%s 的 gds 編號重複" % (k, seen[g]))
            seen[g] = k
        self.models = {}
        for k, v in data["models"].items():
            if v not in ("nmos", "pmos"):
                raise LayoutError("models.%s 必須是 nmos 或 pmos" % k)
            self.models[k] = v
        missing = [k for k in RULES if k not in data["rules"]]
        if missing:
            raise LayoutError("製程檔 rules 缺少：%s" % ", ".join(missing))
        self.rules = {}
        for k in RULES:
            v = data["rules"][k]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
                raise LayoutError("rules.%s 必須是不小於 0 的數字" % k)
            if k.endswith("_area"):
                self.rules[k] = int(round(v * 1e6))
                continue
            nm = self._nm("rules." + k, v)
            if nm % self.grid:
                raise LayoutError("rules.%s = %g 不在 grid %g 上" % (k, v, data["grid"]))
            if nm == 0 and k.endswith(("_width", "_size", "_space", "_distance")):
                raise LayoutError("rules.%s 必須大於 0" % k)
            self.rules[k] = nm

    @staticmethod
    def _nm(what, v):
        if not isinstance(v, (int, float)) or abs(v * 1000 - round(v * 1000)) > 1e-6:
            raise LayoutError("%s = %r 必須是 0.001um 的整數倍" % (what, v))
        return int(round(v * 1000))

    def __getitem__(self, k):
        return self.rules[k]


def load(path):
    \"\"\"path 為 None 時使用內附的示範製程。\"\"\"
    if path is None:
        return Tech(json.loads(resource("tech", "demo180.json")))
    with open(path, encoding="utf-8") as f:
        try:
            return Tech(json.load(f))
        except ValueError as e:
            raise LayoutError("製程檔 %s 不是合法 JSON：%s" % (path, e))
"""

SOURCES["plan"] = """\
\"\"\"Plan：由 AI（或內建規則）產生、使用者可修改的擺放計畫。

plan 只決定「怎麼擺」，不能改電路：驗證會確認每顆元件剛好出現一次、
同一列的 type 與 bulk 相同，finger 拆分後總 W 不變。
\"\"\"
import copy
import re
from collections import OrderedDict, namedtuple

from . import LayoutError

SIDES = ("top", "bottom", "left", "right", "any")
PATTERNS = ("sequential", "interdigitated", "common_centroid")
_SUPPLY = re.compile(r"^(a|d|p|io)?(vdd|vss|vcc|vee|gnd|pwr)[\\w!]*$", re.I)

Finger = namedtuple("Finger", "device d g s b model w l group dummy")

_S = {"type": "string"}


def _obj(**p):
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def _arr(x):
    return {"type": "array", "items": x}


SCHEMA = _obj(
    summary=_S,
    rows=_arr(_obj(name=_S, groups=_arr(_obj(
        name=_S, devices=_arr(_S), pattern={"type": "string", "enum": list(PATTERNS)},
        dummy={"type": "boolean"}, reason=_S)))),
    fingers=_arr(_obj(device=_S, count={"type": "integer"})),
    net_widths=_arr(_obj(net=_S, width_um={"type": "number"}, reason=_S)),
    pins=_arr(_obj(port=_S, side={"type": "string", "enum": list(SIDES)})),
    warnings=_arr(_S),
)


def upgrade(plan):
    \"\"\"舊版或手寫 plan 可省略的欄位補預設值（不改原物件）。\"\"\"
    if not isinstance(plan, dict):
        raise LayoutError("plan 必須是 JSON 物件")
    p = copy.deepcopy(plan)
    for k, v in (("summary", ""), ("fingers", []), ("net_widths", []), ("pins", []), ("warnings", [])):
        p.setdefault(k, v)
    for r in p["rows"] if isinstance(p.get("rows"), list) else []:
        for g in r.get("groups", []) if isinstance(r, dict) and isinstance(r.get("groups"), list) else []:
            if isinstance(g, dict):
                g.setdefault("dummy", False)
                g.setdefault("reason", "")
    return p

DEFAULTS = {"lib": "MYLIB", "cell": "", "create_lib": False, "tech_file": "", "attach_lib": "",
            "w_is_total": True, "case_sensitive": False, "max_finger_w": 10.0, "max_row_width": 40.0, "net_width": {}}


def settings(data):
    \"\"\"補預設值並檢查型別。\"\"\"
    if not isinstance(data, dict):
        raise LayoutError("設定必須是 JSON 物件")
    bad = [k for k in data if k not in DEFAULTS and not k.startswith("_")]
    if bad:
        raise LayoutError("不認得的設定：%s（可用：%s）" % (", ".join(bad), ", ".join(DEFAULTS)))
    s = dict(DEFAULTS)
    s.update({k: v for k, v in data.items() if not k.startswith("_")})
    for k, v in s.items():
        want = type(DEFAULTS[k])
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 if want is float \\
            else isinstance(v, want)
        if not ok:
            raise LayoutError("設定 %s 的值不正確：%r" % (k, v))
    for n, w in s["net_width"].items():
        if not isinstance(w, (int, float)) or isinstance(w, bool) or w <= 0:
            raise LayoutError("net_width.%s 必須是正數（um）" % n)
    for k in ("lib", "cell"):
        if s[k] and not re.match(r"^[A-Za-z0-9_\\-]+$", s[k]):
            raise LayoutError("設定 %s 只能用英數字、底線與減號" % k)
    if not s["lib"]:
        raise LayoutError("設定 lib 不可空白")
    for k in ("tech_file", "attach_lib"):
        if re.search(r"[{}\\\\\\r\\n]", s[k]):
            raise LayoutError("設定 %s 含有不支援的字元" % k)
    if s["create_lib"] and bool(s["tech_file"]) == bool(s["attach_lib"]):
        raise LayoutError("create_lib 為 true 時，tech_file 與 attach_lib 要剛好填一個")
    return s


def is_supply(net, circuit):
    return bool(_SUPPLY.match(net)) or net in {d.b for d in circuit.devices}


def _splittable(dev, n, tech):
    w = dev.w // n
    return dev.w % n == 0 and w % tech.grid == 0 and w >= min_w(tech)


def min_w(tech):
    return max(tech["diff_width"], tech["cont_size"] + 2 * tech["diff_enc_cont"])


def default_fingers(dev, tech, cfg):
    n = dev.nf
    while dev.w / n > cfg["max_finger_w"] * 1000 + 1e-6:
        n += dev.nf
    for k in range(n, n * 4 + 1, dev.nf):
        if _splittable(dev, k, tech):
            return k
    return dev.nf


def heuristic(circuit, tech, cfg):
    \"\"\"不用 AI 的內建規劃：辨識差動對、電流鏡、交叉耦合對。\"\"\"
    count = {d.name: default_fingers(d, tech, cfg) for d in circuit.devices}
    lanes = OrderedDict()
    for d in sorted(circuit.devices, key=lambda d: d.type):       # nmos 在下、pmos 在上
        lanes.setdefault((d.type, d.b), []).append(d)
    rows, fingers, warnings = [], {}, []
    for (typ, bulk), devs in lanes.items():
        groups, used = [], set()

        def fw(d):
            return d.w // count[d.name]

        def add(kind, members, reason):
            used.update(m.name for m in members)
            pattern = "sequential"
            if len(members) > 1:
                n = {m.name: count[m.name] for m in members}
                if any(v % 2 for v in n.values()) and all(_splittable(m, 2 * n[m.name], tech) for m in members):
                    n = {k: 2 * v for k, v in n.items()}
                fingers.update({k: v for k, v in n.items() if v != count[k]})
                count.update(n)
                pattern = "common_centroid" if sum(v % 2 for v in n.values()) <= 1 else "interdigitated"
            groups.append({"name": "%s_%s" % (kind, "_".join(re.sub(r"\\W", "_", m.name) for m in members)),
                           "devices": [m.name for m in members], "pattern": pattern,
                           "dummy": False, "reason": reason})
        for i, a in enumerate(devs):
            if a.name in used:
                continue
            same = [b for b in devs[i + 1:] if b.name not in used and b.model == a.model and b.l == a.l]
            pair = [b for b in same if b.w == a.w and count[b.name] == count[a.name]
                    and b.s == a.s and b.g != a.g and b.d != a.d]
            cross = [b for b in pair if a.g == b.d and b.g == a.d]
            diff = [b for b in pair if not is_supply(a.s, circuit)]
            mirror = [b for b in same if b.g == a.g and b.s == a.s and fw(b) == fw(a)]
            if cross:
                add("cross", [a, cross[0]], "交叉耦合對，需要匹配")
            elif diff:
                add("diffpair", [a, diff[0]], "共源極差動對，用同心排列抵消梯度")
            elif mirror and any(m.d == m.g for m in [a] + mirror):
                add("mirror", [a] + mirror, "電流鏡，同 gate 同 source，需要匹配")
        for a in devs:
            if a.name not in used:
                add("dev", [a], "單獨元件")
        # 依寬度分列
        lim, row, width, chunks = cfg["max_row_width"] * 1000, [], 0, []
        byname = {d.name: d for d in devs}
        pitch = tech["cont_size"] + 2 * tech["cont_gate_space"]
        for g in groups:
            w = sum(count[n] * (byname[n].l + pitch) for n in g["devices"])
            if row and width + w > lim:
                chunks.append(row)
                row, width = [], 0
            row.append(g)
            width += w
        chunks.append(row)
        for i, c in enumerate(chunks):
            rows.append({"name": "%s_%s_%d" % (typ, re.sub(r"\\W", "_", bulk), i + 1), "groups": c})
    return {"summary": "內建規則產生的 plan：NMOS 在下、PMOS 在上，匹配元件採同心排列。",
            "rows": rows, "fingers": [{"device": k, "count": v} for k, v in fingers.items()],
            "net_widths": [], "pins": [], "warnings": warnings}


def _check(data, schema, path="plan"):
    t = schema["type"]
    if t == "object":
        if not isinstance(data, dict):
            raise LayoutError("%s 必須是物件" % path)
        for k in schema["required"]:
            if k not in data:
                raise LayoutError("%s 缺少 %s" % (path, k))
            _check(data[k], schema["properties"][k], path + "." + k)
        extra = [k for k in data if k not in schema["properties"]]
        if extra:
            raise LayoutError("%s 有不認得的欄位：%s" % (path, ", ".join(extra)))
    elif t == "array":
        if not isinstance(data, list):
            raise LayoutError("%s 必須是陣列" % path)
        for i, x in enumerate(data):
            _check(x, schema["items"], "%s[%d]" % (path, i))
    else:
        ok = {"string": isinstance(data, str),
              "boolean": isinstance(data, bool),
              "integer": isinstance(data, int) and not isinstance(data, bool),
              "number": isinstance(data, (int, float)) and not isinstance(data, bool)}[t]
        if not ok or ("enum" in schema and data not in schema["enum"]):
            raise LayoutError("%s 的值不正確：%r" % (path, data))


def _arrange(pattern, members):
    \"\"\"members: [(device, finger 數)] → 元件順序。\"\"\"
    if pattern == "sequential":
        return [d for d, n in members for _ in range(n)]

    def spread(items):            # 依比例均勻交錯
        slots = [((2 * k + 1) / (2.0 * n), i, d) for i, (d, n) in enumerate(items) for k in range(n)]
        return [d for _, _, d in sorted(slots, key=lambda s: s[:2])]
    if pattern == "interdigitated":
        return spread(members)
    odd = [d for d, n in members if n % 2]
    if len(odd) > 1:
        raise LayoutError("common_centroid 群組最多一顆元件有奇數個 finger，目前：%s"
                          "（請用 fingers 改成偶數，或改用 interdigitated）" % ", ".join(d.name for d in odd))
    half = spread([(d, n // 2) for d, n in members if n // 2])
    return half + odd + half[::-1]


def resolve(plan, circuit, tech, cfg):
    \"\"\"驗證 plan 並展開成每列的 finger 序列。回傳 (rows, net_width_nm, pins, warnings)。\"\"\"
    plan = upgrade(plan)
    _check(plan, SCHEMA)
    devs = {d.name: d for d in circuit.devices}
    nets = {n for d in circuit.devices for n in (d.d, d.g, d.s, d.b)} | set(circuit.ports)
    warnings = list(plan["warnings"])
    counts = {d.name: default_fingers(d, tech, cfg) for d in circuit.devices}
    for f in plan["fingers"]:
        if f["device"] not in devs:
            raise LayoutError("plan.fingers 提到不存在的元件 %s" % f["device"])
        counts[f["device"]] = f["count"]
    for name, n in counts.items():
        d = devs[name]
        if n < 1 or d.w % n or (d.w // n) % tech.grid:
            raise LayoutError("%s 總 W=%gum 無法平均拆成 %d 個在 grid 上的 finger" % (name, d.w / 1000.0, n))
        if d.w // n < min_w(tech):
            raise LayoutError("%s 每個 finger W=%gum 小於可放 contact 的最小寬度 %gum"
                              % (name, d.w / 1000.0 / n, min_w(tech) / 1000.0))
        if d.l % tech.grid or d.l < tech["poly_width"]:
            raise LayoutError("%s 的 L=%gum 小於 poly 最小寬度或不在 grid 上" % (name, d.l / 1000.0))
    widths = {}
    for w in plan["net_widths"]:
        if w["net"] not in nets:
            raise LayoutError("plan.net_widths 提到不存在的 net %s" % w["net"])
        widths[w["net"]] = w["width_um"]
    for n, w in cfg["net_width"].items():       # 使用者設定優先
        if n in nets:
            widths[n] = w
        else:
            warnings.append("設定 net_width 的 %s 不在電路裡，已忽略" % n)
    for n, w in widths.items():
        if w <= 0:
            raise LayoutError("net %s 的線寬必須大於 0" % n)
        g = tech.grid
        widths[n] = -(-int(round(w * 1000)) // g) * g
    seen, rows = {}, []
    for r in plan["rows"]:
        out = []
        for g in r["groups"]:
            if not g["devices"]:
                raise LayoutError("群組 %s 是空的" % g["name"])
            for n in g["devices"]:
                if n not in devs:
                    raise LayoutError("群組 %s 提到 CDL 裡沒有的元件 %s" % (g["name"], n))
                if n in seen:
                    raise LayoutError("元件 %s 同時出現在 %s 與 %s" % (n, seen[n], g["name"]))
                seen[n] = g["name"]
            for d in _arrange(g["pattern"], [(devs[n], counts[n]) for n in g["devices"]]):
                out.append(Finger(d.name, d.d, d.g, d.s, d.b, d.model, d.w // counts[d.name], d.l, g["name"],
                                  g["dummy"]))
        if not out:
            raise LayoutError("列 %s 是空的" % r["name"])
        kinds = {(devs[f.device].type, f.b) for f in out}
        if len(kinds) > 1:
            raise LayoutError("列 %s 混用了不同的 type 或 bulk：%s（請拆成不同列）"
                              % (r["name"], ", ".join("%s/%s" % k for k in sorted(kinds))))
        rows.append((r["name"], kinds.pop()[0], out))
    missing = [n for n in devs if n not in seen]
    if missing:
        raise LayoutError("plan 漏掉元件：%s" % ", ".join(missing))
    sub = {d.b for d in circuit.devices if d.type == "nmos"}
    if len(sub) > 1:
        raise LayoutError("NMOS 的 bulk 不只一個（%s），需要 deep N-well，目前不支援" % ", ".join(sorted(sub)))
    pins = {}
    for p in plan["pins"]:
        if p["port"] not in circuit.ports:
            raise LayoutError("plan.pins 提到不存在的 port %s" % p["port"])
        if p["port"] in pins:
            raise LayoutError("plan.pins 重複指定 port %s" % p["port"])
        pins[p["port"]] = p["side"]
    return rows, widths, {k: v for k, v in pins.items() if v != "any"}, warnings


def adapt(plan, circuit, tech, cfg):
    \"\"\"把（可能是用草稿電路開的）plan 套用到實際 CDL。回傳 (新 plan, 調整說明)。

    保留 plan 的意圖，只修正和實際電路對不上的地方；每項調整都會列出來。
    \"\"\"
    p, notes = upgrade(plan), []
    _check(p, SCHEMA)
    devs = {d.name: d for d in circuit.devices}
    fold = {}
    for n in devs:
        fold.setdefault(n.lower(), []).append(n)

    def dev(n):
        if n in devs:
            return n
        c = fold.get(n.lower(), [])
        return c[0] if len(c) == 1 else None
    nets = {n for d in circuit.devices for n in (d.d, d.g, d.s, d.b)} | set(circuit.ports)
    nfold = {n.lower(): n for n in nets}
    counts, keep = {d.name: default_fingers(d, tech, cfg) for d in circuit.devices}, {}
    for f in p["fingers"]:
        n = dev(f["device"])
        if n is None:
            notes.append("CDL 沒有元件 %s，忽略它的 finger 設定" % f["device"])
        elif f["count"] < 1 or not _splittable(devs[n], f["count"], tech):
            notes.append("%s 實際 W=%gum 不能拆成 %d 個 finger，改用 %d 個"
                         % (n, devs[n].w / 1000.0, f["count"], counts[n]))
        else:
            keep[n] = counts[n] = f["count"]
    seen, rows, gone = set(), [], []
    for r in p["rows"]:
        lanes = OrderedDict()
        for g in r["groups"]:
            parts = OrderedDict()
            for name in g["devices"]:
                n = dev(name)
                if n is None:
                    gone.append(name)
                elif n not in seen:
                    seen.add(n)
                    parts.setdefault((devs[n].type, devs[n].b), []).append(n)
            for kind, names in parts.items():
                g2 = dict(g, devices=names)
                odd = [n for n in names if counts[n] % 2]
                if g["pattern"] == "common_centroid" and len(odd) > 1:
                    if all(_splittable(devs[n], 2 * counts[n], tech) for n in names):
                        for n in names:
                            keep[n] = counts[n] = 2 * counts[n]
                        notes.append("群組 %s 的 finger 數加倍，以維持同心排列" % g["name"])
                    else:
                        g2["pattern"] = "interdigitated"
                        notes.append("群組 %s 無法同心排列，改為交錯排列" % g["name"])
                lanes.setdefault(kind, []).append(g2)
        if len(lanes) > 1:
            notes.append("列 %s 在實際 CDL 中混用不同 type/bulk，已拆成 %d 列" % (r["name"], len(lanes)))
        for i, gs in enumerate(lanes.values()):
            rows.append({"name": r["name"] + ("_%d" % (i + 1) if i else ""), "groups": gs})
    if gone:
        notes.append("CDL 沒有這些元件，已從 plan 移除：%s" % ", ".join(gone))
    if not seen:
        raise LayoutError("這份 plan 的元件名稱和 CDL 完全對不上，請確認是不是拿錯 plan 或 top cell")
    new = [d for d in circuit.devices if d.name not in seen]
    if new:
        extra = heuristic(circuit._replace(devices=new), tech, cfg)
        rows += [dict(r, name="new_" + r["name"]) for r in extra["rows"]]
        keep.update({f["device"]: f["count"] for f in extra["fingers"]})
        notes.append("plan 沒有提到這些元件，已用內建規則補上：%s" % ", ".join(d.name for d in new))
    widths = []
    for w in p["net_widths"]:
        n = nfold.get(w["net"].lower())
        if n is None or w["width_um"] <= 0:
            notes.append("忽略 net %s 的線寬設定" % w["net"])
        else:
            widths.append(dict(w, net=n))
    pins, ports = OrderedDict(), {n.lower(): n for n in circuit.ports}
    for q in p["pins"]:
        n = ports.get(q["port"].lower())
        if n is None:
            notes.append("CDL 沒有 port %s，忽略它的位置設定" % q["port"])
        else:
            pins.setdefault(n, q["side"])
    p.update(rows=rows, fingers=[{"device": k, "count": v} for k, v in keep.items()], net_widths=widths,
             pins=[{"port": k, "side": v} for k, v in pins.items()])
    return p, notes
"""

SOURCES["ai"] = """\
\"\"\"請 Claude 產生 plan。電路內容會送到 Anthropic API；
不能外傳的電路請改用 prompt 匯出（給公司內部的模型）或內建規則。\"\"\"
import json

from . import LayoutError
from .plan import SCHEMA, heuristic, resolve

MODEL = "claude-opus-5-6"

SYSTEM = \"\"\"You are a senior analog/custom IC layout engineer. Produce a placement plan for a generator that \\
places MOS fingers in horizontal rows and then routes every net automatically.

How the generator uses the plan:
- rows are stacked bottom to top; groups go left to right inside a row. Every row must contain only one device \\
type and one bulk net. Usually NMOS rows go at the bottom and PMOS rows on top.
- Every device appears in exactly one group. Use the device names exactly as given.
- Patterns: sequential (AABB), interdigitated (ABAB), common_centroid (ABBA). common_centroid allows at most one \\
device with an odd finger count.
- fingers overrides the total finger count of a device. Total W must divide evenly onto the manufacturing grid \\
and each finger must be at least min_finger_w_um. Use it for matching (e.g. split 1 finger into 2) or aspect ratio; \\
leave the list empty when the defaults are fine.
- Neighbouring fingers with the same W and a common source/drain net share diffusion, so order groups to \\
allow sharing and to keep strongly connected devices close.
- dummy: true adds a floating field-poly strip beside every diffusion end of that group, which evens out etch at the edges of matched devices. It costs width; use it for matching-critical groups only.
- pins puts a port at the cell edge: top/bottom (a full-height M3 riser), left/right (an M2 trunk), or any (wherever it is shortest). Choose sides from signal flow, e.g. inputs left, outputs right, supplies on the side of their row, and avoid needless risers.
- The engineer may later apply this plan to a CDL whose sizes differ slightly, so prefer structure (grouping, order, patterns) over exact finger counts and only override counts when matching needs it.
- net_widths sets metal trunk width for supplies, high-current or critical nets. Skip nets that are fine at \\
minimum width.

Priorities: matching of differential pairs, current mirrors and cross-coupled pairs first; then short critical \\
nets; then compact, roughly square area within max_row_width_um. Mention in warnings anything the designer must \\
decide (unknown currents, missing dummies, sensitive nets). Write summary, reason and warnings in Traditional \\
Chinese.\"\"\"


def build_prompt(circuit, tech, cfg, instructions="", feedback=None, history=None):
    from .plan import default_fingers, min_w
    data = {
        "cell": circuit.name, "ports": circuit.ports,
        "devices": [{"name": d.name, "type": d.type, "model": d.model, "D": d.d, "G": d.g, "S": d.s, "B": d.b,
                     "total_w_um": d.w / 1000.0, "l_um": d.l / 1000.0,
                     "default_fingers": default_fingers(d, tech, cfg)} for d in circuit.devices],
        "constraints": {"grid_um": tech.grid / 1000.0, "min_finger_w_um": min_w(tech) / 1000.0,
                        "max_finger_w_um": cfg["max_finger_w"], "max_row_width_um": cfg["max_row_width"],
                        "user_net_width_um": cfg["net_width"]},
    }
    text = "Circuit:\\n" + json.dumps(data, ensure_ascii=False, indent=1)
    if instructions.strip():
        text += "\\n\\nDesigner's instructions:\\n" + instructions.strip()
    if history:
        text += ("\\n\\nThese plans were already placed, routed and checked. Results, oldest first:\\n%s\\n"
                 "Study what limited the last result (long nets, unbalanced row widths, diffusion breaks, warnings, "
                 "wasted area) and return a better plan without giving up matching. In summary, say what you "
                 "changed and why. If nothing is worth changing, return the best earlier plan unchanged."
                 % json.dumps(history, ensure_ascii=False))
    if feedback:
        text += ("\\n\\nA previous plan was rejected by the validator.\\nPlan:\\n%s\\nError:\\n%s\\nReturn a corrected plan."
                 % (json.dumps(feedback[0], ensure_ascii=False), feedback[1]))
    return text


def offline_prompt(circuit, tech, cfg, instructions=""):
    \"\"\"給無法連外或要用其他模型時，手動貼上的完整提示詞。\"\"\"
    return "%s\\n\\n%s\\n\\nReply with one JSON object only, matching this JSON Schema:\\n%s\\n" % (
        SYSTEM, build_prompt(circuit, tech, cfg, instructions), json.dumps(SCHEMA, ensure_ascii=False))


def _ask(client, prompt, model):
    import anthropic
    try:
        with client.beta.messages.stream(
            model=model, max_tokens=64000, system=SYSTEM,
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise LayoutError("Claude API 認證失敗，請執行 ant auth login 或設定 ANTHROPIC_API_KEY")
    except anthropic.RateLimitError:
        raise LayoutError("Claude API 已達用量上限，請稍後再試")
    except anthropic.APIStatusError as e:
        raise LayoutError("Claude API 錯誤 %s：%s" % (e.status_code, e.message))
    except anthropic.APIConnectionError:
        raise LayoutError("連不到 Claude API，請檢查網路；離線環境可用 prompt 匯出或內建規則")
    if msg.stop_reason != "end_turn":
        raise LayoutError("AI 沒有產生可用的 plan（%s），請重試或改用內建規則" % msg.stop_reason)
    return json.loads(next(b.text for b in reversed(msg.content) if b.type == "text"))


def make_plan(circuit, tech, cfg, instructions="", model=MODEL, client=None, tries=3, history=None):
    \"\"\"AI 產生 plan；每次都用 resolve() 驗證，不合格就把錯誤回饋給 AI 重做。\"\"\"
    if client is None:
        try:
            import anthropic
        except ImportError:
            raise LayoutError("要用 AI 產生 plan 請先安裝：pip install anthropic")
        try:
            client = anthropic.Anthropic()
        except anthropic.AnthropicError as e:
            raise LayoutError("無法建立 Claude API 連線：%s" % e)
    feedback = None
    for _ in range(tries):
        try:
            plan = _ask(client, build_prompt(circuit, tech, cfg, instructions, feedback, history), model)
        except TypeError as e:           # SDK 在完全沒有憑證時丟 TypeError
            if "authentication" not in str(e).lower():
                raise
            raise LayoutError("找不到 Claude API 憑證，請執行 ant auth login 或設定 ANTHROPIC_API_KEY")
        except ValueError as e:
            raise LayoutError("AI 回傳的內容不是合法 JSON：%s" % e)
        try:
            resolve(plan, circuit, tech, cfg)
            return plan
        except LayoutError as e:
            feedback = (plan, str(e))
    raise LayoutError("AI 連續 %d 次產生不合格的 plan，最後的錯誤：%s" % (tries, feedback[1]))


__all__ = ["make_plan", "offline_prompt", "heuristic", "MODEL"]
"""

SOURCES["engine"] = """\
\"\"\"擺放與接線引擎（整數 nm，構造即正確）。

每列電晶體下方是 gate 通道、上方是 source/drain/bulk 通道：
  M1 直向：每個端點一條專屬欄位，拉到自己 net 的 track
  M2 橫向：通道內的 track，left-edge 演算法分配，通道高度依需要增加
  M3 直向：連接同一 net 在不同通道的 track
因為通道高度可以長、M3 欄位可以往外加，所以每條 net 一定接得完。
\"\"\"
from collections import OrderedDict, defaultdict

from . import LayoutError


class Layout:
    def __init__(self):
        self.shapes = OrderedDict()     # layer -> [(x0, y0, x1, y1, net)]
        self.labels = []                # (layer, x, y, net)
        self.stats = {}
        self.warnings = []

    def rect(self, layer, x0, y0, x1, y1, net=""):
        if x1 <= x0 or y1 <= y0:
            raise AssertionError("空的矩形 %s %s" % (layer, (x0, y0, x1, y1)))
        self.shapes.setdefault(layer, []).append((x0, y0, x1, y1, net))

    def bbox(self):
        r = [s for v in self.shapes.values() for s in v]
        return min(s[0] for s in r), min(s[1] for s in r), max(s[2] for s in r), max(s[3] for s in r)


def _up(v, g):
    return -(-v // g) * g


def _center(lo, hi, size, g):
    return lo + (hi - lo - size) // 2 // g * g


def _width_for(base, needs, g):
    \"\"\"最小寬度 w，使每個 (size, enc) 置中後兩側都有 enc。\"\"\"
    w = _up(base, g)
    while any(_center(0, w, s, g) < e or w - _center(0, w, s, g) - s < e for s, e in needs):
        w += g
    return w


def _array(lo, hi, size, space, enc, g):
    \"\"\"在 [lo, hi] 內放得下的 contact/via 起點，整組置中。\"\"\"
    n = max(1, (hi - lo - 2 * enc + space) // (size + space))
    total = n * size + (n - 1) * space
    start = _center(lo, hi, total, g)
    return [start + i * (size + space) for i in range(n)]


def _orient(fingers):
    \"\"\"決定每個 finger 的左右方向與是否與前一個共用擴散區，使斷開數最少。
    回傳 [(left_net, right_net, shared)]。\"\"\"
    INF = 10 ** 9
    prev = None
    trace = []
    for i, f in enumerate(fingers):
        opts = [(f.s, f.d), (f.d, f.s)]
        cur = []
        for left, _ in opts:
            if prev is None:
                cur.append((0, -1, False))
                continue
            p = fingers[i - 1]
            pr = [p.d, p.s]
            best = (INF, 0, False)
            for j in (0, 1):
                share = pr[j] == left and p.w == f.w and p.model == f.model
                c = prev[j][0] + (0 if share else 1)
                if c < best[0]:
                    best = (c, j, share)
            cur.append(best)
        trace.append(cur)
        prev = cur
    k = 0 if prev[0][0] <= prev[1][0] else 1
    out = []
    for f, cur in zip(reversed(fingers), reversed(trace)):
        left, right = [(f.s, f.d), (f.d, f.s)][k]
        out.append((left, right, cur[k][2]))
        k = cur[k][1]
    return out[::-1]


def generate(circuit, tech, rows, widths, pins=None):
    \"\"\"rows / widths / pins 來自 plan.resolve()。\"\"\"
    pins = {k: v for k, v in (pins or {}).items() if v != "any"}
    t, g, L = tech, tech.grid, Layout()
    ct = t["cont_size"]
    m1w = _width_for(t["m1_width"], [(ct, t["m1_enc_cont"]), (t["via1_size"], t["m1_enc_via1"])], g)
    cc = _center(0, m1w, ct, g)                          # contact 在 M1 欄位內的位移
    m1len = _up(max(-(-t["m1_min_area"] // m1w), m1w), g)
    m2min = _width_for(t["m2_width"], [(t["via1_size"], t["m2_enc_via1"]), (t["via2_size"], t["m2_enc_via2"])], g)
    m3min = _width_for(t["m3_width"], [(t["via2_size"], t["m3_enc_via2"])], g)
    padw = _width_for(t["poly_width"], [(ct, t["poly_enc_cont"])], g)
    m3len = _up(max(-(-t["m3_min_area"] // m3min), t["m3_width"]), g)
    # 相鄰 M1 欄位的間距，同時滿足 M1、contact、via1 三種間距規則
    colsp = _up(max(t["m1_space"], ct + t["cont_space"] - m1w, t["via1_size"] + t["via1_space"] - m1w), g)
    m3sp = max(t["m3_space"], t["via2_space"] - 2 * t["m3_enc_via2"])

    def w2(net):
        return max(m2min, widths.get(net, 0))

    def w3(net):
        return max(m3min, widths.get(net, 0))

    # ---------- 1. 擺放：每列算出 x 座標與端點 ----------
    placed = []                 # 每列 dict
    terms = defaultdict(list)   # net -> [(channel, M1 x0)]
    broken = 0
    for ri, (rname, typ, fingers) in enumerate(rows):
        hrow = max(f.w for f in fingers)
        tapw = _width_for(max(t["diff_width"], t["implant_width"] - 2 * t["implant_enc_diff"]),
                          [(ct, t["diff_enc_cont"])], g)
        hrow = max(hrow, _up(-(-t["diff_min_area"] // tapw), g), t["implant_width"] - 2 * t["implant_enc_diff"])
        lmin = min(f.l for f in fingers)
        sdw = _up(max(ct + 2 * t["cont_gate_space"], padw + t["poly_space"] - lmin + g,
                      m1w + colsp - lmin + g, t["poly_space"]), g)

        def sd_ok(w):
            c0 = _center(0, w, m1w, g) + cc
            return c0 >= t["cont_gate_space"] and w - c0 - ct >= t["cont_gate_space"]
        while not sd_ok(sdw):
            sdw += g
        # 外側 S/D 的 contact 到 gate 距離與共用 S/D 相同：欄距一致，匹配也比較好
        off_l = _center(0, sdw, m1w, g) + cc         # gate 右緣 → contact
        off_r = sdw - off_l - ct                     # contact → 下一個 gate 左緣
        ow_l, ow_r = t["diff_enc_cont"] + ct + off_r, off_l + ct + t["diff_enc_cont"]
        over = max(0, cc - t["diff_enc_cont"], m1w - cc - ct - t["diff_enc_cont"])
        m1gap = colsp + 2 * over
        gap = _up(max(t["diff_space"], m1gap), g)
        tgap = _up(max(t["diff_space"], 2 * t["implant_enc_diff"], m1gap), g)
        tcc = _center(0, tapw, ct, g)
        bulk, x = fingers[0].b, 0
        gates, cols, actives, taps = [], [], [], []

        def tap(at):
            taps.append(at)
            terms[bulk].append((2 * ri + 1, at + tcc - cc))
            return at + tapw + tgap
        x = tap(x)
        reach = 2 * t["tap_max_distance"]
        orient = _orient(fingers)
        members = defaultdict(set)
        for f in fingers:
            members[f.group].add(f.device)
        # 可以插 tap 的位置：群組交界，或單一元件的群組內部；匹配群組內部不插
        cut = [i > 0 and (f.group != fingers[i - 1].group or len(members[f.group]) == 1)
               for i, f in enumerate(fingers)]

        def want_tap(i, at):
            \"\"\"若撐到下一個可插位置就會超過距離，就在這裡插。\"\"\"
            if not cut[i]:
                return False
            j = i + 1
            while j < len(fingers) and not cut[j]:
                j += 1
            ahead = sum(f.l + sdw for f in fingers[i:j]) + 2 * (ow_l + ow_r + tgap + tapw) + (j - i) * gap
            return at + ahead - taps[-1] > reach
        dummies = []
        dsp = _up(max(t["poly_diff_space"], t["poly_space"]), g)

        def strip(at, f):
            dummies.append((at, f.l, f.w))

        def dummy_gap(base, *want):
            \"\"\"斷開處的寬度；要放 dummy poly 時保證兩側到擴散區都合法。\"\"\"
            f = next((f for f in want if f is not None and f.dummy), None)
            return (base, None) if f is None else (max(base, _up(2 * dsp + f.l, g)), f)
        start = None
        first = fingers[0]
        w0, df = dummy_gap(tgap, first)
        if df:
            strip(x - tgap + w0 - dsp - df.l, df)
            x += w0 - tgap
        for i, (f, (left, right, shared)) in enumerate(zip(fingers, orient)):
            tap_here = want_tap(i, x)
            shared = shared and not tap_here
            if not shared:
                if start is not None:          # 收尾前一段擴散區
                    c = x + off_l - cc
                    cols.append((c, fingers[i - 1].w, orient[i - 1][1]))
                    actives.append((start, x + ow_r, fingers[i - 1].w))
                    x += ow_r
                    broken += 1
                    before = fingers[i - 1]
                    if tap_here:
                        w0, df = dummy_gap(tgap, before)
                        if df:
                            strip(x + dsp, df)
                        x = tap(x + w0)
                        w0, df = dummy_gap(tgap, f)
                        if df:
                            strip(x - tgap + w0 - dsp - df.l, df)
                            x += w0 - tgap
                    else:
                        w0, df = dummy_gap(gap, before, f)
                        if df:
                            strip(x + dsp if before.dummy else x + w0 - dsp - df.l, df)
                        x += w0
                start = x
                cols.append((x + t["diff_enc_cont"] - cc, f.w, left))
                x += ow_l
            else:
                cols.append((x + _center(0, sdw, m1w, g), f.w, left))
                x += sdw
            gates.append((x, f))
            x += f.l
        cols.append((x + off_l - cc, fingers[-1].w, orient[-1][1]))
        actives.append((start, x + ow_r, fingers[-1].w))
        w0, df = dummy_gap(tgap, fingers[-1])
        if df:
            strip(x + ow_r + dsp, df)
        x = tap(x + ow_r + w0) - tgap
        far = max(b - a for a, b in zip(taps, taps[1:]))
        if far > reach:
            L.warnings.append("列 %s：tap 間距 %.2fum，元件到 tap 可能超過 %.2fum；請把該列拆短"
                              % (rname, far / 1000.0, reach / 2000.0))
        for c, _, net in cols:
            terms[net].append((2 * ri + 1, c))
        for gx, f in gates:
            terms[f.g].append((2 * ri, gx + _center(0, f.l, padw, g) + _center(0, padw, ct, g) - cc))
        for a, b, w in actives:
            if (b - a) * w < t["diff_min_area"]:
                raise LayoutError("列 %s 有擴散區面積小於 diff_min_area，請增加 finger 數或 W" % rname)
        placed.append(dict(name=rname, type=typ, h=hrow, gates=gates, cols=cols, actives=actives, taps=taps,
                           dummies=dummies, tapw=tapw, tcc=tcc, x1=x, bulk=bulk))

    ports = set(circuit.ports)
    # 只在擴散區內部共用、沒有其他端點的 net 不需要金屬
    internal = {n for n, ts in terms.items() if len(ts) == 1 and n not in ports}
    routed = [n for n in terms if n not in internal]
    for n in sorted(internal):
        c = sum(1 for d in circuit.devices for v in (d.d, d.g, d.s, d.b) if v == n)
        if c == 1:
            L.warnings.append("net %s 只接到一個端點（浮接），沒有拉線" % n)
    for p in circuit.ports:
        if p not in terms:
            L.warnings.append("port %s 沒有接到任何元件，版圖裡不會有這個 pin" % p)

    pins = {p: s for p, s in pins.items() if p in terms}

    # ---------- 2. M3：為跨通道的 net 指定直向欄位 ----------
    span = {n: (min(c for c, _ in terms[n]), max(c for c, _ in terms[n])) for n in routed}
    last = 2 * len(rows) - 1
    for n, s in pins.items():                   # 上下出 pin：M3 佔用到 cell 邊
        lo, hi = span[n]
        span[n] = (lo, last) if s == "top" else (0, hi) if s == "bottom" else (lo, hi)
    m3 = {}
    for n in sorted((n for n in routed if span[n][0] != span[n][1] or pins.get(n) in ("top", "bottom")),
                    key=lambda n: (span[n][0] - span[n][1], -w3(n), n)):
        w, (lo, hi) = w3(n), span[n]
        xs = sorted(x for _, x in terms[n])
        want = xs[len(xs) // 2] + _center(0, m1w, w, g)
        busy = [m3[o] for o in m3 if span[o][0] <= hi and span[o][1] >= lo]
        sp = m3sp
        cand = [want] + [b[1] + sp for b in busy] + [b[0] - sp - w for b in busy]
        ok = [c for c in cand if all(c >= b[1] + sp or c + w <= b[0] - sp for b in busy)]
        x = min(ok, key=lambda c: (abs(c - want), c))
        m3[n] = (x, x + w)

    # ---------- 3. M2：每個通道做 left-edge track 分配 ----------
    chan = defaultdict(dict)        # channel -> net -> [lo, hi]
    v1, v2 = t["via1_size"], t["via2_size"]
    v1off = _center(0, m1w, v1, g)
    for n in routed:
        for c, x in terms[n]:
            a, b = x + v1off - t["m2_enc_via1"], x + v1off + v1 + t["m2_enc_via1"]
            iv = chan[c].setdefault(n, [a, b])
            iv[0], iv[1] = min(iv[0], a), max(iv[1], b)
        if n in m3:
            for c in {c for c, _ in terms[n]}:
                vx = _array(m3[n][0], m3[n][1], v2, t["via2_space"], t["m3_enc_via2"], g)
                iv = chan[c][n]
                iv[0] = min(iv[0], vx[0] - t["m2_enc_via2"])
                iv[1] = max(iv[1], vx[-1] + v2 + t["m2_enc_via2"])
    ins = [v for c in chan.values() for iv in c.values() for v in iv] + [v for x in m3.values() for v in x]
    over_w = max(t["nwell_enc_diff"], t["implant_enc_diff"])
    left_edge = min(ins + [-over_w])
    right_edge = max(ins + [p["x1"] + over_w for p in placed])
    if any(s in ("left", "right") for s in pins.values()):
        left_edge, right_edge = left_edge - m2min, right_edge + m2min       # M2 最小面積延伸的餘裕
        right_edge = max(right_edge, left_edge + _up(-(-t["m2_min_area"] // m2min), g))
    for n, s in pins.items():
        if s in ("left", "right"):
            c = min(c for c, _ in terms[n])
            iv = chan[c][n]
            if s == "left":
                iv[0] = min(iv[0], left_edge)
            else:
                iv[1] = max(iv[1], right_edge)
    tracks = {}                     # channel -> [(寬度, [(net, lo, hi)])]
    for c, nets in chan.items():
        rowsc = []
        items = []
        for n, (a, b) in nets.items():
            need = _up(max(-(-t["m2_min_area"] // w2(n)), t["m2_width"]), g)
            if b - a < need:
                b = a + need
            items.append((a, b, n))
        for a, b, n in sorted(items):
            for tr in rowsc:
                if tr[0] == w2(n) and tr[1][-1][2] + t["m2_space"] <= a:
                    tr[1].append((n, a, b))
                    break
            else:
                rowsc.append((w2(n), [(n, a, b)]))
        tracks[c] = rowsc

    # ---------- 4. 垂直座標 ----------
    pc_top = -_up(max(t["poly_cont_diff_space"], t["poly_diff_space"] + t["poly_enc_cont"],
                      t["m1_space"] + t["m1_enc_cont"] + max(0, t["m1_enc_cont"] - t["diff_enc_cont"]),
                      t["cont_space"] - t["diff_enc_cont"],
                      t["poly_ext_gate"] - t["poly_enc_cont"] - ct), g)      # poly contact 上緣
    pc_bot = pc_top - ct
    m1_bot = t["diff_enc_cont"] - t["m1_enc_cont"]                          # S/D 的 M1 下緣
    m1_gate_top = pc_top + t["m1_enc_cont"]
    trk_y = {}                      # (channel, net) -> (y0, y1)
    y, prev = 0, None
    for ri, p in enumerate(placed):
        def height(c):
            return sum(w + t["m2_space"] for w, _ in tracks.get(c, []))
        below = height(2 * ri)
        # gate 通道：從 pad 往下
        first = min(pc_bot - t["poly_enc_cont"], m1_gate_top - m1len)
        depth = -first + below + t["m1_enc_via1"]
        if prev is None:
            base = 0
        else:
            mid = max(t["m1_space"] + 2 * t["m1_enc_via1"], t["m2_space"], t["m3_space"], m3len, t["poly_space"],
                      t["via1_space"], t["via2_space"])
            base = prev["top"] + mid + depth
            need = max(t["diff_space"], t["implant_space"] + 2 * t["implant_enc_diff"])
            kinds = (prev["type"], p["type"])
            if kinds == ("pmos", "pmos"):
                need = max(need, t["nwell_space"] + 2 * t["nwell_enc_diff"])
            elif "pmos" in kinds:
                need = max(need, t["nwell_diff_space"] + t["nwell_enc_diff"])
            base = max(base, prev["y"] + prev["h"] + need)
            base = _up(base, g)
        p["y"] = base
        yy = base + first
        for w, items in tracks.get(2 * ri, []):
            for n, _, _ in items:
                trk_y[2 * ri, n] = (yy - w, yy)
            yy -= w + t["m2_space"]
        yy = base + max(p["h"] + max(t["poly_ext_gate"], t["m1_space"]), m1_bot + m1len)
        for w, items in tracks.get(2 * ri + 1, []):
            for n, _, _ in items:
                trk_y[2 * ri + 1, n] = (yy, yy + w)
            yy += w + t["m2_space"]
        p["top"] = yy + t["m1_enc_via1"]
        prev = p

    # ---------- 5. 畫圖 ----------
    def via1_col(net, c, x):
        \"\"\"M1 欄位與 track 交會處放 via1，回傳 M1 需要到達的 y。\"\"\"
        y0, y1 = trk_y[c, net]
        ys = _array(y0, y1, v1, t["via1_space"], t["m2_enc_via1"], g)
        for vy in ys:
            L.rect("via1", x + v1off, vy, x + v1off + v1, vy + v1, net)
        return ys[0] - t["m1_enc_via1"], ys[-1] + v1 + t["m1_enc_via1"]

    def cont_col(x, y0, h, net):
        for cy in _array(y0, y0 + h, ct, t["cont_space"], t["diff_enc_cont"], g):
            L.rect("contact", x + cc, cy, x + cc + ct, cy + ct, net)

    for ri, p in enumerate(placed):
        y0, h, pm = p["y"], p["h"], p["type"] == "pmos"
        dev_imp, tap_imp = ("pplus", "nplus") if pm else ("nplus", "pplus")
        ie = t["implant_enc_diff"]
        for a, b, w in p["actives"]:
            L.rect("diff", a, y0, b, y0 + w)
        for tx in p["taps"]:
            L.rect("diff", tx, y0, tx + p["tapw"], y0 + h, p["bulk"])
            L.rect(tap_imp, tx - ie, y0 - ie, tx + p["tapw"] + ie, y0 + h + ie)
            cx = tx + p["tcc"] - cc
            cont_col(cx, y0, h, p["bulk"])
            L.rect("m1", cx, y0 + m1_bot, cx + m1w, via1_col(p["bulk"], 2 * ri + 1, cx)[1], p["bulk"])
        for ta, tb in zip(p["taps"], p["taps"][1:]):
            inside = [a for a in p["actives"] if ta < a[0] < tb]
            L.rect(dev_imp, min(a[0] for a in inside) - ie, y0 - ie, max(a[1] for a in inside) + ie, y0 + h + ie)
        if pm:
            e = t["nwell_enc_diff"]
            L.rect("nwell", p["taps"][0] - e, y0 - e, p["taps"][-1] + p["tapw"] + e, y0 + h + e, p["bulk"])
        for x, ln, w in p["dummies"]:
            L.rect("poly", x, y0 - t["poly_ext_gate"], x + ln, y0 + w + t["poly_ext_gate"])
        for x, w, net in p["cols"]:
            if net in internal:
                continue
            cont_col(x, y0, w, net)
            L.rect("m1", x, y0 + m1_bot, x + m1w, via1_col(net, 2 * ri + 1, x)[1], net)
        for gx, f in p["gates"]:
            top = y0 + f.w + t["poly_ext_gate"]
            if f.g in internal:
                L.rect("poly", gx, y0 - t["poly_ext_gate"], gx + f.l, top, f.g)
                continue
            px = gx + _center(0, f.l, padw, g)
            cx = px + _center(0, padw, ct, g)
            L.rect("poly", gx, y0 + pc_bot - t["poly_enc_cont"], gx + f.l, top, f.g)
            if padw > f.l:
                L.rect("poly", px, y0 + pc_bot - t["poly_enc_cont"], px + padw, y0 + pc_top + t["poly_enc_cont"], f.g)
            L.rect("contact", cx, y0 + pc_bot, cx + ct, y0 + pc_top, f.g)
            L.rect("m1", cx - cc, via1_col(f.g, 2 * ri, cx - cc)[0], cx - cc + m1w, y0 + m1_gate_top, f.g)
    length = {"m2": 0, "m3": 0}
    where = {}
    for c, rowsc in tracks.items():
        for _, items in rowsc:
            for n, a, b in items:
                y0, y1 = trk_y[c, n]
                L.rect("m2", a, y0, b, y1, n)
                length["m2"] += b - a
                where.setdefault(n, ("m2_label", (a + b) // 2 // g * g, (y0 + y1) // 2 // g * g))
    ys = [s for v in L.shapes.values() for s in v]
    bottom, top = min(s[1] for s in ys), max(s[3] for s in ys)
    for n, (x0, x1) in m3.items():
        chs = sorted({c for c, _ in terms[n]})
        lo, hi = 10 ** 12, -10 ** 12
        for c in chs:
            y0, y1 = trk_y[c, n]
            for vy in _array(y0, y1, v2, t["via2_space"], t["m2_enc_via2"], g):
                for vx in _array(x0, x1, v2, t["via2_space"], t["m3_enc_via2"], g):
                    L.rect("via2", vx, vy, vx + v2, vy + v2, n)
                lo, hi = min(lo, vy - t["m3_enc_via2"]), max(hi, vy + v2 + t["m3_enc_via2"])
        lo = min(lo, bottom) if pins.get(n) == "bottom" else lo
        hi = max(hi, top) if pins.get(n) == "top" else hi
        if hi - lo < m3len:
            lo, hi = (hi - m3len, hi) if pins.get(n) == "top" else (lo, lo + m3len)
        L.rect("m3", x0, lo, x1, hi, n)
        length["m3"] += hi - lo
        half = (x1 - x0) // 2
        my = {"top": hi - half, "bottom": lo + half}.get(pins.get(n), (lo + hi) // 2)
        where[n] = ("m3_label", (x0 + x1) // 2 // g * g, my // g * g)
    for n, s in pins.items():
        if s in ("left", "right"):
            c = min(c for c, _ in terms[n])
            a, b = next((a, b) for _, it in tracks[c] for m, a, b in it if m == n)
            y0, y1 = trk_y[c, n]
            half = (y1 - y0) // 2
            where[n] = ("m2_label", (a + half if s == "left" else b - half) // g * g, (y0 + y1) // 2 // g * g)
    for n in circuit.ports:
        if n in where:
            L.labels.append(where[n] + (n,))
    x0, y0, x1, y1 = L.bbox()
    netlen = defaultdict(list)
    for k in ("m1", "m2", "m3"):
        for a, b, c, d, n in L.shapes.get(k, []):
            if n:
                netlen[n].append(max(c - a, d - b) / 1000.0)
    L.stats = {
        "cell": circuit.name, "devices": len(circuit.devices),
        "fingers": sum(len(r[2]) for r in rows), "rows": len(rows), "diffusion_breaks": broken,
        "nets_total": len(terms), "nets_routed": len(routed),
        "nets_in_diffusion": sorted(internal), "width_um": (x1 - x0) / 1000.0, "height_um": (y1 - y0) / 1000.0,
        "area_um2": round((x1 - x0) * (y1 - y0) / 1e6, 3),
        "m2_length_um": length["m2"] / 1000.0, "m3_length_um": length["m3"] / 1000.0,
        "net_length_um": {n: round(sum(v), 3) for n, v in sorted(netlen.items())},
        "row_widths_um": {p["name"]: p["x1"] / 1000.0 for p in placed},
        "shapes": sum(len(v) for v in L.shapes.values()),
    }
    return L
"""

SOURCES["export"] = """\
\"\"\"輸出 Laker Tcl、GDSII、SVG 預覽。只用標準函式庫。\"\"\"
import struct
from html import escape

from . import LayoutError

DRAW_ORDER = ("nwell", "nplus", "pplus", "diff", "poly", "contact", "m1", "via1", "m2", "via2", "m3")


def _um(v):
    s = "%.3f" % (v / 1000.0)
    return s.rstrip("0").rstrip(".") if "." in s else s


def _name(s):
    if not s or any(c in s for c in "{}\\\\\\r\\n"):
        raise LayoutError("名稱無法安全寫入 Tcl：%r" % s)
    return "{%s}" % s


# 指令（Tcl 內容保持純 ASCII，避免舊系統 locale 造成解析錯誤）語法出處：Laker Tcl Reference Manual K-2015.06（見 README「Laker 指令依據」）
_TCL_HEAD = \"\"\"# Generated by laker-autolayout. Run in the Laker Tcl message frame:  source {file}
# cell: {cell}   tech: {tech}   unit: um
foreach c {{lakerNewCell lakerOpenDesign lakerCreateRect lakerCreateText lakerSaveDesign{extra}}} {{
    if {{[llength [info commands $c]] == 0}} {{ error "$c not found: run this file inside Laker" }}
}}
set LAL(lib)  {lib}
set LAL(cell) {cell}
set LAL(bad)  0
\"\"\"

_TCL_BODY = \"\"\"
# Stop if the cell cannot be created (e.g. it already exists)
if {{[catch {{lakerNewCell -lib $LAL(lib) -cell $LAL(cell)}} msg]}} {{
    error "Cannot create cell $LAL(cell) (already exists? delete it or choose another name): $msg"
}}
if {{[lakerOpenDesign -lib $LAL(lib) -cell $LAL(cell) -mode edit] != 1}} {{
    error "Cannot open $LAL(lib)/$LAL(cell)"
}}
proc LAL_rects {{layer purpose list}} {{
    global LAL
    foreach {{x0 y0 x1 y1}} $list {{
        set id [lakerCreateRect -point ($x0,$y0) ($x1,$y1) -layerName $layer -purpose $purpose]
        if {{$id eq ""}} {{ incr LAL(bad); puts "FAILED: $layer $x0 $y0 $x1 $y1" }}
    }}
}}
proc LAL_label {{layer purpose x y text}} {{
    global LAL
    set id [lakerCreateText -layerName $layer -purpose $purpose -point ($x,$y) -justify CenterCenter -height {h} -text $text]
    if {{$id eq ""}} {{ incr LAL(bad); puts "FAILED: label $text" }}
}}
\"\"\"

_TCL_TAIL = \"\"\"
if {$LAL(bad) > 0} {
    error "$LAL(bad) shapes failed; the cell was NOT saved. Check that layer/purpose names in the tech JSON match the Laker techfile"
}
lakerSaveDesign
puts "DONE: $LAL(lib)/$LAL(cell) placed, routed and saved. Now run DRC / LVS"
\"\"\"


def tcl(layout, tech, cfg, cell, filename="layout.tcl"):
    out = [_TCL_HEAD.format(file=filename, cell=_name(cell), tech=ascii(tech.name), lib=_name(cfg["lib"]),
                            extra=" lakerNewLib" if cfg["create_lib"] else "")]
    if cfg["create_lib"]:
        src = "-tech " + _name(cfg["tech_file"]) if cfg["tech_file"] else "-attachToLib " + _name(cfg["attach_lib"])
        out.append("lakerNewLib -lib $LAL(lib) %s\\n" % src)
    out.append(_TCL_BODY.format(h=_um(max(200, tech["m2_width"]))))
    for k in DRAW_ORDER:
        if k in layout.shapes:
            lay = tech.layers[k]
            out.append("\\nLAL_rects %s %s {\\n" % (_name(lay["name"]), _name(lay["purpose"])))
            out += ["  %s %s %s %s\\n" % tuple(_um(v) for v in s[:4]) for s in layout.shapes[k]]
            out.append("}\\n")
    out.append("\\n")
    for k, x, y, net in layout.labels:
        lay = tech.layers[k]
        out.append("LAL_label %s %s %s %s %s\\n" % (_name(lay["name"]), _name(lay["purpose"]), _um(x), _um(y), _name(net)))
    out.append(_TCL_TAIL)
    return "".join(out)


def import_tcl(cfg, gds_name):
    \"\"\"備用路徑：用 GDS 匯入，而不是逐一畫圖。\"\"\"
    att = " -tech " + _name(cfg["tech_file"]) if cfg["tech_file"] else \\
        " -attachToLib " + _name(cfg["attach_lib"]) if cfg["attach_lib"] else ""
    return ("# Alternative: import the GDS (layers map by the stream numbers in the Laker techfile)\\n"
            "lakerImportStream -file %s -lib %s%s\\n" % (_name(gds_name), _name(cfg["lib"]), att))


def gds(layout, tech, cell):
    \"\"\"GDSII 二進位內容，dbu = 1nm。\"\"\"
    def rec(typ, dt, data=b""):
        if len(data) % 2:
            data += b"\\0"
        return struct.pack(">HBB", len(data) + 4, typ, dt) + data

    def real8(v):
        e = 64
        while v >= 1:
            v, e = v / 16.0, e + 1
        while v < 1 / 16.0:
            v, e = v * 16.0, e - 1
        return struct.pack(">B", e) + struct.pack(">Q", int(round(v * 2 ** 56)))[1:]

    def i2(*v):
        return struct.pack(">%dh" % len(v), *v)
    stamp = i2(*([2000, 1, 1, 0, 0, 0] * 2))      # 固定時間戳記，輸出可重現
    b = [rec(0, 2, i2(600)), rec(1, 2, stamp), rec(2, 6, b"LAL"),
         rec(3, 5, real8(0.001) + real8(1e-9)), rec(5, 2, stamp), rec(6, 6, cell.encode("ascii"))]
    for k in DRAW_ORDER:
        ly, dt = tech.layers[k]["gds"]
        for x0, y0, x1, y1, _ in layout.shapes.get(k, []):
            b += [rec(8, 0), rec(13, 2, i2(ly)), rec(14, 2, i2(dt)),
                  rec(16, 3, struct.pack(">10i", x0, y0, x0, y1, x1, y1, x1, y0, x0, y0)), rec(17, 0)]
    for k, x, y, net in layout.labels:
        ly, dt = tech.layers[k]["gds"]
        b += [rec(12, 0), rec(13, 2, i2(ly)), rec(22, 2, i2(dt)), rec(16, 3, struct.pack(">2i", x, y)),
              rec(25, 6, net.encode("ascii")), rec(17, 0)]
    b += [rec(7, 0), rec(4, 0)]
    return b"".join(b)


_COLOR = {"nwell": ("#7a6cc7", .13), "nplus": ("#3aa655", .10), "pplus": ("#d98b2b", .10), "diff": ("#2f9e44", .65),
          "poly": ("#e03131", .65), "contact": ("#222", 1), "m1": ("#4c8dff", .45), "via1": ("#0b3d91", 1),
          "m2": ("#e64ad0", .42), "via2": ("#7a0f6b", 1), "m3": ("#f2b705", .42)}


def svg(layout):
    x0, y0, x1, y1 = layout.bbox()
    m = 500
    out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="%d %d %d %d" style="background:#fff">'
           % (x0 - m, -y1 - m, x1 - x0 + 2 * m, y1 - y0 + 2 * m)]
    for k in DRAW_ORDER:
        c, o = _COLOR[k]
        out.append('<g data-layer="%s" fill="%s" fill-opacity="%s">' % (k, c, o))
        for a, b, c2, d, net in layout.shapes.get(k, []):
            out.append('<rect x="%d" y="%d" width="%d" height="%d">%s</rect>'
                       % (a, -d, c2 - a, d - b, "<title>%s %s</title>" % (k, escape(net)) if net else ""))
        out.append("</g>")
    size = max(250, (x1 - x0) // 70)
    out.append('<g data-layer="label" font-family="sans-serif" font-size="%d" text-anchor="middle" fill="#000" '
               'stroke="#fff" stroke-width="%d" paint-order="stroke">' % (size, size // 5))
    for _, x, y, net in layout.labels:
        out.append('<text x="%d" y="%d">%s</text>' % (x, -y + size // 3, escape(net)))
    out.append("</g></svg>")
    return "\\n".join(out)
"""

SOURCES["verify"] = """\
\"\"\"用 KLayout（pip install klayout）從 GDS 獨立驗證：DRC（製程檔內的規則）＋ LVS（抽取後與 CDL 比對）。

這是交付前的自我檢查，不能取代晶圓廠的 Calibre / ICV sign-off deck。
\"\"\"
import os
import tempfile

from . import LayoutError


def _kdb():
    try:
        import klayout.db as kdb
        return kdb
    except ImportError:
        raise LayoutError("驗證需要 KLayout：pip install klayout")


def _open(kdb, data, cell):
    fd, path = tempfile.mkstemp(suffix=".gds")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        ly = kdb.Layout()
        ly.read(path)
    finally:
        os.unlink(path)
    return ly, ly.cell(cell)


def drc(data, cell, tech):
    \"\"\"回傳 {規則說明: 違規數}，只列有違規的。\"\"\"
    kdb = _kdb()
    ly, top = _open(kdb, data, cell)
    t = tech.rules

    def R(k):
        a, b = tech.layers[k]["gds"]
        return kdb.Region(top.begin_shapes_rec(ly.layer(a, b))).merged()
    lay = {k: R(k) for k in ("nwell", "diff", "poly", "nplus", "pplus", "contact", "m1", "via1", "m2", "via2", "m3")}
    nw, diff, poly, ct = lay["nwell"], lay["diff"], lay["poly"], lay["contact"]
    gate = diff & poly
    sd = diff - poly
    bad = {}

    def chk(name, region_or_pairs):
        n = region_or_pairs.count()
        if n:
            bad[name] = n
    for k in lay:
        chk(k + " 不在 grid 上", lay[k].grid_check(tech.grid, tech.grid))
        chk(k + " 不是直角", lay[k].non_rectilinear())
    for k, w, s in (("diff", "diff_width", "diff_space"), ("poly", "poly_width", "poly_space"),
                    ("nplus", "implant_width", "implant_space"), ("pplus", "implant_width", "implant_space"),
                    ("m1", "m1_width", "m1_space"), ("m2", "m2_width", "m2_space"), ("m3", "m3_width", "m3_space")):
        chk(k + " 寬度", lay[k].width_check(t[w]))
        chk(k + " 間距", lay[k].space_check(t[s]))
    chk("nwell 間距", nw.space_check(t["nwell_space"]))
    for k, a in (("diff", "diff_min_area"), ("m1", "m1_min_area"), ("m2", "m2_min_area"), ("m3", "m3_min_area")):
        chk(k + " 面積", lay[k].with_area(0, t[a], False))
    for k, s, sp in (("contact", "cont_size", "cont_space"), ("via1", "via1_size", "via1_space"),
                     ("via2", "via2_size", "via2_space")):
        z = t[s]
        chk(k + " 尺寸", lay[k].dup() - lay[k].with_bbox_width(z, False).with_bbox_height(z, False))
        chk(k + " 間距", lay[k].space_check(t[sp]))

    def enc(name, inner, outer, d):           # inner 往外長 d 後仍要完全在 outer 內
        chk(name, inner.sized(d) - outer)
    enc("m1 包 contact", ct, lay["m1"], t["m1_enc_cont"])
    enc("m1 包 via1", lay["via1"], lay["m1"], t["m1_enc_via1"])
    enc("m2 包 via1", lay["via1"], lay["m2"], t["m2_enc_via1"])
    enc("m2 包 via2", lay["via2"], lay["m2"], t["m2_enc_via2"])
    enc("m3 包 via2", lay["via2"], lay["m3"], t["m3_enc_via2"])
    pc = ct.interacting(poly)
    dc = ct - pc
    enc("poly 包 contact", pc, poly, t["poly_enc_cont"])
    enc("diff 包 contact", dc, diff, t["diff_enc_cont"])
    chk("contact 到 gate", dc.separation_check(gate, t["cont_gate_space"]))
    chk("poly contact 到 diff", pc.separation_check(diff, t["poly_cont_diff_space"]))
    # field poly 到擴散區：先扣掉 gate 正上下方的 poly
    chk("field poly 到 diff", (poly - gate.sized(0, 10 ** 6, 2)).separation_check(diff, t["poly_diff_space"]))
    chk("gate 伸出 diff", gate.sized(0, t["poly_ext_gate"], 2) - poly)
    chk("diff 伸出 gate", gate.sized(t["diff_enc_cont"], 0, 2) - diff)
    pdev, nact = diff & lay["pplus"], diff & lay["nplus"]
    enc("implant 包 diff", diff, lay["nplus"] + lay["pplus"], t["implant_enc_diff"])
    chk("N+/P+ 重疊", lay["nplus"] & lay["pplus"])
    enc("nwell 包 diff", diff & nw, nw, t["nwell_enc_diff"])
    chk("nwell 到外部 diff", (diff - nw).sized(t["nwell_diff_space"]) & nw)
    chk("nwell 外的 P+ gate", (gate & pdev) - nw)
    chk("nwell 內的 N+ gate", (gate & nact) & nw)
    # 每塊 source/drain 到同型 tap 的距離
    d = t["tap_max_distance"]
    chk("P 元件到 N tap 太遠", (sd & pdev & nw) - (nact & nw).sized(d))
    chk("N 元件到 P tap 太遠", ((sd & nact) - nw) - (pdev - nw).sized(d))
    return bad


def lvs(data, cell, circuit, tech):
    \"\"\"從版圖抽出 MOS 網表並與 CDL 比對。回傳 (是否一致, 訊息列表, 抽出的網表文字)。\"\"\"
    kdb = _kdb()
    ly, top = _open(kdb, data, cell)
    x = kdb.LayoutVsSchematic(kdb.RecursiveShapeIterator(ly, top, []))

    def L(k, text=False):
        i = ly.layer(*tech.layers[k]["gds"])
        return x.make_text_layer(i, k) if text else x.make_polygon_layer(i, k)
    nw, diff, poly, np, pp = L("nwell"), L("diff"), L("poly"), L("nplus"), L("pplus")
    ct, m1, v1, m2, v2, m3 = (L(k) for k in ("contact", "m1", "via1", "m2", "via2", "m3"))
    t2, t3 = L("m2_label", True), L("m3_label", True)
    bulk = x.make_layer("bulk")
    gate = diff & poly
    sd = diff - poly
    ngate, pgate = (gate & np) - nw, (gate & pp) & nw
    nsd, psd = (sd & np) - nw, (sd & pp) & nw
    ptap, ntap = (sd & pp) - nw, (sd & np) & nw
    for typ, s, g in (("nmos", nsd, ngate), ("pmos", psd, pgate)):
        x.extract_devices(kdb.DeviceExtractorMOS4Transistor(typ),
                          {"SD": s, "G": g, "P": poly, "W": bulk if typ == "nmos" else nw})
    for r, n in ((nsd, "nsd"), (psd, "psd"), (ptap, "ptap"), (ntap, "ntap")):
        x.register(r, n)
        x.connect(r)
        x.connect(r, ct)
    for r in (poly, nw, ct, m1, v1, m2, v2, m3):
        x.connect(r)
    x.connect(nw, ntap)
    x.connect(poly, ct)
    for a, b in ((ct, m1), (m1, v1), (v1, m2), (m2, v2), (v2, m3), (m2, t2), (m3, t3)):
        x.connect(a, b)
    x.connect_global(ptap, "SUBSTRATE")
    x.connect_global(bulk, "SUBSTRATE")
    x.extract_netlist()
    msgs = []
    net = x.netlist()
    lc = net.circuit_by_name(cell)
    if lc is None:
        return False, ["版圖抽不出任何元件"], ""
    names = {}
    for n in lc.each_net():
        for lab in filter(None, n.name.split(",")):
            names.setdefault(lab, []).append(n)
        if "," in n.name:
            msgs.append("短路：%s 連在一起" % n.name)
    for lab, ns in names.items():
        if len(ns) > 1:
            msgs.append("斷路：%s 分成 %d 段" % (lab, len(ns)))
    used = {v for d in circuit.devices for v in (d.d, d.g, d.s, d.b)}
    ports = [p for p in circuit.ports if p in used]
    for p in ports:
        if p not in names:
            msgs.append("port %s 沒有標籤" % p)
    net.make_top_level_pins()
    net.purge()
    net.combine_devices()

    ref = kdb.Netlist()
    cls = {}
    for typ in ("nmos", "pmos"):
        cls[typ] = kdb.DeviceClassMOS4Transistor()
        cls[typ].name = typ
        ref.add(cls[typ])
    rc = kdb.Circuit()
    rc.name = cell
    ref.add(rc)
    nets = {}

    def get(n):
        if n not in nets:
            nets[n] = rc.create_net(n)
        return nets[n]
    for p in ports:
        rc.connect_pin(rc.create_pin(p), get(p))
    for d in circuit.devices:
        dv = rc.create_device(cls[d.type], d.name)
        for term, n in zip("DGSB", (d.d, d.g, d.s, d.b)):
            dv.connect_terminal(term, get(n))
        dv.set_parameter("W", d.w / 1000.0)
        dv.set_parameter("L", d.l / 1000.0)
    ref.combine_devices()
    lc = net.circuit_by_name(cell)               # purge 後要重新取得
    count = [sum(1 for _ in c.each_device()) if c else 0 for c in (lc, rc)]
    x.reference = ref
    ok = x.compare(kdb.NetlistComparer())
    if not ok:
        msgs.append("抽取網表與 CDL 不一致：版圖 %d 顆、CDL %d 顆（合併並聯後）"
                    % tuple(count))
    # port 名稱也要對得上（比對器只看拓樸）
    xref = x.xref()
    for cp in xref.each_circuit_pair():
        for np_ in xref.each_net_pair(cp):
            a, b = np_.first(), np_.second()
            if a and b and b.name in ports and a.name != b.name:
                msgs.append("port 名稱不符：版圖 %s ↔ CDL %s" % (a.name or "(無名)", b.name))
    return ok and not msgs, msgs, net.to_s()
"""

SOURCES["flow"] = """\
\"\"\"整個流程的單一入口，CLI 與網頁共用。\"\"\"
from . import LayoutError, ai, cdl, engine, export, plan as planmod


def load_circuit(text, tech, cfg, top=None):
    return cdl.load(text, tech.models, top or None, cfg["w_is_total"], cfg["case_sensitive"])


def run(circuit, tech, cfg, plan=None, verify=True, adapt=True):
    \"\"\"plan → 版圖 → 所有輸出檔。回傳 (檔案 dict, 報告 dict)。

    plan 省略時用內建規則；adapt=True 時先把 plan 對齊到實際 CDL。
    \"\"\"
    notes = []
    if plan is None:
        plan = planmod.heuristic(circuit, tech, cfg)
    elif adapt:
        plan, notes = planmod.adapt(plan, circuit, tech, cfg)
    rows, widths, pins, warnings = planmod.resolve(plan, circuit, tech, cfg)
    layout = engine.generate(circuit, tech, rows, widths, pins)
    cell = cfg["cell"] or circuit.name + "_auto"
    data = export.gds(layout, tech, cell)
    files = {cell + ".tcl": export.tcl(layout, tech, cfg, cell, cell + ".tcl").encode("utf-8"),
             cell + ".gds": data,
             cell + "_import_gds.tcl": export.import_tcl(cfg, cell + ".gds").encode("utf-8"),
             cell + ".svg": export.svg(layout).encode("utf-8")}
    report = {"cell": cell, "stats": layout.stats, "plan_changes": notes, "warnings": list(circuit.notes) + warnings + layout.warnings,
              "verify": None, "plan": plan}
    if verify:
        from . import verify as v
        try:
            bad = v.drc(data, cell, tech)
            ok, msgs, _ = v.lvs(data, cell, circuit, tech)
            report["verify"] = {"drc_clean": not bad, "drc_violations": bad, "lvs_match": ok, "lvs_messages": msgs}
        except LayoutError as e:
            report["warnings"].append("沒有做自動驗證：%s" % e)
    return files, report


def clean(report):
    v = report["verify"]
    return v is None or (v["drc_clean"] and v["lvs_match"])


def optimize(circuit, tech, cfg, plan=None, note="", rounds=2, model=ai.MODEL, client=None):
    \"\"\"AI 看著實際版圖結果反覆改進。回傳 (最後採用的 plan, 每輪摘要)。

    每一輪都真的擺放、接線、檢查；沒通過檢查的版本不會被採用。
    \"\"\"
    history, table, best = [], [], None
    for i in range(rounds + 1):
        if i or plan is None:
            plan = ai.make_plan(circuit, tech, cfg, note, model, client, history=history)
        _, rep = run(circuit, tech, cfg, plan)
        s = rep["stats"]
        table.append({"round": i, "summary": rep["plan"]["summary"], "area_um2": s["area_um2"],
                      "size_um": [s["width_um"], s["height_um"]],
                      "wire_um": round(s["m2_length_um"] + s["m3_length_um"], 3), "clean": clean(rep)})
        if clean(rep):
            best = rep["plan"]
        if history and rep["plan"]["rows"] == history[-1]["plan"]["rows"] and rep["plan"] == history[-1]["plan"]:
            break
        history.append({"plan": rep["plan"], "result": s, "warnings": rep["warnings"], "verify": rep["verify"]})
        plan = rep["plan"]
    if best is None:
        raise LayoutError("AI 的所有版本都沒有通過檢查，請改用內建規則或調整指示")
    return best, table


make_ai_plan = ai.make_plan
make_rule_plan = planmod.heuristic
"""

SOURCES["server"] = """\
\"\"\"本機網頁介面。只綁 127.0.0.1，不寫檔、不讀使用者指定的路徑。\"\"\"
import base64
import json
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import LayoutError, ai, flow, plan as planmod, resource
from .tech import Tech

MAX_BODY = 20 * 1024 * 1024


def _obj(text, what):
    try:
        return json.loads(text)
    except (TypeError, ValueError) as e:
        raise LayoutError("%s不是合法 JSON：%s" % (what, e))


def api(path, body):
    \"\"\"處理一個 API 請求，回傳可轉 JSON 的 dict。\"\"\"
    if not isinstance(body, dict):
        raise LayoutError("請求格式錯誤")
    tech = Tech(_obj(body.get("tech"), "製程檔"))
    cfg = planmod.settings(_obj(body.get("settings"), "設定"))
    circuit = flow.load_circuit(str(body.get("cdl", "")), tech, cfg, str(body.get("top") or "") or None)
    note = str(body.get("note") or "")
    if path == "/api/plan":
        pl = ai.make_plan(circuit, tech, cfg, note) if body.get("ai") else flow.make_rule_plan(circuit, tech, cfg)
        return {"plan": pl}
    if path == "/api/optimize":
        old = body.get("plan")
        pl, table = flow.optimize(circuit, tech, cfg, _obj(old, "Plan ") if str(old or "").strip() else None, note)
        return {"plan": pl, "rounds": table}
    if path == "/api/prompt":
        return {"prompt": ai.offline_prompt(circuit, tech, cfg, note)}
    if path == "/api/run":
        text = str(body.get("plan") or "").strip()
        files, rep = flow.run(circuit, tech, cfg, _obj(text, "Plan ") if text else None)
        svg = files.pop(rep["cell"] + ".svg").decode("utf-8")
        return {"report": rep, "svg": svg,
                "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()}}
    return None


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, data, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _host_ok(self):          # 擋 DNS rebinding
        port = self.server.server_address[1]
        if self.headers.get("Host") in ("127.0.0.1:%d" % port, "localhost:%d" % port):
            return True
        self._json(403, {"error": "只接受本機連線"})
        return False

    def do_GET(self):
        if not self._host_ok():
            return
        if self.path == "/":
            self._send(200, resource("laker_autolayout", "web.html").encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/example":
            self._json(200, {"cdl": {k: resource("examples", k.lower() + ".cdl") for k in ("INV", "OTA", "LOGIC")},
                             "tech": resource("tech", "demo180.json"),
                             "settings": resource("examples", "settings.json")})
        else:
            self._json(404, {"error": "找不到"})

    def do_POST(self):
        if not self._host_ok():
            return
        # 要求 JSON content-type，讓其他網站無法跨站送出請求
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._json(415, {"error": "只接受 JSON"})
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            return self._json(413, {"error": "內容太大或長度不明"})
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
        except ValueError:
            return self._json(400, {"error": "不是合法 JSON"})
        try:
            res = api(self.path, body)
            self._json(200 if res is not None else 404, res if res is not None else {"error": "找不到"})
        except LayoutError as e:
            self._json(400, {"error": str(e)})
        except Exception as e:                       # 程式錯誤：終端機留紀錄，畫面給訊息
            self.log_error("%r", e)
            self._json(500, {"error": "內部錯誤：%r" % e})

    def log_message(self, fmt, *args):
        if not str(args[1:2] or "").startswith("('200"):
            BaseHTTPRequestHandler.log_message(self, fmt, *args)


def make_server(port):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port, browser=False):
    s = make_server(port)
    url = "http://127.0.0.1:%d" % s.server_address[1]
    print("請用瀏覽器開啟 %s  （Ctrl+C 結束）" % url, flush=True)
    if browser:
        webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        s.server_close()
    return 0
"""

SOURCES["__main__"] = """\
\"\"\"指令列：demo / plan / prompt / run / ui（不加指令＝開啟網頁介面）\"\"\"
import argparse
import json
import os
import sys

from . import LayoutError, __version__, ai, flow, plan as planmod, resource, tech as techmod


def _json(path):
    with open(path, encoding="utf-8") as f:
        try:
            return json.load(f)
        except ValueError as e:
            raise LayoutError("%s 不是合法 JSON：%s" % (path, e))


def _write(path, data):
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    print("  寫出 %s" % path)


def _run(circuit, tech, cfg, plan, out, verify=True, adapt=True):
    files, rep = flow.run(circuit, tech, cfg, plan, verify, adapt)
    os.makedirs(out, exist_ok=True)
    for n, d in files.items():
        _write(os.path.join(out, n), d)
    _write(os.path.join(out, "report.json"), json.dumps(rep, ensure_ascii=False, indent=2) + "\\n")
    s, v = rep["stats"], rep["verify"]
    print("%s：%d 顆元件、%d fingers，%.2f x %.2f um，%d 條 net 已接線"
          % (rep["cell"], s["devices"], s["fingers"], s["width_um"], s["height_um"], s["nets_routed"]))
    for n in rep["plan_changes"]:
        print("  plan 已依實際 CDL 調整：" + n)
    for w in rep["warnings"]:
        print("  注意：" + w)
    if not v:
        print("  未驗證")
        return 0
    print("  DRC：%s   LVS：%s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                  "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
    return 0 if flow.clean(rep) else 2


def main(argv=None):
    ap = argparse.ArgumentParser(prog="laker_autolayout", description="AI plan + CDL → Laker 自動擺放與接線")
    sub = ap.add_subparsers(dest="cmd")
    ap.add_argument("--version", action="version", version=__version__)

    def common(p):
        p.add_argument("cdl")
        p.add_argument("--tech", help="製程檔 JSON（省略＝內附的示範製程）")
        p.add_argument("--settings", help="設定 JSON（lib、cell、線寬…）")
        p.add_argument("--top", help="top subckt 名稱（預設自動判斷）")
    p = sub.add_parser("plan", help="產生 plan.json（加 --ai 使用 Claude，電路會送到 Anthropic API）")
    common(p)
    p.add_argument("--ai", action="store_true")
    p.add_argument("--model", default=ai.MODEL)
    p.add_argument("--note", default="", help="給 AI 的額外指示")
    p.add_argument("--optimize", type=int, default=0, metavar="N", help="配合 --ai：看著版圖結果再改進 N 輪")
    p.add_argument("-o", "--out", default="plan.json")
    p = sub.add_parser("prompt", help="輸出提示詞，貼給任何 AI 使用（本機執行、不連網）")
    common(p)
    p.add_argument("--note", default="")
    p = sub.add_parser("run", help="依 plan 擺放接線，輸出 Laker Tcl / GDS")
    common(p)
    p.add_argument("--plan", help="plan.json（省略則用內建規則）")
    p.add_argument("--strict", action="store_true", help="plan 與 CDL 有出入就報錯，不自動調整")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("-o", "--out", default="out", help="輸出資料夾")
    p = sub.add_parser("ui", help="開啟本機網頁介面")
    p.add_argument("--port", type=int, default=8765)
    p = sub.add_parser("demo", help="跑內建的 INV（不需要任何輸入檔）")
    p.add_argument("-o", "--out", default="inv_demo")
    p = sub.add_parser("export-tech", help="輸出示範製程檔，供你改成自己的製程")
    p.add_argument("out", nargs="?", default="my_tech.json")
    a = ap.parse_args(argv)
    try:
        if a.cmd in (None, "ui"):
            from .server import serve
            return serve(getattr(a, "port", 8765), browser=a.cmd is None)
        if a.cmd == "export-tech":
            if os.path.exists(a.out):
                raise LayoutError("%s 已存在，不覆蓋" % a.out)
            _write(a.out, resource("tech", "demo180.json"))
            return 0
        if a.cmd == "demo":
            tech, cfg = techmod.load(None), planmod.settings({})
            circuit = flow.load_circuit(resource("examples", "inv.cdl"), tech, cfg)
            return _run(circuit, tech, cfg, None, a.out)
        tech = techmod.load(a.tech)
        cfg = planmod.settings(_json(a.settings) if a.settings else {})
        with open(a.cdl, encoding="utf-8", errors="replace") as f:
            circuit = flow.load_circuit(f.read(), tech, cfg, a.top)
        if a.cmd == "prompt":
            print(ai.offline_prompt(circuit, tech, cfg, a.note))
            return 0
        if a.cmd == "plan":
            if a.ai and a.optimize > 0:
                pl, table = flow.optimize(circuit, tech, cfg, None, a.note, a.optimize, a.model)
                for r in table:
                    print("第 %d 版：%.2f um2，繞線 %.1f um，%s — %s" % (
                        r["round"], r["area_um2"], r["wire_um"], "通過" if r["clean"] else "未通過", r["summary"]))
            elif a.ai:
                pl = ai.make_plan(circuit, tech, cfg, a.note, a.model)
            else:
                pl = flow.make_rule_plan(circuit, tech, cfg)
            print(pl["summary"])
            _write(a.out, json.dumps(pl, ensure_ascii=False, indent=2) + "\\n")
            return 0
        return _run(circuit, tech, cfg, _json(a.plan) if a.plan else None, a.out, not a.no_verify, not a.strict)
    except LayoutError as e:
        print("錯誤：%s" % e, file=sys.stderr)
    except OSError as e:
        print("檔案錯誤：%s" % e, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
"""

RESOURCES["laker_autolayout/web.html"] = """\
<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Laker 自動擺放接線</title>
<style>
:root{--bg:#f4f5f3;--card:#fff;--ink:#1d2420;--sub:#5d6862;--line:#d6dbd7;--go:#0f6b4f;--bad:#b3261e;--warn:#8a5a00}
@media(prefers-color-scheme:dark){:root{--bg:#141816;--card:#1d2320;--ink:#e6ebe8;--sub:#9aa69f;--line:#343d38;--go:#4fc79c;--bad:#ff8a80;--warn:#e5b454}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,"Noto Sans TC",sans-serif}
header{padding:16px 20px 4px}h1{font-size:20px;margin:0}header p{margin:2px 0;color:var(--sub)}
main{display:grid;grid-template-columns:minmax(330px,440px) minmax(0,1fr);gap:16px;padding:12px 20px 24px}
@media(max-width:860px){main{grid-template-columns:minmax(0,1fr)}}
section{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px;margin-bottom:14px}
h2{font-size:15px;margin:0 0 8px}label{display:block;font-size:13px;color:var(--sub);margin:8px 0 3px}
textarea,select,input[type=text],input[type=number]{width:100%;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:5px;padding:7px;font:13px/1.45 ui-monospace,Consolas,monospace}
textarea{min-height:150px;resize:vertical}.two{display:grid;grid-template-columns:1fr 1fr;gap:0 10px}
button,a.dl{font:inherit;padding:7px 13px;border-radius:5px;border:1px solid var(--line);background:var(--card);color:var(--ink);cursor:pointer;text-decoration:none;display:inline-block;margin:8px 6px 0 0}
button.go{background:var(--go);border-color:var(--go);color:var(--bg);font-weight:600}button:disabled{opacity:.5;cursor:wait}
:focus-visible{outline:2px solid var(--go);outline-offset:2px}
.note{font-size:13px;color:var(--sub);margin:6px 0 0}#msg{white-space:pre-wrap;margin:8px 0 0}#msg.bad{color:var(--bad)}
#view svg{width:100%;height:auto;max-height:70vh;border:1px solid var(--line);display:block}
.ok{color:var(--go);font-weight:600}.no{color:var(--bad);font-weight:600}.warn{color:var(--warn)}
#layers label{display:inline-block;margin:0 10px 4px 0;color:var(--ink)}ul{margin:6px 0;padding-left:20px}summary{cursor:pointer}
.empty{color:var(--sub);padding:40px 0;text-align:center}
</style></head><body>
<header><h1>Laker 自動擺放接線</h1><p>CDL 與參數 → AI 開 plan → 你確認修改 → 產生可在 Laker 執行的 Tcl</p></header>
<main><div>
<section><h2>1. CDL 與參數</h2>
<label for="ex">範例</label><select id="ex"></select>
<label for="cdl">CDL 網表</label><textarea id="cdl" spellcheck="false"></textarea>
<input type="file" id="cdlf" aria-label="載入 CDL 檔案">
<div class="two">
<div><label for="top">Top cell（空白＝自動）</label><input type="text" id="top"></div>
<div><label for="s_cell">輸出 cell 名稱</label><input type="text" id="s_cell"></div>
<div><label for="s_lib">Laker library</label><input type="text" id="s_lib"></div>
<div><label for="s_max_finger_w">Finger 最大 W (um)</label><input type="number" id="s_max_finger_w" min="0" step="any"></div>
<div><label for="s_max_row_width">每列寬度上限 (um)</label><input type="number" id="s_max_row_width" min="0" step="any"></div>
<div><label for="nets">線寬 net=um，逗號分隔</label><input type="text" id="nets"></div></div>
<label><input type="checkbox" id="s_w_is_total"> CDL 的 W 是所有 finger 的總寬（不勾＝單一 finger 寬）</label>
<details><summary>製程檔（layer 名稱與 design rule）</summary>
<textarea id="tech" spellcheck="false" style="min-height:260px" aria-label="製程檔 JSON"></textarea>
<input type="file" id="techf" aria-label="載入製程檔"><p class="note">預設是示範規則，不是真實 PDK。實際使用請換成你的製程數值。</p></details>
</section>
<section><h2>2. Plan</h2>
<label for="note">給 AI 的指示（選填）</label><textarea id="note" style="min-height:56px" placeholder="例：輸入對放中間、VDD 線寬 2um"></textarea>
<button id="b_ai">請 AI 開 plan</button><button id="b_opt">AI 看結果再改進</button><button id="b_rule">用內建規則</button><button id="b_prompt">複製提示詞</button>
<p class="note">兩個 AI 按鈕會把電路內容送到 Anthropic API；不能外傳的電路請用內建規則，或把提示詞貼給公司內部的模型。</p>
<label for="plan">plan.json（可修改、貼上或載入；空白＝內建規則）</label><textarea id="plan" spellcheck="false" style="min-height:240px"></textarea>
<input type="file" id="planf" aria-label="載入 plan">
<p class="note">換成實際 CDL 後可沿用同一份 plan，尺寸或元件不同的地方會自動調整並列出。</p>
<button id="b_run" class="go">產生 layout</button><button id="b_save">儲存 plan</button><div id="msg" role="status"></div></section>
</div><div>
<section><h2>3. 結果</h2><div id="rep"></div><div id="layers"></div><div id="view"><p class="empty">按「產生 layout」，版圖會顯示在這裡。</p></div></section>
</div></main>
<script>
const $=i=>document.getElementById(i);let base={};
const NUM=['max_finger_w','max_row_width'];
function settings(){const s={...base,lib:$('s_lib').value.trim(),cell:$('s_cell').value.trim(),w_is_total:$('s_w_is_total').checked,net_width:{}};
 for(const k of NUM)s[k]=Number($('s_'+k).value);
 for(const p of $('nets').value.split(/[,，]/).filter(x=>x.trim())){const i=p.lastIndexOf('=');if(i<1)throw Error('線寬格式應為 net=um：'+p);s.net_width[p.slice(0,i).trim()]=Number(p.slice(i+1))}
 return JSON.stringify(s)}
function say(t,bad){$('msg').textContent=t;$('msg').className=bad?'bad':''}
async function call(path,extra={}){const bs=document.querySelectorAll('button');bs.forEach(b=>b.disabled=true);
 try{const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cdl:$('cdl').value,tech:$('tech').value,settings:settings(),top:$('top').value.trim(),note:$('note').value,...extra})});
  const j=await r.json();if(!r.ok)throw Error(j.error);return j}
 catch(e){say(e.message==='Failed to fetch'?'連不到本機服務，請確認終端機裡的程式還在執行':e.message,true);return null}
 finally{bs.forEach(b=>b.disabled=false)}}
async function plan(ai){say(ai?'AI 規劃中，通常需要數十秒…':'規劃中…');const j=await call('/api/plan',{ai});if(j){$('plan').value=JSON.stringify(j.plan,null,2);say(j.plan.summary+(j.plan.warnings.length?'\\n注意：'+j.plan.warnings.join('\\n注意：'):''))}}
$('b_ai').onclick=()=>plan(true);$('b_rule').onclick=()=>plan(false);
$('b_opt').onclick=async()=>{say('AI 正在看版圖結果並改進，可能需要幾分鐘…');const j=await call('/api/optimize',{plan:$('plan').value});if(!j)return;$('plan').value=JSON.stringify(j.plan,null,2);
 say(j.rounds.map(r=>`第 ${r.round} 版：${r.area_um2} um²，繞線 ${r.wire_um} um，${r.clean?'通過':'未通過'} — ${r.summary}`).join('\\n'));};
$('b_save').onclick=()=>{const a=el('a'),u=URL.createObjectURL(new Blob([$('plan').value]));a.href=u;a.download='plan.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
$('b_prompt').onclick=async()=>{const j=await call('/api/prompt');if(!j)return;try{await navigator.clipboard.writeText(j.prompt);say('提示詞已複製，把 AI 回覆的 JSON 貼到下方 plan.json')}catch{$('plan').value=j.prompt;say('無法存取剪貼簿，提示詞已放在下方欄位，請自行複製')}};
function el(t,txt,c){const e=document.createElement(t);if(txt!=null)e.textContent=txt;if(c)e.className=c;return e}
let urls=[];
$('b_run').onclick=async()=>{say('擺放、接線、驗證中…');const j=await call('/api/run',{plan:$('plan').value});if(!j)return;say('完成');
 const r=j.report,s=r.stats,box=$('rep');box.replaceChildren();
 box.append(el('p',`${r.cell}：${s.width_um} × ${s.height_um} um，${s.devices} 顆元件、${s.fingers} fingers，${s.nets_routed} 條 net 全部接線`));
 if(r.verify){const v=r.verify,p=el('p');p.append(el('span','DRC '+(v.drc_clean?'通過':'違規 '+JSON.stringify(v.drc_violations)),v.drc_clean?'ok':'no'),'　',el('span','LVS '+(v.lvs_match?'一致':'不一致 '+v.lvs_messages.join('；')),v.lvs_match?'ok':'no'));box.append(p,el('p','以製程檔的規則自我檢查，投片前仍須跑正式的 DRC / LVS deck。','note'))}
 if(r.plan_changes.length){box.append(el('p','plan 已依實際 CDL 調整：'));const u=el('ul');r.plan_changes.forEach(w=>u.append(el('li',w)));box.append(u)}
 $('plan').value=JSON.stringify(r.plan,null,2);
 if(r.warnings.length){const u=el('ul',null,'warn');r.warnings.forEach(w=>u.append(el('li',w)));box.append(u)}
 urls.forEach(URL.revokeObjectURL);urls=[];
 for(const[n,b]of Object.entries(j.files)){const a=el('a','下載 '+n,'dl');const u=URL.createObjectURL(new Blob([Uint8Array.from(atob(b),c=>c.charCodeAt(0))]));urls.push(u);a.href=u;a.download=n;box.append(a)}
 box.append(el('p',`在 Laker 的 Tcl 訊息列執行： source ${r.cell}.tcl`,'note'));
 const d=new DOMParser().parseFromString(j.svg,'image/svg+xml').documentElement;$('view').replaceChildren(document.importNode(d,true));
 const L=$('layers');L.replaceChildren();$('view').querySelectorAll('g[data-layer]').forEach(g=>{const l=el('label'),c=el('input');c.type='checkbox';c.checked=true;c.onchange=()=>g.style.display=c.checked?'':'none';l.append(c,' '+g.dataset.layer);L.append(l)})};
function file(i,t){$(i).onchange=async e=>{if(e.target.files[0])$(t).value=await e.target.files[0].text()}}
file('cdlf','cdl');file('techf','tech');file('planf','plan');
fetch('/api/example').then(r=>r.json()).then(j=>{for(const k in j.cdl)$('ex').append(new Option(k==='INV'?'INV 反相器 DEMO':k,k));$('ex').onchange=()=>{$('cdl').value=j.cdl[$('ex').value];$('plan').value='';$('s_cell').value='';$('top').value=''};$('ex').onchange();$('tech').value=j.tech;base=JSON.parse(j.settings);
 base.cell='';for(const k of['lib',...NUM])$('s_'+k).value=base[k];$('s_w_is_total').checked=base.w_is_total;$('nets').value='VDD=1, VSS=1'});
</script></body></html>
"""

RESOURCES["tech/demo180.json"] = """\
{
  "_comment": "示範用的通用 0.18um 風格規則，不是任何晶圓廠的 PDK。實際使用請複製一份，照你的 PDK 填 layer 名稱、GDS 編號與 design rule。長度單位 um，面積 um2。",
  "name": "demo180",
  "grid": 0.005,
  "models": {"nch": "nmos", "pch": "pmos", "nmos": "nmos", "pmos": "pmos"},
  "layers": {
    "nwell":   {"name": "NWELL", "purpose": "drawing", "gds": [1, 0]},
    "diff":    {"name": "DIFF",  "purpose": "drawing", "gds": [2, 0]},
    "poly":    {"name": "POLY1", "purpose": "drawing", "gds": [3, 0]},
    "nplus":   {"name": "NIMP",  "purpose": "drawing", "gds": [4, 0]},
    "pplus":   {"name": "PIMP",  "purpose": "drawing", "gds": [5, 0]},
    "contact": {"name": "CONT",  "purpose": "drawing", "gds": [6, 0]},
    "m1":      {"name": "MET1",  "purpose": "drawing", "gds": [7, 0]},
    "via1":    {"name": "VIA12", "purpose": "drawing", "gds": [8, 0]},
    "m2":      {"name": "MET2",  "purpose": "drawing", "gds": [9, 0]},
    "via2":    {"name": "VIA23", "purpose": "drawing", "gds": [10, 0]},
    "m3":      {"name": "MET3",  "purpose": "drawing", "gds": [11, 0]},
    "m2_label": {"name": "MET2", "purpose": "text", "gds": [9, 10]},
    "m3_label": {"name": "MET3", "purpose": "text", "gds": [11, 10]}
  },
  "rules": {
    "diff_width": 0.22, "diff_space": 0.28, "diff_enc_cont": 0.10, "diff_min_area": 0.20,
    "poly_width": 0.18, "poly_space": 0.25, "poly_ext_gate": 0.22, "poly_diff_space": 0.10, "poly_enc_cont": 0.10,
    "cont_size": 0.22, "cont_space": 0.25, "cont_gate_space": 0.16, "poly_cont_diff_space": 0.20,
    "nwell_enc_diff": 0.43, "nwell_diff_space": 0.43, "nwell_space": 1.40,
    "implant_enc_diff": 0.18, "implant_width": 0.44, "implant_space": 0.44,
    "m1_width": 0.23, "m1_space": 0.23, "m1_enc_cont": 0.06, "m1_enc_via1": 0.06, "m1_min_area": 0.20,
    "via1_size": 0.26, "via1_space": 0.26, "m2_enc_via1": 0.06,
    "m2_width": 0.28, "m2_space": 0.28, "m2_min_area": 0.20, "m2_enc_via2": 0.06,
    "via2_size": 0.26, "via2_space": 0.26, "m3_enc_via2": 0.06,
    "m3_width": 0.28, "m3_space": 0.28, "m3_min_area": 0.20,
    "tap_max_distance": 20.0
  }
}
"""

RESOURCES["examples/settings.json"] = """\
{
  "lib": "MYLIB",
  "cell": "ota_auto",
  "create_lib": false,
  "tech_file": "",
  "attach_lib": "",
  "w_is_total": true,
  "max_finger_w": 5.0,
  "max_row_width": 40.0,
  "net_width": {"VDD": 1.0, "VSS": 1.0, "OUT": 0.6}
}
"""

RESOURCES["examples/inv.cdl"] = """\
* 反相器 DEMO
.SUBCKT INV A Y VDD VSS
*.PININFO A:I Y:O VDD:B VSS:B
MP Y A VDD VDD pch W=2u L=0.18u
MN Y A VSS VSS nch W=1u L=0.18u
.ENDS
"""

RESOURCES["examples/ota.cdl"] = """\
* 兩級式 OTA（PMOS 主動負載、NMOS 輸入對），示範用
.SUBCKT bias IREF VBN VSS
*.PININFO IREF:B VBN:O VSS:B
MB1 IREF IREF VSS VSS nch W=4u L=0.5u NF=2 M=1
MB2 VBN IREF VSS VSS nch W=4u L=0.5u NF=2 M=1
.ENDS

.SUBCKT ota VDD VSS INP INN OUT IREF
*.PININFO VDD:B VSS:B INP:I INN:I OUT:O IREF:B
XBIAS IREF TAIL VSS / bias
M1 N1 INP TAIL VSS nch W=8u L=0.35u NF=2
M2 N2 INN TAIL VSS nch W=8u L=0.35u NF=2
M3 N1 N1 VDD VDD pch W=12u L=0.5u NF=4
M4 N2 N1 VDD VDD pch W=12u L=0.5u NF=4
M5 OUT N2 VDD VDD pch W=24u L=0.35u
+ NF=8 $X=0 $Y=0
M6 OUT IREF VSS VSS nch W=16u L=0.5u NF=8
.ENDS
"""

RESOURCES["examples/logic.cdl"] = """\
* NAND2 + 反相器鏈，含 M 倍數、參數與 W 不同的元件
.PARAM wn=1u
.SUBCKT inv A Y VDD VSS wp=2u
MN Y A VSS VSS nch W=wn L=0.18u
MP Y A VDD VDD pch W=wp L=0.18u
.ENDS
.SUBCKT and2 A B Y VDD VSS
MN1 X A NM VSS nch W='wn*2' L=0.18u
MN2 NM B VSS VSS nch W='wn*2' L=0.18u
MP1 X A VDD VDD pch W=2u L=0.18u
MP2 X B VDD VDD pch W=2u L=0.18u
XI1 X Y1 VDD VSS inv
XI2 Y1 Y2 VDD VSS / inv wp=3u
XI3 Y2 Y VDD VSS inv M=3
.ENDS
"""


class _Loader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name == "laker_autolayout" or name.startswith("laker_autolayout."):
            key = name.partition(".")[2] or "__init__"
            if key in SOURCES:
                return importlib.util.spec_from_loader(name, self, is_package=key == "__init__")
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        key = module.__name__.partition(".")[2] or "__init__"
        exec(compile(SOURCES[key], "<lal.py:%s>" % key, "exec"), module.__dict__)
        if key == "__init__":
            module.resource = lambda *parts: RESOURCES["/".join(parts)]


sys.meta_path.insert(0, _Loader())

if __name__ == "__main__":
    from laker_autolayout.__main__ import main
    sys.exit(main())

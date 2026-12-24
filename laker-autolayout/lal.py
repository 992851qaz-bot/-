#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""laker-autolayout 單檔版：AI 寫的擺法文字 + CDL + 製程參數 -> Laker 自動擺放與接線

  python3 lal.py                開啟網頁介面
  python3 lal.py demo           跑內建 INV，輸出到 inv_demo/
  python3 lal.py --help         其他指令

不連網、不內建 AI。選用套件：klayout（自動 DRC/LVS）。
此檔由 build_single.py 產生，請修改 laker_autolayout/ 後重新打包，不要直接改這裡。
"""
import importlib.abc
import importlib.util
import sys

SOURCES, RESOURCES = {}, {}

SOURCES["__init__"] = """\
\"\"\"擺法文字 + CDL + 製程參數 → 自動擺放與接線 → Laker Tcl / GDS。\"\"\"
__version__ = "0.3.0"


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
\"\"\"擺法文字：由語言模型（或人）寫、工程師貼進工具的擺放描述。

    ROW P : M3 M4 M4 M3 | M5*8        一行 ROW 是一列電晶體，由上到下、由左到右，和畫面相同
    ROW N : _ M1 M2 M2 M1 _ + M6*4    一個名稱 = 一根 finger
    NET VDD 1.0                       線寬 um
    PIN INP left 40%                  出 pin 的邊與沿該邊的位置
    ROW N : @25% M1*4 @75% M2*4       @ 之後的群組，中心放在該列寬度的比例位置
    BLOCK in x=30 y=40 w=40 h=20 : M1 M2 M2 M1 / M2 M1 M1 M2      平面圖比例（與 ROW 擇一）
    ASPECT 1:1                        希望的整體寬:高
    NOTE 說明文字

擺法只決定怎麼擺，不能改電路：每顆元件的總 W 固定，finger 寬 = 總 W / 出現次數。
\"\"\"
import math
import re
from collections import Counter, OrderedDict, namedtuple

from . import LayoutError

SIDES = ("top", "bottom", "left", "right", "any")
MAX_FINGERS = 50000
_SUPPLY = re.compile(r"^(a|d|p|io)?(vdd|vss|vcc|vee|gnd|pwr)[\\w!]*$", re.I)

Finger = namedtuple("Finger", "device d g s b model w l group dummy tap at block")
# tap: 群組前強制放 tap；at: 從這裡開始的區段中心位置（0~1，None = 接在前面後面）
Group = namedtuple("Group", "seq dummy tap at block")
Group.__new__.__defaults__ = (None, "")
# rows: [(名稱, [Group])]，由上到下；pins: {port: (邊, 比例或 None)}；aspect: 寬/高
Plan = namedtuple("Plan", "rows nets pins notes blocks aspect")
Plan.__new__.__defaults__ = ((), None)
# x, y: 左上角；w, h: 大小，全部 0~1；lines: [[Group]] 由上到下
Block = namedtuple("Block", "name x y w h lines")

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


def _spread(items):
    \"\"\"依比例均勻交錯：[(x, 個數)] → 序列。\"\"\"
    slots = [((2 * k + 1) / (2.0 * n), i, d) for i, (d, n) in enumerate(items) for k in range(n)]
    return [d for _, _, d in sorted(slots, key=lambda s: s[:2])]


def centroid(items):
    \"\"\"左右對稱排列；最多一個成員可以是奇數個。\"\"\"
    odd = [d for d, n in items if n % 2]
    half = _spread([(d, n // 2) for d, n in items if n // 2])
    return half + odd + half[::-1]


MATCHED = ("diff", "cross", "mirror", "twin")


def analyze(circuit):
    \"\"\"從連線關係認出電路結構。回傳 [(種類, [元件])]，每顆元件剛好出現一次。

    種類：diff 差動對、cross 交叉耦合對、mirror 電流鏡、twin 同尺寸同控制的對稱元件（預充電開關、電流源）、
    inv 反相器、single 單獨元件。MATCHED 裡的種類需要對稱擺放。
    \"\"\"
    out, used = [], set()
    devs = circuit.devices

    def take(kind, members):
        used.update(m.name for m in members)
        out.append((kind, members))
    for i, a in enumerate(devs):
        if a.name in used:
            continue
        same = [b for b in devs[i + 1:] if b.name not in used and b.model == a.model and b.l == a.l and b.b == a.b]
        pair = [b for b in same if b.w == a.w and b.s == a.s and b.g != a.g and b.d != a.d]
        cross = [b for b in same if b.w == a.w and a.g == b.d and b.g == a.d]     # source 可以不同（動態比較器）
        diff = [b for b in pair if not is_supply(a.s, circuit)]
        mirror = [a] + [b for b in same if b.g == a.g and b.s == a.s]
        if cross:
            take("cross", [a, cross[0]])
        elif diff:
            take("diff", [a, diff[0]])
        elif len(mirror) > 1 and any(m.d == m.g for m in mirror):
            take("mirror", mirror)
    for i, a in enumerate(devs):
        twin = [a] + [b for b in devs[i + 1:] if b.name not in used and (b.model, b.w, b.l, b.g, b.s, b.b) ==
                      (a.model, a.w, a.l, a.g, a.s, a.b) and b.d != a.d]
        if a.name not in used and len(twin) > 1:
            take("twin", twin)
    for a in devs:
        if a.name not in used:
            b = next((b for b in devs if b.name not in used and b.type != a.type and b.g == a.g and b.d == a.d
                      and is_supply(a.s, circuit) and is_supply(b.s, circuit)), None)
            take("inv" if b else "single", [a, b] if b else [a])
    return out


def match_counts(members, count, tech):
    \"\"\"匹配群組的 finger 數：每根 finger 同寬（電流鏡依比例），盡量全為偶數以便左右對稱。\"\"\"
    n = [count[m.name] for m in members]
    if len({m.w * k for m, k in zip(members, [1] * len(n))}) > 1 or len(set(n)) > 1:
        unit = 0
        for m in members:
            unit = math.gcd(unit, m.w)
        base = next((u for u in range(1, 200) if unit % u == 0 and all(_splittable(m, m.w // unit * u, tech) for m in members)
                     and unit // u <= max(m.w // k for m, k in zip(members, n))), None)
        if base:
            n = [m.w // unit * base for m in members]
    if any(v % 2 for v in n) and all(_splittable(m, 2 * v, tech) for m, v in zip(members, n)):
        n = [2 * v for v in n]
    return n


def heuristic(circuit, tech, cfg):
    \"\"\"沒有擺法文字時的起始擺法：匹配元件左右對稱，PMOS 在上、NMOS 在下，依寬度分列。\"\"\"
    count = {d.name: default_fingers(d, tech, cfg) for d in circuit.devices}
    lanes = OrderedDict()
    for d in sorted(circuit.devices, key=lambda d: d.type, reverse=True):       # pmos 在上、nmos 在下
        lanes.setdefault((d.type, d.b), []).append(d)
    found = analyze(circuit)
    rows = []
    for (typ, bulk), devs in lanes.items():
        groups = []
        for kind, members in found:
            if (members[0].type, members[0].b) == (typ, bulk) and kind in MATCHED:
                items = list(zip([m.name for m in members], match_counts(members, count, tech)))
                seq = centroid(items) if sum(v % 2 for _, v in items) <= 1 else _spread(items)
                groups.append(Group(seq, False, False))
        matched = {n for g in groups for n in g.seq}
        groups += [Group([d.name] * count[d.name], False, False) for d in devs if d.name not in matched]
        lim, row, width, chunks = cfg["max_row_width"] * 1000, [], 0, []
        byname = {d.name: d for d in devs}
        pitch = tech["cont_size"] + 2 * tech["cont_gate_space"]
        for g in groups:
            w = sum(byname[n].l + pitch for n in g.seq)
            if row and width + w > lim:
                chunks.append(row)
                row, width = [], 0
            row.append(g)
            width += w
        chunks.append(row)
        for c in chunks:
            rows.append(("%s%d" % (typ[0].upper(), sum(r[0][0] == typ[0].upper() for r in rows) + 1), c))
    return Plan(rows, {}, {}, [])


def dump(plan):
    \"\"\"Plan → 擺法文字。\"\"\"
    out = ["NOTE " + n for n in plan.notes]
    for name, groups in plan.rows:
        parts = []
        for i, g in enumerate(groups):
            if g.at is not None:
                parts.append("@%g%%" % round(g.at * 100, 1))
            elif i or g.tap:
                parts.append("+" if g.tap else "|")
            if g.dummy:
                parts.append("_")
            j = 0
            while j < len(g.seq):
                k = j
                while k < len(g.seq) and g.seq[k] == g.seq[j]:
                    k += 1
                parts.append(g.seq[j] + ("*%d" % (k - j) if k - j > 1 else ""))
                j = k
            if g.dummy:
                parts.append("_")
        out.append("ROW %s : %s" % (name, " ".join(parts)))
    out += ["NET %s %g" % kv for kv in plan.nets.items()]
    out += ["PIN %s %s%s" % (n, s, "" if a is None else " %g%%" % round(a * 100, 1)) for n, (s, a) in plan.pins.items()]
    if plan.aspect:
        out.append("ASPECT %g" % round(plan.aspect, 3))
    return "\\n".join(out) + "\\n"


_WIDE = {ord(a): b for a, b in zip("：｜＊（）＋＿，、×　＠％／＝", ":|*()+_,,* @%/=")}
_KEY = re.compile(r"^(ROW|BLOCK|ASPECT|NET|PIN|NOTE)\\b[ \\t]*:?(.*)$", re.I)


def _lines(text):
    \"\"\"從模型的回覆中取出擺法。有 ``` 區塊就用最後一個含 ROW / BLOCK 的；否則只看關鍵字開頭的行。
    回傳 [(行號, 內容)], 是否嚴格（區塊內不認得的行要報錯）。\"\"\"
    rows = list(enumerate(text.splitlines(), 1))
    blocks, cur = [], None
    for no, line in rows:
        if line.strip().startswith("```"):
            if cur is None:
                cur = []
            else:
                blocks.append(cur)
                cur = None
        elif cur is not None:
            cur.append((no, line))
    if cur is not None:                      # 複製時漏掉結尾的 ```
        blocks.append(cur)
    good = [b for b in blocks if any(re.match(r"\\W*(ROW|BLOCK)\\b", ln, re.I) for _, ln in b)]
    return (good[-1], True) if good else (rows, False)


def _ratio(text, what):
    \"\"\"'30%' / '30' / '0.3' → 0.3。\"\"\"
    m = re.match(r"^(\\d+\\.?\\d*|\\.\\d+)(%?)$", text.strip())
    v = float(m[1]) if m else -1.0
    if m and not (v <= 1 and "." in m[1] and not m[2]):
        v /= 100.0
    if not 0 <= v <= 1:
        raise LayoutError("%s 的比例要在 0%% ~ 100%% 之間：%s" % (what, text))
    return float(v)


def _block(body, names):
    \"\"\"BLOCK 名稱 x= y= w= h= : 內容；也接受四個數字，或 x=30-70 這種範圍。\"\"\"
    head, colon, rest = body.partition(":")
    words = head.replace(",", " ").split()
    usage = "BLOCK 的格式是  BLOCK 名稱 x=30 y=40 w=40 h=20 : 元件 …（百分比，x y 是左上角）"
    if not colon or len(words) < 2:
        raise LayoutError(usage)
    text = " ".join(words[1:])
    num = r"(?:\\d+\\.?\\d*|\\.\\d+)\\s*%?"
    pairs = re.findall(r"(?i)\\b([xywh])\\s*=\\s*(%s)(?:\\s*[-~]\\s*(%s))?" % (num, num), text)
    left = re.sub(r"(?i)\\b[xywh]\\s*=\\s*%s(?:\\s*[-~]\\s*%s)?" % (num, num), "", text).strip()
    raw = {}
    if pairs:
        if left or len({k.lower() for k, _, _ in pairs}) != len(pairs):
            raise LayoutError(usage)
        for k, a, b in pairs:
            raw[k.lower()] = (a, b)
    else:
        if not re.match(r"^%s(\\s+%s){3}$" % (num, num), text):
            raise LayoutError(usage)
        raw = {k: (v, "") for k, v in zip("xywh", re.findall(num, text))}
    # 全部不超過 1 且沒有 %：視為 0~1 的小數
    vals = [v for ab in raw.values() for v in ab if v]
    unit = 1.0 if all("%" not in v and float(v) <= 1 for v in vals) else 100.0
    get = {k: tuple(float(v.strip(" %")) / unit if v else None for v in ab) for k, ab in raw.items()}
    out = {}
    for pos, size in (("x", "w"), ("y", "h")):
        if pos not in get or (size in get and get[pos][1] is not None):
            raise LayoutError(usage)
        a, b = get[pos]
        s = b - a if b is not None else get.get(size, (None,))[0]
        if s is None:
            raise LayoutError(usage)
        if not (0 <= a <= 1 and s > 0 and a + s <= 1.005):
            raise LayoutError("區塊 %s 的 %s 超出 0%% ~ 100%% 或大小不正確"
                              % (words[0], pos))
        out[pos], out[size] = a, s
    lines = []
    for part in re.split(r"\\s/\\s|\\s/$|^/\\s", rest + " "):      # 元件名稱本身可含 /，所以要有空白
        gs = _sequence(part, names, str.lower)
        if any(g.at is not None for g in gs):
            raise LayoutError("BLOCK 裡不能再用 @")
        if gs:
            lines.append(gs)
    if not lines:
        raise LayoutError("區塊 %s 沒有元件" % words[0])
    return Block(words[0], out["x"], out["y"], out["w"], out["h"], lines)


def _sequence(body, names, fold):
    \"\"\"ROW 的內容 → [Group]。names: 已知元件名稱（用來分辨名稱裡的特殊字元）。\"\"\"
    body = re.sub(r"@\\s*=?\\s*(\\d+\\.?\\d*|\\.\\d+)\\s*(%?)", r" @\\1\\2 ", body)
    body = re.sub(r"\\s*\\*\\s*(?=\\d+(?:[\\s|)(+,]|$))", "*", body.replace(",", " "))
    toks = []
    for word in body.split():
        base = re.sub(r"\\*\\d+$", "", word)
        if fold(base) in names:
            toks.append(word)
        else:
            for t in re.split(r"([|()])", word):
                sub = [x for x in re.split(r"(\\+)", t) if x]
                known = all(x == "+" or fold(re.sub(r"\\*\\d+$", "", x)) in names for x in sub)
                toks += sub if known else [t]             # 名稱本身可能含 +，認得才拆
    stack, last = [[]], None                 # last: 剛關閉的括號長度，後面可接 *n
    for t in toks:
        m = re.match(r"^\\*(\\d+)$", t)
        if t == "(":
            stack.append([])
            last = None
        elif t[0] == "@":
            if len(stack) > 1:
                raise LayoutError("@ 位置不能寫在括號裡")
            stack[-1].append(_ratio(t[1:], "@"))
            last = None
        elif t == ")":
            if len(stack) == 1:
                raise LayoutError("多了一個 )")
            seg = stack.pop()
            stack[-1] += seg
            last = len(seg)
        elif m:
            if not last:
                raise LayoutError("'%s' 前面要是元件名稱或 )" % t)
            n = int(m[1])
            if n < 1 or n * last > MAX_FINGERS:
                raise LayoutError("重複次數 *%d 不合理" % n)
            stack[-1] += stack[-1][-last:] * (n - 1)
            last = None
        else:
            m = None if t in ("|", "+", "_") else re.match(r"^(.*)\\*(\\d+)$", t)
            name, n = (m[1], int(m[2])) if m else (t, 1)
            if not name or n < 1 or n > MAX_FINGERS:
                raise LayoutError("看不懂 '%s'" % t)
            stack[-1] += [name] * n
            last = None
        if len(stack[-1]) > MAX_FINGERS:
            raise LayoutError("finger 總數超過 %d" % MAX_FINGERS)
    if len(stack) > 1:
        raise LayoutError("少了一個 )")
    groups, seq, dummy, tap, at = [], [], False, False, None
    for t in stack[0] + ["|"]:
        if t in ("|", "+") or isinstance(t, float):
            if seq:
                groups.append(Group(seq, dummy, tap, at))
                seq, dummy, tap, at = [], False, False, None
            tap = tap or t == "+"
            at = t if isinstance(t, float) else at
        elif t == "_":
            dummy = True
        else:
            seq.append(t)
    return groups


def parse(text, circuit):
    \"\"\"擺法文字 → Plan。所有錯誤一次列出，方便整段貼回給模型修正。\"\"\"
    if not text.strip():
        raise LayoutError("擺法文字是空的")
    lines, strict = _lines(text)
    names = {d.name.lower() for d in circuit.devices}
    rows, nets, pins, notes, errors = [], OrderedDict(), OrderedDict(), [], []
    blocks, aspect = [], None
    for no, raw in lines:
        line = raw.translate(_WIDE).strip()
        line = re.sub(r"^(?:[-*•]\\s+)", "", line).strip("`").strip()
        if not line or line.startswith("#"):
            continue
        m = _KEY.match(line)
        if not m:
            if strict:
                errors.append("第 %d 行：看不懂「%s」，每行要用 ROW / NET / PIN / NOTE 開頭" % (no, raw.strip()[:60]))
            continue
        key, body = m[1].upper(), m[2].strip()
        if key == "NOTE":
            notes.append(re.sub(r"(?i)^.*?NOTE\\s*[:：]?\\s*", "", raw.strip(), count=1))
            continue
        body = re.split(r"\\s#", " " + body)[0].strip()
        try:
            if key == "ROW":
                a, colon, b = body.partition(":")
                if not colon or not a.strip():      # 允許省略名稱：ROW: M1 M2
                    if re.match(r"(?i)ROW\\s*:", line):
                        a, b = "R%d" % (len(rows) + 1), body
                    else:
                        raise LayoutError("ROW 的格式是  ROW 名稱 : 元件 元件 …")
                groups = _sequence(b, names, str.lower)
                if not groups:
                    raise LayoutError("這一列沒有元件")
                rows.append((a.strip(), groups))
            elif key == "BLOCK":
                b = _block(body, names)
                if any(b.name == o.name for o in blocks):
                    raise LayoutError("區塊名稱 %s 重複" % b.name)
                blocks.append(b)
            elif key == "ASPECT":
                m = re.match(r"^=?\\s*(\\d+\\.?\\d*)(?:\\s*[:/xX]\\s*(\\d+\\.?\\d*))?$", body)
                v = float(m[1]) / float(m[2] or 1) if m and float(m[2] or 1) else 0
                if not 0.05 <= v <= 20:
                    raise LayoutError("ASPECT 的格式是  ASPECT 寬:高，例如 1:1")
                aspect = v
            elif key == "NET":
                m = re.match(r"^(\\S+?)[\\s:=]+([\\d.]+)\\s*(?:um|u|µm)?$", body, re.I)
                if not m or not re.match(r"^(\\d+\\.?\\d*|\\.\\d+)$", m[2]) or float(m[2]) <= 0:
                    raise LayoutError("NET 的格式是  NET 名稱 線寬um")
                nets[m[1]] = float(m[2])
            else:
                m = re.match(r"^(\\S+?)[\\s:=]+([a-zA-Z]+)(?:[\\s@=]+([\\d.]+\\s*%?))?$", body)
                if not m or m[2].lower() not in SIDES:
                    raise LayoutError("PIN 的格式是  PIN 名稱 top|bottom|left|right [位置%]")
                pins[m[1]] = (m[2].lower(), _ratio(m[3], "PIN") if m[3] else None)
        except LayoutError as e:
            errors.append("第 %d 行：%s" % (no, e))
    if not rows and not blocks and not errors:
        errors.append("找不到任何 ROW 或 BLOCK 行")
    if rows and blocks:
        errors.append("ROW 與 BLOCK 請擇一使用（要在 ROW 裡指定位置請用 @30%）")
    if sum(len(g.seq) for gs in [r[1] for r in rows] + [ln for b in blocks for ln in b.lines] for g in gs) > MAX_FINGERS:
        errors.append("finger 總數超過 %d" % MAX_FINGERS)
    if errors:
        raise LayoutError("\\n".join(errors))
    return Plan(rows, nets, pins, notes, tuple(blocks), aspect)


def _fold(groups, k):
    \"\"\"把一行 finger 依序折成 k 行，保留群組界線與標記。\"\"\"
    flat = [(gi, n) for gi, g in enumerate(groups) for n in g.seq]
    size = -(-len(flat) // k)
    out = []
    for i in range(0, len(flat), size):
        part = OrderedDict()
        for gi, n in flat[i:i + size]:
            part.setdefault(gi, []).append(n)
        out.append([groups[gi]._replace(seq=seq) for gi, seq in part.items()])
    return out


def floorplan(plan, circuit, tech, cfg):
    \"\"\"BLOCK 平面圖 → ROW。回傳 (rows, 說明)。

    沒有用 / 分行的區塊，依要求的寬高比自動決定折成幾行；高度相近、左右不重疊、
    同 type 同 bulk 的行併成同一列，並用 at 記住水平位置。
    \"\"\"
    low = {d.name.lower(): d for d in circuit.devices}
    count = Counter(n.lower() for b in plan.blocks for ln in b.lines for g in ln for n in g.seq)
    pitch = tech["cont_size"] + 2 * tech["cont_gate_space"]
    items, notes = [], []
    for order, b in enumerate(plan.blocks):
        lines = b.lines
        known = [low[n.lower()] for ln in lines for g in ln for n in g.seq if n.lower() in low]
        if len(lines) == 1 and len(known) > 1 and len({(d.type, d.b) for d in known}) == 1:
            n = len(known)
            width = sum(d.l + pitch for d in known) / 1000.0
            tall = max(d.w / count[d.name.lower()] for d in known) / 1000.0 + 5.0       # 加上通道的概略高度
            goal = b.w / b.h * (plan.aspect or 1.0)
            k = min((k for k in range(1, n + 1) if n % k == 0),
                    key=lambda k: abs(math.log(width / k / (k * tall) / goal)))
            if k > 1:
                lines = _fold(lines[0], k)
                notes.append("區塊 %s 依比例折成 %d 行" % (b.name, k))
        split = []
        for ln in lines:                         # 一行內混用 type/bulk 時先拆開，PMOS 在上
            lanes = OrderedDict()
            for g in ln:
                for kind in OrderedDict.fromkeys((low[n.lower()].type, low[n.lower()].b) if n.lower() in low else None
                                                 for n in g.seq):
                    seq = [n for n in g.seq if ((low[n.lower()].type, low[n.lower()].b) if n.lower() in low else None) == kind]
                    lanes.setdefault(kind, []).append(g._replace(seq=seq))
            split += sorted(lanes.items(), key=lambda kv: (kv[0] or ("z",))[0], reverse=True)
        for i, (kind, gs) in enumerate(split):
            step = b.h / len(split)
            items.append((b.y + step * (i + 0.5), step, order, b, kind, gs))
    rows = []                                    # [y, 半高, kind, [(區塊, groups)]]
    for yc, step, order, b, kind, gs in sorted(items, key=lambda i: i[:3]):
        for r in rows:
            near = abs(r[0] - yc) <= 0.5 * min(r[1], step) + 1e-9
            free = all(o.name != b.name and (o.x + o.w <= b.x + 0.2 * min(o.w, b.w) or b.x + b.w <= o.x + 0.2 * min(o.w, b.w))
                       for o, _ in r[3])
            if near and free and r[2] == kind:
                r[3].append((b, gs))
                break
        else:
            rows.append([yc, step, kind, [(b, gs)]])
    out = []
    for i, r in enumerate(sorted(rows, key=lambda r: r[0])):
        groups = []
        for b, gs in sorted(r[3], key=lambda v: v[0].x):
            groups += [g._replace(at=min(1.0, b.x + b.w / 2) if j == 0 else None, block=b.name) for j, g in enumerate(gs)]
        out.append(("R%d" % (i + 1), groups))
    return out, notes


def _refit(rows, name, have, want):
    \"\"\"把某元件的 finger 數從 have 改成 want，盡量維持左右對稱：由外側輪流增減。\"\"\"
    pos = [(r, g, i) for r, (_, gs) in enumerate(rows) for g, grp in enumerate(gs)
           for i, n in enumerate(grp.seq) if n == name]
    order = []
    a, b = 0, len(pos) - 1
    while a <= b:
        order += [pos[b]] if a == b else [pos[b], pos[a]]
        a, b = a + 1, b - 1
    change = Counter()
    for k in range(abs(want - have)):
        change[order[k % len(order)]] += 1 if want > have else -1
    out = []
    for r, (rn, gs) in enumerate(rows):
        gs2 = []
        for g, grp in enumerate(gs):
            seq = []
            for i, n in enumerate(grp.seq):
                seq += [n] * (1 + change.get((r, g, i), 0))
            if seq:
                gs2.append(grp._replace(seq=seq))
        if gs2:
            out.append((rn, gs2))
    return out


def adapt(plan, circuit, tech, cfg, strict=False):
    \"\"\"把擺法套用到實際 CDL。回傳 (新 Plan, 調整說明)。

    strict=True 時任何對不上的地方都報錯（一次列完）；否則保留意圖、只修對不上的部分並逐項說明。
    \"\"\"
    devs = {d.name: d for d in circuit.devices}
    low = {}
    for n in devs:
        low.setdefault(n.lower(), []).append(n)

    def dev(n):
        c = low.get(n.lower(), [])
        return n if n in devs else c[0] if len(c) == 1 else None
    notes, gone, rows = [], [], []
    info = []                                    # 不算錯誤的說明
    if plan.blocks:
        source, info = floorplan(plan, circuit, tech, cfg)
    else:
        source = plan.rows
    for rn, groups in source:
        lanes = OrderedDict()
        carry = None                             # 有 @ 的群組整個被略過時，位置留給下一組
        for g in groups:
            parts = OrderedDict()
            if g.at is None and carry is not None:
                g = g._replace(at=carry)
            carry = None if any(dev(n) for n in g.seq) else g.at
            for n in g.seq:
                k = dev(n)
                if k is None:
                    if n not in gone:
                        gone.append(n)
                else:
                    parts.setdefault((devs[k].type, devs[k].b), []).append(k)
            for kind, seq in parts.items():
                lanes.setdefault(kind, []).append(g._replace(seq=seq))
        if len(lanes) > 1:
            notes.append("ROW %s 混用了不同的 type 或 bulk（%s），%s"
                         % (rn, "、".join("%s/%s" % k for k in lanes), "請拆成不同列" if strict else "已拆成 %d 列" % len(lanes)))
        for i, gs in enumerate(lanes.values()):
            rows.append((rn + ("_%d" % (i + 1) if i else ""), gs))
    if gone:
        notes.append("CDL 沒有這些元件%s：%s" % ("" if strict else "，已略過", ", ".join(gone)))
    if not rows:
        raise LayoutError("擺法裡的元件名稱和 CDL 完全對不上，請確認是不是拿錯擺法或 top cell。CDL 的元件：%s"
                          % ", ".join(list(devs)[:30]))
    count = Counter(n for _, gs in rows for g in gs for n in g.seq)
    for n in sorted(count, key=list(devs).index):
        d, have = devs[n], count[n]
        if _splittable(d, have, tech):
            continue
        ok = [k for k in range(1, max(have * 2, d.nf * 2) + 1) if _splittable(d, k, tech)]
        why = "%s 出現 %d 次，但總 W=%gum 無法平均拆成 %d 根（每根要在 %gum 格點上且至少 %gum）" % (
            n, have, d.w / 1000.0, have, tech.grid / 1000.0, min_w(tech) / 1000.0)
        if not ok:
            raise LayoutError("%s 的 W=%gum 太小或不在格點上，無法放置" % (n, d.w / 1000.0))
        if strict:
            notes.append(why + "；可用的次數：%s" % ", ".join(map(str, ok[:12])))
        else:
            want = min(ok, key=lambda k: (abs(k - have), (k - have) % 2, k))
            rows = _refit(rows, n, have, want)
            notes.append(why + "，已改為 %d 根" % want)
    new = [d for d in circuit.devices if d.name not in count]
    if new:
        notes.append("擺法沒有提到這些元件%s：%s" % ("" if strict else "，已用內建規則補在下方", ", ".join(d.name for d in new)))
        rows += [("new_" + r, gs) for r, gs in heuristic(circuit._replace(devices=new), tech, cfg).rows]

    def pick(given, valid, what):
        table, out = {n.lower(): n for n in valid}, OrderedDict()
        for n, v in given.items():
            if n.lower() in table:
                out[table[n.lower()]] = v
            else:
                notes.append("CDL 沒有 %s %s%s" % (what, n, "" if strict else "，已略過"))
        return out
    nets = pick(plan.nets, [v for d in circuit.devices for v in (d.d, d.g, d.s, d.b)] + list(circuit.ports), "net")
    pins = pick(plan.pins, circuit.ports, "port")
    if strict and notes:
        raise LayoutError("\\n".join(notes))
    return Plan(rows, nets, pins, plan.notes, (), plan.aspect), info + notes


def resolve(plan, circuit, tech, cfg):
    \"\"\"adapt() 之後的 Plan → 引擎輸入 (rows 由下到上, 線寬 nm, pins, warnings)。\"\"\"
    devs = {d.name: d for d in circuit.devices}
    sub = {d.b for d in circuit.devices if d.type == "nmos"}
    if len(sub) > 1:
        raise LayoutError("NMOS 的 bulk 不只一個（%s），需要 deep N-well，目前不支援" % ", ".join(sorted(sub)))
    for d in circuit.devices:
        if d.l % tech.grid or d.l < tech["poly_width"]:
            raise LayoutError("%s 的 L=%gum 小於 poly 最小寬度或不在格點上" % (d.name, d.l / 1000.0))
    warnings, widths = [], dict(plan.nets)
    nets = {n.lower(): n for d in circuit.devices for n in (d.d, d.g, d.s, d.b)}
    for n, w in cfg["net_width"].items():       # 使用者設定優先
        if n.lower() in nets:
            widths[nets[n.lower()]] = w
        else:
            warnings.append("設定 net_width 的 %s 不在電路裡，已忽略" % n)
    g = tech.grid
    widths = {n: -(-int(round(w * 1000)) // g) * g for n, w in widths.items()}
    count = Counter(n for _, gs in plan.rows for grp in gs for n in grp.seq)
    missing = [n for n in devs if n not in count]
    if missing:
        raise LayoutError("擺法漏掉元件：%s" % ", ".join(missing))
    for n, k in count.items():
        if devs[n].w / k > cfg["max_finger_w"] * 1000 + 1e-6:
            warnings.append("%s 每根 finger W=%gum，超過設定的 %gum" % (n, devs[n].w / 1000.0 / k, cfg["max_finger_w"]))
    rows = []
    for ri, (name, groups) in enumerate(plan.rows):
        out = []
        for gi, grp in enumerate(groups):
            for i, n in enumerate(grp.seq):
                d = devs[n]
                out.append(Finger(n, d.d, d.g, d.s, d.b, d.model, d.w // count[n], d.l, (ri, gi), grp.dummy,
                                  grp.tap and i == 0, grp.at if i == 0 else None, grp.block))
        rows.append((name, devs[out[0].device].type, out))
    return rows[::-1], widths, dict(plan.pins), warnings
"""

SOURCES["prompt"] = """\
\"\"\"產生給語言模型的提示詞。本工具不連網、不呼叫任何模型：
使用者自己複製提示詞、貼給想用的模型，再把回覆貼回來。\"\"\"
from .plan import default_fingers, dump, min_w

RULES = \"\"\"你是資深的類比／客製 IC layout 工程師。請為下面的電路決定擺放方式，用「擺法文字」輸出。
工具會照你的文字擺放每一根 finger，並自動完成接線、well、tap、contact，你不需要給座標。

【格式】
ROW 名稱 : 元件 元件 元件 ...
  - 一行 ROW 是一列電晶體。第一行在畫面最上面，往下排；列內由左到右，各列自動水平置中。
  - 寫一次元件名稱 = 放一根 finger。M1*4 = 連續 4 根；(M1 M2 M2 M1)*2 = 整段重複。
  - |  分隔不相關的群組（工具只會在群組交界或單一元件內部自動補 tap，不會切開匹配群組）
  - +  分隔群組，並在此處強制放一條 tap
  - _  寫在群組頭尾，表示群組兩端加 dummy poly，例： _ M1 M2 M2 M1 _
NET 名稱 線寬um        指定電源、大電流或重要 net 的線寬，其他不用寫
PIN 名稱 left|right|top|bottom [位置%]    指定 port 從哪一邊、沿該邊幾 % 處出（由左或由上算起），不寫就放在最近的位置
NOTE 說明              你的考量，以及需要設計者確認的事

【用比例規劃位置】
如果你已經有整體版面的構想，可以直接用百分比描述，工具會盡量照做並回報實際位置：
ASPECT 寬:高           希望的整體長寬比
ROW 名稱 : @25% M1*4 @75% M2*4
  - @ 之後的群組，中心放在整體寬度的該比例位置（由左到右遞增），中間自動留空並補 tap
BLOCK 名稱 x=30 y=40 w=40 h=20 : M1 M2 M2 M1 / M2 M1 M1 M2
  - 平面圖寫法，用來取代 ROW（兩者擇一）。x y 是左上角，w h 是大小，都是佔整體的百分比，左上角為 (0,0)
  - 用「 / 」（前後空白）分行，由上到下；不分行時工具依區塊比例自動折行
  - 高度相同、左右並排、同 type 同 bulk 的區塊會併成同一列；NMOS 與 PMOS 一定在不同列
  - 元件實際大小是固定的，所以比例代表相對位置與形狀，不會把元件放大縮小

【規則】
1. 每顆元件都要出現，名稱照抄。同一列只能放相同 type 且相同 bulk 的元件。
2. 元件的總 W 固定，每根 finger 的 W = 總 W / 出現總次數（跨列一起算）。
   結果必須落在格點上，而且不小於最小 finger W。可以自由決定次數，不必照原本的 nf。
3. 同一顆元件可以分散在多列，用來做 2D 同心排列，例如上列 M1 M2 M2 M1、下列 M2 M1 M1 M2。
4. 相鄰 finger 若 W 相同、且有共同的 source 或 drain net，會自動共用擴散區；左右方向由工具決定。
   沒有共同 net 就會斷開，既佔面積也破壞匹配，排順序時要考慮。
5. 每列上方走 source/drain/bulk，下方走 gate；不同列的同一條 net 用直向金屬連接，會連的列盡量相鄰。

【優先順序】
差動對、電流鏡、交叉耦合對的匹配與對稱 → 敏感或高速 net 要短 → 各列寬度接近、整體緊湊接近方形。

【範例】
```
NOTE 輸入對 2D 同心排列，尾電流源放在正下方縮短 TAIL
ROW P1 : M3 M4 M4 M3 M3 M4 M4 M3
ROW N1 : _ M1 M2 M2 M1 _
ROW N2 : _ M2 M1 M1 M2 _
ROW N3 : MT*4 + MB*2
NET VDD 1.0
PIN INP left
PIN INN left
```
同一個電路改用平面圖比例：
```
ASPECT 1:1
BLOCK load  x=20 y=0  w=60 h=25 : M3 M4 M4 M3 M3 M4 M4 M3
BLOCK input x=30 y=30 w=40 h=40 : _ M1 M2 M2 M1 _ / _ M2 M1 M1 M2 _
BLOCK tail  x=5  y=75 w=40 h=25 : MT*4
BLOCK bias  x=65 y=75 w=30 h=25 : MB*2
PIN INP left 45%
PIN INN left 55%
```
\"\"\"

TAIL = "\\n請先想清楚再回答，最後只輸出一個 ``` 區塊，裡面是完整的擺法文字。\\n"


def describe(circuit, tech, cfg):
    out = ["【電路】%s" % circuit.name, "port：%s" % " ".join(circuit.ports),
           "元件（D G S B，總 W / L 單位 um，建議 finger 數）："]
    for d in circuit.devices:
        out.append("  %s  %s  D=%s G=%s S=%s B=%s  W=%g L=%g  %d 根"
                   % (d.name, d.type + ("" if d.model.lower() == d.type else "(%s)" % d.model),
                      d.d, d.g, d.s, d.b, d.w / 1000.0, d.l / 1000.0, default_fingers(d, tech, cfg)))
    out.append("限制：格點 %gum，finger W 最小 %gum、建議最大 %gum，每列寬度建議不超過 %gum"
               % (tech.grid / 1000.0, min_w(tech) / 1000.0, cfg["max_finger_w"], cfg["max_row_width"]))
    if cfg["net_width"]:
        out.append("使用者已指定線寬（優先於你的 NET）：%s" % ", ".join("%s=%g" % kv for kv in cfg["net_width"].items()))
    return "\\n".join(out) + "\\n"


def first(circuit, tech, cfg, note=""):
    return RULES + "\\n" + describe(circuit, tech, cfg) + ("\\n【設計者的要求】\\n%s\\n" % note.strip() if note.strip() else "") + TAIL


def fix(circuit, tech, cfg, text, error, note=""):
    return (first(circuit, tech, cfg, note)[:-len(TAIL)]
            + "\\n【上一版擺法】\\n```\\n%s\\n```\\n\\n【工具回報的錯誤】\\n%s\\n\\n請修正這些錯誤，其他部分盡量保留。" % (text.strip(), error)
            + TAIL)


def improve(circuit, tech, cfg, plan, report, note=""):
    s, v = report["stats"], report["verify"]
    lines = ["尺寸 %g x %g um，面積 %g um2" % (s["width_um"], s["height_um"], s["area_um2"]),
             "各列寬度（由上到下）：%s" % ", ".join("%s=%g" % kv for kv in reversed(list(s["row_widths_um"].items()))),
             "擴散區斷開 %d 處；M2 總長 %g um，M3 總長 %g um" % (s["diffusion_breaks"], s["m2_length_um"], s["m3_length_um"]),
             "各 net 金屬長度 um：%s" % ", ".join("%s=%g" % kv for kv in
                                              sorted(s["net_length_um"].items(), key=lambda kv: -kv[1])[:40])]
    if plan.aspect:
        lines.append("寬:高 要求 %.2f，實際 %.2f" % (plan.aspect, s["width_um"] / s["height_um"]))
    for b in report["floorplan"]:
        lines.append("區塊 %s（x y w h %%，實際只算電晶體、不含接線通道）要求 %s，實際 %s，中心偏差 %s" % (
            b["block"], " ".join("%g" % x for x in b["want"]), " ".join("%g" % x for x in b["got"]) if b["got"] else "無",
            "(%+g, %+g)" % tuple(b["center_off"]) if b["got"] else "無"))
    if v:
        lines.append("DRC %s，LVS %s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                         "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
    lines += ["注意：" + w for w in report["plan_changes"] + report["warnings"]]
    return (first(circuit, tech, cfg, note)[:-len(TAIL)]
            + "\\n【目前的擺法】\\n```\\n%s```\\n\\n【實際擺放接線的結果】\\n%s\\n" % (dump(plan), "\\n".join(lines))
            + "\\n請根據結果改出更好的一版：找出太長的 net、寬度不平均的列、多餘的斷開與浪費的面積，但不要犧牲匹配。"
              "用 NOTE 說明改了什麼、為什麼。" + TAIL)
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


def _positions(marks, width, full, g):
    \"\"\"把一列的各區段放到最接近要求位置的地方，不重疊、不超出 full。

    marks: [(起點 x, 中心 x 的兩倍, 要求的中心比例或 None)]，是緊密排列時的座標。
    回傳 [(起點 x, 位移)]，位移遞增（保序最小平方，PAV 演算法）。
    \"\"\"
    if all(w is None for _, _, w in marks):
        return [(m, (full - width) // 2 // g * g) for m, _, _ in marks]
    want = [None if w is None else w * full - c2 / 2.0 for _, c2, w in marks]
    want = [w if w is not None else next((v for v in want[i:] + want[:i][::-1] if v is not None))
            for i, w in enumerate(want)]
    blocks = []                                   # [平均, 個數]
    for w in want:
        blocks.append([w, 1])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            b, n = blocks.pop()
            a, m = blocks[-1]
            blocks[-1] = [(a * m + b * n) / (m + n), m + n]
    move = [min(max(b, 0), full - width) for b, n in blocks for _ in range(n)]
    return [(m, int(d // g) * g) for (m, _, _), d in zip(marks, move)]


def boxes(placed):
    \"\"\"每段連續 finger 的外框 [(元件, x0, y0, x1, y1)]，給簡圖用。\"\"\"
    out = []
    for p in placed:
        last = None
        for gx, f in p["gates"]:
            if last and last[0] == f.device and last[5] == f.group:
                last[3] = gx + f.l
            else:
                last = [f.device, gx, p["y"], gx + f.l, p["y"] + f.w, f.group]
                out.append(last)
    return [b[:5] for b in out]


def wires(m):
    \"\"\"M2 與 M3 走線 [(net, x0, y0, x1, y1)]，給簡圖用。\"\"\"
    tracks, trk_y, m3, ends = m["routes"]
    out = [(n, a, trk_y[c, n][0], b, trk_y[c, n][1]) for c, rowsc in tracks.items() for _, it in rowsc for n, a, b in it]
    return out + [(n, x[0], min(ends[n]), x[1], max(ends[n])) for n, x in m3.items()]


def generate(circuit, tech, rows, widths, pins=None, measure=False):
    \"\"\"measure=True 時不畫圖，只回傳擺放與接線後的真實尺寸和線長（最佳化用）。

    rows / widths / pins 來自 plan.resolve()；pins: {port: (邊, 比例或 None)}。\"\"\"
    spots = {k: v[1] for k, v in (pins or {}).items() if v[1] is not None}     # port -> 沿該邊的比例
    pins = {k: v[0] for k, v in (pins or {}).items() if v[0] != "any"}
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
        gates, cols, actives, taps, marks = [], [], [], [], []

        def tap(at):
            taps.append(at)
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
            here = i == 0 or f.at is not None                # 新的定位區段：一定斷開並放 tap
            tap_here = i > 0 and (f.tap or here) or want_tap(i, x)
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
                if here:
                    marks.append((taps[-1] if i else 0, x, f.at, i))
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
        # 每個定位區段的範圍 (起始 tap, 中心的兩倍, 要求比例)
        ends = [max(b for a, b, _ in actives if a < m) for m, _, _, _ in marks[1:]] + [actives[-1][1]]
        marks = [(m, a + b, want) for (m, a, want, _), b in zip(marks, ends)]
        for a, b, w in actives:
            if (b - a) * w < t["diff_min_area"]:
                raise LayoutError("列 %s 有擴散區面積小於 diff_min_area，請增加 finger 數或 W" % rname)
        placed.append(dict(name=rname, type=typ, h=hrow, gates=gates, cols=cols, actives=actives, taps=taps,
                           dummies=dummies, tapw=tapw, tcc=tcc, x1=x, bulk=bulk, marks=marks))

    # 水平定位：沒有指定位置的列置中；有 @ 的群組盡量靠近要求的比例位置
    full = max(p["x1"] for p in placed)
    terms = defaultdict(list)
    for ri, p in enumerate(placed):
        moves = _positions(p["marks"], p["x1"], full, g)       # [(從這個 x 起, 位移)]

        def at(x):
            return x + next(d for m, d in reversed(moves) if x >= m)
        taps = []
        for a in p["taps"]:
            k = next((k for k, (m, _) in enumerate(moves) if k and m == a), 0)
            extra = moves[k][1] - moves[k - 1][1] if k else 0
            room = max(t["diff_space"], t["implant_space"] + 2 * t["implant_enc_diff"], colsp) + p["tapw"]
            if extra >= room:                                   # 分得夠開：兩側各自有 tap
                taps.append(a + moves[k - 1][1])
            taps.append(at(a))
        p["w"], p["x1"] = p["x1"], p["x1"] + moves[-1][1]
        p["taps"] = taps
        p["gates"] = [(at(a), f) for a, f in p["gates"]]
        p["cols"] = [(at(a), w, n) for a, w, n in p["cols"]]
        p["actives"] = [(at(a), b - a + at(a), w) for a, b, w in p["actives"]]
        p["dummies"] = [(at(a), ln, w) for a, ln, w in p["dummies"]]
        for a, b in zip(taps, taps[1:]):
            if b - a > 2 * t["tap_max_distance"] and any(a < x < b for x, _, _ in p["actives"]):
                L.warnings.append("列 %s：tap 間距 %.2fum，元件到 tap 可能超過 %.2fum；請把該列拆短"
                                  % (p["name"], (b - a) / 1000.0, t["tap_max_distance"] / 1000.0))
        for a in taps:
            terms[p["bulk"]].append((2 * ri + 1, a + p["tcc"] - cc))
        for c, _, net in p["cols"]:
            terms[net].append((2 * ri + 1, c))
        for gx, f in p["gates"]:
            terms[f.g].append((2 * ri, gx + _center(0, f.l, padw, g) + _center(0, padw, ct, g) - cc))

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

    def side_channel(n):
        \"\"\"左右出 pin 的 net 從哪個通道出去：最接近要求高度的那個。\"\"\"
        want = spots.get(n)
        cs = sorted({c for c, _ in terms[n]})
        return cs[0] if want is None else min(cs, key=lambda c: abs((last - c + 0.5) / (last + 1.0) - want))
    for n, s in pins.items():                   # 上下出 pin：M3 佔用到 cell 邊
        lo, hi = span[n]
        span[n] = (lo, last) if s == "top" else (0, hi) if s == "bottom" else (lo, hi)
    m3 = {}
    for n in sorted((n for n in routed if span[n][0] != span[n][1] or pins.get(n) in ("top", "bottom")),
                    key=lambda n: (span[n][0] - span[n][1], -w3(n), n)):
        w, (lo, hi) = w3(n), span[n]
        xs = sorted(x for _, x in terms[n])
        want = xs[len(xs) // 2] + _center(0, m1w, w, g)
        if pins.get(n) in ("top", "bottom") and n in spots:
            want = _center(0, 2 * int(spots[n] * full), w, g)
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
            c = side_channel(n)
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
        # track 上下順序：接點越多、越窄的越靠近元件（Smith 規則），M1 + M3 總長最短
        pins_on = defaultdict(int)
        for n in nets:
            pins_on[n] = sum(1 for k, _ in terms[n] if k == c)
            if n in m3:
                up, down = span[n][1] > c, span[n][0] < c
                pins_on[n] += (down - up) if c % 2 else (up - down)
        rowsc.sort(key=lambda tr: -sum(pins_on[n] for n, _, _ in tr[1]) / float(tr[0] + t["m2_space"]))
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

    if measure:
        wire = defaultdict(int)
        for c, rowsc in tracks.items():
            for _, items in rowsc:
                for n, a, b in items:
                    wire[n] += b - a
        ends = defaultdict(list)
        for n in routed:
            for c, _ in terms[n]:
                p, (y0, y1) = placed[c // 2], trk_y[c, n]
                wire[n] += (y1 - p["y"]) if c % 2 else (p["y"] + pc_top - y0)
                ends[n] += [y0, y1]
        for n in m3:
            wire[n] += max(ends[n]) - min(ends[n])
        xs = [v for tr in tracks.values() for _, it in tr for _, a, b in it for v in (a, b)] + [v for x in m3.values() for v in x]
        enc = {"pmos": t["nwell_enc_diff"], "nmos": t["implant_enc_diff"]}
        x0 = min(xs + [p["taps"][0] - enc[p["type"]] for p in placed])
        x1 = max(xs + [p["x1"] + enc[p["type"]] for p in placed])
        top = max([placed[-1]["y"] + placed[-1]["h"]] + [y1 for (c, _), (_, y1) in trk_y.items() if c == 2 * len(placed) - 1])
        lows = [placed[0]["y"] + pc_bot] + [trk_y[k][0] for k in trk_y if k[0] == 0]
        return {"w": x1 - x0, "h": top - min(lows), "x0": x0, "y0": min(lows), "wire": wire,
                "placed": placed, "routes": (tracks, trk_y, m3, ends), "warnings": len([w for w in L.warnings if "tap" in w])}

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
            if not inside:
                continue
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
            c = side_channel(n)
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
    # 各區塊實際位置（百分比，左上為原點），供比對要求的平面圖
    blocks, bx0, by0, bx1, by1 = {}, *L.bbox()
    for p in placed:
        for gx, f in p["gates"]:
            if f.block:
                b = blocks.setdefault(f.block, [gx, p["y"], gx + f.l, p["y"] + f.w])
                b[:] = min(b[0], gx), min(b[1], p["y"]), max(b[2], gx + f.l), max(b[3], p["y"] + f.w)

    def pct(v, lo, hi):
        return round(100.0 * (v - lo) / (hi - lo), 1)
    L.stats = {
        "blocks": {n: [pct(b[0], bx0, bx1), pct(by1 - b[3], 0, by1 - by0), pct(b[2] - b[0], 0, bx1 - bx0),
                       pct(b[3] - b[1], 0, by1 - by0)] for n, b in blocks.items()},
        "cell": circuit.name, "devices": len(circuit.devices),
        "fingers": sum(len(r[2]) for r in rows), "rows": len(rows), "diffusion_breaks": broken,
        "nets_total": len(terms), "nets_routed": len(routed),
        "nets_in_diffusion": sorted(internal), "width_um": (x1 - x0) / 1000.0, "height_um": (y1 - y0) / 1000.0,
        "area_um2": round((x1 - x0) * (y1 - y0) / 1e6, 3),
        "m2_length_um": length["m2"] / 1000.0, "m3_length_um": length["m3"] / 1000.0,
        "net_length_um": {n: round(sum(v), 3) for n, v in sorted(netlen.items())},
        "row_widths_um": {p["name"]: p["w"] / 1000.0 for p in placed},
        "shapes": sum(len(v) for v in L.shapes.values()),
    }
    return L
"""

SOURCES["optimize"] = """\
\"\"\"擺放最佳化：模擬退火（simulated annealing）。

每一種候選擺法都真的呼叫引擎擺放並接完線，用真實的面積與線長評分，不用估計公式。
匹配元件（差動對、電流鏡、交叉耦合對）是一個整體，移動時內部的對稱排列永遠不會被拆開；
要變只能換成另一種同樣對稱的排法。
\"\"\"
import math
import random
import time
from collections import Counter, namedtuple

from . import engine, plan as planmod

# variants: [[每行的 Group], ...]；tied: 多行時必須上下相鄰並對齊；want: AI 指定的中心 (x, y) 或 None
Unit = namedtuple("Unit", "kind variants tied want")

GOALS = {"balanced": (1.0, 1.0), "area": (1.8, 0.4), "wire": (0.5, 1.7)}     # (面積權重, 線長權重)


def _pair_variants(members, counts, tech):
    \"\"\"匹配群組的各種對稱排法：一列或兩列、finger 數加倍、誰在外側。\"\"\"
    out = []
    for mul in (1, 2):
        n = [c * mul for c in counts]
        if not all(planmod._splittable(m, k, tech) for m, k in zip(members, n)):
            continue
        items = list(zip([m.name for m in members], n))
        for order in ([items, items[::-1]] if len(items) == 2 else [items]):
            if sum(k % 2 for _, k in order) <= 1:
                out.append([planmod.centroid(order)])
            half = [(d, k // 2) for d, k in order]
            if all(k % 2 == 0 for _, k in order):               # 兩列：ABBA 疊 BAAB，或 AB 疊 BA
                if sum(k % 2 for _, k in half) <= 1:
                    out.append([planmod.centroid(half), planmod.centroid(half[::-1])])
                else:
                    line = planmod._spread(half)
                    out.append([line, line[::-1]])
    if not out:
        out.append([planmod._spread(list(zip([m.name for m in members], counts)))])
    return out


def _single_variants(d, tech, cfg):
    \"\"\"單獨元件可以改 finger 數；finger 多的可以拆成兩列。\"\"\"
    base = planmod.default_fingers(d, tech, cfg)
    lim = cfg["max_finger_w"] * 1000
    ok = [k for k in range(1, max(4 * base, 8) + 1) if planmod._splittable(d, k, tech) and d.w / k <= lim + 1e-6]
    ok = sorted(ok, key=lambda k: (abs(math.log(k / float(base))), k))[:8] or [base]
    out = [[[d.name] * k] for k in ok]
    out += [[[d.name] * (k // 2)] * 2 for k in ok if k >= 6 and k % 2 == 0]
    return out


def _units_from_circuit(circuit, tech, cfg):
    count = {d.name: planmod.default_fingers(d, tech, cfg) for d in circuit.devices}
    units = []
    for kind, members in planmod.analyze(circuit):
        if kind in planmod.MATCHED:
            v = _pair_variants(members, planmod.match_counts(members, count, tech), tech)
            units.append(Unit((members[0].type, members[0].b), [[planmod.Group(s, False, False) for s in x] for x in v], True, None))
        else:
            for d in members:
                units.append(Unit((d.type, d.b), [[planmod.Group(s, False, False) for s in x]
                                                  for x in _single_variants(d, tech, cfg)], False, None))
    return units


def _units_from_plan(plan, circuit, tech, cfg):
    \"\"\"AI 的擺法 → 單元與起始排列。含多顆元件的群組原樣保留，單一元件可以調整。\"\"\"
    devs = {d.name: d for d in circuit.devices}
    flat = [(ri, g) for ri, (_, gs) in enumerate(plan.rows) for g in gs]
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            a = parent[a]
        return a
    for _, g in flat:
        for n in g.seq:
            parent[find(n)] = find(g.seq[0])
    comps = {}
    for ri, g in flat:
        comps.setdefault(find(g.seq[0]), {}).setdefault(ri, []).append(g)
    nrows = float(len(plan.rows))
    units, place = [], {}
    for root, by_row in comps.items():
        lines, spots = [], []
        for ri in sorted(by_row):
            gs = by_row[ri]
            lines.append(planmod.Group([n for g in gs for n in g.seq], any(g.dummy for g in gs), False, None, gs[0].block))
            spots += [(g.at, (ri + 0.5) / nrows) for g in gs if g.at is not None]
        d = devs[lines[0].seq[0]]
        several = len({n for ln in lines for n in ln.seq}) > 1
        rows = sorted(by_row)
        variants = [lines]
        if not several:
            for v in _single_variants(d, tech, cfg):
                v = [lines[0]._replace(seq=s) for s in v]
                if v != lines:
                    variants.append(v)
        want = (sum(s[0] for s in spots) / len(spots), sum(s[1] for s in spots) / len(spots)) if spots else None
        tied = several and all(b - a == 1 for a, b in zip(rows, rows[1:]))
        for k, ri in enumerate(rows):
            gs = plan.rows[ri][1]
            pos = next(i for i, g in enumerate(gs) if find(g.seq[0]) == root)
            place.setdefault(ri, []).append((pos, (len(units), k)))
        units.append(Unit((d.type, d.b), variants, tied, want))
    return units, [[u for _, u in sorted(place[ri])] for ri in sorted(place)]


def _initial_rows(units, var, devs, tech, cfg):
    \"\"\"起始排列：PMOS 在上，依寬度分列；兩行的單元各佔相鄰兩列。\"\"\"
    pitch = tech["cont_size"] + 2 * tech["cont_gate_space"]
    rows = []
    for kind in sorted({u.kind for u in units}, key=lambda k: (k[0] != "pmos", k[1])):
        cur, width = [], 0
        for ui, u in enumerate(units):
            if u.kind != kind:
                continue
            w = sum(devs[n].l + pitch for n in u.variants[var[ui]][0].seq)
            if cur and width + w > cfg["max_row_width"] * 1000:
                rows.append(cur)
                cur, width = [], 0
            cur.append((ui, 0))
            width += w
        rows.append(cur)
    return rows


class Search:
    def __init__(self, circuit, tech, cfg, base, from_text, goal="balanced", aspect=None, seed=1):
        self.c, self.t, self.cfg, self.base = circuit, tech, cfg, base
        self.devs = {d.name: d for d in circuit.devices}
        self.rng = random.Random(seed)
        self.weight = GOALS[goal]
        self.aspect = base.aspect or aspect
        self.supply = {n for d in circuit.devices for n in (d.d, d.g, d.s, d.b) if planmod.is_supply(n, circuit)}
        _, self.widths, self.pins, _ = planmod.resolve(base, circuit, tech, cfg)
        if from_text:
            self.units, rows = _units_from_plan(base, circuit, tech, cfg)
            var = [0] * len(self.units)
        else:
            self.units = _units_from_circuit(circuit, tech, cfg)
            var = [0] * len(self.units)
            rows = _initial_rows(self.units, var, self.devs, tech, cfg)
        self.start = (rows, var)
        self.evals = 0
        self.ref = self._measure(planmod.resolve(base, circuit, tech, cfg)[0])
        self.base_cost = self._score(self.ref, None)
        self.cache = {}

    # ---- 評分 ----
    def _measure(self, rows):
        self.evals += 1
        return engine.generate(self.c, self.t, rows, self.widths, self.pins, measure=True)

    def _wire(self, m):
        return sum(v * (0.3 if n in self.supply else 1.0) for n, v in m["wire"].items())

    def _score(self, m, state):
        ref, (wa, ww) = self.ref, self.weight
        cost = wa * m["w"] * m["h"] / float(ref["w"] * ref["h"]) + ww * self._wire(m) / max(1.0, self._wire(ref))
        cost += 0.35 * abs(math.log(m["w"] / float(m["h"]) / (self.aspect or 1.0))) * (2.0 if self.aspect else 0.5)
        cost += 0.5 * m["warnings"]
        widest = max(p["w"] for p in m["placed"])
        cost += max(0.0, widest / (self.cfg["max_row_width"] * 1000.0) - 1.0)
        if state is not None:
            rows, _ = state
            mid = {}
            for p, line in zip(m["placed"], rows[::-1]):
                for gi, key in enumerate(line):
                    xs = [(gx, gx + f.l) for gx, f in p["gates"] if f.group[1] == gi]
                    mid.setdefault(key[0], []).append(((xs[0][0] + xs[-1][1]) / 2.0, p["y"] + p["h"] / 2.0))
            for ui, pts in mid.items():
                u = self.units[ui]
                if u.tied and len(pts) > 1:                     # 上下兩行要對齊，否則不是同心
                    cost += 3.0 * (max(x for x, _ in pts) - min(x for x, _ in pts)) / float(m["w"])
                if u.want:                                      # 尊重 AI 指定的位置
                    x = (sum(x for x, _ in pts) / len(pts) - m["x0"]) / float(m["w"])
                    y = 1 - (sum(y for _, y in pts) / len(pts) - m["y0"]) / float(m["h"])
                    cost += 1.2 * (abs(x - u.want[0]) + abs(y - u.want[1])) / math.sqrt(len(self.units))
        return cost

    def _engine_rows(self, state):
        rows, var = state
        count = Counter(n for ui, u in enumerate(self.units) for g in u.variants[var[ui]] for n in g.seq)
        out = []
        for ri, line in enumerate(rows):
            fs = []
            for gi, (ui, k) in enumerate(line):
                g = self.units[ui].variants[var[ui]][k]
                for n in g.seq:
                    d = self.devs[n]
                    fs.append(planmod.Finger(n, d.d, d.g, d.s, d.b, d.model, d.w // count[n], d.l, (ri, gi), g.dummy,
                                             False, None, g.block))
            out.append(("R%d" % (ri + 1), self.units[line[0][0]].kind[0], fs))
        return out[::-1]

    def cost(self, state):
        key = (tuple(map(tuple, state[0])), tuple(state[1]))
        if key not in self.cache:
            if len(self.cache) > 200000:
                self.cache.clear()
            self.cache[key] = self._score(self._measure(self._engine_rows(state)), state)
        return self.cache[key]

    # ---- 移動 ----
    def _legal(self, state):
        rows, var = state
        at = {}
        for ri, line in enumerate(rows):
            for ui, k in line:
                if (ui, ri) in at:
                    return False                                # 同一單元的兩行不可在同一列
                at[ui, ri] = k
        for ui, u in enumerate(self.units):
            if u.tied and len(u.variants[var[ui]]) > 1:
                r = sorted((k, ri) for (i, ri), k in at.items() if i == ui)
                if any(b[1] - a[1] != 1 for a, b in zip(r, r[1:])):
                    return False
        return True

    def _move(self, state):
        rnd = self.rng
        rows, var = [list(r) for r in state[0]], list(state[1])
        spots = [(ri, i) for ri, r in enumerate(rows) for i in range(len(r))]

        def kind(ri):
            return self.units[rows[ri][0][0]].kind
        op = rnd.random()
        if op < 0.30:                                           # 交換兩個單元
            a, b = rnd.choice(spots), rnd.choice(spots)
            if a == b or kind(a[0]) != kind(b[0]):
                return None
            rows[a[0]][a[1]], rows[b[0]][b[1]] = rows[b[0]][b[1]], rows[a[0]][a[1]]
        elif op < 0.60:                                         # 移到別的位置，或自成一列
            ri, i = rnd.choice(spots)
            k = kind(ri)
            item = rows[ri].pop(i)
            to = [r for r in range(len(rows)) if (not rows[r] and r == ri) or (rows[r] and kind(r) == k)]
            if rnd.random() < 0.25 or not to:
                rows.insert(rnd.randint(0, len(rows)), [item])
            else:
                r = rnd.choice(to)
                rows[r].insert(rnd.randint(0, len(rows[r])), item)
        elif op < 0.78:                                         # 交換或搬移整列
            if len(rows) < 2:
                return None
            r = rows.pop(rnd.randrange(len(rows)))
            rows.insert(rnd.randint(0, len(rows)), r)
        else:                                                   # 換 finger 數或對稱排法
            ui = rnd.randrange(len(self.units))
            u = self.units[ui]
            if len(u.variants) < 2:
                return None
            v = rnd.randrange(len(u.variants))
            if v == var[ui]:
                return None
            old, new = len(u.variants[var[ui]]), len(u.variants[v])
            var[ui] = v
            if new != old:
                first = next((ri, i) for ri, r in enumerate(rows) for i, x in enumerate(r) if x == (ui, 0))
                for r in rows:
                    r[:] = [x for x in r if x[0] != ui or x[1] == 0]
                for k in range(1, new):
                    at = first[0] + k
                    below = at < len(rows) and rows[at] and kind(at) == u.kind and rnd.random() < 0.5
                    if below:
                        rows[at].insert(rnd.randint(0, len(rows[at])), (ui, k))
                    else:
                        rows.insert(at, [(ui, k)])
        new = ([r for r in rows if r], var)
        return new if self._legal(new) else None

    # ---- 主迴圈 ----
    def run(self, seconds=10.0, max_evals=None, progress=None, stop=None):
        \"\"\"回傳最佳 Plan；找不到比起點更好的就回傳起點。\"\"\"
        t0 = time.time()
        cur = best = self.start
        cc = bc = self.cost(cur)
        self.history = [(1, round(self.base_cost, 4))]
        first = self.evals
        hot, cold, tick = 0.12, 0.0015, 0.0
        rounds = 3                                              # 降溫三輪，每輪從目前最佳重新出發
        idle = stuck = 0
        while True:
            now = time.time() - t0
            done = now / seconds if max_evals is None else (self.evals - first) / float(max_evals)
            if done >= 1 or stuck > 60 or (stop and stop()):
                break
            if progress and now >= tick:
                tick = now + 0.25
                progress(self, best, bc, min(1.0, done))
            if idle > 1500:                                     # 附近都看過了：從最佳解大幅擾動再找
                idle, stuck = 0, stuck + 1
                cur = best
                for _ in range(self.rng.randint(3, 12)):
                    cur = self._move(cur) or cur
                cc = self.cost(cur)
                continue
            phase = done * rounds
            if int(phase) != getattr(self, "_round", 0):
                self._round = int(phase)
                cur, cc = best, bc
            temp = hot * (0.45 ** int(phase)) * (cold / hot) ** (phase % 1)
            new = self._move(cur)
            if new is None:
                idle += 1
                continue
            before = self.evals
            nc = self.cost(new)
            if self.evals > before:
                idle = stuck = 0
            else:                                               # 全部都看過了就提早結束
                idle += 1
            if nc <= cc or self.rng.random() < math.exp((cc - nc) / temp):
                cur, cc = new, nc
                if nc < bc - 1e-9:
                    best, bc = new, nc
                    self.history.append((self.evals, round(min(bc, self.base_cost), 4)))
        self.improved = bc < self.base_cost - 1e-9
        self.best_cost = min(bc, self.base_cost)
        self.history.append((self.evals, round(self.best_cost, 4)))
        if progress:
            progress(self, best, bc, 1.0)
        return self.to_plan(best) if self.improved else self.base

    def to_plan(self, state):
        rows, var = state
        out, seen = [], Counter()
        for line in rows:
            letter = self.units[line[0][0]].kind[0][0].upper()
            seen[letter] += 1
            out.append(("%s%d" % (letter, seen[letter]), [self.units[ui].variants[var[ui]][k] for ui, k in line]))
        return self.base._replace(rows=out)

    def curve(self):
        \"\"\"[(試過的擺法數, 綜合分數)]，起始擺法 = 100，越低越好。\"\"\"
        return [[n, round(100.0 * c / self.base_cost, 1)] for n, c in self.history]

    def picture(self, state):
        return picture(self._measure(self._engine_rows(state)))


def picture(m):
    \"\"\"簡圖：外框與每段電晶體的位置（nm，y 向上）。\"\"\"
    return {"view": [m["x0"], m["y0"], m["w"], m["h"]], "boxes": engine.boxes(m["placed"]), "wires": engine.wires(m)}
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
from . import LayoutError, cdl, engine, export, optimize as opt, plan as planmod


def load_circuit(text, tech, cfg, top=None):
    return cdl.load(text, tech.models, top or None, cfg["w_is_total"], cfg["case_sensitive"])


def base_plan(circuit, tech, cfg, text="", strict=False):
    \"\"\"擺法文字（空白＝內建規則）→ (Plan, 調整紀錄, 要求的 BLOCK)。\"\"\"
    if not text.strip():
        return planmod.heuristic(circuit, tech, cfg), [], ()
    plan = planmod.parse(text, circuit)
    asked = plan.blocks
    plan, notes = planmod.adapt(plan, circuit, tech, cfg, strict)
    return plan, notes, asked


def run(circuit, tech, cfg, text="", verify=True, strict=False):
    \"\"\"擺法文字 → 版圖 → 所有輸出檔。回傳 (檔案 dict, 報告 dict, 實際使用的 Plan)。

    text 空白時用內建規則。strict=False 時會把擺法對齊到實際 CDL 並列出調整。
    \"\"\"
    plan, notes, asked = base_plan(circuit, tech, cfg, text, strict)
    return _emit(circuit, tech, cfg, plan, notes, asked, verify)


def optimize(circuit, tech, cfg, text="", verify=True, strict=False, seconds=10.0, goal="balanced",
             max_evals=None, progress=None, stop=None):
    \"\"\"先最佳化擺放再輸出。text 有內容時以它為起點，保留匹配群組與指定的位置。\"\"\"
    plan, notes, asked = base_plan(circuit, tech, cfg, text, strict)
    s = opt.Search(circuit, tech, cfg, plan, bool(text.strip()), goal)

    def size(st):
        return {"width_um": st["width_um"], "height_um": st["height_um"], "area_um2": st["area_um2"],
                "wire_um": round(sum(st["net_length_um"].values()), 1)}
    before = size(engine.generate(circuit, tech, *planmod.resolve(plan, circuit, tech, cfg)[:3]).stats)
    best = s.run(seconds, max_evals, progress, stop)
    files, report, best = _emit(circuit, tech, cfg, best, notes, asked, verify)
    report["optimize"] = {"goal": goal, "tried": s.evals, "improved": s.improved, "history": s.curve(), "before": before,
                          "after": size(report["stats"])}
    report["pictures"] = {"before": opt.picture(s.ref), "after": opt.picture(
        engine.generate(circuit, tech, *planmod.resolve(best, circuit, tech, cfg)[:3], measure=True))}
    return files, report, best


def _emit(circuit, tech, cfg, plan, notes, asked, verify):
    rows, widths, pins, warnings = planmod.resolve(plan, circuit, tech, cfg)
    layout = engine.generate(circuit, tech, rows, widths, pins)
    cell = cfg["cell"] or circuit.name + "_auto"
    data = export.gds(layout, tech, cell)
    files = {cell + ".tcl": export.tcl(layout, tech, cfg, cell, cell + ".tcl").encode("utf-8"),
             cell + ".gds": data,
             cell + "_import_gds.tcl": export.import_tcl(cfg, cell + ".gds").encode("utf-8"),
             cell + ".svg": export.svg(layout).encode("utf-8")}
    report = {"cell": cell, "stats": layout.stats, "plan_changes": notes, "warnings": list(circuit.notes) + warnings + layout.warnings,
              "verify": None, "plan": planmod.dump(plan)}
    # 要求的平面圖 vs 實際結果（x, y 為左上角，皆為百分比；實際值只算電晶體本身，不含接線通道）
    report["floorplan"] = [{"block": b.name, "want": [round(100 * v, 1) for v in (b.x, b.y, b.w, b.h)],
                            "got": layout.stats["blocks"].get(b.name)} for b in asked]
    for f in report["floorplan"]:
        w, a = f["want"], f["got"]
        f["center_off"] = a and [round(a[i] + a[i + 2] / 2 - w[i] - w[i + 2] / 2, 1) for i in (0, 1)]
    if verify:
        from . import verify as v
        try:
            bad = v.drc(data, cell, tech)
            ok, msgs, _ = v.lvs(data, cell, circuit, tech)
            report["verify"] = {"drc_clean": not bad, "drc_violations": bad, "lvs_match": ok, "lvs_messages": msgs}
        except LayoutError as e:
            report["warnings"].append("沒有做自動驗證：%s" % e)
    return files, report, plan


def clean(report):
    v = report["verify"]
    return v is None or (v["drc_clean"] and v["lvs_match"])
"""

SOURCES["server"] = """\
\"\"\"本機網頁介面。只綁 127.0.0.1，不寫檔、不讀使用者指定的路徑。\"\"\"
import base64
import json
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import LayoutError, engine, flow, optimize as opt, plan as planmod, prompt, resource
from .tech import Tech

MAX_BODY = 20 * 1024 * 1024


def _obj(text, what):
    try:
        return json.loads(text)
    except (TypeError, ValueError) as e:
        raise LayoutError("%s不是合法 JSON：%s" % (what, e))


KIND = {"diff": "差動對", "cross": "交叉耦合對", "mirror": "電流鏡", "twin": "對稱元件", "inv": "反相器", "single": "單獨"}
EXAMPLES = [("COMPARATOR", "動態比較器", "comparator", ""), ("INV", "反相器 INV", "inv", ""), ("OTA", "OTA 放大器", "ota", ""),
            ("LOGIC", "邏輯閘", "logic", ""), ("OTA_AI", "OTA＋AI 平面圖", "ota", "ota_block")]


class Job:
    \"\"\"背景執行的最佳化。瀏覽器每次查詢都會更新 seen，太久沒人看就停止。\"\"\"
    live = {}

    def __init__(self, work):
        self.state, self.result, self.error, self.halt = None, None, None, False
        self.seen = time.time()
        self.id = uuid.uuid4().hex
        for k in [k for k, j in Job.live.items() if time.time() - j.seen > 120]:
            Job.live.pop(k, None)
        Job.live[self.id] = self
        threading.Thread(target=self._run, args=(work,), daemon=True).start()

    def _run(self, work):
        try:
            self.result = work(self._progress, lambda: self.halt or time.time() - self.seen > 15)
        except LayoutError as e:
            self.error = str(e)
        except Exception as e:
            self.error = "內部錯誤：%r" % e

    def _progress(self, search, best, cost, done):
        self.state = {"tried": search.evals, "done": round(done, 3), "history": search.curve() + [[search.evals, round(
            100.0 * min(cost, search.base_cost) / search.base_cost, 1)]], "picture": search.picture(best)}


def _result(circuit, tech, cfg, note, files, rep, plan):
    svg = files.pop(rep["cell"] + ".svg").decode("utf-8")
    return {"report": rep, "svg": svg, "improve": prompt.improve(circuit, tech, cfg, plan, rep, note),
            "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()}}


def api(path, body):
    \"\"\"處理一個 API 請求，回傳可轉 JSON 的 dict。\"\"\"
    if not isinstance(body, dict):
        raise LayoutError("請求格式錯誤")
    if path == "/api/job":
        job = Job.live.get(str(body.get("id")))
        if not job:
            raise LayoutError("找不到這次的計算，請重新開始")
        job.seen = time.time()
        job.halt = job.halt or bool(body.get("stop"))
        if job.error or job.result:
            Job.live.pop(job.id, None)
        if job.error:
            raise LayoutError(job.error)
        return {"state": job.state, "result": job.result}
    tech = Tech(_obj(body.get("tech"), "製程檔"))
    cfg = planmod.settings(_obj(body.get("settings"), "設定"))
    circuit = flow.load_circuit(str(body.get("cdl", "")), tech, cfg, str(body.get("top") or "") or None)
    note = str(body.get("note") or "")
    text = str(body.get("place") or "")
    strict = bool(body.get("strict"))
    if path == "/api/look":                                     # 認電路 + 起始擺法簡圖
        plan, notes, _ = flow.base_plan(circuit, tech, cfg, text, strict)
        m = engine.generate(circuit, tech, *planmod.resolve(plan, circuit, tech, cfg)[:3], measure=True)
        return {"name": circuit.name, "changes": notes, "picture": opt.picture(m), "ports": len(circuit.ports),
                "devices": [[d.name, d.type, d.w / 1000.0, d.l / 1000.0, d.d, d.g, d.s, d.b] for d in circuit.devices],
                "groups": [[k, KIND[k], [x.name for x in ds]] for k, ds in planmod.analyze(circuit)],
                "ai": bool(text.strip())}
    if path == "/api/start":
        goal = str(body.get("goal") or "balanced")
        try:
            seconds = float(body.get("seconds") or 10)
        except (TypeError, ValueError):
            seconds = 0
        if goal not in opt.GOALS or not 1 <= seconds <= 600:
            raise LayoutError("最佳化目標或時間不正確（1~600 秒）")
        flow.base_plan(circuit, tech, cfg, text, strict)         # 有錯立刻回報
        return {"id": Job(lambda progress, stop: _result(circuit, tech, cfg, note, *flow.optimize(
            circuit, tech, cfg, text, strict=strict, seconds=seconds, goal=goal, progress=progress, stop=stop))).id}
    if path == "/api/rule":
        return {"place": planmod.dump(planmod.heuristic(circuit, tech, cfg))}
    if path == "/api/prompt":
        if body.get("error"):
            return {"prompt": prompt.fix(circuit, tech, cfg, text, str(body["error"]), note)}
        return {"prompt": prompt.first(circuit, tech, cfg, note)}
    if path == "/api/run":
        return _result(circuit, tech, cfg, note, *flow.run(circuit, tech, cfg, text, strict=strict))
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
            self._json(200, {"examples": [{"id": i, "name": n, "cdl": resource("examples", c + ".cdl"),
                                           "place": resource("examples", p + ".txt") if p else ""} for i, n, c, p in EXAMPLES],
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
\"\"\"指令列：demo / prompt / run / rule / ui（不加指令＝開啟網頁介面）\"\"\"
import argparse
import json
import os
import sys

from . import LayoutError, __version__, flow, plan as planmod, prompt, resource, tech as techmod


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


def _show(search, best, cost, done):
    print("\\r  搜尋中 %3d%%  已試 %d 種擺法  分數 %.1f（起始 100，越低越好）" % (
        100 * done, search.evals, 100 * min(cost, search.base_cost) / search.base_cost), end="", file=sys.stderr, flush=True)


def _run(circuit, tech, cfg, text, out, verify=True, strict=False, seconds=0, goal="balanced"):
    if seconds:
        files, rep, plan = flow.optimize(circuit, tech, cfg, text, verify, strict, seconds, goal, progress=_show)
        print(file=sys.stderr)
        rep.pop("pictures")
    else:
        files, rep, plan = flow.run(circuit, tech, cfg, text, verify, strict)
    os.makedirs(out, exist_ok=True)
    for n, d in files.items():
        _write(os.path.join(out, n), d)
    _write(os.path.join(out, "report.json"), json.dumps(rep, ensure_ascii=False, indent=2) + "\\n")
    _write(os.path.join(out, "placement.txt"), rep["plan"])
    _write(os.path.join(out, "improve_prompt.txt"), prompt.improve(circuit, tech, cfg, plan, rep))
    s, v = rep["stats"], rep["verify"]
    print("%s：%d 顆元件、%d fingers，%.2f x %.2f um，%d 條 net 已接線"
          % (rep["cell"], s["devices"], s["fingers"], s["width_um"], s["height_um"], s["nets_routed"]))
    if seconds:
        o = rep["optimize"]
        print("  最佳化：試了 %d 種擺法，面積 %.1f → %.1f um2，線長 %.0f → %.0f um%s" % (
            o["tried"], o["before"]["area_um2"], o["after"]["area_um2"], o["before"]["wire_um"], o["after"]["wire_um"],
            "" if o["improved"] else "（起始擺法已是找到的最佳）"))
    for n in rep["plan_changes"]:
        print("  擺法已依實際 CDL 調整：" + n)
    for b in rep["floorplan"]:
        print("  區塊 %s：要求 x,y,w,h = %s%%  實際 %s%%  中心偏差 %s" % (b["block"], b["want"], b["got"], b["center_off"]))
    for w in rep["warnings"]:
        print("  注意：" + w)
    if not v:
        print("  未驗證")
        return 0
    print("  DRC：%s   LVS：%s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                  "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
    return 0 if flow.clean(rep) else 2


def main(argv=None):
    ap = argparse.ArgumentParser(prog="laker_autolayout", description="擺法文字 + CDL → Laker 自動擺放與接線")
    sub = ap.add_subparsers(dest="cmd")
    ap.add_argument("--version", action="version", version=__version__)

    def common(p):
        p.add_argument("cdl")
        p.add_argument("--tech", help="製程檔 JSON（省略＝內附的示範製程）")
        p.add_argument("--settings", help="設定 JSON（lib、cell、線寬…）")
        p.add_argument("--top", help="top subckt 名稱（預設自動判斷）")
    p = sub.add_parser("prompt", help="輸出提示詞：貼給你慣用的語言模型，請它寫擺法文字（不連網）")
    common(p)
    p.add_argument("--note", default="", help="給模型的額外要求")
    p = sub.add_parser("rule", help="用內建規則輸出一份擺法文字，可當修改的起點")
    common(p)
    p = sub.add_parser("run", help="依擺法文字擺放接線，輸出 Laker Tcl / GDS")
    common(p)
    p.add_argument("-p", "--place", metavar="FILE", help="擺法文字檔，可直接存模型的整段回覆；- 表示從標準輸入讀（省略＝內建規則）")
    p.add_argument("--strict", action="store_true", help="擺法與 CDL 有出入就報錯，不自動調整")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("--optimize", type=float, metavar="秒", help="自動搜尋更好擺法的時間；0＝照擺法不動（預設：有 -p 時 0，沒有時 10）")
    p.add_argument("--goal", choices=["balanced", "area", "wire"], default="balanced", help="最佳化目標：平衡 / 面積 / 線長")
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
            return _run(circuit, tech, cfg, resource("examples", "inv_place.txt"), a.out)
        tech = techmod.load(a.tech)
        cfg = planmod.settings(_json(a.settings) if a.settings else {})
        with open(a.cdl, encoding="utf-8", errors="replace") as f:
            circuit = flow.load_circuit(f.read(), tech, cfg, a.top)
        if a.cmd == "prompt":
            print(prompt.first(circuit, tech, cfg, a.note))
            return 0
        if a.cmd == "rule":
            print(planmod.dump(planmod.heuristic(circuit, tech, cfg)), end="")
            return 0
        text = ""
        if a.place:
            if a.place == "-":
                text = sys.stdin.read()
            else:
                with open(a.place, encoding="utf-8") as f:
                    text = f.read()
            if not text.strip():
                raise LayoutError("擺法文字是空的")
        seconds = a.optimize if a.optimize is not None else 0 if a.place else 10
        if not 0 <= seconds <= 86400:
            raise LayoutError("--optimize 秒數不正確")
        return _run(circuit, tech, cfg, text, a.out, not a.no_verify, a.strict, seconds, a.goal)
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
:root{--bg:#f9f9f9;--card:#fff;--ink:#191919;--sub:#666;--line:#e7e7e7;--axis:#c2c2c2;--wire:#dadada;--go:#1b64be;--onGo:#fff;--good:#006c10;--bad:#b3261e;--warn:#8a5a00;--rest:#7d858c;--restInk:#fff;
--c1:#257de0;--c2:#f47230;--c3:#00b894;--c4:#f2a600;--c5:#ee7fac;--c6:#008a17;--c7:#6a4ce2;--c8:#ec4647}
@media(prefers-color-scheme:dark){:root{--bg:#0b0b0b;--card:#191919;--ink:#efefef;--sub:#9c9c9c;--line:#303030;--axis:#474747;--wire:#3d3d3d;--go:#6aabf1;--onGo:#0b0b0b;--good:#53c556;--bad:#ff8a80;--warn:#e5b454;--rest:#6b737a;--restInk:#fff;
--c1:#338ced;--c2:#e76624;--c3:#00a888;--c4:#d28e05;--c5:#e24d8b;--c6:#0aac23;--c7:#9887ef;--c8:#eb6263}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,"Noto Sans TC","Microsoft JhengHei",sans-serif}
header{padding:20px 24px 4px}h1{font-size:24px;margin:0}header p{margin:2px 0 0;color:var(--sub)}
main{display:grid;grid-template-columns:320px minmax(0,1fr);gap:20px;padding:14px 24px 32px;align-items:start}
@media(max-width:860px){main{grid-template-columns:minmax(0,1fr);padding:12px 14px}header{padding:14px 14px 0}}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px}
h2{font-size:16px;margin:0 0 8px}.step{margin-bottom:20px}
button,a.dl,.pick{font:inherit;padding:7px 12px;border-radius:7px;border:1px solid var(--axis);background:var(--card);color:var(--ink);cursor:pointer;text-decoration:none;display:inline-block}
button:disabled{opacity:.5;cursor:default}:focus-visible{outline:2px solid var(--go);outline-offset:2px}
.chips{display:flex;flex-wrap:wrap;gap:6px}[aria-pressed=true]{border-color:var(--go);box-shadow:inset 0 0 0 1px var(--go);font-weight:600}
.go{width:100%;background:var(--go);border-color:var(--go);color:var(--onGo);font-size:18px;font-weight:700;padding:13px}
.pick input{position:absolute;opacity:0;width:1px;height:1px}.pick:focus-within{outline:2px solid var(--go)}
.note{font-size:14px;color:var(--sub);margin:6px 0 0}.bad{color:var(--bad)}.good{color:var(--good)}.warn{color:var(--warn)}
#msg{white-space:pre-wrap;margin-top:8px}
details{border-top:1px solid var(--line);padding:10px 0}summary{cursor:pointer;font-weight:600}
label{display:block;font-size:14px;color:var(--sub);margin:8px 0 3px}
textarea,input[type=text],input[type=number]{width:100%;background:var(--bg);color:var(--ink);border:1px solid var(--axis);border-radius:6px;padding:7px;font:13px/1.45 ui-monospace,Consolas,monospace}
textarea{min-height:140px;resize:vertical}
#kpi{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-bottom:14px}
.k b{display:block;font-size:28px;line-height:1.2;font-weight:650}.k span{font-size:14px;color:var(--sub)}.k i{font-style:normal;font-size:14px}
.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;margin-bottom:8px}
#stage{position:relative}#stage svg{width:100%;height:auto;max-height:66vh;display:block}
#sim rect.d{transition:x .3s,y .3s,width .3s,height .3s;stroke:var(--card);stroke-width:2;vector-effect:non-scaling-stroke}#sim text{pointer-events:none;fill:#fff;font-weight:600}
#sim g.dim{opacity:.25}@media(prefers-reduced-motion:reduce){#sim rect.d{transition:none}}
#tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--card);border-radius:6px;padding:6px 9px;font-size:13px;white-space:pre;z-index:2}
#legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:14px;margin:10px 0 0}#legend span::before{content:"";display:inline-block;width:12px;height:12px;border-radius:3px;background:var(--k);margin-right:6px;vertical-align:-1px}
#layers label{display:inline-block;margin:0 12px 4px 0;color:var(--ink)}#curve{margin-top:16px;position:relative}#curve svg{width:100%;height:120px;display:block}
.dls{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}.dls .main{background:var(--go);border-color:var(--go);color:var(--onGo);font-weight:700}
table{border-collapse:collapse;font-size:14px}td,th{border-bottom:1px solid var(--line);padding:4px 12px 4px 0;text-align:left}.scroll{overflow-x:auto}
</style></head><body>
<header><h1>Laker 自動擺放接線</h1><p>給它電路，它會自動試上千種擺法、每種都接好線，挑出最好的一種讓你放進 Laker。</p></header>
<main><section>
<div class="step"><h2>1. 選電路</h2><div class="chips" id="exs"></div>
<p style="margin:10px 0 0"><label class="pick" style="display:inline-block;margin:0;color:var(--ink);font-size:16px"><input type="file" id="cdlf">開啟我的 CDL 檔…</label></p>
<p class="note" id="about"></p></div>
<div class="step"><h2>2. 想要什麼</h2><div class="chips" id="goals"><button data-v="balanced" aria-pressed="true">平衡</button><button data-v="area" aria-pressed="false">面積最小</button><button data-v="wire" aria-pressed="false">線最短</button></div>
<p class="note">計算時間</p><div class="chips" id="times"><button data-v="5" aria-pressed="false">5 秒</button><button data-v="15" aria-pressed="true">15 秒</button><button data-v="60" aria-pressed="false">1 分鐘</button><button data-v="300" aria-pressed="false">5 分鐘</button></div></div>
<button id="b_go" class="go">開始自動擺放</button><button id="b_stop" class="go" hidden>停止，用目前最好的</button>
<div id="msg" role="status" class="note"></div><button id="b_fix" hidden>複製錯誤給 AI 修正</button>
<div style="height:16px"></div>
<details id="d_ai"><summary>用 AI 的擺法當起點</summary>
<p class="note">按下複製，貼給你慣用的 AI，再把它的整段回覆貼回來。提示詞含電路內容，本工具自己不連網。</p>
<label for="note">想跟 AI 說的要求（選填）</label><input type="text" id="note" placeholder="例：輸入對放中間、輸出從右邊出">
<p><button id="b_prompt">複製提示詞</button></p>
<label for="place">AI 的回覆</label><textarea id="place" spellcheck="false" placeholder="貼在這裡。空白＝由電腦自己決定"></textarea>
<label><input type="checkbox" id="exact"> 完全照 AI 的擺法，不要再調整</label>
<label><input type="checkbox" id="strict"> 擺法與電路有出入就報錯</label></details>
<details><summary>電路內容（CDL）</summary><label for="cdl">可直接修改或貼上</label><textarea id="cdl" spellcheck="false" style="min-height:220px"></textarea>
<label for="top">Top cell（空白＝自動）</label><input type="text" id="top">
<label><input type="checkbox" id="s_w_is_total"> W 是所有 finger 的總寬</label></details>
<details><summary>輸出與製程設定</summary>
<label for="s_lib">Laker library</label><input type="text" id="s_lib"><label for="s_cell">輸出 cell 名稱（空白＝自動）</label><input type="text" id="s_cell">
<label for="s_max_finger_w">單一 finger 最大寬度 (um)</label><input type="number" id="s_max_finger_w" min="0" step="any">
<label for="s_max_row_width">每列寬度上限 (um)</label><input type="number" id="s_max_row_width" min="0" step="any">
<label for="nets">線寬 net=um，逗號分隔</label><input type="text" id="nets">
<label for="tech">製程檔（layer 名稱與 design rule）</label><textarea id="tech" spellcheck="false"></textarea><input type="file" id="techf" aria-label="載入製程檔">
<p class="note">預設是示範規則，不是真實 PDK，實際使用請換成你的製程。</p></details>
</section><section>
<div id="kpi"></div>
<div class="bar"><div class="chips" id="tabs"></div><span class="note" id="cap" style="margin:0"></span></div>
<div id="layers"></div><div id="stage"><div id="sim"></div><div id="real" hidden></div><div id="tip" hidden></div></div>
<div id="legend"></div><div class="dls" id="dls"></div><div id="curve" hidden></div><div id="more"></div>
</section></main>
<script>
const $=i=>document.getElementById(i),NS='http://www.w3.org/2000/svg';let base={},look=null,color={},pics={},busy=false,improve='',urls=[],seq=0;
function el(t,txt,c){const e=document.createElement(t);if(txt!=null)e.textContent=txt;if(c)e.className=c;return e}
function sv(t,a,txt){const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;return e}
const nf=(x,d=0)=>Number(x).toLocaleString('zh-TW',{maximumFractionDigits:d});
function say(t,bad){$('msg').textContent=t;$('msg').className='note'+(bad?' bad':'')}
function settings(){const s={...base,lib:$('s_lib').value.trim(),cell:$('s_cell').value.trim(),w_is_total:$('s_w_is_total').checked,net_width:{}};
 for(const k of['max_finger_w','max_row_width'])s[k]=Number($('s_'+k).value);
 for(const p of $('nets').value.split(/[,，]/).filter(x=>x.trim())){const i=p.lastIndexOf('=');if(i<1)throw Error('線寬格式應為 net=um：'+p);s.net_width[p.slice(0,i).trim()]=Number(p.slice(i+1))}
 return JSON.stringify(s)}
async function call(path,extra={},own){const b=own||{cdl:$('cdl').value,tech:$('tech').value,settings:settings(),top:$('top').value.trim(),note:$('note').value,place:$('place').value,strict:$('strict').checked,...extra};
 let r;try{r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)})}catch{throw Error('連不到本機程式，請確認終端機裡的程式還在執行')}
 const j=await r.json();if(!r.ok)throw Error(j.error);return j}
function fail(e){say(e.message,true);$('b_fix').hidden=!$('place').value.trim()}
async function copy(text,ok){try{await navigator.clipboard.writeText(text);say(ok)}catch{const t=el('textarea',text);t.readOnly=true;$('msg').replaceChildren('無法存取剪貼簿，請自行複製：',t);t.select()}}
function choice(id){$(id).onclick=e=>{const b=e.target.closest('button');if(b)$(id).querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b))}}
const chosen=id=>$(id).querySelector('[aria-pressed=true]').dataset.v;choice('goals');choice('times');

/* ---- 簡圖：一塊＝一段電晶體 ---- */
let info={};
function draw(p){const[x0,y0,w,h]=p.view,box=$('sim');let s=box.firstChild;const f=Math.max(w,h*1.4)/70,pad=f*1.5;
 if(!s){s=sv('svg',{role:'img','aria-label':'電晶體位置簡圖'});s.append(sv('rect',{class:'frame',fill:'none',stroke:'var(--axis)','stroke-width':1,'vector-effect':'non-scaling-stroke'}),sv('g',{class:'w'}));box.append(s)}
 s.setAttribute('viewBox',[x0-pad,-y0-h-pad,w+2*pad,h+2*pad].join(' '));
 const fr=s.querySelector('.frame');fr.setAttribute('x',x0);fr.setAttribute('y',-y0-h);fr.setAttribute('width',w);fr.setAttribute('height',h);
 s.querySelector('.w').replaceChildren(...p.wires.map(([n,a,b,c,e])=>sv('rect',{'data-n':n,x:a,y:-e,width:c-a,height:e-b,fill:'var(--wire)'})));
 const old={};s.querySelectorAll('g[data-k]').forEach(g=>old[g.dataset.k]=g);const n={};
 for(const[d,a,b,c,e]of p.boxes){n[d]=(n[d]||0)+1;const k=d+'#'+n[d];let g=old[k];delete old[k];
  if(!g){g=sv('g',{'data-k':k,'data-d':d});g.append(sv('rect',{class:'d',rx:f/5,fill:color[d]||'var(--rest)'}),sv('text',{'text-anchor':'middle','dominant-baseline':'central'},d));if(!color[d])g.lastChild.style.fill='var(--restInk)';s.append(g)}
  const m=140,r=g.firstChild,t=g.lastChild,W=c-a+2*m,H=e-b;r.setAttribute('x',a-m);r.setAttribute('y',-e);r.setAttribute('width',W);r.setAttribute('height',H);
  const up=W<H*.8,len=up?H:W,z=Math.min(f*1.5,(up?W:H)*.8,len*.92/(d.length*.62));t.setAttribute('font-size',z);t.style.display=z<f*.45?'none':'';
  t.setAttribute('transform',`translate(${(a+c)/2} ${-(b+e)/2})`+(up?' rotate(-90)':''))}
 Object.values(old).forEach(g=>g.remove())}
$('sim').onpointermove=e=>{const g=e.target.closest('g[data-d]'),t=$('tip'),on=g&&info[g.dataset.d]?info[g.dataset.d].slice(4,7):[];$('sim').querySelectorAll('.w rect').forEach(w=>w.style.fill=on.includes(w.dataset.n)?'var(--ink)':'');$('sim').querySelectorAll('g[data-d]').forEach(x=>x.classList.toggle('dim',!!g&&!mate(x.dataset.d,g.dataset.d)));
 t.hidden=!g;if(!g)return;const d=info[g.dataset.d],r=$('stage').getBoundingClientRect();if(!d){t.hidden=true;return}
 t.textContent=`${d[0]}　${d[1]==='pmos'?'PMOS':'NMOS'}\\nW ${d[2]} / L ${d[3]} um\\nD ${d[4]}　G ${d[5]}\\nS ${d[6]}　B ${d[7]}`+(d.g?`\\n${d.g[1]}：${d.g[2].join('、')}`:'');
 t.style.left=Math.max(0,Math.min(e.clientX-r.left+14,r.width-t.offsetWidth))+'px';t.style.top=(e.clientY-r.top+14)+'px'};
$('sim').onpointerleave=()=>{$('sim').querySelectorAll('.w rect').forEach(w=>w.style.fill='');$('tip').hidden=true;$('sim').querySelectorAll('.dim').forEach(x=>x.classList.remove('dim'))};
const mate=(a,b)=>a===b||(info[a]&&info[a].g&&info[a].g===info[b].g);
function kpis(list){$('kpi').replaceChildren(...list.map(([v,l,x,c])=>{const k=el('div',null,'k');k.append(el('span',l),el('b',v));if(x)k.append(el('i',x,c));return k}))}
function tabs(names,on){$('tabs').replaceChildren(...names.map(([k,n])=>{const b=el('button',n);b.dataset.v=k;b.setAttribute('aria-pressed',k===on);b.onclick=()=>show(k);return b}));show(on)}
const CAP={start:'還沒開始計算的起始擺法',live:'目前找到最好的擺法',before:'起始擺法',after:'電腦找到的擺法',real:'真正會畫進 Laker 的圖形'};
function show(k){$('tabs').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.v===k));const real=k==='real';$('real').hidden=!real;$('layers').hidden=!real;$('sim').hidden=real;$('legend').hidden=real;$('cap').textContent=CAP[k];if(!real&&pics[k])draw(pics[k])}

/* ---- 分數曲線 ---- */
function curve(h){const c=$('curve');c.hidden=h.length<2||h[h.length-1][0]<50;if(c.hidden)return;const W=c.clientWidth||600,H=120,L=36,R=56,T=10,B=22,n=h[h.length-1][0],lo=Math.min(...h.map(p=>p[1])),y0=Math.min(95,Math.floor(lo/5)*5);
 const X=v=>L+(W-L-R)*v/n,Y=v=>T+(H-T-B)*(100-v)/(100-y0),s=sv('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':`綜合分數由 100 降到 ${lo}`});
 for(const v of[100,y0]){s.append(sv('line',{x1:L,x2:W-R,y1:Y(v),y2:Y(v),stroke:'var(--line)'}),sv('text',{x:L-6,y:Y(v)+4,'text-anchor':'end','font-size':12,fill:'var(--sub)'},v))}
 let d='';h.forEach(([a,b],i)=>{d+=i?`H${X(a)}V${Y(b)}`:`M${X(a)} ${Y(b)}`});const last=h[h.length-1];
 s.append(sv('path',{d,fill:'none',stroke:'var(--c1)','stroke-width':2,'stroke-linejoin':'round'}),sv('circle',{cx:X(n),cy:Y(last[1]),r:4,fill:'var(--c1)',stroke:'var(--card)','stroke-width':2}),sv('text',{x:X(n)+9,y:Y(last[1])+4,'font-size':13,fill:'var(--ink)'},last[1]),
  sv('text',{x:W-R,y:H-4,'text-anchor':'end','font-size':12,fill:'var(--sub)'},`試過 ${nf(n)} 種`));
 const hair=sv('line',{y1:T,y2:H-B,stroke:'var(--axis)',visibility:'hidden'});s.append(hair);const read=el('span');const head=el('div','綜合分數（起始＝100，越低越好）','note');head.append('　',read);c.replaceChildren(head,s);
 s.onpointermove=e=>{const r=s.getBoundingClientRect(),v=Math.max(0,Math.min(n,((e.clientX-r.left)*W/r.width-L)/(W-L-R)*n));let q=h[0];for(const p of h)if(p[0]<=v)q=p;hair.setAttribute('x1',X(v));hair.setAttribute('x2',X(v));hair.setAttribute('visibility','visible');read.textContent=`第 ${nf(v)} 種時：${q[1]}`};
 s.onpointerleave=()=>{hair.setAttribute('visibility','hidden');read.textContent=''}}

/* ---- 看電路 ---- */
async function peek(){const id=++seq;try{const j=await call('/api/look');if(id!==seq||busy)return;look=j;info={};color={};const lg=[];let k=0;
  j.devices.forEach(d=>info[d[0]]=d);j.groups.forEach(g=>{if(g[0]==='single'||g[0]==='inv')return;k++;const c=k<=8?`var(--c${k})`:null;g[2].forEach(n=>{info[n].g=g;if(c)color[n]=c});if(c){const s=el('span',`${g[1]} ${g[2].join('、')}`);s.style.setProperty('--k',c);lg.push(s)}});
  const s=el('span',k?'其他電晶體':'電晶體'),w=el('span','金屬走線（滑到電晶體上會標出它的線）');s.style.setProperty('--k','var(--rest)');w.style.setProperty('--k','var(--wire)');$('legend').replaceChildren(...lg,s,w);
  $('about').textContent=`${j.name}：${j.devices.length} 顆電晶體`+(k?`，認出 ${k} 組需要對稱的元件`:'');
  $('sim').replaceChildren();$('real').replaceChildren();$('dls').replaceChildren();$('more').replaceChildren();$('curve').hidden=true;$('b_fix').hidden=true;say(j.changes.length?'擺法已依電路調整：\\n'+j.changes.join('\\n'):'');
  const v=j.picture.view;pics={start:j.picture};tabs([['start',j.ai?'AI 的擺法':'起始擺法']],'start');
  kpis([[nf(v[2]*v[3]/1e6),'起始面積 (um²)'],[`${nf(v[2]/1000,1)} × ${nf(v[3]/1000,1)}`,'起始大小 (um)'],[String(j.devices.length),'電晶體']])}
 catch(e){if(id===seq)fail(e)}}
let timer;for(const i of['cdl','place','tech','top','nets','s_max_finger_w','s_max_row_width','s_w_is_total'])$(i).addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(peek,500)});

/* ---- 計算 ---- */

function lock(on){busy=on;$('b_go').hidden=on;$('b_stop').hidden=!on;$('b_stop').disabled=false;document.querySelectorAll('#exs button,#goals button,#times button,#b_prompt,input,textarea').forEach(x=>x.disabled=on)}
$('b_stop').onclick=()=>{$('b_stop').disabled=true;stopping=true};let stopping=false;
$('b_go').onclick=async()=>{clearTimeout(timer);await peek();if($('msg').classList.contains('bad'))return;lock(true);stopping=false;$('b_fix').hidden=true;
 try{if($('exact').checked&&$('place').value.trim()){say('接線與檢查中…');finish(await call('/api/run'));return}
  say('正在試各種擺法…');const{id}=await call('/api/start',{goal:chosen('goals'),seconds:Number(chosen('times'))});tabs([['live','計算中']],'live');
  for(;;){await new Promise(r=>setTimeout(r,250));const j=await call('/api/job',{},{id,stop:stopping});if(j.result){finish(j.result);break}
   const s=j.state;if(!s)continue;pics.live=s.picture;draw(s.picture);curve(s.history);const v=s.picture.view,o=look.picture.view,a=v[2]*v[3]/1e6;
   kpis([[nf(s.tried),'已試過的擺法',s.done>=1?'畫圖與檢查中…':`進度 ${Math.round(s.done*100)}%`],[nf(a),'目前面積 (um²)',...delta(a,o[2]*o[3]/1e6)],[`${nf(v[2]/1000,1)} × ${nf(v[3]/1000,1)}`,'目前大小 (um)']])}}
 catch(e){fail(e)}finally{lock(false)}};
function delta(a,b){const p=Math.round((a/b-1)*100);return p<0?[`比起始小 ${-p}%`,'good']:p>0?[`比起始大 ${p}%`,'warn']:['和起始相同','']}
function finish(j){improve=j.improve;const r=j.report,s=r.stats,o=r.optimize,v=r.verify;
 const ok=v?v.drc_clean&&v.lvs_match:null,chk=v?[ok?'✓ 通過':'✕ 有問題','DRC／LVS 自我檢查',ok?'規則無違規，連線與電路一致':[v.drc_clean?'':'DRC '+JSON.stringify(v.drc_violations),v.lvs_match?'':'LVS '+v.lvs_messages.join('；')].join(' '),ok?'good':'bad']:['未檢查','DRC／LVS 自我檢查','安裝 klayout 後會自動檢查','warn'];
 if(o){const d=delta(o.after.wire_um,o.before.wire_um);d[0]=d[0].replace('小','短').replace('大','長');pics=r.pictures;
  kpis([[nf(o.tried),'試過的擺法'],[nf(o.after.area_um2),'面積 (um²)',...delta(o.after.area_um2,o.before.area_um2)],[nf(o.after.wire_um),'總線長 (um)',...d],chk]);curve(o.history);
  say(o.improved?'完成。':'完成。起始擺法就是找到最好的，沒有更動。')}
 else{pics={after:look.picture};kpis([[nf(s.area_um2),'面積 (um²)'],[`${nf(s.width_um,1)} × ${nf(s.height_um,1)}`,'大小 (um)'],chk]);say('完成，完全照 AI 的擺法。')}
 $('real').replaceChildren(document.importNode(new DOMParser().parseFromString(j.svg,'image/svg+xml').documentElement,true));
 $('layers').replaceChildren(...[...$('real').querySelectorAll('g[data-layer]')].map(g=>{const l=el('label'),c=el('input');c.type='checkbox';c.checked=true;c.onchange=()=>g.style.display=c.checked?'':'none';l.append(c,' '+g.dataset.layer);return l}));
 $('sim').replaceChildren();tabs([...(o?[['before','計算前']]:[]),['after',o?'計算後':'擺法'],['real','完整版圖']],'after');
 urls.forEach(URL.revokeObjectURL);urls=[];$('dls').replaceChildren();
 const names={tcl:'下載 Laker 腳本',gds:'下載 GDS',imp:'下載 GDS 匯入腳本'};
 const dl=(n,parts,label,main)=>{const a=el('a',label,'dl'+(main?' main':'')),u=URL.createObjectURL(new Blob(parts));urls.push(u);a.href=u;a.download=n;a.title=n;$('dls').append(a)};
 for(const[n,b]of Object.entries(j.files))dl(n,[Uint8Array.from(atob(b),c=>c.charCodeAt(0))],n.endsWith('_import_gds.tcl')?names.imp:n.endsWith('.gds')?names.gds:names.tcl,n===r.cell+'.tcl');
 dl(r.cell+'_placement.txt',[r.plan],'下載擺法文字');const ib=el('button','複製結果請 AI 改進');ib.onclick=()=>copy(improve,'已複製。貼給 AI，再把回覆貼到「用 AI 的擺法當起點」');$('dls').append(ib);
 const m=$('more');m.replaceChildren(el('p',`在 Laker 的 Tcl 訊息列輸入：source ${r.cell}.tcl`,'note'),el('p','檢查用的是製程檔裡的規則，投片前仍須跑正式的 DRC／LVS。','note'));
 if(r.warnings.length){const u=el('ul',null,'warn');r.warnings.forEach(w=>u.append(el('li',w)));m.append(u)}
 if(r.floorplan.length){const t=el('table'),h=el('tr'),q=el('div',null,'scroll');['AI 的區塊','要求 x y w h (%)','實際 (%)','中心偏差 (%)'].forEach(x=>h.append(el('th',x)));t.append(h);r.floorplan.forEach(b=>{const z=el('tr');[b.block,b.want.join('  '),(b.got||['無']).join('  '),(b.center_off||['無']).join('  ')].forEach(x=>z.append(el('td',x)));t.append(z)});q.append(t);m.append(q)}}

$('b_prompt').onclick=async()=>{try{copy((await call('/api/prompt')).prompt,'提示詞已複製，貼給 AI 後把整段回覆貼到下方')}catch(e){fail(e)}};
$('b_fix').onclick=async()=>{try{const j=await call('/api/prompt',{error:$('msg').textContent});$('b_fix').hidden=true;copy(j.prompt,'已複製錯誤與擺法，貼給 AI 修正')}catch(e){fail(e)}};
$('cdlf').onchange=async e=>{const f=e.target.files[0];if(!f)return;$('cdl').value=await f.text();$('place').value='';$('top').value='';$('exs').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',false));e.target.value='';peek()};
$('techf').onchange=async e=>{if(e.target.files[0]){$('tech').value=await e.target.files[0].text();peek()}};
fetch('/api/example').then(r=>r.json()).then(j=>{$('tech').value=j.tech;base=JSON.parse(j.settings);base.cell='';for(const k of['lib','max_finger_w','max_row_width'])$('s_'+k).value=base[k];$('s_w_is_total').checked=base.w_is_total;$('nets').value='VDD=1, VSS=1';
 j.examples.forEach((x,i)=>{const b=el('button',x.name);b.dataset.v=x.id;b.onclick=()=>{$('exs').querySelectorAll('button').forEach(q=>q.setAttribute('aria-pressed',q===b));$('cdl').value=x.cdl;$('place').value=x.place;$('d_ai').open=!!x.place;$('top').value='';$('s_cell').value='';peek()};$('exs').append(b);if(!i)b.click()})});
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

RESOURCES["examples/comparator.cdl"] = """\
* 動態比較器（StrongARM）+ SR latch + 時脈緩衝
.SUBCKT INVX A Y VDD VSS
MP Y A VDD VDD pch W=2u L=0.18u
MN Y A VSS VSS nch W=1u L=0.18u
.ENDS
.SUBCKT NAND2 A B Y VDD VSS
MP1 Y A VDD VDD pch W=2u L=0.18u
MP2 Y B VDD VDD pch W=2u L=0.18u
MN1 Y A X VSS nch W=2u L=0.18u
MN2 X B VSS VSS nch W=2u L=0.18u
.ENDS
.SUBCKT comparator INP INN CLK OUTP OUTN VDD VSS
MT TAIL CK VSS VSS nch W=8u L=0.18u NF=4
MI1 XP INP TAIL VSS nch W=8u L=0.35u NF=4
MI2 XN INN TAIL VSS nch W=8u L=0.35u NF=4
MC1 SN SP XP VSS nch W=4u L=0.18u NF=2
MC2 SP SN XN VSS nch W=4u L=0.18u NF=2
MP1 SN SP VDD VDD pch W=4u L=0.18u NF=2
MP2 SP SN VDD VDD pch W=4u L=0.18u NF=2
MR1 SN CK VDD VDD pch W=2u L=0.18u
MR2 SP CK VDD VDD pch W=2u L=0.18u
MR3 XP CK VDD VDD pch W=1u L=0.18u
MR4 XN CK VDD VDD pch W=1u L=0.18u
XB1 CLK CKB VDD VSS INVX
XB2 CKB CK VDD VSS INVX M=2
XN1 SN OUTN OUTP VDD VSS NAND2
XN2 SP OUTP OUTN VDD VSS NAND2
.ENDS
"""

RESOURCES["examples/inv_place.txt"] = """\
NOTE 反相器：PMOS 在上、NMOS 在下，左進右出
ROW P : MP
ROW N : MN
NET VDD 0.6
NET VSS 0.6
PIN A left
PIN Y right
"""

RESOURCES["examples/ota_place.txt"] = """\
好的，以下是我的擺法。輸入對採 2D 同心排列：

```
NOTE 輸入對 2D 同心排列；TAIL 與偏壓電流鏡放正下方
ROW P1 : M3 M4 M4 M3 M3 M4 M4 M3 | M5*8
ROW N1 : _ M1 M2 M2 M1 _
ROW N2 : _ M2 M1 M1 M2 _
ROW N3 : (M6 XBIAS/MB1 M6 XBIAS/MB2)*2 M6*4
NET VDD 1.0
NET VSS 1.0
PIN INP left
PIN INN left
PIN OUT right
```
這樣 TAIL 最短。
"""

RESOURCES["examples/ota_block.txt"] = """\
ASPECT 1:1
BLOCK load  x=0  y=0  w=50 h=25 : M3 M4 M4 M3 M3 M4 M4 M3
BLOCK out_p x=55 y=0  w=45 h=25 : M5*8
BLOCK input x=10 y=30 w=30 h=40 : _ M1 M2 M2 M1 _ / _ M2 M1 M1 M2 _
BLOCK bias  x=0  y=75 w=35 h=25 : (XBIAS/MB1 XBIAS/MB2)*2
BLOCK out_n x=50 y=75 w=50 h=25 : M6*8
NET VDD 1.0
NET VSS 1.0
PIN INP left 45%
PIN INN left 55%
PIN OUT right 50%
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

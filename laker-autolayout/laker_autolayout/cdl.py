"""CDL 網表解析與展平（MOS）。長度一律用整數 nm。"""
import ast
import operator
import re
from collections import namedtuple

from . import LayoutError

Mos = namedtuple("Mos", "name d g s b model type w l nf")  # w = 總寬度, nf = 總 finger 數
Circuit = namedtuple("Circuit", "name ports devices notes")

_SUFFIX = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6,
           "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
_NUM = re.compile(r"(?<![\w.])(\d+\.?\d*(?:e[+-]?\d+)?|\.\d+(?:e[+-]?\d+)?)(meg|[tgkmunpfa])?[a-z]*(?!\w)", re.I)
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.USub: operator.neg, ast.UAdd: operator.pos}
_NAME_OK = re.compile(r"^[A-Za-z0-9_.$!<>\[\]/:#+\-|]+$")


def evaluate(text, params):
    """計算 '0.5u'、'wn*2' 這類數值；只允許四則運算。"""
    src = text.strip().strip("'\"{}").lower()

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
    """切 token；'$' 之後是 CDL 註解屬性，'a = b' 併成 'a=b'。"""
    line = re.sub(r"\s*=\s*", "=", line)
    toks = re.findall(r"(?:[^\s'\"]|'[^']*'|\"[^\"]*\")+", line)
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
    """回傳 (subckts, globals, params)。subckt 以小寫名稱為 key。"""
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
    """沒有被別人呼叫的 subckt；若不只一個取最後一個。"""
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
    """解析並展平。models: {model 名稱: 'nmos'|'pmos'}。

    net / port 名稱預設不分大小寫（SPICE 慣例）；統一成 port 或第一次出現的寫法。
    """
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
                    kv["m"] = "(%s)*%d" % (kv.pop("mult", kv.get("m", "1")).strip("'\"{}"), mult)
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

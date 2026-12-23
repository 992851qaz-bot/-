"""Plan：由 AI（或內建規則）產生、使用者可修改的擺放計畫。

plan 只決定「怎麼擺」，不能改電路：驗證會確認每顆元件剛好出現一次、
同一列的 type 與 bulk 相同，finger 拆分後總 W 不變。
"""
import copy
import re
from collections import OrderedDict, namedtuple

from . import LayoutError

SIDES = ("top", "bottom", "left", "right", "any")
PATTERNS = ("sequential", "interdigitated", "common_centroid")
_SUPPLY = re.compile(r"^(a|d|p|io)?(vdd|vss|vcc|vee|gnd|pwr)[\w!]*$", re.I)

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
    """舊版或手寫 plan 可省略的欄位補預設值（不改原物件）。"""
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
    """補預設值並檢查型別。"""
    if not isinstance(data, dict):
        raise LayoutError("設定必須是 JSON 物件")
    bad = [k for k in data if k not in DEFAULTS and not k.startswith("_")]
    if bad:
        raise LayoutError("不認得的設定：%s（可用：%s）" % (", ".join(bad), ", ".join(DEFAULTS)))
    s = dict(DEFAULTS)
    s.update({k: v for k, v in data.items() if not k.startswith("_")})
    for k, v in s.items():
        want = type(DEFAULTS[k])
        ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 if want is float \
            else isinstance(v, want)
        if not ok:
            raise LayoutError("設定 %s 的值不正確：%r" % (k, v))
    for n, w in s["net_width"].items():
        if not isinstance(w, (int, float)) or isinstance(w, bool) or w <= 0:
            raise LayoutError("net_width.%s 必須是正數（um）" % n)
    for k in ("lib", "cell"):
        if s[k] and not re.match(r"^[A-Za-z0-9_\-]+$", s[k]):
            raise LayoutError("設定 %s 只能用英數字、底線與減號" % k)
    if not s["lib"]:
        raise LayoutError("設定 lib 不可空白")
    for k in ("tech_file", "attach_lib"):
        if re.search(r"[{}\\\r\n]", s[k]):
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
    """不用 AI 的內建規劃：辨識差動對、電流鏡、交叉耦合對。"""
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
            groups.append({"name": "%s_%s" % (kind, "_".join(re.sub(r"\W", "_", m.name) for m in members)),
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
            rows.append({"name": "%s_%s_%d" % (typ, re.sub(r"\W", "_", bulk), i + 1), "groups": c})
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
    """members: [(device, finger 數)] → 元件順序。"""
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
    """驗證 plan 並展開成每列的 finger 序列。回傳 (rows, net_width_nm, pins, warnings)。"""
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
    """把（可能是用草稿電路開的）plan 套用到實際 CDL。回傳 (新 plan, 調整說明)。

    保留 plan 的意圖，只修正和實際電路對不上的地方；每項調整都會列出來。
    """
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

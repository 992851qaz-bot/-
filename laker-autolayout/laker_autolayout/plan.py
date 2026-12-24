"""擺法文字：由語言模型（或人）寫、工程師貼進工具的擺放描述。

    ROW P : M3 M4 M4 M3 | M5*8        一行 ROW 是一列電晶體，由上到下、由左到右，和畫面相同
    ROW N : _ M1 M2 M2 M1 _ + M6*4    一個名稱 = 一根 finger
    NET VDD 1.0                       線寬 um
    PIN INP left 40%                  出 pin 的邊與沿該邊的位置
    ROW N : @25% M1*4 @75% M2*4       @ 之後的群組，中心放在該列寬度的比例位置
    BLOCK in x=30 y=40 w=40 h=20 : M1 M2 M2 M1 / M2 M1 M1 M2      平面圖比例（與 ROW 擇一）
    ASPECT 1:1                        希望的整體寬:高
    NOTE 說明文字

擺法只決定怎麼擺，不能改電路：每顆元件的總 W 固定，finger 寬 = 總 W / 出現次數。
"""
import math
import re
from collections import Counter, OrderedDict, namedtuple

from . import LayoutError

SIDES = ("top", "bottom", "left", "right", "any")
MAX_FINGERS = 50000
_SUPPLY = re.compile(r"^(a|d|p|io)?(vdd|vss|vcc|vee|gnd|pwr)[\w!]*$", re.I)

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


def _spread(items):
    """依比例均勻交錯：[(x, 個數)] → 序列。"""
    slots = [((2 * k + 1) / (2.0 * n), i, d) for i, (d, n) in enumerate(items) for k in range(n)]
    return [d for _, _, d in sorted(slots, key=lambda s: s[:2])]


def centroid(items):
    """左右對稱排列；最多一個成員可以是奇數個。"""
    odd = [d for d, n in items if n % 2]
    half = _spread([(d, n // 2) for d, n in items if n // 2])
    return half + odd + half[::-1]


MATCHED = ("diff", "cross", "mirror", "twin")


def analyze(circuit):
    """從連線關係認出電路結構。回傳 [(種類, [元件])]，每顆元件剛好出現一次。

    種類：diff 差動對、cross 交叉耦合對、mirror 電流鏡、twin 同尺寸同控制的對稱元件（預充電開關、電流源）、
    inv 反相器、single 單獨元件。MATCHED 裡的種類需要對稱擺放。
    """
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
    """匹配群組的 finger 數：每根 finger 同寬（電流鏡依比例），盡量全為偶數以便左右對稱。"""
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
    """沒有擺法文字時的起始擺法：匹配元件左右對稱，PMOS 在上、NMOS 在下，依寬度分列。"""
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
    """Plan → 擺法文字。"""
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
    return "\n".join(out) + "\n"


_WIDE = {ord(a): b for a, b in zip("：｜＊（）＋＿，、×　＠％／＝", ":|*()+_,,* @%/=")}
_KEY = re.compile(r"^(ROW|BLOCK|ASPECT|NET|PIN|NOTE)\b[ \t]*:?(.*)$", re.I)


def _lines(text):
    """從模型的回覆中取出擺法。有 ``` 區塊就用最後一個含 ROW / BLOCK 的；否則只看關鍵字開頭的行。
    回傳 [(行號, 內容)], 是否嚴格（區塊內不認得的行要報錯）。"""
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
    good = [b for b in blocks if any(re.match(r"\W*(ROW|BLOCK)\b", ln, re.I) for _, ln in b)]
    return (good[-1], True) if good else (rows, False)


def _ratio(text, what):
    """'30%' / '30' / '0.3' → 0.3。"""
    m = re.match(r"^(\d+\.?\d*|\.\d+)(%?)$", text.strip())
    v = float(m[1]) if m else -1.0
    if m and not (v <= 1 and "." in m[1] and not m[2]):
        v /= 100.0
    if not 0 <= v <= 1:
        raise LayoutError("%s 的比例要在 0%% ~ 100%% 之間：%s" % (what, text))
    return float(v)


def _block(body, names):
    """BLOCK 名稱 x= y= w= h= : 內容；也接受四個數字，或 x=30-70 這種範圍。"""
    head, colon, rest = body.partition(":")
    words = head.replace(",", " ").split()
    usage = "BLOCK 的格式是  BLOCK 名稱 x=30 y=40 w=40 h=20 : 元件 …（百分比，x y 是左上角）"
    if not colon or len(words) < 2:
        raise LayoutError(usage)
    text = " ".join(words[1:])
    num = r"(?:\d+\.?\d*|\.\d+)\s*%?"
    pairs = re.findall(r"(?i)\b([xywh])\s*=\s*(%s)(?:\s*[-~]\s*(%s))?" % (num, num), text)
    left = re.sub(r"(?i)\b[xywh]\s*=\s*%s(?:\s*[-~]\s*%s)?" % (num, num), "", text).strip()
    raw = {}
    if pairs:
        if left or len({k.lower() for k, _, _ in pairs}) != len(pairs):
            raise LayoutError(usage)
        for k, a, b in pairs:
            raw[k.lower()] = (a, b)
    else:
        if not re.match(r"^%s(\s+%s){3}$" % (num, num), text):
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
    for part in re.split(r"\s/\s|\s/$|^/\s", rest + " "):      # 元件名稱本身可含 /，所以要有空白
        gs = _sequence(part, names, str.lower)
        if any(g.at is not None for g in gs):
            raise LayoutError("BLOCK 裡不能再用 @")
        if gs:
            lines.append(gs)
    if not lines:
        raise LayoutError("區塊 %s 沒有元件" % words[0])
    return Block(words[0], out["x"], out["y"], out["w"], out["h"], lines)


def _sequence(body, names, fold):
    """ROW 的內容 → [Group]。names: 已知元件名稱（用來分辨名稱裡的特殊字元）。"""
    body = re.sub(r"@\s*=?\s*(\d+\.?\d*|\.\d+)\s*(%?)", r" @\1\2 ", body)
    body = re.sub(r"\s*\*\s*(?=\d+(?:[\s|)(+,]|$))", "*", body.replace(",", " "))
    toks = []
    for word in body.split():
        base = re.sub(r"\*\d+$", "", word)
        if fold(base) in names:
            toks.append(word)
        else:
            for t in re.split(r"([|()])", word):
                sub = [x for x in re.split(r"(\+)", t) if x]
                known = all(x == "+" or fold(re.sub(r"\*\d+$", "", x)) in names for x in sub)
                toks += sub if known else [t]             # 名稱本身可能含 +，認得才拆
    stack, last = [[]], None                 # last: 剛關閉的括號長度，後面可接 *n
    for t in toks:
        m = re.match(r"^\*(\d+)$", t)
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
            m = None if t in ("|", "+", "_") else re.match(r"^(.*)\*(\d+)$", t)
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
    """擺法文字 → Plan。所有錯誤一次列出，方便整段貼回給模型修正。"""
    if not text.strip():
        raise LayoutError("擺法文字是空的")
    lines, strict = _lines(text)
    names = {d.name.lower() for d in circuit.devices}
    rows, nets, pins, notes, errors = [], OrderedDict(), OrderedDict(), [], []
    blocks, aspect = [], None
    for no, raw in lines:
        line = raw.translate(_WIDE).strip()
        line = re.sub(r"^(?:[-*•]\s+)", "", line).strip("`").strip()
        if not line or line.startswith("#"):
            continue
        m = _KEY.match(line)
        if not m:
            if strict:
                errors.append("第 %d 行：看不懂「%s」，每行要用 ROW / NET / PIN / NOTE 開頭" % (no, raw.strip()[:60]))
            continue
        key, body = m[1].upper(), m[2].strip()
        if key == "NOTE":
            notes.append(re.sub(r"(?i)^.*?NOTE\s*[:：]?\s*", "", raw.strip(), count=1))
            continue
        body = re.split(r"\s#", " " + body)[0].strip()
        try:
            if key == "ROW":
                a, colon, b = body.partition(":")
                if not colon or not a.strip():      # 允許省略名稱：ROW: M1 M2
                    if re.match(r"(?i)ROW\s*:", line):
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
                m = re.match(r"^=?\s*(\d+\.?\d*)(?:\s*[:/xX]\s*(\d+\.?\d*))?$", body)
                v = float(m[1]) / float(m[2] or 1) if m and float(m[2] or 1) else 0
                if not 0.05 <= v <= 20:
                    raise LayoutError("ASPECT 的格式是  ASPECT 寬:高，例如 1:1")
                aspect = v
            elif key == "NET":
                m = re.match(r"^(\S+?)[\s:=]+([\d.]+)\s*(?:um|u|µm)?$", body, re.I)
                if not m or not re.match(r"^(\d+\.?\d*|\.\d+)$", m[2]) or float(m[2]) <= 0:
                    raise LayoutError("NET 的格式是  NET 名稱 線寬um")
                nets[m[1]] = float(m[2])
            else:
                m = re.match(r"^(\S+?)[\s:=]+([a-zA-Z]+)(?:[\s@=]+([\d.]+\s*%?))?$", body)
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
        raise LayoutError("\n".join(errors))
    return Plan(rows, nets, pins, notes, tuple(blocks), aspect)


def _fold(groups, k):
    """把一行 finger 依序折成 k 行，保留群組界線與標記。"""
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
    """BLOCK 平面圖 → ROW。回傳 (rows, 說明)。

    沒有用 / 分行的區塊，依要求的寬高比自動決定折成幾行；高度相近、左右不重疊、
    同 type 同 bulk 的行併成同一列，並用 at 記住水平位置。
    """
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
    """把某元件的 finger 數從 have 改成 want，盡量維持左右對稱：由外側輪流增減。"""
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
    """把擺法套用到實際 CDL。回傳 (新 Plan, 調整說明)。

    strict=True 時任何對不上的地方都報錯（一次列完）；否則保留意圖、只修對不上的部分並逐項說明。
    """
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
        raise LayoutError("\n".join(notes))
    return Plan(rows, nets, pins, plan.notes, (), plan.aspect), info + notes


def resolve(plan, circuit, tech, cfg):
    """adapt() 之後的 Plan → 引擎輸入 (rows 由下到上, 線寬 nm, pins, warnings)。"""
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

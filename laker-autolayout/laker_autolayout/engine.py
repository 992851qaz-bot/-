"""擺放與接線引擎（整數 nm，構造即正確）。

每列電晶體下方是 gate 通道、上方是 source/drain/bulk 通道：
  M1 直向：每個端點一條專屬欄位，拉到自己 net 的 track
  M2 橫向：通道內的 track，left-edge 演算法分配，通道高度依需要增加
  M3 直向：連接同一 net 在不同通道的 track
因為通道高度可以長、M3 欄位可以往外加，所以每條 net 一定接得完。
"""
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
    """最小寬度 w，使每個 (size, enc) 置中後兩側都有 enc。"""
    w = _up(base, g)
    while any(_center(0, w, s, g) < e or w - _center(0, w, s, g) - s < e for s, e in needs):
        w += g
    return w


def _array(lo, hi, size, space, enc, g):
    """在 [lo, hi] 內放得下的 contact/via 起點，整組置中。"""
    n = max(1, (hi - lo - 2 * enc + space) // (size + space))
    total = n * size + (n - 1) * space
    start = _center(lo, hi, total, g)
    return [start + i * (size + space) for i in range(n)]


def _orient(fingers):
    """決定每個 finger 的左右方向與是否與前一個共用擴散區，使斷開數最少。
    回傳 [(left_net, right_net, shared)]。"""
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
    """rows / widths / pins 來自 plan.resolve()。"""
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
            """若撐到下一個可插位置就會超過距離，就在這裡插。"""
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
            """斷開處的寬度；要放 dummy poly 時保證兩側到擴散區都合法。"""
            f = next((f for f in want if f is not None and f.dummy), None)
            return (base, None) if f is None else (max(base, _up(2 * dsp + f.l, g)), f)
        start = None
        first = fingers[0]
        w0, df = dummy_gap(tgap, first)
        if df:
            strip(x - tgap + w0 - dsp - df.l, df)
            x += w0 - tgap
        for i, (f, (left, right, shared)) in enumerate(zip(fingers, orient)):
            tap_here = (f.tap and i > 0) or want_tap(i, x)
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

    # 各列水平置中：讓匹配元件對齊中線
    full = max(p["x1"] for p in placed)
    shift = [(full - p["x1"]) // 2 // g * g for p in placed]
    for p, dx in zip(placed, shift):
        p["w"] = p["x1"]
        p["x1"] += dx
        p["taps"] = [a + dx for a in p["taps"]]
        p["gates"] = [(a + dx, f) for a, f in p["gates"]]
        p["cols"] = [(a + dx, w, n) for a, w, n in p["cols"]]
        p["actives"] = [(a + dx, b + dx, w) for a, b, w in p["actives"]]
        p["dummies"] = [(a + dx, ln, w) for a, ln, w in p["dummies"]]
    terms = defaultdict(list, {n: [(c, a + shift[c // 2]) for c, a in v] for n, v in terms.items()})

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
        """M1 欄位與 track 交會處放 via1，回傳 M1 需要到達的 y。"""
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
        "row_widths_um": {p["name"]: p["w"] / 1000.0 for p in placed},
        "shapes": sum(len(v) for v in L.shapes.values()),
    }
    return L

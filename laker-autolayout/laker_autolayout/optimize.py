"""擺放最佳化：模擬退火（simulated annealing）。

每一種候選擺法都真的呼叫引擎擺放並接完線，用真實的面積與線長評分，不用估計公式。
匹配元件（差動對、電流鏡、交叉耦合對）是一個整體，移動時內部的對稱排列永遠不會被拆開；
要變只能換成另一種同樣對稱的排法。
"""
import math
import random
import time
from collections import Counter, namedtuple

from . import engine, plan as planmod

# variants: [[每行的 Group], ...]；tied: 多行時必須上下相鄰並對齊；want: AI 指定的中心 (x, y) 或 None
Unit = namedtuple("Unit", "kind variants tied want")

GOALS = {"balanced": (1.0, 1.0), "area": (1.8, 0.4), "wire": (0.5, 1.7)}     # (面積權重, 線長權重)


def _pair_variants(members, counts, tech):
    """匹配群組的各種對稱排法：一列或兩列、finger 數加倍、誰在外側。"""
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
    """單獨元件可以改 finger 數；finger 多的可以拆成兩列。"""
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
    """AI 的擺法 → 單元與起始排列。含多顆元件的群組原樣保留，單一元件可以調整。"""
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
    """起始排列：PMOS 在上，依寬度分列；兩行的單元各佔相鄰兩列。"""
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
        """回傳最佳 Plan；找不到比起點更好的就回傳起點。"""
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
        """[(試過的擺法數, 綜合分數)]，起始擺法 = 100，越低越好。"""
        return [[n, round(100.0 * c / self.base_cost, 1)] for n, c in self.history]

    def picture(self, state):
        return picture(self._measure(self._engine_rows(state)))


def picture(m):
    """簡圖：外框與每段電晶體的位置（nm，y 向上）。"""
    return {"view": [m["x0"], m["y0"], m["w"], m["h"]], "boxes": engine.boxes(m["placed"]), "wires": engine.wires(m)}

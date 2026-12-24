import copy
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from laker_autolayout import LayoutError, cdl, engine, export, flow, plan as P, prompt, verify  # noqa: E402
from laker_autolayout.tech import Tech  # noqa: E402

TECH = json.load(open(os.path.join(ROOT, "tech", "demo180.json"), encoding="utf-8"))
OTA = open(os.path.join(ROOT, "examples", "ota.cdl"), encoding="utf-8").read()
LOGIC = open(os.path.join(ROOT, "examples", "logic.cdl"), encoding="utf-8").read()
kdb = pytest.importorskip("klayout.db")


def build(text, tech=None, plan=None, **cfg):
    tech = tech or Tech(TECH)
    cfg = P.settings(cfg)
    c = flow.load_circuit(text, tech, cfg)
    pl = plan or P.heuristic(c, tech, cfg)
    rows, widths, pins, _ = P.resolve(pl, c, tech, cfg)
    return c, tech, cfg, pl, engine.generate(c, tech, rows, widths, pins)


def check(text, tech=None, plan=None, **cfg):
    c, tech, cfg, pl, lay = build(text, tech, plan, **cfg)
    data = export.gds(lay, tech, "t")
    assert verify.drc(data, "t", tech) == {}
    ok, msgs, _ = verify.lvs(data, "t", c, tech)
    assert ok, msgs
    return lay


@pytest.mark.parametrize("text", [OTA, LOGIC])
def test_examples_clean(text):
    check(text)
    check(text, max_finger_w=1.0, max_row_width=8.0, net_width={"VDD": 2.0, "VSS": 1.5})


def rand_cdl(r):
    nets = ["n%d" % i for i in range(r.randint(1, 8))]
    pool = nets + ["A", "B", "VDD", "VSS"]
    lines = [".SUBCKT t A B VDD VSS"]
    for i in range(r.randint(1, 14)):
        t = r.choice(["nch", "pch"])
        nf = r.randint(1, 5)
        w = r.choice([0.42, 0.5, 1, 1.505, 3]) * nf
        lines.append("M%d %s %s %s %s %s W=%.3fu L=%su NF=%d" % (
            i, r.choice(pool), r.choice(pool), r.choice(pool), "VDD" if t == "pch" else "VSS", t, w,
            r.choice(["0.18", "0.185", "0.35", "1", "2.5"]), nf))
    return "\n".join(lines + [".ENDS"])


def spice_up(pl, c, r):
    """隨機打開 dummy、強制 tap 與 pin 位置。"""
    rows = [(n, [g._replace(dummy=r.random() < 0.5, tap=r.random() < 0.3) for g in gs]) for n, gs in pl.rows]
    rows = [(n, [g._replace(at=round(r.random(), 3)) if r.random() < 0.3 else g for g in gs]) for n, gs in rows]
    return pl._replace(rows=rows, pins={p: (r.choice(P.SIDES), r.choice([None, round(r.random(), 3)])) for p in c.ports})


def rand_tech(r):
    t = copy.deepcopy(TECH)
    for k, v in t["rules"].items():
        if k not in ("tap_max_distance", "poly_width"):
            t["rules"][k] = round(max(1, round(v * r.uniform(0.4, 1.9) / 0.005)) * 0.005, 3)
    t["rules"]["tap_max_distance"] = 1000
    return Tech(t)


@pytest.mark.parametrize("seed", range(int(os.environ.get("FUZZ_FROM", "0")), int(os.environ.get("FUZZ", "60"))))
def test_fuzz(seed):
    r = random.Random(seed)
    tech = Tech(TECH) if seed % 2 else rand_tech(r)
    text = rand_cdl(r)
    cfg = P.settings({"max_row_width": r.choice([5.0, 40.0]), "net_width": {"VDD": r.choice([0.3, 1.0, 3.0])}})
    c = flow.load_circuit(text, tech, cfg)
    pl = P.heuristic(c, tech, cfg)
    if seed % 4 > 1:
        pl = spice_up(pl, c, r)
    try:
        pl = P.adapt(P.parse(P.dump(pl), c), c, tech, cfg)[0]
        rows, widths, pins, _ = P.resolve(pl, c, tech, cfg)
        lay = engine.generate(c, tech, rows, widths, pins)
    except LayoutError as e:
        assert re.search("最小寬度|diff_min_area|太小或不在格點", str(e))      # 規則隨機放大時的合理拒絕
        pytest.skip(str(e))
    data = export.gds(lay, tech, "t")
    bad = verify.drc(data, "t", tech)
    if any("tap 間距" in w for w in lay.warnings):               # 匹配群組太寬：引擎已明確警告
        bad = {k: v for k, v in bad.items() if "tap 太遠" not in k}
    assert bad == {}, text
    ok, msgs, net = verify.lvs(data, "t", c, tech)
    assert ok, (msgs, text)


def test_long_device_gets_inner_taps():
    lay = check(".SUBCKT t D G VSS\nM1 D G VSS VSS nch W=100u L=2u NF=50\n.ENDS")
    assert not lay.warnings


# ---- 驗證器必須抓得到故意弄壞的版圖 ----
def broken(mutate):
    c, tech, _, _, lay = build(OTA)
    mutate(lay)
    data = export.gds(lay, tech, "t")
    return verify.drc(data, "t", tech), verify.lvs(data, "t", c, tech)


@pytest.mark.parametrize("layer", ["via1", "via2", "m3", "m2", "m1", "contact", "poly", "diff", "nwell"])
def test_missing_shape_is_caught(layer):
    d, (ok, _, _) = broken(lambda lay: lay.shapes[layer].clear())
    assert d or not ok


def test_open_short_and_swap_are_caught():
    def cut(lay):
        n = lay.shapes["m3"][0][4]
        lay.shapes["via2"] = [s for s in lay.shapes["via2"] if s[4] != n]
    assert not broken(cut)[1][0]
    x0, y0, x1, y1 = build(OTA)[4].bbox()
    assert not broken(lambda lay: lay.rect("m2", x0, y0, x1, y1))[1][0]

    def swap(lay):
        lay.labels = [(k, x, y, {"INP": "INN", "INN": "INP"}.get(n, n)) for k, x, y, n in lay.labels]
    assert not broken(swap)[1][0]


def test_wrong_size_and_spacing_are_caught():
    c, tech, _, _, lay = build(OTA)
    data = export.gds(lay, tech, "t")
    wrong = c._replace(devices=[d._replace(w=d.w * 2) if d.name == "M5" else d for d in c.devices])
    assert not verify.lvs(data, "t", wrong, tech)[0]

    def near(lay):
        a = max(lay.shapes["m2"], key=lambda s: s[3])
        lay.rect("m2", a[0], a[3] + 50, a[2], a[3] + 500)
    assert "m2 間距" in broken(near)[0]


# ---- Laker Tcl ----
def run_tcl(tmp_path, env=None, **cfg):
    if not shutil.which("tclsh"):
        pytest.skip("沒有 tclsh")
    c, tech, cfg, _, lay = build(OTA, lib="L", **cfg)
    f = tmp_path / "a.tcl"
    f.write_text(export.tcl(lay, tech, cfg, "ota_auto"), encoding="utf-8")
    assert f.read_text(encoding="utf-8").isascii()
    e = dict(os.environ, LC_ALL="C.UTF-8", **(env or {}))
    p = subprocess.run(["tclsh", os.path.join(ROOT, "tests", "mock_laker.tcl"), str(f)],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e)
    return p.returncode, p.stdout.decode(), p.stderr.decode(), lay, tech


def test_tcl_draws_exactly_the_layout(tmp_path):
    rc, out, err, lay, tech = run_tcl(tmp_path)
    assert rc == 0, err
    got = sorted((m[0], tuple(round(float(v) * 1000) for v in m[1:])) for m in
                 re.findall(r"RECT (\S+) drawing \((\S+),(\S+)\) \((\S+),(\S+)\)", out))
    want = sorted((tech.layers[k]["name"], s[:4]) for k, v in lay.shapes.items() for s in v)
    assert got == want
    assert {ln.split()[-1] for ln in out.splitlines() if ln.startswith("TEXT")} == {n for *_, n in lay.labels}
    assert "SAVED" in out


def test_tcl_never_saves_on_failure(tmp_path):
    rc, out, err, *_ = run_tcl(tmp_path, {"CELL_EXISTS": "1"})
    assert rc and "RECT" not in out and "SAVED" not in out
    rc, out, err, *_ = run_tcl(tmp_path, {"BAD_LAYER": "MET2"})
    assert rc and "SAVED" not in out


def test_tcl_new_lib(tmp_path):
    rc, out, err, *_ = run_tcl(tmp_path, create_lib=True, tech_file="/pdk/my tech.tf")
    assert rc == 0 and "NEWLIB" in out and "my tech.tf" in out


# ---- CDL ----
def models():
    return Tech(TECH).models


def test_cdl_flatten():
    c = cdl.load(LOGIC, models())
    d = {x.name: x for x in c.devices}
    assert c.name == "and2" and len(d) == 10
    assert (d["XI2/MP"].w, d["XI3/MP"].w, d["XI3/MP"].nf) == (3000, 6000, 3)
    assert d["XI1/MN"].b == "VSS" and d["XI1/MN"].d == "Y1"
    assert cdl.load(OTA, models()).devices[-2].w == 24000


@pytest.mark.parametrize("body,msg", [
    ("M1 a b c d nch W=1u", "缺少 W 或 L"), ("M1 a b c d foo W=1u L=1u", "models"), ("R1 a b 1k", "不支援的元件"),
    ("X1 a b nosub", "未定義"), ("X1 a t", "遞迴|接了"), ("M1 a b c d nch W=ww L=1u", "無法計算"),
    ("M1 a b c d nch W=1u L=1u NF=1.5", "正整數"), ("M1 a b{x c d nch W=1u L=1u", "字元")])
def test_cdl_errors(body, msg):
    with pytest.raises(LayoutError, match=msg):
        cdl.load(".SUBCKT t a b\n%s\n.ENDS" % body, models())


# ---- 擺法文字 ----
def ota(**cfg):
    tech, cfg = Tech(TECH), P.settings(cfg)
    return flow.load_circuit(OTA, tech, cfg), tech, cfg


PLACE = open(os.path.join(ROOT, "examples", "ota_place.txt"), encoding="utf-8").read()


def test_pasted_reply_makes_exactly_that_layout():
    c, tech, cfg = ota()
    _, rep, plan = flow.run(c, tech, cfg, PLACE)
    assert flow.clean(rep) and rep["verify"] and rep["plan_changes"] == []
    assert [n for n, _ in plan.rows] == ["P1", "N1", "N2", "N3"]
    rows, widths, pins, _ = P.resolve(plan, c, tech, cfg)
    assert [f.device for f in rows[1][2]] == ["M2", "M1", "M1", "M2"]              # 引擎由下到上：倒數第二列
    assert {f.w for f in rows[1][2]} == {2000} and pins["OUT"] == ("right", None) and widths["VDD"] == 1000
    lay = engine.generate(c, tech, rows, widths, pins)
    assert max(s[3] for s in lay.shapes["nwell"]) > max(s[3] for s in lay.shapes["diff"])        # 第一行 ROW（PMOS）在最上面
    assert P.parse(P.dump(plan), c) == plan


@pytest.mark.parametrize("text,want", [
    ("ROW a : M1*2 (M2 M3)*2", ["M1", "M1", "M2", "M3", "M2", "M3"]),
    ("ROW a : ((M1 M2)*2 M3)*2", ["M1", "M2", "M1", "M2", "M3"] * 2),
    ("ROW a : (M1 M2) (M3 M4)*2", ["M1", "M2", "M3", "M4", "M3", "M4"]),
    ("ROW a:M1|M2+M3", ["M1", "M2", "M3"]),
    ("row a : M1 * 2, M2", ["M1", "M1", "M2"]),
    ("說明：我放了 M1\n- ROW a ： M1×2 ｜ M2   # 註解\n謝謝", ["M1", "M1", "M2"]),
    ("ROW: M1 M2", ["M1", "M2"]),
    ("```\n沒用的\n```\n```text\nROW a : M1\nROW b : M2", ["M1", "M2"])])
def test_syntax(text, want):
    plan = P.parse(text, ota()[0])
    assert [n for _, gs in plan.rows for g in gs for n in g.seq] == want


def test_group_marks():
    gs = P.parse("ROW a : _ M1 M2 _ + M3 | M4", ota()[0]).rows[0][1]
    assert [(g.dummy, g.tap) for g in gs] == [(True, False), (False, True), (False, False)]


@pytest.mark.parametrize("line,msg", [
    ("ROW a : (M1 M2", "少了"), ("ROW a : M1)", "多了"), ("ROW a :", "沒有元件"), ("ROW a : *3 M1", "前面"),
    ("ROW a : M1*99999999", "看不懂"), ("ROW a : ((M1*1000)*1000)*1000", "不合理"), ("NET VDD wide", "NET 的格式"),
    ("PIN INP up", "PIN 的格式"), ("ROW M1 M2", "ROW 的格式"), ("PLACE M1", "看不懂"), ("NET VDD 1.2.3", "NET 的格式"), ("", "找不到|空的")])
def test_syntax_errors(line, msg):
    with pytest.raises(LayoutError, match=msg):
        P.parse("```\nROW ok : M1\n%s\n```" % line if line else " \n", ota()[0])


def test_all_errors_reported_together():
    c, tech, cfg = ota()
    with pytest.raises(LayoutError) as e:
        P.parse("```\nROW a : (M1\nNET x\nPIN y z\n```", c)
    assert len(str(e.value).splitlines()) == 3 and "第 2 行" in str(e.value)
    with pytest.raises(LayoutError) as e:
        flow.run(c, tech, cfg, "ROW a : M1*7 M3 M99\nNET gone 1", strict=True)
    text = str(e.value)
    assert all(k in text for k in ("M99", "混用", "M1 出現 7 次", "可用的次數", "M2", "gone"))


def test_heuristic_finds_matched_groups():
    c, tech, cfg = ota()
    pl = P.heuristic(c, tech, cfg)
    seqs = [g.seq for _, gs in pl.rows for g in gs]
    for pair in ({"M1", "M2"}, {"M3", "M4"}):
        assert [s == s[::-1] for s in seqs if set(s) == pair] == [True]


# ---- pin / dummy ----
def test_pins_reach_cell_edges_and_dummies_exist():
    c, tech, cfg, pl, base = build(OTA)
    pl = pl._replace(pins={"INP": ("left", None), "OUT": ("right", .5), "IREF": ("bottom", .9), "VDD": ("top", None)},
                     rows=[(n, [g._replace(dummy=True) for g in gs]) for n, gs in pl.rows])
    lay = check(OTA, plan=pl)
    x0, y0, x1, y1 = lay.bbox()
    m2, m3 = ({n: [s for s in lay.shapes[k] if s[4] == n] for n in c.ports} for k in ("m2", "m3"))
    assert min(s[0] for s in m2["INP"]) == x0 and max(s[2] for s in m2["OUT"]) == x1
    assert min(s[1] for s in m3["IREF"]) == y0 and max(s[3] for s in m3["VDD"]) == y1
    assert len(lay.shapes["poly"]) > len(base.shapes["poly"])


# ---- 擺法套用到實際 CDL ----
def test_placement_is_reusable_on_a_different_cdl():
    tech, cfg = Tech(TECH), P.settings({})
    real = OTA.replace("W=8u L=0.35u NF=2", "W=1.26u L=0.35u NF=1").replace("\nM1 ", "\nm1 ")
    real = re.sub(r"M6 .*", "M7 N9 N1 VDD VDD pch W=2u L=0.5u\nM8 N9 N9 VSS VSS nch W=2u L=0.5u", real)
    c = flow.load_circuit(real, tech, cfg)
    _, rep, plan = flow.run(c, tech, cfg, PLACE + "\n")
    text = "\n".join(rep["plan_changes"])
    assert flow.clean(rep) and "M6" in text and "M7, M8" in text and "已改為 3 根" in text
    with pytest.raises(LayoutError, match="完全對不上"):
        flow.run(flow.load_circuit(LOGIC, tech, cfg), tech, cfg, PLACE)
    assert P.adapt(plan, c, tech, cfg) == (plan, [])


def test_rows_are_centered():
    lay = build(OTA, plan=P.parse(PLACE, ota()[0]))[4]
    mids = [(s[0] + s[2]) / 2 for s in lay.shapes["nwell"]]
    gates = [s for s in lay.shapes["poly"] if s[4] in ("INP", "INN")]
    assert abs((min(s[0] for s in gates) + max(s[2] for s in gates)) / 2 - mids[0]) <= 50


# ---- 比例與平面圖 ----
BLOCKS = open(os.path.join(ROOT, "examples", "ota_block.txt"), encoding="utf-8").read()


def test_floorplan_positions():
    c, tech, cfg = ota()
    _, rep, plan = flow.run(c, tech, cfg, BLOCKS)
    assert flow.clean(rep) and rep["verify"]
    got = {f["block"]: f["got"] for f in rep["floorplan"]}
    assert all(abs(v) < 12 for f in rep["floorplan"] for v in f["center_off"]), rep["floorplan"]
    assert got["load"][0] < got["out_p"][0] and got["load"][1] < got["input"][1] < got["bias"][1]
    assert got["bias"][1] == got["out_n"][1]                       # 並排的區塊在同一列
    assert "中心偏差" in prompt.improve(c, tech, cfg, plan, rep)
    again = P.adapt(P.parse(P.dump(plan), c), c, tech, cfg)[0]      # 輸出的 ROW 版本等價
    assert [[(g.seq, g.at) for g in gs] for _, gs in again.rows] == [[(g.seq, g.at) for g in gs] for _, gs in plan.rows]


def test_row_positions():
    text = "ROW a : @%s M1*2 @%s M2*2\nROW p : M3*4 M4*4 M5*8\nROW b : XBIAS/MB1*2 XBIAS/MB2*2 M6*8"
    c, tech, cfg = ota()

    def mid(a, b):
        lay = build(OTA, plan=P.adapt(P.parse(text % (a, b), c), c, tech, cfg)[0])[4]
        x0, _, x1, _ = lay.bbox()
        out = []
        for n in ("INP", "INN"):
            xs = [v for s in lay.shapes["poly"] if s[4] == n for v in (s[0], s[2])]
            out.append(((min(xs) + max(xs)) / 2 - x0) / (x1 - x0))
        return out
    a, b = mid("25%", "75%")
    assert abs(a - .25) < .04 and abs(b - .75) < .04
    a, b = mid("0.5", "0.5")                                        # 同一位置：以該點為中心並排，不重疊
    assert a < .5 < b and abs((a + b) / 2 - .5) < .03
    a, b = mid("90%", "10%")                                        # 順序矛盾：維持左右順序
    assert a < b
    a, b = mid("0%", "100%")
    assert a < .15 and b > .85


def test_block_forms():
    c = ota()[0]
    want = [(.3, .4, .4, .2)] * 5
    got = [P.parse("BLOCK b %s : M1 M2" % f, c).blocks[0][1:5] for f in (
        "x=30 y=40 w=40 h=20", "x=30%, y=40%, w=40%, h=20%", "30 40 40 20", "x=0.3 y=0.4 w=0.4 h=0.2", "x=30-70 y=40~60")]
    assert [tuple(round(v, 6) for v in b) for b in got] == want
    b = P.parse("BLOCK b 0 0 100 100 : XBIAS/MB1 XBIAS/MB2 / M1", c).blocks[0]
    assert [[g.seq for g in ln] for ln in b.lines] == [[["XBIAS/MB1", "XBIAS/MB2"]], [["M1"]]]


@pytest.mark.parametrize("line,msg", [
    ("BLOCK b x=80 y=0 w=40 h=10 : M1", "超出"), ("BLOCK b x=0 y=0 w=0 h=10 : M1", "大小"), ("BLOCK b x=0 y=0 : M1", "格式"),
    ("BLOCK b 0 0 9 9 M1", "格式"), ("BLOCK b 0 0 9 9 :", "沒有元件"), ("BLOCK b 0 0 9 9 : @3 M1", "不能再用"),
    ("BLOCK b 0 0 9 9 : M1\nBLOCK b 9 9 9 9 : M2", "重複"), ("ASPECT 0:1", "ASPECT"), ("ASPECT 1:0", "ASPECT"),
    ("ROW a : (@3 M1)", "括號"), ("ROW a : @130 M1", "之間"), ("PIN INP left 200%", "之間"),
    ("ROW a : M1\nBLOCK b 0 0 9 9 : M2", "擇一")])
def test_block_errors(line, msg):
    with pytest.raises(LayoutError, match=msg):
        P.parse(line, ota()[0])


def test_random_floorplans_stay_clean():
    """任意重疊、混用 type、奇怪比例的平面圖都要能完成且乾淨。"""
    tech, cfg = Tech(TECH), P.settings({})
    for seed in range(*map(int, os.environ.get("PLANS", "0,60").split(","))):
        r = random.Random(seed)
        c = flow.load_circuit(rand_cdl(r), tech, cfg)
        names = [d.name for d in c.devices for _ in range(r.choice([k for k in range(1, 9) if P._splittable(d, k, tech)]))]
        r.shuffle(names)
        lines, i = ["ASPECT %g" % r.choice([.2, 1, 5])], 0
        while names:
            k = r.randint(1, 16)
            part, names[:k] = names[:k], []
            w, h = r.randint(1, 100), r.randint(1, 100)
            lines.append("BLOCK b%d %d %d %d %d : %s" % (i, r.randint(0, 100 - w), r.randint(0, 100 - h), w, h, " ".join(
                x + r.choice([""] * 5 + [" |", " +", " _", " /"]) for x in part)))
            i += 1
        lines += ["PIN %s %s %d%%" % (p, r.choice(P.SIDES), r.randint(0, 100)) for p in c.ports]
        _, rep, _ = flow.run(c, tech, cfg, "\n".join(lines))
        assert flow.clean(rep) or any("tap 間距" in w for w in rep["warnings"]), (seed, rep["verify"])
        assert all(f["got"] for f in rep["floorplan"]), seed


# ---- 最佳化 ----
CMP = open(os.path.join(ROOT, "examples", "comparator.cdl"), encoding="utf-8").read()


def centers(circuit, tech, cfg, plan):
    """每顆元件所有 finger 的 (數量, 平均 x)。"""
    m = engine.generate(circuit, tech, *P.resolve(plan, circuit, tech, cfg)[:3], measure=True)
    xs = {}
    for p in m["placed"]:
        for gx, f in p["gates"]:
            xs.setdefault(f.device, []).append(gx + f.l / 2)
    return {d: (len(v), sum(v) / len(v)) for d, v in xs.items()}


@pytest.mark.parametrize("goal", ["balanced", "area", "wire"])
def test_optimize_improves_and_keeps_symmetry(goal):
    tech, cfg = Tech(TECH), P.settings({"net_width": {"VDD": 1, "VSS": 1}})
    c = flow.load_circuit(CMP, tech, cfg)
    kinds = {frozenset(d.name for d in ds): k for k, ds in P.analyze(c)}
    assert kinds[frozenset(["MI1", "MI2"])] == "diff" and kinds[frozenset(["MC1", "MC2"])] == "cross"
    assert kinds[frozenset(["MR1", "MR2"])] == "twin"
    _, rep, plan = flow.optimize(c, tech, cfg, goal=goal, max_evals=2500)
    o = rep["optimize"]
    assert flow.clean(rep) and rep["verify"] and o["improved"]
    assert o["after"]["area_um2"] < 0.9 * o["before"]["area_um2"] or goal != "area"
    assert o["after"]["wire_um"] < 0.9 * o["before"]["wire_um"] or goal != "wire"
    pos = centers(c, tech, cfg, plan)
    for ds, k in kinds.items():
        if k in P.MATCHED:
            (na, xa), (nb, xb) = [pos[d] for d in sorted(ds)]
            assert na == nb and abs(xa - xb) < 400, (ds, pos)        # 同 finger 數、左右同中心
    again = flow.run(c, tech, cfg, P.dump(plan), strict=True)[1]      # 存下的擺法文字可完全重現
    assert again["stats"]["area_um2"] == o["after"]["area_um2"]


def test_measure_equals_real_layout():
    """搜尋用的評分必須等於真的畫出來的版圖。"""
    tech, cfg = Tech(TECH), P.settings({})
    for seed in range(60):
        r = random.Random(seed)
        c = flow.load_circuit(rand_cdl(r), tech, cfg)
        try:
            args = P.resolve(P.heuristic(c, tech, cfg), c, tech, cfg)[:3]
            lay = engine.generate(c, tech, *args)
        except LayoutError:
            continue
        m = engine.generate(c, tech, *args, measure=True)
        x0, y0, x1, y1 = lay.bbox()
        assert max(abs(m["w"] - x1 + x0), abs(m["h"] - y1 + y0)) <= 300, seed
        real = sum(lay.stats["net_length_um"].values())
        assert abs(sum(m["wire"].values()) / 1000.0 - real) < 0.12 * real, seed


def test_optimize_respects_ai_floorplan():
    c, tech, cfg = ota()
    _, rep, plan = flow.optimize(c, tech, cfg, BLOCKS, max_evals=1500)
    assert flow.clean(rep)
    assert all(abs(v) < 15 for f in rep["floorplan"] for v in f["center_off"]), rep["floorplan"]
    assert plan.pins["INP"] == ("left", 0.45)
    _, rep, plan = flow.optimize(c, tech, cfg, PLACE, max_evals=1500)
    lines = [g.seq for _, gs in plan.rows for g in gs if "M1" in g.seq]
    assert lines == [["M1", "M2", "M2", "M1"], ["M2", "M1", "M1", "M2"]]     # AI 寫的對稱排列不拆


def test_optimize_random_circuits():
    lo, hi = map(int, os.environ.get("OPT", "0,12").split(","))
    tech, cfg, ran = Tech(TECH), P.settings({}), 0
    for seed in range(lo, hi):
        c = flow.load_circuit(rand_cdl(random.Random(seed)), tech, cfg)
        try:
            flow.run(c, tech, cfg, verify=False)
        except LayoutError:
            continue                                                # 元件尺寸不符規則，本來就不能做
        for goal in ("balanced", "area", "wire"):
            _, rep, _ = flow.optimize(c, tech, cfg, goal=goal, max_evals=200)
            assert flow.clean(rep) or any("tap 間距" in w for w in rep["warnings"]), (seed, goal, rep["verify"])
            ran += 1
    assert ran > (hi - lo)


# ---- 提示詞 ----
def test_prompts():
    c, tech, cfg = ota(net_width={"VDD": 2})
    p = prompt.first(c, tech, cfg, "輸入放中間")
    assert "輸入放中間" in p and "XBIAS/MB1" in p and "VDD=2" in p and "ROW 名稱" in p
    p = prompt.fix(c, tech, cfg, "ROW a : M1", "漏掉 M2")
    assert "漏掉 M2" in p and "ROW a : M1" in p
    _, rep, plan = flow.run(c, tech, cfg, PLACE)
    assert "面積" in prompt.improve(c, tech, cfg, plan, rep)
    # 提示詞裡的範例本身必須是合法的擺法
    first, second = re.findall(r"(?s)```\n.*?```", prompt.RULES)
    ex = P.parse(first, c)
    assert len(ex.rows) == 4 and ex.pins == {"INP": ("left", None), "INN": ("left", None)}
    ex = P.parse(second, c)
    assert len(ex.blocks) == 4 and ex.aspect == 1 and ex.pins["INP"] == ("left", 0.45)


# ---- 單檔版 ----
def test_single_file(tmp_path):
    import build_single
    with open(os.path.join(ROOT, "lal.py"), encoding="utf-8") as f:
        src = f.read()
    assert src == build_single.build(), "請重新執行 build_single.py"
    assert "anthropic" not in src.lower() and "urllib" not in src          # 不內建 AI、不連外
    shutil.copy(os.path.join(ROOT, "lal.py"), str(tmp_path / "lal.py"))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH="")

    def lal(*a, **k):
        p = subprocess.run([sys.executable, "lal.py"] + list(a), cwd=str(tmp_path), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, env=env, **k)
        return p.returncode, p.stdout.decode()
    rc, out = lal("demo")
    assert rc == 0, out
    rep = json.loads((tmp_path / "inv_demo" / "report.json").read_text(encoding="utf-8"))
    assert flow.clean(rep) and rep["verify"] and (tmp_path / "inv_demo" / "INV_auto.tcl").exists()
    ota_cdl = os.path.join(ROOT, "examples", "ota.cdl")
    rc, out = lal("run", ota_cdl, "-p", "-", input=PLACE.encode())
    assert rc == 0 and "一致" in out, out
    rc, out = lal("run", ota_cdl, "--optimize", "1", "--goal", "wire")
    assert rc == 0 and "最佳化：試了" in out and "一致" in out, out
    rc, out = lal("run", ota_cdl, "--strict", "-p", "-", input=b"ROW a : M1")
    assert rc == 1 and "M2" in out
    assert "ROW" in lal("prompt", ota_cdl)[1] and "ROW" in lal("rule", ota_cdl)[1]


# ---- 網頁服務 ----
def test_server():
    import threading
    import urllib.error
    import urllib.request
    from laker_autolayout.server import make_server
    s = make_server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d" % s.server_address[1]
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def post(path, body, **h):
        h.setdefault("Content-Type", "application/json")
        try:
            r = op.open(urllib.request.Request(url + path, json.dumps(body).encode(), h))
        except urllib.error.HTTPError as e:
            r = e
        return r.status, json.loads(r.read().decode())
    try:
        body = json.loads(op.open(url + "/api/example").read().decode())
        for x in body.pop("examples"):                              # 每個範例都要能開
            assert post("/api/look", dict(body, cdl=x["cdl"], place=x["place"]))[1]["picture"]["boxes"], x["id"]
        body["cdl"] = OTA
        jid = post("/api/start", dict(body, place="", seconds=1, goal="area"))[1]["id"]
        for _ in range(100):
            j = post("/api/job", {"id": jid})[1]
            if j["result"]:
                break
            time.sleep(0.1)
        rep = j["result"]["report"]
        assert flow.clean(rep) and rep["optimize"]["tried"] > 1 and rep["pictures"]["after"]["wires"]
        assert post("/api/job", {"id": jid})[0] == 400                # 結果只取一次
        assert post("/api/start", dict(body, seconds=0.1))[0] == 400 and post("/api/start", dict(body, goal="x"))[0] == 400
        assert post("/api/start", dict(body, place="ROW a : (M1"))[0] == 400
        jid = post("/api/start", dict(body, place="", seconds=60))[1]["id"]
        t0 = time.time()                                             # 停止後很快就有結果
        while not post("/api/job", {"id": jid, "stop": True})[1]["result"]:
            time.sleep(0.05)
        assert time.time() - t0 < 10
        assert "ROW" in post("/api/run", dict(body, place=""))[1]["report"]["plan"]
        assert "ROW" in post("/api/rule", body)[1]["place"]
        assert "漏掉 M2" in post("/api/prompt", dict(body, place="ROW a : M1", error="漏掉 M2"))[1]["prompt"]
        code, j = post("/api/run", dict(body, place=PLACE))
        assert code == 200 and j["report"]["verify"]["lvs_match"] and "ota_auto.tcl" in j["files"] and "面積" in j["improve"]
        assert post("/api/rule", dict(body, cdl="x"))[0] == 400
        assert post("/api/rule", body, **{"Content-Type": "text/plain"})[0] == 415
        assert post("/api/rule", body, Host="evil.example")[0] == 403
    finally:
        s.shutdown()
        s.server_close()


# ---- 大小寫與具名接腳 ----
def test_net_names_are_case_insensitive():
    text = (".SUBCKT inv a Y VDD VSS\nMp y A vdd VDD pch W=2u L=0.18u\nMn Y a VSS vss nch W=1u L=0.18u\n.ENDS\n"
            ".SUBCKT t I o VDD VSS\nX1 i N vdd VSS inv\nX2 n O VDD vss inv\n.ENDS")
    c = cdl.load(text, models())
    assert {n for d in c.devices for n in (d.d, d.g, d.s, d.b)} == {"I", "o", "N", "VDD", "VSS"} and c.notes
    assert not [w for w in check(text).warnings if "浮接" in w]
    assert "X1/vdd" in {d.s for d in cdl.load(text, models(), case_sensitive=True).devices}
    with pytest.raises(LayoutError, match="重複的 port"):
        cdl.load(".SUBCKT t A a\nM1 A a A A nch W=1u L=1u\n.ENDS", models())


def test_named_pins():
    inv = LOGIC[LOGIC.index(".PARAM"):LOGIC.index(".SUBCKT and2")]
    a = cdl.load(inv + ".SUBCKT t I O VDD VSS\nX1 inv M=2 $PINS VSS=VSS Y=O\n+ A=I VDD=VDD $X=1\n.ENDS", models())
    b = cdl.load(inv + ".SUBCKT t I O VDD VSS\nX1 I O VDD VSS inv M=2\n.ENDS", models())
    assert a == b
    m = cdl.load(".SUBCKT t A B\nX1 nch W=1u L=1u $PINS D=A S=B G=A B=B\n.ENDS", models()).devices[0]
    assert (m.d, m.g, m.s, m.b) == ("A", "A", "B", "B")
    with pytest.raises(LayoutError, match="PINS"):
        cdl.load(inv + ".SUBCKT t I O\nX1 inv $PINS A=I Y=O\n.ENDS", models())


def test_random_plans_stay_clean():
    """AI 可能排出任何順序：隨機分群、排列、finger、pin 都要能完成。"""
    tech, cfg = Tech(TECH), P.settings({"max_finger_w": 2.0})
    done = 0
    for seed in range(*map(int, os.environ.get("PLANS", "0,60").split(","))):
        r = random.Random(seed)
        c = flow.load_circuit(rand_cdl(r), tech, cfg)
        lanes = {}
        for d in c.devices:
            ok = [k for k in range(1, 13) if P._splittable(d, k, tech)]
            lanes.setdefault((d.type, d.b), []).extend([d.name] * r.choice(ok))
        rows = []
        for names in lanes.values():
            r.shuffle(names)
            while names:                                   # 任意 finger 順序，同一元件可跨列
                k = r.randint(1, 30)
                row, names[:k] = names[:k], []
                rows.append("ROW r%d : %s" % (len(rows), " ".join(
                    x + r.choice(["", "", "", " |", " +", " _"]) for x in row)))
        r.shuffle(rows)
        text = "\n".join(rows + ["PIN %s %s" % (p, r.choice(P.SIDES)) for p in c.ports] + ["NET VDD %g" % r.choice([.1, .777, 2.5])])
        _, rep, _ = flow.run(c, tech, cfg, text, strict=True)
        assert flow.clean(rep) or any("tap 間距" in w for w in rep["warnings"]), (seed, rep["verify"])
        done += 1
    assert done

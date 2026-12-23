import copy
import json
import os
import random
import re
import shutil
import subprocess
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from laker_autolayout import LayoutError, ai, cdl, engine, export, flow, plan as P, verify  # noqa: E402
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
    """隨機打開 dummy 與 pin 位置。"""
    for row in pl["rows"]:
        for g in row["groups"]:
            g["dummy"] = r.random() < 0.5
    pl["pins"] = [{"port": p, "side": r.choice(P.SIDES)} for p in c.ports]
    return pl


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
        spice_up(pl, c, r)
    try:
        rows, widths, pins, _ = P.resolve(pl, c, tech, cfg)
        lay = engine.generate(c, tech, rows, widths, pins)
    except LayoutError as e:
        assert re.search("最小寬度|diff_min_area", str(e))      # 規則隨機放大時的合理拒絕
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


# ---- plan ----
def test_plan_validation():
    tech, cfg = Tech(TECH), P.settings({})
    c = flow.load_circuit(OTA, tech, cfg)
    good = P.heuristic(c, tech, cfg)
    names = [g["name"] for r in good["rows"] for g in r["groups"]]
    assert any(n.startswith("diffpair_M1_M2") for n in names) and any(n.startswith("mirror_M3_M4") for n in names)

    def bad(msg, f):
        p = copy.deepcopy(good)
        f(p)
        with pytest.raises(LayoutError, match=msg):
            P.resolve(p, c, tech, cfg)
    bad("漏掉", lambda p: p["rows"].pop())
    bad("同時出現", lambda p: p["rows"].append(p["rows"][0]))
    bad("混用", lambda p: p.update(rows=[{"name": "x", "groups": [g for r in p["rows"] for g in r["groups"]]}]))
    bad("平均拆成", lambda p: p["fingers"].append({"device": "M1", "count": 7}))
    bad("最小寬度", lambda p: p["fingers"].append({"device": "M1", "count": 40}))
    bad("缺少", lambda p: p.pop("rows"))
    bad("沒有的元件", lambda p: p["rows"][0]["groups"][0]["devices"].append("M99"))


def test_common_centroid_is_symmetric():
    tech, cfg = Tech(TECH), P.settings({})
    c = flow.load_circuit(OTA, tech, cfg)
    for _, _, fs in P.resolve(P.heuristic(c, tech, cfg), c, tech, cfg)[0]:
        g = [f.device for f in fs if f.group.startswith("diffpair")]
        assert g == g[::-1]


# ---- AI（假 client，不連網）----
class FakeClient:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.beta = types.SimpleNamespace(messages=self)

    def stream(self, **kw):
        self.calls.append(kw)
        stop, body = self.replies.pop(0)
        msg = types.SimpleNamespace(stop_reason=stop, content=[types.SimpleNamespace(type="text", text=body)])

        class Ctx:
            def __enter__(s):
                return types.SimpleNamespace(get_final_message=lambda: msg)

            def __exit__(s, *a):
                return False
        return Ctx()


def test_ai_retries_with_validator_feedback():
    pytest.importorskip("anthropic")
    tech, cfg = Tech(TECH), P.settings({})
    c = flow.load_circuit(OTA, tech, cfg)
    good = P.heuristic(c, tech, cfg)
    bad = dict(good, rows=good["rows"][:1])
    fc = FakeClient([("end_turn", json.dumps(bad)), ("end_turn", json.dumps(good))])
    assert ai.make_plan(c, tech, cfg, "輸入對放中間", client=fc) == good
    assert "漏掉元件" in fc.calls[1]["messages"][0]["content"] and "輸入對放中間" in fc.calls[1]["messages"][0]["content"]
    with pytest.raises(LayoutError, match="refusal"):
        ai.make_plan(c, tech, cfg, client=FakeClient([("refusal", "")]))
    assert "JSON Schema" in ai.offline_prompt(c, tech, cfg)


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
        assert set(body["cdl"]) == {"INV", "OTA", "LOGIC"}
        body["cdl"] = body["cdl"]["OTA"]
        assert post("/api/run", dict(body, plan=""))[1]["report"]["plan"]["rows"]
        code, j = post("/api/plan", body)
        assert code == 200
        code, j = post("/api/run", dict(body, plan=json.dumps(j["plan"])))
        assert code == 200 and j["report"]["verify"]["lvs_match"] and "ota_auto.tcl" in j["files"]
        assert post("/api/plan", dict(body, cdl="x"))[0] == 400
        assert post("/api/plan", body, **{"Content-Type": "text/plain"})[0] == 415
        assert post("/api/plan", body, Host="evil.example")[0] == 403
    finally:
        s.shutdown()
        s.server_close()


# ---- pin / dummy ----
def test_pins_reach_cell_edges_and_dummies_exist():
    c, tech, cfg, pl, base = build(OTA)
    pl["pins"] = [{"port": "INP", "side": "left"}, {"port": "OUT", "side": "right"}, {"port": "IREF", "side": "bottom"},
                  {"port": "VDD", "side": "top"}]
    for row in pl["rows"]:
        for g in row["groups"]:
            g["dummy"] = True
    lay = check(OTA, plan=pl)
    x0, y0, x1, y1 = lay.bbox()
    m2, m3 = ({n: [s for s in lay.shapes[k] if s[4] == n] for n in c.ports} for k in ("m2", "m3"))
    assert min(s[0] for s in m2["INP"]) == x0 and max(s[2] for s in m2["OUT"]) == x1
    assert min(s[1] for s in m3["IREF"]) == y0 and max(s[3] for s in m3["VDD"]) == y1
    assert len(lay.shapes["poly"]) > len(base.shapes["poly"])


# ---- plan 套用到實際 CDL ----
def test_plan_is_reusable_on_a_different_cdl():
    tech, cfg = Tech(TECH), P.settings({})
    draft = P.heuristic(flow.load_circuit(OTA, tech, cfg), tech, cfg)
    draft["fingers"] = [{"device": "M1", "count": 4}, {"device": "M2", "count": 4}]
    draft["net_widths"] = [{"net": "gone", "width_um": 1, "reason": ""}]
    # 實際電路：尺寸不同、名稱大小寫不同、少一顆、多兩顆
    real = OTA.replace("W=8u L=0.35u NF=2", "W=1.26u L=0.35u NF=1").replace("\nM1 ", "\nm1 ")
    real = re.sub(r"M6 .*", "M7 N9 N1 VDD VDD pch W=2u L=0.5u\nM8 N9 N9 VSS VSS nch W=2u L=0.5u", real)
    c = flow.load_circuit(real, tech, cfg)
    pl, notes = P.adapt(draft, c, tech, cfg)
    P.resolve(pl, c, tech, cfg)
    text = "\n".join(notes)
    assert "M6" in text and "M7, M8" in text and "gone" in text and "不能拆成 4" in text
    _, rep = flow.run(c, tech, cfg, draft)
    assert flow.clean(rep) and rep["plan_changes"] == notes
    with pytest.raises(LayoutError, match="完全對不上"):
        P.adapt(draft, flow.load_circuit(LOGIC, tech, cfg), tech, cfg)
    same, notes = P.adapt(P.heuristic(c, tech, cfg), c, tech, cfg)
    assert notes == [] and same == P.heuristic(c, tech, cfg)


def test_old_plan_without_new_fields():
    tech, cfg = Tech(TECH), P.settings({})
    c = flow.load_circuit(OTA, tech, cfg)
    pl = {"rows": [{"name": r["name"], "groups": [{k: g[k] for k in ("name", "devices", "pattern")} for g in r["groups"]]}
                   for r in P.heuristic(c, tech, cfg)["rows"]]}
    assert flow.clean(flow.run(c, tech, cfg, pl)[1])


def test_ai_optimize_uses_real_results():
    pytest.importorskip("anthropic")
    tech, cfg = Tech(TECH), P.settings({})
    c = flow.load_circuit(OTA, tech, cfg)
    a = P.heuristic(c, tech, cfg)
    b = copy.deepcopy(a)
    b["summary"] = "第二版"
    b["rows"][0]["groups"].reverse()
    fc = FakeClient([("end_turn", json.dumps(x)) for x in (a, b, b)])
    best, table = flow.optimize(c, tech, cfg, rounds=5, client=fc)
    assert best["summary"] == "第二版" and len(table) == 3 and all(t["clean"] for t in table)
    assert "net_length_um" in fc.calls[1]["messages"][0]["content"]


# ---- 單檔版 ----
def test_single_file(tmp_path):
    import build_single
    with open(os.path.join(ROOT, "lal.py"), encoding="utf-8") as f:
        assert f.read() == build_single.build(), "請重新執行 build_single.py"
    shutil.copy(os.path.join(ROOT, "lal.py"), str(tmp_path / "lal.py"))
    p = subprocess.run([sys.executable, "lal.py", "demo"], cwd=str(tmp_path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=""))
    assert p.returncode == 0, p.stdout.decode()
    rep = json.loads((tmp_path / "inv_demo" / "report.json").read_text(encoding="utf-8"))
    assert flow.clean(rep) and rep["verify"] and (tmp_path / "inv_demo" / "INV_auto.tcl").exists()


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
    for seed in range(60):
        r = random.Random(seed)
        c = flow.load_circuit(rand_cdl(r), tech, cfg)
        lanes = {}
        for d in c.devices:
            lanes.setdefault((d.type, d.b), []).append(d.name)
        rows = []
        for names in lanes.values():
            r.shuffle(names)
            while names:
                rows.append({"name": "r%d" % len(rows), "groups": [
                    {"name": "g%d" % i, "devices": [names.pop() for _ in range(min(len(names), r.randint(1, 4)))],
                     "pattern": r.choice(P.PATTERNS), "dummy": r.random() < .5} for i in range(1 if len(names) < 9 else 2)]})
        r.shuffle(rows)
        pl = {"rows": rows, "fingers": [{"device": d.name, "count": r.randint(1, 12)} for d in c.devices],
              "pins": [{"port": p, "side": r.choice(P.SIDES)} for p in c.ports]}
        _, rep = flow.run(c, tech, cfg, pl)
        assert flow.clean(rep) or any("tap 間距" in w for w in rep["warnings"]), (seed, rep["verify"])
        done += 1
    assert done == 60

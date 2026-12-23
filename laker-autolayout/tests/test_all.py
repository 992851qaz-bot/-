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
    rows, widths, _ = P.resolve(pl, c, tech, cfg)
    return c, tech, cfg, pl, engine.generate(c, tech, rows, widths)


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
    try:
        rows, widths, _ = P.resolve(pl, c, tech, cfg)
        lay = engine.generate(c, tech, rows, widths)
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

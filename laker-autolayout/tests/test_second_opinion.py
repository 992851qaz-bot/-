"""用 Magic + Netgen 交叉檢查（沒安裝就略過）。FUZZ2 / FUZZ2_FROM 控制隨機數量。"""
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import second_opinion as so  # noqa: E402
from test_all import LOGIC, OTA, TECH, LayoutError, P, Tech, build, engine, export, flow, rand_cdl, spice_up  # noqa: E402

pytestmark = pytest.mark.skipif(not so.available(), reason="沒有 magic / netgen-lvs")


# examples/logic.cdl 的人工展平版：這版 Netgen 不處理 M= 與 subckt 參數覆寫，用手算的 W 當獨立對照
LOGIC_FLAT = """.SUBCKT and2 A B Y VDD VSS
MN1 X A NM VSS nch W=2u L=0.18u
MN2 NM B VSS VSS nch W=2u L=0.18u
MP1 X A VDD VDD pch W=2u L=0.18u
MP2 X B VDD VDD pch W=2u L=0.18u
M1N Y1 X VSS VSS nch W=1u L=0.18u
M1P Y1 X VDD VDD pch W=2u L=0.18u
M2N Y2 Y1 VSS VSS nch W=1u L=0.18u
M2P Y2 Y1 VDD VDD pch W=3u L=0.18u
M3N Y Y2 VSS VSS nch W=3u L=0.18u
M3P Y Y2 VDD VDD pch W=6u L=0.18u
.ENDS
"""
INV = open(os.path.join(so.ROOT, "examples", "inv.cdl"), encoding="utf-8").read()


def cross(lay, text, top):
    return so.run(export.gds(lay, Tech(TECH), "lay"), text, top, TECH)


@pytest.mark.parametrize("text,ref,top", [(INV, INV, "INV"), (OTA, OTA, "ota"), (LOGIC, LOGIC_FLAT, "and2")],
                         ids=["inv", "ota", "logic"])
def test_examples(text, ref, top):
    for cfg in ({}, {"max_finger_w": 1.0, "max_row_width": 8.0, "net_width": {"VDD": 2.0}}):
        r = cross(build(text, **cfg)[4], ref, top)
        assert r["lvs_ok"], r["comp"]
        assert not r["drc"], r["drc"]


@pytest.mark.parametrize("name", ["ota_place", "ota_block"])
def test_pasted_placement(name):
    tech, cfg = Tech(TECH), P.settings({})
    c = flow.load_circuit(OTA, tech, cfg)
    text = open(os.path.join(so.ROOT, "examples", name + ".txt"), encoding="utf-8").read()
    r = so.run(flow.run(c, tech, cfg, text, verify=False)[0]["ota_auto.gds"], OTA, "ota", TECH)
    assert r["lvs_ok"] and not r["drc"], r["comp"]


@pytest.mark.parametrize("kind", ["open", "short", "w", "swap", "space", "enc", "nwell"])
def test_checker_catches_errors(kind):
    lay, text = build(OTA)[4], OTA
    if kind == "open":
        n = lay.shapes["m3"][0][4]
        lay.shapes["via2"] = [s for s in lay.shapes["via2"] if s[4] != n]
    elif kind == "short":
        lay.rect("m2", *lay.bbox())
    elif kind == "w":
        text = OTA.replace("W=24u", "W=16u")
    elif kind == "swap":
        text = OTA.replace("M2 N2 INN TAIL", "M2 N2 INP TAIL")
    elif kind == "space":
        a = max(lay.shapes["m2"], key=lambda s: s[3])
        lay.rect("m2", a[0], a[3] + 50, a[2], a[3] + 500)
    elif kind == "enc":
        lay.shapes["poly"] = [(a + 60, b, c, d, n) if c - a > 350 else (a, b, c, d, n)
                              for a, b, c, d, n in lay.shapes["poly"]]
    elif kind == "nwell":
        lay.shapes["nwell"] = [(a, b + 200, c, d, n) for a, b, c, d, n in lay.shapes["nwell"]]
    r = cross(lay, text, "ota")
    assert r["drc"] if kind in ("space", "enc", "nwell") else not r["lvs_ok"]


@pytest.mark.parametrize("seed", range(int(os.environ.get("FUZZ2_FROM", 0)), int(os.environ.get("FUZZ2", 12))))
def test_fuzz(seed):
    r = random.Random(100000 + seed)
    text = rand_cdl(r)
    tech, cfg = Tech(TECH), P.settings({"max_row_width": r.choice([5.0, 40.0]), "net_width": {"VDD": r.choice([0.3, 1.0, 3.0])}})
    c = flow.load_circuit(text, tech, cfg)
    try:
        rows, widths, pins, _ = P.resolve(spice_up(P.heuristic(c, tech, cfg), c, r), c, tech, cfg)
    except LayoutError as e:
        pytest.skip(str(e))
    res = cross(engine.generate(c, tech, rows, widths, pins), text, "t")
    assert res["lvs_ok"], text + "\n" + res["comp"] + res["netgen"][-600:]
    assert not res["drc"], (text, res["drc"])


CMP = open(os.path.join(so.ROOT, "examples", "comparator.cdl"), encoding="utf-8").read()
# examples/comparator.cdl 的人工展平版（XB2 的 M=2 已乘進 W）
CMP_FLAT = CMP[CMP.index(".SUBCKT comparator"):CMP.index("XB1 ")] + """MB1P CKB CLK VDD VDD pch W=2u L=0.18u
MB1N CKB CLK VSS VSS nch W=1u L=0.18u
MB2P CK CKB VDD VDD pch W=4u L=0.18u
MB2N CK CKB VSS VSS nch W=2u L=0.18u
MG1 OUTP SN VDD VDD pch W=2u L=0.18u
MG2 OUTP OUTN VDD VDD pch W=2u L=0.18u
MG3 OUTP SN XA VSS nch W=2u L=0.18u
MG4 XA OUTN VSS VSS nch W=2u L=0.18u
MH1 OUTN SP VDD VDD pch W=2u L=0.18u
MH2 OUTN OUTP VDD VDD pch W=2u L=0.18u
MH3 OUTN SP XB VSS nch W=2u L=0.18u
MH4 XB OUTP VSS VSS nch W=2u L=0.18u
.ENDS
"""


@pytest.mark.parametrize("goal", ["balanced", "area", "wire"])
@pytest.mark.parametrize("text,ref,top", [(OTA, OTA, "ota"), (CMP, CMP_FLAT, "comparator")], ids=["ota", "comparator"])
def test_optimized_placement(text, ref, top, goal):
    tech, cfg = Tech(TECH), P.settings({"net_width": {"VDD": 1, "VSS": 1}})
    c = flow.load_circuit(text, tech, cfg)
    r = so.run(flow.optimize(c, tech, cfg, goal=goal, max_evals=1500, verify=False)[0][top + "_auto.gds"], ref, top, TECH)
    assert r["lvs_ok"], r["comp"]
    assert not r["drc"], r["drc"]

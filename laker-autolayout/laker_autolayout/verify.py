"""用 KLayout（pip install klayout）從 GDS 獨立驗證：DRC（製程檔內的規則）＋ LVS（抽取後與 CDL 比對）。

這是交付前的自我檢查，不能取代晶圓廠的 Calibre / ICV sign-off deck。
"""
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
    """回傳 {規則說明: 違規數}，只列有違規的。"""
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
    """從版圖抽出 MOS 網表並與 CDL 比對。回傳 (是否一致, 訊息列表, 抽出的網表文字)。"""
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

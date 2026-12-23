"""第二套獨立檢查：Magic 從 GDS 抽取＋DRC，Netgen 直接拿「原始 CDL」比對 LVS。

不使用本專案的 CDL 解析器、KLayout 或引擎內的任何資訊，只吃交付檔（GDS）與輸入檔（CDL、製程檔）。
需要 magic 與 netgen-lvs（Debian/Ubuntu: apt-get install magic netgen-lvs）。
用法: python3 tests/second_opinion.py cell.gds in.cdl cdl_top [tech.json]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NETGEN = "/usr/lib/netgen/bin/netgen"


def available():
    return bool(shutil.which("magic")) and os.path.exists(NETGEN)


def magic_tech(t):
    """由製程檔產生 Magic techfile。內部單位 = 1 格 = grid。"""
    g = t["grid"]
    R = {k: int(round(v / g)) for k, v in t["rules"].items() if not k.endswith("_area")}
    A = {k: int(round(v / g / g)) for k, v in t["rules"].items() if k.endswith("_area")}
    L = {k: k.upper().replace("_", "") for k in t["layers"]}
    calma = "\n".join(" calma %s %d %d" % (L[k], *v["gds"]) for k, v in t["layers"].items())
    maps = {"nwell": "NWELL", "ndiff": "DIFF and NPLUS and-not NWELL and-not POLY",
            "pdiff": "DIFF and PPLUS and NWELL and-not POLY", "nsd": "DIFF and NPLUS and NWELL and-not POLY",
            "psd": "DIFF and PPLUS and-not NWELL and-not POLY", "nfet": "DIFF and POLY and NPLUS",
            "pfet": "DIFF and POLY and PPLUS", "poly": "POLY and-not DIFF", "metal1": "M1", "metal2": "M2",
            "metal3": "M3", "ndc": "CONTACT and DIFF and NPLUS and-not NWELL and M1",
            "pdc": "CONTACT and DIFF and PPLUS and NWELL and M1", "nsc": "CONTACT and DIFF and NPLUS and NWELL and M1",
            "psc": "CONTACT and DIFF and PPLUS and-not NWELL and M1", "pc": "CONTACT and POLY and M1",
            "via1": "VIA1 and M1 and M2", "via2": "VIA2 and M2 and M3"}
    cif = ""
    for k, expr in maps.items():
        first, *rest = re.split(r" (and-not|and) ", expr)
        cif += " layer %s %s\n" % (k, first)
        for op, l in zip(rest[::2], rest[1::2]):
            cif += "  %s %s\n" % (op, l)
        if k == "metal2":
            cif += "  labels M2\n  labels M2LABEL text\n"
        if k == "metal3":
            cif += "  labels M3\n  labels M3LABEL text\n"
    dif = "ndiff,pdiff,nsd,psd,ndc,pdc,nsc,psc,nfet,pfet"
    # m2 包 via 不在這裡查：Magic 會把堆疊的 via1/via2 合成新 tile 而誤報（由 KLayout 那套負責）
    drc = "\n".join([
        ' width %s %d "diff width"' % (dif, R["diff_width"]),
        ' spacing %s %s %d touching_ok "diff space"' % (dif, dif, R["diff_space"]),
        ' width poly,pc,nfet,pfet %d "poly width"' % R["poly_width"],
        ' spacing poly,pc,nfet,pfet poly,pc,nfet,pfet %d touching_ok "poly space"' % R["poly_space"],
        ' spacing pc %s %d touching_illegal "poly contact to diff"' % (dif, R["poly_cont_diff_space"]),
        ' spacing ndc,pdc nfet,pfet %d touching_illegal "contact to gate"' % R["cont_gate_space"],
        ' overhang poly,pc nfet,pfet %d "gate extension"' % R["poly_ext_gate"],
        ' width metal1,ndc,pdc,nsc,psc,pc,via1 %d "m1 width"' % R["m1_width"],
        ' spacing metal1,ndc,pdc,nsc,psc,pc,via1 metal1,ndc,pdc,nsc,psc,pc,via1 %d touching_ok "m1 space"' % R["m1_space"],
        ' width metal2,via1,via2 %d "m2 width"' % R["m2_width"],
        ' spacing metal2,via1,via2 metal2,via1,via2 %d touching_ok "m2 space"' % R["m2_space"],
        ' width metal3,via2 %d "m3 width"' % R["m3_width"],
        ' spacing metal3,via2 metal3,via2 %d touching_ok "m3 space"' % R["m3_space"],
        ' width via1 %d "via1 size"' % R["via1_size"], ' width via2 %d "via2 size"' % R["via2_size"],
        ' width ndc,pdc,nsc,psc,pc %d "contact size"' % R["cont_size"],
        ' spacing via1 via1 %d touching_ok "via1 space"' % R["via1_space"],
        ' spacing via2 via2 %d touching_ok "via2 space"' % R["via2_space"],
        ' spacing ndc,pdc,nsc,psc,pc ndc,pdc,nsc,psc,pc %d touching_ok "contact space"' % R["cont_space"],
        ' surround pc poly,nfet,pfet %d absence_illegal "poly surround contact"' % R["poly_enc_cont"],
        ' surround ndc ndiff,nfet %d absence_illegal "ndiff surround contact"' % R["diff_enc_cont"],
        ' surround pdc pdiff,pfet %d absence_illegal "pdiff surround contact"' % R["diff_enc_cont"],
        ' surround via1 metal1 %d absence_illegal "m1 surround via1"' % R["m1_enc_via1"],
        ' surround via2 metal3 %d absence_illegal "m3 surround via2"' % R["m3_enc_via2"],
        ' spacing nwell nwell %d touching_ok "nwell space"' % R["nwell_space"],
        ' spacing ndiff,ndc,nfet nwell %d touching_illegal "ndiff to nwell"' % R["nwell_diff_space"],
        ' spacing psd,psc nwell %d touching_illegal "ptap to nwell"' % R["nwell_diff_space"],
        ' surround pdiff,pdc,pfet,nsd,nsc nwell %d absence_illegal "nwell surround diff"' % R["nwell_enc_diff"],
        ' area metal2,via1,via2 %d %d "m2 area"' % (A["m2_min_area"], R["m2_width"]),
        ' area metal3,via2 %d %d "m3 area"' % (A["m3_min_area"], R["m3_width"]),
    ])
    nm = g * 1000
    return f"""tech
 format 32
 lal
end
version
 version 1
 description "generated"
end
planes
 well
 active
 metal1
 metal2
 metal3
end
types
 well nwell
 active ndiff
 active pdiff
 active nsd
 active psd
 active nfet
 active pfet
 active poly
 active ndc
 active pdc
 active nsc
 active psc
 active pc
 metal1 metal1
 metal2 via1
 metal2 metal2
 metal3 via2
 metal3 metal3
end
contact
 ndc ndiff metal1
 pdc pdiff metal1
 nsc nsd metal1
 psc psd metal1
 pc poly metal1
 via1 metal1 metal2
 via2 metal2 metal3
 stackable
end
styles
 styletype mos
 nwell 12
 ndiff 2
 pdiff 4
 nsd 3
 psd 5
 nfet 6
 pfet 8
 poly 1
 ndc 2
 pdc 4
 nsc 3
 psc 5
 pc 1
 metal1 20
 via1 21
 metal2 21
 via2 22
 metal3 22
end
compose
 compose nfet poly ndiff
 compose pfet poly pdiff
end
connect
 nwell,nsd,nsc nwell,nsd,nsc
 ndiff,ndc ndiff,ndc
 pdiff,pdc pdiff,pdc
 psd,psc psd,psc
 poly,pc,nfet,pfet poly,pc,nfet,pfet
 metal1,ndc,pdc,nsc,psc,pc,via1 metal1,ndc,pdc,nsc,psc,pc,via1
 metal2,via1,via2 metal2,via1,via2
 metal3,via2 metal3,via2
end
cifoutput
style out
 scalefactor {nm:g} nanometers
 layer M1 metal1
  calma 7 0
end
cifinput
style in
 scalefactor {nm:g} nanometers
{cif}{calma}
end
mzrouter
 style irouter
end
drc
{drc}
end
extract
 style ex
 cscale 1
 lambda {nm / 10:g}
 step 10
 sidehalo 0
 planeorder well 0
 planeorder active 1
 planeorder metal1 2
 planeorder metal2 3
 planeorder metal3 4
 substrate psd,psc,space/w well SUB
 device mosfet nmos nfet ndiff,ndc space/w,nwell SUB
 device mosfet pmos pfet pdiff,pdc nwell SUB
end
wiring
end
router
end
plowing
end
plot
end
"""


def merge_parallel(text):
    """把同 model、同 gate/bulk、source/drain 可互換的並聯 MOS 合成一顆，W 相加。"""
    out, groups = [], {}
    for line in re.sub(r"\n\+", " ", text).splitlines():
        t = line.split()
        if not t or t[0][0] not in "Mm":
            out.append(line)
            continue
        val = {k.lower(): float(v) for k, v in re.findall(r"(?i)\b([WL])=([\d.]+)u", line)}
        k = (tuple(sorted((t[1], t[3]))), t[2], t[4], t[5], val["l"])
        if k not in groups:
            groups[k] = [len(out), 0.0]
            out.append("")
        groups[k][1] += val["w"]
    for i, (k, (at, w)) in enumerate(groups.items()):
        out[at] = "M%d %s %s %s %s %s W=%.4fu L=%gu" % (i, k[0][0], k[1], k[0][1], k[2], k[3], w, k[4])
    return "\n".join(out) + "\n"


def run(gds, cdl_text, cdl_top, tech):
    """回傳 dict(drc=[...], lvs_ok=bool, log=str)。"""
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "lal.tech"), "w") as f:
            f.write(magic_tech(tech))
        with open(os.path.join(d, "in.gds"), "wb") as f:
            f.write(gds)
        with open(os.path.join(d, "run.tcl"), "w") as f:
            f.write("""gds read in.gds
set top [lindex [cellname list topcells] 0]
foreach c [cellname list topcells] { if {$c ne "(UNNAMED)"} { set top $c } }
load $top
select top cell
drc on
drc euclidean on
drc check
drc catchup
puts "DRCCOUNT [drc listall count]"
foreach {why boxes} [drc listall why] { puts "DRCERR $why | [llength $boxes] | [lindex $boxes 0]" }
port makeall
extract no all
extract do local
extract unique
extract all
ext2spice lvs
ext2spice -o ext.spice
puts "MAGICDONE $top"
quit -noprompt
""")
        p = subprocess.run(["magic", "-dnull", "-noconsole", "-rcfile", "/dev/null", "-T", os.path.join(d, "lal.tech"), "run.tcl"],
                           cwd=d, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
        log = p.stdout.decode(errors="replace")
        if "MAGICDONE" not in log or not os.path.exists(os.path.join(d, "ext.spice")):
            raise RuntimeError("magic 執行失敗:\n" + log)
        top = re.search(r"MAGICDONE (\S+)", log).group(1)
        with open(os.path.join(d, "ext.spice")) as f:
            spice = f.read()
        # 原始 CDL 只做語法轉換：model 名稱對應、去掉 CDL 專用的 '/'
        src = re.sub(r"\n\+", " ", cdl_text)
        for m, typ in tech["models"].items():
            src = re.sub(r"(?im)^(M.*\s)%s(?=\s)" % re.escape(m), r"\g<1>" + typ, src)
        src = re.sub(r"(?m)\s/\s", " ", src)
        src = re.sub(r"(?m)\s\$\w+=\S*", "", src)
        # Netgen 會把同節點但 L 不同的並聯 MOS 混在一起，所以把 L 併入 model 名稱，兩邊同樣處理
        def by_l(text):
            return re.sub(r"(?im)^(M.*\s)(nmos|pmos)(\s.*?\bL=)([\d.]+)u",
                          lambda m: "%s%s_%d%s%su" % (m[1], m[2], round(float(m[4]) * 1000), m[3], m[4]), text)
        spice, src = by_l(spice), by_l(src)
        if not re.search(r"(?im)^X", src):            # Netgen 合併時用「數量 x W」，W 不同會算錯；先自行加總
            spice, src = merge_parallel(spice), merge_parallel(src)
        classes = " ".join(sorted(set(re.findall(r"\b[np]mos_\d+", spice + src))))
        with open(os.path.join(d, "ext.spice"), "w") as f:
            f.write(spice)
        with open(os.path.join(d, "src.spice"), "w") as f:
            f.write(src)
        with open(os.path.join(d, "setup.tcl"), "w") as f:
            f.write("""permute default
foreach c {CLASSES} {
  foreach k {1 2} {
    catch {permute "-circuit$k $c" 1 3}
    catch {property "-circuit$k $c" parallel enable}
    catch {property "-circuit$k $c" parallel {l critical}}
    catch {property "-circuit$k $c" parallel {w add}}
    catch {property "-circuit$k $c" tolerance {w 0.001} {l 0.001}}
    catch {property "-circuit$k $c" delete as ad ps pd nf nrd nrs}
  }
}
""".replace("CLASSES", classes))
        q = subprocess.run([NETGEN, "-batch", "lvs", "ext.spice " + top, "src.spice " + cdl_top, "setup.tcl", "comp.out"],
                           cwd=d, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
        nlog = q.stdout.decode(errors="replace")
        out = os.path.join(d, "comp.out")
        comp = open(out, errors="replace").read() if os.path.exists(out) else ""
        return {"drc": re.findall(r"DRCERR (.*)", log), "count": re.search(r"DRCCOUNT (.*)", log).group(1),
                "spice": spice, "log": log, "netgen": nlog, "comp": comp,
                "lvs_ok": "Circuits match" in nlog and "Property errors were found" not in nlog
                          and "Top level cell failed" not in nlog}
    finally:
        shutil.rmtree(d)


if __name__ == "__main__":
    gds, cdl, top = sys.argv[1:4]
    tech = json.load(open(sys.argv[4] if len(sys.argv) > 4 else os.path.join(ROOT, "tech", "demo180.json")))
    r = run(open(gds, "rb").read(), open(cdl).read(), top, tech)
    if os.environ.get("VERBOSE"):
        print(r["log"], r["spice"], r["comp"])
    print(r["netgen"][-1500:])
    print("Magic DRC:", r["drc"] or "clean", "| Netgen LVS:", "match" if r["lvs_ok"] else "MISMATCH")

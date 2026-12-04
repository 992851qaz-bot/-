"""Build a fake dvgui/Calibre project tree for testing. Usage: mkfake.py ROOT USER"""
import os, sys, time
root, user = sys.argv[1], sys.argv[2]
H = os.path.join(root, "home"); P = "PRJA"; B = "BLK_ADC"
def w(path, text, age=0):
    d = os.path.dirname(path)
    if not os.path.isdir(d): os.makedirs(d)
    open(path, "w").write(text)
    t = time.time() - age
    os.utime(path, (t, t))
blk = os.path.join(H, P, "HARD_MACROS", B)
for other in ("BLK_PLL", "BLK_LDO"):
    os.makedirs(os.path.join(H, P, "HARD_MACROS", other, "gds"), exist_ok=True)
rd = os.path.join(H, P, "FROM_DESIGN", "rd_amy", B)
cdl = os.path.join(rd, "netlist", B + ".cdl")
w(cdl, """* netlist
.SUBCKT INV A Y VDD VSS
MP Y A VDD VDD pch
MN Y A VSS VSS nch
.ENDS
.subckt blk_adc IN<0> IN<1> OUT
+ AVDD AVSS DVDD DVSS
XI0 IN<0> OUT AVDD AVSS INV
XI1 IN<1> OUT DVDD DVSS INV
.ends
""", age=7200)
# decoys: newer simulation netlist and a backup
w(os.path.join(rd, "sim", B + "_tb.sp"), ".subckt tb_top a b\n.ends\n", age=60)
w(os.path.join(rd, "bak", B + ".cdl"), ".SUBCKT BLK_ADC X\n.ENDS\n", age=30)
w(os.path.join(rd, "netlist", "other_block.cdl"), ".SUBCKT OTHER X\n.ENDS\n", age=10)
w(os.path.join(rd, "power.tcl"), """set global_variable(PWR_NAMES) {AVDD DVDD}
set ::global_variable(GND_NAMES) [list AVSS DVSS]
set global_variable(NEG_NAMES) {}
set global_variable(IO_PAD_NAMES) {IN<??>}
""", age=7000)
w(os.path.join(rd, "power_trace.tcl"), "set PWR_NAMES {AVDD DVDD}\nset GND_NAMES {AVSS DVSS}\n", age=7000)
gds = os.path.join(blk, "gds", B + ".gds")
w(gds, "GDSDATA-v2", age=5000)
cfg_gds = os.path.join(H, P, "HARD_MACROS", B, "layout_out", B + ".gds")
w(cfg_gds, "GDSDATA-v2", age=5000)
def runcfg(sub, age):
    w(os.path.join(blk, sub, "dvgui_run.cfg"), "// DVGUI\nWorkDir = %s;\nEMBED.LayoutPath = %s; LAYOUT PATH\nEMBED.LayoutPrimary = BLK_ADC;\nEMBED.SourcePath = %s;\nEMBED.SourcePrimary = BLK_ADC;\n" % (os.path.join(blk, sub), cfg_gds, cdl), age=age)
    w(os.path.join(blk, sub, "dvgui.cfg"), "// cfg\n", age=age + 10)
comp = time.strftime("%a %b %d %H:%M:%S %Y", time.localtime(time.time() - 1800))
for sub in ("drc", "aerc"):
    runcfg(sub, 3000)
    w(os.path.join(blk, sub, "drc.log"), "start\n--- SUMMARY REPORT\nTOTAL DRC Results Generated: 5\n--- CALIBRE::DRC-H COMPLETED - %s\n" % comp, age=1800)
w(os.path.join(blk, "drc", "calibre_drc.db"), """BLK_ADC 1000
M1.S.1
3 3 2 Dec  4 2026
Rule File Pathname: /rules/drc.rul
M1 spacing < 0.1um
p 1 4
100 200
300 400
p 2 4
1 2
3 4
p 3 4
5 6
7 8
V1.EN.2
2 2 1 Dec  4 2026
V1 enclosure by M1 < 0.02
e 1 2
10 20 30 40
e 2 2
50 60 70 80
""", age=1800)
w(os.path.join(blk, "aerc", "calibre_drc.db"), "BLK_ADC 1000\n", age=1800)
runcfg("lvs", 3000)
w(os.path.join(blk, "lvs", "calibre_lvs.rep"), "OVERALL COMPARISON RESULTS\n\n   #       ###################\n          #    CORRECT    #\n", age=1700)
w(os.path.join(blk, "lvs", "lvs.log"), "LVS completed. CORRECT\n--- CALIBRE::LVS COMPLETED - %s\n" % comp, age=1700)
runcfg("jump", 3000)
w(os.path.join(blk, "jump", "x.softchk"), "SOFT1 net AVDD\nSOFT1 net DVDD\nSOFT2 well\n", age=1700)
w(os.path.join(blk, "jump", "jump.log"), "--- LVS SOFTCHK\n--- CALIBRE COMPLETED - %s\n" % comp, age=1700)
runcfg("ant", 3000)
w(os.path.join(blk, "ant", "drc.log"), "copied drc log\n--- SUMMARY REPORT\n", age=1700)
w(os.path.join(blk, "ant", "ant.log"), "running\nERROR: license failure\n", age=1700)
# GDS newer than cfg for focalcheck -> OUTDATED
runcfg("focalcheck", 9000)
w(os.path.join(blk, "focalcheck", "focalcheck.log"), "--- SUMMARY REPORT\n--- CALIBRE COMPLETED - %s\n" % comp, age=8000)
# user project gds dir
w(os.path.join(H, user, P, "gds", B + "_v3.gds"), "GDSDATA-v3", age=100)
# CommandFile tree
cmd = os.path.join(root, "eda", "CommandFile")
for f in ("NEXCHIP", "POWERCHIP", "HLMC", "UMC"):
    for fn in ("drc_5M.dvgui", "drc_6M.dvgui", "lvs_5M.dvgui", "ant_5M.dvgui", "aerc_5M.dvgui", "jump_5M.dvgui"):
        w(os.path.join(cmd, f, "P018", "BCD", "TT", fn), "x")
    w(os.path.join(cmd, "ALL", "FOCAL_CHECK", f, "FC_P018", "focal.dvgui"), "x")
print(blk)
# ---- Laker reference trees (DR / TF / PDK / UDD) with decoys ----
eda = os.path.join(root, "eda")
def mk(path, files=()):
    if not os.path.isdir(path): os.makedirs(path)
    for f in files: w(os.path.join(path, f), "x", age=files.index(f) * 100)
for f in ("NEXCHIP", "POWERCHIP"):
    for fn in ("drc_1p5m.dvgui", "drc_1p6m.dvgui"):
        w(os.path.join(cmd, f, "P018", "BCD", "TT", fn), "x")
drr = os.path.join(eda, "lib4", "NEW_PROCESS_EVAL", "NEXCHIP")
mk(os.path.join(drr, "P018_BCD_FF", "DR"))
mk(os.path.join(drr, "p018-bcd-tt", "DR"))          # right one, odd naming
mk(os.path.join(drr, "P013_BCD_TT", "DR"))
mk(os.path.join(drr, "P018_BCD_TT_OLD"))              # no DR inside
tfr = os.path.join(cmd, "TF", "LAKER_V3", "NEXCHIP")
mk(os.path.join(tfr, "P018_TT_V2"), ["nx018_1p6m.tf", "nx018_1p5m.tf"])   # 1p6m is newest
mk(os.path.join(tfr, "P018_FF"), ["nx018_ff_1p5m.tf"])
mk(os.path.join(tfr, "P013_TT"), ["nx013_1p5m.tf"])
clib = os.path.join(eda, "CommandFile", "..")
mk(os.path.join(eda, "NEXCHIP", "P018", "BCD", "FF", "PDK"), ["cds.lib"])
mk(os.path.join(eda, "NEXCHIP", "P018", "BCD_TT", "PDK", "lib"), ["cds.lib"])
mk(os.path.join(eda, "NEXCHIP", "P013", "BCD", "TT", "PDK"), ["cds.lib"])
mk(os.path.join(eda, "UDD", "nexchip0018_tt"))
mk(os.path.join(eda, "UDD", "nexchip0018_ff"))
mk(os.path.join(eda, "UDD", "umc0018_tt"))

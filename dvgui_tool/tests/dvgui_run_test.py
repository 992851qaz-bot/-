"""Auto Run and the play button: only the last one-click batch presses Run."""
import sys, os, time
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5)
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
def ran(sub):
    f = os.path.join(blk, sub, "ran.txt")
    return int(open(f).read() or 0) if os.path.exists(f) else 0
for sub in ("lvs", "ant", "drc", "jump"):
    for n in ("ran.txt", "loaded.txt"):
        f = os.path.join(blk, sub, n)
        if os.path.exists(f): os.remove(f)
# 1) old batch: drc   2) single (no batch): jump   3) last batch: lvs + ant
g["begin_dvgui_batch"](); g["launch_dvgui_process"](os.path.join(blk, "drc")); g["end_dvgui_batch"]()
pump(3)
g["launch_dvgui_process"](os.path.join(blk, "jump"))
g["begin_dvgui_batch"]()
for sub in ("lvs", "ant"): g["launch_dvgui_process"](os.path.join(blk, sub))
g["end_dvgui_batch"]()
pump(int(os.environ.get("PUMP","6")))
print("before play:", dict((s, ran(s)) for s in ("lvs", "ant", "drc", "jump")), "play state:", g["btn_play_last"].cget("state"))
g["run_last_batch"](); pump(4)
print("after play: ", dict((s, ran(s)) for s in ("lvs", "ant", "drc", "jump")))
# 4) auto run
g["auto_run_var"].set(1)
g["begin_dvgui_batch"](); g["launch_dvgui_process"](os.path.join(blk, "jump")); g["end_dvgui_batch"]()
pump(int(os.environ.get("PUMP","6")))
print("auto run jump:", ran("jump"))
print([l for l in g["tt"].get("1.0", "end").splitlines() if "Play" in l or "Run pressed" in l])
g["on_main_window_close"]()

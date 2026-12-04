"""Time until every launched dvgui has loaded its cfg (run twice: safe mode, then fast mode)."""
import sys, os, time
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5)
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
subs = ["lvs", "ant", "drc", "jump"]
for sub in subs:
    f = os.path.join(blk, sub, "loaded.txt")
    if os.path.exists(f): os.remove(f)
t0 = time.time()
for sub in subs:
    g["launch_dvgui_process"](os.path.join(blk, sub))
while time.time() - t0 < 60:
    pump(0.1)
    if all(os.path.exists(os.path.join(blk, s, "loaded.txt")) for s in subs): break
print("ALL LOADED in %.1fs: %s" % (time.time() - t0, [os.path.exists(os.path.join(blk, s, "loaded.txt")) for s in subs]))
g["on_main_window_close"]()

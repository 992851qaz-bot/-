"""Fake dvgui (tests/fakebin) must get dvgui_run.cfg loaded via Tk send."""
import sys, os, time
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5)
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
for sub in ("lvs", "ant"):
    d = os.path.join(blk, sub)
    if os.path.exists(os.path.join(d, "loaded.txt")): os.remove(os.path.join(d, "loaded.txt"))
    g["launch_dvgui_process"](d)
pump(int(os.environ.get("PUMP","8")))
for sub in ("lvs", "ant"):
    f = os.path.join(blk, sub, "loaded.txt")
    print(sub, "LOADED:", open(f).read() if os.path.exists(f) else None)
print([l for l in g["tt"].get("1.0", "end").splitlines() if "Auto Load" in l])
g["on_main_window_close"]()
# Run with PATH=tests/fakebin:$PATH (Tk send path) or PATH=tests/fakebin_tcl:$PATH
# (Tcl script path: dvgui is started through a wrapper that presses Load itself).

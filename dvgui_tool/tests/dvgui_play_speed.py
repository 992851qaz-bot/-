"""How fast the play button presses Run in 5 dvgui windows."""
import sys, os, time
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5)
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
subs = ["aerc", "ant", "drc", "jump", "lvs"]
for s_ in subs:
    f = os.path.join(blk, s_, "ran.txt")
    if os.path.exists(f): os.remove(f)
g["begin_dvgui_batch"]()
for s_ in subs: g["launch_dvgui_process"](os.path.join(blk, s_))
g["end_dvgui_batch"](); pump(float(os.environ.get("PUMP", "5")))
t0 = time.time(); g["run_last_batch"]()
done = {}
while time.time() - t0 < 10 and len(done) < len(subs):
    pump(0.02)
    for s_ in subs:
        if s_ not in done and os.path.exists(os.path.join(blk, s_, "ran.txt")): done[s_] = time.time() - t0
print("RUN pressed after:", dict((k, round(v, 2)) for k, v in sorted(done.items())))
g["on_main_window_close"]()

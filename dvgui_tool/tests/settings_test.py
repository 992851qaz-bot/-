"""Settings: dialog opens, seq mode works, Detect finds the real dvgui command."""
import sys, os, time, subprocess
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5); g["project_var"].set("PRJA"); g["block_var"].set("BLK_ADC"); pump(2)
g["open_settings_dialog"](); pump(0.5)
subprocess.call(["import", "-window", "root", sys.argv[2]])
for c in w.winfo_children():
    if c.winfo_class() == "Toplevel" and c.title() == "Settings": c.destroy()
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
subs = ["lvs", "ant", "drc"]
for s_ in subs:
    for n in ("loaded.txt", "ran.txt"):
        f = os.path.join(blk, s_, n)
        if os.path.exists(f): os.remove(f)
g["TOOL_SETTINGS"]["open_mode"] = "seq"; g["auto_run_var"].set(1)
t0 = time.time(); times = {}
g["begin_dvgui_batch"]()
for s_ in subs: g["launch_dvgui_process"](os.path.join(blk, s_))
g["end_dvgui_batch"]()
while time.time() - t0 < 40 and len(times) < 2 * len(subs):
    pump(0.05)
    for s_ in subs:
        for n in ("loaded.txt", "ran.txt"):
            if (s_, n) not in times and os.path.exists(os.path.join(blk, s_, n)): times[(s_, n)] = round(time.time() - t0, 1)
print("SEQ order:", sorted(times.items(), key=lambda x: x[1]))
print("DETECT:", g["detect_dvgui_real_cmd"]())
g["on_main_window_close"]()

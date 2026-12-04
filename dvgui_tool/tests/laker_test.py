import sys, time
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5)
g["project_var"].set("PRJA"); g["block_var"].set("BLK_ADC"); pump(1)
for v, val in (("var_f", "NEXCHIP"), ("var_p", "P018"), ("var_t", "BCD"), ("var_c", "TT")):
    g[v].set(val); pump(0.3)
g["var_m"].set("1p5m"); pump(0.3)
g["switch_to_app_mode"]("laker"); pump(2.5)
for k in ("var_laker_dr", "var_laker_tf", "var_laker_pdk", "var_laker_udd"):
    print(k, "=", g[k].get().replace(g["CLIB_ROOT"], "<eda>"))
# user edit is kept on a plain refresh
g["var_laker_dr"].set(g["DR_ROOT"]); g["update_laker_paths"](); pump(1.5)
print("user DR kept:", g["var_laker_dr"].get() == g["DR_ROOT"])
# changing condition re-detects
g["var_c"].set("FF"); pump(0.3); g["update_laker_paths"](); pump(1.5)
print("after C=FF  DR:", g["var_laker_dr"].get().split("NEXCHIP")[-1], " TF:", g["var_laker_tf"].get().split("NEXCHIP")[-1])
g["switch_to_app_mode"]("laker"); pump(0.5)
import subprocess; subprocess.call(["import", "-window", "root", sys.argv[2]])
g["on_main_window_close"]()

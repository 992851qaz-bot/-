import sys, time, os
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]
def pump(sec):
    worst = 0; end = time.time() + sec; last = time.time()
    while time.time() < end:
        t0 = time.time(); w.update(); dt = time.time() - t0
        worst = max(worst, dt); time.sleep(0.01)
    return worst
pump(1)
worst = 0
for blk in ("BLK_ADC", "BLK_PLL", "BLK_ADC", "BLK_LDO", "BLK_ADC"):
    g["project_var"].set("PRJA"); g["block_var"].set(blk)
    worst = max(worst, pump(2.5))
g["switch_to_app_mode"]("verify"); worst_v = pump(4)
print("max UI freeze while switching blocks: %.2fs, verify page: %.2fs" % (worst, worst_v))
print("src:", os.path.basename(g["var_src_path"].get()))
g["on_main_window_close"]()

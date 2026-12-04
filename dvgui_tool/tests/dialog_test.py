"""Delete dialog (level + keep *_run) and Auto Load CFG walkthrough."""
import sys, os, time, subprocess
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]; shot = sys.argv[2]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5); g["project_var"].set("PRJA"); g["block_var"].set("BLK_ADC"); pump(3)
log_txt = g["tt"].get("1.0", "end")
print("AUTO_LOAD_LOGGED", "Auto Load CFG" in log_txt)
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
g["mb"].showinfo = g["mb"].showwarning = lambda *a, **k: None
g["mb"].askyesno = lambda *a, **k: True

def answer(level, keep, take_shot):
    for c in w.winfo_children():
        if c.winfo_class() == "Toplevel" and c.title() == "Delete":
            if take_shot:
                pump(0.3); subprocess.call(["import", "-window", "root", shot])
            stack = [c]; btn = None
            while stack:
                x = stack.pop(); stack.extend(x.winfo_children())
                cls = x.winfo_class()
                if cls == "Radiobutton" and x.cget("value") == level:
                    x.invoke()
                elif cls == "Checkbutton" and str(x.cget("state")) != "disabled":
                    if bool(w.getvar(x.cget("variable"))) != keep: x.invoke()
                elif cls == "Button" and x.cget("text").strip() == "Delete":
                    btn = x
            print("invoking Delete level=%s keep=%s" % (level, keep)); btn.invoke(); return
    w.after(200, lambda: answer(level, keep, take_shot))

w.after(800, lambda: answer("verify", True, True))
g["clean_subdirs_files"](); pump(0.5)
print("drc after verify+keep:", sorted(os.listdir(os.path.join(blk, "drc"))))
print("lvs after verify+keep:", sorted(os.listdir(os.path.join(blk, "lvs"))))
print("gds kept:", os.path.isdir(os.path.join(blk, "gds")))
w.after(800, lambda: answer("block", True, False))
g["clean_subdirs_files"](); pump(0.5)
left = []
for r, ds, fs in os.walk(blk):
    left += [os.path.relpath(os.path.join(r, f), blk) for f in fs]
print("block after block+keep:", sorted(left))
g["on_main_window_close"]()

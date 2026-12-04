import sys, os, time, subprocess
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
w = g["w"]; shot = sys.argv[2]
def pump(s):
    e = time.time() + s
    while time.time() < e: w.update(); time.sleep(0.01)
pump(0.5); g["project_var"].set("PRJA"); g["block_var"].set("BLK_ADC"); pump(2)
blk = g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC")
def find_dialog_and(label_prefix, take_shot):
    for c in w.winfo_children():
        if c.winfo_class() == "Toplevel" and c.title() == "Confirm Deletion":
            if take_shot:
                subprocess.call(["import", "-window", "root", shot])
            stack = [c]
            while stack:
                x = stack.pop(); stack.extend(x.winfo_children())
                if x.winfo_class() == "Button" and x.cget("text").strip().startswith(label_prefix):
                    print("invoking", repr(x.cget("text"))); x.invoke(); return True
    w.after(200, lambda: find_dialog_and(label_prefix, take_shot))
w.after(800, lambda: find_dialog_and("Delete, keep", True))
w.after(5000, lambda: [c.destroy() for c in w.winfo_children() if c.winfo_class() == "Toplevel"])  # close result box
g["mb"].showinfo = g["mb"].showwarning = lambda *a, **k: None
r = g["clean_subdirs_files"]()
print("tt:", g["tt"].get("1.0","end")[-400:])
pump(0.5)
print("drc contents after keep:", sorted(os.listdir(os.path.join(blk, "drc"))))
print("lvs contents after keep:", sorted(os.listdir(os.path.join(blk, "lvs"))))
g["on_main_window_close"]()

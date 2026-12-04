import sys, os, time, types, subprocess
src_path, shots = sys.argv[1], sys.argv[2]
os.makedirs(shots, exist_ok=True)
g = {"__name__": "dvgui_test", "__file__": src_path}
code = compile(open(src_path, encoding="utf-8").read(), src_path, "exec")
exec(code, g)
w = g["w"]
errors = []
def tk_err(exc, val, tb):
    import traceback
    errors.append("".join(traceback.format_exception(exc, val, tb)))
w.report_callback_exception = tk_err
def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        w.update(); time.sleep(0.02)
def shot(name, win=None):
    pump(0.6)
    wid = (win or w).winfo_id()
    subprocess.call(["import", "-window", str(w.winfo_toplevel().winfo_id()) if win is None else str(win.winfo_id()), os.path.join(shots, name + ".png")])
    subprocess.call(["import", "-window", "root", os.path.join(shots, name + "_root.png")])
res = {}
pump(1.0)
g["project_var"].set("PRJA"); pump(0.3)
g["block_var"].set("BLK_ADC"); pump(2.5)
res["dir"] = g["de_var"].get()
g["var_f"].set("NEXCHIP"); pump(0.3)
g["var_p"].set("P018"); pump(0.2); g["var_t"].set("BCD"); pump(0.2); g["var_c"].set("TT"); pump(0.5)
g["smart_find_from_design_cdl_and_tcl"]() if "smart_find_from_design_cdl_and_tcl" in g else None
pump(3.0)
for k in ("var_src_path", "var_src_pri", "var_layout_path", "var_layout_pri", "var_pwr_tcl", "var_pwr_tcl_drc", "var_pwr_name", "var_gnd_name"):
    res[k] = g[k].get()
res["comfiles"] = dict((k, v.get()) for k, v in g["folder_comfile_vars"].items())
shot("01_cfg_auto")
g["switch_to_app_mode"]("text"); pump(0.5); res["preview_head"] = g["tc"].get("1.0", "8.0"); shot("02_cfg_text")
g["switch_to_app_mode"]("laker"); pump(0.8); shot("03_laker")
res["layout_after_laker"] = g["var_layout_path"].get()
g["switch_to_app_mode"]("verify"); pump(4.0); shot("04_verify")
blk = g["cache_get_block"](("PRJA", "BLK_ADC"))
if blk:
    res["folders"] = [(f["folder"], f.get("time_status"), f["veri_res"].get("status"), f["veri_res"].get("summary"), os.path.basename(f.get("log_path", ""))) for f in blk["folder_statuses"]]
    res["proj_gds"] = blk.get("proj_gds"); res["cfg_gds"] = blk.get("cfg_gds"); res["gds_ok"] = blk.get("gds_is_ok")
# in-place refresh
g["refresh_verify_mgmt_ui"](force=True); pump(3.0)
res["bh_summary"] = g["lbl_bh_summary"].cget("text")
res["bh_badges"] = [c.cget("text") for c in g["f_bh_badges"].winfo_children() if c.winfo_class() in ("Button", "Label")]
db = os.path.join(os.path.dirname(res["dir"]), "BLK_ADC", "drc", "calibre_drc.db") if res["dir"] else ""
res["drc_rules"] = g["parse_calibre_drc_db"](os.path.join(g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC"), "drc", "calibre_drc.db"))
res["top_subckt"] = g["get_top_subckt"](res["var_src_path"] or "", "BLK_ADC") if res["var_src_path"] else None
g["open_power_check_window"](); pump(1.5)
tops = [c for c in w.winfo_children() if c.winfo_class() == "Toplevel"]
if tops: shot("05_power_check", tops[-1]); tops[-1].destroy()
g["show_help_dialog"](); pump(0.8)
tops = [c for c in w.winfo_children() if c.winfo_class() == "Toplevel"]
if tops: shot("06_help", tops[-1]); tops[-1].destroy()
g["open_interactive_rule_viewer"]("drc", os.path.join(g["home_path"]("PRJA", "HARD_MACROS", "BLK_ADC"), "drc", "calibre_drc.db"), "BLK_ADC", False); pump(1.0)
tops = [c for c in w.winfo_children() if c.winfo_class() == "Toplevel"]
if tops: shot("07_rules", tops[-1]); tops[-1].destroy()
g["switch_to_app_mode"]("auto"); pump(0.5)
manual = res["var_src_path"].replace("BLK_ADC.cdl", "other_block.cdl")
g["var_src_path"].set(manual); pump(0.6)
g["auto_update_paths_from_proj"](force=False); pump(0.6)
res["manual_src_kept"] = (g["var_src_path"].get() == manual)
g["block_var"].set("BLK_PLL"); pump(2.0)
res["pll_src_path"] = g["var_src_path"].get(); res["pll_dir"] = g["de_var"].get()
log_text = g["tt"].get("1.0", "end")
for k, v in sorted(res.items()):
    print("%s = %r" % (k, v))
print("---- LOG ----"); print(log_text[-4000:])
print("---- TK ERRORS (%d) ----" % len(errors))
for e in errors[:10]: print(e)
g["on_main_window_close"]()

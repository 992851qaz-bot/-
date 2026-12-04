import sys, os
g = {"__name__": "t"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), sys.argv[1], "exec"), g)
d = os.path.join(os.environ["DVGUI_HOME_ROOT"], "PRJA/FROM_DESIGN/rd_amy/BLK_ADC")
print("trace:", g["extract_pwr_nets_from_tcl_file"](os.path.join(d, "power_trace.tcl")))
print("power:", g["extract_pwr_nets_from_tcl_file"](os.path.join(d, "power.tcl")))
print("tokens:", g["extract_tcl_tokens"]("PWR_NAMES", "set PWR_NAMES {AVDD DVDD}"))
print("groups:", g["extract_power_check_groups_from_tcl_file"](os.path.join(d, "power.tcl")))
print("pwr_mode:", g["pwr_mode_var"].get())
for line in ("set_global_variable PWR_NAMES {VDD VCC}", "set global_variable PWR_NAMES \"VDD\"", "set ::global_variable(PWR_NAMES) [list A B]", "set global_variable( PWR_NAMES ) {X}", "set PWR_NAMES_EXTRA {no}", "set PWR_NAMES empty"):
    print(repr(line), g["extract_tcl_tokens"]("PWR_NAMES", line))
g["w"].destroy()

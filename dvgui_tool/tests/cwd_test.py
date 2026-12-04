import sys,time
g={"__name__":"t"}; exec(compile(open(sys.argv[1],encoding="utf-8").read(),sys.argv[1],"exec"),g)
w=g["w"]; e=time.time()+3
while time.time()<e: w.update(); time.sleep(0.01)
print([l for l in g["tt"].get("1.0","end").splitlines() if "Auto Load" in l])
g["on_main_window_close"]()

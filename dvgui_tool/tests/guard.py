# Run drive.py but fail loudly whenever a worker thread touches a Tk variable/widget.
import sys, threading, traceback, tkinter
main_ident = threading.get_ident()
violations = []
def wrap(cls, name):
    orig = getattr(cls, name)
    def f(self, *a, **k):
        if threading.get_ident() != main_ident:
            violations.append("".join(traceback.format_stack(limit=6)[:-1]))
        return orig(self, *a, **k)
    setattr(cls, name, f)
for n in ("get", "set"): wrap(tkinter.Variable, n)
for n in ("configure", "cget", "winfo_exists", "after"): wrap(tkinter.Misc, n)
import atexit
@atexit.register
def report():
    print("WORKER_TK_VIOLATIONS", len(violations))
    seen = set()
    for v in violations:
        k = v.strip().splitlines()[-2] if v.strip() else v
        if k in seen: continue
        seen.add(k); print(v)
sys.argv = sys.argv[1:]
exec(compile(open(sys.argv[0]).read(), sys.argv[0], "exec"), {"__name__": "__main__"})

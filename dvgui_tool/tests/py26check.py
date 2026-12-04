"""Static Python 2.6 compatibility check (AST + regex)."""
import ast, re, sys
src = open(sys.argv[1], encoding='utf-8').read()
t = ast.parse(src)
issues = []
def add(n, msg): issues.append((getattr(n, 'lineno', 0), msg))
for n in ast.walk(t):
    if isinstance(n, ast.Set): add(n, "set literal")
    if isinstance(n, (ast.SetComp, ast.DictComp)): add(n, "set/dict comprehension")
    if isinstance(n, ast.With) and len(n.items) > 1: add(n, "with A, B")
    if isinstance(n, ast.JoinedStr): add(n, "f-string")
    if isinstance(n, ast.Nonlocal): add(n, "nonlocal")
    if isinstance(n, (ast.YieldFrom, ast.Await, ast.AsyncFunctionDef)): add(n, "py3 syntax")
    if isinstance(n, ast.FunctionDef):
        if n.args.kwonlyargs: add(n, "kw-only args")
        for a in n.args.args + n.args.kwonlyargs:
            if a.annotation: add(n, "annotation")
        if n.returns: add(n, "return annotation")
    if isinstance(n, ast.Starred) and not isinstance(getattr(n, 'ctx', None), ast.Load): add(n, "extended unpacking")
    if isinstance(n, ast.Call):
        f = n.func
        name = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        kws = [k.arg for k in n.keywords]
        if name in ("sub", "split", "subn") and "flags" in kws and isinstance(f, ast.Attribute) and getattr(f.value, 'id', '') == 're':
            add(n, "re.%s(flags=) is 2.7+" % name)
        if name in ("check_output", "total_seconds", "OrderedDict", "Counter", "bit_length", "makedirs") and (name != "makedirs" or "exist_ok" in kws):
            add(n, name + " not in 2.6")
        if name == "Thread" and "daemon" in kws: add(n, "Thread(daemon=)")
        if name == "format" and isinstance(f, ast.Attribute) and isinstance(f.value, ast.Constant) and isinstance(f.value.value, str):
            if re.search(r"\{(?:[:!][^}]*)?\}", f.value.value): add(n, "auto-numbered format field")
            if re.search(r"\{[^}]*:[^}]*,", f.value.value): add(n, "format thousands separator")
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'print' and len(n.args) > 1: add(n, "print with >1 args (needs print_function)")
for i, line in enumerate(src.split("\n"), 1):
    s = line.split("#")[0]
    for pat, msg in ((r"\bimport\s+argparse|\bfrom\s+argparse", "argparse"), (r"\bttk\b", "ttk"),
                     (r"with\s+(gzip|tarfile|zipfile)\.open", "archive context manager is 2.7+"),
                     (r"\bimportlib\b", "importlib"), (r"from\s+collections\s+import", "collections import (check)"),
                     (r"\bfunctools\.total_ordering|\bcmp_to_key", "functools 2.7"), (r"\bmonotonic\b", "monotonic")):
        if re.search(pat, s): issues.append((i, msg))
for ln, m in sorted(issues): print("%d: %s" % (ln, m))
print("TOTAL", len(issues))

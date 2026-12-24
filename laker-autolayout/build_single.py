#!/usr/bin/env python3
"""把整個套件打包成單一檔案 lal.py（只需要 Python 3.8+）。改過原始碼後重新執行。"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = ["__init__", "cdl", "tech", "plan", "prompt", "engine", "optimize", "export", "verify", "flow", "server", "__main__"]
RESOURCES = ["laker_autolayout/web.html", "tech/demo180.json", "examples/settings.json",
             "examples/inv.cdl", "examples/comparator.cdl", "examples/inv_place.txt", "examples/ota_place.txt",
             "examples/ota_block.txt", "examples/ota.cdl", "examples/logic.cdl"]

HEAD = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""laker-autolayout 單檔版：AI 寫的擺法文字 + CDL + 製程參數 -> Laker 自動擺放與接線

  python3 lal.py                開啟網頁介面
  python3 lal.py demo           跑內建 INV，輸出到 inv_demo/
  python3 lal.py --help         其他指令

不連網、不內建 AI。選用套件：klayout（自動 DRC/LVS）。
此檔由 build_single.py 產生，請修改 laker_autolayout/ 後重新打包，不要直接改這裡。
"""
import importlib.abc
import importlib.util
import sys

SOURCES, RESOURCES = {}, {}
'''

TAIL = '''

class _Loader(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name == "laker_autolayout" or name.startswith("laker_autolayout."):
            key = name.partition(".")[2] or "__init__"
            if key in SOURCES:
                return importlib.util.spec_from_loader(name, self, is_package=key == "__init__")
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        key = module.__name__.partition(".")[2] or "__init__"
        exec(compile(SOURCES[key], "<lal.py:%s>" % key, "exec"), module.__dict__)
        if key == "__init__":
            module.resource = lambda *parts: RESOURCES["/".join(parts)]


sys.meta_path.insert(0, _Loader())

if __name__ == "__main__":
    from laker_autolayout.__main__ import main
    sys.exit(main())
'''


def build():
    out = [HEAD]

    def put(var, key, path):
        with open(os.path.join(HERE, *path.split("/")), encoding="utf-8") as f:
            text = f.read()
        body = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
        out.append('\n%s["%s"] = """\\\n%s"""\n' % (var, key, body))
    for m in MODULES:
        put("SOURCES", m, "laker_autolayout/%s.py" % m)
    for r in RESOURCES:
        put("RESOURCES", r, r)
    out.append(TAIL)
    return "".join(out)


if __name__ == "__main__":
    with open(os.path.join(HERE, "lal.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build())
    print("已產生 lal.py")

"""指令列：demo / plan / prompt / run / ui（不加指令＝開啟網頁介面）"""
import argparse
import json
import os
import sys

from . import LayoutError, __version__, ai, flow, plan as planmod, resource, tech as techmod


def _json(path):
    with open(path, encoding="utf-8") as f:
        try:
            return json.load(f)
        except ValueError as e:
            raise LayoutError("%s 不是合法 JSON：%s" % (path, e))


def _write(path, data):
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    print("  寫出 %s" % path)


def _run(circuit, tech, cfg, plan, out, verify=True, adapt=True):
    files, rep = flow.run(circuit, tech, cfg, plan, verify, adapt)
    os.makedirs(out, exist_ok=True)
    for n, d in files.items():
        _write(os.path.join(out, n), d)
    _write(os.path.join(out, "report.json"), json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
    s, v = rep["stats"], rep["verify"]
    print("%s：%d 顆元件、%d fingers，%.2f x %.2f um，%d 條 net 已接線"
          % (rep["cell"], s["devices"], s["fingers"], s["width_um"], s["height_um"], s["nets_routed"]))
    for n in rep["plan_changes"]:
        print("  plan 已依實際 CDL 調整：" + n)
    for w in rep["warnings"]:
        print("  注意：" + w)
    if not v:
        print("  未驗證")
        return 0
    print("  DRC：%s   LVS：%s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                  "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
    return 0 if flow.clean(rep) else 2


def main(argv=None):
    ap = argparse.ArgumentParser(prog="laker_autolayout", description="AI plan + CDL → Laker 自動擺放與接線")
    sub = ap.add_subparsers(dest="cmd")
    ap.add_argument("--version", action="version", version=__version__)

    def common(p):
        p.add_argument("cdl")
        p.add_argument("--tech", help="製程檔 JSON（省略＝內附的示範製程）")
        p.add_argument("--settings", help="設定 JSON（lib、cell、線寬…）")
        p.add_argument("--top", help="top subckt 名稱（預設自動判斷）")
    p = sub.add_parser("plan", help="產生 plan.json（加 --ai 使用 Claude，電路會送到 Anthropic API）")
    common(p)
    p.add_argument("--ai", action="store_true")
    p.add_argument("--model", default=ai.MODEL)
    p.add_argument("--note", default="", help="給 AI 的額外指示")
    p.add_argument("--optimize", type=int, default=0, metavar="N", help="配合 --ai：看著版圖結果再改進 N 輪")
    p.add_argument("-o", "--out", default="plan.json")
    p = sub.add_parser("prompt", help="輸出提示詞，貼給任何 AI 使用（本機執行、不連網）")
    common(p)
    p.add_argument("--note", default="")
    p = sub.add_parser("run", help="依 plan 擺放接線，輸出 Laker Tcl / GDS")
    common(p)
    p.add_argument("--plan", help="plan.json（省略則用內建規則）")
    p.add_argument("--strict", action="store_true", help="plan 與 CDL 有出入就報錯，不自動調整")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("-o", "--out", default="out", help="輸出資料夾")
    p = sub.add_parser("ui", help="開啟本機網頁介面")
    p.add_argument("--port", type=int, default=8765)
    p = sub.add_parser("demo", help="跑內建的 INV（不需要任何輸入檔）")
    p.add_argument("-o", "--out", default="inv_demo")
    p = sub.add_parser("export-tech", help="輸出示範製程檔，供你改成自己的製程")
    p.add_argument("out", nargs="?", default="my_tech.json")
    a = ap.parse_args(argv)
    try:
        if a.cmd in (None, "ui"):
            from .server import serve
            return serve(getattr(a, "port", 8765), browser=a.cmd is None)
        if a.cmd == "export-tech":
            if os.path.exists(a.out):
                raise LayoutError("%s 已存在，不覆蓋" % a.out)
            _write(a.out, resource("tech", "demo180.json"))
            return 0
        if a.cmd == "demo":
            tech, cfg = techmod.load(None), planmod.settings({})
            circuit = flow.load_circuit(resource("examples", "inv.cdl"), tech, cfg)
            return _run(circuit, tech, cfg, None, a.out)
        tech = techmod.load(a.tech)
        cfg = planmod.settings(_json(a.settings) if a.settings else {})
        with open(a.cdl, encoding="utf-8", errors="replace") as f:
            circuit = flow.load_circuit(f.read(), tech, cfg, a.top)
        if a.cmd == "prompt":
            print(ai.offline_prompt(circuit, tech, cfg, a.note))
            return 0
        if a.cmd == "plan":
            if a.ai and a.optimize > 0:
                pl, table = flow.optimize(circuit, tech, cfg, None, a.note, a.optimize, a.model)
                for r in table:
                    print("第 %d 版：%.2f um2，繞線 %.1f um，%s — %s" % (
                        r["round"], r["area_um2"], r["wire_um"], "通過" if r["clean"] else "未通過", r["summary"]))
            elif a.ai:
                pl = ai.make_plan(circuit, tech, cfg, a.note, a.model)
            else:
                pl = flow.make_rule_plan(circuit, tech, cfg)
            print(pl["summary"])
            _write(a.out, json.dumps(pl, ensure_ascii=False, indent=2) + "\n")
            return 0
        return _run(circuit, tech, cfg, _json(a.plan) if a.plan else None, a.out, not a.no_verify, not a.strict)
    except LayoutError as e:
        print("錯誤：%s" % e, file=sys.stderr)
    except OSError as e:
        print("檔案錯誤：%s" % e, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

"""指令列：plan / prompt / run / ui"""
import argparse
import json
import os
import sys

from . import LayoutError, ai, flow, plan as planmod, tech as techmod

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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


def main(argv=None):
    ap = argparse.ArgumentParser(prog="laker_autolayout", description="AI plan + CDL → Laker 自動擺放與接線")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("cdl")
        p.add_argument("--tech", default=os.path.join(HERE, "tech", "demo180.json"), help="製程檔 JSON")
        p.add_argument("--settings", help="設定 JSON（lib、cell、線寬…）")
        p.add_argument("--top", help="top subckt 名稱（預設自動判斷）")
    p = sub.add_parser("plan", help="產生 plan.json（加 --ai 使用 Claude，電路會送到 Anthropic API）")
    common(p)
    p.add_argument("--ai", action="store_true")
    p.add_argument("--model", default=ai.MODEL)
    p.add_argument("--note", default="", help="給 AI 的額外指示")
    p.add_argument("-o", "--out", default="plan.json")
    p = sub.add_parser("prompt", help="輸出提示詞，貼給任何 AI 使用（本機執行、不連網）")
    common(p)
    p.add_argument("--note", default="")
    p = sub.add_parser("run", help="依 plan 擺放接線，輸出 Laker Tcl / GDS")
    common(p)
    p.add_argument("--plan", help="plan.json（省略則用內建規則）")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("-o", "--out", default="out", help="輸出資料夾")
    p = sub.add_parser("ui", help="開啟本機網頁介面")
    p.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "ui":
            from .server import serve
            return serve(a.port)
        tech = techmod.load(a.tech)
        cfg = planmod.settings(_json(a.settings) if a.settings else {})
        with open(a.cdl, encoding="utf-8", errors="replace") as f:
            circuit = flow.load_circuit(f.read(), tech, cfg, a.top)
        if a.cmd == "prompt":
            print(ai.offline_prompt(circuit, tech, cfg, a.note))
            return 0
        if a.cmd == "plan":
            pl = ai.make_plan(circuit, tech, cfg, a.note, a.model) if a.ai else flow.make_rule_plan(circuit, tech, cfg)
            print(pl["summary"])
            _write(a.out, json.dumps(pl, ensure_ascii=False, indent=2) + "\n")
            return 0
        pl = _json(a.plan) if a.plan else flow.make_rule_plan(circuit, tech, cfg)
        files, rep = flow.run(circuit, tech, cfg, pl, not a.no_verify)
        os.makedirs(a.out, exist_ok=True)
        for n, d in files.items():
            _write(os.path.join(a.out, n), d)
        _write(os.path.join(a.out, "report.json"), json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
        s, v = rep["stats"], rep["verify"]
        print("%s：%d 顆元件、%d fingers，%.2f x %.2f um，%d 條 net 已接線"
              % (rep["cell"], s["devices"], s["fingers"], s["width_um"], s["height_um"], s["nets_routed"]))
        for w in rep["warnings"]:
            print("  注意：" + w)
        if v:
            print("  DRC：%s   LVS：%s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                          "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
            return 0 if v["drc_clean"] and v["lvs_match"] else 2
        print("  未驗證")
        return 0
    except LayoutError as e:
        print("錯誤：%s" % e, file=sys.stderr)
    except OSError as e:
        print("檔案錯誤：%s" % e, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

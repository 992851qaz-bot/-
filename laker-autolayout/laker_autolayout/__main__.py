"""指令列：demo / prompt / run / rule / ui（不加指令＝開啟網頁介面）"""
import argparse
import json
import os
import sys

from . import LayoutError, __version__, flow, plan as planmod, prompt, resource, tech as techmod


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


def _show(search, best, cost, done):
    print("\r  搜尋中 %3d%%  已試 %d 種擺法  分數 %.1f（起始 100，越低越好）" % (
        100 * done, search.evals, 100 * min(cost, search.base_cost) / search.base_cost), end="", file=sys.stderr, flush=True)


def _run(circuit, tech, cfg, text, out, verify=True, strict=False, seconds=0, goal="balanced"):
    if seconds:
        files, rep, plan = flow.optimize(circuit, tech, cfg, text, verify, strict, seconds, goal, progress=_show)
        print(file=sys.stderr)
        rep.pop("pictures")
    else:
        files, rep, plan = flow.run(circuit, tech, cfg, text, verify, strict)
    os.makedirs(out, exist_ok=True)
    for n, d in files.items():
        _write(os.path.join(out, n), d)
    _write(os.path.join(out, "report.json"), json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
    _write(os.path.join(out, "placement.txt"), rep["plan"])
    _write(os.path.join(out, "improve_prompt.txt"), prompt.improve(circuit, tech, cfg, plan, rep))
    s, v = rep["stats"], rep["verify"]
    print("%s：%d 顆元件、%d fingers，%.2f x %.2f um，%d 條 net 已接線"
          % (rep["cell"], s["devices"], s["fingers"], s["width_um"], s["height_um"], s["nets_routed"]))
    if seconds:
        o = rep["optimize"]
        print("  最佳化：試了 %d 種擺法，面積 %.1f → %.1f um2，線長 %.0f → %.0f um%s" % (
            o["tried"], o["before"]["area_um2"], o["after"]["area_um2"], o["before"]["wire_um"], o["after"]["wire_um"],
            "" if o["improved"] else "（起始擺法已是找到的最佳）"))
    for n in rep["plan_changes"]:
        print("  擺法已依實際 CDL 調整：" + n)
    for b in rep["floorplan"]:
        print("  區塊 %s：要求 x,y,w,h = %s%%  實際 %s%%  中心偏差 %s" % (b["block"], b["want"], b["got"], b["center_off"]))
    for w in rep["warnings"]:
        print("  注意：" + w)
    if not v:
        print("  未驗證")
        return 0
    print("  DRC：%s   LVS：%s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                  "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
    return 0 if flow.clean(rep) else 2


def main(argv=None):
    ap = argparse.ArgumentParser(prog="laker_autolayout", description="擺法文字 + CDL → Laker 自動擺放與接線")
    sub = ap.add_subparsers(dest="cmd")
    ap.add_argument("--version", action="version", version=__version__)

    def common(p):
        p.add_argument("cdl")
        p.add_argument("--tech", help="製程檔 JSON（省略＝內附的示範製程）")
        p.add_argument("--settings", help="設定 JSON（lib、cell、線寬…）")
        p.add_argument("--top", help="top subckt 名稱（預設自動判斷）")
    p = sub.add_parser("prompt", help="輸出提示詞：貼給你慣用的語言模型，請它寫擺法文字（不連網）")
    common(p)
    p.add_argument("--note", default="", help="給模型的額外要求")
    p = sub.add_parser("rule", help="用內建規則輸出一份擺法文字，可當修改的起點")
    common(p)
    p = sub.add_parser("run", help="依擺法文字擺放接線，輸出 Laker Tcl / GDS")
    common(p)
    p.add_argument("-p", "--place", metavar="FILE", help="擺法文字檔，可直接存模型的整段回覆；- 表示從標準輸入讀（省略＝內建規則）")
    p.add_argument("--strict", action="store_true", help="擺法與 CDL 有出入就報錯，不自動調整")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("--optimize", type=float, metavar="秒", help="自動搜尋更好擺法的時間；0＝照擺法不動（預設：有 -p 時 0，沒有時 10）")
    p.add_argument("--goal", choices=["balanced", "area", "wire"], default="balanced", help="最佳化目標：平衡 / 面積 / 線長")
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
            return _run(circuit, tech, cfg, resource("examples", "inv_place.txt"), a.out)
        tech = techmod.load(a.tech)
        cfg = planmod.settings(_json(a.settings) if a.settings else {})
        with open(a.cdl, encoding="utf-8", errors="replace") as f:
            circuit = flow.load_circuit(f.read(), tech, cfg, a.top)
        if a.cmd == "prompt":
            print(prompt.first(circuit, tech, cfg, a.note))
            return 0
        if a.cmd == "rule":
            print(planmod.dump(planmod.heuristic(circuit, tech, cfg)), end="")
            return 0
        text = ""
        if a.place:
            if a.place == "-":
                text = sys.stdin.read()
            else:
                with open(a.place, encoding="utf-8") as f:
                    text = f.read()
            if not text.strip():
                raise LayoutError("擺法文字是空的")
        seconds = a.optimize if a.optimize is not None else 0 if a.place else 10
        if not 0 <= seconds <= 86400:
            raise LayoutError("--optimize 秒數不正確")
        return _run(circuit, tech, cfg, text, a.out, not a.no_verify, a.strict, seconds, a.goal)
    except LayoutError as e:
        print("錯誤：%s" % e, file=sys.stderr)
    except OSError as e:
        print("檔案錯誤：%s" % e, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

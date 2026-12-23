"""整個流程的單一入口，CLI 與網頁共用。"""
from . import LayoutError, ai, cdl, engine, export, plan as planmod


def load_circuit(text, tech, cfg, top=None):
    return cdl.load(text, tech.models, top or None, cfg["w_is_total"], cfg["case_sensitive"])


def run(circuit, tech, cfg, plan=None, verify=True, adapt=True):
    """plan → 版圖 → 所有輸出檔。回傳 (檔案 dict, 報告 dict)。

    plan 省略時用內建規則；adapt=True 時先把 plan 對齊到實際 CDL。
    """
    notes = []
    if plan is None:
        plan = planmod.heuristic(circuit, tech, cfg)
    elif adapt:
        plan, notes = planmod.adapt(plan, circuit, tech, cfg)
    rows, widths, pins, warnings = planmod.resolve(plan, circuit, tech, cfg)
    layout = engine.generate(circuit, tech, rows, widths, pins)
    cell = cfg["cell"] or circuit.name + "_auto"
    data = export.gds(layout, tech, cell)
    files = {cell + ".tcl": export.tcl(layout, tech, cfg, cell, cell + ".tcl").encode("utf-8"),
             cell + ".gds": data,
             cell + "_import_gds.tcl": export.import_tcl(cfg, cell + ".gds").encode("utf-8"),
             cell + ".svg": export.svg(layout).encode("utf-8")}
    report = {"cell": cell, "stats": layout.stats, "plan_changes": notes, "warnings": list(circuit.notes) + warnings + layout.warnings,
              "verify": None, "plan": plan}
    if verify:
        from . import verify as v
        try:
            bad = v.drc(data, cell, tech)
            ok, msgs, _ = v.lvs(data, cell, circuit, tech)
            report["verify"] = {"drc_clean": not bad, "drc_violations": bad, "lvs_match": ok, "lvs_messages": msgs}
        except LayoutError as e:
            report["warnings"].append("沒有做自動驗證：%s" % e)
    return files, report


def clean(report):
    v = report["verify"]
    return v is None or (v["drc_clean"] and v["lvs_match"])


def optimize(circuit, tech, cfg, plan=None, note="", rounds=2, model=ai.MODEL, client=None):
    """AI 看著實際版圖結果反覆改進。回傳 (最後採用的 plan, 每輪摘要)。

    每一輪都真的擺放、接線、檢查；沒通過檢查的版本不會被採用。
    """
    history, table, best = [], [], None
    for i in range(rounds + 1):
        if i or plan is None:
            plan = ai.make_plan(circuit, tech, cfg, note, model, client, history=history)
        _, rep = run(circuit, tech, cfg, plan)
        s = rep["stats"]
        table.append({"round": i, "summary": rep["plan"]["summary"], "area_um2": s["area_um2"],
                      "size_um": [s["width_um"], s["height_um"]],
                      "wire_um": round(s["m2_length_um"] + s["m3_length_um"], 3), "clean": clean(rep)})
        if clean(rep):
            best = rep["plan"]
        if history and rep["plan"]["rows"] == history[-1]["plan"]["rows"] and rep["plan"] == history[-1]["plan"]:
            break
        history.append({"plan": rep["plan"], "result": s, "warnings": rep["warnings"], "verify": rep["verify"]})
        plan = rep["plan"]
    if best is None:
        raise LayoutError("AI 的所有版本都沒有通過檢查，請改用內建規則或調整指示")
    return best, table


make_ai_plan = ai.make_plan
make_rule_plan = planmod.heuristic

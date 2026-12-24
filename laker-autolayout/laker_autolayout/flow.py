"""整個流程的單一入口，CLI 與網頁共用。"""
from . import LayoutError, cdl, engine, export, optimize as opt, plan as planmod


def load_circuit(text, tech, cfg, top=None):
    return cdl.load(text, tech.models, top or None, cfg["w_is_total"], cfg["case_sensitive"])


def base_plan(circuit, tech, cfg, text="", strict=False):
    """擺法文字（空白＝內建規則）→ (Plan, 調整紀錄, 要求的 BLOCK)。"""
    if not text.strip():
        return planmod.heuristic(circuit, tech, cfg), [], ()
    plan = planmod.parse(text, circuit)
    asked = plan.blocks
    plan, notes = planmod.adapt(plan, circuit, tech, cfg, strict)
    return plan, notes, asked


def run(circuit, tech, cfg, text="", verify=True, strict=False):
    """擺法文字 → 版圖 → 所有輸出檔。回傳 (檔案 dict, 報告 dict, 實際使用的 Plan)。

    text 空白時用內建規則。strict=False 時會把擺法對齊到實際 CDL 並列出調整。
    """
    plan, notes, asked = base_plan(circuit, tech, cfg, text, strict)
    return _emit(circuit, tech, cfg, plan, notes, asked, verify)


def optimize(circuit, tech, cfg, text="", verify=True, strict=False, seconds=10.0, goal="balanced",
             max_evals=None, progress=None, stop=None):
    """先最佳化擺放再輸出。text 有內容時以它為起點，保留匹配群組與指定的位置。"""
    plan, notes, asked = base_plan(circuit, tech, cfg, text, strict)
    s = opt.Search(circuit, tech, cfg, plan, bool(text.strip()), goal)

    def size(st):
        return {"width_um": st["width_um"], "height_um": st["height_um"], "area_um2": st["area_um2"],
                "wire_um": round(sum(st["net_length_um"].values()), 1)}
    before = size(engine.generate(circuit, tech, *planmod.resolve(plan, circuit, tech, cfg)[:3]).stats)
    best = s.run(seconds, max_evals, progress, stop)
    files, report, best = _emit(circuit, tech, cfg, best, notes, asked, verify)
    report["optimize"] = {"goal": goal, "tried": s.evals, "improved": s.improved, "history": s.curve(), "before": before,
                          "after": size(report["stats"])}
    report["pictures"] = {"before": opt.picture(s.ref), "after": opt.picture(
        engine.generate(circuit, tech, *planmod.resolve(best, circuit, tech, cfg)[:3], measure=True))}
    return files, report, best


def _emit(circuit, tech, cfg, plan, notes, asked, verify):
    rows, widths, pins, warnings = planmod.resolve(plan, circuit, tech, cfg)
    layout = engine.generate(circuit, tech, rows, widths, pins)
    cell = cfg["cell"] or circuit.name + "_auto"
    data = export.gds(layout, tech, cell)
    files = {cell + ".tcl": export.tcl(layout, tech, cfg, cell, cell + ".tcl").encode("utf-8"),
             cell + ".gds": data,
             cell + "_import_gds.tcl": export.import_tcl(cfg, cell + ".gds").encode("utf-8"),
             cell + ".svg": export.svg(layout).encode("utf-8")}
    report = {"cell": cell, "stats": layout.stats, "plan_changes": notes, "warnings": list(circuit.notes) + warnings + layout.warnings,
              "verify": None, "plan": planmod.dump(plan)}
    # 要求的平面圖 vs 實際結果（x, y 為左上角，皆為百分比；實際值只算電晶體本身，不含接線通道）
    report["floorplan"] = [{"block": b.name, "want": [round(100 * v, 1) for v in (b.x, b.y, b.w, b.h)],
                            "got": layout.stats["blocks"].get(b.name)} for b in asked]
    for f in report["floorplan"]:
        w, a = f["want"], f["got"]
        f["center_off"] = a and [round(a[i] + a[i + 2] / 2 - w[i] - w[i + 2] / 2, 1) for i in (0, 1)]
    if verify:
        from . import verify as v
        try:
            bad = v.drc(data, cell, tech)
            ok, msgs, _ = v.lvs(data, cell, circuit, tech)
            report["verify"] = {"drc_clean": not bad, "drc_violations": bad, "lvs_match": ok, "lvs_messages": msgs}
        except LayoutError as e:
            report["warnings"].append("沒有做自動驗證：%s" % e)
    return files, report, plan


def clean(report):
    v = report["verify"]
    return v is None or (v["drc_clean"] and v["lvs_match"])

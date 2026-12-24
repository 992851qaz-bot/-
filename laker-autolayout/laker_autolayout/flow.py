"""整個流程的單一入口，CLI 與網頁共用。"""
from . import LayoutError, cdl, engine, export, plan as planmod


def load_circuit(text, tech, cfg, top=None):
    return cdl.load(text, tech.models, top or None, cfg["w_is_total"], cfg["case_sensitive"])


def run(circuit, tech, cfg, text="", verify=True, strict=False):
    """擺法文字 → 版圖 → 所有輸出檔。回傳 (檔案 dict, 報告 dict, 實際使用的 Plan)。

    text 空白時用內建規則。strict=False 時會把擺法對齊到實際 CDL 並列出調整。
    """
    notes = []
    if text.strip():
        plan, notes = planmod.adapt(planmod.parse(text, circuit), circuit, tech, cfg, strict)
    else:
        plan = planmod.heuristic(circuit, tech, cfg)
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

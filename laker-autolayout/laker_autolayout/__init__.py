"""AI plan + CDL + 製程參數 → 自動擺放與接線 → Laker Tcl / GDS。"""
__version__ = "0.1.0"


class LayoutError(Exception):
    """使用者可以修正的錯誤（CDL、plan、製程檔或參數有問題）。"""

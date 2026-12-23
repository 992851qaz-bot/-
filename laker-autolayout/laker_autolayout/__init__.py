"""AI plan + CDL + 製程參數 → 自動擺放與接線 → Laker Tcl / GDS。"""
__version__ = "0.2.0"


def resource(*parts):
    """讀取內附的文字檔（套件目錄外層）；單檔版會替換成內嵌內容。"""
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, *parts), encoding="utf-8") as f:
        return f.read()


class LayoutError(Exception):
    """使用者可以修正的錯誤（CDL、plan、製程檔或參數有問題）。"""

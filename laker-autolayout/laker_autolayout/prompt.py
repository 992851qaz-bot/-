"""產生給語言模型的提示詞。本工具不連網、不呼叫任何模型：
使用者自己複製提示詞、貼給想用的模型，再把回覆貼回來。"""
from .plan import default_fingers, dump, min_w

RULES = """你是資深的類比／客製 IC layout 工程師。請為下面的電路決定擺放方式，用「擺法文字」輸出。
工具會照你的文字擺放每一根 finger，並自動完成接線、well、tap、contact，你不需要給座標。

【格式】
ROW 名稱 : 元件 元件 元件 ...
  - 一行 ROW 是一列電晶體。第一行在畫面最上面，往下排；列內由左到右，各列自動水平置中。
  - 寫一次元件名稱 = 放一根 finger。M1*4 = 連續 4 根；(M1 M2 M2 M1)*2 = 整段重複。
  - |  分隔不相關的群組（工具只會在群組交界或單一元件內部自動補 tap，不會切開匹配群組）
  - +  分隔群組，並在此處強制放一條 tap
  - _  寫在群組頭尾，表示群組兩端加 dummy poly，例： _ M1 M2 M2 M1 _
NET 名稱 線寬um        指定電源、大電流或重要 net 的線寬，其他不用寫
PIN 名稱 left|right|top|bottom    指定 port 從哪一邊出，不寫就放在最近的位置
NOTE 說明              你的考量，以及需要設計者確認的事

【規則】
1. 每顆元件都要出現，名稱照抄。同一列只能放相同 type 且相同 bulk 的元件。
2. 元件的總 W 固定，每根 finger 的 W = 總 W / 出現總次數（跨列一起算）。
   結果必須落在格點上，而且不小於最小 finger W。可以自由決定次數，不必照原本的 nf。
3. 同一顆元件可以分散在多列，用來做 2D 同心排列，例如上列 M1 M2 M2 M1、下列 M2 M1 M1 M2。
4. 相鄰 finger 若 W 相同、且有共同的 source 或 drain net，會自動共用擴散區；左右方向由工具決定。
   沒有共同 net 就會斷開，既佔面積也破壞匹配，排順序時要考慮。
5. 每列上方走 source/drain/bulk，下方走 gate；不同列的同一條 net 用直向金屬連接，會連的列盡量相鄰。

【優先順序】
差動對、電流鏡、交叉耦合對的匹配與對稱 → 敏感或高速 net 要短 → 各列寬度接近、整體緊湊接近方形。

【範例】
```
NOTE 輸入對 2D 同心排列，尾電流源放在正下方縮短 TAIL
ROW P1 : M3 M4 M4 M3 M3 M4 M4 M3
ROW N1 : _ M1 M2 M2 M1 _
ROW N2 : _ M2 M1 M1 M2 _
ROW N3 : MT*4 + MB*2
NET VDD 1.0
PIN INP left
PIN INN left
```
"""

TAIL = "\n請先想清楚再回答，最後只輸出一個 ``` 區塊，裡面是完整的擺法文字。\n"


def describe(circuit, tech, cfg):
    out = ["【電路】%s" % circuit.name, "port：%s" % " ".join(circuit.ports),
           "元件（D G S B，總 W / L 單位 um，建議 finger 數）："]
    for d in circuit.devices:
        out.append("  %s  %s  D=%s G=%s S=%s B=%s  W=%g L=%g  %d 根"
                   % (d.name, d.type + ("" if d.model.lower() == d.type else "(%s)" % d.model),
                      d.d, d.g, d.s, d.b, d.w / 1000.0, d.l / 1000.0, default_fingers(d, tech, cfg)))
    out.append("限制：格點 %gum，finger W 最小 %gum、建議最大 %gum，每列寬度建議不超過 %gum"
               % (tech.grid / 1000.0, min_w(tech) / 1000.0, cfg["max_finger_w"], cfg["max_row_width"]))
    if cfg["net_width"]:
        out.append("使用者已指定線寬（優先於你的 NET）：%s" % ", ".join("%s=%g" % kv for kv in cfg["net_width"].items()))
    return "\n".join(out) + "\n"


def first(circuit, tech, cfg, note=""):
    return RULES + "\n" + describe(circuit, tech, cfg) + ("\n【設計者的要求】\n%s\n" % note.strip() if note.strip() else "") + TAIL


def fix(circuit, tech, cfg, text, error, note=""):
    return (first(circuit, tech, cfg, note)[:-len(TAIL)]
            + "\n【上一版擺法】\n```\n%s\n```\n\n【工具回報的錯誤】\n%s\n\n請修正這些錯誤，其他部分盡量保留。" % (text.strip(), error)
            + TAIL)


def improve(circuit, tech, cfg, plan, report, note=""):
    s, v = report["stats"], report["verify"]
    lines = ["尺寸 %g x %g um，面積 %g um2" % (s["width_um"], s["height_um"], s["area_um2"]),
             "各列寬度（由上到下）：%s" % ", ".join("%s=%g" % kv for kv in reversed(list(s["row_widths_um"].items()))),
             "擴散區斷開 %d 處；M2 總長 %g um，M3 總長 %g um" % (s["diffusion_breaks"], s["m2_length_um"], s["m3_length_um"]),
             "各 net 金屬長度 um：%s" % ", ".join("%s=%g" % kv for kv in
                                              sorted(s["net_length_um"].items(), key=lambda kv: -kv[1])[:40])]
    if v:
        lines.append("DRC %s，LVS %s" % ("通過" if v["drc_clean"] else "違規 %s" % v["drc_violations"],
                                         "一致" if v["lvs_match"] else "不一致 %s" % v["lvs_messages"]))
    lines += ["注意：" + w for w in report["plan_changes"] + report["warnings"]]
    return (first(circuit, tech, cfg, note)[:-len(TAIL)]
            + "\n【目前的擺法】\n```\n%s```\n\n【實際擺放接線的結果】\n%s\n" % (dump(plan), "\n".join(lines))
            + "\n請根據結果改出更好的一版：找出太長的 net、寬度不平均的列、多餘的斷開與浪費的面積，但不要犧牲匹配。"
              "用 NOTE 說明改了什麼、為什麼。" + TAIL)

"""製程檔（JSON，單位 um）→ 整數 nm，並做完整性檢查。"""
import json

from . import LayoutError, resource

LAYERS = ("nwell", "diff", "poly", "nplus", "pplus", "contact", "m1", "via1", "m2", "via2", "m3",
          "m2_label", "m3_label")
RULES = {
    "diff_space": "擴散區間距", "diff_enc_cont": "擴散區包 contact", "diff_min_area": "擴散區最小面積(um2)",
    "diff_width": "擴散區最小寬度",
    "poly_width": "poly 最小寬度(最小 L)", "poly_space": "poly 間距", "poly_ext_gate": "gate 伸出擴散區",
    "poly_diff_space": "field poly 到擴散區", "poly_enc_cont": "poly 包 contact",
    "cont_size": "contact 邊長", "cont_space": "contact 間距", "cont_gate_space": "擴散區 contact 到 gate",
    "poly_cont_diff_space": "poly contact 到擴散區",
    "nwell_enc_diff": "nwell 包 P 擴散區/N tap", "nwell_diff_space": "nwell 到外部擴散區",
    "nwell_space": "nwell 間距",
    "implant_enc_diff": "N+/P+ 包擴散區", "implant_width": "N+/P+ 最小寬度", "implant_space": "N+/P+ 間距",
    "m1_width": "", "m1_space": "", "m1_enc_cont": "", "m1_enc_via1": "", "m1_min_area": "(um2)",
    "via1_size": "", "via1_space": "", "m2_enc_via1": "",
    "m2_width": "", "m2_space": "", "m2_min_area": "(um2)", "m2_enc_via2": "",
    "via2_size": "", "via2_space": "", "m3_enc_via2": "",
    "m3_width": "", "m3_space": "", "m3_min_area": "(um2)",
    "tap_max_distance": "元件到 tap 最遠距離",
}


class Tech:
    def __init__(self, data):
        if not isinstance(data, dict):
            raise LayoutError("製程檔必須是 JSON 物件")
        for sec in ("layers", "rules", "models", "grid"):
            if sec not in data:
                raise LayoutError("製程檔缺少 '%s'" % sec)
        self.name = str(data.get("name", "tech"))
        self.grid = self._nm("grid", data["grid"])
        if self.grid < 1:
            raise LayoutError("grid 必須大於 0")
        self.layers = {}
        for k in LAYERS:
            lay = data["layers"].get(k)
            if not isinstance(lay, dict) or "name" not in lay or "gds" not in lay:
                raise LayoutError("製程檔 layers.%s 需要 name 與 gds" % k)
            gds = lay["gds"]
            if (not isinstance(gds, list) or len(gds) != 2
                    or not all(type(v) is int and 0 <= v < 32768 for v in gds)):
                raise LayoutError("layers.%s.gds 應為 [layer, datatype]" % k)
            name, purpose = str(lay["name"]), str(lay.get("purpose", "drawing"))
            for s in (name, purpose):
                if not s or any(c in s for c in "{}\\\n\r \t\"[]$;"):
                    raise LayoutError("layers.%s 名稱含有不支援的字元：%r" % (k, s))
            self.layers[k] = {"name": name, "purpose": purpose, "gds": tuple(gds)}
        seen = {}
        for k in LAYERS[:11]:
            g = self.layers[k]["gds"]
            if g in seen:
                raise LayoutError("layers.%s 與 layers.%s 的 gds 編號重複" % (k, seen[g]))
            seen[g] = k
        self.models = {}
        for k, v in data["models"].items():
            if v not in ("nmos", "pmos"):
                raise LayoutError("models.%s 必須是 nmos 或 pmos" % k)
            self.models[k] = v
        missing = [k for k in RULES if k not in data["rules"]]
        if missing:
            raise LayoutError("製程檔 rules 缺少：%s" % ", ".join(missing))
        self.rules = {}
        for k in RULES:
            v = data["rules"][k]
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
                raise LayoutError("rules.%s 必須是不小於 0 的數字" % k)
            if k.endswith("_area"):
                self.rules[k] = int(round(v * 1e6))
                continue
            nm = self._nm("rules." + k, v)
            if nm % self.grid:
                raise LayoutError("rules.%s = %g 不在 grid %g 上" % (k, v, data["grid"]))
            if nm == 0 and k.endswith(("_width", "_size", "_space", "_distance")):
                raise LayoutError("rules.%s 必須大於 0" % k)
            self.rules[k] = nm

    @staticmethod
    def _nm(what, v):
        if not isinstance(v, (int, float)) or abs(v * 1000 - round(v * 1000)) > 1e-6:
            raise LayoutError("%s = %r 必須是 0.001um 的整數倍" % (what, v))
        return int(round(v * 1000))

    def __getitem__(self, k):
        return self.rules[k]


def load(path):
    """path 為 None 時使用內附的示範製程。"""
    if path is None:
        return Tech(json.loads(resource("tech", "demo180.json")))
    with open(path, encoding="utf-8") as f:
        try:
            return Tech(json.load(f))
        except ValueError as e:
            raise LayoutError("製程檔 %s 不是合法 JSON：%s" % (path, e))

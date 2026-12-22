"""繁簡轉換：網頁沒有 OpenCC，用 build_damage.py 從 OpenCC 字典整理出的 zh.json 做最長詞比對；招式與名稱和 HUD 用的 OpenCC 一致，只有少數說明文字的用字略有差異。

字典來源：OpenCC（https://github.com/BYVoid/OpenCC，Apache License 2.0）。在網頁裡以 opencc 這個名稱載入，引擎不用改。
"""
import json
import os

_tables = None


def _load():
    global _tables
    if _tables is None:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "zh.json"), encoding="utf-8") as f:
            _tables = json.load(f)
    return _tables


class OpenCC:
    def __init__(self, config, table=None):
        chars, phrases = table or _load()[config]
        self.chars = dict(zip(chars[0], chars[1])) if isinstance(chars, list) else chars
        self.phrases = phrases
        self.heads = {}
        for phrase in phrases:
            self.heads.setdefault(phrase[0], set()).add(len(phrase))
        self.cache = {}

    def add(self, phrase, target):
        self.phrases[phrase] = target
        self.heads.setdefault(phrase[0], set()).add(len(phrase))

    def convert(self, text):
        hit = self.cache.get(text)
        if hit is None:
            hit = self._convert(text)
            if len(self.cache) < 20000:
                self.cache[text] = hit
        return hit

    def _convert(self, text):
        out, i = [], 0
        while i < len(text):
            for size in sorted(self.heads.get(text[i], ()), reverse=True):
                target = self.phrases.get(text[i:i + size])
                if target is not None:
                    out.append(target)
                    i += size
                    break
            else:
                out.append(self.chars.get(text[i], text[i]))
                i += 1
        return "".join(out)

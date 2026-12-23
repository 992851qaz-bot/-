"""本機網頁介面。只綁 127.0.0.1，不寫檔、不讀使用者指定的路徑。"""
import base64
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import LayoutError, ai, flow, plan as planmod
from .tech import Tech

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_BODY = 20 * 1024 * 1024


def _read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def _obj(text, what):
    try:
        return json.loads(text)
    except (TypeError, ValueError) as e:
        raise LayoutError("%s不是合法 JSON：%s" % (what, e))


def api(path, body):
    """處理一個 API 請求，回傳可轉 JSON 的 dict。"""
    if not isinstance(body, dict):
        raise LayoutError("請求格式錯誤")
    tech = Tech(_obj(body.get("tech"), "製程檔"))
    cfg = planmod.settings(_obj(body.get("settings"), "設定"))
    circuit = flow.load_circuit(str(body.get("cdl", "")), tech, cfg, str(body.get("top") or "") or None)
    note = str(body.get("note") or "")
    if path == "/api/plan":
        pl = ai.make_plan(circuit, tech, cfg, note) if body.get("ai") else flow.make_rule_plan(circuit, tech, cfg)
        return {"plan": pl}
    if path == "/api/prompt":
        return {"prompt": ai.offline_prompt(circuit, tech, cfg, note)}
    if path == "/api/run":
        files, rep = flow.run(circuit, tech, cfg, _obj(body.get("plan"), "Plan "))
        svg = files.pop(rep["cell"] + ".svg").decode("utf-8")
        return {"report": rep, "svg": svg,
                "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()}}
    return None


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, data, ctype="application/json; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _host_ok(self):          # 擋 DNS rebinding
        port = self.server.server_address[1]
        if self.headers.get("Host") in ("127.0.0.1:%d" % port, "localhost:%d" % port):
            return True
        self._json(403, {"error": "只接受本機連線"})
        return False

    def do_GET(self):
        if not self._host_ok():
            return
        if self.path == "/":
            self._send(200, _read("laker_autolayout", "web.html").encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/example":
            self._json(200, {"cdl": _read("examples", "ota.cdl"), "tech": _read("tech", "demo180.json"),
                             "settings": _read("examples", "settings.json")})
        else:
            self._json(404, {"error": "找不到"})

    def do_POST(self):
        if not self._host_ok():
            return
        # 要求 JSON content-type，讓其他網站無法跨站送出請求
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._json(415, {"error": "只接受 JSON"})
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            self.close_connection = True
            return self._json(413, {"error": "內容太大或長度不明"})
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
        except ValueError:
            return self._json(400, {"error": "不是合法 JSON"})
        try:
            res = api(self.path, body)
            self._json(200 if res is not None else 404, res if res is not None else {"error": "找不到"})
        except LayoutError as e:
            self._json(400, {"error": str(e)})
        except Exception as e:                       # 程式錯誤：終端機留紀錄，畫面給訊息
            self.log_error("%r", e)
            self._json(500, {"error": "內部錯誤：%r" % e})

    def log_message(self, fmt, *args):
        if not str(args[1:2] or "").startswith("('200"):
            BaseHTTPRequestHandler.log_message(self, fmt, *args)


def make_server(port):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def serve(port):
    s = make_server(port)
    print("請用瀏覽器開啟 http://127.0.0.1:%d  （Ctrl+C 結束）" % s.server_address[1])
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        s.server_close()
    return 0

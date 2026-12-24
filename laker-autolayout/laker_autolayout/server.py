"""本機網頁介面。只綁 127.0.0.1，不寫檔、不讀使用者指定的路徑。"""
import base64
import json
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import LayoutError, engine, flow, optimize as opt, plan as planmod, prompt, resource
from .tech import Tech

MAX_BODY = 20 * 1024 * 1024


def _obj(text, what):
    try:
        return json.loads(text)
    except (TypeError, ValueError) as e:
        raise LayoutError("%s不是合法 JSON：%s" % (what, e))


KIND = {"diff": "差動對", "cross": "交叉耦合對", "mirror": "電流鏡", "twin": "對稱元件", "inv": "反相器", "single": "單獨"}
EXAMPLES = [("COMPARATOR", "動態比較器", "comparator", ""), ("INV", "反相器 INV", "inv", ""), ("OTA", "OTA 放大器", "ota", ""),
            ("LOGIC", "邏輯閘", "logic", ""), ("OTA_AI", "OTA＋AI 平面圖", "ota", "ota_block")]


class Job:
    """背景執行的最佳化。瀏覽器每次查詢都會更新 seen，太久沒人看就停止。"""
    live = {}

    def __init__(self, work):
        self.state, self.result, self.error, self.halt = None, None, None, False
        self.seen = time.time()
        self.id = uuid.uuid4().hex
        for k in [k for k, j in Job.live.items() if time.time() - j.seen > 120]:
            Job.live.pop(k, None)
        Job.live[self.id] = self
        threading.Thread(target=self._run, args=(work,), daemon=True).start()

    def _run(self, work):
        try:
            self.result = work(self._progress, lambda: self.halt or time.time() - self.seen > 15)
        except LayoutError as e:
            self.error = str(e)
        except Exception as e:
            self.error = "內部錯誤：%r" % e

    def _progress(self, search, best, cost, done):
        self.state = {"tried": search.evals, "done": round(done, 3), "history": search.curve() + [[search.evals, round(
            100.0 * min(cost, search.base_cost) / search.base_cost, 1)]], "picture": search.picture(best)}


def _result(circuit, tech, cfg, note, files, rep, plan):
    svg = files.pop(rep["cell"] + ".svg").decode("utf-8")
    return {"report": rep, "svg": svg, "improve": prompt.improve(circuit, tech, cfg, plan, rep, note),
            "files": {k: base64.b64encode(v).decode("ascii") for k, v in files.items()}}


def api(path, body):
    """處理一個 API 請求，回傳可轉 JSON 的 dict。"""
    if not isinstance(body, dict):
        raise LayoutError("請求格式錯誤")
    if path == "/api/job":
        job = Job.live.get(str(body.get("id")))
        if not job:
            raise LayoutError("找不到這次的計算，請重新開始")
        job.seen = time.time()
        job.halt = job.halt or bool(body.get("stop"))
        if job.error or job.result:
            Job.live.pop(job.id, None)
        if job.error:
            raise LayoutError(job.error)
        return {"state": job.state, "result": job.result}
    tech = Tech(_obj(body.get("tech"), "製程檔"))
    cfg = planmod.settings(_obj(body.get("settings"), "設定"))
    circuit = flow.load_circuit(str(body.get("cdl", "")), tech, cfg, str(body.get("top") or "") or None)
    note = str(body.get("note") or "")
    text = str(body.get("place") or "")
    strict = bool(body.get("strict"))
    if path == "/api/look":                                     # 認電路 + 起始擺法簡圖
        plan, notes, _ = flow.base_plan(circuit, tech, cfg, text, strict)
        m = engine.generate(circuit, tech, *planmod.resolve(plan, circuit, tech, cfg)[:3], measure=True)
        return {"name": circuit.name, "changes": notes, "picture": opt.picture(m), "ports": len(circuit.ports),
                "devices": [[d.name, d.type, d.w / 1000.0, d.l / 1000.0, d.d, d.g, d.s, d.b] for d in circuit.devices],
                "groups": [[k, KIND[k], [x.name for x in ds]] for k, ds in planmod.analyze(circuit)],
                "ai": bool(text.strip())}
    if path == "/api/start":
        goal = str(body.get("goal") or "balanced")
        try:
            seconds = float(body.get("seconds") or 10)
        except (TypeError, ValueError):
            seconds = 0
        if goal not in opt.GOALS or not 1 <= seconds <= 600:
            raise LayoutError("最佳化目標或時間不正確（1~600 秒）")
        flow.base_plan(circuit, tech, cfg, text, strict)         # 有錯立刻回報
        return {"id": Job(lambda progress, stop: _result(circuit, tech, cfg, note, *flow.optimize(
            circuit, tech, cfg, text, strict=strict, seconds=seconds, goal=goal, progress=progress, stop=stop))).id}
    if path == "/api/rule":
        return {"place": planmod.dump(planmod.heuristic(circuit, tech, cfg))}
    if path == "/api/prompt":
        if body.get("error"):
            return {"prompt": prompt.fix(circuit, tech, cfg, text, str(body["error"]), note)}
        return {"prompt": prompt.first(circuit, tech, cfg, note)}
    if path == "/api/run":
        return _result(circuit, tech, cfg, note, *flow.run(circuit, tech, cfg, text, strict=strict))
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
            self._send(200, resource("laker_autolayout", "web.html").encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/example":
            self._json(200, {"examples": [{"id": i, "name": n, "cdl": resource("examples", c + ".cdl"),
                                           "place": resource("examples", p + ".txt") if p else ""} for i, n, c, p in EXAMPLES],
                             "tech": resource("tech", "demo180.json"),
                             "settings": resource("examples", "settings.json")})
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


def serve(port, browser=False):
    s = make_server(port)
    url = "http://127.0.0.1:%d" % s.server_address[1]
    print("請用瀏覽器開啟 %s  （Ctrl+C 結束）" % url, flush=True)
    if browser:
        webbrowser.open(url)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        s.server_close()
    return 0

"""Starts the packaged app with an empty data folder, loads the example extension through the panel and gives it a job.

    python tests/check_package.py build/Lendpaw dist/counter-1.0.0.paw
"""
import json, os, subprocess, sys, tempfile, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

app, paw = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
KEY, results, given = "test-key", [], []


class Site(BaseHTTPRequestHandler):      # a tiny website with a single job
    def log_message(self, *_): pass

    def reply(self, code, body=b""):
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer " + KEY: return self.reply(401)
        if given: time.sleep(1); return self.reply(204)
        given.append(1); self.reply(200, b'{"id": 1, "text": "hello"}')

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/api/pc/resultado/1": results.append(json.loads(body))
        self.reply(200, b"{}")


site = ThreadingHTTPServer(("127.0.0.1", 0), Site); threading.Thread(target=site.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    p = subprocess.Popen([str(app / "python/python.exe"), str(app / "app/lendpaw.py"), "--console"], env=os.environ | {"LENDPAW_DATA": d, "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        for _ in range(60):
            if (Path(d) / "panel.txt").exists(): break
            time.sleep(.5)
        base, token = (Path(d) / "panel.txt").read_text().split("#")

        def call(path, body=None):
            data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
            return json.load(urllib.request.urlopen(urllib.request.Request(base + "api/" + path, data=data, headers={"X-Token": token}), timeout=20))
        assert call("status")["extensions"] == []
        for f in ("", "panel.js", "style.css", "logo.svg"): assert urllib.request.urlopen(base + f).status == 200
        done = call("install", {"ticket": call("stage", paw.read_bytes())["ticket"]}); assert done == {"id": "counter", "restart": False, "error": ""}, done
        c = call("put", {"id": "", "module": "counter", "name": "Test", "url": f"http://127.0.0.1:{site.server_port}", "key": KEY})["id"]
        for _ in range(60):
            x = call("connection?" + c)
            if x["usage"]["total"] and x["since"]: break
            time.sleep(.25)
        assert results == [{"total": 5}] and x["usage"]["total"] == 1 and x["usage"]["failed"] == 0 and x["ip"] == "127.0.0.1" and x["version"] == "1.0.0", x
        assert x["days"][-1][1] == 1 and len(x["days"]) == 30 and x["history"][0]["detail"] == "5 letters", x
        call("uninstall", {"id": "counter"}); assert call("status")["connections"][0]["color"] == "red"
        call("remove", {"id": c}); assert call("status")["connections"] == []
        print("OK")
    finally:
        p.kill(); p.wait(); print((Path(d) / "log.txt").read_text(encoding="utf-8"))

"""Lendpaw: one tray program that lets your own websites use this PC. Each folder in modules/ is something it can do.

It only connects outwards (no open ports). The panel opens in the browser and answers this PC only.
Everything it stores is in data/: config.json (connections and keys), usage.db, log.txt.   --console: no tray icon.
"""
import hmac, importlib.util, json, logging, logging.handlers, os, re, secrets, sqlite3, subprocess, sys, threading, time, webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import SPANISH, VERSION, WIN, log, tr  # noqa: E402

TESTING = "LENDPAW_DATA" in os.environ
DATA = Path(os.environ.get("LENDPAW_DATA", HERE.parent / "data"))


class Hub:
    def __init__(self):
        self.data, self.closing, self.icon, self.lock = DATA, False, None, threading.RLock()
        try: cfg = json.loads((DATA / "config.json").read_text(encoding="utf-8"))
        except FileNotFoundError: cfg = {}
        self.paused = bool(cfg.get("paused"))
        with closing(self.db()) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS usage(at REAL, connection TEXT, ok INTEGER, seconds REAL, detail TEXT)")
        self.modules = {}
        for f in sorted((HERE / "modules").glob("*/module.py")):
            try:
                spec = importlib.util.spec_from_file_location("module_" + f.parent.name, f)
                m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
                self.modules[f.parent.name] = m.Module
            except Exception:
                log.exception("Could not load module %s", f.parent.name)      # a broken one does not stop the rest
        self.connections, self.threads, self.others = {}, {}, []
        for c in cfg.get("connections", []):
            if c.get("module") in self.modules: self.start(c)
            else: self.others.append(c)      # kept in the file, in case the module comes back

    def db(self):
        return sqlite3.connect(DATA / "usage.db", timeout=10)

    def start(self, cfg):
        x = self.modules[cfg["module"]](cfg, self)
        self.connections[x.id] = x
        self.threads[x.id] = threading.Thread(target=x.loop, daemon=True); self.threads[x.id].start()

    def save(self):
        with self.lock:
            cfg = {"paused": self.paused, "connections": [x.cfg | {"enabled": x.enabled} for x in self.connections.values()] + self.others}
            tmp = DATA / "config.tmp"
            tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8"); tmp.replace(DATA / "config.json")

    # ---- what the panel can do ----
    def pause(self, value):
        self.paused = bool(value); self.save(); self.changed()

    def enable(self, i, value):
        self.connections[i].enabled = bool(value); self.save(); self.changed()

    def add(self, module, name, url, key):
        name, url, key = str(name).strip()[:60], str(url).strip().rstrip("/"), str(key).strip()
        u = urlparse(url)
        if module not in self.modules or not key or not re.fullmatch(r"[\x21-\x7e]{1,300}", key):
            raise ValueError(tr("Check the module and the key", "Revisá la función y la clave"))
        # The key travels in every request: plain http only inside this PC
        if not u.hostname or not (u.scheme == "https" or u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")):
            raise ValueError(tr("The address must start with https://", "La dirección tiene que empezar con https://"))
        with self.lock:
            self.start({"id": secrets.token_hex(4), "module": module, "name": name or u.hostname, "url": url, "key": key, "enabled": True})
        self.save(); self.changed()

    def remove(self, i):
        with self.lock:
            self.connections.pop(i).removed = True; self.threads.pop(i)
        self.save(); self.changed()

    def record(self, connection, ok, seconds, detail):
        with closing(self.db()) as c, c:
            c.execute("INSERT INTO usage VALUES(?,?,?,?,?)", (time.time(), connection, ok, seconds, detail))

    def changed(self):
        if self.icon:
            try:
                self.icon.icon = picture(self.color()); self.icon.update_menu()
            except Exception: pass

    def color(self):
        c = [x.color for x in list(self.connections.values()) if x.enabled]
        return "#e74c3c" if "red" in c else "#2ecc71" if "green" in c else "#f39c12"

    def summary(self):
        d = time.localtime(); today = time.mktime((d.tm_year, d.tm_mon, d.tm_mday, 0, 0, 0, 0, 0, -1))
        with closing(self.db()) as c:
            usage = {r[0]: r[1:] for r in c.execute(
                "SELECT connection, SUM(at>=?), SUM(at>=?), COUNT(*), SUM(ok=0) FROM usage GROUP BY connection", (today, today - 29 * 86400))}
            recent = [dict(zip(("at", "connection", "ok", "detail"), r)) for r in
                      c.execute("SELECT at, connection, ok, detail FROM usage ORDER BY at DESC LIMIT 15")]
        return {"version": VERSION, "spanish": SPANISH, "paused": self.paused, "recent": recent,
                "modules": [{"id": k, "title": m.title, "description": m.description} for k, m in self.modules.items()],
                "connections": [{"id": x.id, "name": x.name, "url": x.cfg["url"], "module": x.title, "enabled": x.enabled, "status": x.status,
                                 "color": x.color, "usage": usage.get(x.id, (0, 0, 0, 0))} for x in list(self.connections.values())]}


# ---------- Panel (this PC only) ----------
def panel(hub):
    token = secrets.token_urlsafe(24)
    actions = {"/api/pause": lambda d: hub.pause(d["value"]), "/api/enable": lambda d: hub.enable(d["id"], d["value"]),
               "/api/add": lambda d: hub.add(d["module"], d["name"], d["url"], d["key"]), "/api/remove": lambda d: hub.remove(d["id"])}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass

        def reply(self, code, body=b"{}", kind="application/json"):
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                         ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")):
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)

        def allowed(self):
            # Fixed Host + token in a header: no other web page open on this PC can control the panel
            return (self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
                    and hmac.compare_digest(self.headers.get("X-Token", "").encode(), token.encode()))

        def do_GET(self):
            f = {"/": ("index.html", "text/html; charset=utf-8"), "/panel.js": ("panel.js", "text/javascript; charset=utf-8")}.get(self.path)
            if f: return self.reply(200, (HERE / "panel" / f[0]).read_bytes(), f[1])
            if not self.allowed(): return self.reply(403)
            if self.path != "/api/status": return self.reply(404)
            self.reply(200, json.dumps(hub.summary()).encode())

        def do_POST(self):
            if not self.allowed(): return self.reply(403)
            if self.path not in actions: return self.reply(404)
            try:
                size = int(self.headers.get("Content-Length", 0))
                actions[self.path](json.loads(self.rfile.read(size)) if 0 < size < 5000 else {})
            except (KeyError, TypeError):
                return self.reply(400, json.dumps({"error": "Bad request"}).encode())
            except ValueError as e:
                return self.reply(400, json.dumps({"error": str(e)}).encode())
            self.reply(200, json.dumps(hub.summary()).encode())

    s = ThreadingHTTPServer(("127.0.0.1", 0), Handler); s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}/#{token}"


def open_panel(url):
    for v in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
        if edge.exists():
            subprocess.Popen([str(edge), "--app=" + url, "--window-size=600,800"]); return
    webbrowser.open(url)


def picture(color):
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (64, 64)); d = ImageDraw.Draw(im)
    for box in ((2, 20, 16, 38), (15, 5, 30, 25), (34, 5, 49, 25), (48, 20, 62, 38), (14, 27, 50, 60)):      # a paw
        d.ellipse(box, fill="#5b68ff")
    d.ellipse((38, 38, 63, 63), fill=color, outline="white", width=3)
    return im


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(DATA / "log.txt", maxBytes=300_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S")); log.addHandler(h); log.setLevel(logging.INFO)
    address = DATA / "panel.txt"
    if WIN and not TESTING:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW(None, False, "Lendpaw")
        if ctypes.get_last_error() == 183:      # already open: just show its panel
            try: open_panel(address.read_text().strip())
            except OSError: pass
            return
        k.SetPriorityClass(ctypes.c_void_p(-1), 0x4000)      # low priority, to stay out of the way
    (DATA / "pid.txt").write_text(str(os.getpid()))
    log.info("Lendpaw %s", VERSION)
    hub = Hub()
    url = panel(hub); address.write_text(url)

    def finish():
        hub.closing = True
        for x in list(hub.connections.values()): threading.Thread(target=x.goodbye, daemon=True).start()
        end = time.time() + 8
        for t in list(hub.threads.values()): t.join(max(0, end - time.time()))      # time to hand back unfinished jobs
    if "--console" in sys.argv:
        log.addHandler(logging.StreamHandler(sys.stdout))
        try:
            while True: time.sleep(1)
        except KeyboardInterrupt: finish()
        return
    import pystray
    from pystray import Menu, MenuItem as Item

    def close(i, *_): finish(); i.stop()

    def rows():
        yield Item(tr("Open panel", "Abrir el panel"), lambda *_: open_panel(url), default=True)
        yield Menu.SEPARATOR
        for x in list(hub.connections.values()):
            yield Item(f"{x.name}: {x.status}"[:90], lambda *_, x=x: hub.enable(x.id, not x.enabled), checked=lambda _, x=x: x.enabled)
        yield Menu.SEPARATOR
        yield Item(tr("Pause everything", "Pausar todo"), lambda *_: hub.pause(not hub.paused), checked=lambda _: hub.paused)
        yield Item(tr("View log", "Ver registro"), lambda *_: os.startfile(DATA / "log.txt"))
        yield Item(tr("Exit", "Salir"), close)
    hub.icon = pystray.Icon("lendpaw", picture(hub.color()), "Lendpaw", Menu(rows))
    if not hub.connections: open_panel(url)      # first run: nothing to do until a website is added
    hub.icon.run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Closed by an error"); raise

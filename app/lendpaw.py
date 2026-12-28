"""Lendpaw: a tray program that lets your own websites use this PC. What it can do comes in extensions (.paw files).

It only connects outwards (no open ports). The panel opens in the browser and answers this PC only.
Everything it stores is in data/: config.json (connections and keys), extensions/, usage.db, log.txt.   --console: no tray icon.
"""
import hmac, json, logging, logging.handlers, os, re, secrets, shutil, sqlite3, subprocess, sys, threading, time, webbrowser
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from extensions import BadPackage, Store  # noqa: E402
from lendpaw_sdk import VERSION, WIN, language, log, shown, tr  # noqa: E402
from updater import Updater  # noqa: E402

TESTING = "LENDPAW_DATA" in os.environ
DATA = Path(os.environ.get("LENDPAW_DATA", HERE.parent / "data"))
COLORS = {"green": "#34d399", "busy": "#f0abfc", "orange": "#fbbf24", "red": "#f87171", "gray": "#8b7fa3"}


class Hub:
    def __init__(self):
        self.data, self.closing, self.icon, self.lock, self.started = DATA, False, None, threading.RLock(), time.time()
        shutil.rmtree(DATA / "work", ignore_errors=True); (DATA / "work").mkdir(parents=True)
        try: cfg = json.loads((DATA / "config.json").read_text(encoding="utf-8"))
        except FileNotFoundError: cfg = {}
        self.paused = bool(cfg.get("paused")); language(cfg.get("language"))
        with closing(self.db()) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS usage(at REAL, connection TEXT, ok INTEGER, seconds REAL, detail TEXT)")
            c.execute("CREATE INDEX IF NOT EXISTS usage_connection ON usage(connection, at)")
        self.store = Store(DATA / "extensions")
        self.config = {c["id"]: {"added": None} | c for c in cfg.get("connections", [])}      # in the order they were added
        self.running, self.threads = {}, {}
        for i in self.config: self.start(i)
        self.updater = Updater(self, cfg.get("remind") or {})

    def db(self):
        return sqlite3.connect(DATA / "usage.db", timeout=10)

    def start(self, i):
        c = self.config[i]
        if c["module"] not in self.store.loaded: return      # stays in the list, waiting for its extension
        x = self.store.loaded[c["module"]](c, self)
        self.running[i] = x
        self.threads[i] = threading.Thread(target=x.loop, daemon=True); self.threads[i].start()

    def halt(self, ids, wait=8):
        """Stops connections, giving them time to hand back what they were doing."""
        stopped = [(self.running.pop(i), self.threads.pop(i)) for i in ids if i in self.running]
        for x, _ in stopped:
            x.removed = True; threading.Thread(target=x.goodbye, daemon=True).start()
        end = time.time() + wait
        for _, t in stopped: t.join(max(0, end - time.time()))

    def save(self):
        tmp = DATA / "config.tmp"
        tmp.write_text(json.dumps({"language": language(), "paused": self.paused, "remind": self.updater.remind, "connections": list(self.config.values())}, indent=2), encoding="utf-8")
        tmp.replace(DATA / "config.json")

    def quit(self):
        self.closing = True; self.halt(list(self.running))
        if self.icon: self.icon.stop()
        else: os._exit(0)

    # ---- what the panel can do ----
    def speak(self, value):
        with self.lock: language(value); self.save()
        self.changed()

    def pause(self, value):
        with self.lock: self.paused = bool(value); self.save()
        self.changed()

    def enable(self, i, value):
        with self.lock:
            self.config[i]["enabled"] = bool(value); self.save()
            if i in self.running: self.running[i].enabled = bool(value)
        self.changed()

    def put(self, i, module, name, url, key):
        """Adds a connection (i empty) or changes one. An empty key keeps the one it had."""
        name, url, key, u = str(name).strip()[:60], str(url).strip().rstrip("/"), str(key).strip(), urlparse(str(url).strip())
        old = self.config[i] if i else None
        module = old["module"] if old else module
        if not old and module not in self.store.loaded: raise ValueError(tr("Choose an extension", "Elegí una extensión"))
        # The key travels in every request: plain http only inside this PC
        if not u.hostname or u.username or u.query or u.fragment or not (u.scheme == "https" or u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")):
            raise ValueError(tr("The address must start with https://", "La dirección tiene que empezar con https://"))
        if old and not key:
            if urlparse(old["url"])[:2] != u[:2]: raise ValueError(tr("Enter the key again to use another address", "Para cambiar la dirección, poné la clave de nuevo"))
            key = old["key"]
        if not re.fullmatch(r"[\x21-\x7e]{1,300}", key): raise ValueError(tr("Check the key", "Revisá la clave"))
        with self.lock:
            if old: self.halt([i])
            else: i = secrets.token_hex(4)
            self.config[i] = (old or {"id": i, "module": module, "enabled": True, "added": time.time()}) | {"name": name or u.hostname, "url": url, "key": key}
            self.save(); self.start(i)
        self.changed()
        return {"id": i}

    def remove(self, i):
        with self.lock:
            del self.config[i]; self.halt([i]); self.save()
        with closing(self.db()) as c, c: c.execute("DELETE FROM usage WHERE connection=?", (i,))
        self.changed()

    def install(self, ticket):
        with self.lock:
            i = self.store.stage_id(ticket)
            using = [k for k, c in self.config.items() if c["module"] == i]
            self.halt(using)
            try: i, restart = self.store.install(ticket)
            finally:
                for k in using: self.start(k)
        log.info("Extension %s %s installed", i, self.store.manifests[i]["version"]); self.changed()
        return {"id": i, "restart": restart, "error": self.store.errors.get(i, "")}

    def uninstall(self, i):
        with self.lock:
            if i not in self.store.manifests: raise KeyError(i)
            self.halt([k for k, c in self.config.items() if c["module"] == i])
            self.store.remove(i)
        log.info("Extension %s removed", i); self.changed()

    def record(self, connection, ok, seconds, detail):
        with closing(self.db()) as c, c:
            c.execute("INSERT INTO usage VALUES(?,?,?,?,?)", (time.time(), connection, ok, seconds, detail))

    def changed(self):
        if self.icon:
            try:
                self.icon.icon = paw(COLORS[self.color()]); self.icon.update_menu()
            except Exception: pass

    def color(self):
        c = {x.color for x in list(self.running.values()) if x.enabled}
        return next((k for k in ("red", "busy", "green") if k in c), "orange")

    # ---- what the panel shows ----
    def row(self, c, usage):
        x, m = self.running.get(c["id"]), self.store.manifests.get(c["module"])
        state = {"status": x.status, "color": x.color, "ip": x.site.ip, "since": x.since, "activity": x.activity, "fraction": x.fraction, "job_since": x.job_since,
                 "sent": x.site.sent, "received": x.site.received, "contact": x.site.last_contact} if x else {
                 "status": tr("The extension does not load", "La extensión no carga") if m else tr("Extension missing", "Falta la extensión"), "color": "red", "ip": "",
                 "since": None, "activity": "", "fraction": None, "job_since": None, "sent": 0, "received": 0, "contact": None}
        return {k: c[k] for k in ("id", "name", "url", "enabled", "module", "added")} | state | {
            "extension": m["name"] if m else c["module"], "version": m["version"] if m else "", "usage": usage.get(c["id"], EMPTY)}

    def usage(self, only=None):
        d = time.localtime(); today = time.mktime((d.tm_year, d.tm_mon, d.tm_mday, 0, 0, 0, 0, 0, -1))
        with closing(self.db()) as c:
            return {r[0]: dict(zip(EMPTY, r[1:])) for r in c.execute(
                "SELECT connection, SUM(at>=?), SUM(at>=?), COUNT(*), SUM(ok=0), SUM(seconds), MAX(at) FROM usage WHERE ? IS NULL OR connection=? GROUP BY connection",
                (today, today - 29 * 86400, only, only))}

    def summary(self):
        usage = self.usage()
        return {"version": VERSION, "language": language(), "update": self.updater.state(), "paused": self.paused, "started": self.started, "now": time.time(),
                "connections": [self.row(c, usage) for c in list(self.config.values())],
                "extensions": [m | {"error": self.store.errors.get(i, ""), "loaded": i in self.store.loaded, "connections": sum(c["module"] == i for c in list(self.config.values()))}
                               for i, m in list(self.store.manifests.items())]}

    def detail(self, i):
        c = self.config[i]
        with closing(self.db()) as db:
            days = dict(db.execute("SELECT date(at,'unixepoch','localtime') d, COUNT(*) FROM usage WHERE connection=? AND at>? GROUP BY d", (i, time.time() - 31 * 86400)))
            history = [dict(zip(("at", "ok", "seconds", "detail"), r)) for r in
                       db.execute("SELECT at, ok, seconds, detail FROM usage WHERE connection=? ORDER BY at DESC LIMIT 100", (i,))]
        noon = time.mktime(time.localtime()[:3] + (12, 0, 0, 0, 0, -1))
        dates = [time.strftime("%Y-%m-%d", time.localtime(noon - k * 86400)) for k in range(29, -1, -1)]
        return self.row(c, self.usage(i)) | {"days": [[d, days.get(d, 0)] for d in dates], "history": history, "about": self.store.manifests.get(c["module"])}


EMPTY = {"today": 0, "month": 0, "total": 0, "failed": 0, "seconds": 0, "last": None}


# ---------- Panel (this PC only) ----------
def panel(hub, last=None):
    """last: the address before an update. Using it again lets the open panel carry on by itself."""
    token = last.fragment if last else secrets.token_urlsafe(24)
    files = {"/": ("index.html", "text/html; charset=utf-8"), "/panel.js": ("panel.js", "text/javascript; charset=utf-8"),
             "/style.css": ("style.css", "text/css; charset=utf-8"), "/logo.svg": ("logo.svg", "image/svg+xml")}
    actions = {"/api/pause": lambda d: hub.pause(d["value"]), "/api/enable": lambda d: hub.enable(d["id"], d["value"]),
               "/api/put": lambda d: hub.put(d["id"], d["module"], d["name"], d["url"], d["key"]), "/api/remove": lambda d: hub.remove(d["id"]),
               "/api/install": lambda d: hub.install(d["ticket"]), "/api/uninstall": lambda d: hub.uninstall(d["id"]),
               "/api/language": lambda d: hub.speak(d["value"]), "/api/check": lambda d: {"ok": hub.updater.check()}, "/api/later": lambda d: hub.updater.later(), "/api/update": lambda d: hub.updater.start()}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass

        def reply(self, code, body=None, kind="application/json"):
            body = body if isinstance(body, bytes) else json.dumps(shown(body or {})).encode()
            self.send_response(code)
            for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                         ("Content-Security-Policy", "default-src 'none'; style-src 'self'; img-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")):
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)

        def allowed(self):
            # Fixed Host + token in a header: no other web page open on this PC can control the panel
            return (self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
                    and hmac.compare_digest(self.headers.get("X-Token", "").encode(), token.encode()))

        def do_GET(self):
            path, _, query = self.path.partition("?")
            if path in files: return self.reply(200, (HERE / "panel" / files[path][0]).read_bytes(), files[path][1])
            if not self.allowed(): return self.reply(403)
            if path == "/api/status": return self.reply(200, hub.summary())
            if path == "/api/connection" and query in hub.config: return self.reply(200, hub.detail(query))
            self.reply(404)

        def do_POST(self):
            if not self.allowed(): self.close_connection = True; return self.reply(403)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if self.path == "/api/stage": return self.reply(200, hub.store.stage(self.rfile, size))
                if self.path not in actions: return self.reply(404)
                self.reply(200, actions[self.path](json.loads(self.rfile.read(size)) if 0 < size < 5000 else {}))
            except (KeyError, TypeError, AttributeError): log.exception("Panel"); self.reply(400, {"error": "Bad request"})
            except ValueError as e: self.reply(400, {"error": str(e)})
            except OSError as e: log.exception("Panel"); self.reply(500, {"error": str(e)[:200]})

    ThreadingHTTPServer.daemon_threads, ThreadingHTTPServer.allow_reuse_address = True, False      # on Windows, "reuse" would share the port
    try: s = ThreadingHTTPServer(("127.0.0.1", last.port if last else 0), Handler)
    except OSError: s = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_port}/#{token}"


def open_panel(url):
    for v in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
        if edge.exists():
            subprocess.Popen([str(edge), "--app=" + url, "--window-size=1240,760"]); return
    webbrowser.open(url)


def paw(dot=None, size=64):
    """The logo: a paw from violet to fuchsia, with a dot for the state."""
    from PIL import Image, ImageChops, ImageDraw
    k = 4; shape = Image.new("L", (64 * k, 64 * k)); d = ImageDraw.Draw(shape)
    for box in ((3, 21, 17, 39), (16, 6, 30, 26), (34, 6, 48, 26), (47, 21, 61, 39)): d.ellipse([v * k for v in box], fill=255)
    d.ellipse([v * k for v in (17, 30, 47, 54)], fill=255); d.ellipse([v * k for v in (12, 40, 32, 58)], fill=255); d.ellipse([v * k for v in (32, 40, 52, 58)], fill=255)
    g = Image.linear_gradient("L").resize(shape.size); g = ImageChops.add(g, g.rotate(90), 2)
    im = Image.merge("RGB", [g.point(lambda v, a=a, b=b: int(a + (b - a) * v / 255)) for a, b in zip((139, 92, 246), (232, 60, 190))]); im.putalpha(shape)
    if dot: ImageDraw.Draw(im).ellipse([v * k for v in (38, 38, 63, 63)], fill=dot, outline="white", width=3 * k)
    return im.resize((size, size), Image.LANCZOS)


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(DATA / "log.txt", maxBytes=500_000, backupCount=1, encoding="utf-8")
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
    updated = "--updated" in sys.argv or "--update-failed" in sys.argv
    try: last = urlparse(address.read_text().strip()) if updated else None
    except OSError: last = None
    url = panel(hub, last if last and last.port and last.fragment else None); address.write_text(url)
    if "--console" in sys.argv:
        log.addHandler(logging.StreamHandler(sys.stdout))
        try:
            while True: time.sleep(1)
        except KeyboardInterrupt: hub.quit()
    import pystray
    from pystray import Menu, MenuItem as Item

    def rows():
        yield Item(tr("Open Lendpaw", "Abrir Lendpaw"), lambda *_: open_panel(url), default=True)
        if hub.updater.found:
            v = hub.updater.found[0]["version"]; yield Item(tr(f"New version: {v}", f"Versión nueva: {v}"), lambda *_: open_panel(url))
        yield Menu.SEPARATOR
        for x in list(hub.running.values()):
            yield Item(f"{x.name}: {shown(x.status)}"[:90], lambda *_, x=x: hub.enable(x.id, not x.enabled), checked=lambda _, x=x: x.enabled)
        yield Menu.SEPARATOR
        yield Item(tr("Pause everything", "Pausar todo"), lambda *_: hub.pause(not hub.paused), checked=lambda _: hub.paused)
        yield Item(tr("View log", "Ver registro"), lambda *_: os.startfile(DATA / "log.txt"))
        yield Item(tr("Exit", "Salir"), lambda *_: hub.quit())
    hub.icon = pystray.Icon("lendpaw", paw(COLORS[hub.color()]), "Lendpaw", Menu(rows))
    if not hub.config and not updated: open_panel(url)      # nothing to do until something is added
    hub.icon.run()
    logging.shutdown(); os._exit(0)      # graphics libraries used by extensions can crash while Python closes


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Closed by an error"); raise

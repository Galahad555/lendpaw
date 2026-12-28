"""Shared by every module: talking to a website, knowing when the PC is busy, and the work loop.

A module is a folder in modules/ with a module.py that defines `class Module(Base)`. See docs/MODULES.md.
"""
import json, logging, ssl, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

VERSION = (Path(__file__).resolve().parent / "VERSION").read_text().strip()
WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000
log = logging.getLogger("lendpaw")

ctx = ssl.create_default_context()
try:
    import certifi; ctx.load_verify_locations(certifi.where())
except Exception:
    pass


def _spanish():
    if not WIN:
        return False
    import ctypes
    return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A


SPANISH = _spanish()


def tr(en, es):
    """Every text the user sees is written in English and Spanish; Windows' language picks one."""
    return es if SPANISH else en


class Rejected(Exception):
    def __init__(self, code, text):
        super().__init__(text); self.code = code


class Cancelled(Exception):
    pass


class Website:
    def __init__(self, url, key):
        self.base, self.key = url.rstrip("/") + "/api/pc", key.strip()

    def call(self, method, path, data=None, timeout=40, **query):
        """data: bytes are sent raw, anything else as JSON. Returns (status, bytes)."""
        kind = "application/octet-stream"
        if data is not None and not isinstance(data, bytes):
            data, kind = json.dumps(data).encode(), "application/json"
        url = f"{self.base}/{path}" + ("?" + urllib.parse.urlencode(query) if query else "")
        r = urllib.request.Request(url, data=data if data is not None else (b"" if method == "POST" else None), method=method, headers={
            "Authorization": "Bearer " + self.key, "User-Agent": f"Lendpaw/{VERSION}", "Content-Type": kind})
        try:
            with urllib.request.urlopen(r, timeout=timeout, context=ctx if url.startswith("https") else None) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            raise Rejected(e.code, e.read(300).decode("utf-8", "replace")) from None


def full_screen():
    """A game or program in full screen (Windows already knows, asking is free)."""
    if not WIN:
        return False
    import ctypes
    e = ctypes.c_int(0)
    return ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(e)) == 0 and e.value in (2, 3, 4)


def gpu_busy():
    """Other programs using the graphics card (NVIDIA only; when unknown, assume it is free)."""
    if not WIN:
        return False
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, creationflags=NO_WINDOW)
        used, free = [int(v) for v in r.stdout.splitlines()[0].split(",")]
        return used >= 60 or free < 3000
    except Exception:
        return False


class Base:
    """One connection: this PC working for one website. The same module can have several connections."""
    title = description = ""

    def __init__(self, cfg, hub):
        self.hub, self.cfg, self.id = hub, cfg, cfg["id"]
        self.name, self.enabled = cfg.get("name") or self.title, cfg.get("enabled", True)
        self.site = Website(cfg["url"], cfg["key"])
        self.status, self.color = tr("Starting", "Arrancando"), "orange"
        self.removed = self.ready = self.announced = False

    # ---- what each module changes ----
    def prepare(self):
        """Runs once before the first job. Returns a text if the module cannot work on this PC."""

    def wait_reason(self):
        """A text when it is better not to work right now (a game, a busy card)."""
        return ""

    def params(self):
        """Sent as query parameters when asking for work."""
        return {}

    def work(self, job):
        """Does the job and returns a short text for the history. Raises Cancelled if it was interrupted."""
        raise NotImplementedError

    def report_error(self, job, text):
        self.site.call("POST", f"error/{job['id']}", {"texto": text}, timeout=10)

    # ---- common ----
    def stopping(self):
        return self.hub.closing or self.hub.paused or not self.enabled or self.removed

    def show(self, text, color="orange"):
        if (text, color) != (self.status, self.color):
            self.status, self.color = text, color
            log.info("%s: %s", self.name, text)
            self.hub.changed()

    def goodbye(self):
        if self.announced:
            self.announced = False
            try: self.site.call("POST", "chau", timeout=5)
            except Exception: pass

    def sleep(self, seconds):
        """Wakes up early if the user pauses, resumes or closes."""
        end, before = time.time() + seconds, self.stopping()
        while time.time() < end and not self.hub.closing and self.stopping() == before:
            time.sleep(.3)

    def loop(self):
        wait = 5
        while not (self.hub.closing or self.removed):
            reason = tr("Turned off", "Desactivado") if not self.enabled else tr("Paused", "En pausa") if self.hub.paused else ""
            if not reason and not self.ready:
                try: reason = self.prepare() or ""
                except Exception as e: log.exception("Could not prepare"); reason = f"{tr('Could not start', 'No se pudo preparar')}: {e}"[:150]
                self.ready = not reason
            reason = reason or self.wait_reason()
            if reason:
                self.goodbye(); self.show(reason, "orange" if self.enabled else "gray"); self.sleep(10)
                continue
            try:
                self.announced = True
                code, body = self.site.call("GET", "pedir", **self.params())
                wait = 5
                if code == 200:
                    self.run(json.loads(body))
                self.show(tr("Connected, waiting for work", "Conectado, esperando trabajos"), "green")
            except Rejected as e:
                self.show(tr("The key is not correct", "La clave no es correcta") if e.code == 401 else
                          tr("The website blocked the connection", "La página bloqueó la conexión") if e.code == 403 else
                          tr(f"The website answered error {e.code}, retrying", f"La página contestó error {e.code}, reintento"), "red")
                self.sleep(60 if e.code in (401, 403) else wait); wait = min(60, wait * 2)
            except Exception as e:
                self.show(tr("Cannot reach the website, retrying", "Sin conexión con la página, reintento"), "red"); log.info(repr(e)[:200])
                self.sleep(wait); wait = min(60, wait * 2)
        self.goodbye()

    def run(self, job):
        self.show(tr("Working", "Trabajando"), "green")
        t0, ok, detail = time.time(), False, ""
        try:
            detail = self.work(job) or ""; ok = True
        except Cancelled:
            log.info("%s: job cancelled", self.name); return
        except Rejected as e:
            detail = tr(f"The website rejected the result: {e.code}", f"La página no aceptó el resultado: {e.code}")
        except Exception as e:
            log.exception("%s: a job failed", self.name); detail = str(e)[:200] or repr(e)[:200]
            try: self.report_error(job, detail)
            except Exception: pass
        log.info("%s: %s (%.1f s)", self.name, detail, time.time() - t0)
        self.hub.record(self.id, ok, time.time() - t0, detail)


class Heartbeat:
    """Reports progress every few seconds during a job. On 410 the website no longer needs it: `wanted` becomes False."""
    def __init__(self, send, every=4):
        self.send, self.every, self.wanted, self.done = send, every, True, threading.Event()

    def _run(self):
        while not self.done.wait(self.every):
            try: self.send()
            except Rejected as e:
                if e.code == 410: self.wanted = False; return
            except Exception: pass

    def __enter__(self):
        threading.Thread(target=self._run, daemon=True).start(); return self

    def __exit__(self, *_):
        self.done.set()

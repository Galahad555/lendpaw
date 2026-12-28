"""What extensions import: the base class, the connection to the website and a few helpers. See docs/EXTENSIONS.md.

    from lendpaw_sdk import Base, Cancelled, Heartbeat, Rejected, full_screen, gpu_busy, tr
"""
import http.client, json, logging, ssl, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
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


LANGUAGES, _language = ("en", "es"), "en"


def language(new=None):
    """The language chosen in the panel. With a value, changes it."""
    global _language
    if new in LANGUAGES: _language = new
    return _language


class Text(str):
    """A text that remembers both languages, so what is already on screen changes with the language."""
    def __new__(cls, en, es):
        t = super().__new__(cls, es if _language == "es" else en); t.en, t.es = en, es
        return t


def tr(en, es):
    """Every text the user sees is written in English and Spanish; the panel's language picks one."""
    return Text(en, es)


def shown(x):
    """The same data, with its texts in the current language."""
    if isinstance(x, dict): return {k: shown(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [shown(v) for v in x]
    return getattr(x, _language) if isinstance(x, Text) else x


class Rejected(Exception):
    def __init__(self, code, text):
        super().__init__(text); self.code = code


class Cancelled(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key travels in a header: never follow a redirect with it to another address."""
    def redirect_request(self, *_):
        return None


class Website:
    def __init__(self, url, key):
        self.base, self.key = url.rstrip("/") + "/api/pc", key.strip()
        self.ip, self.sent, self.received, self.last_contact = "", 0, 0, None
        site = self

        def noting(kind):      # a connection that writes down the address it really reached
            class C(kind):
                def connect(self):
                    super().connect(); site.ip = self.sock.getpeername()[0]
            return C

        class Http(urllib.request.HTTPHandler):
            def http_open(self, r): return self.do_open(noting(http.client.HTTPConnection), r)

        class Https(urllib.request.HTTPSHandler):
            def https_open(self, r): return self.do_open(noting(http.client.HTTPSConnection), r, context=ctx)
        self.opener = urllib.request.build_opener(Http, Https, _NoRedirect)

    def call(self, method, path, data=None, timeout=40, **query):
        """data: bytes are sent raw, anything else as JSON. Returns (status, bytes)."""
        kind = "application/octet-stream"
        if data is not None and not isinstance(data, bytes):
            data, kind = json.dumps(data).encode(), "application/json"
        url = f"{self.base}/{path}" + ("?" + urllib.parse.urlencode(query) if query else "")
        r = urllib.request.Request(url, data=data if data is not None else (b"" if method == "POST" else None), method=method, headers={
            "Authorization": "Bearer " + self.key, "User-Agent": f"Lendpaw/{VERSION}", "Content-Type": kind})
        try:
            with self.opener.open(r, timeout=timeout) as x:
                body = x.read()
        except urllib.error.HTTPError as e:
            raise Rejected(e.code, e.read(300).decode("utf-8", "replace")) from None
        self.sent += len(data or b""); self.received += len(body); self.last_contact = time.time()
        return x.status, body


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
    """One connection: this PC working for one website. The same extension can have several connections."""

    def __init__(self, cfg, hub):
        self.hub, self.id = hub, cfg["id"]
        self.name, self.enabled = cfg["name"], cfg.get("enabled", True)
        self.site = Website(cfg["url"], cfg["key"])
        self.data = hub.data / "work"      # for temporary files: emptied every time the app starts
        self.status, self.color, self.activity, self.fraction = tr("Starting", "Arrancando"), "orange", "", None
        self.since = self.job_since = None      # connected without interruption / working on a job since
        self.removed = self.ready = self.announced = False

    # ---- what each extension changes ----
    def prepare(self):
        """Runs once before the first job. Returns a text if the extension cannot work on this PC."""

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

    def progress(self, text="", fraction=None):
        """What the panel shows during a job: a short text and, if known, how much is done (0 to 1)."""
        self.activity, self.fraction = text, fraction

    def show(self, text, color="orange"):
        self.since = (self.since or time.time()) if color in ("green", "busy") else None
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
            reason = tr("Off", "Apagada") if not self.enabled else tr("Paused", "En pausa") if self.hub.paused else ""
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
                # The website holds this request while there is no work: after 3 s without a refusal, we are connected
                early = threading.Timer(3, self.show, (tr("Ready", "Lista"), "green")); early.daemon = True; early.start()
                try: code, body = self.site.call("GET", "pedir", **self.params())
                finally: early.cancel(); early.join()
                wait = 5
                if code == 200:
                    self.run(json.loads(body))
                self.show(tr("Ready", "Lista"), "green")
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
        self.show(tr("Working", "Trabajando"), "busy")
        t0, ok, detail = time.time(), False, ""
        self.job_since = t0
        self.progress()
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
        finally:
            self.job_since = None; self.progress()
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

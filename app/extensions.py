"""Extensions: checks .paw files, installs them in data/extensions and loads their code.

A .paw is a .zip with lendpaw.json and module.py at the root. See docs/EXTENSIONS.md.
    python extensions.py file.paw      checks a package and prints what it contains
"""
import importlib.util, json, re, secrets, shutil, sys, zipfile
from pathlib import Path
from urllib.parse import urlparse

from lendpaw_sdk import Base, VERSION, log, tr

MAX_FILE, MAX_UNPACKED, MAX_ENTRIES = 500 * 1024 ** 2, 1500 * 1024 ** 2, 10_000
RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")


class BadPackage(ValueError):
    pass


def origin(url):
    u = urlparse(url)
    return u.scheme, u.hostname, u.port


def connection(name, url, key):
    """The details of a connection, checked. Raises ValueError."""
    name, url, key = str(name).strip()[:60], str(url).strip().rstrip("/"), str(key).strip()
    u = urlparse(url)
    # The key travels in every request: plain http only inside this PC
    if not u.hostname or u.username or u.query or u.fragment or not (u.scheme == "https" or u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")):
        raise BadPackage(tr("The address must start with https://", "La dirección tiene que empezar con https://"))
    if not re.fullmatch(r"[\x21-\x7e]{1,300}", key): raise BadPackage(tr("Check the key", "Revisá la clave"))
    return {"name": name or u.hostname, "url": url, "key": key}


def number(version):
    return tuple(int(x) for x in version.split("."))


def read_manifest(raw):
    try: m = json.loads(raw.decode("utf-8-sig"))
    except ValueError: raise BadPackage(tr("lendpaw.json is not valid JSON", "lendpaw.json no es un JSON válido")) from None
    if not isinstance(m, dict): raise BadPackage(tr("lendpaw.json must be an object", "lendpaw.json tiene que ser un objeto"))

    def bad(field): return BadPackage(tr(f'lendpaw.json: check "{field}"', f'lendpaw.json: revisá "{field}"'))

    def text(field, limit, required=False):
        v = m.get(field, "")
        en = v.get("en") or next(iter(v.values()), "") if isinstance(v, dict) else v
        both = [en, v.get("es") or en if isinstance(v, dict) else v]
        if any(not isinstance(x, str) or len(x) > limit or required and not x.strip() for x in both): raise bad(field)
        return tr(*(x.strip() for x in both))

    def web(field):
        v = text(field, 300)
        if v and not re.match(r"https://[^\s/]+" + (r"|http://(localhost|127\.0\.0\.1)(:\d+)?(/|$)" if field == "website" else ""), v): raise bad(field)      # this PC, to try things out
        return v
    out = {"id": m.get("id"), "version": m.get("version"), "name": text("name", 60, True), "description": text("description", 500),
           "author": text("author", 80), "homepage": web("homepage"), "website": web("website"), "changes": text("changes", 3000), "updates": m.get("updates", ""), "app": m.get("app", "2.0.0")}
    if not isinstance(out["id"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,39}", out["id"]): raise bad("id")
    if not isinstance(out["updates"], str) or not re.fullmatch(r"|website|github:[\w.-]{1,39}/[\w.-]{1,100}", out["updates"]) or out["updates"] == "website" and not out["website"]: raise bad("updates")
    for f in ("version", "app"):
        if not isinstance(out[f], str) or not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", out[f]): raise bad(f)
    if number(out["app"]) > number(VERSION):
        raise BadPackage(tr(f"It needs Lendpaw {out['app']} or newer", f"Necesita Lendpaw {out['app']} o más nuevo"))
    return out


def check(path):
    """Reads a .paw without running anything. Returns its manifest and its connection (or None), or raises BadPackage."""
    try: z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError): raise BadPackage(tr("It is not a .paw or .zip file", "No es un archivo .paw ni .zip")) from None
    with z:
        entries = z.infolist()
        if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > MAX_UNPACKED: raise BadPackage(tr("It is too big", "Es demasiado grande"))
        for e in entries:
            parts = e.filename.rstrip("/").split("/")
            # orig_filename keeps the backslashes that Windows' zipfile would hide
            if (e.flag_bits & 1 or (e.external_attr >> 16) & 0o170000 == 0o120000 or re.search(r'[\\:*?"<>|\x00-\x1f]', e.orig_filename)
                    or any(p in ("", ".", "..") or p != p.rstrip(". ") or RESERVED.fullmatch(p) for p in parts)):
                raise BadPackage(tr(f"It has a file name that is not allowed: {e.filename[:80]}", f"Tiene un nombre de archivo no permitido: {e.filename[:80]}"))
        names = {e.filename for e in entries}
        for f in ("lendpaw.json", "module.py"):
            if f not in names: raise BadPackage(tr(f"{f} is missing at the root of the file", f"Falta {f} en la raíz del archivo"))
        if z.getinfo("lendpaw.json").file_size > 50_000: raise BadPackage(tr("lendpaw.json is too big", "lendpaw.json es demasiado grande"))
        m, link = read_manifest(z.read("lendpaw.json")), None
        if "connection.json" in names:
            try: c = json.loads(z.read("connection.json").decode("utf-8-sig")); link = connection(c.get("name") or m["name"], c["url"], c["key"])
            except BadPackage as e: raise BadPackage(f"connection.json: {e}") from None
            except (ValueError, KeyError, AttributeError): raise BadPackage(tr("connection.json is not valid", "connection.json no es válido")) from None
        return m, link


def packages(folder):
    return {p.name for p in (folder / "libs").glob("*.dist-info")}


class Store:
    """data/extensions/ID/VERSION-xxxx: each install gets a new folder, because Windows does not let go of libraries in use."""
    def __init__(self, folder):
        self.folder, self.incoming, self.loaded, self.manifests, self.errors = folder, folder / ".incoming", {}, {}, {}
        shutil.rmtree(self.incoming, ignore_errors=True); self.incoming.mkdir(parents=True)
        for d in [d for d in folder.iterdir() if d.is_dir() and d != self.incoming]:
            try: current = (d / "current.txt").read_text().strip()
            except OSError: current = None
            for old in [x for x in d.iterdir() if x.is_dir() and x.name != current]: shutil.rmtree(old, ignore_errors=True)
            if current: self.load(d.name)
            else: shutil.rmtree(d, ignore_errors=True)

    def path(self, i):
        return self.folder / i / (self.folder / i / "current.txt").read_text().strip()

    def load(self, i):
        self.loaded.pop(i, None); self.errors.pop(i, None)
        try:
            d = self.path(i)
            self.manifests[i] = read_manifest((d / "lendpaw.json").read_bytes()) | {"installed": (self.folder / i / "current.txt").stat().st_mtime}
            if (d / "libs").is_dir() and str(d / "libs") not in sys.path: sys.path.append(str(d / "libs"))
            name = f"lendpaw_ext_{i.replace('-', '_')}_{secrets.token_hex(3)}"
            spec = importlib.util.spec_from_file_location(name, d / "module.py", submodule_search_locations=[str(d)])
            m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m)
            if not (isinstance(getattr(m, "Module", None), type) and issubclass(m.Module, Base)): raise TypeError("module.py has no class Module(Base)")
            self.loaded[i] = m.Module
        except Exception as e:      # a broken extension does not stop the rest
            log.exception("Could not load extension %s", i); self.errors[i] = f"{type(e).__name__}: {e}"[:300]
            self.manifests.setdefault(i, {"id": i, "version": "?", "name": i, "description": "", "author": "", "homepage": "", "website": "", "changes": "", "updates": "", "installed": None})

    def stage(self, source, size):
        """Saves an uploaded file and checks it. Nothing runs until install()."""
        if not 0 < size <= MAX_FILE: raise BadPackage(tr("It is too big", "Es demasiado grande"))
        for old in self.incoming.iterdir(): old.unlink(missing_ok=True)
        ticket = secrets.token_hex(12); f = self.incoming / ticket
        try:
            with f.open("wb") as out:
                while size:
                    piece = source.read(min(size, 1 << 20))
                    if not piece: raise BadPackage(tr("The upload was cut", "Se cortó la carga"))
                    out.write(piece); size -= len(piece)
            m, link = check(f)
        except BaseException:
            f.unlink(missing_ok=True); raise
        return {"ticket": ticket, "manifest": m, "current": self.manifests.get(m["id"], {}).get("version"), "url": link and link["url"]}

    def staged(self, ticket):
        f = self.incoming / str(ticket)
        if not re.fullmatch(r"[0-9a-f]{24}", str(ticket)) or not f.exists(): raise BadPackage(tr("Choose the file again", "Elegí el archivo de nuevo"))
        return f

    def install(self, f):
        """Installs a file already checked and deletes it. Returns (id, whether the app has to restart, its connection).
        If an update does not load, the version that worked comes back."""
        m, link = check(f); i, new = m["id"], f"{m['version']}-{secrets.token_hex(3)}"
        d, old = self.folder / i / new, self.path(i) if i in self.loaded else None
        try:
            with zipfile.ZipFile(f) as z: z.extractall(d)
            (d / "connection.json").unlink(missing_ok=True)      # the key lives in config.json only
        except BaseException:
            shutil.rmtree(d, ignore_errors=True); raise
        f.unlink()
        self.use(i, new)
        if old and i in self.errors:
            error = self.errors[i]; self.use(i, old.name); shutil.rmtree(d, ignore_errors=True)
            raise BadPackage(tr(f"Version {m['version']} does not load, so the previous one was kept: {error}", f"La versión {m['version']} no carga, así que quedó la anterior: {error}"))
        return i, bool(old) and bool(packages(old)) and packages(old) != packages(d), link      # Python keeps the old libraries in memory

    def use(self, i, name):
        tmp = self.folder / i / "current.tmp"; tmp.write_text(name); tmp.replace(self.folder / i / "current.txt")
        self.load(i)

    def remove(self, i):
        (self.folder / i / "current.txt").unlink(missing_ok=True)      # what is still in use is deleted on the next start
        for x in (self.loaded, self.errors, self.manifests): x.pop(i, None)
        shutil.rmtree(self.folder / i, ignore_errors=True)


if __name__ == "__main__":
    try: m, link = check(sys.argv[1])
    except BadPackage as e: sys.exit(f"Not valid: {e}")
    print(json.dumps(m, indent=2, ensure_ascii=False)); print("Connects to", link["url"] if link else "(asks for the website and its key)")

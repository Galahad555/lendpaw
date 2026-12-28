"""Extensions: checks .paw files, installs them in data/extensions and loads their code.

A .paw is a .zip with lendpaw.json and module.py at the root. See docs/EXTENSIONS.md.
    python extensions.py file.paw      checks a package and prints what it contains
"""
import importlib.util, json, re, secrets, shutil, sys, zipfile
from pathlib import Path

from lendpaw_sdk import Base, VERSION, log, tr

MAX_FILE, MAX_UNPACKED, MAX_ENTRIES = 500 * 1024 ** 2, 1500 * 1024 ** 2, 10_000
RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")


class BadPackage(ValueError):
    pass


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
        if v and not re.match(r"https://[^\s/]+", v): raise bad(field)
        return v
    out = {"id": m.get("id"), "version": m.get("version"), "name": text("name", 60, True), "description": text("description", 500),
           "author": text("author", 80), "homepage": web("homepage"), "website": web("website"), "app": m.get("app", "2.0.0")}
    if not isinstance(out["id"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{1,39}", out["id"]): raise bad("id")
    for f in ("version", "app"):
        if not isinstance(out[f], str) or not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", out[f]): raise bad(f)
    if number(out["app"]) > number(VERSION):
        raise BadPackage(tr(f"It needs Lendpaw {out['app']} or newer", f"Necesita Lendpaw {out['app']} o más nuevo"))
    return out


def check(path):
    """Reads a .paw without running anything. Returns its manifest, or raises BadPackage."""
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
        return read_manifest(z.read("lendpaw.json"))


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
            self.manifests.setdefault(i, {"id": i, "version": "?", "name": i, "description": "", "author": "", "homepage": "", "website": "", "installed": None})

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
            m = check(f)
        except BaseException:
            f.unlink(missing_ok=True); raise
        return {"ticket": ticket, "manifest": m, "current": self.manifests.get(m["id"], {}).get("version")}

    def staged(self, ticket):
        f = self.incoming / str(ticket)
        if not re.fullmatch(r"[0-9a-f]{24}", str(ticket)) or not f.exists(): raise BadPackage(tr("Choose the file again", "Elegí el archivo de nuevo"))
        return f

    def stage_id(self, ticket):
        return check(self.staged(ticket))["id"]

    def install(self, ticket):
        f = self.staged(ticket); m = check(f); i = m["id"]; new = f"{m['version']}-{secrets.token_hex(3)}"
        d = self.folder / i / new
        try:
            with zipfile.ZipFile(f) as z: z.extractall(d)
        except BaseException:
            shutil.rmtree(d, ignore_errors=True); raise
        f.unlink()
        restart = i in self.manifests and (d / "libs").is_dir()      # Python keeps the old libraries in memory
        tmp = self.folder / i / "current.tmp"; tmp.write_text(new); tmp.replace(self.folder / i / "current.txt")
        self.load(i)
        return i, restart

    def remove(self, i):
        (self.folder / i / "current.txt").unlink(missing_ok=True)      # what is still in use is deleted on the next start
        for x in (self.loaded, self.errors, self.manifests): x.pop(i, None)
        shutil.rmtree(self.folder / i, ignore_errors=True)


if __name__ == "__main__":
    try: print(json.dumps(check(sys.argv[1]), indent=2, ensure_ascii=False))
    except BadPackage as e: sys.exit(f"Not valid: {e}")

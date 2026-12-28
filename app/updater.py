"""Updates. Updater: Lendpaw itself, from GitHub Releases, when the user says so. ExtensionUpdater: the extensions, by themselves."""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time, urllib.request, zipfile
from pathlib import Path

from extensions import MAX_FILE, BadPackage, check, number, origin
from lendpaw_sdk import VERSION, WIN, Rejected, Website, ctx, log, tr

REPO = "Galahad555/lendpaw"
TESTING = "LENDPAW_DATA" in os.environ
FEED = TESTING and os.environ.get("LENDPAW_FEED") or f"https://api.github.com/repos/{REPO}/releases?per_page=30"
FILES = f"https://github.com/{REPO}/releases/download/"
EVERY, LATER, MAX_SIZE = 12 * 3600, 24 * 3600, 500 * 1024 ** 2


def fetch(url):
    r = urllib.request.Request(url, headers={"User-Agent": f"Lendpaw/{VERSION}", "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(r, timeout=30, context=ctx if url.startswith("https:") else None)


def newer(releases, current=VERSION):
    """Published versions above the current one, newest first, with what the update needs."""
    out = []
    for r in releases:
        m = re.fullmatch(r"v(\d+\.\d+\.\d+)", str(r.get("tag_name")))
        if not m or r.get("draft") or r.get("prerelease") or number(m[1]) <= number(current): continue
        files = {a["name"]: a["browser_download_url"] for a in r.get("assets", [])}
        name = f"Lendpaw-{m[1]}.zip"
        if name in files and "SHA256SUMS.txt" in files:      # still being published otherwise
            out.append({"version": m[1], "notes": str(r.get("body") or "")[:5000], "date": str(r.get("published_at") or "")[:10], "name": name, "zip": files[name], "sums": files["SHA256SUMS.txt"]})
    return sorted(out, key=lambda r: number(r["version"]), reverse=True)


class Updater:
    def __init__(self, hub, remind):
        self.hub, self.folder, self.remind = hub, hub.data / "update", remind      # remind: version and until when to keep quiet
        self.found, self.checked, self.error, self.stage, self.fraction, self.told = [], None, "", "", None, None
        self.failed = tr("The last update failed and the previous version was kept", "La última actualización falló y quedó la versión anterior") if "--update-failed" in sys.argv else ""
        self.wake, self.lock = threading.Event(), threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        self.wake.wait(5 if TESTING else 30)      # after an update, the installer is still closing
        if not self.stage: shutil.rmtree(self.folder, ignore_errors=True)
        while True:
            self.wake.clear(); self.check(); self.tell()
            end = time.time() + EVERY
            while time.time() < end and not self.wake.wait(60): self.tell()

    def check(self):
        """Returns True if it could ask GitHub."""
        with self.lock:
            try:
                with fetch(FEED) as r: self.found = newer(json.loads(r.read(5_000_000)))
                self.error, self.checked = "", time.time()
            except Exception as e:
                log.info("Could not check for updates: %r", e); self.error = tr("Could not check for updates", "No se pudo buscar actualizaciones")
        return not self.error

    def quiet(self):
        return bool(self.found) and self.remind.get("version") == self.found[0]["version"] and time.time() < self.remind.get("until", 0)

    def tell(self):
        """A Windows notification, once per version, and again when the reminder is due."""
        if not self.found or self.quiet() or self.stage: return
        v = self.found[0]["version"]
        if self.told == v or not self.hub.icon: return
        self.told = v
        try: self.hub.icon.notify(tr("Open the panel to see what changed.", "Abrí el panel para ver qué cambió."), tr(f"Lendpaw {v} is available", f"Hay una versión nueva: Lendpaw {v}"))
        except Exception: pass

    def later(self):
        if self.found: self.remind = {"version": self.found[0]["version"], "until": time.time() + LATER}; self.told = None; self.hub.save()

    def state(self):
        return {"versions": [{k: r[k] for k in ("version", "notes", "date")} for r in self.found], "quiet": self.quiet(), "checked": self.checked, "error": self.error or self.failed, "stage": self.stage, "fraction": self.fraction}

    # ---- installing ----
    def start(self):
        with self.lock:
            if not self.found: raise ValueError(tr("There is no new version", "No hay una versión nueva"))
            if self.stage: return
            self.failed, self.error, self.stage, self.fraction = "", "", tr("Downloading", "Descargando"), 0
        threading.Thread(target=self.install, args=(self.found[0],), daemon=True).start()

    def install(self, r):
        try:
            if not TESTING and not all(u.startswith(FILES) for u in (r["zip"], r["sums"])): raise RuntimeError("Unexpected download address")
            shutil.rmtree(self.folder, ignore_errors=True); self.folder.mkdir(parents=True)
            with fetch(r["sums"]) as x: sums = x.read(100_000).decode()
            expected = next(line.split()[0].lower() for line in sums.splitlines() if line.split()[1:] == [r["name"]])
            f, h = self.folder / r["name"], hashlib.sha256()
            with fetch(r["zip"]) as x, f.open("wb") as out:
                size, got = int(x.headers.get("Content-Length") or 0), 0
                while piece := x.read(1 << 18):
                    got += len(piece); h.update(piece); out.write(piece)
                    if got > MAX_SIZE: raise RuntimeError("Too big")
                    if size: self.fraction = got / size
            if h.hexdigest() != expected: raise RuntimeError(tr("The download is damaged", "La descarga está dañada"))
            self.stage, self.fraction = tr("Installing", "Instalando"), None
            with zipfile.ZipFile(f) as z: z.extractall(self.folder)
            f.unlink(); new = self.folder / "Lendpaw"
            log.info("Updating to %s", r["version"])
            # The installer waits for this program to close, replaces it and opens it again
            with (self.hub.data / "update.log").open("w") as out:
                subprocess.Popen([str(new / "python/python.exe"), str(new / "install.py"), "--update"], cwd=new, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                 creationflags=0x08000000 | 0x00000200 if WIN else 0)
            self.hub.quit()
        except Exception as e:
            log.exception("The update failed"); self.error = f"{tr('The update failed', 'Falló la actualización')}: {e}"[:200]; self.stage, self.fraction = "", None
            shutil.rmtree(self.folder, ignore_errors=True)


class ExtensionUpdater:
    """Each extension says in lendpaw.json where its new versions come from: its own website or a GitHub repository."""
    def __init__(self, hub, manual):
        self.hub, self.manual, self.state, self.refused = hub, set(manual), {}, {}      # manual: the user turned automatic updates off
        self.wake, self.lock = threading.Event(), threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        self.wake.wait(5 if TESTING else 45)
        while True:
            self.wake.clear()
            for i in list(self.hub.store.loaded):
                if self.hub.store.manifests[i]["updates"]: self.check(i)
            self.wake.wait(600 if any(s.get("available") for i, s in self.state.items() if i not in self.manual) else EVERY / 2)

    def source(self, i):
        """(version, sha256 or None, function that downloads it), or None if there is nothing published."""
        m = self.hub.store.manifests[i]
        if m["updates"] == "website":
            # Only the website the extension came from: any other one it is connected to can give it work, not code
            c = next((c for c in list(self.hub.config.values()) if c["module"] == i and origin(c["url"]) == origin(m["website"])), None)
            if not c: return None
            site = Website(c["url"], c["key"])
            try: d = json.loads(site.call("GET", "extension")[1])
            except Rejected as e:
                if e.code == 404: return None
                raise
            if not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", str(d["version"])) or not re.fullmatch(r"[0-9a-f]{64}", str(d["sha256"])): raise RuntimeError("Unexpected answer")
            return d["version"], d["sha256"], lambda: site.call("GET", "extension/archivo", timeout=600)[1]
        repo, best = m["updates"].removeprefix("github:"), None
        with fetch(f"https://api.github.com/repos/{repo}/releases?per_page=30") as r: releases = json.loads(r.read(5_000_000))
        for a in (a for r in releases if not r["draft"] and not r["prerelease"] for a in r["assets"]):
            n = re.fullmatch(re.escape(i) + r"-(\d{1,6}\.\d{1,6}\.\d{1,6})\.paw", a["name"])
            if n and a["browser_download_url"].startswith(f"https://github.com/{repo}/") and (not best or number(n[1]) > number(best[0])): best = n[1], a
        if not best: return None

        def download():
            with fetch(best[1]["browser_download_url"]) as r: return r.read(MAX_FILE + 1)
        return best[0], str(best[1].get("digest") or "").removeprefix("sha256:") or None, download

    def check(self, i, install=False):
        """Looks for a newer version and, if it is automatic or was asked for, installs it."""
        with self.lock:
            s = self.state.setdefault(i, {}); s["error"] = ""
            try:
                found = self.source(i); s["checked"] = time.time()
                current = self.hub.store.manifests[i]["version"]
                s["available"] = found[0] if found and number(found[0]) > number(current) and (install or self.refused.get(i) != found[0]) else None
                if s["available"] and (install or i not in self.manual): self.install(i, *found)
            except Exception as e:
                log.info("Extension %s: could not update: %r", i, e)
                s["error"] = str(e)[:300] if isinstance(e, BadPackage) else tr("Could not look for a new version", "No se pudo buscar una versión nueva")

    def install(self, i, version, sha256, download):
        busy = lambda: any(x.job_since for x in list(self.hub.running.values()) if self.hub.config.get(x.id, {}).get("module") == i)
        end = time.time() + 300
        while busy() and time.time() < end: time.sleep(1)
        if busy(): return      # still working: it is tried again in a while
        data = download()
        if len(data) > MAX_FILE or sha256 and hashlib.sha256(data).hexdigest() != sha256: raise BadPackage(tr("The download is damaged", "La descarga está dañada"))
        f = self.hub.data / "work" / f"update-{i}.paw"; f.write_bytes(data)
        try:
            m, _ = check(f)
            if (m["id"], m["version"]) != (i, version): raise BadPackage(tr("It is not the expected file", "No es el archivo esperado"))
            r = self.hub.install_file(f)
        except BadPackage:
            self.refused[i] = version; self.state[i]["available"] = None; raise
        finally: f.unlink(missing_ok=True)
        self.state[i]["available"] = None
        if self.hub.icon and not r["restart"]:
            try: self.hub.icon.notify(str(m["changes"])[:200] or " ", tr(f"{m['name'].en} was updated to {version}", f"{m['name'].es} se actualizó a la {version}"))
            except Exception: pass

    def automatic(self, i, value):
        (self.manual.discard if value else self.manual.add)(i); self.wake.set()

    def about(self, i):
        s = self.state.get(i, {})
        return {"auto": i not in self.manual, "checked": s.get("checked"), "available": s.get("available"), "update_error": s.get("error", "")}

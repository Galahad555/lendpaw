"""Runs Mercado Libre searches for a website and keeps only the listings whose title really matches.

The pages are read by reader/MLReader.exe, a normal Microsoft Edge window (WebView2). If Mercado Libre asks for a
verification or a login the job fails with that message: nothing here tries to get around it.
"""
import json, shutil, subprocess, tempfile, time
from pathlib import Path

from common import Base, Cancelled, Heartbeat, tr

READER = Path(__file__).resolve().parent / "reader" / "MLReader.exe"


class Module(Base):
    title = tr("Mercado Libre search", "Buscador de Mercado Libre")
    description = tr("Reads the results and filters them by title. Opens a minimized window while it searches.",
                     "Lee los resultados y los filtra por título. Abre una ventana minimizada mientras busca.")

    def prepare(self):
        return "" if READER.exists() else tr("The reader program is missing", "Falta el programa lector")

    def work(self, job):
        folder = Path(tempfile.mkdtemp(prefix="search-", dir=self.hub.data))
        out, progress = folder / "out.json", folder / "out.json.progress"
        # The query travels in a file, never on the command line, so it cannot sneak in options
        (folder / "job.json").write_text(json.dumps({"query": str(job["consulta"]), "pages": int(job["paginas"]), "cheapest": bool(job["baratos"]),
                                                     "site": str(job.get("sitio", "com.ar")), "output": str(out)}), encoding="utf-8")

        def report():
            text = progress.read_text(encoding="utf-8")[:200] if progress.exists() else tr("Opening Mercado Libre", "Abriendo Mercado Libre")
            self.site.call("POST", f"avance/{job['id']}", {"texto": text}, timeout=10)
        p = subprocess.Popen([str(READER), "--job", str(folder / "job.json")])
        try:
            limit = time.time() + 600
            with Heartbeat(report, 2) as beat:
                while p.poll() is None:
                    if not beat.wanted: raise Cancelled
                    if self.stopping():
                        try: self.site.call("POST", f"devolver/{job['id']}", timeout=5)
                        except Exception: pass
                        raise Cancelled
                    if time.time() > limit: raise RuntimeError(tr("It took too long", "Tardó demasiado"))
                    time.sleep(.3)
            if not out.exists():
                raise RuntimeError(tr("The reader closed before finishing", "Se cerró el lector antes de terminar"))
            r = json.loads(out.read_text(encoding="utf-8"))
            if r["aviso"] and not r["items"]:
                raise RuntimeError(r["aviso"])
            self.site.call("POST", f"resultado/{job['id']}", r)
            return tr("{} of {} listings match", "{} de {} publicaciones coinciden").format(sum(i["ok"] for i in r["items"]), len(r["items"]))
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(10)
                except subprocess.TimeoutExpired: pass
            shutil.rmtree(folder, ignore_errors=True)

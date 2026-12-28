"""Lends the graphics card to a website to enlarge images."""
import importlib.util, io, os, tempfile, time
from pathlib import Path

from PIL import Image

from common import Base, Cancelled, Heartbeat, full_screen, gpu_busy, tr

_spec = importlib.util.spec_from_file_location("upscale_engine", Path(__file__).with_name("engine.py"))
engine = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(engine)
PART = 20 * 1024 * 1024      # results go up in parts: many proxies limit the size of a request


class Module(Base):
    title = tr("Image upscaling", "Reescalar imágenes")
    description = tr("Uses the graphics card. Stops by itself during games or when the card is busy.",
                     "Usa la placa de video. Se frena sola con juegos o si la placa está ocupada.")
    gpu = None

    def prepare(self):
        self.gpu = engine.best_gpu()
        return "" if self.gpu else tr("No graphics card with Vulkan found", "No encontré una placa de video con Vulkan")

    def wait_reason(self):
        return (tr("Waiting: full screen program", "Frenado solo: pantalla completa") if full_screen() else
                tr("Waiting: the graphics card is busy", "Frenado solo: la placa está ocupada") if gpu_busy() else "")

    def params(self):
        return {"placa": self.gpu[1], "modelos": ",".join(engine.MARGIN)}

    def report_error(self, job, text):
        self.site.call("POST", f"error/{job['id']}", timeout=10, texto=text)

    def work(self, job):
        done, t0 = [0.0], time.time()
        with Heartbeat(lambda: self.site.call("POST", f"avance/{job['id']}", timeout=10, p=round(done[0], 3))) as beat:
            _, photo = self.site.call("GET", f"foto/{job['id']}", timeout=120)
            im = Image.open(io.BytesIO(photo)); im.load()

            def progress(v): done[0] = v * .85
            try:
                res = engine.upscale(im, job["modelo"], job["escala"], self.gpu[0], progress,
                                     lambda: beat.wanted and not (self.stopping() or full_screen()))
            except engine.Stopped:
                if beat.wanted: self.goodbye()      # paused or a game started: the website can carry on right away
                raise Cancelled from None
            fd, name = tempfile.mkstemp(".png" if job["salida"].lower() == ".png" else ".jpg", dir=self.hub.data); os.close(fd)
            try:
                engine.save(res, Path(name)); data = Path(name).read_bytes()
            finally:
                os.unlink(name)
            for i in range(0, len(data), PART):
                self.site.call("POST", f"resultado/{job['id']}", data[i:i + PART], timeout=300, desde=i, total=len(data))
                done[0] = .85 + .15 * min(1, (i + PART) / len(data))
        return f"{im.width}x{im.height} x{job['escala']} ({job['modelo']})"

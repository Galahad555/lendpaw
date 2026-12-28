"""AI image upscaling: Real-ESRGAN models on ncnn (Vulkan), processed in tiles so memory use stays low."""
import os, threading
from pathlib import Path

import numpy as np
from PIL import Image

MODELS = Path(__file__).resolve().parent / "models"
MARGIN = {"rapido": 16, "calidad": 12}      # model -> context pixels around each tile, so seams do not show
_nets, _lock = {}, threading.Lock()
Image.MAX_IMAGE_PIXELS = None


class Stopped(Exception):
    pass


def best_gpu():
    """(number, name) of the best Vulkan card, dedicated first; None if there is none."""
    import ncnn
    ncnn.create_gpu_instance()
    # type(): 0 dedicated, 1 integrated, 2 virtual, 3 CPU
    found = sorted((ncnn.get_gpu_info(i).type(), i, ncnn.get_gpu_info(i).device_name()) for i in range(ncnn.get_gpu_count()))
    return found[0][1:] if found else None


def _load(model, gpu):
    import ncnn
    with _lock:
        if (model, gpu) not in _nets:
            n = ncnn.Net()
            n.opt.num_threads = os.cpu_count() or 4
            n.opt.use_vulkan_compute = True
            n.set_vulkan_device(gpu)
            if n.load_param(str(MODELS / f"{model}.param")) or n.load_model(str(MODELS / f"{model}.bin")):
                raise RuntimeError(f"Could not load model {model}")
            _nets[model, gpu] = n
        return _nets[model, gpu]


def _infer(net, a):
    """a: float32 (3, height, width) from 0 to 1 -> (3, height*4, width*4)"""
    import ncnn
    a = np.ascontiguousarray(a, dtype=np.float32)      # must stay alive while ncnn copies it
    e = net.create_extractor()
    e.input("data", ncnn.Mat(a).clone())
    r, o = e.extract("output")
    if r != 0:
        raise RuntimeError("The engine failed (out of memory?)")
    return np.array(o)


def upscale(im, model, scale, gpu, progress, keep_going, tile=400):
    """Returns the image enlarged x2 or x4. progress(0..1); raises Stopped when keep_going() is False."""
    if scale not in (2, 4) or model not in MARGIN:
        raise ValueError("Unknown scale or model")
    alpha = im.convert("RGBA").getchannel("A") if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info else None
    if alpha is not None and alpha.getextrema()[0] == 255:
        alpha = None
    icc = im.info.get("icc_profile") if im.mode in ("RGB", "RGBA", "P") else None
    src = np.asarray(im.convert("RGB"))
    H, W = src.shape[:2]
    M, net = MARGIN[model], _load(model, gpu)
    pad = np.pad(src, ((M, M), (M, M), (0, 0)), mode="reflect" if min(H, W) > M else "edge")
    out = np.empty((H * scale, W * scale, 3), np.uint8)
    tiles = [(y, x) for y in range(0, H, tile) for x in range(0, W, tile)]
    for i, (y, x) in enumerate(tiles):
        if not keep_going():
            raise Stopped
        h, w = min(tile, H - y), min(tile, W - x)
        t = pad[y:y + h + 2 * M, x:x + w + 2 * M].transpose(2, 0, 1).astype(np.float32) / 255
        o = _infer(net, t)[:, M * 4:(M + h) * 4, M * 4:(M + w) * 4]
        if not np.isfinite(o).all() or abs(float(o.mean()) - float(t.mean())) > 0.2:   # card out of memory: black tiles
            raise RuntimeError("The engine returned invalid data")
        if scale == 2:      # the model always does x4: averaging 2x2 gives a sharper, cleaner x2
            o = o.reshape(3, h * 2, 2, w * 2, 2).mean(axis=(2, 4))
        out[y * scale:(y + h) * scale, x * scale:(x + w) * scale] = (o.clip(0, 1) * 255 + .5).astype(np.uint8).transpose(1, 2, 0)
        progress((i + 1) / len(tiles))
    res = Image.fromarray(out)
    if alpha is not None:
        res.putalpha(alpha.resize(res.size, Image.LANCZOS))
    if icc:
        res.info["icc_profile"] = icc
    return res


def save(im, path):
    """JPG or PNG by extension, tagged 300 dpi so design programs open it at print size."""
    kw = {"dpi": (300, 300)}
    if im.info.get("icc_profile"):
        kw["icc_profile"] = im.info["icc_profile"]
    if path.suffix == ".jpg":
        if im.mode == "RGBA":
            f = Image.new("RGB", im.size, "white"); f.paste(im, mask=im.getchannel("A")); im = f
        im.save(path, "JPEG", quality=95, subsampling=0, **kw)
    else:
        im.save(path, "PNG", compress_level=3, **kw)

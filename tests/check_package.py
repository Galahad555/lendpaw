"""Starts the packaged app with an empty data folder and checks that the panel answers and every module loads."""
import json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

app = Path(sys.argv[1]).resolve()
expected = {p.parent.name for p in (app / "app/modules").glob("*/module.py")}
with tempfile.TemporaryDirectory() as d:
    p = subprocess.Popen([str(app / "python/python.exe"), str(app / "app/lendpaw.py"), "--console"], env=os.environ | {"LENDPAW_DATA": d})
    try:
        for _ in range(60):
            if (Path(d) / "panel.txt").exists(): break
            time.sleep(.5)
        base, token = (Path(d) / "panel.txt").read_text().split("#")
        r = urllib.request.Request(base + "api/status", headers={"X-Token": token})
        found = {m["id"] for m in json.load(urllib.request.urlopen(r, timeout=10))["modules"]}
    finally:
        p.kill(); p.wait()
        print((Path(d) / "log.txt").read_text(encoding="utf-8"))
sys.exit(0 if found == expected else f"Loaded {found}, expected {expected}")

"""Turns an extension folder into a .paw file:   python pack.py examples/counter

If the folder has a requirements.txt, its packages are downloaded for Lendpaw's Python and added in libs/.
"""
import subprocess, sys, tempfile, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "app"))
from extensions import BadPackage, check, read_manifest  # noqa: E402

if len(sys.argv) != 2: sys.exit(__doc__)
SKIP = {"__pycache__", ".git", "build", "dist"}
folder = Path(sys.argv[1]).resolve()
try:
    m = read_manifest((folder / "lendpaw.json").read_bytes())
    out = Path("dist") / f"{m['id']}-{m['version']}.paw"; out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as libs, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if (folder / "requirements.txt").exists():
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--only-binary=:all:", "--python-version", "3.12", "--platform", "win_amd64",
                            "--no-deps", "--no-compile", "--target", libs, "-r", str(folder / "requirements.txt")], check=True)
        for root, prefix in ((folder, ""), (Path(libs), "libs/")):
            for f in sorted(root.rglob("*")):
                rel = f.relative_to(root)
                if f.is_file() and not SKIP & set(rel.parts) and not (prefix == "" and rel.name.startswith(".")): z.write(f, prefix + rel.as_posix())
    check(out)
except (BadPackage, OSError) as e:
    sys.exit(f"Not valid: {e}")
print(f"{out}  {out.stat().st_size / 1e6:.1f} MB")

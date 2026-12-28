"""Which releases count as an update."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
from updater import newer  # noqa: E402


def release(v, files=None, **extra):
    files = [f"Lendpaw-{v}.zip", "SHA256SUMS.txt"] if files is None else files
    return {"tag_name": "v" + v, "body": "- x", "assets": [{"name": f, "browser_download_url": "https://x/" + f} for f in files]} | extra


def test_newer():
    found = newer([release("2.0.0"), release("2.9.0"), release("2.10.0"), release("1.0.0"), release("3.0.0", draft=True), release("3.0.1", prerelease=True),
                   release("3.0.2", files=[]), {"tag_name": "nightly"}, {}], "2.0.0")
    assert [r["version"] for r in found] == ["2.10.0", "2.9.0"]
    assert newer([release("2.0.0")], "2.0.0") == []

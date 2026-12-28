"""Packages that must be refused, and the life of an extension: install, break, update, remove."""
import io, json, sys, zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
from extensions import BadPackage, Store, check  # noqa: E402

GOOD = {"id": "demo", "name": "Demo", "version": "1.0.0"}
CODE = "from lendpaw_sdk import Base\nclass Module(Base):\n    n = %d\n"


def paw(manifest=GOOD, code=CODE % 1, extra=(), change=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("lendpaw.json", json.dumps(manifest))
        if code is not None: z.writestr("module.py", code)
        for name in extra:
            i = zipfile.ZipInfo("x"); i.filename = name
            if change: change(i)
            z.writestr(i, "x")
    b.seek(0); return b


@pytest.mark.parametrize("bad", [{"id": "../x"}, {"id": "Demo"}, {"id": None}, {"version": "1.0"}, {"name": ""}, {"name": 5}, {"website": "http://x.com"}, {"homepage": "javascript:alert(1)"}, {"app": "99.0.0"}])
def test_bad_manifest(bad):
    with pytest.raises(BadPackage): check(paw(GOOD | bad))


@pytest.mark.parametrize("name", ["../evil.py", "a/../../evil.py", "/evil.py", "C:/evil.py", "a\\..\\evil.py", "con", "libs/nul.txt", "a:b", "end. ", "a//b"])
def test_bad_file_names(name):
    with pytest.raises(BadPackage): check(paw(extra=[name]))


def test_other_bad_files():
    with pytest.raises(BadPackage): check(paw(code=None))
    with pytest.raises(BadPackage): check(io.BytesIO(b"not a zip"))
    with pytest.raises(BadPackage): check(paw(extra=["link"], change=lambda i: setattr(i, "external_attr", 0o120777 << 16)))


def install(store, file):
    data = file.getvalue()
    return store.install(store.stage(io.BytesIO(data), len(data))["ticket"])


def test_life(tmp_path):
    s = Store(tmp_path)
    assert install(s, paw()) == ("demo", False) and s.loaded["demo"].n == 1
    data = paw(GOOD | {"version": "1.1.0"}).getvalue()
    assert s.stage(io.BytesIO(data), len(data))["current"] == "1.0.0"
    with pytest.raises(BadPackage): s.stage(io.BytesIO(data[:50]), len(data))
    with pytest.raises(BadPackage): s.install("../../x")
    install(s, paw(GOOD | {"version": "1.1.0"}, CODE % 2)); assert s.loaded["demo"].n == 2
    install(s, paw(code="1/0")); assert "ZeroDivisionError" in s.errors["demo"] and "demo" not in s.loaded
    install(s, paw(code=CODE % 3))
    again = Store(tmp_path); assert again.loaded["demo"].n == 3 and len([x for x in (tmp_path / "demo").iterdir() if x.is_dir()]) == 1
    again.remove("demo"); assert not Store(tmp_path).manifests

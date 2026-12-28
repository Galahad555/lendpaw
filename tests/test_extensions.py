"""Packages that must be refused, and the life of an extension: install, break, update, remove."""
import io, json, sys, zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
from extensions import BadPackage, Store, check  # noqa: E402

GOOD = {"id": "demo", "name": "Demo", "version": "1.0.0"}
CODE = "from lendpaw_sdk import Base\nclass Module(Base):\n    n = %d\n"


def paw(manifest=GOOD, code=CODE % 1, extra=(), change=None, link=None, libs=()):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("lendpaw.json", json.dumps(manifest))
        if code is not None: z.writestr("module.py", code)
        if link is not None: z.writestr("connection.json", link if isinstance(link, str) else json.dumps(link))
        for name in libs: z.writestr(f"libs/{name}.dist-info/METADATA", "")
        for name in extra:
            i = zipfile.ZipInfo("x"); i.filename = name
            if change: change(i)
            z.writestr(i, "x")
    b.seek(0); return b


@pytest.mark.parametrize("bad", [{"id": "../x"}, {"id": "Demo"}, {"id": None}, {"version": "1.0"}, {"name": ""}, {"name": 5}, {"website": "http://x.com"}, {"homepage": "javascript:alert(1)"}, {"app": "99.0.0"}, {"updates": "http://x.com"}, {"updates": "website"}, {"updates": "github:x"}, {"changes": 5}])
def test_bad_manifest(bad):
    with pytest.raises(BadPackage): check(paw(GOOD | bad))


@pytest.mark.parametrize("name", ["../evil.py", "a/../../evil.py", "/evil.py", "C:/evil.py", "a\\..\\evil.py", "con", "libs/nul.txt", "a:b", "end. ", "a//b"])
def test_bad_file_names(name):
    with pytest.raises(BadPackage): check(paw(extra=[name]))


def test_other_bad_files():
    with pytest.raises(BadPackage): check(paw(code=None))
    with pytest.raises(BadPackage): check(io.BytesIO(b"not a zip"))
    with pytest.raises(BadPackage): check(paw(extra=["link"], change=lambda i: setattr(i, "external_attr", 0o120777 << 16)))


LINK = {"name": "Site", "url": "https://example.com/", "key": "abc"}


@pytest.mark.parametrize("bad", ["{", "[]", LINK | {"url": "http://example.com"}, LINK | {"url": "https://user@example.com"}, LINK | {"key": ""}, LINK | {"key": "a\nb"}, {"url": "https://example.com"}])
def test_bad_connection(bad):
    with pytest.raises(BadPackage): check(paw(link=bad))


def test_connection(tmp_path):
    s = Store(tmp_path)
    assert check(paw())[1] is None
    assert install(s, paw(link=LINK)) == ("demo", False, {"name": "Site", "url": "https://example.com", "key": "abc"})
    assert not list(tmp_path.rglob("connection.json")) and not list((tmp_path / ".incoming").iterdir())      # the key is not left around


def install(store, file):
    data = file.getvalue()
    return store.install(store.staged(store.stage(io.BytesIO(data), len(data))["ticket"]))


def test_life(tmp_path):
    s = Store(tmp_path)
    assert install(s, paw(libs=["a-1"])) == ("demo", False, None) and s.loaded["demo"].n == 1
    data = paw(GOOD | {"version": "1.1.0"}).getvalue()
    assert s.stage(io.BytesIO(data), len(data))["current"] == "1.0.0"
    with pytest.raises(BadPackage): s.stage(io.BytesIO(data[:50]), len(data))
    with pytest.raises(BadPackage): s.staged("../../x")
    assert install(s, paw(GOOD | {"version": "1.1.0"}, CODE % 2, libs=["a-1"]))[1] is False and s.loaded["demo"].n == 2
    assert install(s, paw(GOOD | {"version": "1.2.0"}, CODE % 3, libs=["a-2"]))[1] is True      # other libraries: restart
    with pytest.raises(BadPackage, match="ZeroDivisionError"): install(s, paw(GOOD | {"version": "1.3.0"}, "1/0"))
    assert s.loaded["demo"].n == 3 and s.manifests["demo"]["version"] == "1.2.0" and not s.errors      # the one that worked is back
    again = Store(tmp_path); assert again.loaded["demo"].n == 3 and len([x for x in (tmp_path / "demo").iterdir() if x.is_dir()]) == 1
    again.remove("demo"); assert not Store(tmp_path).manifests
    s = Store(tmp_path); install(s, paw(code="1/0")); assert "ZeroDivisionError" in s.errors["demo"]

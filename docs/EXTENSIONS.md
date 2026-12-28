# Making an extension

An extension teaches Lendpaw one kind of job. You write two files, pack them as a `.paw`, and drop it in Lendpaw.

## The `.paw` file

It is a normal `.zip` with another ending. These files must be at its root, not inside a folder:

| File | Required | What it is |
|---|---|---|
| `lendpaw.json` | Yes | Name, version and other details |
| `module.py` | Yes | The code |
| `connection.json` | No | The website and its key, so the user has nothing to fill in. See [Bring the connection](#bring-the-connection) |
| `libs/` | No | Python packages Lendpaw does not include |
| Anything else | No | Whatever your code needs: models, programs, more `.py` files |

Limits: 500 MB packed, 1.5 GB unpacked and 10,000 files. Links and file names Windows does not allow are refused.

## `lendpaw.json`

```json
{
  "id": "counter",
  "name": {"en": "Text counter", "es": "Contador de textos"},
  "version": "1.0.0",
  "description": {"en": "Counts the letters of a text.", "es": "Cuenta las letras de un texto."},
  "author": "Your name",
  "homepage": "https://github.com/you/counter",
  "website": "https://counter.example.com",
  "updates": "website",
  "changes": {"en": "Counts faster.", "es": "Cuenta más rápido."},
  "app": "2.2.0"
}
```

| Field | Required | Rules |
|---|---|---|
| `id` | Yes | 2 to 40 characters: lowercase letters, numbers and `-`, starting with a letter. **Never change it:** loading a file with the same `id` updates that extension |
| `name` | Yes | Up to 60 characters. A text, or one text per language (`en`, `es`) |
| `version` | Yes | `X.Y.Z` |
| `description` | No | Up to 500 characters. A text, or one per language |
| `author` | No | Up to 80 characters |
| `homepage` | No | The project's page, with `https://` |
| `website` | No | Address of its website, with `https://` (`http://localhost` also works, for testing) |
| `updates` | No | Where new versions come from: `website`, `github:owner/repo`, or empty for none. See [Automatic updates](#automatic-updates) |
| `changes` | No | What is new in this version, up to 3000 characters. A text, or one per language |
| `app` | No | Oldest Lendpaw version it works with. `2.0.0` by default. `connection.json`, `updates` and `changes` need `2.2.0` |

## Bring the connection

With a `connection.json` in the `.paw`, dropping the file is all the user does:

```json
{"name": "My counter", "url": "https://counter.example.com", "key": "the-key-of-this-pc"}
```

The file then contains a secret. **Never commit or publish it.** The best way is for your website to add it when a signed-in user downloads the extension:

```python
import json, shutil, zipfile

shutil.copyfile("counter-1.0.0.paw", copy)
with zipfile.ZipFile(copy, "a") as z:
    z.writestr("connection.json", json.dumps({"name": "My counter", "url": "https://counter.example.com", "key": key}))
```

Lendpaw keeps the key in its own settings and does not leave it in the extension's folder. Dropping a file for a website that is already connected only updates its key and code.

Without `connection.json`, Lendpaw asks for the address and the key once.

## Automatic updates

Lendpaw looks every 6 hours. It installs a version only if its number is higher and the `id` is the same.

- **`"updates": "website"`**: the website delivers it through two routes, with the same key as the jobs. See [PROTOCOL.md](PROTOCOL.md#delivering-the-extension). Only the address in `website` can do it.
- **`"updates": "github:owner/repo"`**: publish a release in that public repository with the file named `ID-X.Y.Z.paw`, exactly as `pack.py` names it.

The file must not include `connection.json` in either case.

## `module.py`

It must define a class called `Module`:

```python
from lendpaw_sdk import Base


class Module(Base):
    def work(self, job):
        text = str(job["text"])
        self.site.call("POST", f"resultado/{job['id']}", {"total": len(text)})
        return f"{len(text)} letters"      # shown in the panel's history
```

Lendpaw takes care of asking for jobs, retrying, pausing, counting and the panel. You can define:

| Method | When it runs |
|---|---|
| `work(job)` | **Required.** Does the job, sends the result and returns a short text. Any exception is reported to the website and counted as a failure |
| `prepare()` | Before the first job. Return a text if this PC cannot do it; it is shown, and tried again later |
| `wait_reason()` | Before asking for each job. Return a text to wait, for example with `full_screen()` or `gpu_busy()` |
| `params()` | A dictionary sent in the query when asking for work |
| `report_error(job, text)` | Only if your website expects errors in another format |

And use:

| Name | What it does |
|---|---|
| `self.site.call(method, path, data=None, timeout=40, **query)` | Calls `/api/pc/path` on the website, with the key. `data`: bytes, or anything that fits in JSON. Returns `(status, bytes)` |
| `self.progress(text, fraction)` | What the panel shows during the job. `fraction` goes from 0 to 1 and is optional |
| `self.stopping()` | True when the user paused, turned off or removed the connection |
| `self.data` | Folder for temporary files. Delete yours; Lendpaw empties it on every start |
| `tr("English", "Spanish")` | The text in the language chosen in the panel, English by default |

`Base`, `Cancelled`, `Heartbeat`, `Rejected`, `full_screen`, `gpu_busy` and `tr` are imported from `lendpaw_sdk`.

### Long jobs

`Heartbeat` tells the website that the job is alive. Check often whether to stop:

```python
from lendpaw_sdk import Base, Cancelled, Heartbeat


class Module(Base):
    def work(self, job):
        pieces = job["pieces"]
        with Heartbeat(lambda: self.site.call("POST", f"avance/{job['id']}", {"texto": "Working"}, timeout=10)) as beat:
            for n, piece in enumerate(pieces):
                if not beat.wanted or self.stopping():      # cancelled by the website, or stopped by the user
                    raise Cancelled
                self.progress(f"Piece {n + 1} of {len(pieces)}", n / len(pieces))
                process(piece)
```

### Extra files and packages

- Find your own files with `Path(__file__).parent`. The folder changes with every update, so do not store anything in it.
- Import another `.py` of yours with `from . import other`.
- Lendpaw runs on Python 3.12 (64-bit) and already includes Pillow and certifi. List anything else in a `requirements.txt` next to `module.py`, with exact versions, and `pack.py` puts it in `libs/`. The packages need a Windows wheel, and their own dependencies must be listed too.
- All extensions share one Python: if two bring different versions of a package, the first one loaded wins.

## Pack it

From this repository, with Python 3.12:

```powershell
python pack.py examples/counter
```

The file is left in `dist/counter-1.0.0.paw`. To check a `.paw` made any other way:

```powershell
python app/extensions.py my-file.paw
```

## Try it

1. Start the website: follow the steps at the top of [`examples/server.py`](../examples/server.py).
2. Drop the `.paw` anywhere in the panel.
3. This example brings no `connection.json`, so fill in the website's address and its key.

If the code fails to load, the reason is shown when you add it and the full error is in the log (right click the paw, **View log**).

For your own website, read [PROTOCOL.md](PROTOCOL.md).

## Update it

Raise `version`, write what is new in `changes`, pack it, and publish it where `updates` says, or drop it again. The connection and history are kept. If the packages in `libs/` changed, Lendpaw closes and opens by itself, because Python keeps the old ones in memory. If the new version does not load, the previous one comes back.

## Good manners

- A job comes from the internet: validate every field, and never put one in a command line or a file path.
- Several connections can use your extension at once, each in its own thread. Keep state in `self`, not in globals.
- Do not write keys or personal data to the log.

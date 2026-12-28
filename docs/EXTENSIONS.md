# Making an extension

An extension teaches Lendpaw one kind of job. You write two files, pack them as a `.paw`, and load it from **Extensions** in the panel.

## The `.paw` file

It is a normal `.zip` with another ending. These files must be at its root, not inside a folder:

| File | Required | What it is |
|---|---|---|
| `lendpaw.json` | Yes | Name, version and other details |
| `module.py` | Yes | The code |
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
  "app": "2.0.0"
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
| `website` | No | Address suggested when adding a connection, with `https://` |
| `app` | No | Oldest Lendpaw version it works with. `2.0.0` by default |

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
2. In the panel, open **Extensions**, press **Load extension** and choose the `.paw`.
3. Fill in the connection: the website's address and its key.

If the code fails to load, the reason is shown in **Extensions** and the full error is in the log (right click the paw, **View log**).

For your own website, read [PROTOCOL.md](PROTOCOL.md).

## Update it

Raise `version`, pack it and load it again. Connections and history are kept. If it brings `libs/`, Lendpaw asks to be closed and opened, because Python keeps the old packages in memory.

## Good manners

- A job comes from the internet: validate every field, and never put one in a command line or a file path.
- Several connections can use your extension at once, each in its own thread. Keep state in `self`, not in globals.
- Do not write keys or personal data to the log.

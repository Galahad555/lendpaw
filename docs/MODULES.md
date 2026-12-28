# Writing a module

A module is a folder in `app/modules/` with a `module.py`. The folder name is the module's id. Restart the app and it shows up in **Add a website**.

```python
"""Tells a website how long a text is."""
from common import Base, tr


class Module(Base):
    title = tr("Text counter", "Contador de textos")
    description = tr("Counts letters.", "Cuenta letras.")

    def work(self, job):
        self.site.call("POST", f"resultado/{job['id']}", {"total": len(job["text"])})
        return f"{len(job['text'])} letters"      # shown in the panel's history
```

This works against [`examples/server.py`](../examples/server.py). The app takes care of asking for jobs, retrying, pausing, history and the panel.

## What you can define

| Method | When it runs |
|---|---|
| `prepare()` | Once, before the first job. Return a text if this PC cannot do it; it is shown and tried again later |
| `wait_reason()` | Before asking for each job. Return a text to wait, for example `full_screen()` or `gpu_busy()` from `common` |
| `params()` | A dictionary sent as query parameters when asking for work |
| `work(job)` | Does the job, sends the result and returns a short text. Any exception is reported to the website and counted as a failure |
| `report_error(job, text)` | Only if your website expects errors in another format |

## Long jobs

Use `Heartbeat` so the website knows the job is alive, and check often whether to stop:

```python
from common import Base, Cancelled, Heartbeat

def work(self, job):
    with Heartbeat(lambda: self.site.call("POST", f"avance/{job['id']}", {"texto": "Working"}, timeout=10)) as beat:
        for piece in pieces:
            if not beat.wanted or self.stopping():      # cancelled by the website, or paused by the user
                raise Cancelled
            process(piece)
```

## Good manners

- A job comes from the internet: validate every field, and never put one in a command line or a file path.
- Write temporary files in `self.hub.data` and delete them.
- Several connections can use the same module at once, each in its own thread. Keep state in `self`, not in globals.
- Text the user sees goes through `tr("English", "Spanish")`.
- Extra libraries go in `requirements.txt`; they need a Windows wheel for Python 3.12.

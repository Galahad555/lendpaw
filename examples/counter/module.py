"""Tells a website how long a text is. Works against examples/server.py."""
from lendpaw_sdk import Base


class Module(Base):
    def work(self, job):
        text = str(job["text"])
        self.site.call("POST", f"resultado/{job['id']}", {"total": len(text)})
        return f"{len(text)} letters"      # shown in the panel's history

"""The smallest website for Lendpaw: it queues texts and the PC answers how long they are (extension in examples/counter).

    pip install fastapi uvicorn
    set LENDPAW_KEY=some-long-random-key
    uvicorn server:app --port 8000

Then load the counter extension in the panel, connect it to http://127.0.0.1:8000 with that key, and open http://127.0.0.1:8000/ask?text=hello
"""
import asyncio, hmac, itertools, os, time

from fastapi import Depends, FastAPI, HTTPException, Request, Response

KEY = os.environ["LENDPAW_KEY"]
app = FastAPI()
ids, jobs = itertools.count(1), {}


@app.get("/ask")
def ask(text: str):
    if len(jobs) >= 100:
        raise HTTPException(429, "Too many jobs")
    n = next(ids)
    jobs[n] = {"text": text[:1000], "state": "waiting", "touched": time.time(), "result": None}
    return {"see": f"/job/{n}"}


@app.get("/job/{n}")
def see(n: int):
    if n not in jobs:
        raise HTTPException(404)
    return jobs[n]


# ---------- For the PC ----------
def is_pc(request: Request):
    given = request.headers.get("authorization", "").removeprefix("Bearer ")
    if not hmac.compare_digest(given.encode(), KEY.encode()):
        raise HTTPException(401)


def working(n):
    if n not in jobs or jobs[n]["state"] != "working":
        raise HTTPException(410)
    jobs[n]["touched"] = time.time()
    return jobs[n]


@app.get("/api/pc/pedir", dependencies=[Depends(is_pc)])
async def give(request: Request):
    end = time.time() + 15
    while time.time() < end and not await request.is_disconnected():
        for n, j in jobs.items():
            lost = j["state"] == "working" and time.time() - j["touched"] > 60
            if j["state"] == "waiting" or lost:
                j.update(state="working", touched=time.time())
                return {"id": n, "text": j["text"]}
        await asyncio.sleep(0.5)
    return Response(status_code=204)


@app.post("/api/pc/{what}/{n}", dependencies=[Depends(is_pc)])
async def update(what: str, n: int, request: Request):
    j, body = working(n), await request.json()
    if what in ("resultado", "error"):
        j.update(state="done" if what == "resultado" else "failed", result=body)
    return {"ok": True}


@app.post("/api/pc/chau", dependencies=[Depends(is_pc)])
def goodbye():
    return {"ok": True}

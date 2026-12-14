"""RunPod worker entrypoint.

Fetches the latest handler.py from the repo at every cold start, so handler
fixes ship with a plain `git push` — no image rebuild needed. Falls back to
the baked copy when the fetch fails (offline, rate limits, private fork).

Repo private? Set env var HANDLER_TOKEN on the endpoint to a fine-grained
GitHub PAT with contents:read on this repo (or just make the repo public —
then the plain raw URL works and no token is needed).
"""
import os
import runpy
import sys
import urllib.request

REPO = os.environ.get("HANDLER_REPO", "HasherOne/Morpheus-Studio")
BRANCH = os.environ.get("HANDLER_BRANCH", "main")
TOKEN = os.environ.get("HANDLER_TOKEN")
URL = os.environ.get(
    "HANDLER_URL",
    f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/handler.py")
LATEST, BAKED = "/tmp/handler_latest.py", "/app/handler.py"


def _fetch() -> str:
    if TOKEN and not os.environ.get("HANDLER_URL"):
        req = urllib.request.Request(
            f"https://api.github.com/repos/{REPO}/contents/handler.py?ref={BRANCH}",
            headers={"Authorization": f"Bearer {TOKEN}",
                     "Accept": "application/vnd.github.raw"})
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.read().decode()
    with urllib.request.urlopen(URL, timeout=30) as res:
        return res.read().decode()


src = BAKED
try:
    text = _fetch()
    if len(text) < 1000 or "runpod" not in text:
        raise RuntimeError("fetch ok ma contenuto non sembra handler.py")
    with open(LATEST, "w") as fh:
        fh.write(text)
    src = LATEST
    print(f"[bootstrap] handler aggiornato da git ({len(text)} B)", flush=True)
except Exception as exc:
    print(f"[bootstrap] fetch fallito ({exc}); uso handler baked", flush=True)

sys.argv[0] = src
runpy.run_path(src, run_name="__main__")
